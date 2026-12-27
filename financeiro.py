"""Regras financeiras independentes da interface e do Google Sheets."""
import calendar
import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd


def hoje_local():
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def saudacao_local(agora=None):
    agora = agora or datetime.now(ZoneInfo("America/Sao_Paulo"))
    if agora.tzinfo is not None:
        agora = agora.astimezone(ZoneInfo("America/Sao_Paulo"))
    return "Bom dia" if 5 <= agora.hour < 12 else ("Boa tarde" if 12 <= agora.hour < 18 else "Boa noite")


def normalizar(texto):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()).strip()


def nome_agrupado(nome, cartao=False):
    n = normalizar(nome)
    if "itau" in n and ("master" in n or cartao):
        # Agrupa somente a família Mastercard; outros produtos permanecem separados.
        if "master" in n:
            return "Master Itaú"
    if "itau" in n and not cartao and not any(x in n for x in ("master", "visa", "cartao", "credito")):
        return "Conta Itaú"
    if not cartao and ("banco do brasil" in n or "bancodobrasil" in n or "bb" in n.split()) and not any(p in n for p in ("cartao", "ourocard", "credito")):
        return "Conta Banco do Brasil"
    return str(nome).strip()


def grupo_conta(nome, cartoes):
    from bancos import instituicao
    cc = resolver_cartao(nome, cartoes)
    banco = instituicao(nome)
    if cc:
        return "Cartões Itaú" if banco == "Itaú" or instituicao(cc) == "Itaú" else cc
    if banco == "Itaú":
        return "Contas Itaú"
    if banco == "Banco do Brasil":
        return "Contas BB"
    return str(nome).strip()


def filtrar_conta(df, selecao, cartoes):
    return df.copy() if selecao == "Todas" else df[df["conta"].map(lambda c: grupo_conta(c, cartoes)).eq(selecao)].copy()


def ultimos_gastos(df, cartoes, mes, origem="Contas e cartões", hoje=None, limite=8):
    hoje = hoje or hoje_local()
    dados = preparar(df, cartoes)
    fim = min(hoje, mudar_mes(date.fromisoformat(mes + "-01"), 1) - timedelta(days=1))
    estado = dados.get("status_conciliacao", pd.Series("", index=dados.index)).fillna("")
    dados = dados[dados["tipo"].eq("Despesa") & ~dados["_pagamento"] & dados["_natureza"].eq("Operacional") &
                  dados["_data"].le(pd.Timestamp(fim)) & ~estado.eq("Previsto") & dados["mes_ref"].le(mes)]
    if origem == "Só contas":
        dados = dados[dados["_cartao"].eq("")]
    elif origem == "Só cartões":
        dados = dados[dados["_cartao"].ne("")]
    return dados.sort_values(["data", "id_transacao"], ascending=[False, False]).head(limite)


def agrupar_cartoes(cartoes):
    if cartoes.empty:
        return cartoes.copy()
    c = cartoes.copy()
    c["cartao"] = c["cartao"].map(lambda n: nome_agrupado(n, True))
    # Limite compartilhado: nunca somar limites duplicados dos cartões adicionais.
    return c.groupby("cartao", sort=False, as_index=False).agg(
        instituicao=("instituicao", "first"), titular=("titular", lambda s: s.iloc[0] if s.nunique() == 1 else "Família / Casa"),
        limite_total=("limite_total", "max"), dia_fechamento=("dia_fechamento", "first"), dia_vencimento=("dia_vencimento", "first"))


def resolver_cartao(nome, cartoes):
    nome = nome_agrupado(nome, True)
    for _, r in cartoes.iterrows():
        c = r["cartao"]
        aliases = str(r.get("aliases", "") or "").split(";")
        if any(normalizar(nome_agrupado(a, True)) == normalizar(nome) for a in [c, *aliases] if a.strip()):
            return nome_agrupado(c, True)
    # Compatibilidade com o único cartão Itaú do cadastro legado deste app.
    if "master" in normalizar(nome) and "itau" in normalizar(nome):
        legados = [r["cartao"] for _, r in cartoes.iterrows()
                   if normalizar(r["cartao"]) in ("itau personalite", "itau personnalite")]
        if len(legados) == 1:
            return nome_agrupado(legados[0], True)
    return ""


