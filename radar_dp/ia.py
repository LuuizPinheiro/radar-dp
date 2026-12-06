"""Cliente de IA gratuito: tenta os provedores em ordem (Gemini, depois Groq)."""
from __future__ import annotations

import logging

import httpx

from radar_dp.config import ProvedorConfig, Segredos

log = logging.getLogger(__name__)

TIMEOUT = 60.0


class ErroIA(Exception):
    """Nenhum provedor de IA conseguiu responder."""


def _gemini(prompt: str, modelo: str, chave: str, cliente: httpx.Client) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    r = cliente.post(
        url,
        headers={"x-goog-api-key": chave},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _groq(prompt: str, modelo: str, chave: str, cliente: httpx.Client) -> str:
    r = cliente.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {chave}"},
        json={"model": modelo, "messages": [{"role": "user", "content": prompt}]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


_CHAMADAS = {"gemini": (_gemini, "gemini_key"), "groq": (_groq, "groq_key")}


def gerar(prompt: str, provedores: list[ProvedorConfig], segredos: Segredos, cliente: httpx.Client) -> str:
    for prov in provedores:
        chamada, campo_chave = _CHAMADAS[prov.nome]
        chave = getattr(segredos, campo_chave)
        if not chave:
            continue
        try:
            texto = chamada(prompt, prov.modelo, chave, cliente)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as erro:
            log.warning("Provedor %s falhou: %s", prov.nome, type(erro).__name__)
            continue
        if texto and texto.strip():
            return texto
        log.warning("Provedor %s devolveu resposta vazia", prov.nome)
    raise ErroIA("Nenhum provedor de IA respondeu")
