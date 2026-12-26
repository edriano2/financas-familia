"""Códigos de uso único enviados somente ao e-mail do dono do app."""
import hashlib
import hmac
import json
import secrets
import smtplib
import time
from email.message import EmailMessage

import streamlit as st

from sqlite_services import meta_definir, meta_obter

EMAIL_PADRAO = "edriano2@gmail.com"
VALIDADE = 600
INTERVALO = 60
MAX_POR_HORA = 5
MAX_ERROS = 5


def _config():
    """(email do administrador, senha de app do Gmail)."""
    try:
        cfg = st.secrets.get("app_config", {}) or {}
    except Exception:
        cfg = {}
    email = str(cfg.get("admin_email") or EMAIL_PADRAO).strip()
    senha = str(cfg.get("email_senha_app") or "").replace(" ", "")
    return email, "" if senha.startswith("DEFINA") else senha


def email_admin():
    return _config()[0]


def configurado():
    return bool(_config()[1])


def _enviar(email, senha, texto):
    msg = EmailMessage()
    msg["Subject"] = "Finanças da Família: seu código"
    msg["From"] = msg["To"] = email
    msg.set_content(texto)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as servidor:
            servidor.login(email, senha)
            servidor.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError):
        return False


def _marca(finalidade, codigo):
    return hashlib.sha256(f"{finalidade}|{codigo}".encode()).hexdigest()


def solicitar(finalidade):
    if not configurado():
        return False, "Envio de e-mail não configurado: defina email_senha_app nos Secrets."
    agora = time.time()
    envios = [t for t in json.loads(meta_obter("email_envios") or "[]") if agora - t < 3600]
    if envios and agora - envios[-1] < INTERVALO:
        return False, "Aguarde 1 minuto para pedir outro código."
    if len(envios) >= MAX_POR_HORA:
        return False, "Limite de pedidos atingido. Tente daqui a 1 hora."
    meta_definir("email_envios", json.dumps(envios + [agora]))
    codigo = f"{secrets.randbelow(10**6):06d}"
    if not _enviar(*_config(), f"Código: {codigo} (vale 10 minutos).\n"
                              "Se você não pediu, ignore este e-mail."):
        return False, "Não consegui enviar o e-mail. Confira a senha de app do Gmail."
    meta_definir(f"codigo_{finalidade}", json.dumps(
        {"marca": _marca(finalidade, codigo), "expira": agora + VALIDADE, "erros": 0}))
    return True, "Código enviado para o e-mail do administrador."


def verificar(finalidade, codigo):
    pedido = json.loads(meta_obter(f"codigo_{finalidade}") or "{}")
    if not pedido or time.time() > pedido["expira"] or pedido["erros"] >= MAX_ERROS:
        return False
    if hmac.compare_digest(pedido["marca"], _marca(finalidade, str(codigo or "").strip())):
        meta_definir(f"codigo_{finalidade}", "")
        return True
    pedido["erros"] += 1
    meta_definir(f"codigo_{finalidade}", json.dumps(pedido))
    return False
