"""Cadastro do administrador do zero e recuperação da senha dele, por e-mail."""
import pandas as pd
import streamlit as st

import autorizacao
import sqlite_services as db

MINIMO_SENHA = 6


def admin_principal():
    return db.meta_obter("admin_principal")


def _validar_senha(nova, confirmacao):
    if len(nova) < MINIMO_SENHA:
        return f"A senha deve ter pelo menos {MINIMO_SENHA} caracteres."
    if nova != confirmacao:
        return "As senhas não conferem."
    return ""


def cadastrar_admin(nome, usuario, senha, confirmacao, codigo):
    nome = str(nome or "").strip()
    usuario = str(usuario or "").strip().lower().replace(" ", "")
    senha, confirmacao = str(senha or "").strip(), str(confirmacao or "").strip()
    if admin_principal():
        return False, "O administrador já foi cadastrado."
    if not nome or not usuario:
        return False, "Preencha nome e usuário."
    erro = _validar_senha(senha, confirmacao)
    if erro:
        return False, erro
    if not autorizacao.verificar("cadastro", codigo):
        return False, "Código inválido ou vencido."
    df = db.carregar_usuarios()
    df = df[df["usuario"] != usuario].copy()
    df["ativo"] = "Não"  # começa do zero: os demais acessos ficam desativados
    novo = pd.DataFrame([{"usuario": usuario, "nome_exibicao": nome,
                          "senha_hash": db.gerar_hash_senha(senha),
                          "perfil": "Administrador", "ativo": "Sim"}])
    db.salvar_usuarios_tabela(pd.concat([df, novo], ignore_index=True))
    db.meta_definir("admin_principal", usuario)
    return True, "Administrador cadastrado. Entre com o novo usuário e senha."


def redefinir_senha(codigo, nova, confirmacao):
    nova, confirmacao = str(nova or "").strip(), str(confirmacao or "").strip()
    usuario = admin_principal()
    erro = _validar_senha(nova, confirmacao)
    if erro:
        return False, erro
    if not usuario or not autorizacao.verificar("senha", codigo):
        return False, "Código inválido ou vencido."
    df = db.carregar_usuarios()
    linhas = df.index[df["usuario"] == usuario].tolist()
    if not linhas:
        return False, "Administrador não encontrado."
    df.at[linhas[0], "senha_hash"] = db.gerar_hash_senha(nova)
    df.at[linhas[0], "perfil"] = "Administrador"
    df.at[linhas[0], "ativo"] = "Sim"
    db.salvar_usuarios_tabela(df)
    return True, f"Senha de '{usuario}' alterada. Entre com a nova senha."


def _mostrar(resultado):
    (st.success if resultado[0] else st.error)(resultado[1])


def tela_cadastro_admin():
    st.markdown("#### Cadastrar administrador")
    st.caption(f"O código de confirmação vai somente para {autorizacao.email_admin()}.")
    with st.form("form_admin"):
        nome = st.text_input("Seu nome", key="adm_nome")
        usuario = st.text_input("Usuário", key="adm_usuario")
        senha = st.text_input("Senha", type="password", key="adm_senha")
        conf = st.text_input("Confirmar senha", type="password", key="adm_conf")
        pedir = st.form_submit_button("1. Enviar código para meu e-mail", width="stretch")
        codigo = st.text_input("Código recebido", key="adm_codigo")
        cadastrar = st.form_submit_button("2. Cadastrar administrador", type="primary", width="stretch")
    if pedir:
        _mostrar(autorizacao.solicitar("cadastro"))
    if cadastrar:
        ok, msg = cadastrar_admin(nome, usuario, senha, conf, codigo)
        if ok:
            st.session_state["aviso_login"] = msg
            st.rerun()
        st.error(msg)


def tela_recuperacao():
    st.caption(f"Recuperação da senha do administrador. O código vai para {autorizacao.email_admin()}.")
    with st.form("form_recuperar"):
        pedir = st.form_submit_button("1. Enviar código para meu e-mail", width="stretch")
        codigo = st.text_input("Código recebido", key="rec_codigo")
        nova = st.text_input("Nova senha", type="password", key="rec_nova")
        conf = st.text_input("Confirmar nova senha", type="password", key="rec_conf")
        enviar = st.form_submit_button("2. Redefinir senha", type="primary", width="stretch")
    if pedir:
        _mostrar(autorizacao.solicitar("senha"))
    if enviar:
        _mostrar(redefinir_senha(codigo, nova, conf))
    st.button("Voltar ao login", key="rec_voltar", width="stretch",
              on_click=lambda: st.session_state.update({"login_recuperando": False}))