def dia_mes(ano, mes, dia):
    return date(ano, mes, min(max(int(dia), 1), calendar.monthrange(ano, mes)[1]))


def mudar_mes(d, meses):
    n = d.year * 12 + d.month - 1 + meses
    return dia_mes(n // 12, n % 12 + 1, d.day)


def competencia_fatura(mes_vencimento):
    """Política gerencial da família: gastos no mês anterior ao vencimento."""
    return mudar_mes(date.fromisoformat(mes_vencimento + "-01"), -1).strftime("%Y-%m")


def ajustar_competencias(lancamentos, cartoes, faturas=None):
    from ptbr import data_iso, mes_iso
    df = lancamentos.copy()
    if df.empty:
        return df
    configs = {r["cartao"]: r for _, r in agrupar_cartoes(cartoes).iterrows()}
    referencias = {}
    if faturas is not None:
        for _, f in faturas.fillna("").iterrows():
            cc = resolver_cartao(f["cartao"], cartoes)
            if cc and f.get("mes_fatura"):
                referencias[(cc, f["mes_fatura"])] = f.get("mes_competencia") or competencia_fatura(f["mes_fatura"])
    for i, r in df.iterrows():
        cc = resolver_cartao(r.get("conta", ""), cartoes)
        if not cc or r.get("categoria") == "Pagamento de fatura":
            continue
        try:
            mes = mes_iso(r.get("mes_fatura", ""))
        except ValueError:
            data = data_iso(r.get("data", ""))
            if not data:
                continue
            cfg = configs[cc]
            mes = mes_da_compra(date.fromisoformat(data), cfg["dia_fechamento"], cfg["dia_vencimento"])
        competencia = referencias.get((cc, mes))
        if not competencia and r.get("base_limite") and (cc, r["base_limite"]) in referencias:
            base = date.fromisoformat(str(r["base_limite"]) + "-01")
            destino = date.fromisoformat(mes + "-01")
            delta = (destino.year-base.year)*12 + destino.month-base.month
            competencia = mudar_mes(date.fromisoformat(referencias[(cc, r["base_limite"])] + "-01"), delta).strftime("%Y-%m")
        df.at[i, "mes_fatura"] = mes
        df.at[i, "mes_ref"] = competencia or competencia_fatura(mes)
    return df


def ciclo_fatura(mes, fechamento, vencimento):
    base = date.fromisoformat(mes + "-01")
    vence = dia_mes(base.year, base.month, vencimento)
    base_fecha = mudar_mes(base, -1) if int(fechamento) >= int(vencimento) else base
    fecha = dia_mes(base_fecha.year, base_fecha.month, fechamento)
    anterior = mudar_mes(base_fecha, -1)
    inicio = dia_mes(anterior.year, anterior.month, fechamento)
    return inicio, fecha, vence


def mes_da_compra(data_compra, fechamento, vencimento):
    # Convenção explícita: compra no dia do fechamento entra nesta fatura.
    base = data_compra.replace(day=1)
    if data_compra > dia_mes(base.year, base.month, fechamento):
        base = mudar_mes(base, 1)
    if int(vencimento) <= int(fechamento):
        base = mudar_mes(base, 1)
    return base.strftime("%Y-%m")


def preparar(lancamentos, cartoes):
    from parsers import classificar_natureza_fluxo
    df = lancamentos.copy()
    for col in ("conta", "data", "tipo", "categoria", "subcategoria", "descricao", "cartao_fatura", "mes_fatura", "titular", "mes_ref"):
        if col not in df:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
    if "valor" not in df:
        df["valor"] = 0.0
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce").fillna(0.0).abs().astype(float)
    df["_data"] = pd.to_datetime(df["data"], errors="coerce")
    df["_cartao"] = df["conta"].map(lambda n: resolver_cartao(n, cartoes))
    df["_pagamento"] = df["categoria"].map(normalizar).eq("pagamento de fatura")
    df["_vinculo"] = df["cartao_fatura"].map(lambda n: resolver_cartao(n, cartoes))
    df["_sinal"] = df["valor"].where(df["tipo"].eq("Receita"), -df["valor"])
    df["_natureza"] = df.apply(classificar_natureza_fluxo, axis=1) if not df.empty else pd.Series(dtype=str)
    df["_grupo_conta"] = df["conta"].map(lambda c: grupo_conta(c, cartoes)) if not df.empty else pd.Series(dtype=str)
    return df


_ITENS_CACHE = {}


def _assinatura(df):
    """Muda quando qualquer célula, coluna ou a ordem das linhas muda."""
    linhas = pd.util.hash_pandas_object(df, index=True).values.tobytes()
    return (tuple(map(str, df.columns)), tuple(map(str, df.dtypes)), hashlib.sha256(linhas).hexdigest())


def itens_faturas(lancamentos, cartoes):
    """Mesmo resultado de antes, calculado uma vez por versão dos dados.

    A tela inicial pede este preparo mais de dez vezes por abertura.
    """
    try:
        chave = (_assinatura(lancamentos), _assinatura(cartoes))
    except TypeError:
        return _itens_faturas(lancamentos, cartoes)
    pronto = _ITENS_CACHE.get(chave)
    if pronto is None:
        pronto = _itens_faturas(lancamentos, cartoes)
        while len(_ITENS_CACHE) >= 4:
            _ITENS_CACHE.pop(next(iter(_ITENS_CACHE)), None)
        _ITENS_CACHE[chave] = pronto
    return pronto.copy()


def _itens_faturas(lancamentos, cartoes):
    df = preparar(lancamentos, cartoes)
    configs = {r["cartao"]: r for _, r in agrupar_cartoes(cartoes).iterrows()}
    meses = []
    for _, r in df.iterrows():
        if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", r["mes_fatura"]):
            meses.append(r["mes_fatura"])
        elif r["_cartao"] and pd.notna(r["_data"]):
            c = configs[r["_cartao"]]
            meses.append(mes_da_compra(r["_data"].date(), c["dia_fechamento"], c["dia_vencimento"]))
        else:
            meses.append("")
    df["_mes_fatura"] = meses
    return df


def aplicar_fatura_banco(resumo, saldos, hoje=None, lancamentos=None, oficiais=None):
    """Valor oficial: informado na tela > fatura fechada do banco > fatura aberta do banco."""
    from bancos import instituicao
    if resumo.empty:
        return resumo
    itau = resumo.index[resumo["cartao"].map(instituicao).eq("Itaú")]
    if len(itau) != 1:  # com vários cartões não há como saber qual é
        return resumo
    i, saldos = itau[0], saldos or {}
    hoje = pd.Timestamp(hoje or hoje_local())
    vence = pd.Timestamp(resumo.at[i, "vencimento"])
    mes = f"{vence:%Y-%m}"
    informado = (oficiais or {}).get(mes)
    fechado = (saldos.get("faturas_banco") or {}).get(mes)
    aberto = (saldos.get("cartao_itau") or {}).get("fatura_aberta") or saldos.get("fatura_aberta")
    if informado is None and fechado is None:
        if not aberto or float(aberto) <= 0 or not 0 <= (vence - hoje).days < 31:
            return resumo
        valor, status, pago = float(aberto), "aberta, valor do banco", False
    else:
        valor, status, pago = float(informado if informado is not None else fechado), "valor oficial", False
        if lancamentos is not None and not lancamentos.empty:
            datas = pd.to_datetime(lancamentos["data"], errors="coerce")
            pago = bool((lancamentos["tipo"].eq("Despesa")
                         & (pd.to_numeric(lancamentos["valor"], errors="coerce").abs() - valor).abs().lt(0.01)
                         & datas.between(vence - pd.Timedelta(days=10), vence + pd.Timedelta(days=20))).any())
    resumo = resumo.copy()
    # pandas 3 não aceita centavos em coluna int64: dinheiro é sempre float.
    for col in ("total", "a_pagar", "pago", "limite", "utilizado", "disponivel", "bruto", "creditos", "abatido"):
        if col in resumo:
            resumo[col] = pd.to_numeric(resumo[col], errors="coerce").fillna(0.0).astype(float)
    bruto = float(resumo.at[i, "bruto"]) if "bruto" in resumo else float(resumo.at[i, "total"])
    if "abatido" in resumo:
        # Antecipado/pago já abatido: diferença entre compras do ciclo e o
        # valor líquido do banco (ou o pago vinculado, o que for maior).
        resumo.loc[i, "abatido"] = round(max(bruto - float(valor),
                                       float(resumo.at[i, "pago"] or 0), 0.0), 2)
    resumo.loc[i, "total"] = float(valor)
    resumo.loc[i, "a_pagar"] = 0.0 if pago else (valor if status.startswith("aberta") else max(valor - float(resumo.at[i, "pago"] if "pago" in resumo else 0), 0.0))
    resumo.loc[i, "status"] = "Paga" if pago else status
    return resumo


def resumo_faturas(lancamentos, cartoes, mes, hoje=None, faturas=None):
    hoje = hoje or hoje_local()
    df = itens_faturas(lancamentos, cartoes)
    rows = []
    for _, c in agrupar_cartoes(cartoes).iterrows():
        nome = c["cartao"]
        compras = df[df["_cartao"].eq(nome) & ~df["_pagamento"]]
        pagamentos = df[df["_pagamento"] & df["_vinculo"].eq(nome) & (df["_data"] <= pd.Timestamp(hoje))]
        itens = compras[compras["_mes_fatura"].eq(mes)]
        bruto = round(float(itens.loc[itens["tipo"].eq("Despesa"), "valor"].sum()), 2)
        creditos = round(float(itens.loc[itens["tipo"].eq("Receita"), "valor"].sum()), 2)
        total = round(float(-itens["_sinal"].sum()), 2)
        pago = round(float(-pagamentos[pagamentos["_mes_fatura"].eq(mes)]["_sinal"].sum()), 2)
        pago = pago or 0.0  # evita "-0,00"
        pendente = max(0., round(total - pago, 2))
        # Todas as parcelas já lançadas comprometem o limite, inclusive as futuras.
        usado = max(0., round(float(-compras["_sinal"].sum() + pagamentos["_sinal"].sum()), 2))
        inicio, fecha, vence = ciclo_fatura(mes, c["dia_fechamento"], c["dia_vencimento"])
        conciliacao = "Sem fatura PDF"
        competencia = competencia_fatura(mes)
        base_limite_data = ""
        registros = faturas.copy().fillna("") if faturas is not None else pd.DataFrame()
        if not registros.empty:
            registros = registros[registros["cartao"].map(lambda n: resolver_cartao(n, cartoes)).eq(nome)]
            selecionada = registros[registros["mes_fatura"].eq(mes)]
            if not selecionada.empty:
                oficial = selecionada.iloc[-1]
                total = round(float(oficial["total_fatura"]), 2)
                pendente = max(0., round(total - pago, 2))
                fecha = date.fromisoformat(oficial["fechamento"])
                vence = date.fromisoformat(oficial["vencimento"])
                conciliacao = oficial["status"]
                competencia = oficial.get("mes_competencia") or competencia
                if conciliacao == "Mês conciliado":
                    confirmados = itens.get("status_conciliacao", pd.Series("", index=itens.index)).eq("Conciliado")
                    if not confirmados.all() or abs(-itens.loc[confirmados, "_sinal"].sum() - total) > .01:
                        conciliacao = "Revisar divergências"
            bases = registros[registros["fechamento"].le(hoje.isoformat())].sort_values("fechamento")
            if not bases.empty:
                base = bases.iloc[-1]
                data_base, mes_base = base["fechamento"], base["mes_fatura"]
                # O limite do PDF já inclui as parcelas futuras: não as somar novamente.
                base_linhas = compras.get("base_limite", pd.Series("", index=compras.index)).fillna("").astype(str)
                novas = compras[base_linhas.eq("") & ((compras["data"] > data_base) | (compras["_mes_fatura"] > mes_base))]
                pagos_depois = pagamentos[pagamentos["data"] > data_base]
                usado = max(0., round(float(base["limite_utilizado"]) - float(novas["_sinal"].sum()) + float(pagos_depois["_sinal"].sum()), 2))
                c = c.copy()
                c["limite_total"] = float(base["limite_total"]) or float(c["limite_total"])
                base_limite_data = data_base
        if total > 0 and pendente <= 0:
            status = "Paga"
        elif hoje > vence and pendente > 0:
            status = "Vencida"
        elif hoje == fecha:
            status = "Fecha hoje"
        elif hoje > fecha:
            status = "Fechada"
        elif hoje <= inicio:
            status = "Futura"
        else:
            status = "Aberta"
        rows.append(dict(cartao=nome, titular=c["titular"], limite=float(c["limite_total"]),
                         utilizado=usado, disponivel=float(c["limite_total"]) - usado,
                         total=float(total), pago=float(pago), a_pagar=float(pendente),
                         bruto=float(bruto), creditos=float(creditos),
                         abatido=float(max(pago + creditos, 0.0)), fechamento=fecha,
                         vencimento=vence, status=status, conciliacao=conciliacao, base_limite_data=base_limite_data, competencia=competencia))
    resultado = pd.DataFrame(rows)
    for col in ("limite", "utilizado", "disponivel", "total", "pago", "a_pagar", "bruto", "creditos", "abatido"):
        if col in resultado:
            resultado[col] = pd.to_numeric(resultado[col], errors="coerce").fillna(0.0).astype(float)
    return resultado


def dre(lancamentos, cartoes, mes, rateios=None):
    from classificacao import aplicar_rateios
    lancamentos = aplicar_rateios(lancamentos, rateios)
    df = preparar(lancamentos, cartoes)
    df = df[df["mes_ref"].eq(mes) & ~df["_pagamento"] & df["_natureza"].eq("Operacional")]
    # Créditos no cartão são estornos: reduzem a despesa da categoria.
    receita = df[df["tipo"].eq("Receita") & df["_cartao"].eq("")]["valor"].sum()
    gastos = df[df["tipo"].eq("Despesa") | df["_cartao"].ne("")]
    detalhe = (-gastos.groupby("categoria")["_sinal"].sum()).rename("Despesa líquida").reset_index()
    despesa = detalhe["Despesa líquida"].sum()
    return float(receita), float(despesa), detalhe


def fluxo_caixa(lancamentos, cartoes, mes, saldo_inicial=0.):
    df = preparar(lancamentos, cartoes)
    # Compra no cartão não movimenta banco; o pagamento da fatura movimenta.
    banco = df[df["_cartao"].eq("") & df["_data"].notna()].copy()
    inicio = pd.Timestamp(mes + "-01")
    fim = inicio + pd.offsets.MonthBegin(1)
    abertura = float(saldo_inicial + banco.loc[banco["_data"] < inicio, "_sinal"].sum())
    periodo = banco[(banco["_data"] >= inicio) & (banco["_data"] < fim)].copy()
    dias = pd.date_range(inicio, fim, inclusive="left", freq="D")
    diario = periodo.groupby("_data")["_sinal"].sum().reindex(dias, fill_value=0).rename("Movimento").to_frame()
    diario["Saldo"] = abertura + diario["Movimento"].cumsum()
    diario.index.name = "Data"
    return abertura, periodo, diario
