import io
import re
import hashlib
from datetime import datetime
import pandas as pd
import pdfplumber
from ofxparse import OfxParser


def gerar_hash_transacao(data_str: str, descricao: str, valor: float, conta: str, fitid: str = "") -> str:
    if fitid and str(fitid).strip():
        base = f"{conta}_{fitid.strip()}"
    else:
        base = f"{conta}_{data_str}_{descricao.strip().upper()}_{valor:.2f}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def _normalizar_ofx(file_bytes: bytes) -> io.BytesIO:
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            texto = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = file_bytes.decode("latin-1", errors="ignore")

    idx = texto.find("<OFX>")
    if idx != -1:
        texto = texto[idx:]
    return io.BytesIO(texto.encode("utf-8"))


def parse_ofx(file_bytes: bytes, nome_conta: str, nome_arquivo: str, titular_padrao: str = "Família / Casa") -> pd.DataFrame:
    buffer = _normalizar_ofx(file_bytes)
    ofx = OfxParser.parse(buffer)
    registros = []

    for account in ofx.accounts:
        for tx in account.statement.transactions:
            valor_raw = float(tx.amount)
            data_dt = tx.date
            data_str = data_dt.strftime("%Y-%m-%d")
            mes_ref = data_dt.strftime("%Y-%m")
            desc = (tx.memo or tx.payee or "Lançamento OFX").strip()
            tipo = "Receita" if valor_raw > 0 else "Despesa"
            valor_abs = abs(valor_raw)

            registros.append({
                "id_transacao": gerar_hash_transacao(data_str, desc, valor_abs, nome_conta, getattr(tx, "id", "")),
                "data": data_str,
                "mes_ref": mes_ref,
                "conta": nome_conta,
                "titular": titular_padrao,
                "descricao": desc,
                "valor": round(valor_abs, 2),
                "tipo": tipo,
                "categoria": "A Classificar",
                "subcategoria": "Geral",
                "arquivo_origem": nome_arquivo,
            })

    return pd.DataFrame(registros)


def parse_pdf_fatura(
    file_bytes: bytes,
    nome_conta: str,
    nome_arquivo: str,
    ano_padrao: int,
    titular_padrao: str = "Família / Casa",
) -> pd.DataFrame:
    padrao_linha = re.compile(
        r"(\d{2}/\d{2}(?:/\d{2,4})?)\s+(.+?)\s+(-?\s*(?:R\$\s*)?\d{1,3}(?:\.\d{3})*,\d{2})$"
    )
    registros = []

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            texto = page.extract_text() or ""
            for linha in texto.splitlines():
                linha = linha.strip()
                match = padrao_linha.search(linha)
                if not match:
                    continue

                data_txt, desc, valor_txt = match.groups()
                desc = desc.strip()

                if any(p in desc.upper() for p in ["PAGAMENTO EFETUADO", "SALDO ANTERIOR", "TOTAL DA FATURA"]):
                    continue

                partes_data = data_txt.split("/")
                dia, mes = int(partes_data[0]), int(partes_data[1])
                ano = int(partes_data[2]) if len(partes_data) == 3 else ano_padrao
                if ano < 100:
                    ano += 2000

                try:
                    data_dt = datetime(ano, mes, dia)
                except ValueError:
                    continue

                valor_limpo = (
                    valor_txt.replace("R$", "")
                    .replace(" ", "")
                    .replace(".", "")
                    .replace(",", ".")
                )
                valor_num = float(valor_limpo)

                tipo = "Receita" if valor_num < 0 else "Despesa"
                valor_abs = abs(valor_num)
                data_str = data_dt.strftime("%Y-%m-%d")

                registros.append({
                    "id_transacao": gerar_hash_transacao(data_str, desc, valor_abs, nome_conta),
                    "data": data_str,
                    "mes_ref": data_dt.strftime("%Y-%m"),
                    "conta": nome_conta,
                    "titular": titular_padrao,
                    "descricao": desc,
                    "valor": round(valor_abs, 2),
                    "tipo": tipo,
                    "categoria": "A Classificar",
                    "subcategoria": "Geral",
                    "arquivo_origem": nome_arquivo,
                })

    return pd.DataFrame(registros)


def aplicar_regras_classificacao(df: pd.DataFrame, df_regras: pd.DataFrame) -> pd.DataFrame:
    if df.empty or df_regras.empty:
        return df

    regras = list(
        zip(
            df_regras["palavra_chave"].astype(str),
            df_regras["categoria"].astype(str),
            df_regras["subcategoria"].astype(str),
        )
    )

    def classificar(row):
        if row["tipo"] == "Receita":
            return pd.Series(["Receitas", "Salário / Pró-labore"])
        desc_up = str(row["descricao"]).upper()
        for palavra, cat, sub in regras:
            if palavra.strip() and palavra.upper().strip() in desc_up:
                return pd.Series([cat, sub if sub.strip() else "Geral"])
        return pd.Series(["A Classificar", "Geral"])

    df = df.copy()
    df[["categoria", "subcategoria"]] = df.apply(classificar, axis=1)
    return df
