"""Feeds RSS/Atom oficiais (ex.: notícias do STF)."""
from __future__ import annotations

from calendar import timegm
from datetime import date, datetime
from zoneinfo import ZoneInfo

import feedparser
import httpx
from bs4 import BeautifulSoup

from radar_dp.fontes.rede import buscar
from radar_dp.modelos import ItemBruto
from radar_dp.texto import contem_algum


BRASILIA = ZoneInfo("America/Sao_Paulo")


def _limpo(html: str) -> str:
    return " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())


class FonteRSS:
    def __init__(self, nome: str, url: str, filtro: list[str]):
        self.nome = nome
        self.url = url
        self.filtro = filtro

    def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]:
        feed = feedparser.parse(buscar(cliente, self.url.format(ano=ate.year)).content)
        if not feed.version:  # página de erro ou de manutenção no lugar do feed
            raise ValueError("A resposta não é um feed")
        itens = []
        for e in feed.entries:
            quando = e.get("published_parsed") or e.get("updated_parsed")
            link = e.get("link")
            if not quando or not link:
                continue
            dia = datetime.fromtimestamp(timegm(quando), BRASILIA).date()
            titulo = _limpo(e.get("title", ""))
            resumo = _limpo(e.get("summary", ""))
            if not (desde <= dia <= ate):
                continue
            if self.filtro and not contem_algum(titulo + " " + resumo, self.filtro):
                continue
            itens.append(ItemBruto(self.nome, titulo, self.nome, dia, link, resumo))
        return itens
