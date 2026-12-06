"""Feeds RSS/Atom oficiais (ex.: notícias do STF)."""
from __future__ import annotations

from datetime import date

import feedparser
import httpx

from radar_dp.modelos import ItemBruto
from radar_dp.texto import contem_algum


class FonteRSS:
    def __init__(self, nome: str, url: str, filtro: list[str]):
        self.nome = nome
        self.url = url
        self.filtro = filtro

    def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]:
        r = cliente.get(self.url, timeout=60)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        itens = []
        for e in feed.entries:
            quando = e.get("published_parsed") or e.get("updated_parsed")
            link = e.get("link")
            if not quando or not link:
                continue
            dia = date(quando.tm_year, quando.tm_mon, quando.tm_mday)
            titulo = " ".join(e.get("title", "").split())
            resumo = " ".join(e.get("summary", "").split())
            if not (desde <= dia <= ate):
                continue
            if self.filtro and not contem_algum(titulo + " " + resumo, self.filtro):
                continue
            itens.append(ItemBruto(self.nome, titulo, self.nome, dia, link, resumo))
        return itens
