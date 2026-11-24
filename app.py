from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from google_services import (
    adicionar_categoria_subcategoria,
    carregar_dados,
    reescrever_lancamentos,
    salvar_lancamentos,
    salvar_membros_tabela,
    salvar_novas_regras,
    salvar_orcamento_tabela,
    upload_arquivo_drive,
)
from parsers import aplicar_regras_classificacao, parse_ofx, parse_pdf_fatura

st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 2.3rem; padding-bottom: 3rem; max-width: 1040px; }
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


def verificar_acesso():
    pin_correto = str(st.secrets.get("app_config", {}).get("family_pin", ""))
    if not pin_correto:
        return True

    if st.session_state.get("autenticado"):
        return True

    st.markdown("### 👨‍👩‍👧‍👦 Finanças da Família")
    st.caption("Digite o PIN de acesso da casa para continuar.")
    pin_digitado = st.text_input("PIN da Família", type="password", max_chars=8, key="login_pin_input")
    if st.button("Entrar", type="primary", use_container_width=True, key="login_entrar_btn"):
        if pin_digitado == pin_correto:
            st.session_state["autenticado"] = True
            st.rerun()
        else:
            st.error("PIN incorreto.")
    return False


def formatar_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def obter_mapa_categorias(df_cat: pd.DataFrame) -> dict[str, list[str]]:
    mapa: dict[str, list[str]] = {}
    for _, r in df_cat.iterrows():
        cat = str(r["categoria"]).strip()
        sub = str(r["subcategoria"]).strip() or "Geral"
        if not cat:
            continue
        mapa.setdefault(cat, [])
        if sub not in mapa[cat]:
            mapa[cat].append(sub)
    if "A Classificar" not in mapa:
        mapa["A Classificar"] = ["Geral"]
    for cat in mapa:
        if "Geral" not in mapa[cat]:
            mapa[cat].append("Geral")
    return mapa


def mes_anterior_str(mes_ref: str) -> str:
    ano, mes = map(int, mes_ref.split("-"))
    if mes == 1:
        return f"{ano - 1}-12"
    return f"{ano}-{mes - 1:02d}"


if not verificar_acesso():
    st.stop()

st.markdown("### 👨‍👩‍👧‍👦 Finanças da Família")

df_lanc, df_cat, df_membros, df_regras, df_orc = carregar_dados()
mapa_cats = obter_mapa_categorias(df_cat)
lista_categorias = sorted(list(mapa_cats.keys()))

lista_titulares = sorted(
    list(
        {t for t in df_membros["titular"].dropna().tolist() if str(t).strip()}
        | {t for t in df_lanc["titular"].dropna().tolist() if str(t).strip()}
        | {"Família / Casa"}
    )
)

aba_painel, aba_importar, aba_extrato, aba_config = st.tabs(
    ["📊 Painel Analítico", "📤 Importar", "📋 Lançamentos", "⚙️ Cadastros & Orçamento"]
)

