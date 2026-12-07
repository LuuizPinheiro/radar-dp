"""Casos de vencimento compartilhados com o bot (workers/bot/test/prazos-calculo.test.ts)."""
import json
from datetime import date
from pathlib import Path

import holidays

from radar_dp.prazos.calculo import proximos_vencimentos
from radar_dp.prazos.calendario import Calendario
from radar_dp.prazos.regras import _montar

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "vencimentos.json").read_text(encoding="utf-8"))


def test_vencimentos_compartilhados():
    cal = Calendario()
    assert len(FIXTURE["casos"]) >= 20
    for caso in FIXTURE["casos"]:
        venc = proximos_vencimentos(_montar(caso["regra"]), date.fromisoformat(caso["a_partir"]), caso["n"], cal)
        assert [d.isoformat() for d in venc] == caso["esperado"], caso["regra"]["id"]


def test_feriados_do_fixture_sao_os_do_holidays():
    esperado = sorted(d.isoformat() for ano in range(2026, 2031) for d in holidays.Brazil(years=ano))
    assert FIXTURE["feriados"] == esperado
