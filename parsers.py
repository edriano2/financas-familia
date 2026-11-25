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
        if len(pdf.pages) > 80:
            raise ValueError("O PDF tem mais de 80 páginas. Divida a fatura em arquivos menores para evitar lentidão.")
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
    if df.empty:
        return df

    regras = []
    if df_regras is not None and not df_regras.empty:
        regras = list(
            zip(
                df_regras["palavra_chave"].astype(str),
                df_regras["categoria"].astype(str),
                df_regras["subcategoria"].astype(str),
            )
        )

    def classificar(row):
        cat_atual = str(row.get("categoria", "") or "").strip()
        sub_atual = str(row.get("subcategoria", "") or "").strip() or "Geral"
        desc_up = str(row["descricao"]).upper()
        for palavra, cat, sub in regras:
            if palavra.strip() and palavra.upper().strip() in desc_up:
                return pd.Series([cat, sub if sub.strip() else "Geral"])
        if cat_atual and cat_atual != "A Classificar":
            return pd.Series([cat_atual, sub_atual])
        if row["tipo"] == "Receita":
            return pd.Series(["Receitas", "Salário / Pró-labore"])
        return pd.Series(["A Classificar", "Geral"])

    df = df.copy()
    df[["categoria", "subcategoria"]] = df.apply(classificar, axis=1)
    return df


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


