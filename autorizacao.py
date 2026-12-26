"""Autorização pelo WhatsApp do administrador (envio via CallMeBot).

O código vai somente para o número definido nos Secrets, nunca para um número
digitado na tela. Vale 10 minutos, serve uma vez e é preso a um pedido.
"""
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.parse
import urllib.request

import streamlit as st

from sqlite_services import meta_definir, meta_obter

URL = "https://api.callmebot.com/whatsapp.php"
VALIDADE = 600
INTERVALO = 60
MAX_POR_HORA = 5
MAX_ERROS = 5


def _config():
    try:
        cfg = st.secrets.get("app_config", {}) or {}
        numero = re.sub(r"\D", "", str(cfg.get("whatsapp_numero", "") or ""))
        return numero, str(cfg.get("whatsapp_apikey", "") or "").strip()
    except Exception:
        return "", ""


def configurado():
    numero, chave = _config()
    return bool(numero and chave and not chave.startswith("DEFINA"))


def _enviar(numero, chave, texto):
    url = URL + "?" + urllib.parse.urlencode(
        {"phone": "+" + numero, "text": texto, "apikey": chave})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            corpo = r.read().decode("utf-8", "ignore").lower()
            return r.status == 200 and "invalid" not in corpo and "error" not in corpo
    except OSError:
        return False


def _marca(finalidade, usuario, codigo):
    return hashlib.sha256(f"{finalidade}|{usuario}|{codigo}".encode()).hexdigest()


def solicitar(finalidade, usuario, descricao):
    """Envia o código ao administrador. Retorna (sucesso, mensagem)."""
    if not configurado():
        return False, "Autorização por WhatsApp ainda não configurada nos Secrets."
    agora = time.time()
    envios = [t for t in json.loads(meta_obter("whats_envios") or "[]") if agora - t < 3600]
    if envios and agora - envios[-1] < INTERVALO:
        return False, "Aguarde 1 minuto para pedir outro código."
    if len(envios) >= MAX_POR_HORA:
        return False, "Limite de pedidos atingido. Tente daqui a 1 hora."
    meta_definir("whats_envios", json.dumps(envios + [agora]))
    codigo = f"{secrets.randbelow(10**6):06d}"
    texto = (f"Finanças da Família: {descricao}. Código: {codigo} (vale 10 min). "
             "Só repasse se você autoriza.")
    if not _enviar(*_config(), texto):
        return False, "Não consegui enviar o WhatsApp. Confira o número e a apikey."
    meta_definir(f"whats_{finalidade}", json.dumps(
        {"marca": _marca(finalidade, usuario, codigo), "expira": agora + VALIDADE, "erros": 0}))
    return True, "Código enviado ao WhatsApp do administrador."


def verificar(finalidade, usuario, codigo):
    pedido = json.loads(meta_obter(f"whats_{finalidade}") or "{}")
    if not pedido or time.time() > pedido["expira"] or pedido["erros"] >= MAX_ERROS:
        return False
    if hmac.compare_digest(pedido["marca"], _marca(finalidade, usuario, str(codigo or "").strip())):
        meta_definir(f"whats_{finalidade}", "")
        return True
    pedido["erros"] += 1
    meta_definir(f"whats_{finalidade}", json.dumps(pedido))
    return False
