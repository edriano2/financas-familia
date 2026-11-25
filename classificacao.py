"""Classificação explicável e rateios que preservam a transação financeira."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import pandas as pd
from financeiro import normalizar

REGRA_COLUNAS = ["palavra_chave", "categoria", "subcategoria", "modo", "prioridade", "conta", "tipo", "ativo", "categoria_origem", "subcategoria_origem"]
RATEIO_COLUNAS = ["id_transacao", "categoria", "subcategoria", "valor"]
MODOS = ["Contém", "Começa com", "Exato", "Todas as palavras"]


def centavos(valor):
    try:
        from ptbr import numero_ptbr
        d = Decimal(str(numero_ptbr(valor))) if isinstance(valor, str) else Decimal(str(valor))
        if not d.is_finite():
            raise ValueError("Informe valores numéricos válidos.")
        return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError):
        raise ValueError("Informe valores numéricos válidos.")


def resolver_regra(row, regras):
    if str(row.get("categoria", "")).strip() == "Pagamento de fatura":
        return None, "Pagamento de fatura preservado"
    if str(row.get("classificacao_manual", "")).casefold() == "sim":
        return None, "Manual preservada"
    descricao = normalizar(row.get("descricao", ""))
    compacto = descricao.replace(" ", "")
    candidatas = []
    for _, regra in regras.fillna("").iterrows():
        if normalizar(regra.get("ativo", "Sim")) in ("nao", "false", "0"):
            continue
        if regra.get("conta") and normalizar(regra["conta"]) not in normalizar(row.get("conta", "")):
            continue
        if regra.get("tipo") and normalizar(regra["tipo"]) != normalizar(row.get("tipo", "")):
            continue
        if regra.get("categoria_origem") and normalizar(regra["categoria_origem"]) != normalizar(row.get("categoria", "")):
            continue
        if regra.get("subcategoria_origem") and normalizar(regra["subcategoria_origem"]) != normalizar(row.get("subcategoria", "")):
            continue
        palavra = normalizar(regra.get("palavra_chave", ""))
        if not palavra:
            continue
        modo = regra.get("modo") or "Contém"
        chave = palavra.replace(" ", "")
        acerto = {"Exato": compacto == chave, "Começa com": compacto.startswith(chave),
                  "Contém": chave in compacto, "Todas as palavras": all(p in descricao.split() for p in palavra.split())}.get(modo, False)
        if not acerto or not str(regra.get("categoria", "")).strip():
            continue
        try:
            prioridade = int(float(regra.get("prioridade") or 100))
        except ValueError:
            prioridade = 100
        escopo = sum(bool(regra.get(c)) for c in ["conta", "tipo", "categoria_origem", "subcategoria_origem"])
        score = (prioridade, -escopo, -{"Exato": 4, "Começa com": 3, "Todas as palavras": 2, "Contém": 1}.get(modo, 0), -len(chave))
        candidatas.append((score, regra))
    if not candidatas:
        return None, "Sem regra"
    candidatas.sort(key=lambda x: x[0])
    melhores = [r for score, r in candidatas if score == candidatas[0][0]]
    destinos = {(r["categoria"], r.get("subcategoria") or "Geral") for r in melhores}
    if len(destinos) > 1:
        return None, "Conflito de regras"
    return melhores[0], "Regra encontrada"


def classificar_dataframe(df, regras):
    resultado = df.copy()
    if resultado.empty:
        return resultado
    for c in ["categoria", "subcategoria", "regra_aplicada", "regra_status"]:
        if c not in resultado:
            resultado[c] = "A Classificar" if c == "categoria" else ("Geral" if c == "subcategoria" else "")
    regras = regras if regras is not None else pd.DataFrame(columns=REGRA_COLUNAS)
    for i, row in resultado.iterrows():
        regra, status = resolver_regra(row, regras)
        resultado.at[i, "regra_status"] = status
        if regra is not None:
            resultado.at[i, "categoria"] = regra["categoria"]
            resultado.at[i, "subcategoria"] = regra.get("subcategoria") or "Geral"
            resultado.at[i, "regra_aplicada"] = str(regra["palavra_chave"])
        elif status == "Sem regra" and str(row.get("categoria", "")) in ("", "A Classificar"):
            cartao = "master" in normalizar(row.get("conta", "")) or row.get("origem_importacao") == "PDF Itaú"
            if row.get("tipo") == "Receita" and not cartao:
                resultado.at[i, "categoria"] = "Receitas"
                resultado.at[i, "subcategoria"] = "Geral"
    return resultado.fillna("")


def validar_rateio(transacao, partes, mapa_categorias):
    partes = partes.copy()
    if len(partes) < 2:
        raise ValueError("Informe pelo menos duas partes para dividir o lançamento.")
    if transacao.get("categoria") == "Pagamento de fatura":
        raise ValueError("Divida as compras do cartão; o pagamento da fatura deve permanecer único.")
    valores = []
    for _, r in partes.iterrows():
        cat, sub = str(r.get("categoria", "")).strip(), str(r.get("subcategoria", "")).strip()
        if cat not in mapa_categorias or sub not in mapa_categorias[cat]:
            raise ValueError(f"Categoria/subcategoria inválida: {cat} / {sub}.")
        if cat == "Pagamento de fatura":
            raise ValueError("Pagamento de fatura não pode ser uma categoria de rateio.")
        valor = centavos(r.get("valor"))
        if valor <= 0:
            raise ValueError("Todas as partes devem ter valor maior que zero.")
        valores.append(valor)
    diferenca = centavos(transacao["valor"]) - sum(valores)
    if diferenca:
        from ptbr import moeda_br
        raise ValueError(f"A soma das partes deve ser igual ao lançamento. Diferença: {moeda_br(diferenca/100)}.")
    partes["valor"] = [v/100 for v in valores]
    partes["id_transacao"] = str(transacao["id_transacao"])
    return partes[RATEIO_COLUNAS]


def aplicar_rateios(lancamentos, rateios):
    if rateios is None or rateios.empty or lancamentos.empty:
        return lancamentos.copy()
    rows = []
    for _, transacao in lancamentos.iterrows():
        partes = rateios[rateios["id_transacao"].astype(str).eq(str(transacao["id_transacao"]))]
        if partes.empty:
            rows.append(transacao.to_dict())
            continue
        if sum(centavos(v) for v in partes["valor"]) != centavos(transacao["valor"]):
            # Um rateio desatualizado jamais altera o total financeiro.
            raise ValueError(f"O rateio de {transacao['descricao']} não confere com o valor original. Corrija-o no extrato.")
        for j, (_, parte) in enumerate(partes.iterrows()):
            r = transacao.to_dict()
            r.update(categoria=parte["categoria"], subcategoria=parte["subcategoria"], valor=float(parte["valor"]),
                     id_transacao_pai=str(transacao["id_transacao"]), id_transacao=f"{transacao['id_transacao']}:parte:{j}")
            rows.append(r)
    return pd.DataFrame(rows)
