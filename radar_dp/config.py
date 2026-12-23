"""Configuração pública (config.yaml) e segredos (variáveis de ambiente)."""
from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml


@dataclass(frozen=True)
class FonteConfig:
    tipo: Literal["dou", "govbr", "rss"]
    nome: str
    url: str
    filtro: list[str]


@dataclass(frozen=True)
class ProvedorConfig:
    nome: Literal["gemini", "groq"]
    modelo: str


@dataclass(frozen=True)
class NormaAcervo:
    apelido: str
    caminho: str  # relativo à raiz do ctresb/leis
    artigos: tuple[int, int] | None = None  # ex.: CF só arts. 7 a 11
    planalto: str | None = None  # texto completo no Planalto (link mostrado pelo bot)


@dataclass(frozen=True)
class PastaAcervo:
    apelido: str
    caminho: str  # pasta com um documento por arquivo (súmulas, OJs)


@dataclass(frozen=True)
class Config:
    uf: str
    municipio: str
    setor: str
    palavras_chave: list[str]
    orgaos: list[str]
    fontes: list[FonteConfig]
    provedores: list[ProvedorConfig]
    site_url: str = ""
    assistente: str = ""
    prazos_antecedencia: list[int] = field(default_factory=lambda: [3, 1, 0])
    feriados_locais: list[str] = field(default_factory=list)
    acervo_repositorio: str = ""
    acervo_normas: list[NormaAcervo] = field(default_factory=list)
    acervo_pastas: list[PastaAcervo] = field(default_factory=list)


ANTECEDENCIA_PADRAO = [3, 1, 0]


def _antecedencia(valor) -> list[int]:
    """Lista de dias úteis de antecedência; valor inválido volta ao padrão (nunca derruba o boletim)."""
    if valor is None:
        return list(ANTECEDENCIA_PADRAO)
    try:
        dias = [int(n) for n in valor]
    except (TypeError, ValueError):
        logging.getLogger("radar_dp").warning("prazos.antecedencia inválida; usando %s", ANTECEDENCIA_PADRAO)
        return list(ANTECEDENCIA_PADRAO)
    return [n for n in dias if n >= 0] or list(ANTECEDENCIA_PADRAO)


def carregar_config(caminho: Path) -> Config:
    dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8"))
    perfil = dados["perfil"]
    prazos = dados.get("prazos") or {}
    acervo = dados.get("acervo") or {}
    return Config(
        uf=perfil["uf"],
        municipio=perfil["municipio"],
        setor=perfil["setor"],
        palavras_chave=list(dados.get("palavras_chave", [])),
        orgaos=list(dados.get("orgaos", [])),
        fontes=[
            FonteConfig(f["tipo"], f["nome"], f["url"], list(f.get("filtro", [])))
            for f in dados.get("fontes", [])
        ],
        provedores=[ProvedorConfig(p["nome"], p["modelo"]) for p in dados.get("ia", {}).get("provedores", [])],
        site_url=dados.get("site_url", "") or "",
        assistente=dados.get("assistente", "") or "",
        prazos_antecedencia=_antecedencia(prazos.get("antecedencia")),
        feriados_locais=[str(f) for f in prazos.get("feriados_locais", []) or []],
        acervo_repositorio=str(acervo.get("repositorio") or ""),
        acervo_normas=[
            NormaAcervo(str(n["apelido"]), str(n["caminho"]),
                        (int(n["artigos"][0]), int(n["artigos"][1])) if n.get("artigos") else None,
                        str(n["planalto"]) if n.get("planalto") else None)
            for n in acervo.get("normas", []) or []
        ],
        acervo_pastas=[PastaAcervo(str(x["apelido"]), str(x["caminho"])) for x in acervo.get("pastas", []) or []],
    )


def _texto(env: Mapping[str, str], chave: str) -> str | None:
    valor = env.get(chave, "").strip()
    return valor or None


def _lista(env: Mapping[str, str], chave: str) -> list[str]:
    return [p.strip() for p in env.get(chave, "").split(",") if p.strip()]


@dataclass(frozen=True)
class Segredos:
    gemini_key: str | None
    groq_key: str | None
    telegram_token: str | None
    telegram_chat_ids: list[str]
    gmail_user: str | None
    gmail_app_password: str | None
    email_destinatarios: list[str]
    telegram_admin: str | None = None  # recebe os avisos técnicos (opcional)

    @classmethod
    def do_ambiente(cls, env: Mapping[str, str] = os.environ) -> Segredos:
        return cls(
            gemini_key=_texto(env, "GEMINI_API_KEY"),
            groq_key=_texto(env, "GROQ_API_KEY"),
            telegram_token=_texto(env, "TELEGRAM_TOKEN"),
            telegram_chat_ids=_lista(env, "TELEGRAM_CHAT_IDS"),
            gmail_user=_texto(env, "GMAIL_USER"),
            gmail_app_password=_texto(env, "GMAIL_APP_PASSWORD"),
            email_destinatarios=_lista(env, "EMAIL_DESTINATARIOS"),
            telegram_admin=_texto(env, "TELEGRAM_ADMIN_CHAT_ID"),
        )
