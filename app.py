import base64
import itertools
from pathlib import Path
from datetime import date, datetime, timedelta
import html
import pandas as pd
import plotly.express as px
import streamlit as st
from google_services import (
    adicionar_categoria_subcategoria,
    carregar_dados,
    carregar_usuarios,
    gerar_hash_senha,
    inferir_instituicao_por_nome,
    reescrever_lancamentos,
    salvar_cartoes_tabela,
    salvar_categorias_tabela,
    salvar_lancamentos,
    salvar_membros_tabela,
    salvar_novas_regras,
    salvar_orcamento_tabela,
    salvar_regras_tabela,
    salvar_usuarios_tabela,
    upload_arquivo_drive,
)
from parsers import (
    aplicar_regras_classificacao,
    gerar_hash_transacao,
    parse_ofx,
    parse_csv_extrato,
    parse_pdf_fatura,
    classificar_natureza_fluxo,
)

# ==============================================================================
# CONFIGURAÇÃO DA PÁGINA & IDENTIDADE VISUAL (ESTILO ITAÚ + CORES ROXAS)
# ==============================================================================
st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_cartao_seq = itertools.count()


def cartao():
    """Cartão visual: container com chave única, estilizado em assets/style.css."""
    return st.container(key=f"cartao_{next(_cartao_seq)}")


MOBILLS_PALETTE = [
    "#0EA5E9", "#A93DEB", "#EF4444", "#2563EB",
    "#65A30D", "#F97316", "#EC4899", "#14B8A6",
    "#F59E0B", "#6366F1", "#10B981", "#64748B",
]

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
    "staticPlot": False,
}

CATEGORIA_STYLE = {
    "Alimentação": ("🛒", "#EF4444", "#FEE2E2"),
    "Moradia": ("🏠", "#2563EB", "#DBEAFE"),
    "Transporte": ("🚗", "#65A30D", "#ECFCCB"),
    "Saúde": ("💊", "#EC4899", "#FCE7F3"),
    "Lazer": ("✈️", "#0EA5E9", "#E0F2FE"),
    "Assinaturas": ("📱", "#6366F1", "#E0E7FF"),
    "Educação": ("📚", "#A93DEB", "#EDE9FE"),
    "Receitas": ("💰", "#12A66A", "#D1FAE5"),
    "Outros": ("📦", "#F97316", "#FFEDD5"),
    "A Classificar": ("🏷️", "#820AD1", "#F4E9FC"),
}

LISTA_INSTITUICOES = [
    "Itaú", "Nubank", "Bradesco", "Banco do Brasil", "Santander",
    "Caixa", "Inter", "C6 Bank", "BTG Pactual", "XP",
    "Sicredi", "Sicoob", "PicPay", "Mercado Pago", "Outro",
]

INSTITUICOES_SPECS = {
    "Itaú": ("#EC7000", "#003399", "itaú", 18),
    "Nubank": ("#820AD1", "#FFFFFF", "Nu", 21),
    "Bradesco": ("#CC092F", "#FFFFFF", "brad", 15),
    "Banco do Brasil": ("#F8D117", "#0038A8", "BB", 21),
    "Santander": ("#EC0000", "#FFFFFF", "Sant", 15),
    "Caixa": ("#005CA9", "#F39200", "CEF", 17),
    "Inter": ("#FF7A00", "#FFFFFF", "inter", 16),
    "C6 Bank": ("#18181B", "#FFFFFF", "C6", 21),
    "BTG Pactual": ("#001E62", "#FFFFFF", "BTG", 17),
    "XP": ("#111827", "#EAB308", "XP", 21),
    "Sicredi": ("#3FA110", "#FFFFFF", "Sicr", 15),
    "Sicoob": ("#003641", "#7DB61C", "Sico", 15),
    "PicPay": ("#21C25E", "#FFFFFF", "Pic", 17),
    "Mercado Pago": ("#009EE3", "#FFFFFF", "MP", 20),
    "Outro": ("#820AD1", "#FFFFFF", "💳", 20),
}


def gerar_logo_app_svg(tamanho: int = 34, claro: bool = False) -> str:
    fundo = "#FFFFFF" if claro else "#820AD1"
    traco = "#820AD1" if claro else "#FFFFFF"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tamanho}" height="{tamanho}" viewBox="0 0 64 64">'
        f'<rect width="64" height="64" rx="18" fill="{fundo}"/>'
        f'<path d="M16 42 L26 32 L34 38 L48 22" fill="none" stroke="{traco}" stroke-width="5" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'<polyline points="39,22 48,22 48,31" fill="none" stroke="{traco}" stroke-width="5" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'</svg>'
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"

def gerar_logo_instituicao_uri(instituicao: str) -> tuple[str, str]:
    nome_norm = instituicao if instituicao in INSTITUICOES_SPECS else inferir_instituicao_por_nome(instituicao)
    bg, fg, sigla, fsize = INSTITUICOES_SPECS.get(nome_norm, INSTITUICOES_SPECS["Outro"])
    if nome_norm == "Itaú":
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="16" fill="{bg}"/>'
            f'<rect x="7" y="7" width="50" height="50" rx="12" fill="{fg}"/>'
            f'<text x="32" y="40" text-anchor="middle" font-family="Arial,sans-serif" font-weight="900" '
            f'font-size="18" fill="#FFFFFF">itaú</text></svg>'
        )
    elif nome_norm == "Banco do Brasil":
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="16" fill="{bg}"/>'
            f'<text x="32" y="40" text-anchor="middle" font-family="Arial,sans-serif" font-weight="900" '
            f'font-size="22" fill="{fg}">BB</text></svg>'
        )
    else:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f'<rect width="64" height="64" rx="16" fill="{bg}"/>'
            f'<text x="32" y="40" text-anchor="middle" font-family="Arial,sans-serif" font-weight="800" '
            f'font-size="{fsize}" fill="{fg}">{html.escape(sigla)}</text></svg>'
        )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}", bg


MESES_NOMES_PT = {
    "01": "Janeiro", "02": "Fevereiro", "03": "Março", "04": "Abril",
    "05": "Maio", "06": "Junho", "07": "Julho", "08": "Agosto",
    "09": "Setembro", "10": "Outubro", "11": "Novembro", "12": "Dezembro",
}

DIAS_SEMANA_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def seletor_pilulas(rotulo: str, opcoes: list[str], default: str, key: str) -> str:
    if not opcoes:
        return default
    if default not in opcoes:
        default = opcoes[0]
    if hasattr(st, "segmented_control"):
        kwargs = {} if key in st.session_state else {"default": default}
        val = st.segmented_control(
            rotulo,
            options=opcoes,
            selection_mode="single",
            label_visibility="collapsed",
            key=key,
            **kwargs,
        )
        return val if val in opcoes else default
    return st.radio(
        rotulo,
        options=opcoes,
        index=opcoes.index(default),
        horizontal=True,
        label_visibility="collapsed",
        key=key,
    )



ASSETS_DIR = Path(__file__).parent / "assets"

TOKENS_CLARO = """
    --mobills-bg: #F5F5F7;
    --mobills-card: #FFFFFF;
    --mobills-card-alt: #F2F2F5;
    --mobills-border: #E9E9EF;
    --mobills-text: #1F1B26;
    --mobills-text-sec: #6E6A7A;
    --mobills-row-line: #F0F0F5;
    --mobills-track-bg: #EDE5F5;
    --mobills-pill-soft: #F4E9FC;
    --mobills-pill-soft-txt: #820AD1;
    --mobills-user-soft: #F2F2F5;
    --mobills-user-txt: #4A4655;
    --mobills-purple: #820AD1;
    --mobills-purple-dark: #5A0691;
    --shadow-card: 0 1px 2px rgba(25, 10, 40, 0.04);
    --shadow-hero: 0 14px 30px rgba(130, 10, 209, 0.28);
"""

TOKENS_ESCURO = """
    --mobills-bg: #0E0A14;
    --mobills-card: #181223;
    --mobills-card-alt: #221A30;
    --mobills-border: #2E2540;
    --mobills-text: #F4F1F8;
    --mobills-text-sec: #A99FBC;
    --mobills-row-line: #2A2138;
    --mobills-track-bg: #2E2540;
    --mobills-pill-soft: #2B1642;
    --mobills-pill-soft-txt: #D8A8F7;
    --mobills-user-soft: #261E36;
    --mobills-user-txt: #CFC6DE;
    --mobills-purple: #9B30E8;
    --mobills-purple-dark: #5A0691;
    --shadow-card: 0 2px 10px rgba(0, 0, 0, 0.35);
    --shadow-hero: 0 12px 28px rgba(60, 0, 100, 0.55);
"""


@st.cache_data(show_spinner=False)
def _ler_css(nome_arquivo: str) -> str:
    """Carrega CSS de assets/ ou da raiz (compatibilidade com deploys antigos)."""
    raiz_projeto = Path(__file__).resolve().parent
    candidatos = (ASSETS_DIR / nome_arquivo, raiz_projeto / nome_arquivo)
    caminho_css = next((caminho for caminho in candidatos if caminho.is_file()), None)

    if caminho_css is None:
        caminhos_verificados = ", ".join(str(caminho) for caminho in candidatos)
        raise FileNotFoundError(
            f"Arquivo CSS '{nome_arquivo}' não encontrado. "
            f"Caminhos verificados: {caminhos_verificados}. "
            "Verifique se os arquivos style.css e style_dark.css foram enviados "
            "ao repositório junto com app.py."
        )

    texto = caminho_css.read_text(encoding="utf-8")
    return (
        texto.replace("@HBLOCK@", ':is([data-testid="stHorizontalBlock"], .stHorizontalBlock)')
        .replace("@COL@", ':is([data-testid="stColumn"], .stColumn)')
    )


def injetar_estilo_mobills(
    dark_mode: bool = False,
    eh_admin: bool = False,
    tela_login: bool = False,
    layout_amplo: bool = False,
):
    tokens = TOKENS_ESCURO if dark_mode else TOKENS_CLARO
    largura = "440px" if tela_login else ("1180px" if layout_amplo else "640px")
    css = (
        ":root {"
        f"{tokens}"
        "--mobills-green: #12A66A; --mobills-red: #E5484D; --mobills-amber: #F59E0B;"
        f"--content-max: {largura};"
        "}\n"
        + _ler_css("style.css")
    )
    if dark_mode:
        css += "\n" + _ler_css("style_dark.css")
    if tela_login:
        css += "\n.stApp { background: linear-gradient(180deg, #820AD1 0%, #5A0691 100%) !important; }"
    if not eh_admin:
        css += (
            '\n[data-testid="manage-app-button"], .stAppDeployButton, div[class*="viewerBadge"], '
            'button[title*="Manage"], a[href*="share.streamlit.io"] '
            "{ display: none !important; visibility: hidden !important; }"
        )
    st.markdown(
        f"""<style>{css}</style>
<div id="mb-live-sync-toast"><span>Sincronizando dados...</span>
<div class="mb-live-thermo-pill"><div class="mb-live-thermo-fill"></div></div></div>""",
        unsafe_allow_html=True,
    )


def formatar_brl(valor: float, ocultar: bool = False) -> str:
    if ocultar:
        return "R$ •••••"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_pct_br(valor: float) -> str:
    return f"{valor:.2f}%".replace(".", ",")


def formatar_mes_extenso(mes_ref: str) -> str:
    try:
        ano, mes = mes_ref[:7].split("-")
        return f"{MESES_NOMES_PT.get(mes, mes)} {ano}"
    except Exception:
        return mes_ref


def formatar_data_grupo_mobills(data_str: str) -> str:
    try:
        dt = datetime.strptime(data_str[:10], "%Y-%m-%d").date()
        hoje = date.today()
        if dt == hoje:
            return f"Hoje • {dt.strftime('%d/%m/%Y')}"
        if dt == hoje - timedelta(days=1):
            return f"Ontem • {dt.strftime('%d/%m/%Y')}"
        dia_sem = DIAS_SEMANA_PT[dt.weekday()]
        mes_nome = MESES_NOMES_PT.get(f"{dt.month:02d}", "")
        return f"{dia_sem}, {dt.day:02d} de {mes_nome}"
    except Exception:
        return data_str


def obter_iniciais_nome(nome: str) -> str:
    partes = [p for p in str(nome or "").strip().split() if p]
    if not partes:
        return "FF"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def obter_saudacao_horario() -> str:
    hora = datetime.now().hour
    if 5 <= hora < 12:
        return "Bom dia"
    if 12 <= hora < 18:
        return "Boa tarde"
    return "Boa noite"



TELAS_VALIDAS = {
    "inicio", "extrato", "lancar", "analises", "mais",
    "cartoes", "metas", "categorias", "depara", "membros", "conta",
}
TELAS_DO_MENU_MAIS = {"cartoes", "metas", "categorias", "depara", "membros", "conta"}
TITULOS_TELA = {
    "inicio": "Resumo do mês",
    "extrato": "Extrato",
    "lancar": "Novo lançamento",
    "analises": "Análises",
    "mais": "Mais opções",
    "cartoes": "Cartões de crédito",
    "metas": "Metas e planejamento",
    "categorias": "Categorias",
    "depara": "Regras automáticas",
    "membros": "Membros da família",
    "conta": "Conta e acessos",
}


def _definir_tela(tela: str):
    st.session_state["tela_ativa"] = tela


def _revisar_pendencias():
    st.session_state["tela_ativa"] = "extrato"
    st.session_state["ext_filtro_categoria"] = "A Classificar"
    st.session_state["ext_filtro_mes"] = "Todos"
    st.session_state["ext_modo_visualizacao"] = "Editar e excluir"


def _definir_flag(chave_estado: str, chave_widget: str):
    st.session_state[chave_estado] = bool(st.session_state.get(chave_widget))


def _alternar_valores():
    st.session_state["ocultar_valores"] = not st.session_state.get("ocultar_valores", False)


def _atualizar_dados():
    st.cache_data.clear()
    st.session_state["feedback_operacao"] = "Dados atualizados com a planilha!"


def _sair():
    for k in ("usuario_logado", "nome_usuario_logado", "perfil_usuario_logado"):
        st.session_state.pop(k, None)
    st.session_state["autenticado"] = False
    st.session_state["tela_ativa"] = "inicio"


def _perfil_pode_editar(perfil_usr: str) -> bool:
    return str(perfil_usr or "").strip().lower() in ("administrador", "admin", "membro", "editor", "usuário", "usuario")


def _iniciar_sessao(usuario: str, nome: str, perfil: str):
    st.session_state["autenticado"] = True
    st.session_state["usuario_logado"] = usuario
    st.session_state["nome_usuario_logado"] = nome
    st.session_state["perfil_usuario_logado"] = perfil
    st.session_state["tela_ativa"] = "inicio"
    st.rerun()


