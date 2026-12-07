"""Dias úteis para o cálculo de vencimentos e para a contagem dos alertas.

- ``nacional``: segunda a sexta, fora dos feriados nacionais.
- ``salario``: segunda a sábado, fora dos feriados nacionais (5º dia útil da CLT).
- ``local``: ``nacional`` e também fora dos feriados do estado e da lista manual do
  config (``MM-DD``). Só é usado para antecipar alertas, nunca para mover vencimentos.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Literal

import holidays

TipoDia = Literal["nacional", "salario", "local"]
Ajuste = Literal["antecipa", "prorroga", "nenhum"]

_MM_DD = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


class Calendario:
    def __init__(self, uf: str = "PR", feriados_locais: list[str] | None = None) -> None:
        self.uf = uf
        self.feriados_locais: set[tuple[int, int]] = set()
        for f in feriados_locais or []:
            if not _MM_DD.match(str(f)):
                raise ValueError(f"Feriado local inválido (use MM-DD): {f!r}")
            mes, dia = str(f).split("-")
            self.feriados_locais.add((int(mes), int(dia)))
        self._cache: dict[tuple[str, int], holidays.HolidayBase] = {}

    def _feriados(self, escopo: str, ano: int) -> holidays.HolidayBase:
        chave = (escopo, ano)
        if chave not in self._cache:
            if escopo == "nacional":
                self._cache[chave] = holidays.Brazil(years=ano)
            else:
                self._cache[chave] = holidays.Brazil(subdiv=self.uf, years=ano)
        return self._cache[chave]

    def util(self, d: date, tipo: TipoDia) -> bool:
        if tipo == "salario":
            return d.weekday() < 6 and d not in self._feriados("nacional", d.year)
        if d.weekday() >= 5 or d in self._feriados("nacional", d.year):
            return False
        if tipo == "local":
            return d not in self._feriados("estadual", d.year) and (d.month, d.day) not in self.feriados_locais
        return True

    def ajustar(self, d: date, ajuste: Ajuste, tipo: TipoDia = "nacional") -> date:
        if ajuste == "nenhum":
            return d
        passo = timedelta(days=-1 if ajuste == "antecipa" else 1)
        while not self.util(d, tipo):
            d += passo
        return d

    def dias_uteis_entre(self, inicio: date, fim: date, tipo: TipoDia = "local") -> int:
        """Dias úteis em (inicio, fim]; 0 se fim <= inicio."""
        total, d = 0, inicio + timedelta(days=1)
        while d <= fim:
            total += self.util(d, tipo)
            d += timedelta(days=1)
        return total
