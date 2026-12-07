"""Montagem, persistência e formatação do boletim (Telegram, e-mail, site)."""
from __future__ import annotations

import json
import re
from datetime import date
from html import escape
from pathlib import Path

from radar_dp.modelos import Boletim, ItemResumido

RODAPE = "Informativo, não substitui a publicação oficial nem orientação jurídica."
SEM_NOVIDADES = "Sem novidades relevantes hoje."
LIMITE_TELEGRAM = 4096


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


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


# ---------- Telegram (HTML) ----------

SEPARADOR = "━━━━━━━━━━━━━━━"


def _item_telegram(numero: int, ir: ItemResumido, max_resumo: int = 600) -> str:
    i = ir.item
    linhas = [f'<b>{numero}. <a href="{escape(i.link)}">{escape(i.titulo[:300])}</a></b>']
    if _mostra_orgao(ir):
        linhas.append(f"<i>{escape(i.orgao[:150])}</i>")
    if ir.resumo and max_resumo > 0:
        linhas.append(f"📝 {escape(ir.resumo[:max_resumo])}")
    if ir.na_pratica and max_resumo > 0:
        linhas.append(f"👉 <b>Na prática:</b> {escape(ir.na_pratica[:max_resumo // 2])}")
    return "\n".join(linhas)


def _saudacao(assistente: str) -> str:
    return f"Bom dia! Aqui é a {assistente}"


def formatar_telegram(b: Boletim, limite: int = LIMITE_TELEGRAM, site_url: str = "",
                      assistente: str = "") -> list[str]:
    n = len(b.itens)
    subtitulo = f"{_contagem(n)} para o DP hoje" if n else SEM_NOVIDADES
    cabecalho = f"📋 <b>Radar DP</b> · {_br(b.data)}\n<i>{subtitulo}</i>"
    if assistente:
        cabecalho = f"☀️ <b>{escape(_saudacao(assistente))}</b>\n" + cabecalho
    folga = limite - len(cabecalho) - 2

    blocos: list[str] = []
    for fonte, numerados in _agrupar(b.itens):
        titulo_grupo = f"{SEPARADOR}\n{_icone(fonte)} <b>{escape(_nome_fonte(fonte))}</b>"
        for posicao, (numero, ir) in enumerate(numerados):
            prefixo = titulo_grupo + "\n\n" if posicao == 0 else ""
            # Nunca cortar HTML no meio: se o bloco não cabe, encolhe o texto antes de escapar.
            tamanho = 600
            bloco = prefixo + _item_telegram(numero, ir, tamanho)
            while len(bloco) > folga and tamanho > 0:
                tamanho //= 2
                bloco = prefixo + _item_telegram(numero, ir, tamanho)
            blocos.append(bloco)

    final = [SEPARADOR] if blocos else []
    final += [f"⚠️ {escape(a)}" for a in b.avisos]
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
    return partes


# ---------- e-mail ----------

VERDE = "#1b5e20"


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
            '<div style="background:#e8f5e9;border-left:4px solid #2e7d32;padding:8px 12px;margin-top:10px;'
            f'font-size:14px;color:#1b3d1f"><b>👉 Na prática:</b> {escape(ir.na_pratica)}</div>'
        )
    partes.append(
        f'<div style="margin-top:12px"><a href="{escape(i.link)}" style="display:inline-block;background:{VERDE};'
        'color:#ffffff;text-decoration:none;font-size:13px;padding:7px 14px;border-radius:4px">'
        "Ler na fonte oficial →</a></div></td></tr>"
    )
    return "".join(partes)


def formatar_email(b: Boletim, site_url: str = "", assistente: str = "") -> tuple[str, str, str]:
    n = len(b.itens)
    grupos = _agrupar(b.itens)
    qtd = "sem novidades" if n == 0 else _contagem(n)
    assunto = f"Radar DP — {_br(b.data)} ({qtd})"
    resumo_topo = (f"{_contagem(n)} em {len(grupos)} fonte" + ("s" if len(grupos) != 1 else "")) if n else SEM_NOVIDADES

    # texto puro (para clientes sem HTML)
    linhas = [_saudacao(assistente) + " com as novidades de hoje.", ""] if assistente else []
    linhas += [f"RADAR DP — {_br(b.data)}", resumo_topo, ""]
    linhas += [f"AVISO: {a}" for a in b.avisos]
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
    if not grupos:
        corpo.append(f'<tr><td style="padding:16px 24px;font-size:15px;color:#37474f">{SEM_NOVIDADES}</td></tr>')
    for fonte, numerados in grupos:
        corpo.append(
            f'<tr><td style="padding:18px 24px 6px;border-bottom:2px solid {VERDE}">'
            f'<span style="font-size:18px">{_icone(fonte)}</span>&nbsp;'
            f'<span style="font-size:17px;font-weight:bold;color:{VERDE}">{escape(_nome_fonte(fonte))}</span></td></tr>'
        )
        corpo += [_item_email(numero, ir) for numero, ir in numerados]
    link_site = (
        f'<p style="margin:0 0 8px"><a href="{escape(site_url)}" style="color:{VERDE}">Ver todos os boletins no site</a></p>'
        if site_url else ""
    )
    html = (
        '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"></head>'
        '<body style="margin:0;padding:0;background:#f4f6f8;font-family:Arial,Helvetica,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f8;padding:20px 0">'
        '<tr><td align="center">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" '
        'style="max-width:640px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden">'
        f'<tr><td style="background:{VERDE};padding:20px 24px;color:#ffffff">'
        f'<div style="font-size:22px;font-weight:bold">📋 Radar DP</div>'
        f'<div style="font-size:14px;opacity:.9;margin-top:4px">{_br(b.data)} · '
        "Novidades trabalhistas e previdenciárias para o DP</div></td></tr>"
        + (f'<tr><td style="padding:18px 24px 0;font-size:16px;color:#1f2933">☀️ {escape(_saudacao(assistente))} '
           "com as novidades de hoje.</td></tr>" if assistente else "")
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
    if not b.itens:
        linhas += [SEM_NOVIDADES, ""]
    for ir in b.itens:
        i = ir.item
        linhas += [f"## [{_md_escape(i.titulo)}]({i.link})", "", f"*{_md_escape(i.orgao)}*", ""]
        if ir.resumo:
            linhas += [_md_escape(ir.resumo), ""]
        if ir.na_pratica:
            linhas += [f"**Na prática:** {_md_escape(ir.na_pratica)}", ""]
    for a in b.avisos:
        linhas += [f"!!! warning \"Aviso\"\n    {a}", ""]
    linhas += ["---", "", f"*{RODAPE}*", ""]
    return "\n".join(linhas)