def verificar_acesso() -> bool:
    if st.session_state.get("autenticado"):
        return True

    try:
        df_usuarios = carregar_usuarios()
    except Exception:
        st.warning("Conexão temporariamente ocupada com o Google Sheets. Aguarde alguns segundos e tente de novo.")
        if st.button("Tentar novamente", type="primary", key="login_retry"):
            st.cache_data.clear()
            st.rerun()
        return False

    pin_correto = str(st.secrets.get("app_config", {}).get("family_pin", "")).strip()
    criando_conta = st.session_state.get("login_criando_conta", False)
    logo_uri = gerar_logo_app_svg(40, claro=True)

    st.markdown(
        f"""
        <div class="login-brand"><img src="{logo_uri}" width="40" height="40" alt="Logo"/><span>Finanças da Família</span></div>
        <div class="login-title">{"Criar sua conta" if criando_conta else "Que bom ter você de volta"}</div>
        <div class="login-sub">{"Preencha os dados para começar." if criando_conta else "Entre para acompanhar as finanças da casa."}</div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(key="login_card"):
        if not criando_conta:
            with st.form("form_login"):
                usr_in = st.text_input("Usuário", placeholder="Seu usuário", key="login_usr_input")
                senha_in = st.text_input("Senha", type="password", placeholder="Sua senha", key="login_pwd_input")
                enviou = st.form_submit_button("Entrar", type="primary", use_container_width=True)

            if enviou:
                usr_clean = str(usr_in or "").strip().lower()
                senha_clean = str(senha_in or "").strip()
                if usr_clean:
                    match_u = df_usuarios[df_usuarios["usuario"] == usr_clean]
                    if match_u.empty:
                        st.error("Usuário ou senha incorretos.")
                    else:
                        row_u = match_u.iloc[0]
                        if str(row_u["ativo"]).lower() != "sim":
                            st.error("Este usuário está inativo. Fale com o administrador.")
                        elif row_u["senha_hash"] == gerar_hash_senha(senha_clean):
                            _iniciar_sessao(row_u["usuario"], row_u["nome_exibicao"], row_u["perfil"])
                        else:
                            st.error("Usuário ou senha incorretos.")
                elif pin_correto and senha_clean == pin_correto:
                    _iniciar_sessao("edriano", "Edriano", "Administrador")
                else:
                    st.error("Informe seu usuário e senha.")

            with st.container(key="login_alt"):
                st.button(
                    "Primeiro acesso? Criar conta",
                    key="login_ir_cadastro",
                    use_container_width=True,
                    on_click=lambda: st.session_state.update({"login_criando_conta": True}),
                )
        else:
            with st.form("form_cadastro"):
                novo_nome = st.text_input("Como você quer ser chamado", placeholder="Ex: Luciane", key="reg_nome_in")
                novo_usr = st.text_input("Usuário (sem espaços)", placeholder="Ex: luciane", key="reg_usr_in")
                nova_senha = st.text_input("Senha", type="password", placeholder="Mínimo 4 caracteres", key="reg_pwd_in")
                conf_senha = st.text_input("Confirmar senha", type="password", key="reg_pwd2_in")
                st.markdown(
                    '<div class="login-note">Sua conta começa como Visualizador (somente consulta). '
                    "O administrador pode alterar o perfil depois.</div>",
                    unsafe_allow_html=True,
                )
                criou = st.form_submit_button("Criar conta e entrar", type="primary", use_container_width=True)

            if criou:
                u_clean = str(novo_usr or "").strip().lower().replace(" ", "")
                if not str(novo_nome or "").strip() or not u_clean:
                    st.warning("Preencha seu nome e usuário.")
                elif len(str(nova_senha or "").strip()) < 4:
                    st.warning("A senha deve ter pelo menos 4 caracteres.")
                elif str(nova_senha).strip() != str(conf_senha or "").strip():
                    st.warning("As senhas não conferem.")
                elif u_clean in set(df_usuarios["usuario"].tolist()):
                    st.error("Este usuário já existe. Escolha outro.")
                else:
                    novo_reg = pd.DataFrame([{
                        "usuario": u_clean,
                        "nome_exibicao": novo_nome.strip(),
                        "senha_hash": gerar_hash_senha(nova_senha.strip()),
                        "perfil": "Visualizador",
                        "ativo": "Sim",
                    }])
                    salvar_usuarios_tabela(pd.concat([df_usuarios, novo_reg], ignore_index=True))
                    st.session_state["login_criando_conta"] = False
                    _iniciar_sessao(u_clean, novo_nome.strip(), "Visualizador")

            with st.container(key="login_alt"):
                st.button(
                    "Já tenho conta",
                    key="login_voltar",
                    use_container_width=True,
                    on_click=lambda: st.session_state.update({"login_criando_conta": False}),
                )
    return False


def obter_mapa_categorias(df_cat: pd.DataFrame) -> dict[str, list[str]]:
    mapa: dict[str, list[str]] = {}
    for _, r in df_cat.iterrows():
        cat = str(r["categoria"]).strip()
        sub = str(r["subcategoria"]).strip() or "Geral"
        if not cat:
            continue
        mapa.setdefault(cat, [])
        if sub not in mapa[cat]:
            mapa[cat].append(sub)
    if "A Classificar" not in mapa:
        mapa["A Classificar"] = ["Geral"]
    for cat in mapa:
        if "Geral" not in mapa[cat]:
            mapa[cat].append("Geral")
    return mapa


def aplicar_tema_plotly_sem_animacao(fig, dark_mode: bool = False, altura: int = 255):
    cor_texto = "#E2E8F0" if dark_mode else "#1E1B4B"
    cor_grid = "rgba(148, 163, 184, 0.14)" if dark_mode else "rgba(15, 23, 42, 0.06)"
    fig.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif", color=cor_texto, size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
        transition={"duration": 0},
        margin=dict(t=6, b=6, l=4, r=4),
        height=altura,
        hoverlabel=dict(
            bgcolor="#5A0691",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
            font_color="#FFFFFF",
        ),
    )
    fig.update_yaxes(gridcolor=cor_grid)
    return fig



def renderizar_topbar(nome_usr: str, titulo_tela: str):
    iniciais = obter_iniciais_nome(nome_usr)
    primeiro_nome = nome_usr.split()[0] if str(nome_usr).strip() else "Família"
    oculto = st.session_state.get("ocultar_valores", False)
    with st.container(key="topbar"):
        c_user, c_eye = st.columns([5, 1])
        with c_user:
            st.markdown(
                f"""
                <div class="topbar-user">
                    <div class="topbar-avatar">{html.escape(iniciais)}</div>
                    <div style="min-width:0;">
                        <div class="topbar-hello">{obter_saudacao_horario()}, {html.escape(primeiro_nome)}</div>
                        <div class="topbar-sub">{html.escape(titulo_tela)}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_eye:
            st.button(
                ":material/visibility_off:" if oculto else ":material/visibility:",
                key="topbar_olho",
                help="Mostrar valores" if oculto else "Ocultar valores",
                on_click=_alternar_valores,
            )


def renderizar_navegacao(perfil_usr: str) -> str:
    """Menu em carrossel horizontal; no celular, deslize os ícones para os lados."""
    pode_lancar = _perfil_pode_editar(perfil_usr)
    abas = [
        ("inicio", "Início", "home"),
        ("extrato", "Extrato", "receipt_long"),
    ]
    if pode_lancar:
        abas.append(("lancar", "Lançar", "add_circle"))
    abas.extend([
        ("analises", "Análises", "analytics"),
        ("cartoes", "Cartões", "credit_card"),
        ("metas", "Metas", "savings"),
        ("categorias", "Categorias", "category"),
        ("depara", "Regras", "rule"),
        ("membros", "Família", "groups"),
        ("conta", "Conta", "manage_accounts"),
        ("mais", "Mais", "apps"),
    ])

    ativo = st.session_state.get("tela_ativa", "inicio")
    if ativo not in TELAS_VALIDAS or (ativo == "lancar" and not pode_lancar):
        ativo = "inicio"
        st.session_state["tela_ativa"] = ativo

    with st.container(key="bottomnav"):
        cols = st.columns(len(abas), gap="small")
        for col, (chave, rotulo, icone) in zip(cols, abas):
            with col:
                st.button(
                    rotulo,
                    icon=f":material/{icone}:",
                    key=f"nav_{chave}",
                    type="primary" if ativo == chave else "secondary",
                    use_container_width=True,
                    on_click=_definir_tela,
                    args=(chave,),
                    help=f"Abrir módulo: {rotulo}",
                )
    return ativo


def renderizar_botao_voltar_mais():
    with st.container(key="voltar"):
        st.button("Mais", icon=":material/arrow_back:", key="btn_voltar_mais", on_click=_definir_tela, args=("mais",))


def renderizar_lista_rankeada_mobills(
    df_agrupado: pd.DataFrame,
    col_nome: str,
    total_geral: float,
    ocultar: bool,
    modo: str = "categoria",
    mapa_inst_contas: dict[str, str] | None = None,
):
    linhas_html = ['<div class="mb-rank-list">']
    for idx, r in df_agrupado.iterrows():
        nome_raw = str(r[col_nome])
        nome_safe = html.escape(nome_raw)
        valor = float(r["valor"])
        qtd = int(r["qtd"]) if "qtd" in r else 0
        pct = (valor / total_geral * 100) if total_geral > 0 else 0.0
        cor_ciclo = MOBILLS_PALETTE[idx % len(MOBILLS_PALETTE)]

        if modo == "categoria":
            icone, cor_cat, _ = CATEGORIA_STYLE.get(nome_raw, ("📌", cor_ciclo, "#F4E9FC"))
            avatar_html = f'<div class="mb-rank-circle" style="background: {cor_cat};">{icone}</div>'
            subtitulo = f"Porcentagem • {qtd} lanç." if qtd > 0 else "Porcentagem"
        elif modo == "conta":
            inst = (mapa_inst_contas or {}).get(nome_raw.lower(), inferir_instituicao_por_nome(nome_raw))
            logo_uri, _ = gerar_logo_instituicao_uri(inst)
            avatar_html = f'<img src="{logo_uri}" class="mb-bank-img" alt="{html.escape(inst)}"/>'
            subtitulo = f"{html.escape(inst)} • {qtd} lanç."
        else:
            icone = "👤"
            avatar_html = f'<div class="mb-rank-circle" style="background: {cor_ciclo};">{icone}</div>'
            subtitulo = f"Membro • {qtd} lanç."

        linhas_html.append(
            f"""
            <div class="mb-rank-row">
                <div class="mb-rank-left">
                    {avatar_html}
                    <div style="min-width:0;">
                        <div class="mb-rank-title">{nome_safe}</div>
                        <div class="mb-rank-sub">{subtitulo}</div>
                    </div>
                </div>
                <div class="mb-rank-right">
                    <div class="mb-rank-val">{formatar_brl(valor, ocultar)}</div>
                    <div class="mb-rank-pct">{formatar_pct_br(pct)}</div>
                </div>
            </div>
            """
        )
    linhas_html.append("</div>")
    st.markdown("".join(linhas_html), unsafe_allow_html=True)


def renderizar_cartoes_credito_mobills(
    df_cartoes: pd.DataFrame,
    df_desp_mes: pd.DataFrame,
    mes_sel: str,
    titular_sel: str,
    ocultar: bool,
):
    if df_cartoes.empty:
        st.caption("Cadastre os cartões da família em **Mais › Cartões de crédito** para acompanhar limite e fechamento.")
        return

    df_c = df_cartoes.copy()
    if titular_sel != "Todos":
        df_c = df_c[df_c["titular"].isin([titular_sel, "Família / Casa"])]

    if df_c.empty:
        st.caption("Nenhum cartão vinculado a este membro.")
        return

    hoje = date.today()
    mes_corrente = hoje.strftime("%Y-%m")
    blocos = []

    for _, rc in df_c.iterrows():
        nome_cartao = str(rc["cartao"]).strip()
        inst_cartao = str(rc.get("instituicao", "") or "").strip() or inferir_instituicao_por_nome(nome_cartao)
        logo_uri, _ = gerar_logo_instituicao_uri(inst_cartao)
        tit_cartao = str(rc["titular"]).strip()
        limite_tot = float(rc["limite_total"])
        dia_fech = int(rc["dia_fechamento"])
        dia_venc = int(rc["dia_vencimento"])

        fatura_atual = df_desp_mes[
            df_desp_mes["conta"].astype(str).str.strip().str.lower() == nome_cartao.lower()
        ]["valor"].sum()

        disponivel = limite_tot - fatura_atual
        pct_uso = (fatura_atual / limite_tot * 100) if limite_tot > 0 else 0.0
        largura = min(pct_uso, 100.0)

        if pct_uso >= 90:
            cor_barra = "#E5484D"
        elif pct_uso >= 70:
            cor_barra = "#F59E0B"
        else:
            cor_barra = "#820AD1"

        if mes_sel < mes_corrente:
            status_cls, status_txt = "closed", "Fatura fechada"
        elif mes_sel > mes_corrente:
            status_cls, status_txt = "open", "Fatura futura"
        else:
            if hoje.day < dia_fech:
                status_cls, status_txt = "open", "Fatura aberta"
            elif hoje.day == dia_fech:
                status_cls, status_txt = "today", "Fecha hoje"
            else:
                status_cls, status_txt = "closed", "Fatura fechada"

        blocos.append(
            f"""
            <div class="mb-cc-item">
                <div class="mb-cc-top">
                    <div class="mb-cc-left">
                        <img src="{logo_uri}" class="mb-bank-img" alt="{html.escape(inst_cartao)}"/>
                        <div style="min-width:0;">
                            <div class="mb-cc-name">{html.escape(nome_cartao)} <span style="font-weight:500; font-size:0.74rem; opacity:0.78;">({html.escape(tit_cartao)})</span></div>
                            <div class="mb-cc-dates">{html.escape(inst_cartao)} • Fecha dia {dia_fech:02d} • Vence dia {dia_venc:02d}</div>
                        </div>
                    </div>
                    <span class="mb-cc-status {status_cls}">{status_txt}</span>
                </div>
                <div class="mb-progress-bg">
                    <div class="mb-progress-bar" style="width: {largura:.1f}%; background: {cor_barra};"></div>
                </div>
                <div class="mb-cc-nums">
                    <span>Fatura: <strong>{formatar_brl(fatura_atual, ocultar)}</strong> ({pct_uso:.1f}%)</span>
                    <span>Disponível: <strong>{formatar_brl(disponivel, ocultar)}</strong></span>
                </div>
            </div>
            """
        )
    st.markdown("".join(blocos), unsafe_allow_html=True)


def renderizar_planejamento_mobills(comp_df: pd.DataFrame, ocultar: bool):
    blocos = []
    for _, r in comp_df.iterrows():
        cat_raw = str(r["categoria"])
        cat = html.escape(cat_raw)
        icone, cor_cat, bg_cat = CATEGORIA_STYLE.get(cat_raw, ("📌", "#820AD1", "#F4E9FC"))
        orc = float(r["Orçado"])
        real = float(r["Realizado"])
        saldo_orc = float(r["Saldo_Orc"])
        pct = float(r["Pct_Uso"])
        largura = min(pct, 100.0)

        if orc <= 0:
            cor_barra = "#A93DEB"
            sub_txt = "Sem limite definido"
        elif pct > 100:
            cor_barra = "#E5484D"
            sub_txt = f"Excedeu {formatar_brl(abs(saldo_orc), ocultar)}"
        elif pct >= 80:
            cor_barra = "#F59E0B"
            sub_txt = f"Restam {formatar_brl(saldo_orc, ocultar)} ({pct:.0f}%)"
        else:
            cor_barra = "#12A66A"
            sub_txt = f"Restam {formatar_brl(saldo_orc, ocultar)} ({pct:.0f}%)"

        blocos.append(
            f"""
            <div class="mb-budget-item">
                <div class="mb-budget-head">
                    <div class="mb-budget-cat-left">
                        <div class="mb-budget-circle" style="background: {bg_cat}; color: {cor_cat};">{icone}</div>
                        <div class="mb-budget-title">{cat}</div>
                    </div>
                    <div class="mb-budget-right">
                        <div class="mb-budget-spent">{formatar_brl(real, ocultar)} <span style="font-weight:500; opacity:0.75;">de {formatar_brl(orc, ocultar)}</span></div>
                        <div class="mb-budget-rem">{sub_txt}</div>
                    </div>
                </div>
                <div class="mb-progress-bg">
                    <div class="mb-progress-bar" style="width: {largura:.1f}%; background: {cor_barra};"></div>
                </div>
            </div>
            """
        )
    st.markdown("".join(blocos), unsafe_allow_html=True)


def renderizar_bloco_grafico_mobills(
    df_lanc: pd.DataFrame,
    df_desp: pd.DataFrame,
    mes_sel: str,
    meses_disponiveis: list[str],
    idx_mes: int,
    titular_sel: str,
    conta_sel: str,
    despesas: float,
    ocultar_valores: bool,
    modo_escuro: bool,
    mapa_inst_contas: dict[str, str],
):
    with cartao():
        visao_grafico = seletor_pilulas(
            "Visão do Gráfico",
            ["Despesas por categoria", "Despesas por conta", "Por membro", "Evolução"],
            "Despesas por categoria",
            key="mobills_visao_grafico",
        )

        c_prev, c_mid, c_next = st.columns([0.8, 3, 0.8])
        with c_prev:
            st.markdown('<span class="mb-month-nav"></span>', unsafe_allow_html=True)
            if st.button("◀", key="mes_prev_btn", disabled=(idx_mes >= len(meses_disponiveis) - 1)):
                st.session_state["mes_sel_painel"] = meses_disponiveis[idx_mes + 1]
                st.rerun()
        with c_mid:
            st.markdown(
                f'<div class="mb-month-label">{html.escape(formatar_mes_extenso(mes_sel))}</div>',
                unsafe_allow_html=True,
            )
        with c_next:
            if st.button("▶", key="mes_next_btn", disabled=(idx_mes <= 0)):
                st.session_state["mes_sel_painel"] = meses_disponiveis[idx_mes - 1]
                st.rerun()

        if visao_grafico == "Evolução":
            df_evo = df_lanc.copy()
            if titular_sel != "Todos":
                df_evo = df_evo[df_evo["titular"] == titular_sel]
            if conta_sel != "Todas":
                df_evo = df_evo[df_evo["conta"] == conta_sel]
            evo_grp = df_evo.groupby(["mes_ref", "tipo"], as_index=False)["valor"].sum()
            if evo_grp.empty:
                st.info("Sem dados históricos para exibir evolução.")
            else:
                fig_evo = px.bar(
                    evo_grp,
                    x="mes_ref",
                    y="valor",
                    color="tipo",
                    barmode="group",
                    color_discrete_map={"Receita": "#12A66A", "Despesa": "#E5484D"},
                )
                fig_evo.update_traces(marker_line_width=0)
                fig_evo.update_layout(
                    xaxis_title="",
                    yaxis_title="",
                    legend_title="",
                    yaxis=dict(showticklabels=not ocultar_valores),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                aplicar_tema_plotly_sem_animacao(fig_evo, dark_mode=modo_escuro, altura=280)
                st.plotly_chart(fig_evo, use_container_width=True, config=PLOTLY_CONFIG, key="chart_evo_mobills")
        else:
            if df_desp.empty:
                st.info(f"Nenhuma despesa registrada em {formatar_mes_extenso(mes_sel)}.")
            else:
                if visao_grafico == "Despesas por categoria":
                    col_grp, modo_lista = "categoria", "categoria"
                elif visao_grafico == "Despesas por conta":
                    col_grp, modo_lista = "conta", "conta"
                else:
                    col_grp, modo_lista = "titular", "membro"

                resumo_grp = (
                    df_desp.groupby(col_grp, as_index=False)
                    .agg(valor=("valor", "sum"), qtd=("id_transacao", "count"))
                    .sort_values("valor", ascending=False)
                    .reset_index(drop=True)
                )

                cores_fatias = [
                    CATEGORIA_STYLE.get(str(v), ("📌", MOBILLS_PALETTE[i % len(MOBILLS_PALETTE)], "#F4E9FC"))[1]
                    if modo_lista == "categoria"
                    else MOBILLS_PALETTE[i % len(MOBILLS_PALETTE)]
                    for i, v in enumerate(resumo_grp[col_grp])
                ]

                fig_donut = px.pie(
                    resumo_grp,
                    values="valor",
                    names=col_grp,
                    hole=0.68,
                    color_discrete_sequence=cores_fatias,
                )
                borda_donut = "#171426" if modo_escuro else "#FFFFFF"
                cor_sub_donut = "#A5B4FC" if modo_escuro else "#64748B"
                fig_donut.update_traces(
                    textinfo="none",
                    sort=False,
                    marker=dict(line=dict(color=borda_donut, width=2)),
                )
                total_centro = "•••••" if ocultar_valores else formatar_brl(despesas)
                fig_donut.update_layout(
                    showlegend=False,
                    annotations=[
                        dict(
                            text=f"<span style='font-size:12px;color:{cor_sub_donut}'>Total</span><br><b>{total_centro}</b>",
                            x=0.5,
                            y=0.5,
                            font_size=14,
                            showarrow=False,
                        )
                    ],
                )
                aplicar_tema_plotly_sem_animacao(fig_donut, dark_mode=modo_escuro, altura=245)
                st.plotly_chart(fig_donut, use_container_width=True, config=PLOTLY_CONFIG, key=f"donut_{modo_lista}")

                renderizar_lista_rankeada_mobills(
                    resumo_grp,
                    col_nome=col_grp,
                    total_geral=despesas,
                    ocultar=ocultar_valores,
                    modo=modo_lista,
                    mapa_inst_contas=mapa_inst_contas,
                )


def renderizar_blocos_cartoes_e_metas(
    df_cartoes: pd.DataFrame,
    df_desp: pd.DataFrame,
    df_orc: pd.DataFrame,
    mes_sel: str,
    titular_sel: str,
    ocultar_valores: bool,
):
    with cartao():
        limite_global = df_cartoes["limite_total"].sum() if not df_cartoes.empty else 0.0
        badge_lim = f"Limite: {formatar_brl(limite_global, ocultar_valores)}" if limite_global > 0 else "Limites"
        st.markdown(
            f'<div class="mb-card-header"><span class="mb-card-title">Cartões de Crédito</span>'
            f'<span class="mb-card-badge">{badge_lim}</span></div>',
            unsafe_allow_html=True,
        )
        renderizar_cartoes_credito_mobills(df_cartoes, df_desp, mes_sel, titular_sel, ocultar_valores)

    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Planejamento Mensal</span>'
            '<span class="mb-card-badge">Metas</span></div>',
            unsafe_allow_html=True,
        )
        if df_desp.empty:
            st.caption("Sem despesas registradas neste mês para comparar com o orçamento.")
        else:
            real_cat = df_desp.groupby("categoria", as_index=False)["valor"].sum().rename(columns={"valor": "Realizado"})
            orc_cat = df_orc.groupby("categoria", as_index=False)["limite_mensal"].sum().rename(columns={"limite_mensal": "Orçado"})
            comp_df = pd.merge(orc_cat, real_cat, on="categoria", how="outer").fillna(0.0)
            comp_df["Saldo_Orc"] = comp_df["Orçado"] - comp_df["Realizado"]
            comp_df["Pct_Uso"] = comp_df.apply(
                lambda r: (r["Realizado"] / r["Orçado"] * 100) if r["Orçado"] > 0 else (100.0 if r["Realizado"] > 0 else 0.0),
                axis=1,
            )
            comp_df = comp_df.sort_values(["Pct_Uso", "Realizado"], ascending=[False, False])
            renderizar_planejamento_mobills(comp_df.head(5), ocultar_valores)
            if len(comp_df) > 5:
                with st.expander(f"Ver todas as {len(comp_df)} categorias"):
                    renderizar_planejamento_mobills(comp_df.iloc[5:], ocultar_valores)


def renderizar_secao_cartoes(
    df_cartoes: pd.DataFrame,
    lista_titulares: list[str],
    ocultar_valores: bool,
    somente_leitura: bool = False,
):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Cartões de Crédito</span>'
            '</div>',
            unsafe_allow_html=True,
        )

        if not df_cartoes.empty:
            for idx_c, rc in df_cartoes.iterrows():
                nome_c = str(rc["cartao"]).strip()
                inst_c = str(rc.get("instituicao", "") or "").strip() or inferir_instituicao_por_nome(nome_c)
                logo_c_uri, _ = gerar_logo_instituicao_uri(inst_c)
                tit_c = str(rc["titular"]).strip()
                lim_c = float(rc["limite_total"])
                fech_c = int(rc["dia_fechamento"])
                venc_c = int(rc["dia_vencimento"])

                if somente_leitura:
                    st.markdown(
                        f"""
                        <div style="display:flex; align-items:center; gap:10px; padding:6px 0; border-bottom:1px solid var(--mobills-row-line);">
                            <img src="{logo_c_uri}" class="mb-bank-img" alt="{html.escape(inst_c)}"/>
                            <div style="min-width:0;">
                                <div class="mb-cc-name">{html.escape(nome_c)} • <span style="font-weight:600; opacity:0.8;">{html.escape(inst_c)}</span></div>
                                <div class="mb-cc-dates">👤 {html.escape(tit_c)} • Limite: {formatar_brl(lim_c, ocultar_valores)} • Fecha {fech_c:02d} / Vence {venc_c:02d}</div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    c_info, c_edit, c_del = st.columns([3.8, 0.9, 1.0])
                    with c_info:
                        st.markdown(
                            f"""
                            <span class="mb-inline-row"></span>
                            <div style="display:flex; align-items:center; gap:10px; padding:4px 0;">
                                <img src="{logo_c_uri}" class="mb-bank-img" alt="{html.escape(inst_c)}"/>
                                <div style="min-width:0;">
                                    <div class="mb-cc-name">{html.escape(nome_c)} • <span style="font-weight:600; opacity:0.8;">{html.escape(inst_c)}</span></div>
                                    <div class="mb-cc-dates">👤 {html.escape(tit_c)} • Limite: {formatar_brl(lim_c, ocultar_valores)} • Fecha {fech_c:02d} / Vence {venc_c:02d}</div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with c_edit:
                        if st.button("✏️", key=f"edit_cartao_btn_{idx_c}", help=f"Editar {nome_c}"):
                            st.session_state["edit_cartao_idx"] = idx_c
                            st.rerun()
                    with c_del:
                        if st.button("🗑️", key=f"del_cartao_btn_{idx_c}", help=f"Excluir {nome_c}"):
                            df_cartoes_rest = df_cartoes.drop(index=idx_c).reset_index(drop=True)
                            salvar_cartoes_tabela(df_cartoes_rest)
                            if st.session_state.get("edit_cartao_idx") == idx_c:
                                st.session_state.pop("edit_cartao_idx", None)
                            st.session_state["feedback_operacao"] = f"Cartão '{nome_c}' excluído!"
                            st.rerun()

        if somente_leitura:
            st.caption("Seu perfil está em modo Visualizador. Peça ao Administrador para criar, editar ou excluir cartões.")
            return

        idx_ed_c = st.session_state.get("edit_cartao_idx")
        em_edicao_c = idx_ed_c is not None and not df_cartoes.empty and idx_ed_c in df_cartoes.index
        row_ed_c = df_cartoes.loc[idx_ed_c] if em_edicao_c else None

        titulo_form_c = (
            f"✏️ Editando Cartão: {row_ed_c['cartao']}"
            if em_edicao_c
            else "➕ Novo Cartão de Crédito"
        )

        with st.expander(titulo_form_c, expanded=(em_edicao_c or df_cartoes.empty)):
            cc1, cc2 = st.columns([1.4, 1])
            nome_init = str(row_ed_c["cartao"]).strip() if em_edicao_c else ""
            with cc1:
                novo_cartao_nome = st.text_input(
                    "Nome do Cartão / Conta (igual ao extrato)",
                    value=nome_init,
                    placeholder="Ex: Itaú Personalité, Nubank",
                    key="cfg_add_cc_nome",
                )
            with cc2:
                inst_init = (
                    str(row_ed_c.get("instituicao", "") or "").strip() or inferir_instituicao_por_nome(nome_init)
                    if em_edicao_c
                    else (inferir_instituicao_por_nome(novo_cartao_nome) if novo_cartao_nome.strip() else "Itaú")
                )
                idx_inst = LISTA_INSTITUICOES.index(inst_init) if inst_init in LISTA_INSTITUICOES else 0
                nova_cc_inst = st.selectbox("Instituição Financeira", LISTA_INSTITUICOES, index=idx_inst, key="cfg_add_cc_inst")

            cc3, cc4, cc5, cc6 = st.columns([1.3, 1.2, 0.8, 0.8])
            with cc3:
                tit_init = str(row_ed_c["titular"]).strip() if em_edicao_c else lista_titulares[0]
                idx_t = lista_titulares.index(tit_init) if tit_init in lista_titulares else 0
                novo_cc_tit = st.selectbox("Titular do Cartão", lista_titulares, index=idx_t, key="cfg_add_cc_tit")
            with cc4:
                lim_init = float(row_ed_c["limite_total"]) if em_edicao_c else 5000.0
                novo_cc_lim = st.number_input("Limite Total (R$)", min_value=0.0, value=lim_init, step=500.0, format="%.2f", key="cfg_add_cc_lim")
            with cc5:
                fech_init = int(row_ed_c["dia_fechamento"]) if em_edicao_c else 4
                novo_cc_fech = st.number_input("Dia Fech.", min_value=1, max_value=31, value=fech_init, step=1, key="cfg_add_cc_fech")
            with cc6:
                venc_init = int(row_ed_c["dia_vencimento"]) if em_edicao_c else 11
                novo_cc_venc = st.number_input("Dia Venc.", min_value=1, max_value=31, value=venc_init, step=1, key="cfg_add_cc_venc")

            b_c1, b_c2 = st.columns([2, 1]) if em_edicao_c else [st.container(), None]
            with b_c1:
                if st.button("Salvar Cartão", type="primary", use_container_width=True, key="cfg_btn_add_cc"):
                    if not novo_cartao_nome.strip():
                        st.warning("Informe o nome do cartão.")
                    else:
                        nome_limpo = novo_cartao_nome.strip()
                        df_base_cc = df_cartoes.copy() if not df_cartoes.empty else pd.DataFrame()
                        if em_edicao_c and not df_base_cc.empty:
                            df_base_cc = df_base_cc.drop(index=idx_ed_c)
                        if not df_base_cc.empty and "cartao" in df_base_cc.columns:
                            df_base_cc = df_base_cc[df_base_cc["cartao"].astype(str).str.lower() != nome_limpo.lower()]
                        novo_row_cc = pd.DataFrame([{
                            "cartao": nome_limpo,
                            "instituicao": nova_cc_inst,
                            "titular": novo_cc_tit,
                            "limite_total": float(novo_cc_lim),
                            "dia_fechamento": int(novo_cc_fech),
                            "dia_vencimento": int(novo_cc_venc),
                        }])
                        salvar_cartoes_tabela(pd.concat([df_base_cc, novo_row_cc], ignore_index=True))
                        st.session_state.pop("edit_cartao_idx", None)
                        st.session_state["feedback_operacao"] = f"Cartão '{nome_limpo}' salvo!"
                        st.rerun()
            if em_edicao_c and b_c2 is not None:
                with b_c2:
                    if st.button("Cancelar", use_container_width=True, key="cfg_btn_cancel_cc"):
                        st.session_state.pop("edit_cartao_idx", None)
                        st.rerun()


def renderizar_secao_metas(
    df_orc: pd.DataFrame,
    lista_categorias: list[str],
    mapa_cats: dict[str, list[str]],
    ocultar_valores: bool,
    somente_leitura: bool = False,
):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Planejamento & Metas Mensais</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        if not df_orc.empty:
            for idx_o, ro in df_orc.iterrows():
                cat_o = str(ro["categoria"]).strip()
                sub_o = str(ro.get("subcategoria", "Geral") or "Geral").strip()
                lim_o = float(ro["limite_mensal"])
                if somente_leitura:
                    st.markdown(
                        f'<div style="padding:6px 2px; border-bottom:1px solid var(--mobills-row-line);">'
                        f'<strong>{html.escape(cat_o)}</strong> › {html.escape(sub_o)}: '
                        f'<strong>{formatar_brl(lim_o, ocultar_valores)}</strong></div>',
                        unsafe_allow_html=True,
                    )
                else:
                    co1, co2, co3 = st.columns([3.8, 0.9, 1.0])
                    with co1:
                        st.markdown(
                            f'<span class="mb-inline-row"></span>'
                            f'<div style="padding:5px 2px;"><strong>{html.escape(cat_o)}</strong> › {html.escape(sub_o)}: '
                            f'<strong>{formatar_brl(lim_o, ocultar_valores)}</strong></div>',
                            unsafe_allow_html=True,
                        )
                    with co2:
                        if st.button("✏️", key=f"edit_orc_btn_{idx_o}", help=f"Editar meta {cat_o}"):
                            st.session_state["edit_orc_idx"] = idx_o
                            st.rerun()
                    with co3:
                        if st.button("🗑️", key=f"del_orc_btn_{idx_o}", help=f"Excluir meta {cat_o}"):
                            salvar_orcamento_tabela(df_orc.drop(index=idx_o).reset_index(drop=True))
                            if st.session_state.get("edit_orc_idx") == idx_o:
                                st.session_state.pop("edit_orc_idx", None)
                            st.session_state["feedback_operacao"] = f"Meta de '{cat_o}' excluída!"
                            st.rerun()
        else:
            st.caption("Nenhuma meta mensal cadastrada ainda.")

        if somente_leitura:
            st.caption("Seu perfil está em modo Visualizador. Peça ao Administrador para criar, editar ou excluir metas.")
            return

        idx_ed_o = st.session_state.get("edit_orc_idx")
        em_edicao_o = idx_ed_o is not None and not df_orc.empty and idx_ed_o in df_orc.index
        row_ed_o = df_orc.loc[idx_ed_o] if em_edicao_o else None

        with st.expander(
            f"✏️ Editando Meta: {row_ed_o['categoria']}" if em_edicao_o else "➕ Nova Meta Mensal",
            expanded=(em_edicao_o or df_orc.empty),
        ):
            oc1, oc2, oc3 = st.columns([1.3, 1.1, 1])
            with oc1:
                cat_init = str(row_ed_o["categoria"]).strip() if em_edicao_o else lista_categorias[0]
                idx_cat_o = lista_categorias.index(cat_init) if cat_init in lista_categorias else 0
                orc_cat_sel = st.selectbox("Categoria", lista_categorias, index=idx_cat_o, key="cfg_orc_cat")
            with oc2:
                subs_o = mapa_cats.get(orc_cat_sel, ["Geral"])
                sub_init = str(row_ed_o.get("subcategoria", "Geral") or "Geral").strip() if em_edicao_o else subs_o[0]
                idx_sub_o = subs_o.index(sub_init) if sub_init in subs_o else 0
                orc_sub_sel = st.selectbox("Subcategoria", subs_o, index=idx_sub_o, key="cfg_orc_sub")
            with oc3:
                lim_o_init = float(row_ed_o["limite_mensal"]) if em_edicao_o else 1000.0
                orc_lim_val = st.number_input("Limite Mensal (R$)", min_value=0.0, value=lim_o_init, step=100.0, format="%.2f", key="cfg_orc_lim")

            b_o1, b_o2 = st.columns([2, 1]) if em_edicao_o else [st.container(), None]
            with b_o1:
                if st.button("Salvar Meta", type="primary", use_container_width=True, key="cfg_btn_add_orc"):
                    df_o_base = df_orc.copy() if not df_orc.empty else pd.DataFrame()
                    if em_edicao_o and not df_o_base.empty:
                        df_o_base = df_o_base.drop(index=idx_ed_o)
                    if not df_o_base.empty:
                        df_o_base = df_o_base[
                            ~((df_o_base["categoria"] == orc_cat_sel) & (df_o_base["subcategoria"] == orc_sub_sel))
                        ]
                    df_o_comb = pd.concat(
                        [df_o_base, pd.DataFrame([{"categoria": orc_cat_sel, "subcategoria": orc_sub_sel, "limite_mensal": float(orc_lim_val)}])],
                        ignore_index=True,
                    )
                    salvar_orcamento_tabela(df_o_comb)
                    st.session_state.pop("edit_orc_idx", None)
                    st.session_state["feedback_operacao"] = f"Meta de '{orc_cat_sel}' salva!"
                    st.rerun()
            if em_edicao_o and b_o2 is not None:
                with b_o2:
                    if st.button("Cancelar", use_container_width=True, key="cfg_btn_cancel_orc"):
                        st.session_state.pop("edit_orc_idx", None)
                        st.rerun()


def renderizar_secao_categorias(
    df_cat: pd.DataFrame,
    somente_leitura: bool = False,
):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Categorias e Subcategorias</span>'
            '</div>',
            unsafe_allow_html=True,
        )

        df_cat_vis = df_cat.copy() if not df_cat.empty else pd.DataFrame(columns=["categoria", "subcategoria", "tipo"])
        if not df_cat_vis.empty:
            fc1, fc2 = st.columns([2, 1])
            with fc1:
                filtro_cat_txt = st.text_input(
                    "Buscar categoria ou subcategoria",
                    placeholder="Ex: Alimentação, Supermercado, Lazer...",
                    key="cfg_filtro_cat_txt",
                ).strip().lower()
            with fc2:
                filtro_cat_tipo = st.selectbox(
                    "Filtrar por natureza",
                    ["Todas", "Despesa", "Receita"],
                    key="cfg_filtro_cat_tipo",
                )

            if filtro_cat_txt:
                mask_txt = (
                    df_cat_vis["categoria"].astype(str).str.lower().str.contains(filtro_cat_txt, na=False)
                    | df_cat_vis["subcategoria"].astype(str).str.lower().str.contains(filtro_cat_txt, na=False)
                )
                df_cat_vis = df_cat_vis[mask_txt]
            if filtro_cat_tipo != "Todas" and "tipo" in df_cat_vis.columns:
                df_cat_vis = df_cat_vis[df_cat_vis["tipo"].astype(str).str.strip() == filtro_cat_tipo]

            st.caption(f"Exibindo {len(df_cat_vis)} de {len(df_cat)} item(ns).")

            for idx_ct, rct in df_cat_vis.iterrows():
                cat_val = str(rct.get("categoria", "") or "").strip()
                sub_val = str(rct.get("subcategoria", "Geral") or "Geral").strip()
                tipo_val = str(rct.get("tipo", "Despesa") or "Despesa").strip()
                if not cat_val:
                    continue

                if somente_leitura:
                    st.markdown(
                        f'<div style="padding:5px 2px; border-bottom:1px solid var(--mobills-row-line);">'
                        f'<strong>{html.escape(cat_val)}</strong> › {html.escape(sub_val)} '
                        f'<span style="font-size:0.75rem; opacity:0.75;">({html.escape(tipo_val)})</span></div>',
                        unsafe_allow_html=True,
                    )
                else:
                    cc_l, cc_e, cc_d = st.columns([3.8, 0.9, 1.0])
                    with cc_l:
                        st.markdown(
                            f'<span class="mb-inline-row"></span>'
                            f'<div style="padding:5px 2px;"><strong>{html.escape(cat_val)}</strong> › {html.escape(sub_val)} '
                            f'<span style="font-size:0.75rem; opacity:0.75;">({html.escape(tipo_val)})</span></div>',
                            unsafe_allow_html=True,
                        )
                    with cc_e:
                        if st.button("✏️", key=f"edit_cat_btn_{idx_ct}", help=f"Editar {cat_val} › {sub_val}"):
                            st.session_state["edit_cat_idx"] = idx_ct
                            st.rerun()
                    with cc_d:
                        if st.button("🗑️", key=f"del_cat_btn_{idx_ct}", help=f"Excluir {cat_val} › {sub_val}"):
                            salvar_categorias_tabela(df_cat.drop(index=idx_ct).reset_index(drop=True))
                            if st.session_state.get("edit_cat_idx") == idx_ct:
                                st.session_state.pop("edit_cat_idx", None)
                            st.session_state["feedback_operacao"] = f"Categoria '{cat_val} › {sub_val}' excluída!"
                            st.rerun()

        if somente_leitura:
            st.caption("Seu perfil está em modo Visualizador.")
            return

        idx_ed_ct = st.session_state.get("edit_cat_idx")
        em_edicao_ct = idx_ed_ct is not None and not df_cat.empty and idx_ed_ct in df_cat.index
        row_ed_ct = df_cat.loc[idx_ed_ct] if em_edicao_ct else None

        with st.expander(
            f"✏️ Editando Categoria: {row_ed_ct['categoria']}" if em_edicao_ct else "➕ Nova Categoria / Subcategoria",
            expanded=em_edicao_ct,
        ):
            c_cfg1, c_cfg2, c_cfg3 = st.columns([1.4, 1.4, 1])
            with c_cfg1:
                cat_nova = st.text_input(
                    "Nome da Categoria",
                    value=str(row_ed_ct["categoria"]).strip() if em_edicao_ct else "",
                    placeholder="Ex: Lazer, Investimentos...",
                    key="cfg_nova_categoria",
                )
            with c_cfg2:
                sub_nova = st.text_input(
                    "Nome da Subcategoria",
                    value=str(row_ed_ct.get("subcategoria", "Geral") or "Geral").strip() if em_edicao_ct else "",
                    placeholder="Ex: Cinema, Renda Fixa...",
                    key="cfg_nova_subcategoria",
                )
            with c_cfg3:
                tipos_cat = ["Despesa", "Receita"]
                t_init = str(row_ed_ct.get("tipo", "Despesa") or "Despesa").strip() if em_edicao_ct else "Despesa"
                idx_tp = tipos_cat.index(t_init) if t_init in tipos_cat else 0
                tipo_novo = st.selectbox("Natureza", tipos_cat, index=idx_tp, key="cfg_natureza_nova")

            b_ct1, b_ct2 = st.columns([2, 1]) if em_edicao_ct else [st.container(), None]
            with b_ct1:
                if st.button("Salvar Categoria / Subcategoria", type="primary", use_container_width=True, key="cfg_salvar_cat_btn"):
                    if not cat_nova.strip():
                        st.warning("Digite o nome da categoria.")
                    else:
                        if em_edicao_ct:
                            df_ct_mod = df_cat.copy()
                            df_ct_mod.at[idx_ed_ct, "categoria"] = cat_nova.strip()
                            df_ct_mod.at[idx_ed_ct, "subcategoria"] = sub_nova.strip() or "Geral"
                            df_ct_mod.at[idx_ed_ct, "tipo"] = tipo_novo
                            salvar_categorias_tabela(df_ct_mod)
                            st.session_state.pop("edit_cat_idx", None)
                        else:
                            adicionar_categoria_subcategoria(cat_nova, sub_nova, tipo_novo)
                        st.session_state["feedback_operacao"] = f"Categoria '{cat_nova.strip()}' salva!"
                        st.rerun()
            if em_edicao_ct and b_ct2 is not None:
                with b_ct2:
                    if st.button("Cancelar", use_container_width=True, key="cfg_btn_cancel_cat"):
                        st.session_state.pop("edit_cat_idx", None)
                        st.rerun()


