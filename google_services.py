import hashlib
import io
from datetime import datetime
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
    "Lancamentos": [
        "id_transacao", "data", "mes_ref", "conta", "titular", "descricao",
        "valor", "tipo", "categoria", "subcategoria", "arquivo_origem"
    ],
    "Categorias": ["categoria", "subcategoria", "tipo"],
    "Membros": ["titular", "perfil"],
    "Regras_De_Para": ["palavra_chave", "categoria", "subcategoria"],
    "Orcamento": ["categoria", "subcategoria", "limite_mensal"],
    "Cartoes": ["cartao", "instituicao", "titular", "limite_total", "dia_fechamento", "dia_vencimento"],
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
    ["Titular 1", "Responsável"],
    ["Titular 2", "Responsável"],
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


def gerar_hash_senha(senha: str) -> str:
    base = f"financas_familia_auth_v1:{str(senha).strip()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def inferir_instituicao_por_nome(nome: str) -> str:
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
    pin_secret = str(st.secrets.get("app_config", {}).get("family_pin", "")).strip()
    senha_padrao = pin_secret if pin_secret else "1234"
    return [
        ["admin", "Administrador", gerar_hash_senha(senha_padrao), "Administrador", "Sim"]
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


def _migrar_aba_se_necessario(ws, nome_aba: str):
    valores = ws.get_all_values()
    colunas_esperadas = ABAS_PADRAO[nome_aba]
    if not valores:
        ws.append_row(colunas_esperadas, value_input_option="RAW")
        if nome_aba == "Usuarios":
            ws.append_rows(_usuarios_iniciais(), value_input_option="RAW")
        return

    header = valores[0]
    if header == colunas_esperadas:
        if nome_aba == "Usuarios" and len(valores) == 1:
            ws.append_rows(_usuarios_iniciais(), value_input_option="RAW")
        return

    df_antigo = pd.DataFrame(valores[1:], columns=header)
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
                df_antigo[col] = "Membro"
            else:
                df_antigo[col] = ""

    df_antigo = df_antigo[colunas_esperadas]
    ws.clear()
    linhas = [colunas_esperadas] + df_antigo.astype(str).values.tolist()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")


def inicializar_planilha():
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    abas_existentes = [ws.title for ws in sheet.worksheets()]

    for nome_aba, colunas in ABAS_PADRAO.items():
        if nome_aba not in abas_existentes:
            ws = sheet.add_worksheet(title=nome_aba, rows=2000, cols=len(colunas))
            ws.append_row(colunas, value_input_option="RAW")
            if nome_aba == "Categorias":
                ws.append_rows(CATEGORIAS_INICIAIS, value_input_option="RAW")
            elif nome_aba == "Membros":
                ws.append_rows(MEMBROS_INICIAIS, value_input_option="RAW")
            elif nome_aba == "Regras_De_Para":
                ws.append_rows(REGRAS_INICIAIS, value_input_option="RAW")
            elif nome_aba == "Orcamento":
                ws.append_rows(ORCAMENTO_INICIAL, value_input_option="RAW")
            elif nome_aba == "Cartoes":
                ws.append_rows(CARTOES_INICIAIS, value_input_option="RAW")
            elif nome_aba == "Usuarios":
                ws.append_rows(_usuarios_iniciais(), value_input_option="RAW")
        else:
            ws = sheet.worksheet(nome_aba)
            _migrar_aba_se_necessario(ws, nome_aba)


@st.cache_data(ttl=30)
def carregar_usuarios() -> pd.DataFrame:
    inicializar_planilha()
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    df_u = pd.DataFrame(sheet.worksheet("Usuarios").get_all_records())
    if df_u.empty:
        df_u = pd.DataFrame(_usuarios_iniciais(), columns=ABAS_PADRAO["Usuarios"])
    else:
        for col in ABAS_PADRAO["Usuarios"]:
            if col not in df_u.columns:
                df_u[col] = "Sim" if col == "ativo" else ""
        df_u["usuario"] = df_u["usuario"].astype(str).str.strip().str.lower()
        df_u["nome_exibicao"] = df_u["nome_exibicao"].astype(str).str.strip()
        df_u["senha_hash"] = df_u["senha_hash"].astype(str).str.strip()
        df_u["perfil"] = df_u["perfil"].astype(str).str.strip().replace("", "Membro")
        df_u["ativo"] = df_u["ativo"].astype(str).str.strip().replace("", "Sim")
    return df_u


def salvar_usuarios_tabela(df_usuarios_novo: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Usuarios")

    linhas = [ABAS_PADRAO["Usuarios"]]
    for _, r in df_usuarios_novo.iterrows():
        usr = str(r["usuario"]).strip().lower()
        if not usr:
            continue
        nome = str(r.get("nome_exibicao", usr) or usr).strip()
        shash = str(r.get("senha_hash", "")).strip()
        perf = str(r.get("perfil", "Membro") or "Membro").strip()
        ativo = str(r.get("ativo", "Sim") or "Sim").strip()
        linhas.append([usr, nome, shash, perf, ativo])

    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()


@st.cache_data(ttl=30)
def carregar_dados() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, str]:
    inicializar_planilha()
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])

    df_lanc = pd.DataFrame(sheet.worksheet("Lancamentos").get_all_records())
    df_cat = pd.DataFrame(sheet.worksheet("Categorias").get_all_records())
    df_membros = pd.DataFrame(sheet.worksheet("Membros").get_all_records())
    df_regras = pd.DataFrame(sheet.worksheet("Regras_De_Para").get_all_records())
    df_orc = pd.DataFrame(sheet.worksheet("Orcamento").get_all_records())
    df_cartoes = pd.DataFrame(sheet.worksheet("Cartoes").get_all_records())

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
        df_lanc["mes_ref"] = df_lanc["mes_ref"].astype(str).str.strip().str.slice(0, 7)
        df_lanc["data"] = df_lanc["data"].astype(str).str.strip().str.slice(0, 10)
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

    hora_sync = datetime.now().strftime("%d/%m %H:%M:%S")
    return df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync


