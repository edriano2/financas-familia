"""Detalhamento dos gráficos e do planejamento com edição da compra original."""
import hashlib
import pandas as pd
import streamlit as st
from bancos import logo_banco
from ptbr import data_br, moeda_br
from classificacao_ui import dialogo_lancamento


def detalhes_lancamentos(dados, contexto, ocultar=False, permitir_editar=True):
    if dados.empty:
        st.info("Nenhum lançamento neste recorte.")
        return
    ordenados = dados.sort_values(["data", "descricao"], ascending=[False, True]).reset_index(drop=True)
    tabela = pd.DataFrame({"Banco": ordenados["conta"].map(logo_banco), "Data": ordenados["data"].map(data_br),
                          "Conta / cartão": ordenados["conta"], "Descrição": ordenados["descricao"],
                          "Categoria": ordenados["categoria"], "Subcategoria": ordenados["subcategoria"], "Tipo": ordenados["tipo"],
                          "Valor": ordenados["valor"].map(lambda v: moeda_br(v, ocultar))})
    chave = "detalhe_" + hashlib.sha256(contexto.encode()).hexdigest()[:14]
    estado = st.dataframe(tabela, hide_index=True, width="stretch", key=chave, on_select="rerun", selection_mode="single-row",
                          column_config={"Banco": st.column_config.ImageColumn("Banco", width="small")})
    pode = permitir_editar and str(st.session_state.get("perfil_usuario_logado", "")).casefold() != "visualizador"
    linhas = estado.get("selection", {}).get("rows", [])
    if pode and linhas:
        pos = int(linhas[0])
        if pos < len(ordenados):
            r = ordenados.iloc[pos]
            pai = r.get("id_transacao_pai")
            tid = str(pai) if pd.notna(pai) and str(pai) else str(r["id_transacao"])
            st.caption(f"Selecionado: {r['descricao']}. Se houver rateio, a edição abre a compra original.")
            if st.button("Editar lançamento selecionado", icon=":material/edit:", key=chave + "_editar"):
                st.session_state["edicao_aberta_id"] = tid
                st.session_state["edicao_origem"] = chave
    elif pode:
        st.caption("Selecione uma linha para editar sua categoria, subcategoria ou divisão.")
    if pode and st.session_state.get("edicao_origem") == chave and st.session_state.get("edicao_aberta_id"):
        originais = st.session_state.get("historico_financeiro", dados)
        mapa = st.session_state.get("mapa_categorias_app", {})
        rateios = st.session_state.get("rateios_financeiros", pd.DataFrame())
        dialogo_lancamento(st.session_state["edicao_aberta_id"], originais, mapa, rateios, ocultar)


def detalhes_gastos(df, cartoes, contexto, ocultar=False):
    from financeiro import grupo_conta
    if df.empty:
        return
    escolha = st.selectbox("Detalhar por", ["Categoria", "Conta / cartão"], key=contexto + "_por", filter_mode=None)
    campo = "categoria" if escolha == "Categoria" else "_grupo_conta"
    dados = df.copy()
    dados["_grupo_conta"] = dados["conta"].map(lambda c: grupo_conta(c, cartoes))
    opcoes = sorted(dados[campo].dropna().unique().tolist())
    preferido = "A Classificar" if "A Classificar" in opcoes else opcoes[0]
    categoria = st.selectbox("Categoria ou conta", opcoes, index=opcoes.index(preferido), key=contexto + "_filtro", filter_mode=None)
    recorte = dados[dados[campo].eq(categoria)]
    st.markdown(f"**{categoria} · {moeda_br(recorte['valor'].sum(), ocultar)}**")
    detalhes_lancamentos(recorte, contexto + "_" + categoria, ocultar)
