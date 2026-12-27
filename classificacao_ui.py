import pandas as pd
import streamlit as st
from classificacao import (REGRA_COLUNAS, RATEIO_COLUNAS, MODOS, validar_rateio,
                           classificar_dataframe, resolver_regra, centavos)
from financeiro import normalizar
from ptbr import moeda_br, numero_br, data_br, tabela_br


def _fechar_edicao():
    st.session_state.pop("edicao_aberta_id", None)
    st.session_state.pop("edicao_origem", None)


def _concluir_edicao():
    _fechar_edicao()
    st.rerun()


def tela_editar_lancamento(visiveis, todos, mapa, rateios, ocultar=False, tid=None):
    from sqlite_services import reescrever_lancamentos, salvar_rateio, salvar_regras_tabela
    from telas_financeiras import brl
    if visiveis.empty:
        st.info("Nenhum lançamento corresponde aos filtros.")
        return
    opcoes = visiveis["id_transacao"].astype(str).tolist()
    def rotulo(tid):
        r = visiveis[visiveis["id_transacao"].astype(str).eq(tid)].iloc[0]
        return f"{data_br(r['data'])} · {r['descricao']} · {brl(r['valor'], ocultar)}"
    if tid is None:
        tid = st.selectbox("Lançamento para editar ou dividir", opcoes, format_func=rotulo, key="editar_lancamento_id", filter_mode=None)
    if st.session_state.get("edicao_lancamento_atual") != tid:
        st.session_state["acao_editar_lancamento"] = "Categoria"
        st.session_state["edicao_lancamento_atual"] = tid
    transacao = todos[todos["id_transacao"].astype(str).eq(tid)].iloc[0]
    mapa = {c: list(subs) for c, subs in mapa.items()}
    atual_cat, atual_sub = str(transacao["categoria"]), str(transacao["subcategoria"])
    if atual_sub not in mapa.setdefault(atual_cat, []):
        mapa[atual_cat].append(atual_sub)
    with st.expander("Cadastrar nova categoria ou subcategoria", icon=":material/add_circle:"):
        modo_novo = st.segmented_control("Cadastro", ["Nova categoria", "Nova subcategoria"], default="Nova categoria", key=f"cad_modo_{tid}")
        if modo_novo == "Nova subcategoria":
            cat_nova = st.selectbox("Categoria da subcategoria", list(mapa), index=list(mapa).index(atual_cat), key=f"cad_categoria_pai_{tid}", filter_mode=None)
        else:
            cat_nova = st.text_input("Nome da nova categoria", key=f"cad_categoria_{tid}")
        sub_nova = st.text_input("Nome da subcategoria", value="Geral" if modo_novo != "Nova subcategoria" else "", key=f"cad_subcategoria_{tid}")
        if st.button("Cadastrar e selecionar", key=f"cad_salvar_{tid}", type="primary"):
            cat_nova, sub_nova = cat_nova.strip(), sub_nova.strip() or "Geral"
            if not cat_nova:
                st.error("Informe o nome da categoria.")
            elif sub_nova in mapa.get(cat_nova, []):
                st.info("Essa categoria e subcategoria já estão cadastradas.")
            else:
                from sqlite_services import adicionar_categoria_subcategoria
                adicionar_categoria_subcategoria(cat_nova, sub_nova, transacao["tipo"])
                st.session_state["categoria_recente_edicao"] = (tid, cat_nova, sub_nova)
                st.session_state["feedback_operacao"] = "Cadastro concluído. Salve o lançamento para aplicar a categoria selecionada."
                st.rerun()
    recente = st.session_state.get("categoria_recente_edicao")
    if recente and recente[0] == tid and recente[1] in mapa and recente[2] in mapa[recente[1]]:
        st.session_state[f"edit_categoria_{tid}"] = recente[1]
        st.session_state[f"edit_subcategoria_{tid}_{recente[1]}"] = recente[2]
        st.session_state.pop("categoria_recente_edicao", None)
    partes_atuais = rateios[rateios["id_transacao"].astype(str).eq(tid)] if not rateios.empty else pd.DataFrame(columns=RATEIO_COLUNAS)
    st.caption("Editar a classificação mantém a compra, a data, o valor e os vínculos da conciliação.")
    aba = st.segmented_control("Ação no lançamento", ["Categoria", "Dividir lançamento", "Excluir"], key="acao_editar_lancamento")
    if aba == "Dividir lançamento":
        st.markdown(f"**Total a dividir: {brl(transacao['valor'], ocultar)}**")
        if ocultar:
            st.info("Ative a exibição de valores para editar o rateio.")
            return
        base = partes_atuais[["categoria", "subcategoria", "valor"]].copy()
        if base.empty:
            c = transacao["categoria"] if transacao["categoria"] in mapa else next(iter(mapa))
            sub = transacao["subcategoria"] if transacao["subcategoria"] in mapa[c] else mapa[c][0]
            total = centavos(transacao["valor"])
            base = pd.DataFrame([dict(categoria=c, subcategoria=sub, valor=(total//2)/100),
                                 dict(categoria=c, subcategoria=sub, valor=(total-total//2)/100)])
        base["valor"] = base["valor"].map(numero_br)
        edited = st.data_editor(base, num_rows="dynamic", hide_index=True, width="stretch", key=f"rateio_editor_{tid}",
            column_config={"categoria": st.column_config.SelectboxColumn("Categoria", options=list(mapa), required=True),
                           "subcategoria": st.column_config.SelectboxColumn("Subcategoria", options=sorted({s for v in mapa.values() for s in v}), required=True),
                           "valor": st.column_config.TextColumn("Valor (R$)", help="Use 1.234,56", required=True)})
        try:
            partes = validar_rateio(transacao, edited, mapa)
            valido = True
            st.success("A soma das partes confere com o lançamento original.")
        except ValueError as erro:
            valido = False
            st.warning(str(erro))
        if st.button("Salvar divisão", key="salvar_rateio", disabled=not valido, type="primary"):
            salvar_rateio(tid, partes)
            st.session_state["feedback_operacao"] = "Lançamento dividido. O total financeiro foi preservado."
            _concluir_edicao()
        if not partes_atuais.empty and st.button("Remover divisão e manter lançamento original", key="remover_rateio"):
            salvar_rateio(tid, pd.DataFrame(columns=RATEIO_COLUNAS))
            st.session_state["feedback_operacao"] = "Divisão removida. Lançamento original preservado."
            _concluir_edicao()
    elif aba == "Excluir":
        confirma = st.checkbox("Confirmo a exclusão deste lançamento", key=f"excluir_confirma_{tid}")
        if st.button("Excluir lançamento", key="excluir_lancamento", disabled=not confirma):
            reescrever_lancamentos(todos[todos["id_transacao"].astype(str).ne(tid)])
            if not partes_atuais.empty:
                salvar_rateio(tid, pd.DataFrame(columns=RATEIO_COLUNAS))
            st.session_state["feedback_operacao"] = "Lançamento excluído."
            _concluir_edicao()
    else:
        if not partes_atuais.empty:
            st.info("Este lançamento tem mais de uma categoria. Altere as partes em Dividir lançamento ou remova a divisão antes de editar a categoria única.")
            detalhe = partes_atuais.drop(columns="id_transacao").copy()
            if ocultar:
                detalhe["valor"] = "••••"
            else:
                detalhe["valor"] = detalhe["valor"].map(moeda_br)
            st.dataframe(detalhe, hide_index=True, width="stretch")
            return
        cats = list(mapa)
        atual = str(transacao["categoria"])
        cat = st.selectbox("Categoria", cats, index=cats.index(atual) if atual in cats else 0, key=f"edit_categoria_{tid}", filter_mode=None)
        subs = mapa[cat]
        sub_atual = str(transacao["subcategoria"])
        sub = st.selectbox("Subcategoria", subs, index=subs.index(sub_atual) if sub_atual in subs else 0, key=f"edit_subcategoria_{tid}_{cat}", filter_mode=None)
        aprender = st.checkbox("Criar uma regra para compras com descrição igual", key=f"aprender_{tid}")
        if st.button("Salvar categoria e subcategoria", key="salvar_categoria_lancamento", type="primary"):
            df = todos.copy()
            df.loc[df["id_transacao"].astype(str).eq(tid), ["categoria", "subcategoria", "classificacao_manual"]] = [cat, sub, "Sim"]
            reescrever_lancamentos(df)
            if aprender:
                from sqlite_services import _ler_todas_abas_batch
                regras = _ler_todas_abas_batch()[0]["Regras_De_Para"].copy()
                nova = dict(palavra_chave=transacao["descricao"], categoria=cat, subcategoria=sub, modo="Exato", prioridade=10,
                            conta=transacao["conta"], tipo=transacao["tipo"], ativo="Sim", categoria_origem="", subcategoria_origem="")
                salvar_regras_tabela(pd.concat([regras, pd.DataFrame([nova])], ignore_index=True))
            st.session_state["feedback_operacao"] = "Classificação atualizada. Alterações manuais ficam protegidas do De/Para."
            _concluir_edicao()


@st.dialog("Editar lançamento", width="small", on_dismiss=_fechar_edicao)
def dialogo_lancamento(tid, todos, mapa, rateios, ocultar=False):
    import html
    if st.session_state.get("perfil_usuario_logado") == "Visualizador":
        st.warning("Este perfil pode apenas consultar os lançamentos.")
        return
    selecionado = todos[todos["id_transacao"].astype(str).eq(str(tid))]
    if len(selecionado) != 1:
        st.error("O lançamento não está disponível ou possui identificador repetido. Atualize o extrato.")
        return
    r = selecionado.iloc[0]
    st.markdown(f'<div class="ff-editor-resumo"><strong>{html.escape(str(r["descricao"]))}</strong><span>{moeda_br(r["valor"], ocultar)}</span><small>{data_br(r["data"])} · {html.escape(str(r["conta"]))}</small></div>', unsafe_allow_html=True)
    tela_editar_lancamento(selecionado, todos, mapa, rateios, ocultar, tid=str(tid))
    if st.button("Cancelar", key="cancelar_edicao_lancamento", width="stretch"):
        _concluir_edicao()


def tela_depara(regras, lancamentos, mapa, pode_editar=True, ocultar=False):
    from sqlite_services import salvar_regras_tabela, reescrever_lancamentos
    st.subheader("Regras inteligentes de classificação")
    st.caption("Ignora acentos, maiúsculas e diferenças de pontuação. Menor prioridade numérica vence; depois, prevalecem o escopo mais específico e a expressão mais precisa. Empates com destinos diferentes são sinalizados para revisão.")
    df = regras.copy().fillna("").reindex(columns=REGRA_COLUNAS, fill_value="")
    if pode_editar:
        editado = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="editor_depara_inteligente",
            column_config={"palavra_chave": st.column_config.TextColumn("Expressão", required=True),
                           "categoria": st.column_config.SelectboxColumn("Categoria destino", options=list(mapa), required=True),
                           "subcategoria": st.column_config.SelectboxColumn("Subcategoria destino", options=sorted({s for v in mapa.values() for s in v}), required=True),
                           "modo": st.column_config.SelectboxColumn("Correspondência", options=MODOS),
                           "prioridade": st.column_config.TextColumn("Prioridade (menor vence)"),
                           "ativo": st.column_config.SelectboxColumn("Ativo", options=["Sim", "Não"]),
                           "conta": "Conta contém (opcional)", "tipo": st.column_config.SelectboxColumn("Natureza", options=["", "Receita", "Despesa"]),
                           "categoria_origem": "Categoria de origem (opcional)", "subcategoria_origem": "Subcategoria de origem (opcional)"})
    else:
        editado = df
        st.dataframe(df, hide_index=True, width="stretch")
    validas = True
    erros = []
    for _, r in editado.fillna("").iterrows():
        if not r["palavra_chave"] or r["categoria"] not in mapa or r["subcategoria"] not in mapa.get(r["categoria"], []):
            erros.append("Preencha a expressão e uma combinação válida de categoria/subcategoria em cada regra.")
        if r["modo"] and r["modo"] not in MODOS:
            erros.append("Escolha um modo de correspondência válido.")
        try:
            int(float(r["prioridade"] or 100))
        except (ValueError, TypeError):
            erros.append("A prioridade precisa ser numérica.")
    if erros:
        validas = False
        st.warning(" ".join(sorted(set(erros))))
    if pode_editar and st.button("Salvar regras", key="salvar_depara_inteligente", disabled=not validas, type="primary"):
        salvar_regras_tabela(editado.fillna(""))
        st.session_state["feedback_operacao"] = "Regras atualizadas."
        st.rerun()
    texto = st.text_input("Testar uma descrição", placeholder="Ex.: DROGAL, Supermercado, Pix...")
    if texto and validas:
        teste = dict(descricao=texto, conta="", tipo="Despesa", categoria="A Classificar", subcategoria="Geral")
        conta_teste = st.text_input("Conta do teste (para regras com escopo)")
        teste["conta"] = conta_teste
        regra, status = resolver_regra(teste, editado)
        st.info(f"{status}: {regra['categoria']} / {regra['subcategoria']}" if regra is not None else status)
    if not lancamentos.empty and validas:
        simulacao = classificar_dataframe(lancamentos, editado)
        mudou = simulacao["categoria"].ne(lancamentos["categoria"]) | simulacao["subcategoria"].ne(lancamentos["subcategoria"])
        st.caption(f"Simulação: {int(mudou.sum())} mudança(s). Classificações manuais e rateios são preservados.")
        with st.expander("Conferir alterações sugeridas no histórico"):
            preview = simulacao.loc[mudou, ["data", "descricao", "categoria", "subcategoria", "regra_aplicada", "regra_status"]].copy()
            preview["Categoria anterior"] = lancamentos.loc[mudou, "categoria"]
            preview["Subcategoria anterior"] = lancamentos.loc[mudou, "subcategoria"]
            st.dataframe(tabela_br(preview, datas=["data"]), hide_index=True, width="stretch")
        rascunho = not editado.fillna("").astype(str).reset_index(drop=True).equals(df.fillna("").astype(str).reset_index(drop=True))
        if rascunho:
            st.caption("Salve as regras editadas antes de aplicá-las ao histórico.")
        if pode_editar and st.button("Aplicar regras salvas ao histórico", key="aplicar_depara_historico", disabled=not mudou.any() or rascunho):
            # Só aplica regras persistidas, sempre com nova simulação para evitar rascunhos.
            definitivo = classificar_dataframe(lancamentos, regras)
            reescrever_lancamentos(definitivo)
            st.session_state["feedback_operacao"] = "Regras salvas aplicadas ao histórico."
            st.rerun()
    if pode_editar and not lancamentos.empty:
        with st.expander("Sugestões a partir das classificações manuais"):
            marcadas = lancamentos[lancamentos.get("classificacao_manual", pd.Series("", index=lancamentos.index)).eq("Sim")].copy()
            marcadas["expressao"] = marcadas["descricao"].map(normalizar)
            sugestoes = []
            for (expressao, conta), g in marcadas.groupby(["expressao", "conta"]):
                destinos = g[["categoria", "subcategoria"]].drop_duplicates()
                if len(g) >= 2 and len(destinos) == 1:
                    sugestoes.append(dict(palavra_chave=expressao, conta=conta, categoria=destinos.iloc[0]["categoria"],
                                          subcategoria=destinos.iloc[0]["subcategoria"], modo="Exato", prioridade=20, ativo="Sim"))
            if not sugestoes:
                st.caption("As sugestões aparecem quando pelo menos duas operações com a mesma descrição e conta recebem a mesma classificação manual.")
            else:
                st.dataframe(pd.DataFrame(sugestoes), hide_index=True, width="stretch")
                idx = st.selectbox("Sugestão para adicionar", range(len(sugestoes)), format_func=lambda i: sugestoes[i]["palavra_chave"], filter_mode=None)
                if st.button("Adicionar regra sugerida", key="adicionar_sugestao_depara"):
                    salvar_regras_tabela(pd.concat([df, pd.DataFrame([sugestoes[idx]])], ignore_index=True))
                    st.session_state["feedback_operacao"] = "Regra sugerida adicionada."
                    st.rerun()
