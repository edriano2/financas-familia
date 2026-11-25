import hashlib
import io
import time
from datetime import datetime
import pandas as pd
from ptbr import data_iso, mes_iso
from financeiro import ajustar_competencias
import gspread
from gspread.exceptions import APIError
import streamlit as st
from conciliacao import EXTRAS, FATURA_COLUNAS
from classificacao import REGRA_COLUNAS, RATEIO_COLUNAS
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

MESES_PT = {
    "01": "01 - Janeiro", "02": "02 - Fevereiro", "03": "03 - Março",
    "04": "04 - Abril", "05": "05 - Maio", "06": "06 - Junho",
    "07": "07 - Julho", "08": "08 - Agosto", "09": "09 - Setembro",
    "10": "10 - Outubro", "11": "11 - Novembro", "12": "12 - Dezembro",
}

ABAS_PADRAO = {
    "Lancamentos": [
        "id_transacao", "data", "mes_ref", "conta", "titular", "descricao",
        "valor", "tipo", "categoria", "subcategoria", "arquivo_origem", "cartao_fatura", "mes_fatura", *EXTRAS
    ],
    "Faturas": FATURA_COLUNAS,
    "Rateios": RATEIO_COLUNAS,
    "Grupos_Gastos": ["categoria", "grupo"],
    "Categorias": ["categoria", "subcategoria", "tipo"],
    "Membros": ["titular", "perfil"],
    "Regras_De_Para": REGRA_COLUNAS,
    "Orcamento": ["categoria", "subcategoria", "limite_mensal"],
    "Cartoes": ["cartao", "instituicao", "titular", "limite_total", "dia_fechamento", "dia_vencimento", "aliases"],
    "Usuarios": ["usuario", "nome_exibicao", "senha_hash", "perfil", "ativo"],
}

CATEGORIAS_INICIAIS = [
    ["Alimentação", "Supermercado", "Despesa"],
    ["Alimentação", "Restaurante / Delivery", "Despesa"],
    ["Alimentação", "Padaria / Açougue", "Despesa"],
    ["Moradia", "Energia / Água / Gás", "Despesa"],
    ["Moradia", "Internet / Telefone", "Despesa"],
    ["Moradia", "Aluguel / Condomínio / IPTU", "Despesa"],
    ["Moradia", "Manutenção Casa", "Despesa"],
    ["Transporte", "Combustível", "Despesa"],
    ["Transporte", "App / Pedágio / Estacionamento", "Despesa"],
    ["Transporte", "Manutenção / Seguro / IPVA", "Despesa"],
    ["Saúde", "Farmácia", "Despesa"],
    ["Saúde", "Consultas / Exames / Plano", "Despesa"],
    ["Lazer", "Viagens / Passeios", "Despesa"],
    ["Lazer", "Cinema / Eventos", "Despesa"],
    ["Assinaturas", "Streaming / Apps", "Despesa"],
    ["Educação", "Escola / Cursos / Livros", "Despesa"],
    ["Outros", "Diversos", "Despesa"],
    ["Receitas", "Salário / Pró-labore", "Receita"],
    ["Receitas", "Rendimentos / Reembolsos", "Receita"],
]

MEMBROS_INICIAIS = [
    ["Família / Casa", "Despesas Compartilhadas"],
    ["Edriano", "Responsável"],
    ["Luciane", "Responsável"],
    ["Dependentes", "Filhos / Outros"],
]

REGRAS_INICIAIS = [
    ["SUPERMERCADO", "Alimentação", "Supermercado"],
    ["ATACADAO", "Alimentação", "Supermercado"],
    ["IFOOD", "Alimentação", "Restaurante / Delivery"],
    ["POSTO", "Transporte", "Combustível"],
    ["UBER", "Transporte", "App / Pedágio / Estacionamento"],
    ["NETFLIX", "Assinaturas", "Streaming / Apps"],
    ["SPOTIFY", "Assinaturas", "Streaming / Apps"],
    ["ENERGIA", "Moradia", "Energia / Água / Gás"],
    ["CPFL", "Moradia", "Energia / Água / Gás"],
    ["AGUA", "Moradia", "Energia / Água / Gás"],
    ["FARMACIA", "Saúde", "Farmácia"],
    ["DROGARIA", "Saúde", "Farmácia"],
]

