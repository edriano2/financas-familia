import base64
import itertools
from pathlib import Path
from datetime import date, datetime, timedelta
import html
import textwrap
import re
import pandas as pd
import plotly.express as px
import streamlit as st

# Confere o conjunto de arquivos antes de carregar as telas ou acessar o Google.
# Uma atualização parcial deve mostrar a correção necessária, sem traceback oculto.
import importlib as _importlib

_CONTRATOS_INSTALACAO = {'financeiro': ('hoje_local', 'preparar', 'resolver_cartao', 'nome_agrupado', 'ajustar_competencias', 'saudacao_local', 'grupo_conta', 'filtrar_conta', 'ultimos_gastos', 'agrupar_cartoes'), 'bancos': ('logo_banco',), 'detalhes_ui': ('detalhes_lancamentos', 'detalhes_gastos'), 'ptbr': ('entrada_moeda', 'mes_br', 'data_br'), 'extrato_ui': ('renderizar_extrato',), 'telas_financeiras': ('cards_faturas', 'tela_faturas', 'tela_relatorios', 'selecionar_mes'), 'importacao_ui': ('tela_importacao',), 'classificacao': ('aplicar_rateios',), 'classificacao_ui': ('tela_depara', 'tela_editar_lancamento'), 'sqlite_services': ('adicionar_categoria_subcategoria', 'carregar_dados', 'carregar_faturas', 'carregar_rateios', 'carregar_grupos_gastos', 'carregar_usuarios', 'gerar_hash_senha', 'inferir_instituicao_por_nome', 'salvar_cartoes_tabela', 'salvar_categorias_tabela', 'salvar_lancamentos', 'salvar_orcamento_tabela', 'salvar_usuarios_tabela'), 'parsers': ('gerar_hash_transacao', 'classificar_natureza_fluxo'), 'relatorios': ('detalhar_dre', 'serie_caixa'), 'relatorios_ui': ('tela_relatorios_profissional',)}
_erros_instalacao = []
for _nome_modulo, _funcoes_exigidas in _CONTRATOS_INSTALACAO.items():
    try:
        _modulo_app = _importlib.import_module(_nome_modulo)
    except ModuleNotFoundError as _erro_importacao:
        _ausente = _erro_importacao.name or _nome_modulo
        _erros_instalacao.append(f"Módulo ausente: {_ausente}. Confira os arquivos do projeto e o requirements.txt.")
    except ImportError:
        _erros_instalacao.append(f"Falha de importação em {_nome_modulo}.py. Atualize o conjunto completo de arquivos e as dependências.")
    else:
        _faltantes = [nome for nome in _funcoes_exigidas if not callable(getattr(_modulo_app, nome, None))]
        if _faltantes:
            _erros_instalacao.append(f"{_nome_modulo}.py está incompatível com app.py. Funções ausentes: {', '.join(_faltantes)}.")

if _erros_instalacao:
    st.error("Não foi possível iniciar: instalação incompleta ou arquivos de versões diferentes.")
    for _problema_instalacao in _erros_instalacao:
        st.write(_problema_instalacao)
    st.info("Substitua todos os arquivos do projeto pelo mesmo pacote, mantendo os Secrets configurados no Cloud. Depois reinicie o app.")
    st.caption("app.py, sqlite_services.py e os demais módulos Python precisam estar juntos na pasta configurada para iniciar o aplicativo. Não envie seu arquivo local de Secrets ao repositório.")
    st.stop()

