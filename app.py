from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from google_services import (
    carregar_dados,
    salvar_lancamentos,
    salvar_novas_regras,
    upload_arquivo_drive,
)
from parsers import aplicar_regras_classificacao, parse_ofx, parse_pdf_fatura

st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💰",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 3rem; max-width: 680px; }
    div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        padding: 12px 14px;
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

GRUPOS_PADRAO = [
    "Alimentação",
    "Moradia",
    "Transporte",
    "Saúde",
    "Lazer",
    "Assinaturas",
    "Educação",
    "Outros",
    "Receitas",
]


def verificar_acesso():
    pin_correto = str(st.secrets.get("app_config", {}).get("family_pin", ""))
    if not pin_correto:
        return True

    if st.session_state.get("autenticado"):
        return True

    st.markdown("### 👨‍👩‍👧‍👦 Finanças da Família")
    st.caption("Digite o PIN de acesso da casa para continuar.")
    pin_digitado = st.text_input("PIN da Família", type="password", max_chars=8)
    if st.button("Entrar", type="primary", use_container_width=True):
        if pin_digitado == pin_correto:
            st.session_state["autenticado"] = True
            st.rerun()
        else:
            st.error("PIN incorreto.")
    return False


def formatar_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


if not verificar_acesso():
    st.stop()

st.markdown("### 👨‍👩‍👧‍👦 Finanças da Família")

df_lanc, df_regras, df_orc = carregar_dados()

aba_painel, aba_importar, aba_extrato = st.tabs(["📊 Painel", "📤 Importar", "📋 Lançamentos"])