def renderizar_secao_depara(
    df_regras: pd.DataFrame,
    lista_categorias: list[str],
    mapa_cats: dict[str, list[str]],
    somente_leitura: bool = False,
):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Regras Automáticas (De-Para)</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        if not df_regras.empty:
            fr1, fr2 = st.columns([2, 1])
            with fr1:
                filtro_reg_txt = st.text_input(
                    "Buscar palavra-chave ou destino",
                    placeholder="Ex: UBER, MINATEL, Alimentação...",
                    key="cfg_filtro_reg_txt",
                ).strip().lower()
            with fr2:
                cats_filtro_r = ["Todas"] + sorted(df_regras["categoria"].dropna().astype(str).unique().tolist())
                filtro_reg_cat = st.selectbox("Categoria destino", cats_filtro_r, key="cfg_filtro_reg_cat")

            df_reg_vis = df_regras.copy()
            if filtro_reg_txt:
                mask_r = (
                    df_reg_vis["palavra_chave"].astype(str).str.lower().str.contains(filtro_reg_txt, na=False)
                    | df_reg_vis["categoria"].astype(str).str.lower().str.contains(filtro_reg_txt, na=False)
                    | df_reg_vis.get("subcategoria", pd.Series("", index=df_reg_vis.index)).astype(str).str.lower().str.contains(filtro_reg_txt, na=False)
                )
                df_reg_vis = df_reg_vis[mask_r]
            if filtro_reg_cat != "Todas":
                df_reg_vis = df_reg_vis[df_reg_vis["categoria"].astype(str).str.strip() == filtro_reg_cat]

            st.caption(f"Exibindo {len(df_reg_vis)} de {len(df_regras)} regra(s).")

            for idx_r, rr in df_reg_vis.iterrows():
                kw_r = str(rr["palavra_chave"]).strip()
                cat_r = str(rr["categoria"]).strip()
                sub_r = str(rr.get("subcategoria", "Geral") or "Geral").strip()
                if somente_leitura:
                    st.markdown(
                        f'<div style="padding:5px 2px; border-bottom:1px solid var(--mobills-row-line);">'
                        f'<code>{html.escape(kw_r)}</code> → <strong>{html.escape(cat_r)}</strong> › {html.escape(sub_r)}</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    cr1, cr2, cr3 = st.columns([3.8, 0.9, 1.0])
                    with cr1:
                        st.markdown(
                            f'<span class="mb-inline-row"></span>'
                            f'<div style="padding:4px 2px;"><code>{html.escape(kw_r)}</code> → <strong>{html.escape(cat_r)}</strong> › {html.escape(sub_r)}</div>',
                            unsafe_allow_html=True,
                        )
                    with cr2:
                        if st.button("✏️", key=f"edit_regra_btn_{idx_r}", help=f"Editar regra {kw_r}"):
                            st.session_state["edit_regra_idx"] = idx_r
                            st.rerun()
                    with cr3:
                        if st.button("🗑️", key=f"del_regra_btn_{idx_r}", help=f"Excluir regra {kw_r}"):
                            salvar_regras_tabela(df_regras.drop(index=idx_r).reset_index(drop=True))
                            if st.session_state.get("edit_regra_idx") == idx_r:
                                st.session_state.pop("edit_regra_idx", None)
                            st.session_state["feedback_operacao"] = f"Regra '{kw_r}' excluída!"
                            st.rerun()
        else:
            st.caption("Nenhuma regra automática cadastrada ainda.")

        if somente_leitura:
            st.caption("Seu perfil está em modo Visualizador.")
            return

        idx_ed_r = st.session_state.get("edit_regra_idx")
        em_edicao_r = idx_ed_r is not None and not df_regras.empty and idx_ed_r in df_regras.index
        row_ed_r = df_regras.loc[idx_ed_r] if em_edicao_r else None

        with st.expander(
            f"✏️ Editando Regra: {row_ed_r['palavra_chave']}" if em_edicao_r else "➕ Nova Regra De-Para",
            expanded=(em_edicao_r or df_regras.empty),
        ):
            r_c1, r_c2, r_c3 = st.columns([1.4, 1.2, 1.1])
            with r_c1:
                kw_in = st.text_input(
                    "Palavra-chave na descrição",
                    value=str(row_ed_r["palavra_chave"]).strip() if em_edicao_r else "",
                    placeholder="Ex: UBER, MINATEL, COFRINHO",
                    key="cfg_reg_kw",
                )
            with r_c2:
                c_r_init = str(row_ed_r["categoria"]).strip() if em_edicao_r else lista_categorias[0]
                idx_cr = lista_categorias.index(c_r_init) if c_r_init in lista_categorias else 0
                cat_r_sel = st.selectbox("Categoria destino", lista_categorias, index=idx_cr, key="cfg_reg_cat")
            with r_c3:
                subs_r = mapa_cats.get(cat_r_sel, ["Geral"])
                s_r_init = str(row_ed_r.get("subcategoria", "Geral") or "Geral").strip() if em_edicao_r else subs_r[0]
                idx_sr = subs_r.index(s_r_init) if s_r_init in subs_r else 0
                sub_r_sel = st.selectbox("Subcategoria destino", subs_r, index=idx_sr, key="cfg_reg_sub")

            b_r1, b_r2 = st.columns([2, 1]) if em_edicao_r else [st.container(), None]
            with b_r1:
                if st.button("Salvar Regra De-Para", type="primary", use_container_width=True, key="cfg_btn_save_reg"):
                    if not kw_in.strip():
                        st.warning("Informe a palavra-chave.")
                    else:
                        df_r_base = df_regras.copy() if not df_regras.empty else pd.DataFrame(columns=["palavra_chave", "categoria", "subcategoria"])
                        if em_edicao_r and not df_r_base.empty:
                            df_r_base = df_r_base.drop(index=idx_ed_r)
                        novo_r_df = pd.DataFrame([{
                            "palavra_chave": kw_in.strip().upper(),
                            "categoria": cat_r_sel,
                            "subcategoria": sub_r_sel,
                        }])
                        salvar_regras_tabela(pd.concat([df_r_base, novo_r_df], ignore_index=True))
                        st.session_state.pop("edit_regra_idx", None)
                        st.session_state["feedback_operacao"] = f"Regra '{kw_in.strip().upper()}' salva!"
                        st.rerun()
            if em_edicao_r and b_r2 is not None:
                with b_r2:
                    if st.button("Cancelar", use_container_width=True, key="cfg_btn_cancel_reg"):
                        st.session_state.pop("edit_regra_idx", None)
                        st.rerun()


def renderizar_secao_membros(
    df_membros: pd.DataFrame,
    somente_leitura: bool = False,
):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Membros da Família</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        for idx_m, rm in df_membros.iterrows():
            tit_m = str(rm["titular"]).strip()
            perf_m = str(rm.get("perfil", "Membro") or "Membro").strip()
            if somente_leitura:
                st.markdown(
                    f'<div style="padding:6px 2px; border-bottom:1px solid var(--mobills-row-line);">'
                    f'<strong>👤 {html.escape(tit_m)}</strong> ({html.escape(perf_m)})</div>',
                    unsafe_allow_html=True,
                )
            else:
                cm1, cm2, cm3 = st.columns([3.8, 0.9, 1.0])
                with cm1:
                    st.markdown(
                        f'<span class="mb-inline-row"></span>'
                        f'<div style="padding:6px 2px;"><strong>👤 {html.escape(tit_m)}</strong> '
                        f'<span style="font-size:0.78rem; opacity:0.75;">({html.escape(perf_m)})</span></div>',
                        unsafe_allow_html=True,
                    )
                with cm2:
                    if st.button("✏️", key=f"edit_membro_btn_{idx_m}", help=f"Editar membro {tit_m}"):
                        st.session_state["edit_membro_idx"] = idx_m
                        st.rerun()
                with cm3:
                    if st.button("🗑️", key=f"del_membro_btn_{idx_m}", disabled=(tit_m == "Família / Casa"), help=f"Excluir {tit_m}"):
                        salvar_membros_tabela(df_membros.drop(index=idx_m).reset_index(drop=True))
                        if st.session_state.get("edit_membro_idx") == idx_m:
                            st.session_state.pop("edit_membro_idx", None)
                        st.session_state["feedback_operacao"] = f"Membro '{tit_m}' excluído!"
                        st.rerun()

        if somente_leitura:
            st.caption("Seu perfil está em modo Visualizador.")
            return

        idx_ed_m = st.session_state.get("edit_membro_idx")
        em_edicao_m = idx_ed_m is not None and not df_membros.empty and idx_ed_m in df_membros.index
        row_ed_m = df_membros.loc[idx_ed_m] if em_edicao_m else None

        with st.expander(
            f"✏️ Editando Membro: {row_ed_m['titular']}" if em_edicao_m else "➕ Novo Membro da Família",
            expanded=em_edicao_m,
        ):
            nm1, nm2 = st.columns([1.5, 1.2])
            with nm1:
                novo_mem_nome = st.text_input(
                    "Nome do Membro",
                    value=str(row_ed_m["titular"]).strip() if em_edicao_m else "",
                    placeholder="Ex: Edriano, Luciane...",
                    key="cfg_add_mem_nome",
                )
            with nm2:
                novo_mem_perf = st.text_input(
                    "Perfil / Observação",
                    value=str(row_ed_m.get("perfil", "Responsável") or "Responsável").strip() if em_edicao_m else "Responsável",
                    key="cfg_add_mem_perf",
                )
            b_m1, b_m2 = st.columns([2, 1]) if em_edicao_m else [st.container(), None]
            with b_m1:
                if st.button("Salvar Membro", type="primary", use_container_width=True, key="cfg_btn_add_mem"):
                    if novo_mem_nome.strip():
                        if em_edicao_m:
                            df_m_mod = df_membros.copy()
                            df_m_mod.at[idx_ed_m, "titular"] = novo_mem_nome.strip()
                            df_m_mod.at[idx_ed_m, "perfil"] = novo_mem_perf.strip() or "Membro"
                            salvar_membros_tabela(df_m_mod)
                            st.session_state.pop("edit_membro_idx", None)
                        else:
                            df_m_comb = pd.concat(
                                [df_membros, pd.DataFrame([{"titular": novo_mem_nome.strip(), "perfil": novo_mem_perf.strip() or "Membro"}])],
                                ignore_index=True,
                            )
                            salvar_membros_tabela(df_m_comb)
                        st.session_state["feedback_operacao"] = f"Membro '{novo_mem_nome.strip()}' salvo!"
                        st.rerun()
            if em_edicao_m and b_m2 is not None:
                with b_m2:
                    if st.button("Cancelar", use_container_width=True, key="cfg_btn_cancel_mem"):
                        st.session_state.pop("edit_membro_idx", None)
                        st.rerun()


def renderizar_secao_alterar_propria_senha(usuario_logado: str):
    with cartao():
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">Alterar Minha Senha</span>'
            '<span class="mb-card-badge">Segurança</span></div>',
            unsafe_allow_html=True,
        )
        senha_atual = st.text_input("Senha Atual", type="password", key="self_pwd_atual")
        nova_senha = st.text_input("Nova Senha", type="password", placeholder="Mínimo 4 caracteres", key="self_pwd_nova")
        conf_nova = st.text_input("Confirmar Nova Senha", type="password", key="self_pwd_conf")

        if st.button("Atualizar Minha Senha", type="primary", use_container_width=True, key="self_pwd_btn"):
            df_u = carregar_usuarios()
            idx_list = df_u.index[df_u["usuario"] == usuario_logado].tolist()
            if not idx_list:
                st.error("Usuário não encontrado na tabela de acessos.")
            else:
                idx_u = idx_list[0]
                if df_u.at[idx_u, "senha_hash"] != gerar_hash_senha(senha_atual.strip()):
                    st.error("A senha atual informada está incorreta.")
                elif len(nova_senha.strip()) < 4:
                    st.warning("A nova senha deve ter pelo menos 4 caracteres.")
                elif nova_senha.strip() != conf_nova.strip():
                    st.warning("As novas senhas não coincidem.")
                else:
                    df_u.at[idx_u, "senha_hash"] = gerar_hash_senha(nova_senha.strip())
                    salvar_usuarios_tabela(df_u)
                    st.session_state["feedback_operacao"] = "Senha atualizada com sucesso!"
                    st.rerun()



