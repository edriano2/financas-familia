"""Formatação de interface em português; datas internas continuam ordenáveis."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
import pandas as pd

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def numero_br(valor, casas=2):
    return f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def moeda_br(valor, ocultar=False):
    return "••••" if ocultar else "R$ " + numero_br(valor)


def percentual_br(valor):
    return numero_br(valor, 1) + "%"


def numero_ptbr(texto):
    if isinstance(texto, (int, float, Decimal)):
        valor = Decimal(str(texto))
    else:
        s = str(texto).replace("R$", "").replace("\u00a0", "").strip()
        if not re.fullmatch(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?", s):
            raise ValueError("Informe o valor no padrão brasileiro, por exemplo 1.234,56.")
        try:
            valor = Decimal(s.replace(".", "").replace(",", "."))
        except InvalidOperation:
            raise ValueError("Informe um valor válido.")
    if not valor.is_finite():
        raise ValueError("Informe um valor válido.")
    return float(valor)


def data_iso(valor):
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%Y-%m-%d")
    s = str(valor).strip()[:10]
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, formato).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def data_br(valor):
    s = data_iso(valor)
    return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%Y") if s else "—"


def mes_iso(valor):
    s = str(valor).strip()
    if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s):
        return s
    if re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", s):
        return s[3:] + "-" + s[:2]
    raise ValueError("Informe o mês no formato MM/AAAA.")


def mes_br(valor, extenso=False):
    try:
        s = mes_iso(valor)
        return f"{MESES[int(s[5:])-1]} de {s[:4]}" if extenso else s[5:] + "/" + s[:4]
    except ValueError:
        return str(valor)


def entrada_moeda(rotulo, value=None, min_value=None, max_value=None, key=None, **kwargs):
    import streamlit as st
    inicial = value if value is not None else (min_value if min_value is not None else 0.)
    texto = st.text_input(rotulo, value=numero_br(inicial), key=key, help="Padrão brasileiro: 1.234,56", disabled=kwargs.get("disabled", False))
    try:
        valor = numero_ptbr(texto)
        if min_value is not None and valor < min_value:
            raise ValueError(f"O valor mínimo é {moeda_br(min_value)}.")
        if max_value is not None and valor > max_value:
            raise ValueError(f"O valor máximo é {moeda_br(max_value)}.")
        return valor
    except ValueError as erro:
        st.error(str(erro))
        return None


def tabela_br(df, dinheiro=(), datas=(), meses=(), percentuais=()):
    resultado = df.copy()
    for coluna in dinheiro:
        if coluna in resultado:
            resultado[coluna] = resultado[coluna].map(moeda_br)
    for coluna in datas:
        if coluna in resultado:
            resultado[coluna] = resultado[coluna].map(data_br)
    for coluna in meses:
        if coluna in resultado:
            resultado[coluna] = resultado[coluna].map(mes_br)
    for coluna in percentuais:
        if coluna in resultado:
            resultado[coluna] = resultado[coluna].map(percentual_br)
    return resultado
