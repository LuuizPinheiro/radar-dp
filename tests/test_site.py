from datetime import date

from radar_dp.boletim import salvar
from radar_dp.modelos import Boletim, ItemBruto, ItemResumido
from radar_dp.site import gerar_site


def boletim(d):
    item = ItemBruto("DOU", f"Portaria de {d.isoformat()}", "MTE", d, "https://fonte/x", "")
    return Boletim(d, [ItemResumido(item, "r", "p")], [])


def test_gera_paginas(tmp_path):
    salvar(boletim(date(2026, 12, 4)), tmp_path / "b")
    salvar(boletim(date(2026, 12, 7)), tmp_path / "b")
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert "Portaria de 2026-12-07" in (tmp_path / "s/boletins/2026-12-07.md").read_text("utf-8")
    assert (tmp_path / "s/boletins/2026-12-04.md").exists()
    arq = (tmp_path / "s/arquivo.md").read_text("utf-8")
    assert arq.index("07/12/2026") < arq.index("04/12/2026")
    assert "boletins/2026-12-04.md" in arq
    inicio = (tmp_path / "s/index.md").read_text("utf-8")
    assert "Portaria de 2026-12-07" in inicio and "arquivo.md" in inicio


def test_nao_mexe_no_sobre(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s/sobre.md").write_text("meu texto", encoding="utf-8")
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert (tmp_path / "s/sobre.md").read_text("utf-8") == "meu texto"
    assert "Ainda não há boletins" in (tmp_path / "s/index.md").read_text("utf-8")
