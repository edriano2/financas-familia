import html
import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from ptbr import moeda_br, numero_br, percentual_br, data_br, mes_br, tabela_br, entrada_moeda
from financeiro import fluxo_caixa
from relatorios import detalhar_dre, serie_caixa, GRUPOS_GASTOS, grupo_sugerido


CORES_GRUPOS = {"Custos fixos": "#820AD1", "Gastos variáveis": "#A855F7", "Estilo de vida": "#C084FC"}


def kpis_relatorio(tipo, valores, ocultar):
    with st.container(horizontal=True, key=f"ff_kpis_{tipo}"):
        for chave, rotulo, valor, tom in valores:
            with st.container(border=False, key=f"ff_kpi_{tipo}_{chave}_{tom}"):
                st.metric(rotulo, moeda_br(valor, ocultar))


def html_distribuicao(resultado, ocultar=False):
    renda = resultado["renda"]
    linhas = []
    for _, r in resultado["grupos"].iterrows():
        linhas.append((r["Grupo"], r["Despesa líquida"], r["% da renda"], CORES_GRUPOS[r["Grupo"]]))
    sobra = resultado["sobra"]
    linhas.append(("Sobra para poupar" if sobra >= 0 else "Falta para fechar o mês", sobra, sobra/renda*100 if renda > 0 else 0., "#12A66A" if sobra >= 0 else "#E5484D"))
    saida = ['<div class="ff-distribuicao">']
    for nome, valor, percentual, cor in linhas:
        falta = nome == "Falta para fechar o mês"
        pct = (percentual_br(abs(percentual) if falta else percentual) + (" da renda em falta" if falta else " da renda")) if renda > 0 else "Sem renda registrada no período"
        largura = abs(percentual) if falta else percentual
        saida.append(f'<div class="ff-distribuicao-item"><div class="ff-distribuicao-head"><strong>{html.escape(nome)}</strong><span>{moeda_br(valor, ocultar)}</span></div>'
                     f'<div class="ff-track"><div style="width:{min(100., max(0., largura)):.3f}%;background:{cor}"></div></div>'
                     f'<div class="ff-distribuicao-pct">{pct}</div></div>')
    saida.append('</div>')
    return "".join(saida)


def figura_caixa(serie, escuro=False):
    fig = go.Figure()
    x = serie["Período"].tolist()
    intervalo = [f"{data_br(a)} a {data_br(b)}" for a, b in zip(serie["Início"], serie["Fim"])]
    for nome, coluna, cor, sinal in [("Entradas", "Entradas", "#12A66A", 1), ("Saídas", "Saídas", "#E5484D", -1)]:
        fig.add_trace(go.Bar(name=nome, x=x, y=serie[coluna]*sinal, marker_color=cor, marker_line_width=0,
            customdata=[[moeda_br(v), d] for v, d in zip(serie[coluna], intervalo)],
            hovertemplate=f"<b>{nome}</b><br>%{{customdata[0]}}<br>%{{customdata[1]}}<extra></extra>"))
    fig.add_trace(go.Scatter(name="Saldo em conta", x=x, y=serie["Saldo"], mode="lines+markers", line=dict(color="#820AD1" if not escuro else "#C084FC", width=3),
        marker=dict(size=7), customdata=[[moeda_br(v), d] for v, d in zip(serie["Saldo"], intervalo)],
        hovertemplate="<b>Saldo em conta</b><br>%{customdata[0]}<br>%{customdata[1]}<extra></extra>"))
    valores = [0., *serie["Entradas"].tolist(), *(-serie["Saídas"]).tolist(), *serie["Saldo"].tolist()]
    inferior, superior = min(valores), max(valores)
    amplitude = superior-inferior or 1.
    passo = 10 ** math.floor(math.log10(amplitude/4))
    passo = max(passo, round(amplitude/4/passo)*passo)
    inicio = math.floor(inferior/passo)*passo
    ticks = [inicio+i*passo for i in range(int(math.ceil((superior-inicio)/passo))+1)]
    fig.update_layout(height=370, barmode="relative", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#F5F0FF" if escuro else "#352244"),
        margin=dict(l=8, r=8, t=20, b=12), legend=dict(orientation="h", y=-.18, x=0), hovermode="x unified",
        xaxis=dict(title=None, fixedrange=True),
        yaxis=dict(title=None, tickvals=ticks, ticktext=[moeda_br(v) for v in ticks], zeroline=True, zerolinecolor="#C4B5D8", gridcolor="rgba(130,10,209,0.08)", fixedrange=True))
    return fig


