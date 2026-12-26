"""Telas de faturas e relatórios, com controles que se adaptam ao celular."""
import uuid
import html
from bancos import logo_banco
import pandas as pd
import streamlit as st
from financeiro import (agrupar_cartoes, resumo_faturas, itens_faturas, dre, fluxo_caixa,
                        hoje_local, mudar_mes, resolver_cartao, competencia_fatura, ajustar_competencias)
from ptbr import moeda_br, data_br, mes_br, mes_iso, tabela_br, entrada_moeda


def brl(valor, ocultar=False):
    return moeda_br(valor, ocultar)


def selecionar_mes(chave, padrao=None):
    hoje = hoje_local()
    padrao = padrao or hoje.strftime("%Y-%m")
    ano_padrao, mes_padrao = map(int, padrao.split("-"))
    nomes = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    with st.container(horizontal=True):
        mes = st.selectbox("Mês", range(1, 13), index=mes_padrao - 1, format_func=lambda m: nomes[m-1], key=chave + "_mes")
        anos = list(range(min(2020, ano_padrao), max(hoje.year + 6, ano_padrao + 1)))
        ano = st.selectbox("Ano", anos, index=anos.index(ano_padrao), key=chave + "_ano")
    return f"{ano:04d}-{mes:02d}"


def cards_faturas(lancamentos, cartoes, mes, ocultar=False):
    resumo = resumo_faturas(lancamentos, cartoes, mes, faturas=st.session_state.get("faturas_conciliadas"))
    if resumo.empty:
        st.info("Cadastre um cartão para acompanhar suas faturas.")
        return resumo
    for _, r in resumo.iterrows():
        with st.container(border=True):
            st.markdown(f'<div class="ff-banco-titulo"><img src="{logo_banco(r["cartao"])}" alt="Banco"/><strong>{html.escape(r["cartao"])}</strong></div>', unsafe_allow_html=True)
            st.caption(f"{r['status']} · Fecha {r['fechamento']:%d/%m/%Y} · Vence {r['vencimento']:%d/%m/%Y}")
            st.caption(f"Gastos de {mes_br(r['competencia'])} · Vencimento em {mes_br(mes)} · {r['conciliacao']}")
            if r["base_limite_data"]:
                st.caption(f"Limite estimado a partir da fatura fechada em {data_br(r['base_limite_data'])}, atualizado pelos lançamentos e pagamentos posteriores.")
            with st.container(horizontal=True):
                st.metric("A pagar no mês", brl(r["a_pagar"], ocultar))
                st.metric("Limite disponível agora", brl(r["disponivel"], ocultar))
            pct = r["utilizado"] / r["limite"] if r["limite"] else 0
            st.progress(min(1., max(0., pct)))
            st.caption(f"Limite {brl(r['limite'], ocultar)} · Comprometido {brl(r['utilizado'], ocultar)} · Fatura {brl(r['total'], ocultar)} · Pago {brl(r['pago'], ocultar)}")
            if r["disponivel"] < 0:
                st.warning("Limite excedido.")
    return resumo