def renderizar_inicio(
    nome_usuario: str,
    perfil_usuario: str,
    df_lanc: pd.DataFrame,
    df_cartoes: pd.DataFrame,
    df_orc: pd.DataFrame,
    ocultar_valores: bool,
    layout_celular: bool,
    mapa_inst_contas: dict[str, str],
    hora_sync: str,
):
    pode_editar = _perfil_pode_editar(perfil_usuario)

    meses_com_dados = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = datetime.now().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    if "mes_sel_painel" not in st.session_state or st.session_state["mes_sel_painel"] not in meses_disponiveis:
        ultimo_imp = st.session_state.get("ultimo_mes_importado")
        st.session_state["mes_sel_painel"] = (
            ultimo_imp if ultimo_imp in meses_disponiveis else (meses_com_dados[0] if meses_com_dados else mes_atual)
        )

    mes_sel = st.session_state["mes_sel_painel"]
    idx_mes = meses_disponiveis.index(mes_sel)
    mes_extenso = formatar_mes_extenso(mes_sel)

    # Seletor de mês
    c_m1, c_m2, c_m3 = st.columns([0.8, 3, 0.8])
    with c_m1:
        st.markdown('<span class="mb-month-nav"></span>', unsafe_allow_html=True)
        if st.button("‹", key="home_mes_prev", disabled=(idx_mes >= len(meses_disponiveis) - 1)):
            st.session_state["mes_sel_painel"] = meses_disponiveis[idx_mes + 1]
            st.rerun()
    with c_m2:
        st.markdown(f'<div class="mb-month-label">{html.escape(mes_extenso)}</div>', unsafe_allow_html=True)
    with c_m3:
        if st.button("›", key="home_mes_next", disabled=(idx_mes <= 0)):
            st.session_state["mes_sel_painel"] = meses_disponiveis[idx_mes - 1]
            st.rerun()

    # Números do mês (resultado operacional, sem resgates/transferências)
    df_mes_all = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    resgates_mes = 0.0
    transf_mes = 0.0
    if not df_mes_all.empty:
        df_mes_all["_fluxo_tipo"] = df_mes_all.apply(classificar_natureza_fluxo, axis=1)
        df_mes_op = df_mes_all[df_mes_all["_fluxo_tipo"] == "Operacional"].copy()
        resgates_mes = df_mes_all[
            (df_mes_all["tipo"] == "Receita") & (df_mes_all["_fluxo_tipo"] == "Resgate Aplicação")
        ]["valor"].sum()
        transf_mes = df_mes_all[
            (df_mes_all["tipo"] == "Despesa") & (df_mes_all["_fluxo_tipo"] == "Transferência / Aplicação")
        ]["valor"].sum()
    else:
        df_mes_op = df_mes_all.copy()

    rec_mes = df_mes_op[df_mes_op["tipo"] == "Receita"]["valor"].sum()
    desp_mes = df_mes_op[df_mes_op["tipo"] == "Despesa"]["valor"].sum()
    saldo_mes = rec_mes - desp_mes
    df_desp_op = df_mes_op[df_mes_op["tipo"] == "Despesa"].copy()
    qtd_pendentes = int((df_lanc["categoria"] == "A Classificar").sum()) if not df_lanc.empty else 0
    meta_total = float(df_orc["limite_mensal"].sum()) if not df_orc.empty else 0.0

    # 1. Cartão principal: o resultado do mês
    nao_operacional = float(resgates_mes) + float(transf_mes)
    rodape_hero = (
        f"Fora do resultado: resgates e transferências ({formatar_brl(nao_operacional, ocultar_valores)})"
        if nao_operacional > 0
        else f"Atualizado {hora_sync}"
    )
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-label">Resultado de {html.escape(mes_extenso)}</div>
            <div class="hero-value">{formatar_brl(saldo_mes, ocultar_valores)}</div>
            <div class="hero-split">
                <div class="hero-chip"><small>Entrou</small><strong>{formatar_brl(rec_mes, ocultar_valores)}</strong></div>
                <div class="hero-chip"><small>Saiu</small><strong>{formatar_brl(desp_mes, ocultar_valores)}</strong></div>
            </div>
            <div class="hero-foot">{html.escape(rodape_hero)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Mês vazio: mensagem simples e atalho para lançar
    if df_mes_all.empty:
        st.markdown(
            f'<div class="empty-state">Nenhum lançamento em {html.escape(mes_extenso)}.<br>'
            "Use as setas para ver outros meses.</div>",
            unsafe_allow_html=True,
        )
        if pode_editar:
            st.button(
                "Adicionar lançamento",
                type="primary",
                use_container_width=True,
                key="home_vazio_lancar",
                on_click=_definir_tela,
                args=("lancar",),
            )
        return

    # 2. Um único aviso, só quando há algo a fazer
    if qtd_pendentes > 0 and pode_editar:
        with cartao():
            c_txt, c_btn = st.columns([3, 1.3])
            with c_txt:
                st.markdown(
                    '<span class="mb-inline-row"></span>'
                    f'<div style="font-size:0.86rem; font-weight:600;">'
                    f'<span class="notice-dot" style="display:inline-block; margin-right:8px;"></span>'
                    f'{qtd_pendentes} lançamento(s) sem categoria</div>',
                    unsafe_allow_html=True,
                )
            with c_btn:
                st.button("Revisar", key="home_revisar", on_click=_revisar_pendencias)

    # 3. Orçamento do mês (só se houver meta definida)
    if meta_total > 0:
        pct_meta = desp_mes / meta_total * 100
        cor_meta = "#E5484D" if pct_meta > 100 else ("#F59E0B" if pct_meta >= 80 else "#820AD1")
        with cartao():
            st.markdown(
                f'<div class="mb-card-header"><span class="mb-card-title">Orçamento do mês</span>'
                f'<span class="mb-card-badge">{pct_meta:.0f}% usado</span></div>'
                f'<div class="mb-progress-bg"><div class="mb-progress-bar" '
                f'style="width:{min(pct_meta, 100):.1f}%; background:{cor_meta};"></div></div>'
                f'<div class="budget-line" style="margin-top:8px;">'
                f'<span>Gasto <strong>{formatar_brl(desp_mes, ocultar_valores)}</strong></span>'
                f'<span>Meta <strong>{formatar_brl(meta_total, ocultar_valores)}</strong></span></div>',
                unsafe_allow_html=True,
            )

    # 4. Listas: onde mais gastou e últimas movimentações
    def _bloco_top_categorias():
        st.markdown('<div class="sec-title">Onde você mais gastou</div>', unsafe_allow_html=True)
        with cartao():
            if df_desp_op.empty:
                st.caption("Nenhuma despesa registrada neste mês.")
            else:
                top_cats = (
                    df_desp_op.groupby("categoria", as_index=False)
                    .agg(valor=("valor", "sum"), qtd=("id_transacao", "count"))
                    .sort_values("valor", ascending=False)
                    .head(4)
                    .reset_index(drop=True)
                )
                renderizar_lista_rankeada_mobills(
                    top_cats,
                    col_nome="categoria",
                    total_geral=desp_mes,
                    ocultar=ocultar_valores,
                    modo="categoria",
                    mapa_inst_contas=mapa_inst_contas,
                )
        st.button(
            "Ver análises completas",
            use_container_width=True,
            key="home_ver_analises",
            on_click=_definir_tela,
            args=("analises",),
        )

    def _bloco_ultimas_movimentacoes():
        st.markdown('<div class="sec-title">Últimas movimentações</div>', unsafe_allow_html=True)
        df_rec_tx = df_mes_all.sort_values(["data", "id_transacao"], ascending=[False, False]).head(5)
        blocos_u = []
        for _, r in df_rec_tx.iterrows():
            cat = str(r["categoria"])
            icone, cor_ic, bg_ic = CATEGORIA_STYLE.get(cat, ("💳", "#820AD1", "#F4E9FC"))
            data_s = str(r["data"])[:10]
            try:
                data_br = datetime.strptime(data_s, "%Y-%m-%d").strftime("%d/%m")
            except Exception:
                data_br = data_s
            eh_rec = r["tipo"] == "Receita"
            blocos_u.append(
                f'<div class="mb-tx-card">'
                f'<div class="mb-tx-left">'
                f'<div class="mb-tx-icon" style="background:{bg_ic}; color:{cor_ic};">{icone}</div>'
                f'<div class="mb-tx-body">'
                f'<div class="mb-tx-title">{html.escape(str(r["descricao"]))}</div>'
                f'<div class="mb-tx-sub"><span>{html.escape(cat)}</span><span>• {data_br}</span></div>'
                f'</div></div>'
                f'<div class="mb-tx-val {"rec" if eh_rec else "desp"}">'
                f'{"+" if eh_rec else "-"} {formatar_brl(r["valor"], ocultar_valores)}</div>'
                f'</div>'
            )
        st.markdown("".join(blocos_u), unsafe_allow_html=True)
        st.button(
            "Ver extrato completo",
            use_container_width=True,
            key="home_ver_extrato",
            on_click=_definir_tela,
            args=("extrato",),
        )

    if layout_celular:
        _bloco_top_categorias()
        _bloco_ultimas_movimentacoes()
    else:
        col_esq, col_dir = st.columns(2)
        with col_esq:
            _bloco_top_categorias()
        with col_dir:
            _bloco_ultimas_movimentacoes()


def renderizar_hub_mais(eh_admin: bool):
    st.markdown('<div class="hub-group">Cadastros</div>', unsafe_allow_html=True)
    with st.container(key="hub_cadastros"):
        st.button("Cartões de crédito", icon=":material/credit_card:", key="hub_btn_cartoes",
                  use_container_width=True, on_click=_definir_tela, args=("cartoes",))
        st.button("Metas e planejamento", icon=":material/flag:", key="hub_btn_metas",
                  use_container_width=True, on_click=_definir_tela, args=("metas",))
        st.button("Categorias", icon=":material/label:", key="hub_btn_cats",
                  use_container_width=True, on_click=_definir_tela, args=("categorias",))
        st.button("Regras automáticas", icon=":material/rule:", key="hub_btn_depara",
                  use_container_width=True, on_click=_definir_tela, args=("depara",))
        st.button("Membros da família", icon=":material/group:", key="hub_btn_membros",
                  use_container_width=True, on_click=_definir_tela, args=("membros",))

    st.markdown('<div class="hub-group">Conta</div>', unsafe_allow_html=True)
    with st.container(key="hub_conta"):
        st.button(
            "Usuários e acessos" if eh_admin else "Alterar minha senha",
            icon=":material/manage_accounts:" if eh_admin else ":material/lock:",
            key="hub_btn_conta",
            use_container_width=True,
            on_click=_definir_tela,
            args=("conta",),
        )

    st.markdown('<div class="hub-group">Preferências</div>', unsafe_allow_html=True)
    with cartao():
        st.toggle(
            "Modo escuro",
            value=st.session_state.get("modo_escuro_mobills", True),
            key="w_modo_escuro",
            on_change=_definir_flag,
            args=("modo_escuro_mobills", "w_modo_escuro"),
        )
        st.toggle(
            "Layout amplo (computador)",
            value=not st.session_state.get("layout_celular", True),
            key="w_layout_amplo",
            on_change=lambda: st.session_state.update({"layout_celular": not st.session_state.get("w_layout_amplo", False)}),
        )
        st.button("Atualizar dados da planilha", icon=":material/sync:", key="hub_btn_sync",
                  use_container_width=True, on_click=_atualizar_dados)

    with st.container(key="hub_sair"):
        st.button("Sair da conta", icon=":material/logout:", key="hub_btn_sair",
                  use_container_width=True, on_click=_sair)


# ==============================================================================
# INICIALIZAÇÃO DO APLICATIVO
# ==============================================================================
for _chave, _padrao in (
    ("modo_escuro_mobills", True),
    ("ocultar_valores", False),
    ("layout_celular", True),
    ("tela_ativa", "inicio"),
):
    if _chave not in st.session_state:
        st.session_state[_chave] = _padrao

perfil_pre = st.session_state.get("perfil_usuario_logado", "")
injetar_estilo_mobills(
    dark_mode=st.session_state["modo_escuro_mobills"],
    eh_admin=(perfil_pre == "Administrador"),
    tela_login=not st.session_state.get("autenticado", False),
    layout_amplo=not st.session_state["layout_celular"],
)

if not verificar_acesso():
    st.stop()

usuario_logado = st.session_state.get("usuario_logado", "edriano")
nome_usuario_logado = st.session_state.get("nome_usuario_logado", "Edriano")
perfil_usuario_logado = st.session_state.get("perfil_usuario_logado", "Administrador")
eh_admin = perfil_usuario_logado == "Administrador"

try:
    df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync = carregar_dados()
except Exception:
    st.warning("A API do Google Sheets atingiu o limite temporário de leitura por minuto. Aguarde alguns segundos e tente de novo.")
    if st.button("Recarregar dados", type="primary"):
        st.cache_data.clear()
        st.rerun()
    st.stop()

feedback_op = st.session_state.pop("feedback_operacao", "")
if feedback_op:
    st.toast(feedback_op, icon="✅")

ocultar_valores = st.session_state["ocultar_valores"]
modo_escuro = st.session_state["modo_escuro_mobills"]
layout_celular = st.session_state["layout_celular"]

mapa_cats = obter_mapa_categorias(df_cat)
lista_categorias = sorted(list(mapa_cats.keys()))

mapa_inst_contas = {}
if not df_cartoes.empty:
    for _, rc_m in df_cartoes.iterrows():
        mapa_inst_contas[str(rc_m["cartao"]).strip().lower()] = (
            str(rc_m.get("instituicao", "") or "").strip() or inferir_instituicao_por_nome(rc_m["cartao"])
        )

lista_titulares = sorted(
    list(
        {t for t in df_membros["titular"].dropna().tolist() if str(t).strip()}
        | {t for t in df_lanc["titular"].dropna().tolist() if str(t).strip()}
        | {"Família / Casa"}
    )
)

# Barra superior + menu inferior (5 abas). O menu devolve a tela ativa.
menu_ativo = renderizar_navegacao(perfil_usuario_logado)
renderizar_topbar(nome_usuario_logado, TITULOS_TELA.get(menu_ativo, ""))
if menu_ativo in TELAS_DO_MENU_MAIS:
    renderizar_botao_voltar_mais()


# ==============================================================================
# TELA: INÍCIO
# ==============================================================================
if menu_ativo == "inicio":
    renderizar_inicio(
        nome_usuario=nome_usuario_logado,
        perfil_usuario=perfil_usuario_logado,
        df_lanc=df_lanc,
        df_cartoes=df_cartoes,
        df_orc=df_orc,
        ocultar_valores=ocultar_valores,
        layout_celular=layout_celular,
        mapa_inst_contas=mapa_inst_contas,
        hora_sync=hora_sync,
    )

# ==============================================================================
# TELA 1: GRÁFICOS DETALHADOS
# ==============================================================================
elif menu_ativo == "analises":
    meses_com_dados = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = datetime.now().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    if "mes_sel_painel" not in st.session_state or st.session_state["mes_sel_painel"] not in meses_disponiveis:
        ultimo_imp = st.session_state.get("ultimo_mes_importado")
        st.session_state["mes_sel_painel"] = (
            ultimo_imp if ultimo_imp in meses_disponiveis else (meses_com_dados[0] if meses_com_dados else mes_atual)
        )

    mes_sel = st.session_state["mes_sel_painel"]
    idx_mes = meses_disponiveis.index(mes_sel)

    opcoes_membro = ["Todos"] + sorted(df_lanc["titular"].dropna().unique().tolist())
    opcoes_conta = ["Todas"] + sorted(df_lanc["conta"].dropna().unique().tolist())

    if layout_celular:
        st.caption("👤 Membro")
        titular_sel = seletor_pilulas("Membro", opcoes_membro, "Todos", key="pill_filtro_membro")
        st.caption("💳 Conta / Cartão")
        conta_sel = seletor_pilulas("Conta", opcoes_conta, "Todas", key="pill_filtro_conta")
    else:
        col_pf1, col_pf2 = st.columns([1.15, 1])
        with col_pf1:
            st.caption("👤 Filtro rápido por Membro")
            titular_sel = seletor_pilulas("Membro", opcoes_membro, "Todos", key="pill_filtro_membro")
        with col_pf2:
            st.caption("💳 Filtro rápido por Conta / Cartão")
            conta_sel = seletor_pilulas("Conta", opcoes_conta, "Todas", key="pill_filtro_conta")

    ocultar_nao_operacional = st.toggle(
        "🔒 Ocultar Resgates de Aplicação (Cofrinho) e Transferências no resultado",
        value=True,
        key="toggle_ignorar_nao_operacional",
        help="Separa resgates de cofrinho/aplicações e transferências para que resgates de aplicação não pareçam receita operacional.",
    )

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    if titular_sel != "Todos":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
    if conta_sel != "Todas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]

    if not df_mes.empty:
        df_mes["_fluxo_tipo"] = df_mes.apply(classificar_natureza_fluxo, axis=1)
        resgates_aplic_total = df_mes[
            (df_mes["tipo"] == "Receita") & (df_mes["_fluxo_tipo"] == "Resgate Aplicação")
        ]["valor"].sum()
        transf_saidas_total = df_mes[
            (df_mes["tipo"] == "Despesa") & (df_mes["_fluxo_tipo"] == "Transferência / Aplicação")
        ]["valor"].sum()
    else:
        resgates_aplic_total = 0.0
        transf_saidas_total = 0.0

    df_mes_calc = df_mes.copy()
    if ocultar_nao_operacional and not df_mes_calc.empty:
        df_mes_calc = df_mes_calc[df_mes_calc["_fluxo_tipo"] == "Operacional"]

    receitas = df_mes_calc[df_mes_calc["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes_calc[df_mes_calc["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas
    rotulo_saldo = "Resultado Operacional" if ocultar_nao_operacional else "Saldo Bruto"

    cor_saldo_dot = "#820AD1" if saldo >= 0 else "#E5484D"
    st.markdown(
        f"""
        <div class="mb-summary-strip">
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: {cor_saldo_dot};">⚖️</div>
                <div>
                    <div class="mb-sum-lbl">{html.escape(rotulo_saldo)} ({html.escape(formatar_mes_extenso(mes_sel))})</div>
                    <div class="mb-sum-val">{formatar_brl(saldo, ocultar_valores)}</div>
                </div>
            </div>
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: #12A66A;">↑</div>
                <div>
                    <div class="mb-sum-lbl">Receitas</div>
                    <div class="mb-sum-val" style="color: #12A66A;">{formatar_brl(receitas, ocultar_valores)}</div>
                </div>
            </div>
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: #E5484D;">↓</div>
                <div>
                    <div class="mb-sum-lbl">Despesas</div>
                    <div class="mb-sum-val" style="color: #E5484D;">{formatar_brl(despesas, ocultar_valores)}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if resgates_aplic_total > 0 or transf_saidas_total > 0:
        status_filtro = (
            "desconsiderados do resultado operacional acima"
            if ocultar_nao_operacional
            else "incluídos no saldo bruto acima (ative o filtro para isolar)"
        )
        st.info(
            f"🏦 **Movimentações não operacionais ({status_filtro}):** "
            f"Resgates de Aplicação / Cofrinho: **{formatar_brl(resgates_aplic_total, ocultar_valores)}** • "
            f"Transferências / Aplicações (incl. B3): **{formatar_brl(transf_saidas_total, ocultar_valores)}**."
        )

    df_desp = df_mes_calc[df_mes_calc["tipo"] == "Despesa"].copy()

    if layout_celular:
        renderizar_bloco_grafico_mobills(
            df_lanc, df_desp, mes_sel, meses_disponiveis, idx_mes,
            titular_sel, conta_sel, despesas, ocultar_valores, modo_escuro,
            mapa_inst_contas,
        )
        renderizar_blocos_cartoes_e_metas(
            df_cartoes, df_desp, df_orc, mes_sel, titular_sel, ocultar_valores,
        )
    else:
        col_esq, col_dir = st.columns([1.25, 1])
        with col_esq:
            renderizar_bloco_grafico_mobills(
                df_lanc, df_desp, mes_sel, meses_disponiveis, idx_mes,
                titular_sel, conta_sel, despesas, ocultar_valores, modo_escuro,
                mapa_inst_contas,
            )
        with col_dir:
            renderizar_blocos_cartoes_e_metas(
                df_cartoes, df_desp, df_orc, mes_sel, titular_sel, ocultar_valores,
            )

# ==============================================================================
# TELA 2: NOVO LANÇAMENTO RÁPIDO OU IMPORTAR ARQUIVO
# ==============================================================================
elif menu_ativo == "lancar":
    modo_entrada = seletor_pilulas(
        "Modo",
        ["Lançamento rápido", "Importar arquivo"],
        "Lançamento rápido",
        key="imp_modo_entrada",
    )

    with st.expander("➕ Cadastrar Nova Categoria ou Subcategoria rápida"):
        nc1, nc2, nc3 = st.columns([1.3, 1.3, 1])
        with nc1:
            nova_cat_imp = st.text_input("Categoria", placeholder="Ex: Pets, Veículo...", key="imp_ncat")
        with nc2:
            nova_sub_imp = st.text_input("Subcategoria", placeholder="Ex: Ração, Veterinário...", key="imp_nsub")
        with nc3:
            novo_tipo_imp = st.selectbox("Tipo", ["Despesa", "Receita"], key="imp_ntipo")
        if st.button("Adicionar Categoria/Subcategoria", key="btn_add_cat_imp"):
            if nova_cat_imp.strip():
                adicionar_categoria_subcategoria(nova_cat_imp, nova_sub_imp, novo_tipo_imp)
                st.session_state["feedback_operacao"] = f"Categoria {nova_cat_imp} adicionada!"
                st.rerun()
            else:
                st.warning("Informe o nome da categoria.")

    if modo_entrada == "Lançamento rápido":
        with cartao():
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">Novo Lançamento</span>'
                '<span class="mb-card-badge">Registro Rápido</span></div>',
                unsafe_allow_html=True,
            )

            m_c1, m_c2, m_c3 = st.columns([1, 1, 1])
            with m_c1:
                man_tipo = st.selectbox("Natureza", ["Despesa", "Receita"], key="man_tipo")
            with m_c2:
                man_valor = st.number_input("Valor (R$)", min_value=0.01, step=10.0, format="%.2f", key="man_valor")
            with m_c3:
                man_data = st.date_input("Data", value=date.today(), format="DD/MM/YYYY", key="man_data")

            m_c4, m_c5 = st.columns([1.5, 1])
            with m_c4:
                man_desc = st.text_input("Descrição", placeholder="Ex: Supermercado, Pix escola...", key="man_desc")
            with m_c5:
                contas_sugeridas = sorted(
                    list(
                        {c for c in df_cartoes["cartao"].dropna().tolist() if str(c).strip()}
                        | {c for c in df_lanc["conta"].dropna().tolist() if str(c).strip()}
                    )
                )
                man_conta = st.text_input(
                    "Conta / Cartão",
                    value=contas_sugeridas[0] if contas_sugeridas else "Itaú Personalité",
                    key="man_conta",
                )

            m_c6, m_c7, m_c8 = st.columns(3)
            with m_c6:
                man_tit = st.selectbox("Titular / Membro", lista_titulares, key="man_titular")
            with m_c7:
                idx_cat_padrao = (
                    lista_categorias.index("Receitas")
                    if (man_tipo == "Receita" and "Receitas" in lista_categorias)
                    else 0
                )
                man_cat = st.selectbox("Categoria", lista_categorias, index=idx_cat_padrao, key="man_cat")
            with m_c8:
                subs_man = mapa_cats.get(man_cat, ["Geral"])
                man_sub = st.selectbox("Subcategoria", subs_man, key="man_sub")

            if st.button("Salvar Lançamento", type="primary", use_container_width=True, key="man_salvar_btn"):
                if not man_desc.strip():
                    st.warning("Informe a descrição do lançamento.")
                else:
                    data_str = man_data.strftime("%Y-%m-%d")
                    mes_str = man_data.strftime("%Y-%m")
                    df_manual = pd.DataFrame([{
                        "id_transacao": gerar_hash_transacao(
                            data_str, man_desc.strip(), float(man_valor), man_conta.strip(), str(datetime.now().timestamp())
                        ),
                        "data": data_str,
                        "mes_ref": mes_str,
                        "conta": man_conta.strip() or "Manual",
                        "titular": man_tit,
                        "descricao": man_desc.strip(),
                        "valor": round(float(man_valor), 2),
                        "tipo": man_tipo,
                        "categoria": man_cat,
                        "subcategoria": man_sub,
                        "arquivo_origem": f"Manual ({nome_usuario_logado})",
                    }])
                    salvar_lancamentos(df_manual)
                    st.session_state["ultimo_mes_importado"] = mes_str
                    st.session_state["mes_sel_painel"] = mes_str
                    st.session_state["feedback_operacao"] = "Lançamento salvo com sucesso!"
                    st.rerun()

    else:
        with cartao():
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">Importar Extrato ou Fatura</span>'
                '<span class="mb-card-badge">OFX, PDF & CSV</span></div>',
                unsafe_allow_html=True,
            )

            col_i1, col_i2, col_i3 = st.columns([1.6, 1.4, 0.9])
            with col_i1:
                nome_conta = st.text_input(
                    "Conta Padrão (se CSV não tiver Instituição)",
                    value="Itaú Personalité",
                    placeholder="Ex: Itaú Personalité, Nubank",
                    key="imp_nome_conta",
                )
            with col_i2:
                titular_arquivo = st.selectbox("Titular Padrão do Arquivo", lista_titulares, index=0, key="imp_titular_padrao")
            with col_i3:
                ano_fatura = st.number_input("Ano (PDF)", min_value=2020, max_value=2035, value=datetime.now().year, key="imp_ano_fatura")

            arquivo = st.file_uploader(
                "Selecione o arquivo OFX, PDF ou CSV",
                type=["ofx", "pdf", "csv"],
                key="imp_file_uploader",
                help="OFX e CSV são processados rapidamente. PDFs grandes podem levar mais tempo.",
            )
            salvar_copia_drive = st.toggle(
                "Enviar uma cópia do arquivo ao Google Drive",
                value=False,
                key="imp_backup_drive",
                help="Opcional. Desativado por padrão para não deixar a importação esperando o Drive.",
            )

            if arquivo and nome_conta.strip():
                if st.button("Processar arquivo", type="primary", use_container_width=True, key="imp_processar_btn"):
                    with st.status("Processando seu arquivo…", expanded=True) as status:
                        try:
                            file_bytes = arquivo.getvalue()
                            if len(file_bytes) > 20 * 1024 * 1024:
                                raise ValueError("O arquivo ultrapassa 20 MB. Divida o extrato em arquivos menores e tente novamente.")
                            ext = arquivo.name.rsplit(".", 1)[-1].lower()
                            if ext not in ("ofx", "csv", "pdf"):
                                raise ValueError("Formato não suportado. Envie OFX, CSV ou PDF.")
                            st.write("Lendo e interpretando os lançamentos…")

                            if ext == "ofx":
                                df_lido = parse_ofx(file_bytes, nome_conta.strip(), arquivo.name, titular_arquivo)
                                mime = "application/x-ofx"
                            elif ext == "csv":
                                df_lido = parse_csv_extrato(
                                    file_bytes, nome_conta.strip(), arquivo.name, int(ano_fatura), titular_arquivo
                                )
                                mime = "text/csv"
                            else:
                                df_lido = parse_pdf_fatura(
                                    file_bytes, nome_conta.strip(), arquivo.name, int(ano_fatura), titular_arquivo
                                )
                                mime = "application/pdf"

                            if df_lido.empty:
                                st.session_state.pop("df_pendente", None)
                                status.update(label="Não encontrei lançamentos neste arquivo", state="error")
                                st.warning("Não foi possível identificar lançamentos. Confira o formato e tente novamente.")
                            else:
                                # Resumo explícito do arquivo consolidado: a instituição de cada
                                # lançamento vem da própria coluna do CSV, não da conta padrão.
                                instituicoes_detectadas = (
                                    df_lido["conta"].astype(str).str.split(" - ").str[0]
                                    .value_counts().to_dict()
                                )
                                resumo_bancos = " • ".join(
                                    f"{banco}: {qtd}" for banco, qtd in instituicoes_detectadas.items()
                                )
                                st.success(
                                    f"Leitura concluída: {len(df_lido)} lançamentos identificados. "
                                    f"Instituições: {resumo_bancos}."
                                )

                                ids_existentes = set(df_lanc["id_transacao"].astype(str).tolist())
                                df_novos = df_lido[~df_lido["id_transacao"].astype(str).isin(ids_existentes)].copy()
                                df_novos = aplicar_regras_classificacao(df_novos, df_regras)

                                # Persistir a prévia na sessão ANTES de qualquer chamada externa.
                                st.session_state["df_pendente"] = df_novos
                                st.session_state["nome_arquivo_pendente"] = arquivo.name
                                st.session_state["mime_arquivo_pendente"] = mime
                                st.session_state["link_drive"] = ""
                                st.session_state["aviso_drive"] = ""
                                st.session_state["qtd_duplicados"] = len(df_lido) - len(df_novos)

                                if salvar_copia_drive:
                                    st.write("Enviando cópia ao Google Drive…")
                                    try:
                                        mes_principal = str(df_lido["mes_ref"].mode().iloc[0])
                                        link_drive, aviso_drive = upload_arquivo_drive(
                                            file_bytes, arquivo.name, mime, mes_principal
                                        )
                                        st.session_state["link_drive"] = link_drive
                                        st.session_state["aviso_drive"] = aviso_drive
                                    except Exception as drive_exc:
                                        st.session_state["aviso_drive"] = (
                                            "A importação foi processada, mas não foi possível enviar a cópia ao Drive: "
                                            f"{drive_exc}"
                                        )

                                status.update(label="Arquivo processado. Confira os lançamentos abaixo.", state="complete")
                        except Exception as exc:
                            status.update(label="Falha ao processar o arquivo", state="error")
                            st.error(f"Não foi possível processar este arquivo: {exc}")

        if "df_pendente" in st.session_state:
            df_pend = st.session_state["df_pendente"]
            if st.session_state.get("link_drive"):
                st.success(f"Arquivo salvo no Google Drive! [Abrir no Drive]({st.session_state['link_drive']})")
            elif st.session_state.get("aviso_drive"):
                st.warning(st.session_state["aviso_drive"])

            if st.session_state.get("qtd_duplicados", 0) > 0:
                st.info(f"{st.session_state['qtd_duplicados']} lançamento(s) já existiam e foram ignorados.")

            if df_pend.empty:
                st.warning("Nenhum lançamento inédito para gravar.")
            else:
                qtd_preview = min(50, len(df_pend))
                st.markdown(f"**Prévia da importação — {len(df_pend):,} lançamentos prontos**")

                resumo_contas = (
                    df_pend.assign(instituicao=df_pend["conta"].astype(str).str.split(" - ").str[0])
                    .groupby("instituicao", dropna=False)
                    .agg(lancamentos=("id_transacao", "count"), total=("valor", "sum"))
                    .reset_index()
                    .sort_values("lancamentos", ascending=False)
                )
                cols_resumo = st.columns(min(3, max(1, len(resumo_contas))))
                for idx, (_, banco) in enumerate(resumo_contas.iterrows()):
                    with cols_resumo[idx % len(cols_resumo)]:
                        st.metric(
                            str(banco["instituicao"]),
                            f"{int(banco['lancamentos']):,} lançamentos",
                            formatar_brl(float(banco["total"])),
                        )

                qtd_receitas = int((df_pend["tipo"] == "Receita").sum())
                qtd_despesas = int((df_pend["tipo"] == "Despesa").sum())
                st.caption(
                    f"{qtd_receitas:,} receitas • {qtd_despesas:,} despesas • "
                    f"{df_pend['categoria'].nunique()} categorias • "
                    f"Prévia abaixo mostra {qtd_preview} registros; a gravação inclui todos."
                )
                colunas_preview = [
                    c for c in ["data", "conta", "descricao", "valor", "tipo", "categoria", "subcategoria"]
                    if c in df_pend.columns
                ]
                st.dataframe(
                    df_pend[colunas_preview].head(qtd_preview),
                    use_container_width=True,
                    hide_index=True,
                    height=420,
                    column_config={
                        "data": st.column_config.TextColumn("Data"),
                        "conta": st.column_config.TextColumn("Banco / Conta"),
                        "descricao": st.column_config.TextColumn("Descrição"),
                        "valor": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f"),
                        "tipo": st.column_config.TextColumn("Natureza"),
                        "categoria": st.column_config.TextColumn("Categoria"),
                        "subcategoria": st.column_config.TextColumn("Subcategoria"),
                    },
                )
                st.info(
                    "A importação preserva as categorias e subcategorias do CSV. "
                    "Depois de gravar, você poderá revisar lançamentos individuais no Extrato."
                )
                col_gravar, col_cancelar = st.columns([3, 1])
                with col_gravar:
                    confirmar_gravacao = st.button(
                        f"Gravar todos os {len(df_pend):,} lançamentos",
                        type="primary",
                        use_container_width=True,
                        key="imp_gravar_sheets_btn",
                    )
                with col_cancelar:
                    cancelar_importacao = st.button(
                        "Cancelar",
                        use_container_width=True,
                        key="imp_cancelar_btn",
                    )

                if cancelar_importacao:
                    for chave_temp in (
                        "df_pendente", "nome_arquivo_pendente", "mime_arquivo_pendente",
                        "link_drive", "aviso_drive", "qtd_duplicados",
                    ):
                        st.session_state.pop(chave_temp, None)
                    st.rerun()

                if confirmar_gravacao:
                    try:
                        with st.spinner("Gravando os lançamentos em lotes seguros…"):
                            qtd_gravados = salvar_lancamentos(df_pend)
                        mes_imp = str(df_pend["mes_ref"].mode().iloc[0])
                        st.session_state["ultimo_mes_importado"] = mes_imp
                        st.session_state["mes_sel_painel"] = mes_imp
                        st.session_state.pop("df_pendente", None)
                        for chave_temp in (
                            "nome_arquivo_pendente", "mime_arquivo_pendente", "qtd_duplicados",
                        ):
                            st.session_state.pop(chave_temp, None)
                        st.session_state["feedback_operacao"] = (
                            f"{qtd_gravados:,} lançamentos gravados com sucesso!"
                            if qtd_gravados else "Os lançamentos já estavam gravados; nenhum registro duplicado foi inserido."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Não foi possível concluir a gravação: {exc}")
                        st.info(
                            "A prévia foi preservada. Você pode tentar novamente: o sistema consulta os IDs "
                            "já gravados antes de inserir, para evitar duplicidades após falhas parciais."
                        )

# ==============================================================================
# TELA 3: EXTRATO (TIMELINE + LOGOTIPO DA INSTITUIÇÃO + EXCLUSÃO/EDIÇÃO)
# ==============================================================================
elif menu_ativo == "extrato":
    if df_lanc.empty:
        st.info("Ainda não há lançamentos gravados.")
    else:
        f_col1, f_col2, f_col3, f_col4 = st.columns([1.4, 1, 1, 1])
        with f_col1:
            busca = st.text_input("Buscar lançamento", placeholder="Ex: Supermercado, Uber...", key="ext_filtro_busca")
        with f_col2:
            filtro_mes_ext = st.selectbox(
                "Mês",
                ["Todos"] + sorted(df_lanc["mes_ref"].unique().tolist(), reverse=True),
                key="ext_filtro_mes",
            )
        with f_col3:
            filtro_tit_ext = st.selectbox(
                "Membro",
                ["Todos"] + sorted(df_lanc["titular"].unique().tolist()),
                key="ext_filtro_titular",
            )
        with f_col4:
            filtro_cat_ext = st.selectbox(
                "Categoria",
                ["Todas"] + sorted(df_lanc["categoria"].unique().tolist()),
                key="ext_filtro_categoria",
            )

        df_view = df_lanc.sort_values(["data", "id_transacao"], ascending=[False, False]).copy()
        if busca.strip():
            df_view = df_view[df_view["descricao"].str.contains(busca, case=False, na=False)]
        if filtro_mes_ext != "Todos":
            df_view = df_view[df_view["mes_ref"] == filtro_mes_ext]
        if filtro_tit_ext != "Todos":
            df_view = df_view[df_view["titular"] == filtro_tit_ext]
        if filtro_cat_ext != "Todas":
            df_view = df_view[df_view["categoria"] == filtro_cat_ext]

        rec_f = df_view[df_view["tipo"] == "Receita"]["valor"].sum()
        desp_f = df_view[df_view["tipo"] == "Despesa"]["valor"].sum()
        saldo_f = rec_f - desp_f

        st.markdown(
            f"""
            <div class="mb-summary-strip">
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#820AD1;">⚖️</div>
                    <div>
                        <div class="mb-sum-lbl">Balanço filtrado</div>
                        <div class="mb-sum-val">{formatar_brl(saldo_f, ocultar_valores)}</div>
                    </div>
                </div>
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#12A66A;">↑</div>
                    <div>
                        <div class="mb-sum-lbl">Receitas</div>
                        <div class="mb-sum-val" style="color:#12A66A;">{formatar_brl(rec_f, ocultar_valores)}</div>
                    </div>
                </div>
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#E5484D;">↓</div>
                    <div>
                        <div class="mb-sum-lbl">Despesas</div>
                        <div class="mb-sum-val" style="color:#E5484D;">{formatar_brl(desp_f, ocultar_valores)}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        opcoes_ext_view = (
            ["Linha do tempo", "Editar e excluir"]
            if perfil_usuario_logado != "Visualizador"
            else ["Linha do tempo"]
        )
        modo_extrato = seletor_pilulas(
            "Visualização",
            opcoes_ext_view,
            "Linha do tempo",
            key="ext_modo_visualizacao",
        )

        if modo_extrato == "Linha do tempo":
            st.caption(f"Mostrando {min(len(df_view), 80)} de {len(df_view)} transações.")
            blocos_tx = []
            data_anterior = None

            for _, r in df_view.head(80).iterrows():
                data_atual = str(r["data"])[:10]
                if data_atual != data_anterior:
                    blocos_tx.append(f'<div class="mb-date-header">{html.escape(formatar_data_grupo_mobills(data_atual))}</div>')
                    data_anterior = data_atual

                cat = str(r["categoria"])
                sub = str(r["subcategoria"])
                icone, cor_ic, bg_ic = CATEGORIA_STYLE.get(cat, ("💳", "#820AD1", "#F4E9FC"))
                desc_safe = html.escape(str(r["descricao"]))
                tit_safe = html.escape(str(r["titular"]))
                conta_raw = str(r["conta"])
                conta_safe = html.escape(conta_raw)
                inst_tx = mapa_inst_contas.get(conta_raw.strip().lower(), inferir_instituicao_por_nome(conta_raw))
                logo_tx_uri, _ = gerar_logo_instituicao_uri(inst_tx)
                cat_sub_safe = html.escape(f"{cat} › {sub}")
                nat_fluxo = classificar_natureza_fluxo(r)
                badge_fluxo_html = (
                    f'<span class="mb-tag-user">🏦 {html.escape(nat_fluxo)}</span>'
                    if nat_fluxo != "Operacional"
                    else ""
                )
                eh_rec = r["tipo"] == "Receita"
                sinal = "+" if eh_rec else "-"
                cls_val = "rec" if eh_rec else "desp"

                blocos_tx.append(
                    f'<div class="mb-tx-card">'
                    f'<div class="mb-tx-left">'
                    f'<div class="mb-tx-icon" style="background:{bg_ic}; color:{cor_ic};">{icone}</div>'
                    f'<div class="mb-tx-body">'
                    f'<div class="mb-tx-title">{desc_safe}</div>'
                    f'<div class="mb-tx-sub">'
                    f'<span class="mb-tag-cat">{cat_sub_safe}</span>'
                    f'{badge_fluxo_html}'
                    f'<span class="mb-tag-user">👤 {tit_safe}</span>'
                    f'<span class="mb-tag-conta"><img src="{logo_tx_uri}" class="mb-bank-img-sm"/> {conta_safe}</span>'
                    f'</div>'
                    f'</div>'
                    f'</div>'
                    f'<div class="mb-tx-val {cls_val}">{sinal} {formatar_brl(r["valor"], ocultar_valores)}</div>'
                    f'</div>'
                )
            st.markdown("".join(blocos_tx), unsafe_allow_html=True)

        else:
            with cartao():
                st.markdown(
                    '<div class="mb-card-header"><span class="mb-card-title">Excluir Lançamento Específico</span>'
                    '<span class="mb-card-badge">Remoção Rápida</span></div>',
                    unsafe_allow_html=True,
                )
                df_del_opts = df_view.head(100).copy()
                opcoes_del_tx = {
                    r["id_transacao"]: f"{r['data']} | {r['descricao']} ({formatar_brl(r['valor'])}) - {r['conta']}"
                    for _, r in df_del_opts.iterrows()
                }
                if opcoes_del_tx:
                    tx_para_del = st.selectbox(
                        "Selecione o lançamento para excluir",
                        options=list(opcoes_del_tx.keys()),
                        format_func=lambda k: opcoes_del_tx[k],
                        key="ext_sel_del_tx",
                    )
                    if st.button("🗑️ Excluir Lançamento Selecionado", use_container_width=True, key="ext_btn_del_tx"):
                        df_restante = df_lanc[df_lanc["id_transacao"] != tx_para_del].copy()
                        reescrever_lancamentos(df_restante)
                        st.session_state["feedback_operacao"] = "Lançamento excluído com sucesso!"
                        st.rerun()

            st.caption("Ou edite em lote na tabela abaixo:")
            todas_subs = sorted(list({s for subs in mapa_cats.values() for s in subs}))

            df_editado = st.data_editor(
                df_view[["id_transacao", "data", "descricao", "titular", "categoria", "subcategoria", "conta", "tipo", "valor"]],
                use_container_width=True,
                hide_index=True,
                disabled=["id_transacao", "data", "descricao", "tipo", "valor"],
                column_config={
                    "id_transacao": None,
                    "data": "Data",
                    "descricao": "Descrição",
                    "titular": st.column_config.SelectboxColumn("Titular", options=lista_titulares, required=True),
                    "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
                    "subcategoria": st.column_config.SelectboxColumn("Subcategoria", options=todas_subs, required=True),
                    "conta": st.column_config.TextColumn("Conta / Cartão", required=True),
                    "tipo": "Tipo",
                    "valor": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f"),
                },
                key="editor_lancamentos",
            )

            if st.button("Salvar Alterações na Planilha", type="primary", use_container_width=True, key="ext_salvar_alteracoes_btn"):
                mapa_edicao = df_editado.set_index("id_transacao")[["titular", "categoria", "subcategoria", "conta"]].to_dict("index")
                df_atualizado = df_lanc.copy()
                for idx, r in df_atualizado.iterrows():
                    tid = r["id_transacao"]
                    if tid in mapa_edicao:
                        df_atualizado.at[idx, "titular"] = mapa_edicao[tid]["titular"]
                        df_atualizado.at[idx, "categoria"] = mapa_edicao[tid]["categoria"]
                        df_atualizado.at[idx, "subcategoria"] = mapa_edicao[tid]["subcategoria"]
                        df_atualizado.at[idx, "conta"] = mapa_edicao[tid]["conta"]
                reescrever_lancamentos(df_atualizado)
                st.session_state["feedback_operacao"] = "Lançamentos atualizados!"
                st.rerun()

# ==============================================================================
# TELA 4: HUB "MAIS" & SUB-TELAS (CARTÕES, METAS, CATEGORIAS, DE-PARA, MEMBROS, USUÁRIOS)
# ==============================================================================
elif menu_ativo == "mais":
    renderizar_hub_mais(eh_admin=eh_admin)

elif menu_ativo == "cartoes":
    renderizar_secao_cartoes(
        df_cartoes=df_cartoes,
        lista_titulares=lista_titulares,
        ocultar_valores=ocultar_valores,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "metas":
    renderizar_secao_metas(
        df_orc=df_orc,
        lista_categorias=lista_categorias,
        mapa_cats=mapa_cats,
        ocultar_valores=ocultar_valores,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "categorias":
    renderizar_secao_categorias(
        df_cat=df_cat,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "depara":
    renderizar_secao_depara(
        df_regras=df_regras,
        lista_categorias=lista_categorias,
        mapa_cats=mapa_cats,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "membros":
    renderizar_secao_membros(
        df_membros=df_membros,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "conta":
    renderizar_secao_alterar_propria_senha(usuario_logado)

    if eh_admin:
        df_usuarios_atual = carregar_usuarios()

        with cartao():
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">Cadastrar Novo Usuário</span>'
                '<span class="mb-card-badge">Admin</span></div>',
                unsafe_allow_html=True,
            )
            u_c1, u_c2 = st.columns([1.3, 1.1])
            with u_c1:
                adm_novo_nome = st.text_input("Nome de Exibição", placeholder="Ex: Luciane Godoi", key="adm_u_nome")
            with u_c2:
                adm_novo_usr = st.text_input("Login (usuário)", placeholder="Ex: luciane", key="adm_u_login")

            u_c3, u_c4 = st.columns([1.2, 1.2])
            with u_c3:
                adm_nova_senha = st.text_input("Senha Inicial", type="password", placeholder="Mínimo 4 caracteres", key="adm_u_senha")
            with u_c4:
                adm_novo_perfil = st.selectbox(
                    "Perfil de Acesso",
                    ["Administrador", "Membro", "Visualizador"],
                    index=2,
                    key="adm_u_perfil",
                )

            if st.button("Cadastrar Usuário", type="primary", use_container_width=True, key="adm_btn_criar_usr"):
                u_login = adm_novo_usr.strip().lower().replace(" ", "")
                if not adm_novo_nome.strip() or not u_login:
                    st.warning("Informe o nome e o login do usuário.")
                elif len(adm_nova_senha.strip()) < 4:
                    st.warning("A senha deve ter pelo menos 4 caracteres.")
                elif u_login in set(df_usuarios_atual["usuario"].tolist()):
                    st.error("Já existe um usuário com este login.")
                else:
                    novo_u_df = pd.DataFrame([{
                        "usuario": u_login,
                        "nome_exibicao": adm_novo_nome.strip(),
                        "senha_hash": gerar_hash_senha(adm_nova_senha.strip()),
                        "perfil": adm_novo_perfil,
                        "ativo": "Sim",
                    }])
                    salvar_usuarios_tabela(pd.concat([df_usuarios_atual, novo_u_df], ignore_index=True))
                    st.session_state["feedback_operacao"] = f"Usuário '{adm_novo_nome.strip()}' cadastrado!"
                    st.rerun()

        with cartao():
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">Usuários Cadastrados & Perfis</span>'
                f'<span class="mb-card-badge">{len(df_usuarios_atual)} contas</span></div>',
                unsafe_allow_html=True,
            )

            qtd_admins_ativos = int(
                ((df_usuarios_atual["perfil"] == "Administrador") & (df_usuarios_atual["ativo"].str.lower() == "sim")).sum()
            )

            for idx_u, ru in df_usuarios_atual.iterrows():
                usr_id = str(ru["usuario"]).strip()
                nome_u = str(ru["nome_exibicao"]).strip()
                perf_u = str(ru["perfil"]).strip()
                ativo_u = str(ru["ativo"]).strip()
                eh_ultimo_admin = (perf_u == "Administrador" and ativo_u.lower() == "sim" and qtd_admins_ativos <= 1)

                with cartao():
                    st.markdown(
                        f"**👤 {html.escape(nome_u)}** (`{html.escape(usr_id)}`) • "
                        f"Perfil: **{html.escape(perf_u)}** • Status: **{html.escape(ativo_u)}**"
                    )
                    ed_u1, ed_u2, ed_u3 = st.columns([1.2, 1.3, 1])
                    with ed_u1:
                        opcoes_p = ["Administrador", "Membro", "Visualizador"]
                        idx_p = opcoes_p.index(perf_u) if perf_u in opcoes_p else 2
                        novo_p_u = st.selectbox(
                            "Perfil",
                            opcoes_p,
                            index=idx_p,
                            key=f"adm_ed_perf_{usr_id}",
                            disabled=eh_ultimo_admin,
                        )
                    with ed_u2:
                        nova_s_reset = st.text_input(
                            "Redefinir Senha (opcional)",
                            type="password",
                            placeholder="Deixe vazio p/ manter",
                            key=f"adm_ed_pwd_{usr_id}",
                        )
                    with ed_u3:
                        novo_ativo_u = st.selectbox(
                            "Ativo",
                            ["Sim", "Não"],
                            index=0 if ativo_u.lower() == "sim" else 1,
                            key=f"adm_ed_ativo_{usr_id}",
                            disabled=eh_ultimo_admin,
                        )

                    b_u1, b_u2 = st.columns([1.5, 1])
                    with b_u1:
                        if st.button("💾 Salvar Alterações", use_container_width=True, key=f"adm_save_u_{usr_id}"):
                            if nova_s_reset.strip() and len(nova_s_reset.strip()) < 4:
                                st.warning("A nova senha deve ter pelo menos 4 caracteres.")
                            else:
                                df_u_mod = df_usuarios_atual.copy()
                                df_u_mod.at[idx_u, "perfil"] = novo_p_u
                                df_u_mod.at[idx_u, "ativo"] = novo_ativo_u
                                if nova_s_reset.strip():
                                    df_u_mod.at[idx_u, "senha_hash"] = gerar_hash_senha(nova_s_reset.strip())
                                salvar_usuarios_tabela(df_u_mod)
                                st.session_state["feedback_operacao"] = f"Usuário '{nome_u}' atualizado!"
                                st.rerun()
                    with b_u2:
                        if st.button(
                            "🗑️ Excluir",
                            use_container_width=True,
                            key=f"adm_del_u_{usr_id}",
                            disabled=(eh_ultimo_admin or usr_id == usuario_logado),
                        ):
                            df_u_rest = df_usuarios_atual.drop(index=idx_u).reset_index(drop=True)
                            salvar_usuarios_tabela(df_u_rest)
                            st.session_state["feedback_operacao"] = f"Usuário '{nome_u}' excluído!"
                            st.rerun()

