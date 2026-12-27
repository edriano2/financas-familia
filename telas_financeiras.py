"""Telas de faturas e relatórios, com controles que se adaptam ao celular."""
import uuid
import html
from bancos import logo_banco, nome_exibicao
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
    # Widget com chave ignora o index depois da 1ª renderização: quando o
    # padrão muda (ex.: competência do PDF), reaplica no estado.
    if st.session_state.get(chave + "_padrao") != padrao:
        st.session_state[chave + "_padrao"] = padrao
        st.session_state[chave + "_mes"] = mes_padrao
        st.session_state[chave + "_ano"] = ano_padrao
    nomes = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    with st.container(horizontal=True):
        mes = st.selectbox("Mês", range(1, 13), index=mes_padrao - 1, format_func=lambda m: nomes[m-1], key=chave + "_mes", filter_mode=None)
        anos = list(range(min(2020, ano_padrao), max(hoje.year + 6, ano_padrao + 1)))
        ano = st.selectbox("Ano", anos, index=anos.index(ano_padrao), key=chave + "_ano", filter_mode=None)
    return f"{ano:04d}-{mes:02d}"


def grafico_faturas(historico, cartoes, mes_fim, ocultar=False):
    """Últimas 12 faturas, no formato de colunas com linha."""
    from sincronizacao import saldos, faturas_oficiais
    from financeiro import aplicar_fatura_banco
    meses = [str(p) for p in pd.period_range(end=mes_fim, periods=12, freq="M")]
    valores = []
    for m in meses:
        r = aplicar_fatura_banco(resumo_faturas(historico, cartoes, m, faturas=st.session_state.get("faturas_conciliadas")), saldos(), lancamentos=historico, oficiais=faturas_oficiais())
        valores.append(0.0 if r.empty else float(r["total"].sum()))
    topo, w = max(max(valores), 1), 96
    pts = [(i * w + w / 2, 100 - 65 * max(v, 0) / topo) for i, v in enumerate(valores)]
    svg = f'<polyline fill="none" stroke="#0F5C45" stroke-width="2" points="{" ".join(f"{x},{y:.0f}" for x, y in pts)}"/>'
    for (x, y), v, m in zip(pts, valores, meses):
        rotulo = "••••" if ocultar else brl(v)
        svg += (f'<rect x="{x-44}" y="2" width="88" height="146" rx="14" fill="#7A9E8E" opacity=".14"/>'
                f'<circle cx="{x}" cy="{y:.0f}" r="5" fill="#0F5C45"/>'
                f'<text x="{x}" y="20" text-anchor="middle" font-size="12" fill="currentColor">{mes_br(m)}</text>'
                f'<text x="{x}" y="136" text-anchor="middle" font-size="11" fill="currentColor">{rotulo}</text>')
    # direction rtl abre a rolagem já no mês mais recente
    st.markdown(f'<div style="overflow-x:auto;direction:rtl"><svg width="{w*12}" height="150" style="direction:ltr;display:block">{svg}</svg></div>',
                unsafe_allow_html=True)


def cards_faturas(lancamentos, cartoes, mes, ocultar=False):
    resumo = resumo_faturas(lancamentos, cartoes, mes, faturas=st.session_state.get("faturas_conciliadas"))
    from sincronizacao import saldos, faturas_oficiais
    from financeiro import aplicar_fatura_banco
    resumo = aplicar_fatura_banco(resumo, saldos(), lancamentos=lancamentos, oficiais=faturas_oficiais())
    if resumo.empty:
        st.info("Cadastre um cartão para acompanhar suas faturas.")
        return resumo
    for _, r in resumo.iterrows():
        with st.container(border=True):
            st.markdown(f'<div class="ff-banco-titulo"><img src="{logo_banco(r["cartao"])}" alt="Banco"/><strong>{html.escape(nome_exibicao(r["cartao"]))}</strong></div>', unsafe_allow_html=True)
            st.caption(f"{r['status']} · Fecha {r['fechamento']:%d/%m/%Y} · Vence {r['vencimento']:%d/%m/%Y}")
            st.caption(f"Gastos de {mes_br(r['competencia'])} · Vencimento em {mes_br(mes)}")
            if r["base_limite_data"]:
                st.caption(f"Limite estimado a partir da fatura fechada em {data_br(r['base_limite_data'])}, atualizado pelos lançamentos e pagamentos posteriores.")
            with st.container(horizontal=True):
                st.metric("A pagar no mês", brl(r["a_pagar"], ocultar))
                st.metric("Limite disponível agora", brl(r["disponivel"], ocultar))
            pct = r["utilizado"] / r["limite"] if r["limite"] else 0
            st.progress(min(1., max(0., pct)))
            st.caption(f"Limite {brl(r['limite'], ocultar)} · Comprometido {brl(r['utilizado'], ocultar)} · Fatura {brl(r['total'], ocultar)} · Pago {brl(r['pago'], ocultar)}")
            bruto = float(r.get("bruto") or 0); abatido = float(r.get("abatido") or 0)
            if bruto > 0 or abatido > 0:
                st.caption(f"Compras do ciclo {brl(bruto, ocultar)} · Antecipado/pago abatido {brl(abatido, ocultar)} · A pagar (líquido) {brl(r['a_pagar'], ocultar)}")
            if r["disponivel"] < 0:
                st.warning("Limite excedido.")
    return resumo


