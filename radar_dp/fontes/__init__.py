"""Fontes oficiais de publicações."""
from __future__ import annotations

import logging
from datetime import date
from typing import Protocol

import httpx

from radar_dp.config import Config
from radar_dp.fontes.dou import FonteDOU
from radar_dp.fontes.govbr import FonteGovBr
from radar_dp.fontes.rss import FonteRSS
from radar_dp.modelos import ItemBruto

log = logging.getLogger(__name__)


class Fonte(Protocol):
    nome: str

    def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]: ...


def criar_fontes(config: Config) -> list[Fonte]:
    fontes: list[Fonte] = []
    for f in config.fontes:
        if f.tipo == "dou":
            fontes.append(FonteDOU(f.nome, f.url))
        elif f.tipo == "govbr":
            fontes.append(FonteGovBr(f.nome, f.url, f.filtro))
        elif f.tipo == "rss":
            fontes.append(FonteRSS(f.nome, f.url, f.filtro))
        else:
            raise ValueError(f"Tipo de fonte desconhecido: {f.tipo}")
    return fontes


def coletar_todas(fontes: list[Fonte], desde: date, ate: date, cliente: httpx.Client) -> tuple[list[ItemBruto], list[str]]:
    itens: list[ItemBruto] = []
    avisos: list[str] = []
    for fonte in fontes:
        try:
            itens.extend(fonte.coletar(desde, ate, cliente))
        except Exception as erro:  # uma fonte quebrada não derruba o boletim
            log.warning("Fonte %s falhou: %r", fonte.nome, erro)
            avisos.append(f"Fonte {fonte.nome} indisponível hoje.")
    return itens, avisos