def parse_csv_extrato(
    file_bytes: bytes,
    nome_conta: str,
    nome_arquivo: str,
    ano_padrao: int,
    titular_padrao: str = "Família / Casa",
) -> pd.DataFrame:
    texto = ""
    for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
        try:
            texto = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = file_bytes.decode("latin-1", errors="ignore")

    linhas = [ln for ln in texto.splitlines() if ln.strip()]
    if not linhas:
        return pd.DataFrame()

    candidatos = [";", ",", "\t", "|"]
    amostra = "\n".join(linhas[:10])
    sep = max(candidatos, key=lambda d: amostra.count(d))
    if amostra.count(sep) == 0:
        sep = ","

    df_raw = pd.read_csv(
        io.StringIO(texto),
        sep=sep,
        dtype=str,
        keep_default_na=False,
        engine="python",
    )
    if df_raw.empty:
        return pd.DataFrame()

    cols_norm = {str(c).strip().lower(): c for c in df_raw.columns}

    def achar_coluna(candidatos_nomes: list[str], excluir: set[str] | None = None) -> str | None:
        excl = excluir or set()
        for cand in candidatos_nomes:
            for k, orig in cols_norm.items():
                if orig in excl:
                    continue
                if k == cand:
                    return orig
        for cand in candidatos_nomes:
            for k, orig in cols_norm.items():
                if orig in excl:
                    continue
                if cand in k:
                    return orig
        return None

    col_data = achar_coluna(["data", "date", "dt", "lancamento", "lançamento", "movimento"])
    col_desc_comp = achar_coluna(["descrição complementar", "descricao complementar", "complemento", "detalhe"])
    col_desc = achar_coluna(
        ["descrição", "descricao", "historico", "histórico", "estabelecimento", "memo", "título", "titulo"],
        excluir={c for c in (col_desc_comp,) if c},
    )
    col_valor = achar_coluna(["valor", "amount", "vlr", "quantia", "preco", "preço"])
    col_tipo = achar_coluna(["tipo", "natureza", "dc", "d/c", "credito", "crédito", "debito", "débito"])
    col_subcat = achar_coluna(["sub-categoria", "subcategoria", "sub categoria", "subcategory"])
    col_cat = achar_coluna(["categoria", "category"], excluir={c for c in (col_subcat,) if c})
    col_inst = achar_coluna(["instituição", "instituicao", "banco", "instituicao financeira", "instituição financeira"])
    col_agencia = achar_coluna(["agência", "agencia", "agency"])
    col_conta_num = achar_coluna(["conta", "account"])
    col_origem = achar_coluna(["origem"])
    col_qtd_parc = achar_coluna(["quantidade de parcelas", "qtd parcelas", "total parcelas"])
    col_num_parc = achar_coluna(["número da parcela", "numero da parcela", "parcela"])

    if col_data is None and len(df_raw.columns) >= 3:
        col_data = df_raw.columns[0]
    if col_desc is None and len(df_raw.columns) >= 3:
        col_desc = df_raw.columns[1] if df_raw.columns[1] != col_data else df_raw.columns[-1]
    if col_valor is None and len(df_raw.columns) >= 3:
        for c in reversed(list(df_raw.columns)):
            if c not in (col_data, col_desc):
                col_valor = c
                break

    if not col_data or not col_desc or not col_valor:
        return pd.DataFrame()

    conta_padrao = (nome_conta or "").strip()
    registros = []
    ocorrencias_hash = {}
    ids_gerados = set()

    for _, r in df_raw.iterrows():
        data_dt = _parse_data_flexivel(r.get(col_data, ""), ano_padrao)
        if data_dt is None:
            continue

        desc = re.sub(r"\s+", " ", str(r.get(col_desc, "") or "")).strip()
        if not desc:
            continue
        if any(p in desc.upper() for p in ["PAGAMENTO EFETUADO", "SALDO ANTERIOR", "SALDO FINAL", "TOTAL DA FATURA"]):
            continue

        if col_qtd_parc and col_num_parc:
            q_parc = str(r.get(col_qtd_parc, "") or "").strip()
            n_parc = str(r.get(col_num_parc, "") or "").strip()
            if q_parc not in ("", "0") and n_parc not in ("", "0"):
                rotulo_parc = f"({n_parc}/{q_parc})"
                if rotulo_parc not in desc:
                    desc = f"{desc} {rotulo_parc}"

        valor_num = _parse_valor_flexivel(r.get(col_valor, ""))
        if valor_num is None or valor_num == 0.0:
            continue

        tipo = "Receita" if valor_num > 0 else "Despesa"
        if col_tipo and valor_num > 0:
            t_txt = str(r.get(col_tipo, "") or "").strip().upper()
            if any(x in t_txt for x in ["DESP", "DEB", "D"]):
                tipo = "Despesa"
            elif any(x in t_txt for x in ["REC", "CRED", "C"]):
                tipo = "Receita"

        inst_txt = re.sub(r"\s+", " ", str(r.get(col_inst, "") or "")).strip() if col_inst else ""
        origem_txt = str(r.get(col_origem, "") or "").strip().lower() if col_origem else ""
        comp_txt = re.sub(r"\s+", " ", str(r.get(col_desc_comp, "") or "")).strip() if col_desc_comp else ""

        agencia_txt = str(r.get(col_agencia, "") or "").strip() if col_agencia else ""
        numero_conta_txt = str(r.get(col_conta_num, "") or "").strip() if col_conta_num else ""
        agencia_txt = agencia_txt[:-2] if agencia_txt.endswith(".0") else agencia_txt
        numero_conta_txt = numero_conta_txt[:-2] if numero_conta_txt.endswith(".0") else numero_conta_txt

        # Preserva a instituição e a identificação da conta/cartão de cada linha.
        # Em arquivos consolidados, não usar a conta padrão para sobrescrever o banco da linha.
        if inst_txt:
            if "cart" in origem_txt and comp_txt:
                conta_linha = f"{inst_txt} - {comp_txt}" if not comp_txt.lower().startswith(inst_txt.lower()) else comp_txt
            else:
                detalhes = []
                if agencia_txt and agencia_txt not in ("0", "-", "nan"):
                    detalhes.append(f"Ag. {agencia_txt}")
                if numero_conta_txt and numero_conta_txt.lower() not in ("nan", "none", "0"):
                    detalhes.append(f"Conta {numero_conta_txt}")
                conta_linha = inst_txt + (" - " + " / ".join(detalhes) if detalhes else "")
        elif "cart" in origem_txt and comp_txt:
            conta_linha = f"{conta_padrao} - {comp_txt}" if conta_padrao else comp_txt
        else:
            detalhes = []
            if agencia_txt and agencia_txt not in ("0", "-", "nan"):
                detalhes.append(f"Ag. {agencia_txt}")
            if numero_conta_txt and numero_conta_txt.lower() not in ("nan", "none", "0"):
                detalhes.append(f"Conta {numero_conta_txt}")
            conta_linha = (conta_padrao or "Conta") + (" - " + " / ".join(detalhes) if detalhes else "")

        cat_csv = str(r.get(col_cat, "") or "").strip() if col_cat else ""
        sub_csv = str(r.get(col_subcat, "") or "").strip() if col_subcat else ""

        valor_abs = abs(float(valor_num))
        data_str = data_dt.strftime("%Y-%m-%d")

        # Mesmo comerciante, data, valor e conta podem ocorrer mais de uma vez.
        # O contador por impressão digital gera IDs únicos e reproduzíveis ao reimportar o mesmo CSV.
        fingerprint = "|".join([
            data_str, desc.upper(), f"{valor_abs:.2f}", conta_linha,
            inst_txt, agencia_txt, numero_conta_txt, origem_txt, comp_txt,
        ])
        ocorrencias_hash[fingerprint] = ocorrencias_hash.get(fingerprint, 0) + 1
        legado_conta = conta_linha
        if inst_txt and "cart" not in origem_txt:
            # Mantém o identificador histórico para não duplicar registros já importados
            # antes da melhoria que passou a exibir agência/conta no nome da conta.
            legado_conta = inst_txt
        if ocorrencias_hash[fingerprint] == 1:
            id_unico = gerar_hash_transacao(data_str, desc, valor_abs, legado_conta)
        else:
            id_unico = gerar_hash_transacao(
                data_str, desc, valor_abs, legado_conta,
                fitid=f"csv:{fingerprint}:{ocorrencias_hash[fingerprint]}",
            )
        if id_unico in ids_gerados:
            id_unico = gerar_hash_transacao(
                data_str, desc, valor_abs, legado_conta,
                fitid=f"csv-colisao:{fingerprint}:{ocorrencias_hash[fingerprint]}",
            )
            sufixo = 2
            while id_unico in ids_gerados:
                id_unico = gerar_hash_transacao(
                    data_str, desc, valor_abs, legado_conta,
                    fitid=f"csv-colisao:{fingerprint}:{ocorrencias_hash[fingerprint]}:{sufixo}",
                )
                sufixo += 1
        ids_gerados.add(id_unico)

        registros.append({
            "id_transacao": id_unico,
            "data": data_str,
            "mes_ref": data_dt.strftime("%Y-%m"),
            "conta": conta_linha,
            "titular": titular_padrao,
            "descricao": desc,
            "valor": round(valor_abs, 2),
            "tipo": tipo,
            "categoria": cat_csv if cat_csv else "A Classificar",
            "subcategoria": sub_csv if sub_csv else "Geral",
            "arquivo_origem": nome_arquivo,
        })

    return pd.DataFrame(registros)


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
    if eh_resgate_investimento(row):
        return "Resgate Aplicação"
    if eh_transferencia_movimentacao(row):
        return "Transferência / Aplicação"
    return "Operacional"
