"""Sincroniza o Pluggy (últimos 30 dias), classifica e liquida faturas."""
import json
import re

import pandas as pd
import streamlit as st

import sqlite_services as db
import diagnostico as diag
from classificacao import classificar_dataframe
from conciliacao import padronizar_importacao, planejar_importacao, aplicar_plano
from financeiro import normalizar, agrupar_cartoes, resolver_cartao, resumo_faturas, mudar_mes

_A = "Alimentação"
# A ordem importa: a primeira expressão encontrada vence. Texto sem espaços nem acentos.
PADROES = [
    (r"corretagem|irrf|iof|tarifa|anuidade|juros|encargo", "Tarifas e impostos", "Tarifas"),
    (r"ipva|iptu|darf|imposto|detran", "Tarifas e impostos", "Impostos"),
    (r"mercadoli|mercadopago\*?merc|shopee|amazonmarket|aliexpress|magalu|magazine", "Compras", "Loja / Online"),
    (r"netflix|spotify|youtube|disney|primevideo|hbomax|globoplay|applecom|googleone", "Assinaturas", "Streaming / Apps"),
    (r"autoposto|postodecombustiveis|postodecombustivel|(?<!im)posto|combusti|ipiranga|petrobr|shell|gasstation|alecombustiveis", "Transporte", "Combustível"),
    (r"uber|99app|99pop|estaciona|pedagio|semparar|veloe|parking", "Transporte", "App / Pedágio / Estacionamento"),
    (r"drogaria|drogasil|drogal|drogaraia|farma|raia|paguemenos|pharmacy", "Saúde", "Farmácia"),
    (r"unimed|clinica|laborat|odonto|hospital|medic|otica|fisio", "Saúde", "Consultas / Exames / Plano"),
    (r"padaria|panific|hotpao|paodequeijo|acougue|casadecarne", _A, "Padaria / Açougue"),
    (r"jauserve|supermerc|mercado|mercear|atacad|assai|hortifrut|quitanda|groceries", _A, "Supermercado"),
    (r"ifood|restaur|lanch|pizz|burg|chopp|sorvet|acai|espet|churrasc|cafeteria|sushi|pastel|eatingout|fooddelivery", _A, "Restaurante / Delivery"),
    (r"boticario|natura|cosmet|perfum|barbear|cabele|salao|estetica|manicure", "Cuidados pessoais", "Beleza"),
    (r"biju|modas|calcad|sapat|boutique|confeccoes|renner|riachuelo|clothing", "Compras", "Vestuário"),
    (r"cpfl|energisa|electricity", "Moradia", "Energia / Água / Gás"),
    (r"saae|sabesp|ultragaz|liquigas", "Moradia", "Energia / Água / Gás"),
    (r"claro|telefonica|vivofibra|vivomovel|^vivo|timsa|internet|telecom", "Moradia", "Internet / Telefone"),
    (r"escola|colegio|faculdade|curso|livraria|education", "Educação", "Escola / Cursos / Livros"),
    (r"petshop|veterin|agropet|racao", "Pets", "Geral"),
    (r"seguro|seguradora", "Seguros", "Geral"),
    (r"foto|cinema|ingresso|hotel|pousada|airbnb|decolar|latam|azullinhas", "Lazer", "Viagens / Passeios"),
    (r"leroy|material|construc|ferrag|tintas|moveis|colchao", "Moradia", "Manutenção Casa"),
]


def sugerir(descricao, extra=""):
    for texto in (descricao, extra):
        compacto = normalizar(texto).replace(" ", "")
        for padrao, categoria, sub in PADROES:
            if compacto and re.search(padrao, compacto):
                return categoria, sub
    return None


def classificar_inteligente(df):
    """Preenche só o que está sem categoria; nunca altera escolha manual."""
    df = df.copy()
    for i, r in df.iterrows():
        if str(r.get("classificacao_manual", "")).casefold() == "sim":
            continue
        if str(r.get("categoria", "")) not in ("", "A Classificar") or r.get("tipo") != "Despesa":
            continue
        achado = sugerir(r.get("descricao", ""), r.get("categoria_pluggy", ""))
        if achado:
            df.at[i, "categoria"], df.at[i, "subcategoria"] = achado
    return df


