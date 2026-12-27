"""Seção Pluggy (BB/Itaú) da tela Pluggy.

Busca saldos/movimentações e devolve um DataFrame no schema de importação
para a prévia/conciliação existente — nada é gravado sem confirmação.
Tokens só nos Secrets (pluggy_client_id/pluggy_refresh_token); conectar e
reconectar é ação do administrador. Cache de 1h entre buscas automáticas.
"""
import hashlib
import json
import time
from datetime import date, timedelta

import streamlit as st

import diagnostico as diag
import pluggy_client as pluggy
from pluggy_importacao import converter_transacoes
import pandas as pd
from sqlite_services import carregar_dados, meta_definir, meta_obter, salvar_cartoes_tabela

CACHE_SEGUNDOS = 3600


def _secret(nome):
    """Aceita a chave no topo dos Secrets ou dentro de [app_config]."""
    try:
        valor = st.secrets.get(nome) or (st.secrets.get("app_config", {}) or {}).get(nome)
        return str(valor or "").strip().strip('"\'').strip()
    except Exception:
        return ""


def _marca(texto):
    return hashlib.sha256(str(texto).encode()).hexdigest()


def _credenciais():
    """Secrets ou, se mais novo, o token guardado no banco local."""
    client_id, refresh = _secret("pluggy_client_id"), _secret("pluggy_refresh_token")
    salvo = json.loads(meta_obter("pluggy_refresh_local") or "{}")
    if salvo and _marca(refresh) in salvo.get("bases", []):
        return salvo["client_id"], salvo["refresh"]
    return client_id, refresh


def _guardar_token(client_id, refresh, novo=False):
    atual = _secret("pluggy_refresh_token")
    salvo = {} if novo else json.loads(meta_obter("pluggy_refresh_local") or "{}")
    bases = set(salvo.get("bases", [])) | {_marca(atual)}
    if novo:
        bases.add(_marca(refresh))
    meta_definir("pluggy_refresh_local", json.dumps(
        {"client_id": client_id, "refresh": refresh, "bases": sorted(bases)}))


def _endereco_app():
    try:
        host = st.context.headers.get("host", "")
    except Exception:
        host = ""
    return f"https://{host}/" if host else ""


def concluir_conexao():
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
        if tokens.get("refresh_token"):
            _guardar_token(pendente["client_id"], tokens["refresh_token"], novo=True)
        st.session_state["pluggy_linhas_secrets"] = (
            f'pluggy_client_id = "{pendente["client_id"]}"\n'
            f'pluggy_refresh_token = "{tokens.get("refresh_token", "")}"')
        st.session_state["pluggy_feedback"] = "Pluggy conectado. Cole as linhas, na tela Pluggy, nos Secrets."
    except pluggy.PluggyErro as erro:
        st.session_state["pluggy_feedback"] = str(erro)
    st.query_params.clear()
    st.toast(st.session_state.get("pluggy_feedback", ""))


def _cadastrar_cartao_bb(contas):
    """Cria o cartão BB quando o Pluggy informa um crédito do Banco do Brasil."""
    bb = next((a for a in contas if str(a.get("type")).upper() == "CREDIT"
               and "brasil" in str(a.get("institution", "")).lower()), None)
    cartoes = carregar_dados()[5]
    if not bb or cartoes["cartao"].eq("Ourocard BB").any():
        return
    credito = bb.get("creditData") or {}
    def dia(chave, padrao):
        texto = str(credito.get(chave) or "")
        return int(texto[8:10]) if len(texto) >= 10 else padrao
    novo = dict(cartao="Ourocard BB", instituicao="Banco do Brasil", titular="Família / Casa",
                limite_total=str(bb.get("creditLimit") or credito.get("creditLimit") or 0),
                dia_fechamento=str(dia("balanceCloseDate", 1)),
                dia_vencimento=str(dia("balanceDueDate", 10)), aliases="")
    salvar_cartoes_tabela(pd.concat([cartoes, pd.DataFrame([novo])], ignore_index=True))


