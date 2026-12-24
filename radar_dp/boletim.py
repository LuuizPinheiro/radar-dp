"""Montagem, persistência e formatação do boletim (Telegram, e-mail, site)."""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from html import escape
from pathlib import Path

from radar_dp.modelos import AlertaPrazo, Boletim, ItemResumido

RODAPE = "Informativo, não substitui a publicação oficial nem orientação jurídica."
SEM_NOVIDADES = "Sem novidades relevantes hoje."
SEM_FONTES = "Hoje não consegui consultar as fontes oficiais."
LIMITE_TELEGRAM = 4096
TITULO_PRAZOS = "⏰ Prazos próximos"


def _sem_itens(b: Boletim) -> str:
    return SEM_FONTES if b.sem_fontes else SEM_NOVIDADES


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _dm(d: date) -> str:
    return d.strftime("%d/%m")


def _contagem_prazo(a: AlertaPrazo) -> str:
    if a.dias_uteis == 0:
        texto = "hoje"
    elif a.dias_uteis == 1:
        texto = "amanhã (próximo dia útil)"
    else:
        texto = f"em {a.dias_uteis} dias úteis"
    # A contagem vai até o limite prático; se ele difere do vencimento, diga isso.
    return f"prazo prático: {texto}" if a.limite_pratico != a.vencimento else texto


def _feriado_local(a: AlertaPrazo) -> str:
    motivo = "Cai em fim de semana" if a.vencimento.weekday() >= 5 else "Feriado local"
    return f"📌 {motivo}: deixe pronto até {_dm(a.limite_pratico)}."


def _prazo_telegram(a: AlertaPrazo) -> str:
    linhas = [
        f"• <b>{escape(a.obrigacao)}</b>: vence {_dm(a.vencimento)} ({_contagem_prazo(a)})",
        f'<i>Base legal: {escape(a.base_legal)}</i> · <a href="{escape(a.link)}">fonte</a>',
    ]
    if a.limite_pratico != a.vencimento:
        linhas.append(escape(_feriado_local(a)))
    return "\n".join(linhas)


# ---------- persistência ----------

