"""Quebra os arquivos Markdown do ctresb/leis em trechos (um por artigo, súmula ou OJ)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import yaml

MAX_CHARS = 4000
MAX_PARTES_DOCUMENTO = 3  # súmula/OJ gigante = resto do livro colado pelo OCR
_ART = re.compile(r"^\*\*Art(?:\*\*)?\.\s*(\d+)(?:[º°]|o\b)?(?:-([A-Z]+))?\.?(?:\*\*)?(?:\s+(.*))?$")
_REVOGADO = re.compile(r"^\*?\((?=[^)]*(?:revogad|vetad))", re.IGNORECASE)
_URL = re.compile(r"\((https?://[^)\s]+)\)")
_OBTIDO = re.compile(r"obtido em (\d{4}-\d{2}-\d{2})")


@dataclass(frozen=True)
class Trecho:
    apelido: str
    norma: str
    rotulo: str
    texto: str
    link: str
    data_texto: str


def _cabecalho(markdown: str) -> tuple[dict, str]:
    """Separa o cabeçalho YAML (se houver) do corpo."""
    if markdown.startswith("---"):
        fim = markdown.find("\n---", 3)
        if fim != -1:
            dados = yaml.safe_load(markdown[3:fim]) or {}
            return dados, markdown[fim + 4:]
    return {}, markdown


def _data(valor) -> str:
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor or "").strip()


def _metadados(markdown: str) -> tuple[str, str, str, str]:
    """(norma, link, data_texto, corpo)."""
    dados, corpo = _cabecalho(markdown)
    titulo = next((ln[2:].strip() for ln in corpo.splitlines() if ln.startswith("# ")), "")
    if dados:
        return str(dados.get("titulo") or titulo), str(dados.get("fonte") or ""), _data(dados.get("baixado_em")), corpo
    # Sem YAML (ex.: constituicao.md): fonte e data vêm do bloco "> Fonte: [...](url), obtido em AAAA-MM-DD".
    link = data_texto = ""
    for ln in corpo.splitlines():
        if ln.startswith("> Fonte"):
            if m := _URL.search(ln):
                link = m.group(1)
            if m := _OBTIDO.search(ln):
                data_texto = m.group(1)
            break
    if titulo.startswith("Constituição da República Federativa do Brasil de 1988"):
        titulo = "Constituição Federal de 1988"
    return titulo, link, data_texto, corpo


def _rotulo(numero: int, sufixo: str | None) -> str:
    base = f"Art. {numero}º" if numero <= 9 else f"Art. {numero}"
    return f"{base}-{sufixo}" if sufixo else base


def _partes(linhas: list[str], max_chars: int) -> list[str]:
    """Agrupa parágrafos em partes de até max_chars (corta parágrafo gigante em espaços)."""
    pedacos: list[str] = []
    for ln in linhas:
        while len(ln) > max_chars:
            corte = ln.rfind(" ", 0, max_chars)
            corte = corte if corte > 0 else max_chars
            pedacos.append(ln[:corte].rstrip())
            ln = ln[corte:].lstrip()
        pedacos.append(ln)
    partes: list[str] = []
    atual = ""
    for p in pedacos:
        candidato = f"{atual}\n{p}" if atual else p
        if len(candidato) <= max_chars:
            atual = candidato
        else:
            partes.append(atual)
            atual = p
    if atual:
        partes.append(atual)
    return partes


def _trechos(apelido: str, norma: str, rotulo: str, linhas: list[str], link: str, data_texto: str,
             max_chars: int) -> list[Trecho]:
    partes = _partes(linhas, max_chars)
    if len(partes) == 1:
        return [Trecho(apelido, norma, rotulo, partes[0], link, data_texto)]
    return [Trecho(apelido, norma, f"{rotulo} (parte {i})", p, link, data_texto) for i, p in enumerate(partes, 1)]


def fatiar_norma(markdown: str, apelido: str, artigos: tuple[int, int] | None = None,
                 max_chars: int = MAX_CHARS) -> list[Trecho]:
    norma, link, data_texto, corpo = _metadados(markdown)

    # Cada artigo: (prefixo do bloco, número, rótulo, linhas)
    artigos_brutos: list[tuple[str, int, str, list[str], str]] = []
    prefixo = ""
    vistos: set[str] = set()
    inicio_bloco = 0
    atual: list[str] | None = None
    titulos_nivel1 = 0

    for linha in corpo.splitlines():
        if linha.startswith("#"):
            atual = None
            if linha.startswith("# "):
                titulos_nivel1 += 1
                if titulos_nivel1 > 1:
                    prefixo = "ADCT " if "TRANSITÓRIAS" in linha.upper() else prefixo
                    vistos, inicio_bloco = set(), len(artigos_brutos)
            continue
        if m := _ART.match(linha):
            numero, rotulo = int(m.group(1)), _rotulo(int(m.group(1)), m.group(2))
            if rotulo in vistos:
                # Numeração recomeçou no mesmo bloco: o que veio antes era o ato que aprova
                # o código (ex.: os arts. 1º e 2º do Decreto-Lei que aprova a CLT).
                del artigos_brutos[inicio_bloco:]
                vistos = set()
            vistos.add(rotulo)
            atual = [linha.replace("**", "").strip()]
            artigos_brutos.append((prefixo, numero, rotulo, atual, (m.group(3) or "").strip()))
            continue
        if atual is not None and linha.strip():
            atual.append(linha.replace("**", "").strip())

    trechos: list[Trecho] = []
    for pref, numero, rotulo, linhas, corpo_artigo in artigos_brutos:
        if artigos is not None and (pref or not artigos[0] <= numero <= artigos[1]):
            continue
        if len(linhas) == 1 and _REVOGADO.match(corpo_artigo):
            continue
        trechos += _trechos(apelido, norma, pref + rotulo, linhas, link, data_texto, max_chars)
    return trechos


def fatiar_documento(markdown: str, apelido: str, max_chars: int = MAX_CHARS) -> list[Trecho]:
    """Súmulas, OJs e afins: um documento = um trecho (dividido se for grande)."""
    norma, link, data_texto, corpo = _metadados(markdown)
    rotulo = norma.replace(" do TST", "").strip()
    linhas = [ln.strip() for ln in corpo.splitlines() if ln.strip() and not ln.startswith("#")]
    if not linhas:
        return []
    return _trechos(apelido, norma, rotulo, linhas, link, data_texto, max_chars)[:MAX_PARTES_DOCUMENTO]