# ==============================================================================
# ABA 1: PAINEL ANALÍTICO
# ==============================================================================
with aba_painel:
    meses_com_dados = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = datetime.now().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    mes_default = st.session_state.get("ultimo_mes_importado")
    if mes_default not in meses_disponiveis:
        mes_default = meses_com_dados[0] if meses_com_dados else mes_atual

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        mes_sel = st.selectbox(
            "Mês de Referência",
            meses_disponiveis,
            index=meses_disponiveis.index(mes_default),
            key="painel_filtro_mes",
        )
    with col_f2:
        titulares_filtro = ["Todos"] + sorted(df_lanc["titular"].dropna().unique().tolist())
        titular_sel = st.selectbox("Titular / Membro", titulares_filtro, index=0, key="painel_filtro_titular")
    with col_f3:
        contas = ["Todas"] + sorted(df_lanc["conta"].dropna().unique().tolist())
        conta_sel = st.selectbox("Conta / Cartão", contas, index=0, key="painel_filtro_conta")
    with col_f4:
        cats_filtro = ["Todas"] + sorted(df_lanc["categoria"].dropna().unique().tolist())
        cat_sel = st.selectbox("Categoria", cats_filtro, index=0, key="painel_filtro_categoria")

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    df_ant = df_lanc[df_lanc["mes_ref"] == mes_anterior_str(mes_sel)].copy()

    if titular_sel != "Todos":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
        df_ant = df_ant[df_ant["titular"] == titular_sel]
    if conta_sel != "Todas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]
        df_ant = df_ant[df_ant["conta"] == conta_sel]
    if cat_sel != "Todas":
        df_mes = df_mes[df_mes["categoria"] == cat_sel]
        df_ant = df_ant[df_ant["categoria"] == cat_sel]

    receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas
    taxa_poupanca = ((saldo / receitas) * 100) if receitas > 0 else 0.0

    rec_ant = df_ant[df_ant["tipo"] == "Receita"]["valor"].sum()
    desp_ant = df_ant[df_ant["tipo"] == "Despesa"]["valor"].sum()

    delta_rec = f"{((receitas - rec_ant) / rec_ant * 100):+.1f}% vs mês ant." if rec_ant > 0 else None
    delta_desp = f"{((despesas - desp_ant) / desp_ant * 100):+.1f}% vs mês ant." if desp_ant > 0 else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Receitas", formatar_brl(receitas), delta=delta_rec)
    c2.metric("Despesas", formatar_brl(despesas), delta=delta_desp, delta_color="inverse")
    c3.metric("Resultado Líquido", formatar_brl(saldo))
    c4.metric("Taxa de Poupança", f"{taxa_poupanca:.1f}%")

    st.divider()

    df_desp = df_mes[df_mes["tipo"] == "Despesa"].copy()
    if df_desp.empty:
        st.info(
            f"Nenhuma despesa encontrada para os filtros selecionados em **{mes_sel}**"
            + (f" ({len(df_lanc)} lançamentos gravados no total)." if not df_lanc.empty else ".")
        )
    else:
        qtd_tx = len(df_desp)
        ticket_medio = despesas / qtd_tx if qtd_tx else 0.0
        maior_gasto = df_desp.loc[df_desp["valor"].idxmax()]

        s1, s2, s3 = st.columns(3)
        s1.metric("Qtd. Lançamentos", f"{qtd_tx}")
        s2.metric("Ticket Médio", formatar_brl(ticket_medio))
        s3.metric(
            "Maior Despesa",
            formatar_brl(maior_gasto["valor"]),
            delta=f"{maior_gasto['descricao'][:24]} ({maior_gasto['titular']})",
            delta_color="off",
        )

        # Linha 1 de Gráficos: Gastos por Conta/Cartão e Gastos por Titular/Membro
        col_ct1, col_ct2 = st.columns(2)
        with col_ct1:
            st.markdown("**1. Gastos por Conta / Cartão**")
            resumo_conta = (
                df_desp.groupby("conta", as_index=False)["valor"]
                .sum()
                .sort_values("valor", ascending=False)
            )
            resumo_conta["pct"] = (resumo_conta["valor"] / despesas * 100).round(1)
            resumo_conta["texto"] = resumo_conta.apply(
                lambda r: f"{formatar_brl(r['valor'])} ({r['pct']:.0f}%)", axis=1
            )
            fig_conta = px.bar(
                resumo_conta,
                x="conta",
                y="valor",
                text="texto",
                color="conta",
                color_discrete_sequence=px.colors.qualitative.Prism,
            )
            fig_conta.update_traces(textposition="outside")
            fig_conta.update_layout(
                showlegend=False,
                xaxis_title="",
                yaxis_title="",
                yaxis=dict(range=[0, resumo_conta["valor"].max() * 1.22]),
                margin=dict(t=15, b=10, l=10, r=10),
                height=310,
            )
            st.plotly_chart(fig_conta, use_container_width=True, key="chart_gastos_conta")

        with col_ct2:
            st.markdown("**2. Gastos por Titular / Membro da Família**")
            resumo_tit = (
                df_desp.groupby("titular", as_index=False)["valor"]
                .sum()
                .sort_values("valor", ascending=False)
            )
            resumo_tit["pct"] = (resumo_tit["valor"] / despesas * 100).round(1)
            resumo_tit["texto"] = resumo_tit.apply(
                lambda r: f"{formatar_brl(r['valor'])} ({r['pct']:.0f}%)", axis=1
            )
            fig_tit = px.bar(
                resumo_tit,
                x="titular",
                y="valor",
                text="texto",
                color="titular",
                color_discrete_sequence=px.colors.qualitative.Safe,
            )
            fig_tit.update_traces(textposition="outside")
            fig_tit.update_layout(
                showlegend=False,
                xaxis_title="",
                yaxis_title="",
                yaxis=dict(range=[0, resumo_tit["valor"].max() * 1.22]),
                margin=dict(t=15, b=10, l=10, r=10),
                height=310,
            )
            st.plotly_chart(fig_tit, use_container_width=True, key="chart_gastos_titular")

        # Linha 2 de Gráficos: Categoria e Subcategoria
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            st.markdown("**3. Distribuição por Categoria**")
            resumo_cat = (
                df_desp.groupby("categoria", as_index=False)["valor"]
                .sum()
                .sort_values("valor", ascending=False)
            )
            fig_cat = px.pie(
                resumo_cat,
                values="valor",
                names="categoria",
                hole=0.50,
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig_cat.update_traces(textposition="inside", textinfo="percent+label")
            fig_cat.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10), height=320)
            st.plotly_chart(fig_cat, use_container_width=True, key="chart_dist_categoria")

        with col_g2:
            st.markdown("**4. Detalhamento por Subcategoria**")
            resumo_sub = (
                df_desp.groupby(["categoria", "subcategoria"], as_index=False)["valor"]
                .sum()
                .sort_values("valor", ascending=True)
            )
            resumo_sub["rotulo"] = resumo_sub["categoria"] + " › " + resumo_sub["subcategoria"]
            fig_sub = px.bar(
                resumo_sub.tail(12),
                x="valor",
                y="rotulo",
                orientation="h",
                text_auto=".2s",
                color="categoria",
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig_sub.update_layout(
                showlegend=False,
                xaxis_title="",
                yaxis_title="",
                margin=dict(t=10, b=10, l=10, r=10),
                height=320,
            )
            st.plotly_chart(fig_sub, use_container_width=True, key="chart_detalhe_subcat")

        # Tabela Cruzada: Titular x Conta/Cartão
        st.markdown("**5. Matriz Analítica: Gastos por Membro da Família x Conta/Cartão**")
        matriz_tc = pd.pivot_table(
            df_desp,
            values="valor",
            index="titular",
            columns="conta",
            aggfunc="sum",
            fill_value=0.0,
        )
        matriz_tc["Total Membro"] = matriz_tc.sum(axis=1)
        matriz_tc = matriz_tc.sort_values("Total Membro", ascending=False)
        matriz_fmt = matriz_tc.map(formatar_brl)
        st.dataframe(matriz_fmt, use_container_width=True)

        # Tabela Analítica Orçado vs Realizado
        st.markdown("**6. Análise Orçado vs. Realizado por Categoria**")
        real_cat = df_desp.groupby("categoria", as_index=False)["valor"].sum().rename(columns={"valor": "Realizado"})
        orc_cat = df_orc.groupby("categoria", as_index=False)["limite_mensal"].sum().rename(columns={"limite_mensal": "Orçado"})
        comp_df = pd.merge(orc_cat, real_cat, on="categoria", how="outer").fillna(0.0)
        comp_df["Saldo_Orc"] = comp_df["Orçado"] - comp_df["Realizado"]
        comp_df["Pct_Uso"] = comp_df.apply(
            lambda r: (r["Realizado"] / r["Orçado"] * 100) if r["Orçado"] > 0 else (100.0 if r["Realizado"] > 0 else 0.0),
            axis=1,
        )
        comp_df = comp_df.sort_values("Realizado", ascending=False)

        comp_view = pd.DataFrame({
            "Categoria": comp_df["categoria"],
            "Orçado": comp_df["Orçado"].apply(formatar_brl),
            "Realizado": comp_df["Realizado"].apply(formatar_brl),
            "Saldo Disponível": comp_df["Saldo_Orc"].apply(formatar_brl),
            "% Utilizado": comp_df["Pct_Uso"].apply(lambda x: f"{x:.1f}%"),
        })
        st.dataframe(comp_view, use_container_width=True, hide_index=True)

        # Evolução Mensal e Gasto Diário
        col_e1, col_e2 = st.columns(2)
        with col_e1:
            st.markdown("**7. Evolução Mensal (Receitas x Despesas)**")
            df_evo = df_lanc.copy()
            if titular_sel != "Todos":
                df_evo = df_evo[df_evo["titular"] == titular_sel]
            if conta_sel != "Todas":
                df_evo = df_evo[df_evo["conta"] == conta_sel]
            evo_grp = df_evo.groupby(["mes_ref", "tipo"], as_index=False)["valor"].sum()
            fig_evo = px.bar(
                evo_grp,
                x="mes_ref",
                y="valor",
                color="tipo",
                barmode="group",
                color_discrete_map={"Receita": "#10b981", "Despesa": "#ef4444"},
            )
            fig_evo.update_layout(
                xaxis_title="",
                yaxis_title="",
                legend_title="",
                margin=dict(t=10, b=10, l=10, r=10),
                height=290,
            )
            st.plotly_chart(fig_evo, use_container_width=True, key="chart_evolucao_mensal")

        with col_e2:
            st.markdown("**8. Curva Acumulada de Gastos no Mês**")
            diario = df_desp.groupby("data", as_index=False)["valor"].sum().sort_values("data")
            diario["Acumulado"] = diario["valor"].cumsum()
            fig_acum = go.Figure()
            fig_acum.add_trace(
                go.Scatter(
                    x=diario["data"],
                    y=diario["Acumulado"],
                    mode="lines+markers",
                    fill="tozeroy",
                    line=dict(color="#1e3a8a", width=2.5),
                )
            )
            fig_acum.update_layout(
                xaxis_title="",
                yaxis_title="",
                margin=dict(t=10, b=10, l=10, r=10),
                height=290,
            )
            st.plotly_chart(fig_acum, use_container_width=True, key="chart_curva_acumulada")

# ==============================================================================
# ABA 2: IMPORTAÇÃO E CLASSIFICAÇÃO (TITULAR + CATEGORIA + SUBCATEGORIA)
# ==============================================================================
with aba_importar:
    st.caption("Envie extratos bancários (OFX) ou faturas de cartão (PDF) e atribua ao titular da família.")

    with st.expander("➕ Cadastrar Nova Categoria ou Subcategoria rápida"):
        nc1, nc2, nc3 = st.columns([1.3, 1.3, 1])
        with nc1:
            nova_cat_imp = st.text_input("Categoria", placeholder="Ex: Pets, Veículo...", key="imp_ncat")
        with nc2:
            nova_sub_imp = st.text_input("Subcategoria", placeholder="Ex: Ração, Veterinário...", key="imp_nsub")
        with nc3:
            novo_tipo_imp = st.selectbox("Tipo", ["Despesa", "Receita"], key="imp_ntipo")
        if st.button("Adicionar Categoria/Subcategoria", key="btn_add_cat_imp"):
            if nova_cat_imp.strip():
                adicionar_categoria_subcategoria(nova_cat_imp, nova_sub_imp, novo_tipo_imp)
                st.success(f"Adicionado: {nova_cat_imp} › {nova_sub_imp or 'Geral'}")
                st.rerun()
            else:
                st.warning("Informe o nome da categoria.")

    col_i1, col_i2, col_i3 = st.columns([1.6, 1.4, 0.9])
    with col_i1:
        nome_conta = st.text_input("Nome da Conta ou Cartão", placeholder="Ex: Nubank, Itaú CC, BB", key="imp_nome_conta")
    with col_i2:
        titular_arquivo = st.selectbox("Titular Padrão do Arquivo", lista_titulares, index=0, key="imp_titular_padrao")
    with col_i3:
        ano_fatura = st.number_input("Ano (PDF)", min_value=2020, max_value=2035, value=datetime.now().year, key="imp_ano_fatura")

    arquivo = st.file_uploader("Selecione o arquivo OFX ou PDF", type=["ofx", "pdf"], key="imp_file_uploader")

    if arquivo and nome_conta.strip():
        if st.button("Processar e Salvar", type="primary", use_container_width=True, key="imp_processar_btn"):
            file_bytes = arquivo.getvalue()
            ext = arquivo.name.split(".")[-1].lower()

            with st.spinner("Lendo lançamentos e arquivando no Google Drive..."):
                if ext == "ofx":
                    df_lido = parse_ofx(file_bytes, nome_conta.strip(), arquivo.name, titular_arquivo)
                    mime = "application/x-ofx"
                else:
                    df_lido = parse_pdf_fatura(
                        file_bytes, nome_conta.strip(), arquivo.name, int(ano_fatura), titular_arquivo
                    )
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

            tits_escolhidos = []
            cats_escolhidas = []
            subs_escolhidas = []
            novas_regras = []

            for seq_idx, (_, row) in enumerate(df_pend.iterrows()):
                uid = f"{seq_idx}_{row['id_transacao']}"
                with st.container(border=True):
                    c_desc, c_val = st.columns([3, 1])
                    c_desc.markdown(f"**{row['descricao']}**\n\n`{row['data']}` • {row['tipo']}")
                    c_val.markdown(f"**{formatar_brl(row['valor'])}**")

                    col_tit, col_cat, col_sub = st.columns([1.1, 1.2, 1.2])
                    tit_atual = row.get("titular", "Família / Casa")
                    if tit_atual not in lista_titulares:
                        tit_atual = lista_titulares[0]
                    with col_tit:
                        tit_esc = st.selectbox(
                            "Titular",
                            lista_titulares,
                            index=lista_titulares.index(tit_atual),
                            key=f"tit_{uid}",
                        )

                    cat_atual = row["categoria"] if row["categoria"] in lista_categorias else "A Classificar"
                    with col_cat:
                        cat_esc = st.selectbox(
                            "Categoria",
                            lista_categorias,
                            index=lista_categorias.index(cat_atual),
                            key=f"cat_{uid}",
                        )
                    subs_disponiveis = mapa_cats.get(cat_esc, ["Geral"])
                    sub_atual = row["subcategoria"] if row["subcategoria"] in subs_disponiveis else subs_disponiveis[0]
                    with col_sub:
                        sub_esc = st.selectbox(
                            "Subcategoria",
                            subs_disponiveis,
                            index=subs_disponiveis.index(sub_atual),
                            key=f"sub_{uid}",
                        )

                    tits_escolhidos.append(tit_esc)
                    cats_escolhidas.append(cat_esc)
                    subs_escolhidas.append(sub_esc)

                    if row["categoria"] == "A Classificar" and cat_esc != "A Classificar":
                        if st.checkbox(
                            "Salvar regra automática para este estabelecimento",
                            key=f"reg_{uid}",
                        ):
                            palavra = " ".join(row["descricao"].split()[:2])
                            novas_regras.append((palavra, cat_esc, sub_esc))

            if st.button("Gravar no Google Sheets", type="primary", use_container_width=True, key="imp_gravar_sheets_btn"):
                df_pend["titular"] = tits_escolhidos
                df_pend["categoria"] = cats_escolhidas
                df_pend["subcategoria"] = subs_escolhidas
                salvar_lancamentos(df_pend)
                salvar_novas_regras(novas_regras)
                st.session_state["ultimo_mes_importado"] = df_pend["mes_ref"].mode()[0]
                del st.session_state["df_pendente"]
                st.success("Lançamentos gravados na planilha da família com sucesso!")
                st.rerun()

# ==============================================================================
# ABA 3: EXTRATO CONSOLIDADO E RECLASSIFICAÇÃO
# ==============================================================================
with aba_extrato:
    if df_lanc.empty:
        st.info("Ainda não há lançamentos gravados.")
    else:
        f_col1, f_col2, f_col3, f_col4 = st.columns([1.4, 1, 1, 1])
        with f_col1:
            busca = st.text_input("Buscar descrição", placeholder="Ex: Supermercado, Uber...", key="ext_filtro_busca")
        with f_col2:
            filtro_mes_ext = st.selectbox(
                "Mês",
                ["Todos"] + sorted(df_lanc["mes_ref"].unique().tolist(), reverse=True),
                key="ext_filtro_mes",
            )
        with f_col3:
            filtro_tit_ext = st.selectbox(
                "Titular",
                ["Todos"] + sorted(df_lanc["titular"].unique().tolist()),
                key="ext_filtro_titular",
            )
        with f_col4:
            filtro_cat_ext = st.selectbox(
                "Categoria",
                ["Todas"] + sorted(df_lanc["categoria"].unique().tolist()),
                key="ext_filtro_categoria",
            )

        df_view = df_lanc.sort_values("data", ascending=False).copy()
        if busca.strip():
            df_view = df_view[df_view["descricao"].str.contains(busca, case=False, na=False)]
        if filtro_mes_ext != "Todos":
            df_view = df_view[df_view["mes_ref"] == filtro_mes_ext]
        if filtro_tit_ext != "Todos":
            df_view = df_view[df_view["titular"] == filtro_tit_ext]
        if filtro_cat_ext != "Todas":
            df_view = df_view[df_view["categoria"] == filtro_cat_ext]

        st.caption("Edite diretamente **Titular**, **Categoria** ou **Subcategoria** na tabela abaixo e salve:")
        todas_subs = sorted(list({s for subs in mapa_cats.values() for s in subs}))

        df_editado = st.data_editor(
            df_view[["id_transacao", "data", "descricao", "titular", "categoria", "subcategoria", "conta", "tipo", "valor"]],
            use_container_width=True,
            hide_index=True,
            disabled=["id_transacao", "data", "descricao", "conta", "tipo", "valor"],
            column_config={
                "id_transacao": None,
                "data": "Data",
                "descricao": "Descrição",
                "titular": st.column_config.SelectboxColumn("Titular", options=lista_titulares, required=True),
                "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
                "subcategoria": st.column_config.SelectboxColumn("Subcategoria", options=todas_subs, required=True),
                "conta": "Conta",
                "tipo": "Tipo",
                "valor": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f"),
            },
            key="editor_lancamentos",
        )

        if st.button("Salvar Alterações na Planilha", type="primary", key="ext_salvar_alteracoes_btn"):
            mapa_edicao = df_editado.set_index("id_transacao")[["titular", "categoria", "subcategoria"]].to_dict("index")
            df_atualizado = df_lanc.copy()
            for idx, r in df_atualizado.iterrows():
                tid = r["id_transacao"]
                if tid in mapa_edicao:
                    df_atualizado.at[idx, "titular"] = mapa_edicao[tid]["titular"]
                    df_atualizado.at[idx, "categoria"] = mapa_edicao[tid]["categoria"]
                    df_atualizado.at[idx, "subcategoria"] = mapa_edicao[tid]["subcategoria"]
            reescrever_lancamentos(df_atualizado)
            st.success("Alterações salvas na planilha!")
            st.rerun()

# ==============================================================================
# ABA 4: CADASTROS (MEMBROS, CATEGORIAS, SUBCATEGORIAS) & ORÇAMENTO
# ==============================================================================
with aba_config:
    st.markdown("**1. Membros / Titulares da Família**")
    st.caption("Cadastre os nomes das pessoas da casa (ou mantenha 'Família / Casa' para despesas compartilhadas).")
    membros_editado = st.data_editor(
        df_membros[["titular", "perfil"]],
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "titular": st.column_config.TextColumn("Nome do Titular / Membro", required=True),
            "perfil": st.column_config.TextColumn("Perfil / Observação", default="Membro"),
        },
        key="editor_membros",
    )
    if st.button("Salvar Membros da Família", type="primary", key="cfg_salvar_membros_btn"):
        salvar_membros_tabela(membros_editado)
        st.success("Lista de membros atualizada com sucesso!")
        st.rerun()

    st.divider()
    st.markdown("**2. Incluir Nova Categoria e Subcategoria**")
    c_cfg1, c_cfg2, c_cfg3 = st.columns([1.4, 1.4, 1])
    with c_cfg1:
        cat_nova = st.text_input("Nome da Categoria", placeholder="Ex: Lazer, Investimentos...", key="cfg_nova_categoria")
    with c_cfg2:
        sub_nova = st.text_input("Nome da Subcategoria", placeholder="Ex: Cinema, Renda Fixa...", key="cfg_nova_subcategoria")
    with c_cfg3:
        tipo_novo = st.selectbox("Natureza", ["Despesa", "Receita"], key="cfg_natureza_nova")

    if st.button("Salvar Nova Categoria / Subcategoria", key="cfg_salvar_cat_btn"):
        if cat_nova.strip():
            adicionar_categoria_subcategoria(cat_nova, sub_nova, tipo_novo)
            st.success(f"Cadastrado: **{cat_nova.strip()}** › **{sub_nova.strip() or 'Geral'}**")
            st.rerun()
        else:
            st.warning("Digite o nome da categoria.")

    with st.expander("Ver estrutura completa de Categorias e Subcategorias"):
        st.dataframe(df_cat.sort_values(["tipo", "categoria", "subcategoria"]), use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("**3. Metas de Orçamento Mensal**")
    orc_editado = st.data_editor(
        df_orc[["categoria", "subcategoria", "limite_mensal"]],
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
            "subcategoria": st.column_config.TextColumn("Subcategoria", default="Geral"),
            "limite_mensal": st.column_config.NumberColumn("Limite Mensal (R$)", min_value=0.0, format="R$ %.2f"),
        },
        key="editor_orcamento",
    )
    if st.button("Salvar Metas de Orçamento", key="cfg_salvar_orc_btn"):
        salvar_orcamento_tabela(orc_editado)
        st.success("Orçamento atualizado com sucesso!")
        st.rerun()