from financeiro import hoje_local, preparar, resolver_cartao, nome_agrupado, ajustar_competencias, saudacao_local, grupo_conta, filtrar_conta, ultimos_gastos
from bancos import logo_banco
from detalhes_ui import detalhes_lancamentos, detalhes_gastos
from ptbr import entrada_moeda, mes_br, data_br
from extrato_ui import renderizar_extrato
from telas_financeiras import cards_faturas, tela_faturas, tela_relatorios
from importacao_ui import tela_importacao
from classificacao import aplicar_rateios
from classificacao_ui import tela_depara, tela_editar_lancamento
import autorizacao
from recuperacao import tela_recuperacao
from pluggy_ui import concluir_conexao
from sqlite_services import (
    adicionar_categoria_subcategoria,
    carregar_dados,
    carregar_faturas,
    carregar_rateios,
    carregar_grupos_gastos,
    carregar_usuarios,
    gerar_hash_senha,
    inferir_instituicao_por_nome,
    salvar_cartoes_tabela,
    salvar_categorias_tabela,
    salvar_lancamentos,
    salvar_orcamento_tabela,
    salvar_usuarios_tabela,
)
from parsers import (
    gerar_hash_transacao,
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
    if inferir_instituicao_por_nome(instituicao) == "Banco do Brasil":
        return logo_banco(instituicao), "#F9DD16"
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
    color-scheme: light;
    --mobills-action: #820AD1;
    --mobills-green: #087A4B;
    --mobills-red: #BC2935;
    --mobills-amber: #925500;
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
    color-scheme: dark;
    --mobills-action: #D8A8F7;
    --mobills-green: #58D99E;
    --mobills-red: #FF929A;
    --mobills-amber: #FFD080;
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
    --mobills-purple: #820AD1;
    --mobills-purple-dark: #5A0691;
    --shadow-card: 0 2px 10px rgba(0, 0, 0, 0.35);
    --shadow-hero: 0 12px 28px rgba(60, 0, 100, 0.55);
"""


def _ler_css(nome_arquivo: str) -> str:
    # Compatibilidade com as duas estruturas de publicação no GitHub:
    # CSS dentro de /assets ou ao lado do app.py na raiz do repositório.
    candidatos = (ASSETS_DIR / nome_arquivo, Path(__file__).parent / nome_arquivo)
    caminho_css = next((p for p in candidatos if p.is_file()), None)
    if caminho_css is None:
        raise FileNotFoundError(
            f"Arquivo CSS '{nome_arquivo}' não encontrado. Procurei em: "
            + ", ".join(str(p) for p in candidatos)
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
            '\nheader[data-testid="stHeader"], #MainMenu, [data-testid="stToolbar"], [data-testid="stAppViewerBadge"], [data-testid="stAppDeployButton"], [data-testid="manage-app-button"], .stAppDeployButton, div[class*="viewerBadge"], '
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
        hoje = hoje_local()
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
    return saudacao_local()



TELAS_VALIDAS = {
    "inicio", "extrato", "lancar", "analises", "mais",
    "cartoes", "metas", "categorias", "depara", "conta", "relatorios", "usuarios",
}
TELAS_DO_MENU_MAIS = {"cartoes", "metas", "categorias", "depara", "conta", "relatorios", "usuarios"}
TITULOS_TELA = {
    "inicio": "Resumo do mês",
    "extrato": "Extrato",
    "lancar": "Novo lançamento",
    "analises": "Análises",
    "mais": "Mais opções",
    "cartoes": "Cartões e faturas",
    "relatorios": "DRE e Fluxo de Caixa",
    "metas": "Metas e planejamento",
    "categorias": "Categorias",
    "depara": "Regras automáticas",
    "conta": "Minha conta e senha",
    "usuarios": "Usuários cadastrados e acessos",
}


def _definir_tela(tela: str):
    st.session_state["tela_ativa"] = tela


def _revisar_pendencias():
    st.session_state["tela_ativa"] = "extrato"
    st.session_state["ext_filtro_categoria"] = "A Classificar"
    st.session_state["ext_filtro_mes"] = "Todos"
    st.session_state.pop("edicao_aberta_id", None)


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
        st.warning("Não foi possível abrir o banco local. Aguarde alguns segundos e tente de novo.")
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
        if st.session_state.get("login_recuperando"):
            tela_recuperacao()
        elif not criando_conta:
            with st.form("form_login"):
                usr_in = st.text_input("Usuário", placeholder="Seu usuário", key="login_usr_input")
                senha_in = st.text_input("Senha", type="password", placeholder="Sua senha", key="login_pwd_input")
                enviou = st.form_submit_button("Entrar", type="primary", width="stretch")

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
                    width="stretch",
                    on_click=lambda: st.session_state.update({"login_criando_conta": True}),
                )
                st.button(
                    "Esqueci minha senha",
                    key="login_esqueci",
                    width="stretch",
                    on_click=lambda: st.session_state.update({"login_recuperando": True}),
                )
        else:
            with st.form("form_cadastro"):
                novo_nome = st.text_input("Como você quer ser chamado", placeholder="Ex: Luciane", key="reg_nome_in")
                novo_usr = st.text_input("Usuário (sem espaços)", placeholder="Ex: luciane", key="reg_usr_in")
                nova_senha = st.text_input("Senha", type="password", placeholder="Mínimo 4 caracteres", key="reg_pwd_in")
                conf_senha = st.text_input("Confirmar senha", type="password", key="reg_pwd2_in")
                cod_auth = st.text_input("Código de autorização (WhatsApp)", key="reg_auth_in")
                st.markdown(
                    '<div class="login-note">Sua conta começa como Visualizador (somente consulta). '
                    "O administrador pode alterar o perfil depois.</div>",
                    unsafe_allow_html=True,
                )
                pediu = st.form_submit_button("Pedir autorização pelo WhatsApp", width="stretch")
                criou = st.form_submit_button("Criar conta e entrar", type="primary", width="stretch")

            u_clean = str(novo_usr or "").strip().lower().replace(" ", "")
            if pediu:
                if not u_clean:
                    st.warning("Informe o usuário antes de pedir a autorização.")
                else:
                    ok, msg = autorizacao.solicitar("conta", u_clean, f"pedido de nova conta '{u_clean}'")
                    (st.success if ok else st.error)(msg)
            if criou:
                if not str(novo_nome or "").strip() or not u_clean:
                    st.warning("Preencha seu nome e usuário.")
                elif len(str(nova_senha or "").strip()) < 4:
                    st.warning("A senha deve ter pelo menos 4 caracteres.")
                elif str(nova_senha).strip() != str(conf_senha or "").strip():
                    st.warning("As senhas não conferem.")
                elif u_clean in set(df_usuarios["usuario"].tolist()):
                    st.error("Este usuário já existe. Escolha outro.")
                elif not autorizacao.verificar("conta", u_clean, cod_auth):
                    st.error("Código de autorização inválido ou vencido. Peça ao administrador.")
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
                    width="stretch",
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
    fig.update_layout(separators=",.", yaxis_tickformat=",.2f", yaxis_tickprefix="R$ ")
    for trace in fig.data:
        if trace.type == "pie":
            trace.hovertemplate = "%{label}<br>R$ %{value:,.2f}<br>%{percent}<extra></extra>"
        elif getattr(trace, "x", None) is not None:
            valores_x = list(trace.x)
            if valores_x and all(isinstance(x, str) and len(x) == 7 and x[4] == "-" for x in valores_x):
                trace.x = [mes_br(x) for x in valores_x]
            trace.hovertemplate = "%{x}<br>R$ %{y:,.2f}<extra></extra>"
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
    pode_lancar = _perfil_pode_editar(perfil_usr)

    abas = [("inicio", "Início", "home"), ("extrato", "Extrato", "receipt_long")]
    if pode_lancar:
        abas.append(("lancar", "Lançar", "add_circle"))
    abas.extend([("analises", "Análises", "donut_small"), ("mais", "Mais", "menu")])

    ativo = st.session_state.get("tela_ativa", "inicio")
    if ativo not in TELAS_VALIDAS or (ativo == "lancar" and not pode_lancar):
        ativo = "inicio"
        st.session_state["tela_ativa"] = ativo
    aba_destacada = "mais" if ativo in TELAS_DO_MENU_MAIS else ativo

    with st.container(key="bottomnav"):
        cols = st.columns(len(abas))
        for col, (chave, rotulo, icone) in zip(cols, abas):
            with col:
                st.button(
                    rotulo,
                    icon=f":material/{icone}:",
                    key=f"nav_{chave}",
                    type="primary" if aba_destacada == chave else "secondary",
                    width="stretch",
                    on_click=_definir_tela,
                    args=(chave,),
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
            textwrap.dedent(f"""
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
            """).strip()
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
    # O cálculo usa o histórico completo, sem o filtro operacional do gráfico.
    historico = st.session_state.get("historico_financeiro", df_desp_mes)
    cards_faturas(historico, df_cartoes, mes_sel, ocultar)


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
            ["Despesas por categoria", "Despesas por conta", "Evolução"],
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
                df_evo = filtrar_conta(df_evo, conta_sel, df_cartoes)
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
                st.plotly_chart(fig_evo, width="stretch", config=PLOTLY_CONFIG, key="chart_evo_mobills")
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

                df_grafico = df_desp.copy()
                if col_grp == "conta":
                    df_grafico["conta"] = preparar(df_grafico, df_cartoes)["_grupo_conta"]
                resumo_grp = (
                    df_grafico.groupby(col_grp, as_index=False)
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

                fig_donut = px.bar(resumo_grp, x="valor", y=col_grp, orientation="h", color_discrete_sequence=["#820AD1"])
                fig_donut.update_traces(marker_color=cores_fatias, marker_line_width=0, hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>")
                aplicar_tema_plotly_sem_animacao(fig_donut, dark_mode=modo_escuro, altura=max(260, min(650, len(resumo_grp)*34)))
                fig_donut.update_layout(clickmode="event+select", showlegend=False, xaxis=dict(title=None, tickprefix="R$ ", tickformat=",.2f"),
                                        yaxis=dict(title=None, tickprefix="", tickformat="", autorange="reversed", showticklabels=True))
                fig_donut.update_traces(hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>")
                contexto = f"analise_{modo_lista}_{mes_sel}_{conta_sel}"
                opcoes = resumo_grp[col_grp].astype(str).tolist()
                estado = {}
                if not ocultar_valores:
                    estado = st.plotly_chart(fig_donut, width="stretch", config=PLOTLY_CONFIG, key=contexto + "_grafico", on_select="rerun", selection_mode="points")
                st.caption("Toque em uma barra ou escolha abaixo para consultar os lançamentos por data e banco.")
                pontos = estado.get("selection", {}).get("points", [])
                chave = contexto + "_selecao"
                if pontos:
                    ponto = pontos[-1]
                    escolhido = ponto.get("y")
                    if escolhido not in opcoes:
                        indice = ponto.get("point_index", ponto.get("point_number", -1))
                        escolhido = opcoes[indice] if isinstance(indice, int) and 0 <= indice < len(opcoes) else None
                    if escolhido and st.session_state.get(contexto + "_ultimo_ponto") != escolhido:
                        st.session_state[chave] = escolhido
                        st.session_state[contexto + "_ultimo_ponto"] = escolhido
                selecionado = st.selectbox("Ver lançamentos de", opcoes, index=None, placeholder="Escolha uma categoria ou conta", key=chave)
                if selecionado:
                    detalhes_lancamentos(df_grafico[df_grafico[col_grp].eq(selecionado)], contexto + "_" + selecionado, ocultar_valores)



def renderizar_blocos_cartoes_e_metas(
    df_cartoes: pd.DataFrame,
    df_desp: pd.DataFrame,
    df_orc: pd.DataFrame,
    mes_sel: str,
    titular_sel: str,
    ocultar_valores: bool,
):
    with cartao():
        from financeiro import agrupar_cartoes
        limite_global = agrupar_cartoes(df_cartoes)["limite_total"].sum() if not df_cartoes.empty else 0.0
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

        if not df_desp.empty:
            st.markdown("**Conferir e ajustar os gastos do planejamento**")
            detalhes_gastos(df_desp, df_cartoes, "planejamento_" + mes_sel, ocultar_valores)
        if _perfil_pode_editar(st.session_state.get("perfil_usuario_logado", "")):
            st.button("Ajustar metas e limites", icon=":material/edit:", key="planejamento_ajustar_metas", on_click=_definir_tela, args=("metas",), width="stretch")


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

            cc4, cc5, cc6 = st.columns([1.2, 0.8, 0.8])
            novo_cc_tit = str(row_ed_c["titular"]) if em_edicao_c else "Família / Casa"
            with cc4:
                lim_init = float(row_ed_c["limite_total"]) if em_edicao_c else 5000.0
                novo_cc_lim = entrada_moeda("Limite Total (R$)", min_value=0.0, value=lim_init, step=500.0, format="%.2f", key="cfg_add_cc_lim")
            with cc5:
                fech_init = int(row_ed_c["dia_fechamento"]) if em_edicao_c else 4
                novo_cc_fech = st.number_input("Dia Fech.", min_value=1, max_value=31, value=fech_init, step=1, key="cfg_add_cc_fech")
            with cc6:
                venc_init = int(row_ed_c["dia_vencimento"]) if em_edicao_c else 11
                novo_cc_venc = st.number_input("Dia Venc.", min_value=1, max_value=31, value=venc_init, step=1, key="cfg_add_cc_venc")

            aliases_cc = st.text_input("Outros nomes usados no extrato (separe com ;)",
                                       value=str(row_ed_c.get("aliases", "") or "") if em_edicao_c else "",
                                       key="cfg_cc_aliases", help="Vincula nomes antigos ao cartão sem alterar os lançamentos.")
            b_c1, b_c2 = st.columns([2, 1]) if em_edicao_c else [st.container(), None]
            with b_c1:
                if st.button("Salvar Cartão", type="primary", width="stretch", key="cfg_btn_add_cc", disabled=novo_cc_lim is None):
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
                            "aliases": aliases_cc.strip(),
                        }])
                        salvar_cartoes_tabela(pd.concat([df_base_cc, novo_row_cc], ignore_index=True))
                        st.session_state.pop("edit_cartao_idx", None)
                        st.session_state["feedback_operacao"] = f"Cartão '{nome_limpo}' salvo!"
                        st.rerun()
            if em_edicao_c and b_c2 is not None:
                with b_c2:
                    if st.button("Cancelar", width="stretch", key="cfg_btn_cancel_cc"):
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
                orc_lim_val = entrada_moeda("Limite Mensal (R$)", min_value=0.0, value=lim_o_init, step=100.0, format="%.2f", key="cfg_orc_lim")

            b_o1, b_o2 = st.columns([2, 1]) if em_edicao_o else [st.container(), None]
            with b_o1:
                if st.button("Salvar Meta", type="primary", width="stretch", key="cfg_btn_add_orc", disabled=orc_lim_val is None):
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
                    if st.button("Cancelar", width="stretch", key="cfg_btn_cancel_orc"):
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
                if st.button("Salvar Categoria / Subcategoria", type="primary", width="stretch", key="cfg_salvar_cat_btn"):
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
                    if st.button("Cancelar", width="stretch", key="cfg_btn_cancel_cat"):
                        st.session_state.pop("edit_cat_idx", None)
                        st.rerun()


def renderizar_secao_depara(
    df_regras: pd.DataFrame,
    lista_categorias: list[str],
    mapa_cats: dict[str, list[str]],
    somente_leitura: bool = False,
):
    tela_depara(df_regras, df_lanc, mapa_cats, not somente_leitura, st.session_state.get("ocultar_valores", False))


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

        if st.button("Atualizar Minha Senha", type="primary", width="stretch", key="self_pwd_btn"):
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
    mes_atual = hoje_local().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    if "mes_sel_painel" not in st.session_state or st.session_state["mes_sel_painel"] not in meses_disponiveis:
        ultimo_imp = st.session_state.get("ultimo_mes_importado")
        st.session_state["mes_sel_painel"] = (
            ultimo_imp if ultimo_imp in meses_disponiveis else mes_atual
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
        df_mes_all.loc[df_mes_all["categoria"].eq("Pagamento de fatura"), "_fluxo_tipo"] = "Pagamento de fatura"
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
                width="stretch",
                key="home_vazio_lancar",
                on_click=_definir_tela,
                args=("lancar",),
            )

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

    else:
        with cartao():
            st.markdown('<div class="mb-card-header"><span class="mb-card-title">Orçamento do mês</span></div>', unsafe_allow_html=True)
            st.caption("Defina suas metas para acompanhar quanto ainda pode gastar neste mês.")
            st.button("Definir orçamento", key="home_definir_orcamento", on_click=_definir_tela, args=("metas",))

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
            width="stretch",
            key="home_ver_analises",
            on_click=_definir_tela,
            args=("analises",),
        )

    def _bloco_ultimas_movimentacoes():
        st.markdown('<div class="sec-title">Últimas movimentações</div>', unsafe_allow_html=True)
        origem = st.segmented_control("Origem dos gastos", ["Contas e cartões", "Só contas", "Só cartões"], default="Contas e cartões", key="home_origem_gastos")
        historico = st.session_state.get("historico_financeiro", df_lanc)
        df_rec_tx = ultimos_gastos(historico, df_cartoes, mes_sel, origem or "Contas e cartões")
        st.caption("Últimos gastos efetivos de contas e cartões, até o mês selecionado. Parcelas futuras e pagamento de fatura ficam fora desta lista.")
        blocos_u = []
        for _, r in df_rec_tx.iterrows():
            cat = str(r["categoria"])
            icone, cor_ic, bg_ic = CATEGORIA_STYLE.get(cat, ("💳", "#820AD1", "#F4E9FC"))
            banco_logo = logo_banco(r["conta"])
            blocos_u.append(f'<div class="mb-tx-card"><div class="mb-tx-left"><div class="mb-tx-icon" style="background:{bg_ic};color:{cor_ic}">{icone}</div>'
                           f'<div class="mb-tx-body"><div class="mb-tx-title">{html.escape(str(r["descricao"]))}</div>'
                           f'<div class="mb-tx-sub"><img class="mb-bank-img-sm" src="{banco_logo}" alt="Banco"/><span>{html.escape(cat)} · {data_br(r["data"])}</span></div></div></div>'
                           f'<div class="mb-tx-val desp">− {formatar_brl(r["valor"], ocultar_valores)}</div></div>')
        if not blocos_u:
            st.caption("Nenhum gasto efetivo neste recorte.")
        st.markdown("".join(blocos_u), unsafe_allow_html=True)
        st.button(
            "Ver extrato completo",
            width="stretch",
            key="home_ver_extrato",
            on_click=_definir_tela,
            args=("extrato",),
        )

    _bloco_top_categorias()
    _bloco_ultimas_movimentacoes()

    with cartao():
        st.markdown("**Faturas do mês de vencimento**")
        cards_faturas(st.session_state.get("historico_financeiro", df_lanc), df_cartoes, mes_sel, ocultar_valores)
        st.button("Acompanhar e pagar faturas", key="home_faturas", width="stretch",
                  on_click=_definir_tela, args=("cartoes",))



def _abrir_relatorio(tipo):
    st.session_state["tipo_relatorio"] = tipo
    _definir_tela("relatorios")


def renderizar_hub_mais(eh_admin: bool):
    with st.container(key="ff_menu_mais"):
        st.markdown('<div class="hub-group">Acompanhamento financeiro</div>', unsafe_allow_html=True)
        st.button("Cartões e faturas", icon=":material/credit_card:", key="hub_btn_cartoes", width="stretch", on_click=_definir_tela, args=("cartoes",))
        st.button("DRE · Resultado e grupos de gastos", icon=":material/account_tree:", key="hub_relatorios", width="stretch", on_click=_abrir_relatorio, args=("DRE",))
        st.button("Fluxo de Caixa · Entradas e saídas", icon=":material/stacked_line_chart:", key="hub_fluxo_caixa", width="stretch", on_click=_abrir_relatorio, args=("Fluxo de Caixa",))
        st.button("Planejamento e orçamento", icon=":material/flag:", key="hub_btn_metas", width="stretch", on_click=_definir_tela, args=("metas",))
        st.markdown('<div class="hub-group">Classificação dos lançamentos</div>', unsafe_allow_html=True)
        st.button("Categorias e subcategorias", icon=":material/label:", key="hub_btn_cats", width="stretch", on_click=_definir_tela, args=("categorias",))
        st.button("Regras automáticas · De/Para", icon=":material/rule:", key="hub_btn_depara", width="stretch", on_click=_definir_tela, args=("depara",))
        st.markdown('<div class="hub-group">Conta e administração</div>', unsafe_allow_html=True)
        if eh_admin:
            st.button("Usuários cadastrados e acessos", icon=":material/manage_accounts:", key="hub_btn_usuarios", width="stretch", on_click=_definir_tela, args=("usuarios",))
        st.button("Minha conta e senha", icon=":material/lock:", key="hub_btn_conta", width="stretch", on_click=_definir_tela, args=("conta",))
        st.markdown('<div class="hub-group">Preferências</div>', unsafe_allow_html=True)
        st.toggle("Modo escuro", value=st.session_state.get("modo_escuro_mobills", False), key="w_modo_escuro", on_change=_definir_flag, args=("modo_escuro_mobills", "w_modo_escuro"))
        st.toggle("Layout amplo (computador)", value=not st.session_state.get("layout_celular", True), key="w_layout_amplo", on_change=lambda: st.session_state.update({"layout_celular": not st.session_state.get("w_layout_amplo", False)}))
        st.button("Atualizar dados da planilha", icon=":material/sync:", key="hub_btn_sync", width="stretch", on_click=_atualizar_dados)
        st.button("Sair da conta", icon=":material/logout:", key="hub_btn_sair", width="stretch", on_click=_sair)


# ==============================================================================
# INICIALIZAÇÃO DO APLICATIVO
# ==============================================================================
def dispositivo_celular(headers) -> bool:
    """Define apenas o padrão inicial; a escolha manual persiste nos reruns."""
    agente = headers.get("User-Agent", "")
    return bool(re.search(r"Android|iPhone|iPod|Mobile", agente, re.IGNORECASE))


_celular_inicial = dispositivo_celular(st.context.headers)
for _chave, _padrao in (
    ("modo_escuro_mobills", _celular_inicial),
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
eh_admin = str(perfil_usuario_logado).strip().casefold() in ("administrador", "admin")
if eh_admin:
    concluir_conexao()  # retorno do Pluggy, em qualquer tela

try:
    df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync = carregar_dados()
    df_faturas = carregar_faturas()
    df_rateios = carregar_rateios()
    df_grupos_gastos = carregar_grupos_gastos()
except Exception:
    st.warning("Não foi possível abrir o banco local. Aguarde alguns segundos e tente de novo.")
    if st.button("Recarregar dados", type="primary"):
        st.cache_data.clear()
        st.rerun()
    st.stop()

st.session_state["historico_financeiro"] = df_lanc
st.session_state["faturas_conciliadas"] = df_faturas
st.session_state["rateios_financeiros"] = df_rateios
st.session_state["grupos_gastos"] = df_grupos_gastos

feedback_op = st.session_state.pop("feedback_operacao", "")
if feedback_op:
    st.toast(feedback_op, icon="✅")

ocultar_valores = st.session_state["ocultar_valores"]
modo_escuro = st.session_state["modo_escuro_mobills"]
layout_celular = st.session_state["layout_celular"]

mapa_cats = obter_mapa_categorias(df_cat)
st.session_state["mapa_categorias_app"] = mapa_cats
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

# Cabeçalho e navegação superior. O menu devolve a tela ativa.
menu_ativo = st.session_state.get("tela_ativa", "inicio")
renderizar_topbar(nome_usuario_logado, TITULOS_TELA.get(menu_ativo, ""))
menu_ativo = renderizar_navegacao(perfil_usuario_logado)
if menu_ativo in TELAS_DO_MENU_MAIS:
    renderizar_botao_voltar_mais()


# ==============================================================================
# TELA: INÍCIO
# ==============================================================================
if menu_ativo == "inicio":
    renderizar_inicio(
        nome_usuario=nome_usuario_logado,
        perfil_usuario=perfil_usuario_logado,
        df_lanc=aplicar_rateios(df_lanc, df_rateios),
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
    df_analise = aplicar_rateios(df_lanc, df_rateios)
    meses_com_dados = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = hoje_local().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    if "mes_sel_painel" not in st.session_state or st.session_state["mes_sel_painel"] not in meses_disponiveis:
        ultimo_imp = st.session_state.get("ultimo_mes_importado")
        st.session_state["mes_sel_painel"] = (
            ultimo_imp if ultimo_imp in meses_disponiveis else mes_atual
        )

    mes_sel = st.session_state["mes_sel_painel"]
    idx_mes = meses_disponiveis.index(mes_sel)

    titular_sel = "Todos"
    opcoes_conta = ["Todas"] + sorted({grupo_conta(c, df_cartoes) for c in df_lanc["conta"].dropna() if str(c).strip()})
    conta_sel = st.selectbox("Conta / Cartão", opcoes_conta, key="pill_filtro_conta")

    ocultar_nao_operacional = st.toggle(
        "🔒 Ocultar Resgates de Aplicação (Cofrinho) e Transferências no resultado",
        value=True,
        key="toggle_ignorar_nao_operacional",
        help="Separa resgates de cofrinho/aplicações e transferências para que resgates de aplicação não pareçam receita operacional.",
    )

    df_mes = df_analise[df_analise["mes_ref"] == mes_sel].copy()
    if titular_sel != "Todos":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
    if conta_sel != "Todas":
        df_mes = filtrar_conta(df_mes, conta_sel, df_cartoes)

    if not df_mes.empty:
        df_mes["_fluxo_tipo"] = df_mes.apply(classificar_natureza_fluxo, axis=1)
        df_mes.loc[df_mes["categoria"].eq("Pagamento de fatura"), "_fluxo_tipo"] = "Pagamento de fatura"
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
            df_analise, df_desp, mes_sel, meses_disponiveis, idx_mes,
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
                df_analise, df_desp, mes_sel, meses_disponiveis, idx_mes,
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
                man_valor = entrada_moeda("Valor (R$)", min_value=0.01, step=10.0, format="%.2f", key="man_valor")
            with m_c3:
                man_data = st.date_input("Data", value=hoje_local(), format="DD/MM/YYYY", key="man_data")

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
                    value=contas_sugeridas[0] if contas_sugeridas else "Conta Itaú",
                    key="man_conta",
                )

            m_c7, m_c8 = st.columns(2)
            man_tit = "Família / Casa"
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

            if st.button("Salvar Lançamento", type="primary", width="stretch", key="man_salvar_btn", disabled=man_valor is None):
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
                    salvar_lancamentos(ajustar_competencias(df_manual, df_cartoes, df_faturas))
                    st.session_state["ultimo_mes_importado"] = mes_str
                    st.session_state["mes_sel_painel"] = mes_str
                    st.session_state["feedback_operacao"] = "Lançamento salvo com sucesso!"
                    st.rerun()

    else:
        tela_importacao(df_lanc, df_cartoes, df_regras, ocultar_valores, eh_admin=eh_admin)

# ==============================================================================
# TELA 3: EXTRATO (TIMELINE + LOGOTIPO DA INSTITUIÇÃO + EXCLUSÃO/EDIÇÃO)
# ==============================================================================
elif menu_ativo == "extrato":
    if df_lanc.empty:
        st.info("Ainda não há lançamentos gravados.")
    else:
        filtro_tit_ext = "Todos"
        busca = st.text_input("Buscar lançamento", placeholder="Ex: Supermercado, Uber...", key="ext_filtro_busca")
        with st.popover("Filtros do extrato", icon=":material/filter_list:", width="stretch"):
            filtro_mes_ext = st.selectbox("Mês", ["Todos"] + sorted(df_lanc["mes_ref"].unique().tolist(), reverse=True),
                                        key="ext_filtro_mes", format_func=lambda m: m if m == "Todos" else mes_br(m))
            filtro_cat_ext = st.selectbox("Categoria", ["Todas"] + sorted(df_lanc["categoria"].unique().tolist()), key="ext_filtro_categoria")

        df_view = df_lanc.sort_values(["data", "id_transacao"], ascending=[False, False]).copy()
        if busca.strip():
            df_view = df_view[df_view["descricao"].str.contains(busca, case=False, na=False, regex=False)]
        if filtro_mes_ext != "Todos":
            df_view = df_view[df_view["mes_ref"] == filtro_mes_ext]
        if filtro_tit_ext != "Todos":
            df_view = df_view[df_view["titular"] == filtro_tit_ext]
        if filtro_cat_ext != "Todas":
            ids_rateados = df_rateios.loc[df_rateios["categoria"].eq(filtro_cat_ext), "id_transacao"] if not df_rateios.empty else []
            df_view = df_view[df_view["categoria"].eq(filtro_cat_ext) | df_view["id_transacao"].isin(ids_rateados)]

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

        renderizar_extrato(df_view, df_lanc, mapa_cats, df_rateios,
                           pode_editar=_perfil_pode_editar(perfil_usuario_logado), ocultar=ocultar_valores,
                           estilos=CATEGORIA_STYLE,
                           obter_logo=lambda conta: gerar_logo_instituicao_uri(mapa_inst_contas.get(str(conta).strip().lower(), inferir_instituicao_por_nome(conta)))[0])

# ==============================================================================
# TELA 4: HUB "MAIS" & SUB-TELAS (CARTÕES, METAS, CATEGORIAS, DE-PARA, MEMBROS, USUÁRIOS)
# ==============================================================================
elif menu_ativo == "mais":
    renderizar_hub_mais(eh_admin=eh_admin)

elif menu_ativo == "relatorios":
    tela_relatorios(df_lanc, df_cartoes, ocultar_valores)

elif menu_ativo == "cartoes":
    tela_faturas(df_lanc, df_cartoes, lista_titulares, salvar_lancamentos,
                 _perfil_pode_editar(perfil_usuario_logado), ocultar_valores)
    st.divider()
    st.subheader("Cadastro dos cartões")
    renderizar_secao_cartoes(
        df_cartoes=df_cartoes,
        lista_titulares=lista_titulares,
        ocultar_valores=ocultar_valores,
        somente_leitura=(perfil_usuario_logado == "Visualizador"),
    )

elif menu_ativo == "metas":
    from telas_financeiras import selecionar_mes
    from detalhes_ui import detalhes_gastos
    mes_planejado = selecionar_mes("planejamento_revisao")
    gastos_planejados = preparar(aplicar_rateios(df_lanc, st.session_state.get("rateios_financeiros")), df_cartoes)
    gastos_planejados = gastos_planejados[gastos_planejados["mes_ref"].eq(mes_planejado) & gastos_planejados["tipo"].eq("Despesa") & ~gastos_planejados["_pagamento"] & gastos_planejados["_natureza"].eq("Operacional")]
    with cartao():
        st.markdown("**Conferir e ajustar os gastos do planejamento**")
        detalhes_gastos(gastos_planejados, df_cartoes, "metas_revisao_" + mes_planejado, ocultar_valores)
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

elif menu_ativo == "conta":
    renderizar_secao_alterar_propria_senha(usuario_logado)

elif menu_ativo == "usuarios":
    if not eh_admin:
        st.warning("A gestão de usuários está disponível para administradores.")
        st.stop()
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

            if st.button("Cadastrar Usuário", type="primary", width="stretch", key="adm_btn_criar_usr"):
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
                        if st.button("💾 Salvar Alterações", width="stretch", key=f"adm_save_u_{usr_id}"):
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
                            width="stretch",
                            key=f"adm_del_u_{usr_id}",
                            disabled=(eh_ultimo_admin or usr_id == usuario_logado),
                        ):
                            df_u_rest = df_usuarios_atual.drop(index=idx_u).reset_index(drop=True)
                            salvar_usuarios_tabela(df_u_rest)
                            st.session_state["feedback_operacao"] = f"Usuário '{nome_u}' excluído!"
                            st.rerun()

