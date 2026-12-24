"""Gera as páginas Markdown do site (MkDocs) a partir dos boletins salvos e das regras de prazos."""
from __future__ import annotations

import argparse
import json
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import holidays
from pathlib import Path

from radar_dp.boletim import _datas_salvas, _md_escape, carregar, formatar_markdown
from radar_dp.pagina_inicial import PROXIMOS_NA_CAPA, Proximo, pagina_inicial
from radar_dp.prazos.calculo import proximos_vencimentos
from radar_dp.prazos.calendario import Calendario
from radar_dp.prazos.regras import Regra, carregar_regras

log = logging.getLogger("radar_dp")

MESES_CALENDARIO = 6
BOLETINS_API = 30   # boletins no api/boletins.json
DIAS_API_PRAZOS = 60
ANOS_API_FERIADOS = 3  # além do ano corrente
AJUSTES = {
    "antecipa": "em dia não útil, antecipa para o dia útil anterior",
    "prorroga": "em dia não útil, prorroga para o próximo dia útil",
    "nenhum": "",
}
ESFERAS = [("governo", "Governo"), ("empregador", "Empregador")]


def gerar_site(pasta_boletins: Path, pasta_site: Path, regras_path: Path | None = None,
               cal: Calendario | None = None, hoje: date | None = None, assistente: str = "") -> None:
    pasta_site = Path(pasta_site)
    (pasta_site / "boletins").mkdir(parents=True, exist_ok=True)
    datas = _datas_salvas(pasta_boletins)

    for d in datas:
        b = carregar(d, pasta_boletins)
        (pasta_site / "boletins" / f"{d.isoformat()}.md").write_text(formatar_markdown(b), encoding="utf-8")

    linhas = ["# Arquivo de boletins", ""]
    linhas += [f"- [{d.strftime('%d/%m/%Y')}](boletins/{d.isoformat()}.md)" for d in reversed(datas)]
    (pasta_site / "arquivo.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")

    hoje = hoje or date.today()
    cal = cal or Calendario()
    ultimo = carregar(datas[-1], pasta_boletins) if datas else None
    proximos = _proximos_da_capa(Path(regras_path), cal, hoje) if regras_path is not None else []
    (pasta_site / "index.md").write_text(pagina_inicial(ultimo, assistente, proximos), encoding="utf-8")

    _gerar_api_boletins(pasta_boletins, pasta_site, datas, hoje)
    _gerar_api_feriados(pasta_site, hoje)
    if regras_path is not None:
        _gerar_prazos(Path(regras_path), pasta_site, cal, hoje)


# ---------- API (JSON estático lido pelo bot do Telegram) ----------