def salvar_lancamentos(novos_df: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Lancamentos")

    rows = []
    for _, r in novos_df.iterrows():
        rows.append([
            str(r["id_transacao"]),
            str(r["data"])[:10],
            str(r["mes_ref"])[:7],
            str(r["conta"]),
            str(r.get("titular", "Família / Casa") or "Família / Casa"),
            str(r["descricao"]),
            round(float(r["valor"]), 2),
            str(r["tipo"]),
            str(r["categoria"]),
            str(r.get("subcategoria", "Geral") or "Geral"),
            str(r["arquivo_origem"]),
        ])
    if rows:
        ws.append_rows(rows, value_input_option="RAW")
        st.cache_data.clear()


def reescrever_lancamentos(df_atualizado: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Lancamentos")

    linhas = [ABAS_PADRAO["Lancamentos"]]
    for _, r in df_atualizado.iterrows():
        linhas.append([
            str(r["id_transacao"]),
            str(r["data"])[:10],
            str(r["mes_ref"])[:7],
            str(r["conta"]),
            str(r.get("titular", "Família / Casa") or "Família / Casa"),
            str(r["descricao"]),
            round(float(r["valor"]), 2),
            str(r["tipo"]),
            str(r["categoria"]),
            str(r.get("subcategoria", "Geral") or "Geral"),
            str(r["arquivo_origem"]),
        ])
    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()


def adicionar_categoria_subcategoria(categoria: str, subcategoria: str, tipo: str = "Despesa"):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Categorias")
    ws.append_row([categoria.strip(), subcategoria.strip() or "Geral", tipo.strip()], value_input_option="RAW")
    st.cache_data.clear()


def salvar_membros_tabela(df_membros_novo: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Membros")

    linhas = [ABAS_PADRAO["Membros"]]
    for _, r in df_membros_novo.iterrows():
        tit = str(r["titular"]).strip()
        if not tit:
            continue
        perf = str(r.get("perfil", "Membro") or "Membro").strip()
        linhas.append([tit, perf])
    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()


def salvar_novas_regras(regras_novas: list[tuple[str, str, str]]):
    if not regras_novas:
        return
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Regras_De_Para")
    rows = [[kw.upper().strip(), cat.strip(), sub.strip() or "Geral"] for kw, cat, sub in regras_novas]
    ws.append_rows(rows, value_input_option="RAW")
    st.cache_data.clear()


def salvar_regras_tabela(df_regras_novo: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Regras_De_Para")

    linhas = [ABAS_PADRAO["Regras_De_Para"]]
    for _, r in df_regras_novo.iterrows():
        kw = str(r["palavra_chave"]).upper().strip()
        cat = str(r["categoria"]).strip()
        if not kw or not cat:
            continue
        sub = str(r.get("subcategoria", "Geral") or "Geral").strip()
        linhas.append([kw, cat, sub])
    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()


def salvar_orcamento_tabela(df_orc_novo: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Orcamento")

    linhas = [ABAS_PADRAO["Orcamento"]]
    for _, r in df_orc_novo.iterrows():
        cat = str(r["categoria"]).strip()
        if not cat:
            continue
        sub = str(r.get("subcategoria", "Geral") or "Geral").strip()
        lim = round(float(r["limite_mensal"] or 0.0), 2)
        linhas.append([cat, sub, lim])
    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()


def salvar_cartoes_tabela(df_cartoes_novo: pd.DataFrame):
    gc, _ = get_google_clients()
    sheet = gc.open_by_key(st.secrets["app_config"]["spreadsheet_id"])
    ws = sheet.worksheet("Cartoes")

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
        linhas.append([nome_c, inst, tit, lim, fech, venc])
    ws.clear()
    ws.update(values=linhas, range_name="A1", value_input_option="RAW")
    st.cache_data.clear()
