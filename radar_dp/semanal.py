"""Resumo da semana anterior, enviado no primeiro dia útil de cada semana."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import holidays

from radar_dp.boletim import _datas_salvas, carregar
from radar_dp.ia import ErroIA
from radar_dp.modelos import ItemBruto, ItemResumido
from radar_dp.resumo import resumir

log = logging.getLogger(__name__)

MAX_DESTAQUES = 5

PROMPT_DESTAQUES = """Você ajuda profissionais de RH e Departamento Pessoal no Brasil.
Abaixo estão as novidades oficiais da semana passada. Escreva de 3 a 5 destaques curtos
(uma frase cada) com o que mais importa para a rotina do DP.
Use SOMENTE as informações abaixo; não invente normas, datas, valores ou prazos.
Responda APENAS com uma lista JSON de strings, por exemplo: ["...", "..."]

Novidades:
{itens}
"""


def eh_dia_util(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays.Brazil(years=d.year)


def semana_anterior(d: date) -> tuple[date, date]:
    """Segunda a domingo da semana anterior à de `d`."""
    segunda_atual = d - timedelta(days=d.weekday())
    inicio = segunda_atual - timedelta(days=7)
    return inicio, inicio + timedelta(days=6)


def primeiro_dia_util_da_semana(d: date) -> bool:
    if not eh_dia_util(d):
        return False
    segunda = d - timedelta(days=d.weekday())
    return all(not eh_dia_util(segunda + timedelta(days=i)) for i in range((d - segunda).days))


def gerar_destaques(itens: list[ItemResumido], gerar_fn: Callable[[str], str]) -> list[str]:
    if not itens:
        return []
    linhas = [f"- {i.item.titulo}: {i.resumo or ''} {i.na_pratica or ''}".strip() for i in itens]
    try:
        resposta = gerar_fn(PROMPT_DESTAQUES.format(itens="\n".join(linhas))).strip()
        cerca = re.search(r"```(?:json)?\s*(.*?)```", resposta, re.S)
        dados = json.loads(cerca.group(1) if cerca else resposta)
    except (ErroIA, ValueError) as erro:
        log.warning("Destaques da semana indisponíveis: %r", erro)
        return []
    if not isinstance(dados, list):
        return []
    return [str(x).strip()[:300] for x in dados if str(x).strip()][:MAX_DESTAQUES]


def _resumos_salvos(pasta: Path, inicio: date, ate: date) -> dict[str, ItemResumido]:
    conhecidos: dict[str, ItemResumido] = {}
    for d in _datas_salvas(pasta):
        if inicio <= d <= ate:
            for ir in carregar(d, pasta).itens:
                conhecidos.setdefault(ir.item.link, ir)
    return conhecidos


def montar_semana(data: date, pasta_boletins: Path, brutos: list[ItemBruto],
                  gerar_fn: Callable[[str], str]) -> tuple[list[ItemResumido], list[str], list[str]]:
    """Itens da semana anterior (reaproveitando resumos já feitos), destaques e avisos."""
    inicio, fim = semana_anterior(data)
    conhecidos = _resumos_salvos(pasta_boletins, inicio, data)
    na_semana: list[ItemBruto] = []
    vistos: set[str] = set()
    for b in brutos:
        if inicio <= b.data <= fim and b.link not in vistos:
            vistos.add(b.link)
            na_semana.append(b)
    novos = [b for b in na_semana if b.link not in conhecidos]
    resumidos, avisos = resumir(novos, gerar_fn)
    por_link = {**{ir.item.link: ir for ir in resumidos}, **{k: v for k, v in conhecidos.items() if k in vistos}}
    itens = [por_link[b.link] for b in na_semana if b.link in por_link]
    return itens, gerar_destaques(itens, gerar_fn), avisos