def liquidar_faturas(df, cartoes, faturas=None):
    """Saída bancária com o valor exato de uma fatura em aberto liquida essa fatura."""
    df = df.copy()
    if df.empty:
        return df
    for coluna in ("cartao_fatura", "mes_fatura", "status_conciliacao"):
        if coluna not in df:
            df[coluna] = ""
    resumos = {}  # um cálculo por mês; refeito só quando um pagamento é vinculado
    for i, r in df.sort_values("data").iterrows():
        if r["tipo"] != "Despesa" or resolver_cartao(r["conta"], cartoes) or str(df.at[i, "mes_fatura"]):
            continue
        data = pd.to_datetime(r["data"], errors="coerce")
        if pd.isna(data):
            continue
        base = data.date().replace(day=1)
        achados = []
        for mes in [mudar_mes(base, d).strftime("%Y-%m") for d in (-1, 0, 1)]:
            if mes not in resumos:
                resumos[mes] = resumo_faturas(df, cartoes, mes, faturas=faturas)
            for _, f in resumos[mes].iterrows():
                dias = (data.date() - f["vencimento"]).days
                if -10 <= dias <= 15 and f["a_pagar"] > 0 and abs(float(r["valor"]) - f["a_pagar"]) < .005:
                    achados.append((f["cartao"], mes))
        if len(achados) == 1:
            df.loc[i, ["categoria", "subcategoria", "cartao_fatura", "mes_fatura", "status_conciliacao"]] = [
                "Pagamento de fatura", "Geral", *achados[0], "Pagamento vinculado"]
            resumos.clear()
    return df


def sincronizar(progresso=None, data_inicio=None, data_fim=None):
    """Executa a sincronização registrando início, fim e erros no log."""
    diag.log("início")
    try:
        resultado = _sincronizar(progresso, data_inicio, data_fim)
    except Exception as erro:
        diag.falha("sincronização", erro)
        raise
    diag.log(f"fim: sucesso={resultado[0]}")
    return resultado


def _sincronizar(progresso=None, data_inicio=None, data_fim=None):
    """Retorna (sucesso, mensagem), atualizando o termômetro quando fornecido."""
    progresso = progresso or (lambda fracao, etapa: None)
    progresso(0.01, "Iniciando sincronização…")
    from datetime import date
    from pluggy_ui import _buscar
    data_inicio = data_inicio or date(date.today().year, 1, 1)
    data_fim = data_fim or date.today()
    if data_inicio > data_fim:
        return False, "A data inicial não pode ser posterior à data final."
    pacote = db.carregar_dados()
    existentes, regras, cartoes = pacote[0], pacote[3], pacote[5]
    diag.log(f"período pedido: {data_inicio} a {data_fim}")
    diag.resumo_banco("antes", existentes)
    configs = agrupar_cartoes(cartoes)
    itau = next((c for c in configs.get("cartao", []) if "bb" not in normalizar(c).split()), "")
    novos = _buscar(itau, data_inicio=data_inicio, data_fim=data_fim, progresso=progresso)
    progresso(0.97, "Classificando lançamentos e atualizando o banco local…")
    cartoes = db.carregar_dados()[5]  # a busca pode ter cadastrado o cartão BB
    total_novos = 0
    proposta = existentes
    if not novos.empty:
        dados = padronizar_importacao(novos, cartoes, itau)
        dados = classificar_inteligente(classificar_dataframe(dados, regras))
        diag.divergencias(existentes, dados)
        plano = planejar_importacao(existentes, dados, cartoes)
        usados = {p["destino"] for p in plano if p["destino"]}
        escolhas = {}
        for p in plano:
            if p["revisar"]:
                livre = next((c for c in p["candidatos"] if c not in usados), "")
                usados.add(livre)
                escolhas[p["numero"]] = livre
        proposta, total_novos, total_vinculados = aplicar_plano(existentes, plano, escolhas)
        diag.log(f"recebidos {len(dados)}, novos {total_novos}, vinculados a existentes "
                 f"{total_vinculados}, dúvidas resolvidas automaticamente {len(escolhas)}")
    proposta = liquidar_faturas(classificar_inteligente(proposta), cartoes, db.carregar_faturas())
    if not proposta.empty:
        # A camada SQLite desta versão expõe reescrever_lancamentos();
        # persistir_lancamentos_pluggy_incremental não existe no schema atual.
        # Mantém o mesmo fluxo de gravação usado pela versão original do app.
        for _, item in proposta[["categoria", "subcategoria"]].drop_duplicates().iterrows():
            if item["categoria"] in {categoria for _, categoria, _ in PADROES}:
                db.adicionar_categoria_subcategoria(
                    item["categoria"], item["subcategoria"], "Despesa"
                )
        db.reescrever_lancamentos(proposta)
        diag.resumo_banco("depois", db.carregar_dados()[0])
    st.cache_data.clear()
    progresso(1.0, "Sincronização concluída.")
    return True, f"Sincronização concluída de {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y}: {total_novos} lançamentos novos."


def sincronizar_ao_abrir():
    """Não sincroniza automaticamente durante a abertura/login.

    A atualização bancária deve ser iniciada exclusivamente pelo administrador
    em Mais > Contas e administração > Atualizar dados bancários.
    """
    return None



def faturas_oficiais():
    return json.loads(db.meta_obter("faturas_oficiais") or "{}")


def saldos():
    return json.loads(db.meta_obter("pluggy_saldos") or "{}")
