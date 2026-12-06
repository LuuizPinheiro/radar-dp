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


# ---------- Telegram (HTML) ----------

def _item_telegram(ir: ItemResumido, max_resumo: int = 600) -> str:
    i = ir.item
    linhas = [f'<b><a href="{escape(i.link)}">{escape(i.titulo[:300])}</a></b>', f"<i>{escape(i.orgao[:150])}</i>"]
    if ir.resumo and max_resumo > 0:
        linhas.append(escape(ir.resumo[:max_resumo]))
    if ir.na_pratica and max_resumo > 0:
        linhas.append(f"Na prática: {escape(ir.na_pratica[:max_resumo // 2])}")
    return "\n".join(linhas)


def formatar_telegram(b: Boletim, limite: int = LIMITE_TELEGRAM) -> list[str]:
    cabecalho = f"📋 <b>Radar DP — {_br(b.data)}</b>"
    blocos = []
    for ir in b.itens:
        # Nunca cortar HTML no meio: se o bloco não cabe, encolhe o texto antes de escapar.
        tamanho = 600
        bloco = _item_telegram(ir, tamanho)
        while len(bloco) > limite - len(cabecalho) - 2 and tamanho > 0:
            tamanho //= 2
            bloco = _item_telegram(ir, tamanho)
        blocos.append(bloco)
    blocos = blocos or [SEM_NOVIDADES]
    final = "\n".join(f"⚠️ {escape(a)}" for a in b.avisos)
    final = (final + "\n\n" if final else "") + f"<i>{escape(RODAPE)}</i>"
    blocos.append(final)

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

def formatar_email(b: Boletim) -> tuple[str, str, str]:
    n = len(b.itens)
    qtd = "sem novidades" if n == 0 else f"{n} novidade" + ("s" if n > 1 else "")
    assunto = f"Radar DP — {_br(b.data)} ({qtd})"

    texto_itens, html_itens = [], []
    for ir in b.itens:
        i = ir.item
        t = [i.titulo, i.orgao]
        h = [f'<h3 style="margin:16px 0 4px"><a href="{escape(i.link)}">{escape(i.titulo)}</a></h3>',
             f'<div style="color:#555">{escape(i.orgao)}</div>']
        if ir.resumo:
            t.append(ir.resumo)
            h.append(f"<p>{escape(ir.resumo)}</p>")
        if ir.na_pratica:
            t.append(f"Na prática: {ir.na_pratica}")
            h.append(f"<p><b>Na prática:</b> {escape(ir.na_pratica)}</p>")
        t.append(i.link)
        texto_itens.append("\n".join(t))
        html_itens.append("\n".join(h))

    corpo_txt = "\n\n".join(texto_itens) if texto_itens else SEM_NOVIDADES
    avisos_txt = "\n".join(f"Aviso: {a}" for a in b.avisos)
    texto = "\n\n".join(p for p in [f"Radar DP — {_br(b.data)}", corpo_txt, avisos_txt, RODAPE] if p)

    corpo_html = "\n".join(html_itens) if html_itens else f"<p>{SEM_NOVIDADES}</p>"
    avisos_html = "".join(f"<p>⚠️ {escape(a)}</p>" for a in b.avisos)
    html = (
        '<html><body style="font-family:Arial,sans-serif;max-width:680px">'
        f"<h2>📋 Radar DP — {_br(b.data)}</h2>{corpo_html}{avisos_html}"
        f'<hr><p style="color:#777;font-size:12px">{escape(RODAPE)}</p></body></html>'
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
