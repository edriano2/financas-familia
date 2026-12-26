"""Recuperação de senha por código definido nos Secrets.

Só quem administra a instalação lê os Secrets, por isso o código serve de prova
de identidade sem precisar de servidor de e-mail.
"""
import hmac
import json
import time

import pandas as pd
import streamlit as st

import autorizacao
from sqlite_services import (carregar_usuarios, gerar_hash_senha, meta_definir,
                             meta_obter, salvar_usuarios_tabela)

MINIMO_CODIGO = 8
MINIMO_SENHA = 6
MAX_ERROS = 5
BLOQUEIO_SEGUNDOS = 900


def _config():
    try:
        return dict(st.secrets.get("app_config", {}) or {})
    except Exception:
        return {}


def redefinir_senha(usuario, codigo, nova, confirmacao):
    """Retorna (sucesso, mensagem)."""
    cfg = _config()
    correto = str(cfg.get("codigo_recuperacao", "") or "").strip()
    if len(correto) < MINIMO_CODIGO or correto.startswith("DEFINA"):
        correto = ""
    if not correto and not autorizacao.configurado():
        return False, (f"Recuperação desativada. Defina codigo_recuperacao (mínimo "
                       f"{MINIMO_CODIGO} caracteres) em [app_config] nos Secrets.")
    estado = json.loads(meta_obter("recuperacao_tentativas") or "{}")
    if time.time() < estado.get("bloqueado_ate", 0):
        return False, "Muitas tentativas. Aguarde 15 minutos."
    admin = str(cfg.get("admin_usuario") or "edriano").strip().lower()
    usuario = str(usuario or "").strip().lower() or admin
    informado = str(codigo or "").strip()
    # valida a senha antes, para não gastar o código de uso único
    nova = str(nova or "").strip()
    if len(nova) < MINIMO_SENHA:
        return False, f"A nova senha deve ter pelo menos {MINIMO_SENHA} caracteres."
    if nova != str(confirmacao or "").strip():
        return False, "As senhas não conferem."
    fixo = correto and hmac.compare_digest(informado.encode(), correto.encode())
    if not fixo and not autorizacao.verificar("senha", usuario, informado):
        erros = estado.get("erros", 0) + 1
        novo = {"erros": erros}
        if erros >= MAX_ERROS:
            novo = {"erros": 0, "bloqueado_ate": time.time() + BLOQUEIO_SEGUNDOS}
        meta_definir("recuperacao_tentativas", json.dumps(novo))
        return False, "Usuário ou código de recuperação incorretos."

    df = carregar_usuarios()
    linhas = df.index[df["usuario"] == usuario].tolist()
    if not linhas:
        if usuario != admin:
            return False, "Usuário ou código de recuperação incorretos."
        df = pd.concat([df, pd.DataFrame([{
            "usuario": admin, "nome_exibicao": admin.capitalize(), "senha_hash": "",
            "perfil": "Administrador", "ativo": "Sim"}])], ignore_index=True)
        linhas = df.index[df["usuario"] == usuario].tolist()
    i = linhas[0]
    df.at[i, "senha_hash"] = gerar_hash_senha(nova)
    if usuario == admin:  # o administrador principal recupera o acesso completo
        df.at[i, "perfil"] = "Administrador"
        df.at[i, "ativo"] = "Sim"
    salvar_usuarios_tabela(df)
    meta_definir("recuperacao_tentativas", "{}")
    return True, f"Senha de '{usuario}' alterada. Entre com a nova senha."


def tela_recuperacao():
    with st.form("form_recuperar"):
        usuario = st.text_input("Usuário", placeholder="Em branco = administrador", key="rec_usr")
        codigo = st.text_input("Código (WhatsApp ou recuperação)", type="password", key="rec_codigo")
        nova = st.text_input("Nova senha", type="password", key="rec_nova")
        conf = st.text_input("Confirmar nova senha", type="password", key="rec_conf")
        pedir = st.form_submit_button("Enviar código pelo WhatsApp", width="stretch")
        enviar = st.form_submit_button("Redefinir senha", type="primary", width="stretch")
    if pedir:
        alvo = usuario.strip().lower() or str(_config().get("admin_usuario") or "edriano").lower()
        ok, msg = autorizacao.solicitar("senha", alvo, f"troca de senha de '{alvo}'")
        (st.success if ok else st.error)(msg)
    if enviar:
        ok, msg = redefinir_senha(usuario, codigo, nova, conf)
        (st.success if ok else st.error)(msg)
    st.button("Voltar ao login", key="rec_voltar", width="stretch",
              on_click=lambda: st.session_state.update({"login_recuperando": False}))
