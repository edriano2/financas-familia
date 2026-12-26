"""Lançamentos com ação de edição no próprio card."""
import hashlib
import html
import pandas as pd
import streamlit as st
from ptbr import moeda_br, data_br, mes_br
from classificacao_ui import dialogo_lancamento


def html_lancamento(r, partes, ocultar=False, icone="💳", logo=""):
    categorias = " · ".join(f"{p['categoria']} › {p['subcategoria']}" for _, p in partes.iterrows()) if not partes.empty else f"{r['categoria']} › {r['subcategoria']}"
    sinal = "+" if r["tipo"] == "Receita" else "−"
    valor_cls = "rec" if r["tipo"] == "Receita" else "desp"
    conta = html.escape(str(r.get("conta_origem") or r["conta"]))
    competencia = mes_br(r.get("mes_ref", ""))
    chip_rateio = '<span class="ff-tag-rateio">Dividido</span>' if not partes.empty else ""
    imagem = f'<img src="{logo}" class="mb-bank-img-sm" alt="Banco"/>' if logo else ""
    # Hierarquia mobile: banco na primeira linha, categoria na segunda e detalhes na terceira.
    return (f'<span class="mb-inline-row ff-tx-marker"></span><div class="ff-tx-content">'
            f'<div class="ff-tx-icon">{icone}</div><div class="ff-tx-body">'
            f'<div class="mb-tx-bank-line">{imagem}<strong>{conta}</strong></div>'
            f'<div class="mb-tx-category-line"><span class="mb-tag-cat">{html.escape(categorias)}</span>{chip_rateio}</div>'
            f'<div class="mb-tx-title">{html.escape(str(r["descricao"]))}</div>'
            f'<div class="ff-tx-date">{data_br(r["data"])} · Competência {html.escape(competencia)}</div>'
            f'</div><div class="ff-tx-value {valor_cls}">{sinal} {moeda_br(r["valor"], ocultar)}</div></div>')


def renderizar_extrato(visiveis, todos, mapa, rateios, pode_editar=True, ocultar=False, estilos=None, obter_logo=None):
    estilos = estilos or {}
    ids = visiveis["id_transacao"].astype(str).tolist()
    assinatura = hashlib.sha256("|".join(ids).encode()).hexdigest()
    if st.session_state.get("extrato_lista_assinatura") != assinatura:
        st.session_state["extrato_lista_assinatura"] = assinatura
        st.session_state["extrato_lista_limite"] = 20
    limite = st.session_state.get("extrato_lista_limite", 20)
    st.caption(f"Mostrando {min(len(visiveis), limite)} de {len(visiveis)} lançamentos. Toque em Editar no próprio card para classificar ou dividir.")
    anterior = None
    for _, r in visiveis.head(limite).iterrows():
        tid = str(r["id_transacao"])
        if r["data"] != anterior:
            st.markdown(f'<div class="mb-date-header">{data_br(r["data"])}</div>', unsafe_allow_html=True)
            anterior = r["data"]
        partes = rateios[rateios["id_transacao"].astype(str).eq(tid)] if not rateios.empty else pd.DataFrame()
        icone = estilos.get(str(r["categoria"]), ("💳",))[0]
        logo = obter_logo(r["conta"]) if obter_logo else ""
        chave = hashlib.sha256(tid.encode()).hexdigest()[:14]
        with st.container(key=f"ff_lancamento_{chave}"):
            if pode_editar:
                info, acao = st.columns([8, 1.15], gap="small", vertical_alignment="center")
                with info:
                    st.markdown(html_lancamento(r, partes, ocultar, icone, logo), unsafe_allow_html=True)
                with acao:
                    if st.button("Editar", icon=":material/edit:", key=f"editar_tx_{tid}", help=f"Editar {r['descricao']}", width="stretch"):
                        st.session_state["edicao_aberta_id"] = tid
                        st.session_state["edicao_origem"] = "extrato"
            else:
                st.markdown(html_lancamento(r, partes, ocultar, icone, logo), unsafe_allow_html=True)
    if len(visiveis) > limite and st.button("Mostrar mais lançamentos", key="extrato_mostrar_mais", width="stretch"):
        st.session_state["extrato_lista_limite"] = limite + 20
        st.rerun()
    selecionado = st.session_state.get("edicao_aberta_id")
    if pode_editar and selecionado and st.session_state.get("edicao_origem") == "extrato":
        dialogo_lancamento(selecionado, todos, mapa, rateios, ocultar)