def historico_faturas_mes_a_mes(lancamentos, mes, ocultar=False):
    """Faturas jan–dez do ano selecionado: vencimento, valor e fonte."""
    from sincronizacao import faturas_oficiais, saldos
    from faturas_historico import historico_local, resumo_do_ano
    dados_saldos = saldos() or {}
    historico = historico_local(
        lancamentos=lancamentos, oficiais=faturas_oficiais(),
        faturas_banco=dados_saldos.get("faturas_banco"),
        historico_salvo=dados_saldos.get("faturas_historico"),
        faturas_conciliadas=st.session_state.get("faturas_conciliadas"))
    ano = int(mes[:4])
    linhas, total, media = resumo_do_ano(historico, ano)
    st.markdown(f"**Faturas mês a mês — {ano}**")
    if not linhas:
        st.caption("Ainda sem valores de fatura neste ano. Sincronize o Pluggy "
                   "em Mais → Atualizar dados bancários para trazer as faturas.")
        return
    tabela = pd.DataFrame([{
        "Vencimento": mes_br(i["mes"]),
        "Valor": "••••" if ocultar else brl(i["valor"]),
        "Fonte": i["fonte"],
    } for i in linhas])
    st.dataframe(tabela, hide_index=True, width="stretch")
    with st.container(horizontal=True):
        st.metric(f"Total de {ano}", brl(total, ocultar))
        st.metric("Média mensal", brl(media, ocultar))
    st.caption("Meses recentes: fatura do banco via Pluggy. Meses antigos sem "
               "fatura no Pluggy: pagamento registrado da fatura.")