def _gravar_json(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def _gerar_api_boletins(pasta_boletins: Path, pasta_site: Path, datas: list[date], hoje: date) -> None:
    boletins = []
    for d in list(reversed(datas))[:BOLETINS_API]:
        b = carregar(d, pasta_boletins)
        boletins.append({
            "data": d.isoformat(),
            "itens": [{"titulo": ir.item.titulo, "orgao": ir.item.orgao, "fonte": ir.item.fonte,
                       "link": ir.item.link, "resumo": ir.resumo, "na_pratica": ir.na_pratica}
                      for ir in b.itens],
            "avisos": list(b.avisos),
            "sem_fontes": b.sem_fontes,
            "prazos": [a.to_dict() for a in b.prazos],
        })
    _gravar_json(pasta_site / "api" / "boletins.json", {"gerado_em": hoje.isoformat(), "boletins": boletins})


def _gerar_api_feriados(pasta_site: Path, hoje: date) -> None:
    """Feriados nacionais (os mesmos do Calendario) para o bot calcular vencimentos."""
    anos = range(hoje.year, hoje.year + ANOS_API_FERIADOS + 1)
    nacionais = sorted(d.isoformat() for ano in anos for d in holidays.Brazil(years=ano))
    _gravar_json(pasta_site / "api" / "feriados.json", {"gerado_em": hoje.isoformat(), "nacionais": nacionais})


def _gerar_api_prazos(regras: list[Regra], pasta_site: Path, cal: Calendario, hoje: date) -> None:
    limite = hoje + timedelta(days=DIAS_API_PRAZOS)
    proximos = []
    for r in regras:
        if r.validado:
            for d in proximos_vencimentos(r, hoje, 5, cal):
                if d <= limite:
                    proximos.append({"data": d.isoformat(), "obrigacao": r.obrigacao,
                                     "base_legal": r.base_legal, "link": r.link})
    proximos.sort(key=lambda p: (p["data"], p["obrigacao"]))
    _gravar_json(pasta_site / "api" / "prazos.json", {
        "gerado_em": hoje.isoformat(),
        "proximos": proximos,
        "em_revisao": sum(1 for r in regras if not r.validado),
    })


# ---------- prazos ----------

def _proximos_da_capa(regras_path: Path, cal: Calendario, hoje: date) -> list[Proximo]:
    """Próximos vencimentos validados; regra com erro não derruba a capa (a página de prazos avisa)."""
    try:
        regras = [r for r in carregar_regras(regras_path) if r.validado]
        proximos = [(d, r.obrigacao) for r in regras for d in proximos_vencimentos(r, hoje, 2, cal)]
    except Exception as erro:
        log.error("Capa sem prazos: %s", erro)
        return []
    return sorted(proximos)[:PROXIMOS_NA_CAPA]


TITULO_CAL = "# Calendário de prazos"
TITULO_REV = "# Prazos em revisão"


def _gerar_prazos(regras_path: Path, pasta_site: Path, cal: Calendario, hoje: date) -> None:
    if not regras_path.exists():
        msg = "Calendário de prazos ainda não configurado (falta o arquivo `data/prazos.yaml`)."
        cal_md, rev_md = f"{TITULO_CAL}\n\n{msg}\n", f"{TITULO_REV}\n\n{msg}\n"
    else:
        try:
            regras = carregar_regras(regras_path)
            cal_md, rev_md = _calendario_md(regras, cal, hoje), _revisao_md(regras, cal, hoje)
            _gerar_api_prazos(regras, pasta_site, cal, hoje)
        except Exception as erro:
            log.error("Falha ao gerar as páginas de prazos: %s", erro)
            msg = "Calendário de prazos indisponível no momento (erro nas regras; veja o log do workflow)."
            cal_md, rev_md = f"{TITULO_CAL}\n\n{msg}\n", f"{TITULO_REV}\n\n{msg}\n"
    (pasta_site / "prazos.md").write_text(cal_md, encoding="utf-8")
    (pasta_site / "prazos-em-revisao.md").write_text(rev_md, encoding="utf-8")


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _limite(hoje: date) -> date:
    mes = hoje.month + MESES_CALENDARIO
    ano = hoje.year + (mes - 1) // 12
    return date(ano, (mes - 1) % 12 + 1, 1)


def _calendario_md(regras: list[Regra], cal: Calendario, hoje: date) -> str:
    linhas = [TITULO_CAL, "",
              f"Vencimentos dos próximos {MESES_CALENDARIO} meses, só das regras já validadas. "
              "Informativo, confira sempre a fonte oficial.", ""]
    limite = _limite(hoje)
    eventos: list[tuple[date, Regra]] = []
    for r in regras:
        if r.validado:
            eventos += [(d, r) for d in proximos_vencimentos(r, hoje, 12, cal) if d < limite]
    if not eventos:
        linhas += ["Nenhum prazo validado ainda. Veja [Prazos em revisão](prazos-em-revisao.md).", ""]
        return "\n".join(linhas)
    linhas += ["| Data | Obrigação | Base legal |", "|---|---|---|"]
    for d, r in sorted(eventos, key=lambda e: (e[0], e[1].obrigacao)):
        linhas.append(f"| {_br(d)} | {_md_escape(r.obrigacao)} | [{_md_escape(r.base_legal)}]({r.link}) |")
    linhas.append("")
    return "\n".join(linhas)


def _descricao(r: Regra) -> str:
    p = r.parametros
    if r.tipo == "mensal_dia":
        base = f"Dia {p['dia']} de cada mês"
    elif r.tipo == "mensal_n_dia_util":
        sabado = " (sábado conta como dia útil)" if r.dias_uteis == "salario" else ""
        base = f"{p['n']}º dia útil de cada mês{sabado}"
    elif r.tipo == "mensal_ultimo_dia_util":
        base = "Último dia útil de cada mês"
    elif r.tipo == "anual":
        base = f"Todo ano em {p['dia']:02d}/{p['mes']:02d}"
    elif r.tipo == "datas":
        base = "Datas publicadas em ato oficial"
    else:
        return "Regra de referência (depende de cada caso)"
    ajuste = AJUSTES.get(r.ajuste, "")
    return f"{base}; {ajuste}" if ajuste else base


def _revisao_md(regras: list[Regra], cal: Calendario, hoje: date) -> str:
    linhas = [TITULO_REV, "",
              "!!! info \"Como usar esta página\"",
              "    Confira cada regra na fonte oficial. Só as validadas geram alerta.", ""]
    for esfera, titulo in ESFERAS:
        do_grupo = [r for r in regras if r.esfera == esfera]
        if not do_grupo:
            continue
        linhas += [f"## {titulo}", ""]
        for r in do_grupo:
            status = "✅ validada" if r.validado else "🕵️ a validar"
            linhas += [f"### {_md_escape(r.obrigacao)}", "",
                       f"- **Situação:** {status}",
                       f"- **Regra:** {_descricao(r)}",
                       f"- **Base legal:** [{_md_escape(r.base_legal)}]({r.link})"]
            if r.observacao:
                linhas.append(f"- **Observação:** {_md_escape(r.observacao)}")
            if r.tipo == "informativo":
                proximos = "sem data calculada"
            else:
                datas = proximos_vencimentos(r, hoje, 3, cal)
                if datas:
                    proximos = ", ".join(_br(d) for d in datas)
                elif r.tipo == "datas":
                    proximos = "datas ainda não publicadas"
                else:
                    proximos = "nenhum nos próximos meses"
            linhas += [f"- **Próximos vencimentos:** {proximos}", ""]
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    """Só remonta o site (workflow "Site"): não coleta nem envia boletim."""
    from radar_dp.config import carregar_config

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Gera as páginas do site a partir dos dados salvos.")
    parser.add_argument("--raiz", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    config = carregar_config(args.raiz / "config.yaml")
    try:
        cal = Calendario(config.uf, config.feriados_locais)
    except ValueError as erro:
        log.error("Feriados locais ignorados: %s", erro)
        cal = Calendario(config.uf)
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    gerar_site(args.raiz / "data" / "boletins", args.raiz / "site_src",
               regras_path=args.raiz / "data" / "prazos.yaml", cal=cal, hoje=hoje, assistente=config.assistente)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
