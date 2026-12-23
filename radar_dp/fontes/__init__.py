"""Fontes oficiais de publicações."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Protocol

import httpx

from radar_dp.config import Config
from radar_dp.fontes.dou import FonteDOU
from radar_dp.fontes.govbr import FonteGovBr
from radar_dp.fontes.rede import descrever_erro
from radar_dp.fontes.rss import FonteRSS
from radar_dp.modelos import Falha, ItemBruto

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


def coletar_todas(fontes: list[Fonte], desde: date, ate: date, cliente: httpx.Client,
                  desde_por_fonte: dict[str, date] | None = None) -> tuple[list[ItemBruto], list[Falha]]:
    """Lê as fontes em paralelo, na ordem da configuração. Uma fonte quebrada não derruba o boletim."""
    inicio = desde_por_fonte or {}

    def ler(fonte: Fonte) -> list[ItemBruto] | Falha:
        try:
            return fonte.coletar(inicio.get(fonte.nome, desde), ate, cliente)
        except Exception as erro:
            log.warning("Fonte %s falhou: %s", fonte.nome, descrever_erro(erro))
            return Falha(fonte.nome, descrever_erro(erro))

    itens: list[ItemBruto] = []
    falhas: list[Falha] = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for resultado in executor.map(ler, fontes):
            if isinstance(resultado, Falha):
                falhas.append(resultado)
            else:
                itens.extend(resultado)
    return itens, falhas