ORCAMENTO_INICIAL = [
    ["Alimentação", "Geral", 2500.00],
    ["Moradia", "Geral", 3000.00],
    ["Transporte", "Geral", 1200.00],
    ["Saúde", "Geral", 800.00],
    ["Lazer", "Geral", 1000.00],
    ["Assinaturas", "Geral", 300.00],
    ["Educação", "Geral", 800.00],
    ["Outros", "Geral", 1000.00],
]

CARTOES_INICIAIS = [
    ["Itaú Personalité", "Itaú", "Família / Casa", 123116.00, 4, 11],
]


def _executar_com_retry(fn, tentativas: int = 4, espera_inicial: float = 1.5):
    for tentativa in range(tentativas):
        try:
            return fn()
        except APIError as err:
            status = getattr(getattr(err, "response", None), "status_code", None)
            msg = str(err)
            if status in (429, 500, 502, 503, 504) or "429" in msg or "Quota" in msg:
                if tentativa < tentativas - 1:
                    time.sleep(espera_inicial * (2 ** tentativa))
                    continue
            raise


def gerar_hash_senha(senha: str) -> str:
    base = f"financas_familia_auth_v1:{str(senha).strip()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def inferir_instituicao_por_nome(nome: str) -> str:
    from bancos import instituicao
    reconhecida = instituicao(nome)
    if reconhecida != "Outro":
        return reconhecida
    txt = str(nome).lower().strip()
    if "itaú" in txt or "itau" in txt or "personalit" in txt:
        return "Itaú"
    if "nubank" in txt or txt.startswith("nu ") or txt == "nu":
        return "Nubank"
    if "bradesco" in txt:
        return "Bradesco"
    if "banco do brasil" in txt or txt.startswith("bb ") or "ourocard" in txt:
        return "Banco do Brasil"
    if "santander" in txt:
        return "Santander"
    if "caixa" in txt or "cef" in txt:
        return "Caixa"
    if "inter" in txt:
        return "Inter"
    if "c6" in txt:
        return "C6 Bank"
    if "btg" in txt:
        return "BTG Pactual"
    if "xp" in txt:
        return "XP"
    if "sicredi" in txt:
        return "Sicredi"
    if "sicoob" in txt:
        return "Sicoob"
    if "picpay" in txt:
        return "PicPay"
    if "mercado pago" in txt or "mercadopago" in txt:
        return "Mercado Pago"
    return "Outro"


def _usuarios_iniciais() -> list[list[str]]:
    return [
        ["edriano", "Edriano", gerar_hash_senha("2208"), "Administrador", "Sim"],
    ]


def _limpar_numero(serie: pd.Series) -> pd.Series:
    def conv(v):
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).strip().replace("R$", "").replace(" ", "")
        if not s:
            return 0.0
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return 0.0
    return serie.apply(conv)


def _rows_to_dataframe(rows: list[list], expected_cols: list[str]) -> pd.DataFrame:
    if not rows or len(rows) < 2:
        return pd.DataFrame(columns=expected_cols)

    raw_header = [str(c).strip() for c in rows[0]]
    while raw_header and raw_header[-1] == "":
        raw_header.pop()
    if not raw_header:
        return pd.DataFrame(columns=expected_cols)

    n_cols = len(raw_header)
    normalized_rows = []
    for r in rows[1:]:
        row_vals = list(r[:n_cols])
        if len(row_vals) < n_cols:
            row_vals.extend([""] * (n_cols - len(row_vals)))
        if any(str(v).strip() != "" for v in row_vals):
            normalized_rows.append(row_vals)

    if not normalized_rows:
        return pd.DataFrame(columns=expected_cols)

    seen: dict[str, int] = {}
    clean_header = []
    for idx_h, h in enumerate(raw_header):
        col_name = h if h else f"_col_{idx_h}"
        if col_name in seen:
            seen[col_name] += 1
            col_name = f"{col_name}_{seen[col_name]}"
        else:
            seen[col_name] = 0
        clean_header.append(col_name)

    return pd.DataFrame(normalized_rows, columns=clean_header)


