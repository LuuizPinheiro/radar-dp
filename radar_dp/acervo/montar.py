"""Monta o SQL do índice FTS5 (Cloudflare D1) a partir das normas configuradas."""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import replace
from pathlib import Path

from radar_dp.acervo.fatiar import Trecho, fatiar_documento, fatiar_norma
from radar_dp.config import Config, NormaAcervo, PastaAcervo, carregar_config

__all__ = ["NormaAcervo", "PastaAcervo", "ancora_planalto", "gerar_sql", "main", "montar_trechos"]

CRIAR = ("CREATE VIRTUAL TABLE trechos USING fts5(apelido, norma, rotulo, texto, "
         "link UNINDEXED, data_texto UNINDEXED, tokenize='unicode61 remove_diacritics 2');")


_ROTULO_ARTIGO = re.compile(r"^Art\. (\d+)\D*?(?:-([A-Z]+))?(?: \(parte \d+\))?$")


def ancora_planalto(rotulo: str) -> str:
    """"Art. 130-A (parte 2)" -> "#art130a" (âncoras das páginas do Planalto)."""
    m = _ROTULO_ARTIGO.match(rotulo)
    if not m:
        return ""
    return f"#art{m.group(1)}{(m.group(2) or '').lower()}"


def montar_trechos(raiz_leis: Path, config: Config) -> tuple[list[Trecho], list[str]]:
    raiz_leis = Path(raiz_leis)
    trechos: list[Trecho] = []
    avisos: list[str] = []
    for n in config.acervo_normas:
        arquivo = raiz_leis / n.caminho
        if not arquivo.is_file():
            avisos.append(f"Arquivo ausente no acervo: {n.caminho}")
            continue
        fatias = fatiar_norma(arquivo.read_text(encoding="utf-8"), n.apelido, artigos=n.artigos)
        if n.planalto:
            fatias = [replace(t, link=n.planalto + ancora_planalto(t.rotulo)) for t in fatias]
        trechos += fatias
    for p in config.acervo_pastas:
        pasta = raiz_leis / p.caminho
        if not pasta.is_dir():
            avisos.append(f"Pasta ausente no acervo: {p.caminho}")
            continue
        for arquivo in sorted(pasta.glob("*.md")):
            trechos += fatiar_documento(arquivo.read_text(encoding="utf-8"), p.apelido)
    return trechos, avisos


def _literal(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def gerar_sql(trechos: list[Trecho]) -> str:
    linhas = ["DROP TABLE IF EXISTS trechos;", CRIAR]
    for t in trechos:
        valores = ", ".join(_literal(v) for v in (t.apelido, t.norma, t.rotulo, t.texto, t.link, t.data_texto))
        linhas.append(f"INSERT INTO trechos VALUES ({valores});")
    return "\n".join(linhas) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera o SQL do índice do acervo (Cloudflare D1).")
    parser.add_argument("--leis", type=Path, help="pasta com o checkout (parcial) do ctresb/leis")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--saida", type=Path, default=Path("acervo.sql"))
    parser.add_argument("--caminhos", action="store_true",
                        help="só lista os caminhos para o sparse checkout")
    args = parser.parse_args(argv)
    config = carregar_config(args.config)

    if args.caminhos:
        for n in config.acervo_normas:
            print(n.caminho)
        for p in config.acervo_pastas:
            print(p.caminho.rstrip("/") + "/")
        return 0

    if args.leis is None:
        parser.error("--leis é obrigatório")
    trechos, avisos = montar_trechos(args.leis, config)
    for aviso in avisos:
        print(f"AVISO: {aviso}")
    if not trechos:
        print("Nenhum trecho gerado; o índice não será substituído.", file=sys.stderr)
        return 1
    args.saida.write_text(gerar_sql(trechos), encoding="utf-8")
    print(f"{len(trechos)} trechos gravados em {args.saida}")
    return 0
