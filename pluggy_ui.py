"""Seção Pluggy (BB/Itaú) da tela Importar e conciliar.

Busca saldos/movimentações e devolve um DataFrame no schema de importação
para a prévia/conciliação existente — nada é gravado sem confirmação.
Tokens só nos Secrets (pluggy_client_id/pluggy_refresh_token); conectar e
reconectar é ação do administrador. Cache de 1h entre buscas automáticas.
"""
import json
import time
from datetime import date, timedelta

import streamlit as st

import pluggy_client as pluggy
from pluggy_importacao import converter_transacoes
from sqlite_services import meta_definir, meta_obter

CACHE_SEGUNDOS = 3600


def _secret(nome):
    try:
        return str(st.secrets.get(nome, "") or "").strip().strip('"\'').strip()
    except Exception:
        return ""


def _endereco_app():
    try:
        host = st.context.headers.get("host", "")
    except Exception:
        host = ""
    return f"https://{host}/" if host else ""


def _concluir_callback():
    """Retorno do OAuth (?code=&state=): troca o código e guarda as linhas."""
    params = st.query_params
    code, state = params.get("code", ""), params.get("state", "")
    if not code or not state:
        return
    bruto = meta_obter("pluggy_oauth_pendente")
    pendente = json.loads(bruto) if bruto else {}
    if pendente.get("state") != state:
        return
    try:
        tokens = pluggy.trocar_codigo(pendente["client_id"], code,
                                      pendente["redirect_uri"], pendente["verifier"])
        meta_definir("pluggy_oauth_pendente", "")
        st.session_state["pluggy_linhas_secrets"] = (
            f'pluggy_client_id = "{pendente["client_id"]}"\n'
            f'pluggy_refresh_token = "{tokens.get("refresh_token", "")}"')
        st.session_state["pluggy_feedback"] = "Pluggy conectado. Cole as linhas nos Secrets."
    except pluggy.PluggyErro as erro:
        st.session_state["pluggy_feedback"] = str(erro)
    st.query_params.clear()


def _buscar(cartao_itau, dias=90):
    client_id, refresh = _secret("pluggy_client_id"), _secret("pluggy_refresh_token")
    if not client_id or not refresh:
        raise pluggy.PluggyErro("Pluggy ainda não conectado: o administrador conecta abaixo "
                                "e cola as duas linhas nos Secrets.")
    tokens = pluggy.renovar_token(client_id, refresh)
    if tokens.get("refresh_token") and tokens["refresh_token"] != refresh:
        st.session_state["pluggy_linhas_secrets"] = (
            f'pluggy_client_id = "{client_id}"\n'
            f'pluggy_refresh_token = "{tokens["refresh_token"]}"')
        st.session_state["pluggy_feedback"] = ("O Pluggy trocou o refresh token: atualize "
                                              "os Secrets com a linha nova.")
    dados = pluggy.buscar_tudo(tokens["access_token"],
                               date.today() - timedelta(days=dias), date.today())
    meta_definir("pluggy_ultima_busca", str(time.time()))
    meta_definir("pluggy_saldos", json.dumps(pluggy.resumir_saldos(dados)))
    return converter_transacoes(dados["transacoes"], dados["contas_por_id"], cartao_itau)


def secao_pluggy(cartao_itau="", eh_admin=False, ocultar=False):
    """Retorna DataFrame de movimentações quando o usuário pede a busca."""
    _concluir_callback()
    st.markdown("#### Pluggy (BB/Itaú)")
    ultima = meta_obter("pluggy_ultima_busca")
    if ultima:
        st.caption("Última busca: " + time.strftime(
            "%d/%m/%Y %H:%M", time.localtime(float(ultima))) + " (cache de 1h).")
    if st.session_state.get("pluggy_feedback"):
        st.info(st.session_state.pop("pluggy_feedback"))
    if st.session_state.get("pluggy_linhas_secrets"):
        st.code(st.session_state["pluggy_linhas_secrets"], language="toml")
        st.caption("Cole em share.streamlit.io → Settings → Secrets. Não mande no chat.")
    dias = st.selectbox("Período da busca", [30, 60, 90, 180], index=2,
                        format_func=lambda d: f"Últimos {d} dias", key="pluggy_dias")
    resultado = None
    automatica = (eh_admin and _secret("pluggy_refresh_token") and
                  not st.session_state.get("pluggy_auto_tentou") and
                  (not ultima or time.time() - float(ultima) > CACHE_SEGUNDOS))
    if automatica:
        st.session_state["pluggy_auto_tentou"] = True
    if st.button("Buscar movimentações no Pluggy", key="pluggy_buscar",
                 type="primary", width="stretch") or automatica:
        try:
            with st.spinner("Buscando BB/Itaú no Pluggy…"):
                resultado = _buscar(cartao_itau, dias)
            st.success(f"{len(resultado)} movimentações encontradas. "
                       "Confira a prévia de conciliação abaixo antes de confirmar.")
        except pluggy.PluggyErro as erro:
            st.error(str(erro))
    if eh_admin:
        with st.expander("Conectar / reconectar o Pluggy (administrador)"):
            endereco = st.text_input("Endereço do app", value=_endereco_app(),
                                     key="pluggy_redirect")
            if st.button("Gerar link de autorização", key="pluggy_gerar_link"):
                try:
                    client_id = pluggy.registrar_cliente(endereco)
                    verifier, challenge = pluggy.novo_pkce()
                    state = pluggy.secrets.token_urlsafe(24)
                    meta_definir("pluggy_oauth_pendente", json.dumps({
                        "client_id": client_id, "verifier": verifier,
                        "state": state, "redirect_uri": endereco}))
                    st.session_state["pluggy_link"] = pluggy.url_autorizacao(
                        client_id, endereco, challenge, state)
                except pluggy.PluggyErro as erro:
                    st.error(str(erro))
            if st.session_state.get("pluggy_link"):
                st.link_button("Abrir o Pluggy e aprovar BB/Itaú",
                               st.session_state["pluggy_link"], width="stretch")
                st.caption("Depois da aprovação você volta ao app. Se o Pluggy pedir "
                           "aprovação do app, libere em passport.pluggy.ai/acessos.")
    return resultado
