"""Diário Oficial da União — página pública "Leitura do Jornal" do in.gov.br."""
from __future__ import annotations

import json
from datetime import date, timedelta

import httpx
from bs4 import BeautifulSoup

from radar_dp.modelos import ItemBruto

LINK_BASE = "https://www.in.gov.br/web/dou/-/"


class FonteDOU:
    def __init__(self, nome: str, url: str):
        self.nome = nome
        self.url = url

    def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]:
        itens: list[ItemBruto] = []
        dia = desde
        while dia <= ate:
            itens.extend(self._coletar_dia(dia, cliente))
            dia += timedelta(days=1)
        return itens

    def _coletar_dia(self, dia: date, cliente: httpx.Client) -> list[ItemBruto]:
        r = cliente.get(self.url, params={"data": dia.strftime("%d-%m-%Y"), "secao": "do1"}, timeout=60)
        r.raise_for_status()
        script = BeautifulSoup(r.text, "html.parser").find("script", id="params")
        if script is None:
            raise ValueError("Página do DOU sem o bloco de dados esperado")
        atos = json.loads(script.string or "{}").get("jsonArray", [])
        return [
            ItemBruto(
                fonte=self.nome,
                titulo=(a.get("title") or "").strip(),
                orgao=(a.get("hierarchyStr") or "").strip(),
                data=dia,
                link=LINK_BASE + a["urlTitle"],
                texto=(a.get("content") or "").strip(),
            )
            for a in atos
            if a.get("urlTitle") and a.get("title")
        ]
