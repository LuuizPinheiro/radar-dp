"""Entrega do boletim: Telegram (Bot API) e e-mail (Gmail SMTP com senha de app)."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formataddr

import httpx

from radar_dp.config import Segredos


def enviar_telegram(mensagens: list[str], token: str, chat_ids: list[str], cliente: httpx.Client) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for chat_id in chat_ids:
        for texto in mensagens:
            r = cliente.post(url, json={
                "chat_id": chat_id,
                "text": texto,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }, timeout=30)
            r.raise_for_status()


def enviar_email(assunto: str, texto: str, html: str, segredos: Segredos, smtp_factory=smtplib.SMTP_SSL,
                 remetente_nome: str = "") -> None:
    if not segredos.email_destinatarios:
        return
    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = formataddr((remetente_nome, segredos.gmail_user)) if remetente_nome else segredos.gmail_user
    msg["To"] = segredos.gmail_user
    msg["Bcc"] = ", ".join(segredos.email_destinatarios)
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    with smtp_factory("smtp.gmail.com", 465) as smtp:
        smtp.login(segredos.gmail_user, segredos.gmail_app_password)
        smtp.send_message(msg)
