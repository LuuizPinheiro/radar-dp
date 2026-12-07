from datetime import date

from radar_dp.prazos.calendario import Calendario

cal = Calendario(uf="PR", feriados_locais=["08-15"])


def test_sabado_util_so_no_calendario_salario():
    sab = date(2027, 1, 9)
    assert not cal.util(sab, "nacional")
    assert cal.util(sab, "salario")


def test_domingo_nunca_e_util():
    for tipo in ("nacional", "salario", "local"):
        assert not cal.util(date(2027, 1, 10), tipo)


def test_feriado_nacional_nao_e_util_em_nenhum():
    for tipo in ("nacional", "salario", "local"):
        assert not cal.util(date(2026, 12, 25), tipo)


def test_feriado_municipal_so_afeta_local():
    assert cal.util(date(2026, 12, 18), "local")
    padroeira = date(2028, 8, 15)
    assert cal.util(padroeira, "nacional") and not cal.util(padroeira, "local")


def test_ajuste_antecipa_prorroga_nenhum():
    domingo = date(2026, 12, 20)
    assert cal.ajustar(domingo, "antecipa") == date(2026, 12, 18)
    assert cal.ajustar(domingo, "prorroga") == date(2026, 12, 21)
    assert cal.ajustar(domingo, "nenhum") == domingo
    assert cal.ajustar(date(2026, 12, 18), "antecipa") == date(2026, 12, 18)


def test_dias_uteis_entre_conta_intervalo_aberto_no_inicio():
    assert cal.dias_uteis_entre(date(2026, 12, 14), date(2026, 12, 18)) == 4
    assert cal.dias_uteis_entre(date(2026, 12, 18), date(2026, 12, 18)) == 0
    assert cal.dias_uteis_entre(date(2026, 12, 18), date(2026, 12, 14)) == 0


def test_feriado_local_invalido_falha():
    import pytest
    with pytest.raises(ValueError):
        Calendario(feriados_locais=["15/08"])
