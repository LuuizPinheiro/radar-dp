"""Rotina diária: coleta → filtro → resumo → salva → envia → site.

Uso: python -m radar_dp.executar [--data AAAA-MM-DD] [--raiz .]
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import smtplib
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from radar_dp.boletim import carregar, formatar_email, formatar_telegram, salvar, ultimo_salvo
from radar_dp.config import Config, Segredos, carregar_config
from radar_dp.envio import enviar_email, enviar_telegram
from radar_dp.filtro import Vistos, prefiltrar
from radar_dp.fontes import Fonte, coletar_todas, criar_fontes
from radar_dp.ia import gerar
from radar_dp.modelos import AlertaPrazo, Boletim
from radar_dp.prazos.calculo import alertas_do_dia
from radar_dp.prazos.calendario import Calendario
from radar_dp.prazos.regras import carregar_regras
from radar_dp.resumo import resumir
from radar_dp.semanal import eh_dia_util, montar_semana, primeiro_dia_util_da_semana, semana_anterior
from radar_dp.site import gerar_site

log = logging.getLogger("radar_dp")

JANELA_MAXIMA = 7
AVISO_PRAZOS = "Calendário de prazos indisponível hoje."
USER_AGENT = "Mozilla/5.0 (compatible; RadarDP/0.1; +https://github.com/)"


def _sem_segredos(erro: Exception) -> str:
    """Descreve o erro sem a URL (a URL do Telegram contém o token do bot)."""
    if isinstance(erro, httpx.HTTPStatusError):
        return f"HTTP {erro.response.status_code}"
    return type(erro).__name__


def _janela(data: date, pasta: Path) -> tuple[date, date]:
    ultimo = ultimo_salvo(pasta)
    if ultimo is None or ultimo >= data:
        return data - timedelta(days=1), data
    # Começa NO dia do último boletim: o que saiu depois das 06:30 daquele dia ainda não foi
    # enviado. Itens repetidos são descartados por `Vistos`.
    return max(ultimo, data - timedelta(days=JANELA_MAXIMA)), data


def _id_chat(chat_id: str) -> str:
    """Identificador do chat que pode ir para o repositório público (não revela o chat ID)."""
    return hashlib.sha256(chat_id.encode()).hexdigest()[:16]


def _prazos_do_dia(data: date, raiz: Path, config: Config) -> list[AlertaPrazo]:
    caminho = raiz / "data" / "prazos.yaml"
    if not caminho.exists():
        return []
    cal = Calendario(config.uf, config.feriados_locais)
    return alertas_do_dia(carregar_regras(caminho), data, cal, config.prazos_antecedencia)


def _montar(data: date, raiz: Path, config: Config, cliente: httpx.Client,
            fontes: list[Fonte], gerar_fn: Callable[[str], str]) -> Boletim:
    pasta = raiz / "data" / "boletins"
    desde, ate = _janela(data, pasta)
    log.info("Coletando de %s a %s", desde, ate)
    brutos, avisos = coletar_todas(fontes, desde, ate, cliente)
    vistos = Vistos.carregar(raiz / "data" / "vistos.json", hoje=data)
    candidatos = vistos.novos(prefiltrar(brutos, config.palavras_chave, config.orgaos))
    log.info("%d itens coletados, %d candidatos novos", len(brutos), len(candidatos))
    itens, avisos_resumo = resumir(candidatos, gerar_fn)
    boletim = Boletim(data, itens, avisos + avisos_resumo)
    if primeiro_dia_util_da_semana(data):
        inicio, fim = semana_anterior(data)
        log.info("Montando o resumo da semana de %s a %s", inicio, fim)
        brutos_sem, avisos_sem = coletar_todas(fontes, inicio, fim, cliente)
        semana, destaques, avisos_res = montar_semana(
            data, pasta, prefiltrar(brutos_sem, config.palavras_chave, config.orgaos), gerar_fn)
        boletim.semana, boletim.semana_inicio, boletim.destaques_semana = semana, inicio, destaques
        for aviso in avisos_sem + avisos_res:
            if aviso not in boletim.avisos:
                boletim.avisos.append(aviso)
    try:
        boletim.prazos = _prazos_do_dia(data, raiz, config)
    except Exception as erro:
        log.error("Falha no calendário de prazos: %s", type(erro).__name__)
        boletim.avisos.append(AVISO_PRAZOS)
    salvar(boletim, pasta)
    vistos.marcar(candidatos)
    vistos.salvar()
    return boletim


def executar(data: date, raiz: Path, config: Config, segredos: Segredos, cliente: httpx.Client,
             fontes: list[Fonte] | None = None, gerar_fn: Callable[[str], str] | None = None,
             smtp_factory=smtplib.SMTP_SSL, enviar: bool = True) -> Boletim | None:
    raiz = Path(raiz)
    pasta = raiz / "data" / "boletins"
    if not eh_dia_util(data):
        log.info("%s não é dia útil; nada a fazer", data)
        return None

    boletim = carregar(data, pasta)
    if boletim is None:
        if gerar_fn is None:
            def gerar_fn(prompt: str) -> str:
                return gerar(prompt, config.provedores, segredos, cliente)
        boletim = _montar(data, raiz, config, cliente, fontes if fontes is not None else criar_fontes(config), gerar_fn)
    elif boletim.enviado_telegram and boletim.enviado_email:
        log.info("Boletim de %s já enviado; nada a fazer", data)
        return boletim

    if not enviar:
        return boletim

    if not boletim.enviado_telegram and segredos.telegram_token and segredos.telegram_chat_ids:
        mensagens = formatar_telegram(boletim, site_url=config.site_url, assistente=config.assistente)
        for chat_id in segredos.telegram_chat_ids:
            if _id_chat(chat_id) in boletim.telegram_ok:
                continue
            try:
                enviar_telegram(mensagens, segredos.telegram_token, [chat_id], cliente)
                boletim.telegram_ok.append(_id_chat(chat_id))
                salvar(boletim, pasta)
            except Exception as erro:
                log.error("Falha no envio pelo Telegram: %s", _sem_segredos(erro))
        boletim.enviado_telegram = all(_id_chat(c) in boletim.telegram_ok for c in segredos.telegram_chat_ids)
        salvar(boletim, pasta)

    if not boletim.enviado_email and segredos.gmail_user and segredos.email_destinatarios:
        try:
            enviar_email(*formatar_email(boletim, site_url=config.site_url, assistente=config.assistente), segredos,
                         smtp_factory=smtp_factory, remetente_nome=config.assistente)
            boletim.enviado_email = True
            salvar(boletim, pasta)
        except Exception as erro:
            log.error("Falha no envio do e-mail: %s", type(erro).__name__)

    return boletim


def _canal_pendente(b: Boletim, segredos: Segredos) -> bool:
    tg = bool(segredos.telegram_token and segredos.telegram_chat_ids) and not b.enviado_telegram
    em = bool(segredos.gmail_user and segredos.email_destinatarios) and not b.enviado_email
    return tg or em


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Gera e envia o boletim diário do Radar DP.")
    parser.add_argument("--data", type=date.fromisoformat, default=datetime.now(ZoneInfo("America/Sao_Paulo")).date())
    parser.add_argument("--raiz", type=Path, default=Path("."))
    parser.add_argument("--sem-envio", action="store_true",
                        help="só monta e salva o boletim (o workflow faz push antes de enviar)")
    args = parser.parse_args(argv)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # o log de URL do httpx exporia o token do bot

    config = carregar_config(args.raiz / "config.yaml")
    segredos = Segredos.do_ambiente()
    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as cliente:
        boletim = executar(args.data, args.raiz, config, segredos, cliente, enviar=not args.sem_envio)
    try:
        cal = Calendario(config.uf, config.feriados_locais)
    except ValueError as erro:  # feriado local mal digitado não derruba o site nem o boletim
        log.error("Feriados locais ignorados: %s", erro)
        cal = Calendario(config.uf)
    gerar_site(args.raiz / "data" / "boletins", args.raiz / "site_src",
               regras_path=args.raiz / "data" / "prazos.yaml", cal=cal, hoje=args.data)
    if boletim is not None and not args.sem_envio and _canal_pendente(boletim, segredos):
        log.error("Algum canal configurado não recebeu o boletim")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