# ==============================================================================
# ABA 1: PAINEL CONSOLIDADO
# ==============================================================================
with aba_painel:
    meses_disponiveis = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = datetime.now().strftime("%Y-%m")
    if mes_atual not in meses_disponiveis:
        meses_disponiveis.insert(0, mes_atual)

    col_f1, col_f2 = st.columns(2)
    with col_f1:
        mes_sel = st.selectbox("Mês de Referência", meses_disponiveis, index=0)
    with col_f2:
        contas = ["Todas"] + sorted(df_lanc["conta"].dropna().unique().tolist())
        conta_sel = st.selectbox("Conta / Cartão", contas, index=0)

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    if conta_sel != "Todas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]

    receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas

    c1, c2, c3 = st.columns(3)
    c1.metric("Receitas", formatar_brl(receitas))
    c2.metric("Despesas", formatar_brl(despesas))
    c3.metric("Saldo", formatar_brl(saldo))

    st.divider()

    df_desp = df_mes[df_mes["tipo"] == "Despesa"]
    if df_desp.empty:
        st.info("Nenhuma despesa registrada para este período. Use a aba **Importar** para subir um extrato.")
    else:
        st.markdown("**Gastos por Grupo**")
        resumo_grupo = (
            df_desp.groupby("grupo", as_index=False)["valor"]
            .sum()
            .sort_values("valor", ascending=False)
        )
        fig = px.pie(
            resumo_grupo,
            values="valor",
            names="grupo",
            hole=0.52,
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig.update_traces(textposition="inside", textinfo="percent+label")
        fig.update_layout(
            showlegend=False,
            margin=dict(t=10, b=10, l=10, r=10),
            height=300,
        )
        st.plotly_chart(fig, use_container_width=True)

        orcamento_total = df_orc["limite_mensal"].sum()
        if orcamento_total > 0:
            pct = min(despesas / orcamento_total, 1.0)
            st.markdown("**Orçamento Mensal**")
            st.progress(pct)
            st.caption(
                f"{(despesas / orcamento_total * 100):.0f}% utilizado — "
                f"{formatar_brl(despesas)} de {formatar_brl(orcamento_total)}"
            )

# ==============================================================================
# ABA 2: IMPORTAÇÃO E CLASSIFICAÇÃO
# ==============================================================================
with aba_importar:
    st.caption("Envie extratos bancários (OFX) ou faturas de cartão (PDF).")

    col_i1, col_i2 = st.columns([2, 1])
    with col_i1:
        nome_conta = st.text_input("Nome da Conta ou Cartão", placeholder="Ex: Nubank, Itaú CC, BB")
    with col_i2:
        ano_fatura = st.number_input("Ano (PDF)", min_value=2020, max_value=2035, value=datetime.now().year)

    arquivo = st.file_uploader("Selecione o arquivo OFX ou PDF", type=["ofx", "pdf"])

    if arquivo and nome_conta.strip():
        if st.button("Processar e Salvar", type="primary", use_container_width=True):
            file_bytes = arquivo.getvalue()
            ext = arquivo.name.split(".")[-1].lower()

            with st.spinner("Lendo lançamentos e arquivando no Google Drive..."):
                if ext == "ofx":
                    df_lido = parse_ofx(file_bytes, nome_conta.strip(), arquivo.name)
                    mime = "application/x-ofx"
                else:
                    df_lido = parse_pdf_fatura(file_bytes, nome_conta.strip(), arquivo.name, int(ano_fatura))
                    mime = "application/pdf"

                if df_lido.empty:
                    st.warning("Não foi possível identificar lançamentos neste arquivo. Verifique o formato do PDF.")
                else:
                    mes_principal = df_lido["mes_ref"].mode()[0]
                    link_drive, aviso_drive = upload_arquivo_drive(file_bytes, arquivo.name, mime, mes_principal)

                    ids_existentes = set(df_lanc["id_transacao"].astype(str).tolist())
                    df_novos = df_lido[~df_lido["id_transacao"].isin(ids_existentes)].copy()
                    df_novos = aplicar_regras_classificacao(df_novos, df_regras)

                    st.session_state["df_pendente"] = df_novos
                    st.session_state["link_drive"] = link_drive
                    st.session_state["aviso_drive"] = aviso_drive
                    st.session_state["qtd_duplicados"] = len(df_lido) - len(df_novos)

    if "df_pendente" in st.session_state:
        df_pend = st.session_state["df_pendente"]
        if st.session_state.get("link_drive"):
            st.success(f"Arquivo salvo no Google Drive! [Abrir no Drive]({st.session_state['link_drive']})")
        elif st.session_state.get("aviso_drive"):
            st.warning(st.session_state["aviso_drive"])

        if st.session_state.get("qtd_duplicados", 0) > 0:
            st.info(f"{st.session_state['qtd_duplicados']} lançamento(s) já existiam na planilha e foram ignorados.")

        if df_pend.empty:
            st.warning("Nenhum lançamento inédito para gravar.")
        else:
            st.markdown(f"**Conferir e Classificar ({len(df_pend)} novos lançamentos)**")
            grupos_lista = sorted(list(set(GRUPOS_PADRAO + df_orc["grupo"].tolist())))

            escolhas = []
            novas_regras = []

            for idx, row in df_pend.iterrows():
                with st.container(border=True):
                    c_desc, c_val = st.columns([3, 1])
                    c_desc.markdown(f"**{row['descricao']}**\n\n`{row['data']}` • {row['tipo']}")
                    c_val.markdown(f"**{formatar_brl(row['valor'])}**")

                    idx_padrao = grupos_lista.index(row["grupo"]) if row["grupo"] in grupos_lista else 0
                    grupo_escolhido = st.selectbox(
                        "Grupo de Gastos",
                        grupos_lista,
                        index=idx_padrao,
                        key=f"grp_{row['id_transacao']}",
                        label_visibility="collapsed",
                    )
                    escolhas.append(grupo_escolhido)

                    if row["grupo"] == "A Classificar" and grupo_escolhido != "A Classificar":
                        if st.checkbox("Salvar regra automática para este estabelecimento", key=f"reg_{row['id_transacao']}"):
                            palavra = " ".join(row["descricao"].split()[:2])
                            novas_regras.append((palavra, grupo_escolhido))

            if st.button("Gravar no Google Sheets", type="primary", use_container_width=True):
                df_pend["grupo"] = escolhas
                salvar_lancamentos(df_pend)
                salvar_novas_regras(novas_regras)
                del st.session_state["df_pendente"]
                st.success("Lançamentos gravados na planilha da família com sucesso!")
                st.rerun()

# ==============================================================================
# ABA 3: EXTRATO CONSOLIDADO
# ==============================================================================
with aba_extrato:
    if df_lanc.empty:
        st.info("Ainda não há lançamentos gravados.")
    else:
        busca = st.text_input("Buscar estabelecimento ou grupo", placeholder="Ex: Supermercado, Uber...")
        df_view = df_lanc.sort_values("data", ascending=False).copy()
        if busca.strip():
            mask = (
                df_view["descricao"].str.contains(busca, case=False, na=False)
                | df_view["grupo"].str.contains(busca, case=False, na=False)
            )
            df_view = df_view[mask]

        df_view["valor_fmt"] = df_view.apply(
            lambda r: f"+ {formatar_brl(r['valor'])}" if r["tipo"] == "Receita" else f"- {formatar_brl(r['valor'])}",
            axis=1,
        )
        st.dataframe(
            df_view[["data", "descricao", "grupo", "conta", "valor_fmt"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "data": "Data",
                "descricao": "Descrição",
                "grupo": "Grupo",
                "conta": "Conta",
                "valor_fmt": "Valor",
            },
        )
