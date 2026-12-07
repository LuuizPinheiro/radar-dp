"""O arquivo que o bot grava (workers/bot/test/fixtures/prazos-saida.yaml) carrega no Python."""
from pathlib import Path

from radar_dp.prazos.regras import carregar_regras

SAIDA = Path(__file__).parent.parent / "workers" / "bot" / "test" / "fixtures" / "prazos-saida.yaml"


def test_saida_do_bot_carrega():
    regras = {r.id: r for r in carregar_regras(SAIDA)}
    assert regras["vale-transporte-entrega"].validado is True
    assert regras["vale-transporte-entrega"].dias_uteis == "salario"
    assert regras["fgts-digital"].validado is True and regras["fgts-digital"].observacao == ""
    assert regras["salario"].parametros == {"n": 6}
    assert "ferias" not in regras
    assert regras["no"].obrigacao == "No  colado de PDF"
    assert regras["no"].observacao == "Off"
    assert len(regras) == 10
