"""Acesso às fontes: insiste quando a conexão cai e respeita quando o site recusa."""
from __future__ import annotations

import time

import httpx

dormir = time.sleep
ESPERAS = (3, 10)  # segundos antes da 2ª e da 3ª tentativa
TIMEOUT = httpx.Timeout(30, connect=10)


def buscar(cliente: httpx.Client, url: str, params: dict | None = None) -> httpx.Response:
    """GET com até 3 tentativas. 403/404 não se repetem: insistir não resolve e incomoda o site."""
    for espera in (*ESPERAS, None):
        try:
            r = cliente.get(url, params=params, timeout=TIMEOUT)
            if espera is None or (r.status_code != 429 and r.status_code < 500):
                r.raise_for_status()
                return r
        except httpx.TransportError:
            if espera is None:
                raise
        dormir(espera)
    raise AssertionError("inalcançável")


def descrever_erro(erro: Exception) -> str:
    """Erro sem a URL (que pode conter token, como a do Telegram)."""
    if isinstance(erro, httpx.HTTPStatusError):
        return f"HTTP {erro.response.status_code}"
    return type(erro).__name__
