"""Regras de vencimento (data/prazos.yaml), cada uma com base legal e link oficial."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

TIPOS: dict[str, tuple[str, ...]] = {
    "mensal_dia": ("dia",),
    "mensal_n_dia_util": ("n",),
    "mensal_ultimo_dia_util": (),
    "anual": ("mes", "dia"),
    "datas": ("datas",),
    "informativo": (),
}
AJUSTES = ("antecipa", "prorroga", "nenhum")
ESFERAS = ("governo", "empregador")
DIAS_UTEIS = ("nacional", "salario")


@dataclass(frozen=True)
class Regra:
    id: str
    obrigacao: str
    esfera: str
    tipo: str
    parametros: dict = field(hash=False)
    ajuste: str
    dias_uteis: str
    base_legal: str
    link: str
    validado: bool
    observacao: str = ""


def _inteiro(valor, minimo: int, maximo: int) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and minimo <= valor <= maximo


def _validar_parametros(tipo: str, p: dict) -> str | None:
    for nome in TIPOS[tipo]:
        if nome not in p:
            return f"parâmetro '{nome}' ausente"
    if tipo == "mensal_dia" and not _inteiro(p["dia"], 1, 31):
        return "dia deve ser de 1 a 31"
    if tipo == "mensal_n_dia_util" and not _inteiro(p["n"], 1, 22):
        return "n deve ser de 1 a 22"
    if tipo == "anual":
        if not _inteiro(p["mes"], 1, 12) or not _inteiro(p["dia"], 1, 31):
            return "mes/dia inválidos"
        try:
            date(2024, p["mes"], p["dia"])
        except ValueError:
            return "data anual inexistente"
    if tipo == "datas":
        if not isinstance(p["datas"], list):
            return "datas deve ser uma lista"
        for d in p["datas"]:
            if isinstance(d, date):
                continue
            try:
                date.fromisoformat(str(d))
            except ValueError:
                return f"data inválida {d!r} (use AAAA-MM-DD)"
    return None


def _montar(dados: dict) -> Regra:
    rid = str(dados.get("id") or "").strip()
    if not rid:
        raise ValueError("Regra sem id")

    def erro(msg: str) -> ValueError:
        return ValueError(f"Regra '{rid}': {msg}")

    tipo = dados.get("tipo")
    if tipo not in TIPOS:
        raise erro(f"tipo desconhecido {tipo!r}")
    parametros = dados.get("parametros") or {}
    if not isinstance(parametros, dict):
        raise erro("parametros deve ser um mapa")
    problema = _validar_parametros(tipo, parametros)
    if problema:
        raise erro(problema)
    ajuste = dados.get("ajuste", "nenhum")
    if ajuste not in AJUSTES:
        raise erro(f"ajuste inválido {ajuste!r}")
    dias_uteis = dados.get("dias_uteis", "nacional")
    if dias_uteis not in DIAS_UTEIS:
        raise erro(f"dias_uteis inválido {dias_uteis!r}")
    esfera = dados.get("esfera")
    if esfera not in ESFERAS:
        raise erro(f"esfera inválida {esfera!r}")
    obrigacao = str(dados.get("obrigacao") or "").strip()
    base_legal = str(dados.get("base_legal") or "").strip()
    link = str(dados.get("link") or "").strip()
    if not obrigacao:
        raise erro("obrigacao vazia")
    if not base_legal:
        raise erro("base_legal vazia (nenhum prazo entra sem referência oficial)")
    if not link.startswith(("https://", "http://")):
        raise erro("link oficial ausente ou inválido")
    validado = dados.get("validado", False)
    if not isinstance(validado, bool):
        raise erro("validado deve ser true ou false")
    return Regra(rid, obrigacao, esfera, tipo, dict(parametros), ajuste, dias_uteis, base_legal, link,
                 validado, str(dados.get("observacao") or "").strip())


def carregar_regras(caminho: Path) -> list[Regra]:
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8")) or []
    if not isinstance(dados, list):
        raise ValueError("prazos.yaml deve ser uma lista de regras")
    regras: list[Regra] = []
    vistos: set[str] = set()
    for item in dados:
        if not isinstance(item, dict):
            raise ValueError("Cada regra deve ser um mapa")
        regra = _montar(item)
        if regra.id in vistos:
            raise ValueError(f"Regra '{regra.id}': id repetido")
        vistos.add(regra.id)
        regras.append(regra)
    return regras