def tela_faturas(lancamentos, cartoes, titulares, salvar, pode_editar=True, ocultar=False):
    st.subheader("Faturas e limite dos cartões")
    mes = selecionar_mes("faturas_mes")
    st.caption(f"Consulta por vencimento: {mes_br(mes)}. Os gastos pertencem ao mês anterior, {mes_br(competencia_fatura(mes))}, salvo a competência confirmada na importação. O limite inclui as parcelas futuras.")
    resumo = cards_faturas(lancamentos, cartoes, mes, ocultar)
    if resumo.empty:
        return
    st.metric("Total de faturas a pagar neste mês", brl(resumo["a_pagar"].sum(), ocultar))
    configs = agrupar_cartoes(cartoes)
    master = cartoes[cartoes["cartao"].astype(str).str.contains("master", case=False) & cartoes["cartao"].astype(str).str.contains("ita[uú]|itáu", case=False, regex=True)]
    if len(master) > 1:
        st.info("Master Itaú usa um limite compartilhado: o maior limite cadastrado. Ajuste o cadastro se o banco informar outro limite. O primeiro cadastro do grupo define fechamento e vencimento.")
    if pode_editar:
        with st.expander("Registrar compra, estorno ou pagamento"):
            acao = st.selectbox("Operação", ["Compra no cartão", "Estorno no cartão", "Pagamento de fatura"])
            with st.form("movimento_cartao", clear_on_submit=True):
                nome = st.selectbox("Cartão", configs["cartao"].tolist())
                valor = entrada_moeda("Valor total (R$)", min_value=0.01, step=1., format="%.2f")
                data = st.date_input("Data da operação", value=hoje_local(), format="DD/MM/YYYY")
                titular = "Família / Casa"
                descricao = st.text_input("Descrição", value=acao)
                if acao == "Pagamento de fatura":
                    from financeiro import nome_agrupado, grupo_conta
                    contas = sorted({nome_agrupado(c) for c in lancamentos.get("conta", []) if not resolver_cartao(c, cartoes)})
                    conta = st.selectbox("Conta bancária de saída", contas or ["Conta Itaú"], format_func=lambda c: grupo_conta(c, cartoes))
                    mes_alvo = st.text_input("Fatura paga (MM/AAAA)", value=mes_br(mes))
                    st.caption("Registra a saída da conta e recompõe o limite. Se o débito já foi importado, vincule o registro existente abaixo para evitar duplicidade.")
                else:
                    categoria = st.text_input("Categoria", value="Outros")
                    parcelas = st.number_input("Número de parcelas", min_value=1, max_value=120, value=1, disabled=acao == "Estorno no cartão")
                    st.caption("O valor total é dividido entre as parcelas; todas comprometem o limite. No estorno, use a categoria da compra original.")
                enviar = st.form_submit_button("Salvar operação", type="primary", width="stretch")
            if enviar and valor is not None:
                import re
                if acao == "Pagamento de fatura":
                    try:
                        mes_alvo = mes_iso(mes_alvo)
                    except ValueError as erro:
                        st.error(str(erro))
                        st.stop()
                if not descricao.strip():
                    st.error("Informe a descrição.")
                elif acao == "Pagamento de fatura" and (not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mes_alvo) or data > hoje_local()):
                    st.error("Informe uma fatura válida (MM/AAAA) e uma data de pagamento até hoje.")
                else:
                    registros = []
                    n = int(parcelas) if acao == "Compra no cartão" else 1
                    centavos = int(round(valor * 100))
                    for i in range(n):
                        d = mudar_mes(data, i)
                        registros.append(dict(id_transacao=uuid.uuid4().hex[:16], data=d.isoformat(), mes_ref=d.strftime("%Y-%m"),
                            conta=conta if acao == "Pagamento de fatura" else nome, titular=titular,
                            descricao=f"{descricao.strip()} ({i+1}/{n})" if n > 1 else descricao.strip(),
                            valor=(centavos // n + (1 if i < centavos % n else 0)) / 100,
                            tipo="Receita" if acao == "Estorno no cartão" else "Despesa",
                            categoria="Pagamento de fatura" if acao == "Pagamento de fatura" else categoria.strip() or "Outros",
                            subcategoria="Geral", arquivo_origem="Gestão de cartões",
                            cartao_fatura=nome if acao == "Pagamento de fatura" else "",
                            mes_fatura=mes_alvo if acao == "Pagamento de fatura" else ""))
                    salvar(ajustar_competencias(pd.DataFrame(registros), cartoes, st.session_state.get("faturas_conciliadas")))
                    st.session_state["feedback_operacao"] = "Operação registrada. Fatura e limite atualizados."
                    st.rerun()
    dados = itens_faturas(lancamentos, cartoes)
    faturas = st.session_state.get("faturas_conciliadas", pd.DataFrame())
    if not faturas.empty:
        selecionadas = faturas[faturas["mes_fatura"].eq(mes)]
        for _, f in selecionadas.iterrows():
            from importacao_ui import conferir_fatura
            from sqlite_services import salvar_fatura, reescrever_lancamentos
            soma, pendencias = conferir_fatura(lancamentos, cartoes, f)
            with st.container(border=True):
                st.markdown(f"**Concluir conciliação de {f['cartao']} — {mes[5:]}/{mes[:4]}**")
                st.caption("Fechar o mês confirma a conferência dos lançamentos; a situação de pagamento continua sendo acompanhada separadamente.")
                confere = abs(soma - float(f["total_fatura"])) <= .01
                st.write(f"Lançamentos conciliados: {brl(soma, ocultar)} · Pendências: {pendencias}")
                if not confere:
                    st.warning("Os lançamentos conciliados foram alterados e não conferem com o PDF. Reimporte a fatura e revise as correspondências.")
                if pendencias:
                    st.info("Revise as compras provisórias abaixo. Se pertencerem a outra fatura, ajuste o mês; a compra continuará no histórico.")
                    alvo = dados[dados["_cartao"].eq(f["cartao"]) & dados["_mes_fatura"].eq(mes) & ~dados["_pagamento"]]
                    pendentes = alvo[~alvo.get("status_conciliacao", pd.Series("", index=alvo.index)).eq("Conciliado")]
                    colunas = ["id_transacao", "data", "descricao", "mes_fatura"]
                    if pode_editar:
                        pendentes_exibicao = pendentes[colunas].copy()
                        pendentes_exibicao["data"] = pendentes_exibicao["data"].map(data_br)
                        pendentes_exibicao["mes_fatura"] = pendentes_exibicao["mes_fatura"].map(mes_br)
                        ed = st.data_editor(pendentes_exibicao, hide_index=True, width="stretch", key=f"ajustar_mes_{f['cartao']}_{mes}",
                                            disabled=["id_transacao", "data", "descricao"], column_config={"id_transacao": None, "mes_fatura": "Fatura correta (MM/AAAA)"})
                        if st.button("Salvar meses das compras pendentes", key=f"salvar_mes_{f['cartao']}_{mes}"):
                            import re
                            try:
                                ed["mes_fatura"] = ed["mes_fatura"].map(mes_iso)
                            except ValueError as erro:
                                st.error(str(erro))
                            else:
                                atualizado = lancamentos.copy()
                                for _, r in ed.iterrows():
                                    mask = atualizado["id_transacao"].astype(str).eq(str(r["id_transacao"]))
                                    atualizado.loc[mask, ["mes_fatura", "mes_ref"]] = r["mes_fatura"]
                                reescrever_lancamentos(ajustar_competencias(atualizado, cartoes, faturas))
                                st.rerun()
                if pode_editar and st.button("Concluir conciliação do mês", key=f"fechar_fatura_{f['cartao']}_{mes}",
                                             disabled=not confere or bool(pendencias), type="primary"):
                    salvar_fatura({**f.to_dict(), "status": "Mês conciliado"})
                    st.session_state["feedback_operacao"] = "Mês conciliado com o total do PDF."
                    st.rerun()
    if pode_editar:
        with st.expander("Vincular pagamento bancário já importado"):
            candidatos = dados[dados["_cartao"].eq("") & dados["tipo"].eq("Despesa")]
            if candidatos.empty:
                st.caption("Nenhum débito bancário disponível.")
            else:
                from sqlite_services import reescrever_lancamentos
                with st.form("vinculo_pagamento"):
                    idx = st.selectbox("Lançamento existente", candidatos.index.tolist(), format_func=lambda i: f"{data_br(candidatos.loc[i, 'data'])} · {candidatos.loc[i, 'conta']} · {candidatos.loc[i, 'descricao']} · {brl(candidatos.loc[i, 'valor'], ocultar)}")
                    cartao = st.selectbox("Cartão pago", configs["cartao"].tolist())
                    competencia = st.text_input("Mês de vencimento (MM/AAAA)", value=mes_br(mes))
                    vincular = st.form_submit_button("Vincular pagamento")
                if vincular:
                    import re
                    try:
                        competencia = mes_iso(competencia)
                    except ValueError as erro:
                        st.error(str(erro))
                        st.stop()
                    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", competencia) or pd.isna(candidatos.loc[idx, "_data"]) or candidatos.loc[idx, "_data"].date() > hoje_local():
                        st.error("Use um mês válido e um pagamento com data até hoje.")
                    else:
                        atualizado = lancamentos.copy()
                        atualizado.loc[idx, ["categoria", "cartao_fatura", "mes_fatura"]] = ["Pagamento de fatura", cartao, competencia]
                        reescrever_lancamentos(atualizado)
                        st.session_state["feedback_operacao"] = "Pagamento vinculado sem criar novo débito."
                        st.rerun()
    with st.expander("Lançamentos das faturas do mês"):
        itens = dados[dados["_mes_fatura"].eq(mes)]
        if ocultar:
            st.info("Ative a exibição de valores para consultar os detalhes.")
        else:
            st.dataframe(tabela_br(itens[["data", "conta", "descricao", "valor", "tipo", "categoria", "cartao_fatura"]], dinheiro=["valor"], datas=["data"]), hide_index=True, width="stretch")


def tela_relatorios(lancamentos, cartoes, ocultar=False):
    from relatorios_ui import tela_relatorios_profissional
    st.subheader("Fluxo" if st.session_state.get("tipo_relatorio") == "Fluxo de Caixa" else "DRE")
    mes = selecionar_mes("relatorio_mes")
    tela_relatorios_profissional(lancamentos, cartoes, mes, ocultar)