def _buscar(cartao_itau, dias=30, progresso=None, data_inicio=None, data_fim=None):
    client_id, refresh = _credenciais()
    if not client_id or not refresh:
        raise pluggy.PluggyErro("Pluggy ainda não conectado: o administrador conecta abaixo "
                                "e cola as duas linhas nos Secrets.")
    origem = "Secrets" if refresh == _secret("pluggy_refresh_token") else "banco local"
    diag.log(f"token usado: {origem}")
    tokens = pluggy.renovar_token(client_id, refresh)
    trocou = bool(tokens.get("refresh_token")) and tokens["refresh_token"] != refresh
    diag.log(f"autorização renovada; Pluggy trocou o token: {'sim' if trocou else 'não'}")
    if tokens.get("refresh_token") and tokens["refresh_token"] != refresh:
        _guardar_token(client_id, tokens["refresh_token"])
        st.session_state["pluggy_linhas_secrets"] = (
            f'pluggy_client_id = "{client_id}"\n'
            f'pluggy_refresh_token = "{tokens["refresh_token"]}"')
        st.session_state["pluggy_feedback"] = ("O Pluggy trocou o refresh token: atualize "
                                              "os Secrets com a linha nova.")
    inicio = data_inicio or (date.today() - timedelta(days=dias))
    fim = data_fim or date.today()
    dados = pluggy.buscar_tudo(tokens["access_token"], inicio, fim, progresso=progresso)
    meta_definir("pluggy_ultima_busca", str(time.time()))
    resumo_saldos = pluggy.resumir_saldos(dados)
    # Não perder meses já trazidos: histórico novo vence, antigo completa.
    try:
        anterior = json.loads(meta_obter("pluggy_saldos") or "{}")
        historico = dict(anterior.get("faturas_historico") or {})
        historico.update(resumo_saldos.get("faturas_historico") or {})
        resumo_saldos["faturas_historico"] = historico
        banco = dict(anterior.get("faturas_banco") or {})
        banco.update(resumo_saldos.get("faturas_banco") or {})
        resumo_saldos["faturas_banco"] = banco
    except Exception:
        pass
    meta_definir("pluggy_saldos", json.dumps(resumo_saldos))
    # Cartões são exibidos conforme a configuração vigente; não recriar Ourocard BB automaticamente.
    df = converter_transacoes(dados["transacoes"], dados["contas_por_id"], cartao_itau)
    if df.empty:
        raise pluggy.PluggyErro(
            f"Pluggy consultou {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}, mas não retornou "
            "lançamentos reconhecíveis. Os saldos foram atualizados; transações não foram gravadas."
        )
    return df


def secao_pluggy(cartao_itau="", eh_admin=False, ocultar=False):
    """Retorna DataFrame de movimentações quando o usuário pede a busca."""
    concluir_conexao()
    st.markdown("#### Pluggy (BB/Itaú)")
    ultima = meta_obter("pluggy_ultima_busca")
    if ultima:
        st.caption("Última busca: " + time.strftime(
            "%d/%m/%Y %H:%M", time.localtime(float(ultima))) + " (cache de 1h).")
    if st.session_state.get("pluggy_feedback"):
        st.info(st.session_state.pop("pluggy_feedback"))
    if eh_admin and st.session_state.get("pluggy_linhas_secrets"):
        st.code(st.session_state["pluggy_linhas_secrets"], language="toml")
        st.caption("Cole em share.streamlit.io → Settings → Secrets. Não mande no chat.")
    if st.button("Sincronizar agora (ano todo)", key="pluggy_buscar",
                 type="primary", width="stretch"):
        from sincronizacao import sincronizar
        try:
            with st.container(border=True):
                barra = st.progress(0, text="Preparando sincronização…")
                def atualizar(fracao, etapa):
                    barra.progress(max(0, min(100, int(fracao * 100))), text=etapa)
                st.success(sincronizar(progresso=atualizar)[1])
                barra.progress(100, text="Sincronização concluída.")
        except Exception as erro:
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
    return None
