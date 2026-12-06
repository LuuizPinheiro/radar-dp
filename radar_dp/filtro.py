"""Pré-filtro barato (antes da IA) e controle de itens já enviados."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from radar_dp.modelos import ItemBruto
from radar_dp.texto import contem_algum, normalizar

RETENCAO_DIAS = 90


def prefiltrar(itens: list[ItemBruto], palavras: list[str], orgaos: list[str]) -> list[ItemBruto]:
    """Mantém atos do DOU que citam uma palavra-chave ou vêm de um órgão da lista.

    Itens de outras fontes passam direto: o filtro deles é feito na própria fonte.
    """
    orgaos_norm = [normalizar(o) for o in orgaos]
    resultado = []
    for item in itens:
        if item.fonte != "DOU":
            resultado.append(item)
        elif contem_algum(item.titulo + " " + item.texto, palavras):
            resultado.append(item)
        elif any(normalizar(item.orgao).startswith(o) for o in orgaos_norm):
            resultado.append(item)
    return resultado


class Vistos:
    """Links já processados (chave = link), com data em que foram vistos."""

    def __init__(self, caminho: Path, registros: dict[str, str], hoje: date):
        self.caminho = Path(caminho)
        self.registros = registros
        self.hoje = hoje

    @classmethod
    def carregar(cls, caminho: Path, hoje: date | None = None) -> Vistos:
        caminho = Path(caminho)
        registros = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
        return cls(caminho, registros, hoje or date.today())

    def novos(self, itens: list[ItemBruto]) -> list[ItemBruto]:
        return [i for i in itens if i.link not in self.registros]

    def marcar(self, itens: list[ItemBruto]) -> None:
        for i in itens:
            self.registros.setdefault(i.link, self.hoje.isoformat())

    def salvar(self) -> None:
        limite = self.hoje - timedelta(days=RETENCAO_DIAS)
        self.registros = {k: v for k, v in self.registros.items() if date.fromisoformat(v) >= limite}
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.caminho.write_text(json.dumps(self.registros, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
