"""Gera as páginas Markdown do site (MkDocs) a partir dos boletins salvos."""
from __future__ import annotations

from pathlib import Path

from radar_dp.boletim import _datas_salvas, carregar, formatar_markdown


def gerar_site(pasta_boletins: Path, pasta_site: Path) -> None:
    pasta_site = Path(pasta_site)
    (pasta_site / "boletins").mkdir(parents=True, exist_ok=True)
    datas = _datas_salvas(pasta_boletins)

    for d in datas:
        b = carregar(d, pasta_boletins)
        (pasta_site / "boletins" / f"{d.isoformat()}.md").write_text(formatar_markdown(b), encoding="utf-8")

    linhas = ["# Arquivo de boletins", ""]
    linhas += [f"- [{d.strftime('%d/%m/%Y')}](boletins/{d.isoformat()}.md)" for d in reversed(datas)]
    (pasta_site / "arquivo.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")

    if datas:
        ultimo = formatar_markdown(carregar(datas[-1], pasta_boletins))
        inicio = ultimo + "\n[Ver boletins anteriores](arquivo.md)\n"
    else:
        inicio = "# Radar DP\n\nAinda não há boletins publicados.\n"
    (pasta_site / "index.md").write_text(inicio, encoding="utf-8")
