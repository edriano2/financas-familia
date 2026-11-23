import io
import pandas as pd
import gspread
import streamlit as st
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
    "Lancamentos": ["id_transacao", "data", "mes_ref", "conta", "descricao", "valor", "tipo", "grupo", "arquivo_origem"],
    "Regras_De_Para": ["palavra_chave", "grupo"],
    "Orcamento": ["grupo", "limite_mensal"],
}

REGRAS_INICIAIS = [
    ["SUPERMERCADO", "Alimentação"],
    ["ATACADAO", "Alimentação"],
    ["IFOOD", "Alimentação"],
    ["POSTO", "Transporte"],
    ["UBER", "Transporte"],
    ["NETFLIX", "Assinaturas"],
    ["SPOTIFY", "Assinaturas"],
    ["ENERGIA", "Moradia"],
    ["AGUA", "Moradia"],
    ["FARMACIA", "Saúde"],
]

ORCAMENTO_INICIAL = [
    ["Alimentação", 2500.00],
    ["Moradia", 3000.00],
    ["Transporte", 1200.00],
    ["Saúde", 800.00],
    ["Lazer", 1000.00],
    ["Assinaturas", 300.00],
    ["Outros", 1000.00],
]


@st.cache_resource
def get_google_clients():
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    gc = gspread.authorize(creds)
    drive_service = build("drive", "v3", credentials=creds)
    return gc, drive_service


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
    """Salva o extrato/fatura em PastaRaiz/AAAA/MM - Mês no Google Drive.
    Retorna (link_drive, mensagem_aviso)."""
    try:
        _, drive_service = get_google_clients()
        root_folder_id = st.secrets["app_config"]["drive_folder_id"]

        ano, mes = mes_ref.split("-")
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
                "Aviso: Contas de serviço gratuitas do Google não possuem cota própria para upload de arquivos "
                "em pastas pessoais do Drive (apenas em Drives Compartilhados). Os lançamentos serão gravados "
                "normalmente na planilha."
            )
        return "", f"Aviso ao enviar arquivo para o Drive: {err}"


def inicializar_planilha():
    """Garante que as abas e cabeçalhos existam na Planilha Google."""
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    abas_existentes = [ws.title for ws in sheet.worksheets()]

    for nome_aba, colunas in ABAS_PADRAO.items():
        if nome_aba not in abas_existentes:
            ws = sheet.add_worksheet(title=nome_aba, rows=1000, cols=len(colunas))
            ws.append_row(colunas)
            if nome_aba == "Regras_De_Para":
                ws.append_rows(REGRAS_INICIAIS)
            elif nome_aba == "Orcamento":
                ws.append_rows(ORCAMENTO_INICIAL)


@st.cache_data(ttl=30)
def carregar_dados() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    inicializar_planilha()
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])

    df_lanc = pd.DataFrame(sheet.worksheet("Lancamentos").get_all_records())
    df_regras = pd.DataFrame(sheet.worksheet("Regras_De_Para").get_all_records())
    df_orc = pd.DataFrame(sheet.worksheet("Orcamento").get_all_records())

    if df_lanc.empty:
        df_lanc = pd.DataFrame(columns=ABAS_PADRAO["Lancamentos"])
    else:
        df_lanc["valor"] = pd.to_numeric(df_lanc["valor"], errors="coerce").fillna(0.0)

    if df_regras.empty:
        df_regras = pd.DataFrame(columns=ABAS_PADRAO["Regras_De_Para"])

    if df_orc.empty:
        df_orc = pd.DataFrame(columns=ABAS_PADRAO["Orcamento"])
    else:
        df_orc["limite_mensal"] = pd.to_numeric(df_orc["limite_mensal"], errors="coerce").fillna(0.0)

    return df_lanc, df_regras, df_orc


def salvar_lancamentos(novos_df: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Lancamentos")

    rows = novos_df[ABAS_PADRAO["Lancamentos"]].astype(str).values.tolist()
    if rows:
        ws.append_rows(rows, value_input_option="USER_ENTERED")
        st.cache_data.clear()


def salvar_novas_regras(regras_novas: list[tuple[str, str]]):
    if not regras_novas:
        return
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Regras_De_Para")
    ws.append_rows([[kw.upper().strip(), grp] for kw, grp in regras_novas], value_input_option="USER_ENTERED")
    st.cache_data.clear()
