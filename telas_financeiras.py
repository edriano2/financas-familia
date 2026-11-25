"""Telas de faturas e relatórios, com controles que se adaptam ao celular."""
import uuid
import pandas as pd
import streamlit as st
from financeiro import (agrupar_cartoes, resumo_faturas, itens_faturas, dre, fluxo_caixa,
                        hoje_local, mudar_mes, resolver_cartao)


def brl(valor, ocultar=False):
    return "••••" if ocultar else f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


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
            st.subheader(r["cartao"])
            st.caption(f"{r['status']} · Fecha {r['fechamento']:%d/%m/%Y} · Vence {r['vencimento']:%d/%m/%Y}")
            st.caption(f"Conciliação: {r['conciliacao']}")
            if r["base_limite_data"]:
                st.caption(f"Limite estimado a partir da fatura fechada em {r['base_limite_data']}, atualizado pelos lançamentos e pagamentos posteriores.")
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
    st.caption("Faturas pelo mês de vencimento. Limite comprometido inclui todas as parcelas lançadas. Compras no dia do fechamento entram na fatura que fecha nesse dia.")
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
                valor = st.number_input("Valor total (R$)", min_value=0.01, step=1., format="%.2f")
                data = st.date_input("Data da operação", value=hoje_local(), format="DD/MM/YYYY")
                titular = "Família / Casa"
                descricao = st.text_input("Descrição", value=acao)
                if acao == "Pagamento de fatura":
                    contas = sorted({str(c) for c in lancamentos.get("conta", []) if not resolver_cartao(c, cartoes)})
                    conta = st.selectbox("Conta bancária de saída", contas or ["Conta Itaú"])
                    mes_alvo = st.text_input("Fatura paga (AAAA-MM)", value=mes)
                    st.caption("Registra a saída da conta e recompõe o limite. Se o débito já foi importado, vincule o registro existente abaixo para evitar duplicidade.")
                else:
                    categoria = st.text_input("Categoria", value="Outros")
                    parcelas = st.number_input("Número de parcelas", min_value=1, max_value=120, value=1, disabled=acao == "Estorno no cartão")
                    st.caption("O valor total é dividido entre as parcelas; todas comprometem o limite. No estorno, use a categoria da compra original.")
                enviar = st.form_submit_button("Salvar operação", type="primary", width="stretch")
            if enviar:
                import re
                if not descricao.strip():
                    st.error("Informe a descrição.")
                elif acao == "Pagamento de fatura" and (not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mes_alvo) or data > hoje_local()):
                    st.error("Informe uma fatura válida (AAAA-MM) e uma data de pagamento até hoje.")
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
                    salvar(pd.DataFrame(registros))
                    st.session_state["feedback_operacao"] = "Operação registrada. Fatura e limite atualizados."
                    st.rerun()
    dados = itens_faturas(lancamentos, cartoes)
    faturas = st.session_state.get("faturas_conciliadas", pd.DataFrame())
    if not faturas.empty:
        selecionadas = faturas[faturas["mes_fatura"].eq(mes)]
        for _, f in selecionadas.iterrows():
            from importacao_ui import conferir_fatura
            from google_services import salvar_fatura, reescrever_lancamentos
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
                        ed = st.data_editor(pendentes[colunas], hide_index=True, width="stretch", key=f"ajustar_mes_{f['cartao']}_{mes}",
                                            disabled=["id_transacao", "data", "descricao"], column_config={"id_transacao": None, "mes_fatura": "Fatura correta (AAAA-MM)"})
                        if st.button("Salvar meses das compras pendentes", key=f"salvar_mes_{f['cartao']}_{mes}"):
                            import re
                            if not ed["mes_fatura"].astype(str).map(lambda m: bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m))).all():
                                st.error("Informe meses válidos no formato AAAA-MM.")
                            else:
                                atualizado = lancamentos.copy()
                                for _, r in ed.iterrows():
                                    mask = atualizado["id_transacao"].astype(str).eq(str(r["id_transacao"]))
                                    atualizado.loc[mask, ["mes_fatura", "mes_ref"]] = r["mes_fatura"]
                                reescrever_lancamentos(atualizado)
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
                from google_services import reescrever_lancamentos
                with st.form("vinculo_pagamento"):
                    idx = st.selectbox("Lançamento existente", candidatos.index.tolist(), format_func=lambda i: f"{candidatos.loc[i, 'data']} · {candidatos.loc[i, 'conta']} · {candidatos.loc[i, 'descricao']} · {brl(candidatos.loc[i, 'valor'], ocultar)}")
                    cartao = st.selectbox("Cartão pago", configs["cartao"].tolist())
                    competencia = st.text_input("Mês de vencimento (AAAA-MM)", value=mes)
                    vincular = st.form_submit_button("Vincular pagamento")
                if vincular:
                    import re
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
            st.dataframe(itens[["data", "conta", "descricao", "valor", "tipo", "categoria", "cartao_fatura"]], hide_index=True, width="stretch")


