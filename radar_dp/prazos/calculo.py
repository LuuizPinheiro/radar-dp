"""Cálculo dos vencimentos das regras."""
from __future__ import annotations

import calendar
from collections.abc import Iterator
from datetime import date, timedelta

from radar_dp.modelos import AlertaPrazo
from radar_dp.prazos.calendario import Calendario
from radar_dp.prazos.regras import Regra

MESES_A_FRENTE = 36  # cobre 3 vencimentos de regras anuais


def _meses(a_partir: date) -> Iterator[tuple[int, int]]:
    # Começa um mês antes: um vencimento do mês anterior pode ter sido prorrogado para dentro deste.
    ano, mes = (a_partir.year - 1, 12) if a_partir.month == 1 else (a_partir.year, a_partir.month - 1)
    for _ in range(MESES_A_FRENTE + 1):
        yield ano, mes
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def _no_mes(regra: Regra, ano: int, mes: int, cal: Calendario) -> date | None:
    ultimo = calendar.monthrange(ano, mes)[1]
    p = regra.parametros
    if regra.tipo == "mensal_dia":
        return cal.ajustar(date(ano, mes, min(p["dia"], ultimo)), regra.ajuste, regra.dias_uteis)
    if regra.tipo == "mensal_n_dia_util":
        contagem = 0
        for dia in range(1, ultimo + 1):
            d = date(ano, mes, dia)
            if cal.util(d, regra.dias_uteis):
                contagem += 1
                if contagem == p["n"]:
                    return d
        return None
    if regra.tipo == "mensal_ultimo_dia_util":
        d = date(ano, mes, ultimo)
        while not cal.util(d, regra.dias_uteis):
            d -= timedelta(days=1)
        return d
    if regra.tipo == "anual":
        if mes != p["mes"]:
            return None
        return cal.ajustar(date(ano, mes, min(p["dia"], ultimo)), regra.ajuste, regra.dias_uteis)
    return None


def proximos_vencimentos(regra: Regra, a_partir: date, n: int, cal: Calendario) -> list[date]:
    """Os primeiros ``n`` vencimentos (já ajustados) a partir de ``a_partir``, inclusive."""
    if n <= 0 or regra.tipo == "informativo":
        return []
    if regra.tipo == "datas":
        datas = sorted({d if isinstance(d, date) else date.fromisoformat(str(d))
                        for d in regra.parametros.get("datas", [])})
        return [d for d in datas if d >= a_partir][:n]

    vencimentos: list[date] = []
    for ano, mes in _meses(a_partir):
        d = _no_mes(regra, ano, mes, cal)
        if d is not None and d >= a_partir and d not in vencimentos:
            vencimentos.append(d)
            if len(vencimentos) == n:
                break
    return sorted(vencimentos)


def alertas_do_dia(regras: list[Regra], hoje: date, cal: Calendario, antecedencia: list[int]) -> list[AlertaPrazo]:
    """Alertas de hoje: só regras validadas, contando dias úteis locais até o limite prático.

    Em dia sem expediente local não há alerta (ninguém está trabalhando); como todo dia útil
    local tem boletim, nenhuma contagem é perdida.
    """
    if not cal.util(hoje, "local"):
        return []
    alvo = set(antecedencia)
    alertas: list[AlertaPrazo] = []
    for regra in regras:
        if regra.validado is not True:
            continue
        for venc in proximos_vencimentos(regra, hoje, 2, cal):
            limite = venc
            while not cal.util(limite, "local"):
                limite -= timedelta(days=1)
            if limite < hoje:
                continue
            k = cal.dias_uteis_entre(hoje, limite, "local")
            if k in alvo:
                alertas.append(AlertaPrazo(regra.obrigacao, venc, limite, k, regra.base_legal, regra.link))
    return sorted(alertas, key=lambda a: (a.vencimento, a.obrigacao))
