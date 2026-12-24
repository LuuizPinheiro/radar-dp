"""Rotina diária: coleta → filtro → resumo → salva → envia → site.

Uso: python -m radar_dp.executar [--data AAAA-MM-DD] [--raiz .]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import smtplib
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from radar_dp.boletim import carregar, formatar_email, formatar_telegram, salvar, teclado_telegram, ultimo_salvo
from radar_dp.config import Config, Segredos, carregar_config
from radar_dp.envio import enviar_email, enviar_telegram
from radar_dp.filtro import Vistos, prefiltrar
from radar_dp.fontes import Fonte, coletar_todas, criar_fontes
from radar_dp.fontes.rede import descrever_erro as _sem_segredos
from radar_dp.ia import gerar
from radar_dp.modelos import AlertaPrazo, Boletim, Falha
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


ULTIMO_DISPARO = time(7, 15)  # antes disso, o despertador ainda tenta de novo


def horario_permitido(evento: str, hora: int) -> bool:
    """O cron reserva do GitHub pode atrasar horas: de noite e de madrugada ele não envia nada."""
    return evento != "schedule" or 6 <= hora < 20


def _janela(data: date, pasta: Path) -> tuple[date, date]:
    ultimo = ultimo_salvo(pasta)
    if ultimo is None or ultimo >= data:
        return data - timedelta(days=1), data
    # Começa NO dia do último boletim: o que saiu depois das 06:30 daquele dia ainda não foi
    # enviado. Itens repetidos são descartados por `Vistos`.
    return max(ultimo, data - timedelta(days=JANELA_MAXIMA)), data


def _lidas_ate(raiz: Path) -> dict[str, date]:
    """Último dia lido com sucesso em cada fonte."""
    caminho = raiz / "data" / "coleta.json"
    if not caminho.exists():
        return {}
    try:
        return {nome: date.fromisoformat(d) for nome, d in json.loads(caminho.read_text(encoding="utf-8")).items()}
    except (ValueError, TypeError, AttributeError):  # registro corrompido: volta à janela normal
        log.warning("data/coleta.json inválido; usando a janela normal")
        return {}


def _aviso_falhas(falhas: list[Falha]) -> str:
    nomes = ", ".join(dict.fromkeys(f.fonte for f in falhas))
    return f"Não consegui consultar hoje: {nomes}. Tento de novo no próximo boletim."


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
            fontes: list[Fonte], gerar_fn: Callable[[str], str], adiar_se_vazio: bool = False) -> Boletim | None:
    pasta = raiz / "data" / "boletins"
    desde, ate = _janela(data, pasta)
    log.info("Coletando de %s a %s", desde, ate)
    # Fonte que falhou antes é relida desde o último dia em que abriu, para nada se perder.
    lidas = _lidas_ate(raiz)
    limite = data - timedelta(days=JANELA_MAXIMA)
    brutos, falhas = coletar_todas(fontes, desde, ate, cliente,
                                   {nome: max(min(d, desde), limite) for nome, d in lidas.items()})
    if os.environ.get("GITHUB_ACTIONS"):
        for f in falhas:  # aparece na página da execução, sem precisar abrir o log
            print(f"::warning title=Fonte indisponível::{f.fonte}: {f.erro}")
    com_falha = {f.fonte for f in falhas}
    sem_fontes = bool(fontes) and len(falhas) == len(fontes)
    if sem_fontes and adiar_se_vazio:
        log.warning("Nenhuma fonte abriu; o boletim espera o próximo disparo")
        return None
    vistos = Vistos.carregar(raiz / "data" / "vistos.json", hoje=data)
    candidatos = vistos.novos(prefiltrar(brutos, config.palavras_chave, config.orgaos))
    log.info("%d itens coletados, %d candidatos novos", len(brutos), len(candidatos))
    itens, avisos_resumo = resumir(candidatos, gerar_fn)
    boletim = Boletim(data, itens, avisos_resumo, falhas=falhas, sem_fontes=sem_fontes)
    if primeiro_dia_util_da_semana(data):
        inicio, fim = semana_anterior(data)
        log.info("Montando o resumo da semana de %s a %s", inicio, fim)
        brutos_sem, falhas_sem = coletar_todas(fontes, inicio, fim, cliente)
        semana, destaques, avisos_res = montar_semana(
            data, pasta, prefiltrar(brutos_sem, config.palavras_chave, config.orgaos), gerar_fn)
        boletim.semana, boletim.semana_inicio, boletim.destaques_semana = semana, inicio, destaques
        boletim.falhas = falhas + [f for f in falhas_sem if f.fonte not in com_falha]
        for aviso in avisos_res:
            if aviso not in boletim.avisos:
                boletim.avisos.append(aviso)
    if boletim.falhas and not sem_fontes:  # sem nenhuma fonte, o próprio texto do boletim já diz
        boletim.avisos.insert(0, _aviso_falhas(boletim.falhas))
    try:
        boletim.prazos = _prazos_do_dia(data, raiz, config)
    except Exception as erro:
        log.error("Falha no calendário de prazos: %s", type(erro).__name__)
        boletim.avisos.append(AVISO_PRAZOS)
    salvar(boletim, pasta)
    vistos.marcar(candidatos)
    vistos.salvar()
    for fonte in fontes:
        if fonte.nome not in com_falha:
            lidas[fonte.nome] = ate
        else:
            lidas.setdefault(fonte.nome, desde)
    (raiz / "data" / "coleta.json").write_text(
        json.dumps({n: d.isoformat() for n, d in sorted(lidas.items())}, ensure_ascii=False, indent=1), encoding="utf-8")
    return boletim


def _avisar_administrador(b: Boletim, segredos: Segredos, cliente: httpx.Client, reserva: str) -> bool:
    """Detalhes técnicos vão só para quem cuida do robô. Devolve True se enviou."""
    linhas = [f"• {f.fonte}: {f.erro}" for f in b.falhas]
    if reserva:
        linhas.append(f"• Despertador: não disparou; o boletim saiu às {reserva} pelo agendamento reserva.")
    if not linhas or not segredos.telegram_admin or not segredos.telegram_token:
        return False
    texto = f"🔧 <b>Radar DP</b>: aviso técnico de {b.data:%d/%m}\n" + escape("\n".join(linhas))
    enviar_telegram([texto], segredos.telegram_token, [segredos.telegram_admin], cliente)
    return True


def executar(data: date, raiz: Path, config: Config, segredos: Segredos, cliente: httpx.Client,
             fontes: list[Fonte] | None = None, gerar_fn: Callable[[str], str] | None = None,
             smtp_factory=smtplib.SMTP_SSL, enviar: bool = True,
             adiar_se_vazio: bool = False, reserva: str = "") -> Boletim | None:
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
        boletim = _montar(data, raiz, config, cliente, fontes if fontes is not None else criar_fontes(config), gerar_fn,
                          adiar_se_vazio)
        if boletim is None:
            return None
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
                enviar_telegram(mensagens, segredos.telegram_token, [chat_id], cliente,
                                teclado=teclado_telegram(config.site_url))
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

    if not boletim.aviso_tecnico_enviado:
        try:
            if _avisar_administrador(boletim, segredos, cliente, reserva):
                boletim.aviso_tecnico_enviado = True
                salvar(boletim, pasta)
        except Exception as erro:  # nunca atrapalha o boletim
            log.error("Falha no aviso técnico: %s", _sem_segredos(erro))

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

    agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
    evento = os.environ.get("GITHUB_EVENT_NAME", "")
    if not horario_permitido(evento, agora.hour):
        log.warning("Agendamento reserva fora de hora (%s); nada a fazer", f"{agora:%H:%M}")
        return 0

    config = carregar_config(args.raiz / "config.yaml")
    segredos = Segredos.do_ambiente()
    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as cliente:
        boletim = executar(args.data, args.raiz, config, segredos, cliente, enviar=not args.sem_envio,
                           adiar_se_vazio=evento == "workflow_dispatch" and agora.time() < ULTIMO_DISPARO,
                           reserva=f"{agora:%H:%M}" if evento == "schedule" else "")
    try:
        cal = Calendario(config.uf, config.feriados_locais)
    except ValueError as erro:  # feriado local mal digitado não derruba o site nem o boletim
        log.error("Feriados locais ignorados: %s", erro)
        cal = Calendario(config.uf)
    gerar_site(args.raiz / "data" / "boletins", args.raiz / "site_src",
               regras_path=args.raiz / "data" / "prazos.yaml", cal=cal, hoje=args.data,
               assistente=config.assistente)
    if boletim is not None and not args.sem_envio and _canal_pendente(boletim, segredos):
        log.error("Algum canal configurado não recebeu o boletim")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