def tela_relatorios(lancamentos, cartoes, ocultar=False):
    st.subheader("DRE e Fluxo de Caixa")
    mes = selecionar_mes("relatorio_mes")
    dados = lancamentos
    modo = st.segmented_control("Relatório", ["DRE", "Fluxo de Caixa"], default="DRE")
    if modo != "Fluxo de Caixa":
        st.caption("DRE gerencial por competência (mes_ref). Compras e parcelas são despesas; estornos reduzem despesas. Pagamentos de fatura, transferências e resgates ficam fora do resultado operacional.")
        receita, despesa, detalhe = dre(dados, cartoes, mes, st.session_state.get("rateios_financeiros"))
        with st.container(horizontal=True):
            st.metric("Receitas operacionais", brl(receita, ocultar), border=True)
            st.metric("Despesas líquidas", brl(despesa, ocultar), border=True)
            st.metric("Resultado do mês", brl(receita - despesa, ocultar), border=True)
        tabela = pd.DataFrame({"Linha": ["Receitas operacionais", *detalhe["categoria"].tolist(), "Resultado operacional"], "Valor (R$)": [receita, *(-detalhe["Despesa líquida"]).tolist(), receita - despesa]})
    else:
        st.caption("Regime de caixa: usa a data dos movimentos bancários. Compras no cartão entram somente quando a fatura é paga. O saldo considera o histórico carregado e o saldo anterior informado.")
        inicial = st.number_input("Saldo bancário anterior ao primeiro lançamento (R$)", value=0., step=100.)
        abertura, movimentos, diario = fluxo_caixa(dados, cartoes, mes, inicial)
        entradas = movimentos.loc[movimentos["_sinal"] > 0, "_sinal"].sum()
        saidas = -movimentos.loc[movimentos["_sinal"] < 0, "_sinal"].sum()
        with st.container(horizontal=True):
            st.metric("Saldo inicial do mês", brl(abertura, ocultar), border=True)
            st.metric("Entradas", brl(entradas, ocultar), border=True)
            st.metric("Saídas", brl(saidas, ocultar), border=True)
            st.metric("Saldo final", brl(abertura + entradas - saidas, ocultar), border=True)
        st.caption("Movimentos com data futura são projeções baseadas nos lançamentos cadastrados. Transferências entre contas só se anulam quando as duas pontas estão registradas.")
        if not ocultar:
            st.line_chart(diario[["Saldo"]])
            st.markdown("**Movimentação por conta (Itaú agrupado)**")
            st.dataframe(movimentos.groupby("_grupo_conta")["_sinal"].sum().rename("Movimento líquido (R$)"), width="stretch")
        tabela = diario.reset_index()
    if ocultar:
        st.info("Ative a exibição de valores para ver a tabela e exportar o relatório.")
    else:
        st.dataframe(tabela, hide_index=True, width="stretch")
        st.download_button("Baixar relatório CSV", tabela.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"), file_name=f"{modo or 'DRE'}_{mes}.csv", mime="text/csv")