@st.cache_resource
def get_google_clients():
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    gc = gspread.authorize(creds)
    drive_service = build("drive", "v3", credentials=creds)
    return gc, drive_service


def _abrir_planilha():
    gc, _ = get_google_clients()
    return _executar_com_retry(lambda: gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"]))


def _get_or_create_folder(drive_service, folder_name: str, parent_id: str) -> str:
    query = (
        f"name = '{folder_name}' and '{parent_id}' in parents "
        "and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    results = drive_service.files().list(
        q=query,
        fields="files(id, name)",
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    files = results.get("files", [])
    if files:
        return files[0]["id"]

    metadata = {
        "name": folder_name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    folder = drive_service.files().create(
        body=metadata,
        fields="id",
        supportsAllDrives=True,
    ).execute()
    return folder["id"]


def upload_arquivo_drive(file_bytes: bytes, filename: str, mime_type: str, mes_ref: str) -> tuple[str, str]:
    try:
        _, drive_service = get_google_clients()
        root_folder_id = st.secrets["app_config"]["drive_folder_id"]

        if "-" in str(mes_ref):
            ano, mes = str(mes_ref)[:7].split("-")
        else:
            ano, mes = datetime.now().strftime("%Y-%m").split("-")

        pasta_ano_id = _get_or_create_folder(drive_service, ano, root_folder_id)
        pasta_mes_id = _get_or_create_folder(drive_service, MESES_PT.get(mes, mes), pasta_ano_id)

        media = MediaIoBaseUpload(io.BytesIO(file_bytes), mimetype=mime_type, resumable=True)
        file_metadata = {"name": filename, "parents": [pasta_mes_id]}
        uploaded = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id, webViewLink",
            supportsAllDrives=True,
        ).execute()
        return uploaded.get("webViewLink", ""), ""
    except HttpError as err:
        if "storageQuotaExceeded" in str(err):
            return "", (
                "Aviso: Contas de serviço gratuitas do Google não possuem cota própria para upload em pastas "
                "pessoais do Drive (apenas em Drives Compartilhados). Os lançamentos serão gravados na planilha."
            )
        return "", f"Aviso ao enviar arquivo para o Drive: {err}"


def _garantir_usuario_edriano(ws, valores_atuais: list[list]):
    usuarios_existentes = {
        str(r[0]).strip().lower()
        for r in valores_atuais[1:]
        if r and len(r) > 0 and str(r[0]).strip()
    }
    linha_edriano = ["edriano", "Edriano", gerar_hash_senha("2208"), "Administrador", "Sim"]

    if "admin" in usuarios_existentes:
        linhas_limpas = [ABAS_PADRAO["Usuarios"]]
        if "edriano" not in usuarios_existentes:
            linhas_limpas.append(linha_edriano)
        for r in valores_atuais[1:]:
            if not r or not str(r[0]).strip():
                continue
            usr_id = str(r[0]).strip().lower()
            if usr_id == "admin":
                continue
            row_vals = list(r[:5])
            if len(row_vals) < 5:
                row_vals.extend([""] * (5 - len(row_vals)))
            linhas_limpas.append(row_vals)
        _executar_com_retry(lambda: ws.clear())
        _executar_com_retry(lambda: ws.update(values=linhas_limpas, range_name="A1", value_input_option="RAW"))
    elif "edriano" not in usuarios_existentes:
        _executar_com_retry(lambda: ws.append_row(linha_edriano, value_input_option="RAW"))


def _migrar_aba_com_valores(sheet, nome_aba: str, valores: list[list]):
    colunas_esperadas = ABAS_PADRAO[nome_aba]
    if not valores:
        ws = _executar_com_retry(lambda: sheet.worksheet(nome_aba))
        _executar_com_retry(lambda: ws.append_row(colunas_esperadas, value_input_option="RAW"))
        if nome_aba == "Usuarios":
            _executar_com_retry(lambda: ws.append_rows(_usuarios_iniciais(), value_input_option="RAW"))
        return

    header = [str(c).strip() for c in valores[0]]
    while header and header[-1] == "":
        header.pop()

    if header == colunas_esperadas:
        if nome_aba == "Usuarios":
            ws = _executar_com_retry(lambda: sheet.worksheet(nome_aba))
            if len(valores) == 1:
                _executar_com_retry(lambda: ws.append_rows(_usuarios_iniciais(), value_input_option="RAW"))
            else:
                _garantir_usuario_edriano(ws, valores)
        return

    df_antigo = _rows_to_dataframe(valores, colunas_esperadas)
    if "grupo" in df_antigo.columns and "categoria" not in df_antigo.columns:
        df_antigo.rename(columns={"grupo": "categoria"}, inplace=True)

    for col in colunas_esperadas:
        if col not in df_antigo.columns:
            if col == "subcategoria":
                df_antigo[col] = "Geral"
            elif col == "titular":
                df_antigo[col] = "Família / Casa"
            elif col == "instituicao":
                if "cartao" in df_antigo.columns:
                    df_antigo[col] = df_antigo["cartao"].apply(inferir_instituicao_por_nome)
                else:
                    df_antigo[col] = "Outro"
            elif col == "dia_fechamento":
                df_antigo[col] = 4
            elif col == "dia_vencimento":
                df_antigo[col] = 11
            elif col == "limite_total":
                df_antigo[col] = 0.0
            elif col == "ativo":
                df_antigo[col] = "Sim"
            elif col == "perfil":
                df_antigo[col] = "Visualizador"
            else:
                df_antigo[col] = ""

    df_antigo = df_antigo[colunas_esperadas]
    ws = _executar_com_retry(lambda: sheet.worksheet(nome_aba))
    linhas = [colunas_esperadas] + df_antigo.astype(str).values.tolist()
    _substituir_tabela(ws, linhas)
    if nome_aba == "Usuarios":
        _garantir_usuario_edriano(ws, linhas)


@st.cache_resource
def inicializar_planilha_uma_vez() -> bool:
    sheet = _abrir_planilha()
    abas_existentes = [ws.title for ws in _executar_com_retry(lambda: sheet.worksheets())]
    abas_para_verificar = []

    for nome_aba, colunas in ABAS_PADRAO.items():
        if nome_aba not in abas_existentes:
            ws = _executar_com_retry(
                lambda n=nome_aba, c=colunas: sheet.add_worksheet(title=n, rows=2000, cols=len(c))
            )
            _executar_com_retry(lambda w=ws, c=colunas: w.append_row(c, value_input_option="RAW"))
            if nome_aba == "Categorias":
                _executar_com_retry(lambda w=ws: w.append_rows(CATEGORIAS_INICIAIS, value_input_option="RAW"))
            elif nome_aba == "Membros":
                _executar_com_retry(lambda w=ws: w.append_rows(MEMBROS_INICIAIS, value_input_option="RAW"))
            elif nome_aba == "Regras_De_Para":
                _executar_com_retry(lambda w=ws: w.append_rows(REGRAS_INICIAIS, value_input_option="RAW"))
            elif nome_aba == "Orcamento":
                _executar_com_retry(lambda w=ws: w.append_rows(ORCAMENTO_INICIAL, value_input_option="RAW"))
            elif nome_aba == "Cartoes":
                _executar_com_retry(lambda w=ws: w.append_rows(CARTOES_INICIAIS, value_input_option="RAW"))
            elif nome_aba == "Usuarios":
                _executar_com_retry(lambda w=ws: w.append_rows(_usuarios_iniciais(), value_input_option="RAW"))
        else:
            abas_para_verificar.append(nome_aba)

    if abas_para_verificar:
        ranges = [f"'{aba}'!A:Z" for aba in abas_para_verificar]
        batch_resp = _executar_com_retry(lambda: sheet.values_batch_get(ranges))
        value_ranges = batch_resp.get("valueRanges", [])
        for idx_a, nome_aba in enumerate(abas_para_verificar):
            valores = value_ranges[idx_a].get("values", []) if idx_a < len(value_ranges) else []
            _migrar_aba_com_valores(sheet, nome_aba, valores)

    return True


@st.cache_data(ttl=120, show_spinner=False)
def _ler_todas_abas_batch() -> tuple[dict[str, pd.DataFrame], str]:
    inicializar_planilha_uma_vez()
    sheet = _abrir_planilha()
    nomes_abas = list(ABAS_PADRAO.keys())
    ranges = [f"'{aba}'!A:Z" for aba in nomes_abas]

    batch_resp = _executar_com_retry(lambda: sheet.values_batch_get(ranges))
    value_ranges = batch_resp.get("valueRanges", [])

    dfs: dict[str, pd.DataFrame] = {}
    for idx_a, nome_aba in enumerate(nomes_abas):
        valores = value_ranges[idx_a].get("values", []) if idx_a < len(value_ranges) else []
        dfs[nome_aba] = _rows_to_dataframe(valores, ABAS_PADRAO[nome_aba])

    hora_sync = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    return dfs, hora_sync


def carregar_usuarios() -> pd.DataFrame:
    dfs, _ = _ler_todas_abas_batch()
    df_u = dfs["Usuarios"].copy()
    if df_u.empty:
        df_u = pd.DataFrame(_usuarios_iniciais(), columns=ABAS_PADRAO["Usuarios"])
    else:
        for col in ABAS_PADRAO["Usuarios"]:
            if col not in df_u.columns:
                df_u[col] = "Sim" if col == "ativo" else ""
        df_u["usuario"] = df_u["usuario"].astype(str).str.strip().str.lower()
        df_u["nome_exibicao"] = df_u["nome_exibicao"].astype(str).str.strip()
        df_u["senha_hash"] = df_u["senha_hash"].astype(str).str.strip()
        df_u["perfil"] = df_u["perfil"].astype(str).str.strip().replace("", "Visualizador")
        df_u["ativo"] = df_u["ativo"].astype(str).str.strip().replace("", "Sim")
    return df_u


def salvar_usuarios_tabela(df_usuarios_novo: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Usuarios"))

    linhas = [ABAS_PADRAO["Usuarios"]]
    for _, r in df_usuarios_novo.iterrows():
        usr = str(r["usuario"]).strip().lower()
        if not usr:
            continue
        nome = str(r.get("nome_exibicao", usr) or usr).strip()
        shash = str(r.get("senha_hash", "")).strip()
        perf = str(r.get("perfil", "Visualizador") or "Visualizador").strip()
        ativo = str(r.get("ativo", "Sim") or "Sim").strip()
        linhas.append([usr, nome, shash, perf, ativo])

    _executar_com_retry(lambda: ws.clear())
    _executar_com_retry(lambda: ws.update(values=linhas, range_name="A1", value_input_option="RAW"))
    st.cache_data.clear()


def carregar_dados() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, str]:
    dfs, hora_sync = _ler_todas_abas_batch()

    df_lanc = dfs["Lancamentos"].copy()
    df_cat = dfs["Categorias"].copy()
    df_membros = dfs["Membros"].copy()
    df_regras = dfs["Regras_De_Para"].copy()
    df_orc = dfs["Orcamento"].copy()
    df_cartoes = dfs["Cartoes"].copy()

    if df_lanc.empty:
        df_lanc = pd.DataFrame(columns=ABAS_PADRAO["Lancamentos"])
    else:
        for col in ABAS_PADRAO["Lancamentos"]:
            if col not in df_lanc.columns:
                if col == "subcategoria":
                    df_lanc[col] = "Geral"
                elif col == "titular":
                    df_lanc[col] = "Família / Casa"
                else:
                    df_lanc[col] = ""
        df_lanc["valor"] = _limpar_numero(df_lanc["valor"])
        for idx_data, r_data in df_lanc.iterrows():
            try:
                df_lanc.at[idx_data, "mes_ref"] = mes_iso(r_data["mes_ref"])
            except ValueError:
                df_lanc.at[idx_data, "mes_ref"] = data_iso(r_data["data"])[:7]
        df_lanc["data"] = df_lanc["data"].map(data_iso)
        df_lanc["titular"] = df_lanc["titular"].astype(str).str.strip().replace("", "Família / Casa")
        df_lanc["categoria"] = df_lanc["categoria"].astype(str).str.strip().replace("", "A Classificar")
        df_lanc["subcategoria"] = df_lanc["subcategoria"].astype(str).str.strip().replace("", "Geral")

    if df_cat.empty:
        df_cat = pd.DataFrame(CATEGORIAS_INICIAIS, columns=ABAS_PADRAO["Categorias"])

    if df_membros.empty:
        df_membros = pd.DataFrame(MEMBROS_INICIAIS, columns=ABAS_PADRAO["Membros"])
    else:
        df_membros["titular"] = df_membros["titular"].astype(str).str.strip()

    if df_regras.empty:
        df_regras = pd.DataFrame(columns=ABAS_PADRAO["Regras_De_Para"])
    elif "subcategoria" not in df_regras.columns:
        df_regras["subcategoria"] = "Geral"

    if df_orc.empty:
        df_orc = pd.DataFrame(columns=ABAS_PADRAO["Orcamento"])
    else:
        if "subcategoria" not in df_orc.columns:
            df_orc["subcategoria"] = "Geral"
        df_orc["limite_mensal"] = _limpar_numero(df_orc["limite_mensal"])

    if df_cartoes.empty:
        df_cartoes = pd.DataFrame(columns=ABAS_PADRAO["Cartoes"])
    else:
        df_cartoes["cartao"] = df_cartoes["cartao"].astype(str).str.strip()
        if "instituicao" not in df_cartoes.columns:
            df_cartoes["instituicao"] = df_cartoes["cartao"].apply(inferir_instituicao_por_nome)
        else:
            df_cartoes["instituicao"] = df_cartoes.apply(
                lambda r: str(r["instituicao"]).strip() if str(r["instituicao"]).strip() else inferir_instituicao_por_nome(r["cartao"]),
                axis=1,
            )
        df_cartoes["titular"] = df_cartoes["titular"].astype(str).str.strip().replace("", "Família / Casa")
        df_cartoes["limite_total"] = _limpar_numero(df_cartoes["limite_total"])
        df_cartoes["dia_fechamento"] = pd.to_numeric(df_cartoes["dia_fechamento"], errors="coerce").fillna(4).astype(int)
        df_cartoes["dia_vencimento"] = pd.to_numeric(df_cartoes["dia_vencimento"], errors="coerce").fillna(11).astype(int)

    df_lanc = ajustar_competencias(df_lanc, df_cartoes, dfs.get("Faturas"))
    return df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync


def _linhas_lancamentos(df):
    rows = []
    for _, r in df.iterrows():
        row = []
        for col in ABAS_PADRAO["Lancamentos"]:
            v = r.get(col, "")
            if pd.isna(v):
                v = ""
            row.append(round(float(v or 0), 2) if col == "valor" else str(v))
        rows.append(row)
    return rows


def salvar_lancamentos(novos_df: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Lancamentos"))
    rows = _linhas_lancamentos(novos_df)
    if rows:
        _executar_com_retry(lambda: ws.append_rows(rows, value_input_option="RAW"))
        st.cache_data.clear()


def _substituir_tabela(ws, linhas):
    # Escreve primeiro: uma falha de rede não deixa a aba inteira vazia.
    antigos = len(_executar_com_retry(lambda: ws.get_all_values()))
    _executar_com_retry(lambda: ws.update(values=linhas, range_name="A1", value_input_option="RAW"))
    if antigos > len(linhas):
        _executar_com_retry(lambda: ws.batch_clear([f"A{len(linhas)+1}:Z{antigos}"]))


def reescrever_lancamentos(df_atualizado: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Lancamentos"))
    _substituir_tabela(ws, [ABAS_PADRAO["Lancamentos"]] + _linhas_lancamentos(df_atualizado))
    st.cache_data.clear()


def carregar_faturas():
    dfs, _ = _ler_todas_abas_batch()
    return dfs["Faturas"].copy()


def salvar_fatura(fatura):
    df = carregar_faturas()
    if not df.empty:
        df = df[~(df["cartao"].eq(fatura["cartao"]) & df["mes_fatura"].eq(fatura["mes_fatura"]))]
    df = pd.concat([df, pd.DataFrame([fatura])], ignore_index=True).fillna("")
    ws = _executar_com_retry(lambda: _abrir_planilha().worksheet("Faturas"))
    linhas = [FATURA_COLUNAS] + df.reindex(columns=FATURA_COLUNAS, fill_value="").astype(str).values.tolist()
    _substituir_tabela(ws, linhas)
    st.cache_data.clear()


def adicionar_categoria_subcategoria(categoria: str, subcategoria: str, tipo: str = "Despesa"):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Categorias"))
    _executar_com_retry(
        lambda: ws.append_row([categoria.strip(), subcategoria.strip() or "Geral", tipo.strip()], value_input_option="RAW")
    )
    st.cache_data.clear()


def salvar_membros_tabela(df_membros_novo: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Membros"))

    linhas = [ABAS_PADRAO["Membros"]]
    for _, r in df_membros_novo.iterrows():
        tit = str(r["titular"]).strip()
        if not tit:
            continue
        perf = str(r.get("perfil", "Membro") or "Membro").strip()
        linhas.append([tit, perf])
    _executar_com_retry(lambda: ws.clear())
    _executar_com_retry(lambda: ws.update(values=linhas, range_name="A1", value_input_option="RAW"))
    st.cache_data.clear()


def salvar_novas_regras(regras_novas: list[tuple[str, str, str]]):
    if not regras_novas:
        return
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Regras_De_Para"))
    rows = [[kw.upper().strip(), cat.strip(), sub.strip() or "Geral"] for kw, cat, sub in regras_novas]
    _executar_com_retry(lambda: ws.append_rows(rows, value_input_option="RAW"))
    st.cache_data.clear()


def salvar_regras_tabela(df_regras_novo: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Regras_De_Para"))

    df = df_regras_novo.copy().fillna("")
    for c in REGRA_COLUNAS:
        if c not in df:
            df[c] = ""
    df = df[df["palavra_chave"].astype(str).str.strip().ne("") & df["categoria"].astype(str).str.strip().ne("")]
    _substituir_tabela(ws, [REGRA_COLUNAS] + df[REGRA_COLUNAS].astype(str).values.tolist())
    st.cache_data.clear()


def carregar_rateios():
    dfs, _ = _ler_todas_abas_batch()
    df = dfs["Rateios"].copy()
    if not df.empty:
        df["valor"] = _limpar_numero(df["valor"])
    return df


def salvar_rateio(id_transacao, partes):
    df = carregar_rateios()
    df = df[df["id_transacao"].astype(str).ne(str(id_transacao))]
    df = pd.concat([df, partes], ignore_index=True).fillna("")
    ws = _executar_com_retry(lambda: _abrir_planilha().worksheet("Rateios"))
    _substituir_tabela(ws, [RATEIO_COLUNAS] + df[RATEIO_COLUNAS].values.tolist())
    st.cache_data.clear()


def salvar_orcamento_tabela(df_orc_novo: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Orcamento"))

    linhas = [ABAS_PADRAO["Orcamento"]]
    for _, r in df_orc_novo.iterrows():
        cat = str(r["categoria"]).strip()
        if not cat:
            continue
        sub = str(r.get("subcategoria", "Geral") or "Geral").strip()
        lim = round(float(r["limite_mensal"] or 0.0), 2)
        linhas.append([cat, sub, lim])
    _executar_com_retry(lambda: ws.clear())
    _executar_com_retry(lambda: ws.update(values=linhas, range_name="A1", value_input_option="RAW"))
    st.cache_data.clear()


def salvar_cartoes_tabela(df_cartoes_novo: pd.DataFrame):
    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Cartoes"))

    linhas = [ABAS_PADRAO["Cartoes"]]
    for _, r in df_cartoes_novo.iterrows():
        nome_c = str(r["cartao"]).strip()
        if not nome_c:
            continue
        inst = str(r.get("instituicao", "") or "").strip() or inferir_instituicao_por_nome(nome_c)
        tit = str(r.get("titular", "Família / Casa") or "Família / Casa").strip()
        lim = round(float(r["limite_total"] or 0.0), 2)
        fech = int(min(max(int(r.get("dia_fechamento", 4) or 4), 1), 31))
        venc = int(min(max(int(r.get("dia_vencimento", 11) or 11), 1), 31))
        aliases = r.get("aliases", "")
        aliases = "" if pd.isna(aliases) else str(aliases).strip()
        linhas.append([nome_c, inst, tit, lim, fech, venc, aliases])
    _executar_com_retry(lambda: ws.clear())
    _executar_com_retry(lambda: ws.update(values=linhas, range_name="A1", value_input_option="RAW"))
    st.cache_data.clear()


def salvar_categorias_tabela(df_cat_novo: pd.DataFrame):
    cols = ABAS_PADRAO["Categorias"]
    df_clean = df_cat_novo.copy() if df_cat_novo is not None else pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df_clean.columns:
            df_clean[c] = "Geral" if c == "subcategoria" else ("Despesa" if c == "tipo" else "")
    df_clean["categoria"] = df_clean["categoria"].astype(str).str.strip()
    df_clean["subcategoria"] = df_clean["subcategoria"].astype(str).str.strip().replace("", "Geral")
    df_clean["tipo"] = df_clean["tipo"].astype(str).str.strip().replace("", "Despesa")
    df_clean = df_clean[df_clean["categoria"] != ""][cols].drop_duplicates(subset=["categoria", "subcategoria"], keep="last").reset_index(drop=True)

    sheet = _abrir_planilha()
    ws = _executar_com_retry(lambda: sheet.worksheet("Categorias"))
    linhas = [cols]
    for _, r in df_clean.iterrows():
        linhas.append([r["categoria"], r["subcategoria"], r["tipo"]])
    _executar_com_retry(lambda: ws.clear())
    _executar_com_retry(lambda: ws.update("A1", linhas, value_input_option="RAW"))
    st.cache_data.clear()


def carregar_grupos_gastos():
    dfs, _ = _ler_todas_abas_batch()
    return dfs["Grupos_Gastos"].copy()


def salvar_grupos_gastos(df):
    from relatorios import GRUPOS_GASTOS
    dados = df[["categoria", "grupo"]].fillna("").copy()
    if dados["categoria"].eq("").any() or not dados["grupo"].isin(GRUPOS_GASTOS).all() or dados["categoria"].duplicated().any():
        raise ValueError("Cada categoria precisa de um único grupo de gastos válido.")
    ws = _executar_com_retry(lambda: _abrir_planilha().worksheet("Grupos_Gastos"))
    _substituir_tabela(ws, [["categoria", "grupo"]] + dados.values.tolist())
    st.cache_data.clear()
