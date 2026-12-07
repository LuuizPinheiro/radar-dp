from datetime import date

from radar_dp.prazos.calculo import alertas_do_dia, proximos_vencimentos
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


def test_alerta_3_1_e_0_dias_uteis_so_para_validadas():
    r = regra(tipo="mensal_dia", parametros={"dia": 15}, validado=True)   # 15/01/2027 sexta
    nao = regra(id="y", tipo="mensal_dia", parametros={"dia": 15}, validado=False)
    dias = {d: alertas_do_dia([r, nao], d, cal, [3, 1, 0]) for d in
            [date(2027, 1, 12), date(2027, 1, 13), date(2027, 1, 14), date(2027, 1, 15)]}
    assert [a.dias_uteis for a in dias[date(2027, 1, 12)]] == [3]
    assert dias[date(2027, 1, 13)] == []
    assert [a.dias_uteis for a in dias[date(2027, 1, 14)]] == [1]
    assert [a.dias_uteis for a in dias[date(2027, 1, 15)]] == [0]
    a = dias[date(2027, 1, 15)][0]
    assert a.vencimento == a.limite_pratico == date(2027, 1, 15)
    assert a.obrigacao == "X" and a.base_legal == "Lei 1" and a.link == "https://gov.br"


def test_feriado_local_antecipa_alerta_sem_mudar_vencimento():
    r = regra(tipo="anual", parametros={"mes": 8, "dia": 15}, validado=True)
    [a] = alertas_do_dia([r], date(2028, 8, 14), cal, [0])   # 15/08/2028 terça = padroeira
    assert a.vencimento == date(2028, 8, 15) and a.limite_pratico == date(2028, 8, 14)


def test_sem_alerta_em_feriado_local():
    r = regra(tipo="anual", parametros={"mes": 8, "dia": 16}, validado=True)
    assert alertas_do_dia([r], date(2028, 8, 15), cal, [0, 1, 3]) == []


def test_alertas_ordenados_por_vencimento():
    a = regra(id="a", obrigacao="A", tipo="mensal_dia", parametros={"dia": 15}, validado=True)
    b = regra(id="b", obrigacao="B", tipo="mensal_dia", parametros={"dia": 12}, validado=True)
    # 11/01/2027 segunda: dia 12 (terça) = 1 dia útil; dia 15 (sexta) = 4 → só com antecedência 4
    assert [x.obrigacao for x in alertas_do_dia([a, b], date(2027, 1, 11), cal, [1, 4])] == ["B", "A"]


def test_informativo_e_datas_vazias_nao_alertam():
    regras = [regra(id="i", tipo="informativo", parametros={}, validado=True),
              regra(id="d", tipo="datas", parametros={"datas": []}, validado=True)]
    assert alertas_do_dia(regras, date(2027, 1, 11), cal, [0, 1, 3]) == []


def test_prorroga_que_cruza_o_mes_aparece_no_proprio_mes():
    r = regra(tipo="mensal_dia", parametros={"dia": 30}, ajuste="prorroga")  # 30/11/2025 domingo → 01/12
    assert proximos_vencimentos(r, date(2025, 12, 1), 2, cal) == [date(2025, 12, 1), date(2025, 12, 30)]


def test_prorroga_anual_que_cruza_o_ano():
    r = regra(tipo="anual", parametros={"mes": 12, "dia": 31}, ajuste="prorroga")  # 31/12/2028 domingo
    assert proximos_vencimentos(r, date(2029, 1, 2), 1, cal) == [date(2029, 1, 2)]