def salvar(b: Boletim, pasta: Path) -> Path:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / f"{b.data.isoformat()}.json"
    caminho.write_text(json.dumps(b.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return caminho


def carregar(data: date, pasta: Path) -> Boletim | None:
    caminho = Path(pasta) / f"{data.isoformat()}.json"
    if not caminho.exists():
        return None
    return Boletim.from_dict(json.loads(caminho.read_text(encoding="utf-8")))


def _datas_salvas(pasta: Path) -> list[date]:
    pasta = Path(pasta)
    if not pasta.exists():
        return []
    datas = []
    for arq in pasta.glob("*.json"):
        try:
            datas.append(date.fromisoformat(arq.stem))
        except ValueError:
            continue
    return sorted(datas)


def ultimo_salvo(pasta: Path) -> date | None:
    datas = _datas_salvas(pasta)
    return datas[-1] if datas else None


# ---------- agrupamento ----------

NOMES_FONTE = {"DOU": "Diário Oficial da União"}
ICONES_FONTE = {
    "DOU": "📰", "eSocial": "💻", "Receita Federal": "🧾", "Ministério do Trabalho e Emprego": "👷",
    "INSS": "🏥", "Ministério da Previdência Social": "🛡️", "STF": "⚖️",
    "TST": "⚖️", "Agência Brasil (Justiça)": "🗞️", "Câmara dos Deputados": "🏛️", "Senado Federal": "🏛️",
    "Banco Central": "🏦",
}


def _nome_fonte(fonte: str) -> str:
    return NOMES_FONTE.get(fonte, fonte)


def _icone(fonte: str) -> str:
    return ICONES_FONTE.get(fonte, "🏛️")


def _agrupar(itens: list[ItemResumido]) -> list[tuple[str, list[tuple[int, ItemResumido]]]]:
    """Agrupa por fonte (na ordem em que aparecem) e numera os itens na ordem final."""
    grupos: dict[str, list[ItemResumido]] = {}
    for ir in itens:
        grupos.setdefault(ir.item.fonte, []).append(ir)
    resultado, n = [], 0
    for fonte, lista in grupos.items():
        numerados = []
        for ir in lista:
            n += 1
            numerados.append((n, ir))
        resultado.append((fonte, numerados))
    return resultado


def _contagem(n: int) -> str:
    return f"{n} novidade" + ("s" if n != 1 else "")


def _mostra_orgao(ir: ItemResumido) -> bool:
    return bool(ir.item.orgao) and ir.item.orgao != ir.item.fonte


def _periodo_semana(b: Boletim) -> str:
    inicio = b.semana_inicio
    if inicio is None:
        return ""
    return f"{inicio:%d/%m} a {inicio + timedelta(days=6):%d/%m}"


# ---------- Telegram (HTML) ----------

SEPARADOR = "━━━━━━━━━━━━━━━"


def teclado_telegram(site_url: str = "") -> list[list[dict]]:
    """Botões do boletim. Os "r:" são respondidos pelo bot (workers/bot/src/index.ts)."""
    teclado = [[{"text": "⏰ Meus prazos", "callback_data": "r:prazos"},
                {"text": "💬 Fazer uma pergunta", "callback_data": "r:perguntar"}]]
    if site_url:
        teclado.append([{"text": "🌐 Ver no site", "url": site_url}])
    return teclado


def _item_telegram(numero: int, ir: ItemResumido, max_resumo: int = 600) -> str:
    """O primeiro item vem aberto; os demais, recolhidos (um toque abre)."""
    i = ir.item
    linhas = [f'<b>{numero}. <a href="{escape(i.link)}">{escape(i.titulo[:300])}</a></b>']
    if _mostra_orgao(ir):
        linhas.append(f"<i>{escape(i.orgao[:150])}</i>")
    detalhes = []
    if ir.na_pratica and max_resumo > 0:
        detalhes.append(f"<b>Na prática:</b> {escape(ir.na_pratica[:max_resumo // 2])}")
    if ir.resumo and max_resumo > 0:
        resumo = escape(ir.resumo[:max_resumo])
        if numero == 1:
            linhas.append(resumo)
        else:
            detalhes.append(resumo)
    if detalhes:
        abertura = "<blockquote>" if numero == 1 else "<blockquote expandable>"
        linhas.append(abertura + "\n".join(detalhes) + "</blockquote>")
    return "\n".join(linhas)


def _saudacao(assistente: str) -> str:
    return f"Bom dia! Aqui é a {assistente}"


def formatar_telegram(b: Boletim, limite: int = LIMITE_TELEGRAM, site_url: str = "",
                      assistente: str = "") -> list[str]:
    n = len(b.itens)
    subtitulo = f"Separei {_contagem(n)} para o DP hoje." if n else _sem_itens(b)
    cabecalho = f"📋 <b>Radar DP</b> · {_br(b.data)}\n<i>{subtitulo}</i>"
    if assistente:
        cabecalho = f"☀️ <b>{escape(_saudacao(assistente))}</b>\n" + cabecalho
    folga = limite - len(cabecalho) - 2

    blocos: list[str] = []
    for posicao, alerta in enumerate(b.prazos):
        prefixo = "⏰ <b>Prazos próximos</b>\n\n" if posicao == 0 else ""
        blocos.append(prefixo + _prazo_telegram(alerta))
    for fonte, numerados in _agrupar(b.itens):
        titulo_grupo = f"{_icone(fonte)} <b>{escape(_nome_fonte(fonte))}</b>"
        for posicao, (numero, ir) in enumerate(numerados):
            prefixo = titulo_grupo + "\n" if posicao == 0 else ""
            # Nunca cortar HTML no meio: se o bloco não cabe, encolhe o texto antes de escapar.
            tamanho = 600
            bloco = prefixo + _item_telegram(numero, ir, tamanho)
            while len(bloco) > folga and tamanho > 0:
                tamanho //= 2
                bloco = prefixo + _item_telegram(numero, ir, tamanho)
            blocos.append(bloco)

    final = [f"⚠️ {escape(a)}" for a in b.avisos]
    if site_url:
        final.append(f'🌐 <a href="{escape(site_url)}">Ver todos os boletins no site</a>')
    final.append(f"<i>{escape(RODAPE)}</i>")
    if assistente:
        final.append(f"— {escape(assistente)} 💚")
    blocos.append("\n".join(final))

    partes: list[str] = []
    atual = cabecalho
    for bloco in blocos:
        candidato = atual + "\n\n" + bloco
        if len(candidato) <= limite:
            atual = candidato
        else:
            partes.append(atual)
            atual = bloco
    partes.append(atual)
    return partes + _partes_semana_telegram(b, limite)


def _partes_semana_telegram(b: Boletim, limite: int) -> list[str]:
    """Resumo semanal em mensagem(ns) separada(s)."""
    if not b.semana:
        return []
    cabecalho = f"🗓️ <b>Resumo da semana passada</b> · {_periodo_semana(b)}\n<i>{_contagem(len(b.semana))}</i>"
    blocos = []
    if b.destaques_semana:
        blocos.append("<b>Destaques</b>\n" + "\n".join(f"• {escape(d)}" for d in b.destaques_semana))
    for fonte, numerados in _agrupar(b.semana):
        linhas = [f"{SEPARADOR}\n{_icone(fonte)} <b>{escape(_nome_fonte(fonte))}</b>"]
        for numero, ir in numerados:
            item = f'{numero}. <a href="{escape(ir.item.link)}">{escape(ir.item.titulo[:300])}</a>'
            if ir.na_pratica:
                item += f"\n   👉 {escape(ir.na_pratica[:250])}"
            linhas.append(item)
        blocos.append("\n".join(linhas))
    partes, atual = [], cabecalho
    for bloco in blocos:
        for pedaco in _quebrar_linhas(bloco, limite - len(cabecalho) - 2):
            candidato = atual + "\n\n" + pedaco
            if len(candidato) <= limite:
                atual = candidato
            else:
                partes.append(atual)
                atual = pedaco
    partes.append(atual)
    return partes


def _quebrar_linhas(bloco: str, limite: int) -> list[str]:
    """Divide um bloco grande entre linhas (cada linha é HTML completo)."""
    if len(bloco) <= limite:
        return [bloco]
    pedacos, atual = [], ""
    for linha in bloco.split("\n"):
        if atual and len(atual) + 1 + len(linha) > limite:
            pedacos.append(atual)
            atual = linha
        else:
            atual = f"{atual}\n{linha}" if atual else linha
    pedacos.append(atual)
    return pedacos


# ---------- e-mail ----------

# Cores da identidade "Claudinha" (as mesmas de site_src/css/radar.css).
TEAL, AMARELO, AMEIXA, VERMELHO = "#0f6f6b", "#fdc546", "#4a2338", "#c9352a"
FONTE_TITULO = "'Baloo 2','Trebuchet MS',Arial,sans-serif"


def _item_email(numero: int, ir: ItemResumido) -> str:
    i = ir.item
    partes = [
        '<tr><td style="padding:14px 24px;border-bottom:1px solid #eceff1">',
        f'<div style="font-size:16px;font-weight:bold;line-height:1.35;color:#1f2933">'
        f'{numero}. <a href="{escape(i.link)}" style="color:#1f2933;text-decoration:none">{escape(i.titulo)}</a></div>',
    ]
    if _mostra_orgao(ir):
        partes.append(f'<div style="font-size:12px;color:#607d8b;margin-top:3px">{escape(i.orgao)}</div>')
    if ir.resumo:
        partes.append(f'<p style="font-size:14px;line-height:1.5;color:#37474f;margin:10px 0 0">{escape(ir.resumo)}</p>')
    if ir.na_pratica:
        partes.append(
            '<div style="background:#e2f2f0;border-radius:4px 14px 14px 14px;padding:10px 14px;margin-top:10px;'
            f'font-size:14px;line-height:1.5;color:#123f3d"><b>Na prática:</b> {escape(ir.na_pratica)}</div>'
        )
    partes.append(
        f'<div style="margin-top:12px"><a href="{escape(i.link)}" style="display:inline-block;background:{TEAL};'
        'color:#ffffff;text-decoration:none;font-size:13px;font-weight:bold;padding:8px 16px;border-radius:99px">'
        "Ler na fonte oficial →</a></div></td></tr>"
    )
    return "".join(partes)


def _topo_email(b: Boletim, assistente: str) -> str:
    foto = ('<td width="96" style="padding:20px 0 20px 24px"><img src="cid:claudinha" width="88" height="88" '
            f'alt="{escape(assistente)}" style="display:block;border-radius:50%"></td>') if assistente else ""
    titulo = f"{escape(_saudacao(assistente))}" if assistente else "Radar DP"
    return (
        f'<tr><td style="background:{AMARELO};color:{AMEIXA}">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{foto}'
        '<td style="padding:20px 24px 20px 18px">'
        f'<div style="font-family:{FONTE_TITULO};font-size:24px;line-height:1.15;font-weight:bold">{titulo}</div>'
        f'<div style="font-size:14px;margin-top:6px">Radar DP · {_br(b.data)}</div></td></tr></table></td></tr>'
    )


def formatar_email(b: Boletim, site_url: str = "", assistente: str = "") -> tuple[str, str, str]:
    n = len(b.itens)
    grupos = _agrupar(b.itens)
    qtd = ("fontes fora do ar" if b.sem_fontes else "sem novidades") if n == 0 else _contagem(n)
    if b.semana:
        qtd += " + resumo da semana"
    assunto = f"Radar DP — {_br(b.data)} ({qtd})"
    if b.prazos:
        assunto += f" · ⏰ {len(b.prazos)} prazo" + ("s" if len(b.prazos) != 1 else "")
    resumo_topo = (f"{_contagem(n)} em {len(grupos)} fonte" + ("s" if len(grupos) != 1 else "")) if n else _sem_itens(b)

    # texto puro (para clientes sem HTML)
    linhas = [_saudacao(assistente) + " com as novidades de hoje.", ""] if assistente else []
    linhas += [f"RADAR DP — {_br(b.data)}", resumo_topo, ""]
    linhas += [f"AVISO: {a}" for a in b.avisos]
    if b.prazos:
        linhas += ["", TITULO_PRAZOS.upper(), "-" * len(TITULO_PRAZOS)]
        for a in b.prazos:
            linhas.append(f"* {a.obrigacao}: vence {_dm(a.vencimento)} ({_contagem_prazo(a)})")
            if a.limite_pratico != a.vencimento:
                linhas.append(f"  {_feriado_local(a)}")
            linhas.append(f"  Base legal: {a.base_legal} — {a.link}")
    for fonte, numerados in grupos:
        linhas += ["", _nome_fonte(fonte).upper(), "-" * len(_nome_fonte(fonte))]
        for numero, ir in numerados:
            linhas.append(f"{numero}. {ir.item.titulo}")
            if _mostra_orgao(ir):
                linhas.append(f"   {ir.item.orgao}")
            if ir.resumo:
                linhas.append(f"   {ir.resumo}")
            if ir.na_pratica:
                linhas.append(f"   Na prática: {ir.na_pratica}")
            linhas += [f"   Fonte oficial: {ir.item.link}", ""]
    if b.semana:
        titulo_sem = f"RESUMO DA SEMANA PASSADA ({_periodo_semana(b)})"
        linhas += ["", titulo_sem, "=" * len(titulo_sem)]
        linhas += [f"* {d}" for d in b.destaques_semana]
        for fonte, numerados in _agrupar(b.semana):
            linhas += ["", _nome_fonte(fonte).upper()]
            for numero, ir in numerados:
                linhas.append(f"{numero}. {ir.item.titulo} — {ir.item.link}")
                if ir.na_pratica:
                    linhas.append(f"   Na prática: {ir.na_pratica}")
        linhas.append("")
    if site_url:
        linhas.append(f"Todos os boletins: {site_url}")
    linhas.append(RODAPE)
    if assistente:
        linhas.append(f"— {assistente}")
    texto = "\n".join(linhas)

    # HTML (tabelas e CSS inline: é o que os clientes de e-mail entendem)
    corpo = []
    for a in b.avisos:
        corpo.append(
            '<tr><td style="padding:0 24px 12px"><div style="background:#fff4e5;border-left:4px solid #f59e0b;'
            f'padding:8px 12px;font-size:13px;color:#7a4b00">⚠️ {escape(a)}</div></td></tr>'
        )
    if b.prazos:
        itens_prazo = "".join(
            '<li style="margin:6px 0">'
            f"<b>{escape(a.obrigacao)}</b>: vence {_dm(a.vencimento)} ({_contagem_prazo(a)})"
            + (f'<br><span style="color:#b45309">{escape(_feriado_local(a))}</span>' if a.limite_pratico != a.vencimento else "")
            + f'<br><span style="font-size:12px;color:#6b5a2a">Base legal: {escape(a.base_legal)} · '
            f'<a href="{escape(a.link)}" style="color:#6b5a2a">fonte oficial</a></span></li>'
            for a in b.prazos
        )
        corpo.append(
            '<tr><td style="padding:0 24px 12px"><div style="background:#fff8e1;border-left:4px solid #f59e0b;'
            'padding:10px 14px;font-size:14px;color:#3e2f00">'
            f'<div style="font-size:16px;font-weight:bold">{TITULO_PRAZOS}</div>'
            f'<ul style="margin:6px 0 0;padding-left:18px;line-height:1.45">{itens_prazo}</ul></div></td></tr>'
        )
    if not grupos:
        corpo.append(f'<tr><td style="padding:16px 24px;font-size:15px;color:#37474f">{_sem_itens(b)}</td></tr>')
    for fonte, numerados in grupos:
        corpo.append(
            f'<tr><td style="padding:18px 24px 6px;border-bottom:2px solid {TEAL}">'
            f'<span style="font-size:18px">{_icone(fonte)}</span>&nbsp;'
            f'<span style="font-size:17px;font-weight:bold;color:{TEAL}">{escape(_nome_fonte(fonte))}</span></td></tr>'
        )
        corpo += [_item_email(numero, ir) for numero, ir in numerados]
    if b.semana:
        corpo.append(
            f'<tr><td style="padding:22px 24px 10px;background:#eaf5f4;border-top:3px solid {TEAL}">'
            f'<div style="font-size:18px;font-weight:bold;color:{TEAL}">🗓️ Resumo da semana passada</div>'
            f'<div style="font-size:13px;color:#546e7a;margin-top:2px">{_periodo_semana(b)} · {_contagem(len(b.semana))}</div>'
            + ("<ul style=\"margin:10px 0 0;padding-left:20px;font-size:14px;color:#1f2933;line-height:1.5\">"
               + "".join(f"<li>{escape(d)}</li>" for d in b.destaques_semana) + "</ul>" if b.destaques_semana else "")
            + "</td></tr>"
        )
        for fonte, numerados in _agrupar(b.semana):
            itens_html = "".join(
                f'<li style="margin:6px 0"><a href="{escape(ir.item.link)}" style="color:#1f2933">{escape(ir.item.titulo)}</a>'
                + (f'<br><span style="font-size:13px;color:#0f6f6b">👉 {escape(ir.na_pratica)}</span>' if ir.na_pratica else "")
                + "</li>"
                for _, ir in numerados
            )
            corpo.append(
                f'<tr><td style="padding:8px 24px 4px;background:#eaf5f4">'
                f'<div style="font-size:15px;font-weight:bold;color:{TEAL}">{_icone(fonte)} {escape(_nome_fonte(fonte))}</div>'
                f'<ol style="margin:4px 0 8px;padding-left:20px;font-size:14px">{itens_html}</ol></td></tr>'
            )
    link_site = (
        f'<p style="margin:0 0 14px"><a href="{escape(site_url)}" style="display:inline-block;background:{VERMELHO};color:#ffffff;'
        'text-decoration:none;font-size:15px;font-weight:bold;padding:12px 22px;border-radius:99px">Ver tudo no site</a></p>'
        if site_url else ""
    )
    html = (
        '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;padding:0;background:#dcebea;font-family:Arial,Helvetica,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#dcebea;padding:20px 0">'
        '<tr><td align="center">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" '
        'style="max-width:640px;width:100%;background:#ffffff;border-radius:14px;overflow:hidden">'
        + _topo_email(b, assistente)
        + f'<tr><td style="padding:16px 24px 12px;font-size:15px;font-weight:bold;color:#37474f">{resumo_topo}</td></tr>'
        + "".join(corpo)
        + '<tr><td style="padding:18px 24px;background:#fafafa;font-size:12px;color:#78909c;line-height:1.5">'
        f"{link_site}{escape(RODAPE)}<br>Não envie dados pessoais de funcionários para o bot."
        + (f"<br><br>— {escape(assistente)} 💚" if assistente else "")
        + "</td></tr>"
        "</table></td></tr></table></body></html>"
    )
    return assunto, texto, html


# ---------- site (Markdown) ----------

def _md_escape(texto: str) -> str:
    return re.sub(r"([\[\]\\*_`])", lambda m: "\\" + m.group(1), texto)


def formatar_markdown(b: Boletim) -> str:
    linhas = [f"# Boletim de {_br(b.data)}", ""]
    if b.prazos:
        linhas += [f"## {TITULO_PRAZOS}", ""]
        for a in b.prazos:
            extra = f" {_feriado_local(a)}" if a.limite_pratico != a.vencimento else ""
            linhas.append(f"- **{_md_escape(a.obrigacao)}**: vence {_dm(a.vencimento)} ({_contagem_prazo(a)}).{extra} "
                          f"Base legal: [{_md_escape(a.base_legal)}]({a.link})")
        linhas.append("")
    if not b.itens:
        linhas += [_sem_itens(b), ""]
    for ir in b.itens:
        i = ir.item
        linhas += [f"## [{_md_escape(i.titulo)}]({i.link})", "", f"*{_md_escape(i.orgao)}*", ""]
        if ir.resumo:
            linhas += [_md_escape(ir.resumo), ""]
        if ir.na_pratica:
            linhas += [f"**Na prática:** {_md_escape(ir.na_pratica)}", ""]
    for a in b.avisos:
        linhas += [f"!!! warning \"Aviso\"\n    {a}", ""]
    if b.semana:
        linhas += [f"## Resumo da semana passada ({_periodo_semana(b)})", ""]
        if b.destaques_semana:
            linhas += [f"- {_md_escape(d)}" for d in b.destaques_semana] + [""]
        for fonte, numerados in _agrupar(b.semana):
            linhas += [f"### {_nome_fonte(fonte)}", ""]
            for numero, ir in numerados:
                pratica = f" — {_md_escape(ir.na_pratica)}" if ir.na_pratica else ""
                linhas.append(f"{numero}. [{_md_escape(ir.item.titulo)}]({ir.item.link}){pratica}")
            linhas.append("")
    linhas += ["---", "", f"*{RODAPE}*", ""]
    return "\n".join(linhas)
