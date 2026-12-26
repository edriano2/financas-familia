import io
import re
import hashlib
from datetime import datetime
import pandas as pd


def gerar_hash_transacao(data_str: str, descricao: str, valor: float, conta: str, fitid: str = "") -> str:
    if fitid and str(fitid).strip():
        base = f"{conta}_{fitid.strip()}"
    else:
        base = f"{conta}_{data_str}_{descricao.strip().upper()}_{valor:.2f}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]




def _identidade_conta_ofx(account):
    numero = str(getattr(account, "account_id", ""))
    if str(getattr(account, "routing_number", "")).zfill(4) == "0341" and len(numero) >= 9:
        return numero[:4] + ":" + str(int(numero[4:-1] or "0"))
    return numero


def eh_pagamento_fatura_itau(descricao):
    from financeiro import normalizar
    texto = normalizar(descricao)
    return any(texto == p or texto.startswith(p + " ") for p in (
        "fatura paga personnalite", "fatura paga personalite", "fatura person mc black", "pers black 3619 7399"))






def aplicar_regras_classificacao(df: pd.DataFrame, df_regras: pd.DataFrame) -> pd.DataFrame:
    from classificacao import classificar_dataframe
    return classificar_dataframe(df, df_regras)


def _parse_data_flexivel(data_txt: str, ano_padrao: int) -> datetime | None:
    s = str(data_txt or "").strip()
    if not s:
        return None
    s = s.split(" ")[0].split("T")[0].strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    if len(s) == 5 and ("/" in s or "-" in s):
        sep = "/" if "/" in s else "-"
        partes = s.split(sep)
        try:
            dia, mes = int(partes[0]), int(partes[1])
            return datetime(ano_padrao, mes, dia)
        except ValueError:
            return None
    return None


def _parse_valor_flexivel(val_raw) -> float | None:
    if val_raw is None:
        return None
    if isinstance(val_raw, (int, float)):
        if pd.isna(val_raw):
            return None
        return float(val_raw)
    s = str(val_raw).strip()
    if not s:
        return None
    negativo = False
    if s.startswith("(") and s.endswith(")"):
        negativo = True
        s = s[1:-1].strip()
    s = s.replace("R$", "").replace("\xa0", "").replace(" ", "")
    s_up = s.upper()
    if s_up.endswith("D") or s_up.endswith("DB") or s_up.endswith("DEB"):
        negativo = True
        s = re.sub(r"(?:DEB|DB|D)$", "", s, flags=re.IGNORECASE).strip()
    elif s_up.endswith("C") or s_up.endswith("CR") or s_up.endswith("CRED"):
        s = re.sub(r"(?:CRED|CR|C)$", "", s, flags=re.IGNORECASE).strip()
    if re.match(r"^-+", s):
        negativo = True
        s = re.sub(r"^-+", "", s).strip()
    elif s.startswith("+"):
        s = re.sub(r"^[+]+", "", s).strip()
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        num = float(s)
    except ValueError:
        return None
    return -abs(num) if negativo else num




def eh_resgate_investimento(row) -> bool:
    desc = str(row.get("descricao", "") or "").upper()
    cat = str(row.get("categoria", "") or "").upper()
    sub = str(row.get("subcategoria", "") or "").upper()
    if "RENDIMENTO" in desc or "JUROS" in sub:
        return False
    return (
        "RESGATE" in desc
        or "COFRINHO" in desc
        or "RESGATE" in sub
        or ("INVESTIMENTOS" in cat and ("RESGATE" in desc or "COFRINHO" in desc))
    )


def eh_transferencia_movimentacao(row) -> bool:
    desc = str(row.get("descricao", "") or "").upper()
    cat = str(row.get("categoria", "") or "").upper()
    sub = str(row.get("subcategoria", "") or "").upper()
    if "RENDIMENTO" in desc or "JUROS" in sub:
        return False
    return (
        "TRANSFER" in sub
        or "TRANSFER" in cat
        or "COR OPERACOES B3" in desc
        or "CORRETORA" in desc
    )


def classificar_natureza_fluxo(row) -> str:
    if str(row.get("categoria", "")).strip().casefold() == "pagamento de fatura":
        return "Pagamento de fatura"
    if eh_resgate_investimento(row):
        return "Resgate Aplicação"
    if eh_transferencia_movimentacao(row):
        return "Transferência / Aplicação"
    return "Operacional"
