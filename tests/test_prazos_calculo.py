from datetime import date

from radar_dp.prazos.calculo import proximos_vencimentos
from radar_dp.prazos.calendario import Calendario
from radar_dp.prazos.regras import Regra

cal = Calendario(uf="PR", feriados_locais=["08-15"])


def regra(**campos) -> Regra:
    base = dict(id="x", obrigacao="X", esfera="governo", tipo="mensal_dia", parametros={"dia": 20},
                ajuste="nenhum", dias_uteis="nacional", base_legal="Lei 1", link="https://gov.br",
                validado=False)
    return Regra(**(base | campos))


def test_fgts_antecipa_quando_dia_20_e_domingo():
    r = regra(tipo="mensal_dia", parametros={"dia": 20}, ajuste="antecipa")
    assert proximos_vencimentos(r, date(2026, 12, 1), 1, cal) == [date(2026, 12, 18)]


def test_mensal_vira_o_ano():
    r = regra(tipo="mensal_dia", parametros={"dia": 15})
    assert proximos_vencimentos(r, date(2026, 12, 16), 2, cal) == [date(2027, 1, 15), date(2027, 2, 15)]


def test_mensal_dia_31_usa_ultimo_dia_do_mes():
    r = regra(tipo="mensal_dia", parametros={"dia": 31})
    assert proximos_vencimentos(r, date(2027, 2, 1), 1, cal) == [date(2027, 2, 28)]


def test_quinto_dia_util_conta_sabado_no_calendario_salario():
    r = regra(tipo="mensal_n_dia_util", parametros={"n": 5}, dias_uteis="salario")
    # jan/2027: 1 (feriado), 2 sáb, 4, 5, 6, 7 → 5º dia útil = 07/01
    assert proximos_vencimentos(r, date(2027, 1, 1), 1, cal) == [date(2027, 1, 7)]


def test_ultimo_dia_util():
    r = regra(tipo="mensal_ultimo_dia_util", parametros={})
    assert proximos_vencimentos(r, date(2027, 1, 1), 1, cal) == [date(2027, 1, 29)]  # 31 = domingo


def test_anual_passado_vai_para_o_ano_seguinte():
    r = regra(tipo="anual", parametros={"mes": 12, "dia": 20}, ajuste="antecipa")
    assert proximos_vencimentos(r, date(2026, 12, 21), 1, cal) == [date(2027, 12, 20)]
    assert proximos_vencimentos(r, date(2026, 12, 1), 1, cal) == [date(2026, 12, 18)]


def test_antecipado_para_antes_de_hoje_nao_conta():
    # 20/12/2026 é domingo → vence 18/12; consultando em 19/12, o próximo é 20/01/2027
    r = regra(tipo="mensal_dia", parametros={"dia": 20}, ajuste="antecipa")
    assert proximos_vencimentos(r, date(2026, 12, 19), 1, cal) == [date(2027, 1, 20)]


def test_datas_e_informativo():
    r = regra(tipo="datas", parametros={"datas": ["2026-01-05", "2027-03-31"]})
    assert proximos_vencimentos(r, date(2026, 12, 7), 3, cal) == [date(2027, 3, 31)]
    assert proximos_vencimentos(regra(tipo="informativo", parametros={}), date(2026, 12, 7), 3, cal) == []
    assert proximos_vencimentos(regra(tipo="datas", parametros={"datas": []}), date(2026, 12, 7), 3, cal) == []