def tela_relatorios_profissional(lancamentos, cartoes, mes, ocultar=False):
    rateios = st.session_state.get("rateios_financeiros")
    grupos_salvos = st.session_state.get("grupos_gastos", pd.DataFrame(columns=["categoria", "grupo"]))
    mapa = dict(zip(grupos_salvos["categoria"], grupos_salvos["grupo"]))
    modo = st.segmented_control("Relatório", ["DRE", "Fluxo de Caixa"], default="DRE", key="tipo_relatorio")
    st.caption(mes_br(mes, extenso=True))
    if modo != "Fluxo de Caixa":
        dados = detalhar_dre(lancamentos, cartoes, mes, rateios, mapa)
        kpis_relatorio("dre", [("renda", "Renda recebida", dados["renda"], "roxo"),
                                ("gastos", "Gastos do mês", dados["despesas"], "lilas"),
                                ("resultado", "Sobra do mês" if dados["sobra"] >= 0 else "Falta no mês", dados["sobra"], "verde" if dados["sobra"] >= 0 else "vermelho")], ocultar)
        st.markdown("**Como sua renda foi distribuída**")
        st.caption("Cada barra mostra a parcela da renda usada pelo grupo. A sobra é o resultado do mês; ela não representa uma aplicação já realizada.")
        st.markdown(html_distribuicao(dados, ocultar), unsafe_allow_html=True)
        if dados["renda"] <= 0:
            st.info("Sem renda registrada neste mês: os valores dos gastos continuam disponíveis, mas os percentuais da renda não se aplicam.")
        for grupo in GRUPOS_GASTOS:
            detalhe = dados["detalhe"][dados["detalhe"]["Grupo"].eq(grupo)].copy()
            total = detalhe["Despesa líquida"].sum()
            with st.expander(f"{grupo} · {moeda_br(total, ocultar)}"):
                if detalhe.empty:
                    st.caption("Nenhum gasto neste grupo no período.")
                elif not ocultar:
                    st.dataframe(tabela_br(detalhe[["categoria", "Despesa líquida"]].rename(columns={"categoria": "Categoria"}), dinheiro=["Despesa líquida"]), hide_index=True, width="stretch")
        with st.expander("Entenda este resultado"):
            st.write("Receitas operacionais menos gastos do mês. As compras do cartão entram na competência dos gastos, e o pagamento da fatura fica no Fluxo de Caixa. Estornos reduzem despesas. Transferências e resgates não aumentam a renda operacional.")
        if st.session_state.get("perfil_usuario_logado") != "Visualizador":
            with st.expander("Organizar categorias nos grupos de gastos"):
                st.caption("A organização inicial é uma sugestão. Escolha o grupo de cada categoria para refletir a rotina da família.")
                categorias = sorted(set(lancamentos.get("categoria", [])) - {"Pagamento de fatura"})
                base = pd.DataFrame([dict(categoria=c, grupo=mapa.get(c, grupo_sugerido(c))) for c in categorias], columns=["categoria", "grupo"])
                editado = st.data_editor(base, hide_index=True, width="stretch", disabled=["categoria"], key="organizar_grupos_gastos",
                    column_config={"categoria": "Categoria", "grupo": st.column_config.SelectboxColumn("Grupo de gastos", options=GRUPOS_GASTOS, required=True)})
                if st.button("Salvar organização dos gastos", key="salvar_grupos_gastos"):
                    from google_services import salvar_grupos_gastos
                    # Preserva categorias antigas que não aparecem no período carregado.
                    manter = grupos_salvos[~grupos_salvos["categoria"].isin(editado["categoria"])]
                    salvar_grupos_gastos(pd.concat([manter, editado], ignore_index=True))
                    st.session_state["feedback_operacao"] = "Grupos de gastos atualizados."
                    st.rerun()
        exportar = dados["detalhe"].rename(columns={"categoria": "Categoria"})
        exportar = pd.concat([pd.DataFrame([{"Grupo": "Renda recebida", "Categoria": "Receitas operacionais", "Despesa líquida": dados["renda"]}]),
                              exportar, pd.DataFrame([{"Grupo": "Resultado", "Categoria": "Sobra do mês", "Despesa líquida": dados["sobra"]}])], ignore_index=True)
        exportar = exportar.rename(columns={"Despesa líquida": "Valor (R$)"})
        nome = "DRE"
    else:
        with st.expander("Ajustar saldo de abertura"):
            inicial = entrada_moeda("Saldo bancário anterior ao primeiro lançamento (R$)", value=0., key="saldo_abertura_fc")
            st.caption("Informe o saldo anterior ao primeiro lançamento do histórico. O app calcula a abertura do mês usando os movimentos anteriores.")
        if inicial is None:
            return
        abertura, movimentos, diario = fluxo_caixa(lancamentos, cartoes, mes, inicial)
        entradas = float(movimentos.loc[movimentos["_sinal"] > 0, "_sinal"].sum())
        saidas = float(-movimentos.loc[movimentos["_sinal"] < 0, "_sinal"].sum())
        kpis_relatorio("fc", [("abertura", "Saldo inicial", abertura, "lilas"), ("entradas", "Entradas", entradas, "verde"),
                              ("saidas", "Saídas", saidas, "vermelho"), ("final", "Saldo final", abertura+entradas-saidas, "roxo")], ocultar)
        st.markdown("**Entradas, saídas e saldo em conta**")
        frequencia = st.segmented_control("Visão do caixa", ["Por semana", "Por dia"], default="Por semana", key="frequencia_fc")
        serie = serie_caixa(diario, movimentos, semanal=frequencia != "Por dia")
        if not ocultar:
            st.plotly_chart(figura_caixa(serie, st.session_state.get("modo_escuro_mobills", False)), width="stretch", config={"displayModeBar": False, "scrollZoom": False})
        else:
            st.info("Ative a exibição de valores para consultar o gráfico do caixa.")
        st.caption("Barras verdes: entradas. Barras vermelhas: saídas. Linha roxa: saldo no fim de cada dia ou semana. O caixa considera a data do débito ou crédito; a compra no cartão entra quando a fatura é paga.")
        hoje = pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None).normalize()
        if (movimentos["_data"] > hoje).any():
            st.info("O mês contém movimentos com data futura. Esses valores são projeções registradas no histórico.")
        if movimentos.empty:
            st.info("Sem movimentos bancários neste mês. O saldo permanece igual ao saldo inicial.")
        if not ocultar:
            for _, r in serie.iterrows():
                with st.expander(f"{r['Período']} · {data_br(r['Início'])} a {data_br(r['Fim'])}"):
                    st.write(f"Entrou {moeda_br(r['Entradas'])} · Saiu {moeda_br(r['Saídas'])} · Saldo {moeda_br(r['Saldo'])}")
            with st.expander("Movimentação por conta"):
                tabela = movimentos.groupby("_grupo_conta", as_index=False)["_sinal"].sum().rename(columns={"_grupo_conta": "Conta", "_sinal": "Movimento líquido"})
                st.dataframe(tabela_br(tabela, dinheiro=["Movimento líquido"]), hide_index=True, width="stretch")
        exportar = serie[["Período", "Início", "Fim", "Entradas", "Saídas", "Movimento líquido", "Saldo"]].copy()
        exportar["Início"] = exportar["Início"].map(data_br)
        exportar["Fim"] = exportar["Fim"].map(data_br)
        nome = "Fluxo_de_Caixa"
    if not ocultar:
        st.download_button("Baixar relatório CSV", exportar.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                           file_name=f"{nome}_{mes_br(mes).replace('/', '-')}.csv", mime="text/csv")
