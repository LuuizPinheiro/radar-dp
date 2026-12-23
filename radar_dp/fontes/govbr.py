"""Páginas de notícias dos portais gov.br (sem RSS). Entende os três layouts de listagem."""
from __future__ import annotations

import re
from datetime import date

import httpx
from bs4 import BeautifulSoup

from radar_dp.fontes.rede import buscar
from radar_dp.modelos import ItemBruto
from radar_dp.texto import contem_algum

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
SELETOR_ITENS = "article.tileItem, article.entry, ul.noticias > li"
SELETOR_LINK = "h2.tileHeadline a, span.summary a, h2.titulo a, h2 a, h3 a"
SELETOR_DESCRICAO = "span.description, p.description, span.descricao"
DATA_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def _meses_na_janela(desde: date, ate: date) -> list[tuple[int, int]]:
    meses, ano, mes = [], desde.year, desde.month
    while (ano, mes) <= (ate.year, ate.month):
        meses.append((ano, mes))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return meses


class FonteGovBr:
    def __init__(self, nome: str, url: str, filtro: list[str]):
        self.nome = nome
        self.url = url
        self.filtro = filtro

    def _urls(self, desde: date, ate: date) -> list[str]:
        if "{mes}" not in self.url and "{ano}" not in self.url:
            return [self.url]
        return [self.url.format(ano=a, mes=MESES[m - 1]) for a, m in _meses_na_janela(desde, ate)]

    def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]:
        itens: list[ItemBruto] = []
        urls = self._urls(desde, ate)
        ausentes = 0
        for url in urls:
            try:
                itens.extend(self._extrair(buscar(cliente, url).text))
            except httpx.HTTPStatusError as erro:
                # A página do mês só nasce com a primeira notícia; só é falha se nenhuma existir.
                ausentes += 1
                if erro.response.status_code != 404 or ausentes == len(urls):
                    raise
        vistos: set[str] = set()
        resultado = []
        for item in itens:
            if not (desde <= item.data <= ate) or item.link in vistos:
                continue
            if self.filtro and not contem_algum(item.titulo + " " + item.texto, self.filtro):
                continue
            vistos.add(item.link)
            resultado.append(item)
        return resultado

    def _extrair(self, html: str) -> list[ItemBruto]:
        itens = []
        for bloco in BeautifulSoup(html, "html.parser").select(SELETOR_ITENS):
            link = bloco.select_one(SELETOR_LINK)
            data = DATA_RE.search(bloco.get_text(" "))
            if link is None or not link.get("href") or data is None:
                continue
            desc = bloco.select_one(SELETOR_DESCRICAO)
            texto = " ".join(desc.get_text(" ").split()) if desc else ""
            texto = re.sub(r"^\d{2}/\d{2}/\d{4}\s*-?\s*", "", texto)
            dia, mes, ano = map(int, data.groups())
            itens.append(ItemBruto(
                fonte=self.nome,
                titulo=" ".join(link.get_text(" ").split()),
                orgao=self.nome,
                data=date(ano, mes, dia),
                link=link["href"],
                texto=texto,
            ))
        return itens