def tela_faturas(lancamentos, cartoes, titulares, salvar, pode_editar=True, ocultar=False):
    st.subheader("Faturas e limite dos cartões")
    mes = selecionar_mes("faturas_mes")
    st.caption(f"Consulta por vencimento: {mes_br(mes)}. Os gastos pertencem ao mês anterior, {mes_br(competencia_fatura(mes))}, salvo competência já registrada. O limite inclui as parcelas futuras.")
    st.markdown("**Últimas 12 faturas**")
    grafico_faturas(lancamentos, cartoes, mes, ocultar)
    historico_faturas_mes_a_mes(lancamentos, mes, ocultar)
    resumo = cards_faturas(lancamentos, cartoes, mes, ocultar)
    from sincronizacao import faturas_oficiais, saldos
    if not saldos().get("faturas_banco"):
        st.caption("O banco ainda não enviou o total das faturas fechadas. Sincronize ou informe o valor abaixo.")
    if pode_editar:
        with st.expander("Corrigir o total oficial desta fatura"):
            oficiais = faturas_oficiais()
            valor = st.number_input(f"Total no app do Itaú, vencimento {mes_br(mes)} (0 = automático)", min_value=0.0,
                                    value=float(oficiais.get(mes, 0.0)), step=0.01, format="%.2f", key=f"oficial_{mes}")
            if st.button("Salvar total", key=f"oficial_salvar_{mes}"):
                import json
                import sqlite_services as db
                oficiais.pop(mes, None)
                if valor > 0:
                    oficiais[mes] = round(valor, 2)
                db.meta_definir("faturas_oficiais", json.dumps(oficiais))
                st.rerun()
    if resumo.empty:
        return
    st.metric("Total de faturas a pagar neste mês", brl(resumo["a_pagar"].sum(), ocultar))
    configs = agrupar_cartoes(cartoes)
    master = cartoes[cartoes["cartao"].astype(str).str.contains("master", case=False) & cartoes["cartao"].astype(str).str.contains("ita[uú]|itáu", case=False, regex=True)]
    if len(master) > 1:
        st.info("Master Itaú usa um limite compartilhado: o maior limite cadastrado. Ajuste o cadastro se o banco informar outro limite. O primeiro cadastro do grupo define fechamento e vencimento.")
    if pode_editar:
        with st.expander("Registrar compra, estorno ou pagamento"):
            acao = st.selectbox("Operação", ["Compra no cartão", "Estorno no cartão", "Pagamento de fatura"], filter_mode=None)
            with st.form("movimento_cartao", clear_on_submit=True):
                nome = st.selectbox("Cartão", configs["cartao"].tolist(), format_func=nome_exibicao, filter_mode=None)
                valor = entrada_moeda("Valor total (R$)", min_value=0.01, step=1., format="%.2f")
                data = st.date_input("Data da operação", value=hoje_local(), format="DD/MM/YYYY")
                titular = "Família / Casa"
                descricao = st.text_input("Descrição", value=acao)
                if acao == "Pagamento de fatura":
                    from financeiro import nome_agrupado, grupo_conta
                    contas = sorted({nome_agrupado(c) for c in lancamentos.get("conta", []) if not resolver_cartao(c, cartoes)})
                    conta = st.selectbox("Conta bancária de saída", contas or ["Conta Itaú"], format_func=lambda c: grupo_conta(c, cartoes), filter_mode=None)
                    mes_alvo = st.text_input("Fatura paga (MM/AAAA)", value=mes_br(mes))
                    st.caption("Registra a saída da conta e recompõe o limite. Se o débito já foi sincronizado, vincule o registro existente abaixo para evitar duplicidade.")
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
    if pode_editar:
        with st.expander("Vincular pagamento bancário já registrado"):
            candidatos = dados[dados["_cartao"].eq("") & dados["tipo"].eq("Despesa")]
            if candidatos.empty:
                st.caption("Nenhum débito bancário disponível.")
            else:
                from sqlite_services import reescrever_lancamentos
                with st.form("vinculo_pagamento"):
                    idx = st.selectbox("Lançamento existente", candidatos.index.tolist(), format_func=lambda i: f"{data_br(candidatos.loc[i, 'data'])} · {candidatos.loc[i, 'conta']} · {candidatos.loc[i, 'descricao']} · {brl(candidatos.loc[i, 'valor'], ocultar)}", filter_mode=None)
                    cartao = st.selectbox("Cartão pago", configs["cartao"].tolist(), format_func=nome_exibicao, filter_mode=None)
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
            st.dataframe(tabela_br(itens.assign(conta=itens["conta"].map(nome_exibicao), cartao_fatura=itens["cartao_fatura"].map(nome_exibicao).where(itens["cartao_fatura"].fillna("").ne(""), ""))[["data", "conta", "descricao", "valor", "tipo", "categoria", "cartao_fatura"]], dinheiro=["valor"], datas=["data"]), hide_index=True, width="stretch")


def tela_relatorios(lancamentos, cartoes, ocultar=False):
    from relatorios_ui import tela_relatorios_profissional
    st.subheader("Fluxo" if st.session_state.get("tipo_relatorio") == "Fluxo de Caixa" else "DRE")
    meses_dados = sorted({str(m) for m in lancamentos.get("mes_ref", [])
                          if str(m).strip()}, reverse=True) if len(lancamentos) else []
    padrao = hoje_local().strftime("%Y-%m")
    if meses_dados and padrao not in meses_dados:
        padrao = meses_dados[0]
    mes = selecionar_mes("relatorio_mes", padrao=padrao)
    tela_relatorios_profissional(lancamentos, cartoes, mes, ocultar)
