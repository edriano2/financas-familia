"""Agrupamentos gerenciais e séries para os relatórios da família."""
import pandas as pd
from financeiro import normalizar, preparar
from classificacao import aplicar_rateios

GRUPOS_GASTOS = ["Custos fixos", "Gastos variáveis", "Estilo de vida"]


def grupo_sugerido(categoria):
    cat = normalizar(categoria)
    if any(p in cat for p in ["moradia", "educacao", "assinatura", "seguro", "imposto", "tarifa"]):
        return "Custos fixos"
    if any(p in cat for p in ["lazer", "viagem", "vestuario", "despesas pessoais", "presente", "beleza"]):
        return "Estilo de vida"
    return "Gastos variáveis"


def detalhar_dre(lancamentos, cartoes, mes, rateios=None, mapa_grupos=None):
    dados = preparar(aplicar_rateios(lancamentos, rateios), cartoes)
    dados = dados[dados["mes_ref"].eq(mes) & ~dados["_pagamento"] & dados["_natureza"].eq("Operacional")].copy()
    receitas = dados[dados["tipo"].eq("Receita") & dados["_cartao"].eq("")]
    gastos = dados[dados["tipo"].eq("Despesa") | dados["_cartao"].ne("")].copy()
    renda = round(float(receitas["valor"].sum()), 2)
    mapa = mapa_grupos or {}
    gastos["Grupo"] = gastos["categoria"].map(lambda c: mapa.get(c, grupo_sugerido(c)))
    gastos["Despesa líquida"] = -gastos["_sinal"]
    detalhe = gastos.groupby(["Grupo", "categoria"], as_index=False)["Despesa líquida"].sum()
    grupos = gastos.groupby("Grupo")["Despesa líquida"].sum().reindex(GRUPOS_GASTOS, fill_value=0.).reset_index()
    grupos["% da renda"] = grupos["Despesa líquida"].map(lambda v: float(v) / renda * 100 if renda > 0 else 0.)
    despesa = round(float(grupos["Despesa líquida"].sum()), 2)
    sobra = round(renda - despesa, 2)
    return dict(renda=renda, despesas=despesa, sobra=sobra, grupos=grupos, detalhe=detalhe, receitas=receitas, lancamentos=gastos)


def serie_caixa(diario, movimentos, semanal=True):
    serie = diario.copy()
    entradas = movimentos.loc[movimentos["_sinal"] > 0].groupby("_data")["_sinal"].sum()
    saidas = -movimentos.loc[movimentos["_sinal"] < 0].groupby("_data")["_sinal"].sum()
    serie["Entradas"] = entradas.reindex(serie.index, fill_value=0.)
    serie["Saídas"] = saidas.reindex(serie.index, fill_value=0.)
    if semanal:
        serie["Semana"] = (serie.index.day - 1) // 7 + 1
        agrupado = serie.groupby("Semana").agg(Entradas=("Entradas", "sum"), Saídas=("Saídas", "sum"), Saldo=("Saldo", "last"),
                                                  Início=("Saldo", lambda s: s.index.min()), Fim=("Saldo", lambda s: s.index.max()))
        agrupado["Período"] = [f"Sem {s}" for s in agrupado.index]
    else:
        agrupado = serie[["Entradas", "Saídas", "Saldo"]].copy()
        agrupado["Início"] = agrupado.index
        agrupado["Fim"] = agrupado.index
        agrupado["Período"] = agrupado.index.strftime("%d/%m")
    agrupado["Movimento líquido"] = agrupado["Entradas"] - agrupado["Saídas"]
    return agrupado.reset_index(drop=True)
