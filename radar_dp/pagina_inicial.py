"""Página inicial do site: a Claudinha apresenta o boletim do dia (HTML dentro do Markdown)."""
from __future__ import annotations

from datetime import date
from html import escape

from radar_dp.boletim import RODAPE, _contagem, _contagem_prazo, _dm, _feriado_local, _nome_fonte, _periodo_semana
from radar_dp.modelos import AlertaPrazo, Boletim, ItemResumido

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
PROXIMOS_NA_CAPA = 5

Proximo = tuple[date, str]  # (vencimento, obrigação), só de regras validadas


def _chamada(b: Boletim | None) -> tuple[str, str]:
    """(texto do topo, imagem). Nunca diz "sem novidades" quando as fontes é que falharam."""
    if b is None:
        return "Ainda não há boletins publicados.", "acenando"
    quando = f"{DIAS[b.data.weekday()]}, {_dm(b.data)}"
    if b.itens:
        verbo = "Separei" if len(b.itens) > 1 else "Achei"
        return f"{verbo} {_contagem(len(b.itens))} para o DP no boletim de {quando}.", "lendo"
    if b.sem_fontes:
        return f"No boletim de {quando}, não consegui consultar as fontes oficiais.", "ouvindo"
    return f"Sem novidades relevantes no boletim de {quando}.", "calendario" if b.prazos else "acenando"


def _topo(b: Boletim | None, assistente: str) -> str:
    texto, imagem = _chamada(b)
    nome = f"Oi! Eu sou a {assistente}." if assistente else "Radar DP"
    return (
        '<header class="rdp-topo">'
        f'<img src="img/claudinha-{imagem}.jpg" width="640" height="640" alt="{escape(assistente or "Radar DP")}">'
        f"<div><h1>{escape(nome)}</h1><p>{escape(texto)}</p>"
        '<p class="rdp-acoes"><a class="rdp-botao" href="prazos/">Ver os prazos</a>'
        '<a class="rdp-link" href="arquivo/">Boletins anteriores</a></p></div></header>'
    )


def _novidade(ir: ItemResumido) -> str:
    i = ir.item
    orgao = f", {escape(i.orgao)}" if i.orgao and i.orgao != i.fonte else ""
    resumo = f"<p>{escape(ir.resumo)}</p>" if ir.resumo else ""
    pratica = f'<p class="rdp-pratica"><b>Na prática</b> {escape(ir.na_pratica)}</p>' if ir.na_pratica else ""
    return (f'<article><small>{escape(_nome_fonte(i.fonte))}{orgao}</small>'
            f'<h2><a href="{escape(i.link)}">{escape(i.titulo)}</a></h2>{resumo}{pratica}</article>')


def _alerta(a: AlertaPrazo) -> str:
    extra = f" {escape(_feriado_local(a))}" if a.limite_pratico != a.vencimento else ""
    return (f'<li><a href="{escape(a.link)}">{escape(a.obrigacao)}</a>: vence {_dm(a.vencimento)} '
            f"({_contagem_prazo(a)}).{extra}</li>")


def _lateral(proximos: list[Proximo] | None) -> str:
    if proximos:
        lista = "".join(
            f'<li><span class="rdp-dia"><b>{d.day:02d}</b>{MESES[d.month - 1]}</span><span>{escape(nome)}</span></li>'
            for d, nome in proximos[:PROXIMOS_NA_CAPA])
        corpo = f'<ul>{lista}</ul><p><a href="prazos/">Calendário completo</a></p>'
    else:
        corpo = ('<p>Nenhum prazo validado ainda.</p>'
                 '<p><a href="prazos-em-revisao/">Ver os prazos em revisão</a></p>')
    return f'<aside class="rdp-prazos"><h2>Não deixe passar</h2>{corpo}</aside>'


def pagina_inicial(b: Boletim | None, assistente: str = "", proximos: list[Proximo] | None = None) -> str:
    partes = []
    if b is not None:
        if b.prazos:
            partes.append(f'<div class="rdp-alerta"><b>Prazos próximos</b><ul>{"".join(map(_alerta, b.prazos))}</ul></div>')
        partes += [_novidade(ir) for ir in b.itens]
        if not b.itens:
            partes.append("<p>Quando sair algo que mexe com o DP, aparece aqui.</p>")
        pagina = f"boletins/{b.data.isoformat()}/"
        if b.semana:
            partes.append(f'<p class="rdp-semana">Também tem o <a href="{pagina}">resumo da semana passada</a> '
                          f"({_periodo_semana(b)}), com {_contagem(len(b.semana))}.</p>")
        if b.avisos:
            avisos = "".join(f"<li>{escape(a)}</li>" for a in b.avisos)
            partes.append(f'<details class="rdp-avisos"><summary>Avisos deste boletim ({len(b.avisos)})</summary>'
                          f"<ul>{avisos}</ul></details>")
    html = (f'<div class="rdp">{_topo(b, assistente)}<div class="rdp-corpo"><div class="rdp-lista">{"".join(partes)}</div>'
            f"{_lateral(proximos)}</div></div>")
    # "title" evita o nome do arquivo na aba; o "hide" tira os menus laterais só da capa.
    return ("---\ntitle: Início\nhide:\n  - navigation\n  - toc\n---\n\n"
            f"{html}\n\n[Ver boletins anteriores](arquivo.md)\n\n*{RODAPE}*\n")
