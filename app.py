from datetime import date, datetime, timedelta
import html
import pandas as pd
import plotly.express as px
import streamlit as st
from google_services import (
    adicionar_categoria_subcategoria,
    carregar_dados,
    reescrever_lancamentos,
    salvar_cartoes_tabela,
    salvar_lancamentos,
    salvar_membros_tabela,
    salvar_novas_regras,
    salvar_orcamento_tabela,
    salvar_regras_tabela,
    upload_arquivo_drive,
)
from parsers import (
    aplicar_regras_classificacao,
    gerar_hash_transacao,
    parse_ofx,
    parse_pdf_fatura,
)

# ==============================================================================
# CONFIGURAÇÃO DA PÁGINA & DESIGN SYSTEM MOBILLS (CLARO & ESCURO + CARTÕES)
# ==============================================================================
st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💜",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MOBILLS_PALETTE = [
    "#7C3AED", "#EC4899", "#F59E0B", "#10B981",
    "#3B82F6", "#8B5CF6", "#F97316", "#14B8A6",
    "#6366F1", "#E11D48", "#84CC16", "#64748B",
]

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
}

CATEGORIA_STYLE = {
    "Alimentação": ("🛒", "#F59E0B", "#FEF3C7"),
    "Moradia": ("🏠", "#3B82F6", "#DBEAFE"),
    "Transporte": ("🚗", "#8B5CF6", "#EDE9FE"),
    "Saúde": ("💊", "#EC4899", "#FCE7F3"),
    "Lazer": ("✈️", "#14B8A6", "#CCFBF1"),
    "Assinaturas": ("📱", "#6366F1", "#E0E7FF"),
    "Educação": ("📚", "#F97316", "#FFEDD5"),
    "Receitas": ("💰", "#10B981", "#D1FAE5"),
    "Outros": ("📦", "#64748B", "#F1F5F9"),
    "A Classificar": ("🏷️", "#7C3AED", "#F3E8FF"),
}

MESES_NOMES_PT = {
    "01": "Janeiro", "02": "Fevereiro", "03": "Março", "04": "Abril",
    "05": "Maio", "06": "Junho", "07": "Julho", "08": "Agosto",
    "09": "Setembro", "10": "Outubro", "11": "Novembro", "12": "Dezembro",
}

DIAS_SEMANA_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def injetar_estilo_mobills(dark_mode: bool = False):
    if dark_mode:
        tokens_css = """
            --mobills-bg: #0D0B14;
            --mobills-card: #171426;
            --mobills-card-alt: #1F1B33;
            --mobills-border: #2B2545;
            --mobills-text: #F8FAFC;
            --mobills-text-sec: #A5B4FC;
            --mobills-row-line: #26203E;
            --mobills-track-bg: #2B2545;
            --mobills-pill-soft: #291D47;
            --mobills-pill-soft-txt: #D8B4FE;
            --mobills-user-soft: #231F38;
            --mobills-user-txt: #CBD5E1;
            --shadow-card: 0 6px 20px rgba(0, 0, 0, 0.35);
            --shadow-hero: 0 12px 30px rgba(76, 29, 149, 0.45);
        """
        dark_overrides = """
            /* Ajustes nativos do Streamlit para Modo Escuro Mobills */
            div[data-testid="stVerticalBlockBorderWrapper"] {
                background-color: var(--mobills-card) !important;
                border-color: var(--mobills-border) !important;
            }
            div[data-testid="stExpander"] {
                background-color: var(--mobills-card) !important;
                border-color: var(--mobills-border) !important;
            }
            div[data-testid="stExpander"] summary,
            div[data-testid="stExpander"] summary p {
                color: var(--mobills-text) !important;
            }
            label, .stRadio label, .stCheckbox label, .stToggle label, p, span {
                color: var(--mobills-text);
            }
            div[data-baseweb="select"] > div,
            div[data-baseweb="input"] > div,
            input[type="text"],
            input[type="password"],
            input[type="number"] {
                background-color: var(--mobills-card-alt) !important;
                color: var(--mobills-text) !important;
                border-color: var(--mobills-border) !important;
            }
            ul[role="listbox"], li[role="option"] {
                background-color: var(--mobills-card-alt) !important;
                color: var(--mobills-text) !important;
            }
            div.stButton > button:not([kind="primary"]) {
                background-color: var(--mobills-card-alt) !important;
                color: var(--mobills-text) !important;
                border: 1px solid var(--mobills-border) !important;
            }
        """
    else:
        tokens_css = """
            --mobills-bg: #F3F4F8;
            --mobills-card: #FFFFFF;
            --mobills-card-alt: #F8FAFC;
            --mobills-border: #EBEBF2;
            --mobills-text: #1E1B4B;
            --mobills-text-sec: #64748B;
            --mobills-row-line: #F1F5F9;
            --mobills-track-bg: #EDE9FE;
            --mobills-pill-soft: #F3E8FF;
            --mobills-pill-soft-txt: #6D28D9;
            --mobills-user-soft: #F1F5F9;
            --mobills-user-txt: #334155;
            --shadow-card: 0 4px 18px rgba(76, 29, 149, 0.05);
            --shadow-hero: 0 10px 28px rgba(109, 40, 217, 0.24);
        """
        dark_overrides = ""

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        :root {{
            --mobills-purple-dark: #4C1D95;
            --mobills-purple: #6D28D9;
            --mobills-purple-light: #8B5CF6;
            --mobills-green: #00B86B;
            --mobills-red: #FF3B5C;
            --mobills-amber: #F59E0B;
            {tokens_css}
        }}

        html, body, [class*="css"] {{
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
            color: var(--mobills-text);
        }}

        .stApp {{
            background-color: var(--mobills-bg);
        }}

        {dark_overrides}

        #MainMenu {{ visibility: hidden; }}
        footer {{ visibility: hidden; }}
        header[data-testid="stHeader"] {{
            background: transparent !important;
        }}

        .block-container {{
            padding-top: 1.05rem !important;
            padding-bottom: 3.5rem !important;
            max-width: 1080px !important;
        }}

        /* =====================================================================
           HERO ROXO MOBILLS
           ===================================================================== */
        .mobills-hero {{
            background: linear-gradient(135deg, #3B0764 0%, #6D28D9 55%, #8B5CF6 100%);
            border-radius: 24px;
            padding: 20px 24px 22px 24px;
            color: #FFFFFF !important;
            box-shadow: var(--shadow-hero);
            margin-bottom: 14px;
            position: relative;
            overflow: hidden;
        }}
        .mobills-hero * {{
            color: #FFFFFF;
        }}
        .mobills-hero::after {{
            content: "";
            position: absolute;
            top: -50px; right: -40px;
            width: 180px; height: 180px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.07);
            pointer-events: none;
        }}
        .mobills-hero-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 14px;
        }}
        .mobills-brand {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .mobills-avatar {{
            width: 38px;
            height: 38px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.18);
            border: 1.5px solid rgba(255, 255, 255, 0.35);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.15rem;
        }}
        .mobills-greeting {{
            font-size: 0.96rem;
            font-weight: 700;
            line-height: 1.2;
        }}
        .mobills-period-pill {{
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.28);
            padding: 5px 13px;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
        }}
        .mobills-balance-center {{
            text-align: center;
            margin: 6px 0 18px 0;
        }}
        .mobills-balance-label {{
            font-size: 0.8rem;
            font-weight: 500;
            opacity: 0.85;
            margin-bottom: 4px;
        }}
        .mobills-balance-value {{
            font-size: clamp(1.65rem, 3.6vw, 2.3rem);
            font-weight: 800;
            letter-spacing: -0.03em;
            font-variant-numeric: tabular-nums;
            line-height: 1.15;
        }}
        .mobills-balance-sub {{
            font-size: 0.76rem;
            opacity: 0.88;
            margin-top: 4px;
        }}
        .mobills-hero-pills {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 12px;
        }}
        .mobills-pill-box {{
            background: rgba(255, 255, 255, 0.13);
            backdrop-filter: blur(6px);
            border: 1px solid rgba(255, 255, 255, 0.18);
            border-radius: 16px;
            padding: 11px 14px;
            display: flex;
            align-items: center;
            gap: 11px;
        }}
        .mobills-arrow-circle {{
            width: 34px;
            height: 34px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 1rem;
            flex-shrink: 0;
        }}
        .mobills-arrow-up {{ background: #00B86B; }}
        .mobills-arrow-down {{ background: #FF3B5C; }}
        .mobills-pill-info {{ min-width: 0; }}
        .mobills-pill-title {{ font-size: 0.74rem; opacity: 0.88; font-weight: 500; }}
        .mobills-pill-amount {{
            font-size: clamp(0.95rem, 2.2vw, 1.15rem);
            font-weight: 800;
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}

        /* =====================================================================
           NAVEGAÇÃO ESTILO APP MOBILLS
           ===================================================================== */
        div[data-testid="stTabs"] [role="tablist"] {{
            background-color: var(--mobills-card);
            padding: 6px;
            border-radius: 18px;
            border: 1px solid var(--mobills-border);
            box-shadow: var(--shadow-card);
            gap: 6px;
            overflow-x: auto;
            flex-wrap: nowrap !important;
            scrollbar-width: none;
            margin-bottom: 14px;
        }}
        div[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar {{
            display: none;
        }}
        div[data-testid="stTabs"] button[role="tab"] {{
            border-radius: 12px !important;
            padding: 9px 16px !important;
            font-weight: 700 !important;
            font-size: 0.86rem !important;
            color: var(--mobills-text-sec) !important;
            background: transparent !important;
            border: none !important;
            white-space: nowrap !important;
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            background: linear-gradient(135deg, #6D28D9 0%, #8B5CF6 100%) !important;
            color: #FFFFFF !important;
            box-shadow: 0 4px 12px rgba(109, 40, 217, 0.25) !important;
        }}
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] [data-baseweb="tab-border"] {{
            display: none !important;
        }}

        /* =====================================================================
           CARDS, CARTÕES DE CRÉDITO & ORÇAMENTO MOBILLS
           ===================================================================== */
        .mb-card-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 10px;
        }}
        .mb-card-title {{
            font-size: 0.98rem;
            font-weight: 800;
            color: var(--mobills-text);
            margin: 0;
        }}
        .mb-card-badge {{
            font-size: 0.74rem;
            font-weight: 700;
            color: var(--mobills-pill-soft-txt);
            background: var(--mobills-pill-soft);
            padding: 3px 10px;
            border-radius: 999px;
        }}

        /* Card Visual de Cartão de Crédito (Limite + Fechamento + Vencimento) */
        .mb-cc-item {{
            padding: 12px 0;
            border-bottom: 1px solid var(--mobills-row-line);
        }}
        .mb-cc-item:last-child {{
            border-bottom: none;
        }}
        .mb-cc-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 6px;
        }}
        .mb-cc-left {{
            display: flex;
            align-items: center;
            gap: 10px;
            min-width: 0;
        }}
        .mb-cc-chip {{
            width: 38px;
            height: 38px;
            border-radius: 12px;
            background: linear-gradient(135deg, #5B21B6 0%, #8B5CF6 100%);
            color: #FFFFFF !important;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.05rem;
            flex-shrink: 0;
        }}
        .mb-cc-name {{
            font-size: 0.9rem;
            font-weight: 800;
            color: var(--mobills-text);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-cc-dates {{
            font-size: 0.72rem;
            color: var(--mobills-text-sec);
        }}
        .mb-cc-status {{
            font-size: 0.7rem;
            font-weight: 700;
            padding: 2px 8px;
            border-radius: 999px;
            white-space: nowrap;
            flex-shrink: 0;
        }}
        .mb-cc-status.open {{ background: #E6F9F0; color: #009E5C; }}
        .mb-cc-status.today {{ background: #FEF3C7; color: #B45309; }}
        .mb-cc-status.closed {{ background: #FFEBEE; color: #E11D48; }}
        .mb-cc-nums {{
            display: flex;
            justify-content: space-between;
            font-size: 0.76rem;
            color: var(--mobills-text-sec);
            margin-top: 6px;
            font-variant-numeric: tabular-nums;
        }}
        .mb-cc-nums strong {{
            color: var(--mobills-text);
        }}

        /* Lista de Contas / Cartões */
        .mb-account-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 10px 4px;
            border-bottom: 1px solid var(--mobills-row-line);
        }}
        .mb-account-row:last-child {{ border-bottom: none; }}
        .mb-account-left {{ display: flex; align-items: center; gap: 11px; }}
        .mb-account-icon {{
            width: 38px;
            height: 38px;
            border-radius: 12px;
            background: var(--mobills-pill-soft);
            color: var(--mobills-pill-soft-txt);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.1rem;
        }}
        .mb-account-name {{ font-size: 0.88rem; font-weight: 700; color: var(--mobills-text); }}
        .mb-account-sub {{ font-size: 0.73rem; color: var(--mobills-text-sec); }}
        .mb-account-val {{
            font-size: 0.92rem;
            font-weight: 800;
            color: var(--mobills-text);
            font-variant-numeric: tabular-nums;
        }}

        /* Legenda Rankeada Donut */
        .mb-cat-legend-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 7px 0;
            border-bottom: 1px dashed var(--mobills-row-line);
            font-size: 0.82rem;
        }}
        .mb-cat-legend-row:last-child {{ border-bottom: none; }}
        .mb-cat-dot-wrap {{ display: flex; align-items: center; gap: 8px; min-width: 0; }}
        .mb-cat-dot {{ width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }}
        .mb-cat-name {{
            font-weight: 700;
            color: var(--mobills-text);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-cat-vals {{ text-align: right; font-variant-numeric: tabular-nums; flex-shrink: 0; color: var(--mobills-text); }}
        .mb-cat-pct {{ font-size: 0.72rem; font-weight: 700; color: var(--mobills-text-sec); margin-left: 6px; }}

        /* Planejamento Mensal */
        .mb-budget-item {{ padding: 10px 0; border-bottom: 1px solid var(--mobills-row-line); }}
        .mb-budget-item:last-child {{ border-bottom: none; }}
        .mb-budget-head {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; gap: 8px; }}
        .mb-budget-cat-left {{ display: flex; align-items: center; gap: 9px; }}
        .mb-budget-circle {{
            width: 30px; height: 30px; border-radius: 50%;
            display: flex; align-items: center; justify-content: center; font-size: 0.9rem;
        }}
        .mb-budget-title {{ font-size: 0.86rem; font-weight: 700; color: var(--mobills-text); }}
        .mb-budget-right {{ text-align: right; font-variant-numeric: tabular-nums; }}
        .mb-budget-spent {{ font-size: 0.84rem; font-weight: 800; color: var(--mobills-text); }}
        .mb-budget-rem {{ font-size: 0.72rem; color: var(--mobills-text-sec); }}
        .mb-progress-bg {{
            width: 100%; height: 8px; background: var(--mobills-track-bg);
            border-radius: 999px; overflow: hidden;
        }}
        .mb-progress-bar {{ height: 100%; border-radius: 999px; }}

        /* Feed de Transações Agrupado */
        .mb-date-header {{
            font-size: 0.78rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--mobills-pill-soft-txt);
            margin: 14px 2px 6px 2px;
        }}
        .mb-tx-card {{
            background: var(--mobills-card);
            border: 1px solid var(--mobills-border);
            border-radius: 16px;
            padding: 11px 14px;
            margin-bottom: 7px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            box-shadow: var(--shadow-card);
        }}
        .mb-tx-left {{ display: flex; align-items: center; gap: 11px; min-width: 0; flex: 1; }}
        .mb-tx-icon {{
            width: 40px; height: 40px; border-radius: 50%;
            display: flex; align-items: center; justify-content: center;
            font-size: 1.05rem; flex-shrink: 0;
        }}
        .mb-tx-body {{ min-width: 0; flex: 1; }}
        .mb-tx-title {{
            font-size: 0.88rem; font-weight: 700; color: var(--mobills-text);
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-bottom: 3px;
        }}
        .mb-tx-sub {{
            display: flex; flex-wrap: wrap; align-items: center; gap: 5px;
            font-size: 0.73rem; color: var(--mobills-text-sec);
        }}
        .mb-tag-cat {{
            background: var(--mobills-pill-soft);
            color: var(--mobills-pill-soft-txt);
            padding: 1px 7px; border-radius: 999px; font-weight: 700;
        }}
        .mb-tag-user {{
            background: var(--mobills-user-soft);
            color: var(--mobills-user-txt);
            padding: 1px 7px; border-radius: 999px; font-weight: 600;
        }}
        .mb-tx-val {{
            font-size: 0.94rem; font-weight: 800; font-variant-numeric: tabular-nums;
            white-space: nowrap; flex-shrink: 0;
        }}
        .mb-tx-val.rec {{ color: var(--mobills-green) !important; }}
        .mb-tx-val.desp {{ color: var(--mobills-red) !important; }}

        /* Faixa de Métricas Secundárias */
        .mb-kpi-strip {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 14px;
        }}
        .mb-kpi-mini {{
            background: var(--mobills-card);
            border: 1px solid var(--mobills-border);
            border-radius: 16px;
            padding: 12px 14px;
            box-shadow: var(--shadow-card);
        }}
        .mb-kpi-mini-lbl {{ font-size: 0.73rem; font-weight: 600; color: var(--mobills-text-sec); }}
        .mb-kpi-mini-val {{
            font-size: 1.02rem; font-weight: 800; color: var(--mobills-text);
            font-variant-numeric: tabular-nums; margin-top: 2px;
        }}
        .mb-kpi-mini-sub {{
            font-size: 0.72rem; color: var(--mobills-pill-soft-txt); font-weight: 600;
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }}

        /* Tela de Login Mobills */
        .mobills-login-card {{
            background: linear-gradient(135deg, #3B0764 0%, #6D28D9 60%, #8B5CF6 100%);
            color: #FFFFFF !important;
            padding: 30px 24px;
            border-radius: 24px;
            text-align: center;
            box-shadow: var(--shadow-hero);
            margin-bottom: 16px;
        }}
        .mobills-login-card * {{ color: #FFFFFF !important; }}

        /* Botões Touch-Friendly */
        div.stButton > button {{
            min-height: 46px !important;
            border-radius: 14px !important;
            font-weight: 700 !important;
            font-size: 0.9rem !important;
        }}
        div.stButton > button[kind="primary"] {{
            background: linear-gradient(135deg, #6D28D9 0%, #8B5CF6 100%) !important;
            border: none !important;
            color: #FFFFFF !important;
            box-shadow: 0 4px 14px rgba(109, 40, 217, 0.28) !important;
        }}

        @media (max-width: 768px) {{
            .block-container {{
                padding-top: 0.65rem !important;
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
            }}
            .mobills-hero {{ padding: 16px 16px 18px 16px; border-radius: 20px; }}
            .mobills-hero-pills {{ gap: 8px; }}
            .mobills-pill-box {{ padding: 9px 10px; gap: 8px; }}
            .mobills-arrow-circle {{ width: 28px; height: 28px; font-size: 0.85rem; }}
            .mb-kpi-strip {{ grid-template-columns: 1fr; gap: 8px; }}
            .mb-kpi-mini {{
                display: flex; align-items: center; justify-content: space-between;
                padding: 10px 14px;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def formatar_brl(valor: float, ocultar: bool = False) -> str:
    if ocultar:
        return "R$ •••••"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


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


def verificar_acesso() -> bool:
    pin_correto = str(st.secrets.get("app_config", {}).get("family_pin", ""))
    if not pin_correto:
        return True

    if st.session_state.get("autenticado"):
        return True

    _, col_centro, _ = st.columns([1, 1.3, 1])
    with col_centro:
        st.markdown(
            """
            <div class="mobills-login-card">
                <div style="font-size: 2.4rem; margin-bottom: 6px;">💜</div>
                <div style="font-size: 1.4rem; font-weight: 800; letter-spacing: -0.02em;">Finanças da Família</div>
                <div style="font-size: 0.84rem; opacity: 0.88; margin-top: 4px;">
                    Gestão financeira familiar • Celular & Computador
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.container(border=True):
            pin_digitado = st.text_input(
                "PIN de Acesso da Casa",
                type="password",
                max_chars=8,
                placeholder="Digite o PIN",
                key="login_pin_input",
            )
            if st.button("Entrar no App", type="primary", use_container_width=True, key="login_entrar_btn"):
                if pin_digitado == pin_correto:
                    st.session_state["autenticado"] = True
                    st.rerun()
                else:
                    st.error("PIN incorreto. Tente novamente.")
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


def mes_anterior_str(mes_ref: str) -> str:
    ano, mes = map(int, mes_ref.split("-"))
    if mes == 1:
        return f"{ano - 1}-12"
    return f"{ano}-{mes - 1:02d}"


def aplicar_tema_plotly(fig, dark_mode: bool = False, altura: int = 270):
    cor_texto = "#E2E8F0" if dark_mode else "#1E1B4B"
    cor_grid = "rgba(148, 163, 184, 0.14)" if dark_mode else "rgba(15, 23, 42, 0.06)"
    fig.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif", color=cor_texto, size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
        margin=dict(t=10, b=8, l=6, r=6),
        height=altura,
        hoverlabel=dict(
            bgcolor="#4C1D95",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
            font_color="#FFFFFF",
        ),
    )
    fig.update_yaxes(gridcolor=cor_grid)
    return fig


def renderizar_hero_mobills(
    mes_sel: str,
    saldo: float,
    receitas: float,
    despesas: float,
    taxa_poupanca: float,
    ocultar: bool,
):
    mes_titulo = formatar_mes_extenso(mes_sel)
    st.markdown(
        f"""
        <div class="mobills-hero">
            <div class="mobills-hero-top">
                <div class="mobills-brand">
                    <div class="mobills-avatar">👨‍👩‍👧‍👦</div>
                    <div>
                        <div class="mobills-greeting">Finanças da Família</div>
                        <div style="font-size: 0.74rem; opacity: 0.85;">Controle Familiar Integrado</div>
                    </div>
                </div>
                <div class="mobills-period-pill">📅 {html.escape(mes_titulo)}</div>
            </div>
            <div class="mobills-balance-center">
                <div class="mobills-balance-label">Saldo do período</div>
                <div class="mobills-balance-value">{formatar_brl(saldo, ocultar)}</div>
                <div class="mobills-balance-sub">Economia mensal: <b>{taxa_poupanca:.1f}%</b> da receita</div>
            </div>
            <div class="mobills-hero-pills">
                <div class="mobills-pill-box">
                    <div class="mobills-arrow-circle mobills-arrow-up">↑</div>
                    <div class="mobills-pill-info">
                        <div class="mobills-pill-title">Receitas</div>
                        <div class="mobills-pill-amount">{formatar_brl(receitas, ocultar)}</div>
                    </div>
                </div>
                <div class="mobills-pill-box">
                    <div class="mobills-arrow-circle mobills-arrow-down">↓</div>
                    <div class="mobills-pill-info">
                        <div class="mobills-pill-title">Despesas</div>
                        <div class="mobills-pill-amount">{formatar_brl(despesas, ocultar)}</div>
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def renderizar_cartoes_credito_mobills(
    df_cartoes: pd.DataFrame,
    df_desp_mes: pd.DataFrame,
    mes_sel: str,
    titular_sel: str,
    ocultar: bool,
):
    if df_cartoes.empty:
        st.caption("Cadastre os cartões da família na aba **⚙️ Mais & Metas** para acompanhar limite e fechamento.")
        return

    df_c = df_cartoes.copy()
    if titular_sel != "Todos os membros":
        df_c = df_c[df_c["titular"].isin([titular_sel, "Família / Casa"])]

    if df_c.empty:
        st.caption("Nenhum cartão vinculado a este membro.")
        return

    hoje = date.today()
    mes_corrente = hoje.strftime("%Y-%m")
    blocos = []

    for _, rc in df_c.iterrows():
        nome_cartao = str(rc["cartao"]).strip()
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
            cor_barra = "#FF3B5C"
        elif pct_uso >= 70:
            cor_barra = "#F59E0B"
        else:
            cor_barra = "#7C3AED"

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
                        <div class="mb-cc-chip">💳</div>
                        <div style="min-width:0;">
                            <div class="mb-cc-name">{html.escape(nome_cartao)} <span style="font-weight:500; font-size:0.75rem; opacity:0.78;">({html.escape(tit_cartao)})</span></div>
                            <div class="mb-cc-dates">Fecha dia {dia_fech:02d} • Vence dia {dia_venc:02d}</div>
                        </div>
                    </div>
                    <span class="mb-cc-status {status_cls}">{status_txt}</span>
                </div>
                <div class="mb-progress-bg">
                    <div class="mb-progress-bar" style="width: {largura:.1f}%; background: {cor_barra};"></div>
                </div>
                <div class="mb-cc-nums">
                    <span>Fatura: <strong>{formatar_brl(fatura_atual, ocultar)}</strong> ({pct_uso:.0f}%)</span>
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
        icone, cor_cat, bg_cat = CATEGORIA_STYLE.get(cat_raw, ("📌", "#6D28D9", "#F3E8FF"))
        orc = float(r["Orçado"])
        real = float(r["Realizado"])
        saldo_orc = float(r["Saldo_Orc"])
        pct = float(r["Pct_Uso"])
        largura = min(pct, 100.0)

        if orc <= 0:
            cor_barra = "#8B5CF6"
            sub_txt = "Sem limite definido"
        elif pct > 100:
            cor_barra = "#FF3B5C"
            sub_txt = f"Excedeu {formatar_brl(abs(saldo_orc), ocultar)}"
        elif pct >= 80:
            cor_barra = "#F59E0B"
            sub_txt = f"Restam {formatar_brl(saldo_orc, ocultar)} ({pct:.0f}%)"
        else:
            cor_barra = "#00B86B"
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


# ==============================================================================
# INICIALIZAÇÃO DO APLICATIVO
# ==============================================================================
if "modo_escuro_mobills" not in st.session_state:
    st.session_state["modo_escuro_mobills"] = False

if not verificar_acesso():
    injetar_estilo_mobills(st.session_state["modo_escuro_mobills"])
    st.stop()

df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes = carregar_dados()
mapa_cats = obter_mapa_categorias(df_cat)
lista_categorias = sorted(list(mapa_cats.keys()))

lista_titulares = sorted(
    list(
        {t for t in df_membros["titular"].dropna().tolist() if str(t).strip()}
        | {t for t in df_lanc["titular"].dropna().tolist() if str(t).strip()}
        | {"Família / Casa"}
    )
)

# Barra Superior Estilo Mobills: Status + Modo Escuro + Privacidade + Sair
col_u1, col_u2, col_u3, col_u4 = st.columns([2.4, 1.15, 1.25, 0.85])
with col_u1:
    st.caption(f"☁️ Sincronizado • {len(df_lanc)} lançamentos")
with col_u2:
    modo_escuro = st.toggle("🌙 Escuro", key="modo_escuro_mobills")
with col_u3:
    ocultar_valores = st.toggle("👁️ Ocultar", value=False, key="toggle_privacidade_mobills")
with col_u4:
    if st.button("🔒 Sair", use_container_width=True, key="btn_bloquear_topo"):
        st.session_state["autenticado"] = False
        st.rerun()

injetar_estilo_mobills(modo_escuro)

# Navegação Principal em 4 Abas Estilo Mobills
aba_painel, aba_lancar, aba_extrato, aba_config = st.tabs(
    ["🏠 Início", "➕ Novo / Importar", "🧾 Transações", "⚙️ Mais & Metas"]
)

# ==============================================================================
# ABA 1: INÍCIO (DASHBOARD MOBILLS)
# ==============================================================================
with aba_painel:
    meses_com_dados = sorted(df_lanc["mes_ref"].dropna().unique().tolist(), reverse=True)
    mes_atual = datetime.now().strftime("%Y-%m")
    meses_disponiveis = meses_com_dados if meses_com_dados else [mes_atual]
    if mes_atual not in meses_disponiveis:
        meses_disponiveis = sorted(list(set(meses_disponiveis + [mes_atual])), reverse=True)

    mes_default = st.session_state.get("ultimo_mes_importado")
    if mes_default not in meses_disponiveis:
        mes_default = meses_com_dados[0] if meses_com_dados else mes_atual

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        mes_sel = st.selectbox(
            "Mês",
            meses_disponiveis,
            index=meses_disponiveis.index(mes_default),
            format_func=formatar_mes_extenso,
            key="painel_filtro_mes",
        )
    with col_f2:
        titulares_filtro = ["Todos os membros"] + sorted(df_lanc["titular"].dropna().unique().tolist())
        titular_sel = st.selectbox("Membro", titulares_filtro, index=0, key="painel_filtro_titular")
    with col_f3:
        contas = ["Todas as contas"] + sorted(df_lanc["conta"].dropna().unique().tolist())
        conta_sel = st.selectbox("Conta / Cartão", contas, index=0, key="painel_filtro_conta")
    with col_f4:
        cats_filtro = ["Todas categorias"] + sorted(df_lanc["categoria"].dropna().unique().tolist())
        cat_sel = st.selectbox("Categoria", cats_filtro, index=0, key="painel_filtro_categoria")

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    if titular_sel != "Todos os membros":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
    if conta_sel != "Todas as contas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]
    if cat_sel != "Todas categorias":
        df_mes = df_mes[df_mes["categoria"] == cat_sel]

    receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas
    taxa_poupanca = ((saldo / receitas) * 100) if receitas > 0 else 0.0

    # Hero Card Roxo Estilo Mobills
    renderizar_hero_mobills(mes_sel, saldo, receitas, despesas, taxa_poupanca, ocultar_valores)

    df_desp = df_mes[df_mes["tipo"] == "Despesa"].copy()

    # Card de Cartões de Crédito (Limite + Fechamento + Vencimento) sempre acessível
    col_cc_top, col_ct_top = st.columns(2)
    with col_cc_top:
        with st.container(border=True):
            limite_global = df_cartoes["limite_total"].sum() if not df_cartoes.empty else 0.0
            badge_lim = f"Limite: {formatar_brl(limite_global, ocultar_valores)}" if limite_global > 0 else "Limites"
            st.markdown(
                f'<div class="mb-card-header"><span class="mb-card-title">💳 Cartões de Crédito</span>'
                f'<span class="mb-card-badge">{badge_lim}</span></div>',
                unsafe_allow_html=True,
            )
            renderizar_cartoes_credito_mobills(df_cartoes, df_desp, mes_sel, titular_sel, ocultar_valores)

    with col_ct_top:
        with st.container(border=True):
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">🏦 Resumo por Conta / Cartão</span>'
                '<span class="mb-card-badge">Consumo</span></div>',
                unsafe_allow_html=True,
            )
            if df_desp.empty:
                st.caption("Nenhuma despesa registrada neste período.")
            else:
                resumo_conta = (
                    df_desp.groupby("conta", as_index=False)
                    .agg(valor=("valor", "sum"), qtd=("id_transacao", "count"))
                    .sort_values("valor", ascending=False)
                )
                acc_rows = []
                for _, rct in resumo_conta.iterrows():
                    pct_ct = (rct["valor"] / despesas * 100) if despesas > 0 else 0.0
                    acc_rows.append(
                        f"""
                        <div class="mb-account-row">
                            <div class="mb-account-left">
                                <div class="mb-account-icon">💰</div>
                                <div>
                                    <div class="mb-account-name">{html.escape(str(rct['conta']))}</div>
                                    <div class="mb-account-sub">{int(rct['qtd'])} lançamentos • {pct_ct:.0f}% do total</div>
                                </div>
                            </div>
                            <div class="mb-account-val">{formatar_brl(rct['valor'], ocultar_valores)}</div>
                        </div>
                        """
                    )
                st.markdown("".join(acc_rows), unsafe_allow_html=True)

    if df_desp.empty:
        st.info(
            f"Nenhuma despesa registrada em **{formatar_mes_extenso(mes_sel)}** para os filtros selecionados. "
            "Acesse a aba **➕ Novo / Importar** para registrar um lançamento ou subir um extrato."
        )
    else:
        qtd_tx = len(df_desp)
        ticket_medio = despesas / qtd_tx if qtd_tx else 0.0
        maior_gasto = df_desp.loc[df_desp["valor"].idxmax()]

        st.markdown(
            f"""
            <div class="mb-kpi-strip">
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">🧾 Lançamentos no mês</div>
                    <div class="mb-kpi-mini-val">{qtd_tx} despesas</div>
                </div>
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">📊 Ticket médio</div>
                    <div class="mb-kpi-mini-val">{formatar_brl(ticket_medio, ocultar_valores)}</div>
                </div>
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">🔥 Maior gasto ({html.escape(str(maior_gasto['titular']))})</div>
                    <div class="mb-kpi-mini-val">{formatar_brl(maior_gasto['valor'], ocultar_valores)}</div>
                    <div class="mb-kpi-mini-sub">{html.escape(str(maior_gasto['descricao']))}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Linha 2 Mobills: Despesas por Categoria (Donut + Legenda Rankeada) & Planejamento Mensal
        col_m1, col_m2 = st.columns([1.15, 1])

        with col_m1:
            with st.container(border=True):
                st.markdown(
                    '<div class="mb-card-header"><span class="mb-card-title">Despesas por categoria</span>'
                    '<span class="mb-card-badge">Visão Geral</span></div>',
                    unsafe_allow_html=True,
                )
                resumo_cat = (
                    df_desp.groupby("categoria", as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=False)
                    .reset_index(drop=True)
                )
                resumo_cat["pct"] = (resumo_cat["valor"] / despesas * 100).round(1)

                c_donut, c_leg = st.columns([1, 1.05])
                with c_donut:
                    fig_cat = px.pie(
                        resumo_cat,
                        values="valor",
                        names="categoria",
                        hole=0.62,
                        color_discrete_sequence=MOBILLS_PALETTE,
                    )
                    borda_donut = "#171426" if modo_escuro else "#FFFFFF"
                    cor_sub_donut = "#A5B4FC" if modo_escuro else "#64748B"
                    fig_cat.update_traces(
                        textinfo="none",
                        marker=dict(line=dict(color=borda_donut, width=2)),
                    )
                    total_centro = "•••••" if ocultar_valores else formatar_brl(despesas)
                    fig_cat.update_layout(
                        showlegend=False,
                        annotations=[
                            dict(
                                text=f"<span style='font-size:11px;color:{cor_sub_donut}'>Total</span><br><b>{total_centro}</b>",
                                x=0.5,
                                y=0.5,
                                font_size=12,
                                showarrow=False,
                            )
                        ],
                    )
                    aplicar_tema_plotly(fig_cat, dark_mode=modo_escuro, altura=250)
                    st.plotly_chart(fig_cat, use_container_width=True, config=PLOTLY_CONFIG, key="chart_dist_categoria")

                with c_leg:
                    leg_items = []
                    for idx_c, rc in resumo_cat.head(7).iterrows():
                        cor_dot = MOBILLS_PALETTE[idx_c % len(MOBILLS_PALETTE)]
                        ic_cat = CATEGORIA_STYLE.get(str(rc["categoria"]), ("📌", cor_dot, "#F3E8FF"))[0]
                        leg_items.append(
                            f"""
                            <div class="mb-cat-legend-row">
                                <div class="mb-cat-dot-wrap">
                                    <span class="mb-cat-dot" style="background:{cor_dot};"></span>
                                    <span class="mb-cat-name">{ic_cat} {html.escape(str(rc['categoria']))}</span>
                                </div>
                                <div class="mb-cat-vals">
                                    <b>{formatar_brl(rc['valor'], ocultar_valores)}</b>
                                    <span class="mb-cat-pct">{rc['pct']:.0f}%</span>
                                </div>
                            </div>
                            """
                        )
                    st.markdown("".join(leg_items), unsafe_allow_html=True)

        with col_m2:
            with st.container(border=True):
                st.markdown(
                    '<div class="mb-card-header"><span class="mb-card-title">Planejamento mensal</span>'
                    '<span class="mb-card-badge">Metas</span></div>',
                    unsafe_allow_html=True,
                )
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

        # Linha 3: Gastos por Membro & Top Subcategorias
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            with st.container(border=True):
                st.markdown(
                    '<div class="mb-card-header"><span class="mb-card-title">Gastos por Membro da Família</span>'
                    '<span class="mb-card-badge">Titulares</span></div>',
                    unsafe_allow_html=True,
                )
                resumo_tit = (
                    df_desp.groupby("titular", as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=False)
                )
                resumo_tit["pct"] = (resumo_tit["valor"] / despesas * 100).round(1)
                resumo_tit["texto"] = resumo_tit.apply(
                    lambda r: f"{r['pct']:.0f}%" if ocultar_valores else f"{formatar_brl(r['valor'])} ({r['pct']:.0f}%)",
                    axis=1,
                )
                fig_tit = px.bar(
                    resumo_tit,
                    x="titular",
                    y="valor",
                    text="texto",
                    color="titular",
                    color_discrete_sequence=MOBILLS_PALETTE,
                )
                fig_tit.update_traces(textposition="outside", marker_line_width=0)
                fig_tit.update_layout(
                    showlegend=False,
                    xaxis_title="",
                    yaxis_title="",
                    yaxis=dict(showticklabels=False, showgrid=False, range=[0, resumo_tit["valor"].max() * 1.28]),
                    xaxis=dict(showgrid=False),
                )
                aplicar_tema_plotly(fig_tit, dark_mode=modo_escuro, altura=255)
                st.plotly_chart(fig_tit, use_container_width=True, config=PLOTLY_CONFIG, key="chart_gastos_titular")

        with col_c2:
            with st.container(border=True):
                st.markdown(
                    '<div class="mb-card-header"><span class="mb-card-title">Top Subcategorias</span>'
                    '<span class="mb-card-badge">Detalhe</span></div>',
                    unsafe_allow_html=True,
                )
                resumo_sub = (
                    df_desp.groupby(["categoria", "subcategoria"], as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=True)
                )
                resumo_sub["rotulo"] = resumo_sub["categoria"] + " › " + resumo_sub["subcategoria"]
                resumo_sub["texto"] = resumo_sub["valor"].apply(lambda v: formatar_brl(v, ocultar_valores))
                fig_sub = px.bar(
                    resumo_sub.tail(8),
                    x="valor",
                    y="rotulo",
                    orientation="h",
                    text="texto",
                    color="categoria",
                    color_discrete_sequence=MOBILLS_PALETTE,
                )
                fig_sub.update_traces(textposition="outside", marker_line_width=0)
                fig_sub.update_layout(
                    showlegend=False,
                    xaxis_title="",
                    yaxis_title="",
                    xaxis=dict(showticklabels=False, showgrid=False, range=[0, resumo_sub["valor"].max() * 1.35]),
                    yaxis=dict(showgrid=False),
                )
                aplicar_tema_plotly(fig_sub, dark_mode=modo_escuro, altura=255)
                st.plotly_chart(fig_sub, use_container_width=True, config=PLOTLY_CONFIG, key="chart_detalhe_subcat")

        # Linha 4: Balanço Mensal Histórico
        with st.container(border=True):
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">Balanço Mensal (Receitas × Despesas)</span>'
                '<span class="mb-card-badge">Histórico</span></div>',
                unsafe_allow_html=True,
            )
            df_evo = df_lanc.copy()
            if titular_sel != "Todos os membros":
                df_evo = df_evo[df_evo["titular"] == titular_sel]
            if conta_sel != "Todas as contas":
                df_evo = df_evo[df_evo["conta"] == conta_sel]
            evo_grp = df_evo.groupby(["mes_ref", "tipo"], as_index=False)["valor"].sum()
            fig_evo = px.bar(
                evo_grp,
                x="mes_ref",
                y="valor",
                color="tipo",
                barmode="group",
                color_discrete_map={"Receita": "#00B86B", "Despesa": "#FF3B5C"},
            )
            fig_evo.update_traces(marker_line_width=0)
            fig_evo.update_layout(
                xaxis_title="",
                yaxis_title="",
                legend_title="",
                yaxis=dict(showticklabels=not ocultar_valores),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            aplicar_tema_plotly(fig_evo, dark_mode=modo_escuro, altura=265)
            st.plotly_chart(fig_evo, use_container_width=True, config=PLOTLY_CONFIG, key="chart_evolucao_mensal")

        with st.expander("🧩 Ver Matriz Cruzada (Membro da Família × Conta / Cartão)"):
            matriz_tc = pd.pivot_table(
                df_desp,
                values="valor",
                index="titular",
                columns="conta",
                aggfunc="sum",
                fill_value=0.0,
            )
            matriz_tc["Total Membro"] = matriz_tc.sum(axis=1)
            matriz_tc = matriz_tc.sort_values("Total Membro", ascending=False)
            st.dataframe(matriz_tc.map(lambda v: formatar_brl(v, ocultar_valores)), use_container_width=True)

# ==============================================================================
# ABA 2: NOVO LANÇAMENTO RÁPIDO OU IMPORTAR ARQUIVO
# ==============================================================================
with aba_lancar:
    modo_entrada = st.radio(
        "Modo de lançamento",
        ["✍️ Novo Lançamento Rápido (Despesa / Receita)", "📤 Importar Extrato OFX ou Fatura PDF"],
        horizontal=True,
        label_visibility="collapsed",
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
                st.success(f"Adicionado: {nova_cat_imp} › {nova_sub_imp or 'Geral'}")
                st.rerun()
            else:
                st.warning("Informe o nome da categoria.")

    if modo_entrada.startswith("✍️"):
        with st.container(border=True):
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">✍️ Novo Lançamento</span>'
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
                    value=contas_sugeridas[0] if contas_sugeridas else "Nubank",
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
                        "arquivo_origem": "Lançamento Manual",
                    }])
                    salvar_lancamentos(df_manual)
                    st.session_state["ultimo_mes_importado"] = mes_str
                    st.success("Lançamento salvo com sucesso!")
                    st.rerun()

    else:
        with st.container(border=True):
            st.markdown(
                '<div class="mb-card-header"><span class="mb-card-title">📤 Importar Extrato ou Fatura</span>'
                '<span class="mb-card-badge">OFX & PDF</span></div>',
                unsafe_allow_html=True,
            )

            col_i1, col_i2, col_i3 = st.columns([1.6, 1.4, 0.9])
            with col_i1:
                nome_conta = st.text_input("Nome da Conta ou Cartão", placeholder="Ex: Nubank, Itaú CC, BB", key="imp_nome_conta")
            with col_i2:
                titular_arquivo = st.selectbox("Titular Padrão do Arquivo", lista_titulares, index=0, key="imp_titular_padrao")
            with col_i3:
                ano_fatura = st.number_input("Ano (PDF)", min_value=2020, max_value=2035, value=datetime.now().year, key="imp_ano_fatura")

            arquivo = st.file_uploader("Selecione o arquivo OFX ou PDF", type=["ofx", "pdf"], key="imp_file_uploader")

            if arquivo and nome_conta.strip():
                if st.button("Processar Arquivo", type="primary", use_container_width=True, key="imp_processar_btn"):
                    file_bytes = arquivo.getvalue()
                    ext = arquivo.name.split(".")[-1].lower()

                    with st.spinner("Lendo lançamentos e arquivando no Google Drive..."):
                        if ext == "ofx":
                            df_lido = parse_ofx(file_bytes, nome_conta.strip(), arquivo.name, titular_arquivo)
                            mime = "application/x-ofx"
                        else:
                            df_lido = parse_pdf_fatura(
                                file_bytes, nome_conta.strip(), arquivo.name, int(ano_fatura), titular_arquivo
                            )
                            mime = "application/pdf"

                        if df_lido.empty:
                            st.warning("Não foi possível identificar lançamentos neste arquivo. Verifique o formato do PDF.")
                        else:
                            mes_principal = df_lido["mes_ref"].mode()[0]
                            link_drive, aviso_drive = upload_arquivo_drive(file_bytes, arquivo.name, mime, mes_principal)

                            ids_existentes = set(df_lanc["id_transacao"].astype(str).tolist())
                            df_novos = df_lido[~df_lido["id_transacao"].isin(ids_existentes)].copy()
                            df_novos = aplicar_regras_classificacao(df_novos, df_regras)

                            st.session_state["df_pendente"] = df_novos
                            st.session_state["link_drive"] = link_drive
                            st.session_state["aviso_drive"] = aviso_drive
                            st.session_state["qtd_duplicados"] = len(df_lido) - len(df_novos)

        if "df_pendente" in st.session_state:
            df_pend = st.session_state["df_pendente"]
            if st.session_state.get("link_drive"):
                st.success(f"Arquivo salvo no Google Drive! [Abrir no Drive]({st.session_state['link_drive']})")
            elif st.session_state.get("aviso_drive"):
                st.warning(st.session_state["aviso_drive"])

            if st.session_state.get("qtd_duplicados", 0) > 0:
                st.info(f"{st.session_state['qtd_duplicados']} lançamento(s) já existiam na planilha e foram ignorados.")

            if df_pend.empty:
                st.warning("Nenhum lançamento inédito para gravar.")
            else:
                st.markdown(f"**Conferir e Classificar ({len(df_pend)} novos lançamentos)**")

                tits_escolhidos = []
                cats_escolhidas = []
                subs_escolhidas = []
                novas_regras = []

                for seq_idx, (_, row) in enumerate(df_pend.iterrows()):
                    uid = f"{seq_idx}_{row['id_transacao']}"
                    with st.container(border=True):
                        c_desc, c_val = st.columns([3, 1])
                        cor_tipo = "🟢" if row["tipo"] == "Receita" else "🔴"
                        c_desc.markdown(f"**{row['descricao']}**\n\n`{row['data']}` • {cor_tipo} {row['tipo']}")
                        c_val.markdown(f"**{formatar_brl(row['valor'])}**")

                        col_tit, col_cat, col_sub = st.columns([1.1, 1.2, 1.2])
                        tit_atual = row.get("titular", "Família / Casa")
                        if tit_atual not in lista_titulares:
                            tit_atual = lista_titulares[0]
                        with col_tit:
                            tit_esc = st.selectbox(
                                "Titular",
                                lista_titulares,
                                index=lista_titulares.index(tit_atual),
                                key=f"tit_{uid}",
                            )

                        cat_atual = row["categoria"] if row["categoria"] in lista_categorias else "A Classificar"
                        with col_cat:
                            cat_esc = st.selectbox(
                                "Categoria",
                                lista_categorias,
                                index=lista_categorias.index(cat_atual),
                                key=f"cat_{uid}",
                            )
                        subs_disponiveis = mapa_cats.get(cat_esc, ["Geral"])
                        sub_atual = row["subcategoria"] if row["subcategoria"] in subs_disponiveis else subs_disponiveis[0]
                        with col_sub:
                            sub_esc = st.selectbox(
                                "Subcategoria",
                                subs_disponiveis,
                                index=subs_disponiveis.index(sub_atual),
                                key=f"sub_{uid}",
                            )

                        tits_escolhidos.append(tit_esc)
                        cats_escolhidas.append(cat_esc)
                        subs_escolhidas.append(sub_esc)

                        if row["categoria"] == "A Classificar" and cat_esc != "A Classificar":
                            if st.checkbox(
                                "Salvar regra automática para este estabelecimento",
                                key=f"reg_{uid}",
                            ):
                                palavra = " ".join(row["descricao"].split()[:2])
                                novas_regras.append((palavra, cat_esc, sub_esc))

                if st.button("Gravar no Google Sheets", type="primary", use_container_width=True, key="imp_gravar_sheets_btn"):
                    df_pend["titular"] = tits_escolhidos
                    df_pend["categoria"] = cats_escolhidas
                    df_pend["subcategoria"] = subs_escolhidas
                    salvar_lancamentos(df_pend)
                    salvar_novas_regras(novas_regras)
                    st.session_state["ultimo_mes_importado"] = df_pend["mes_ref"].mode()[0]
                    del st.session_state["df_pendente"]
                    st.success("Lançamentos gravados na planilha da família com sucesso!")
                    st.rerun()

# ==============================================================================
# ABA 3: TRANSAÇÕES (TIMELINE AGRUPADA POR DATA + EDIÇÃO EM TABELA)
# ==============================================================================
with aba_extrato:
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
            <div class="mb-kpi-strip">
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">↑ Receitas filtradas</div>
                    <div class="mb-kpi-mini-val" style="color:#00B86B;">{formatar_brl(rec_f, ocultar_valores)}</div>
                </div>
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">↓ Despesas filtradas</div>
                    <div class="mb-kpi-mini-val" style="color:#FF3B5C;">{formatar_brl(desp_f, ocultar_valores)}</div>
                </div>
                <div class="mb-kpi-mini">
                    <div class="mb-kpi-mini-lbl">⚖️ Balanço filtrado</div>
                    <div class="mb-kpi-mini-val">{formatar_brl(saldo_f, ocultar_valores)}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        modo_extrato = st.radio(
            "Visualização",
            ["📱 Timeline Agrupada por Data (Mobills)", "🖥️ Edição Rápida em Tabela (PC)"],
            horizontal=True,
            label_visibility="collapsed",
            key="ext_modo_visualizacao",
        )

        if modo_extrato.startswith("📱"):
            st.caption(f"Mostrando {min(len(df_view), 70)} de {len(df_view)} transações.")
            blocos_tx = []
            data_anterior = None

            for _, r in df_view.head(70).iterrows():
                data_atual = str(r["data"])[:10]
                if data_atual != data_anterior:
                    blocos_tx.append(f'<div class="mb-date-header">{html.escape(formatar_data_grupo_mobills(data_atual))}</div>')
                    data_anterior = data_atual

                cat = str(r["categoria"])
                sub = str(r["subcategoria"])
                icone, cor_ic, bg_ic = CATEGORIA_STYLE.get(cat, ("💳", "#6D28D9", "#F3E8FF"))
                desc_safe = html.escape(str(r["descricao"]))
                tit_safe = html.escape(str(r["titular"]))
                conta_safe = html.escape(str(r["conta"]))
                cat_sub_safe = html.escape(f"{cat} › {sub}")
                eh_rec = r["tipo"] == "Receita"
                sinal = "+" if eh_rec else "-"
                cls_val = "rec" if eh_rec else "desp"

                blocos_tx.append(
                    f"""
                    <div class="mb-tx-card">
                        <div class="mb-tx-left">
                            <div class="mb-tx-icon" style="background:{bg_ic}; color:{cor_ic};">{icone}</div>
                            <div class="mb-tx-body">
                                <div class="mb-tx-title">{desc_safe}</div>
                                <div class="mb-tx-sub">
                                    <span class="mb-tag-cat">{cat_sub_safe}</span>
                                    <span class="mb-tag-user">👤 {tit_safe}</span>
                                    <span>• {conta_safe}</span>
                                </div>
                            </div>
                        </div>
                        <div class="mb-tx-val {cls_val}">{sinal} {formatar_brl(r['valor'], ocultar_valores)}</div>
                    </div>
                    """
                )
            st.markdown("".join(blocos_tx), unsafe_allow_html=True)

        else:
            st.caption("Clique nas células de **Titular**, **Categoria** ou **Subcategoria** para editar e salvar:")
            todas_subs = sorted(list({s for subs in mapa_cats.values() for s in subs}))

            df_editado = st.data_editor(
                df_view[["id_transacao", "data", "descricao", "titular", "categoria", "subcategoria", "conta", "tipo", "valor"]],
                use_container_width=True,
                hide_index=True,
                disabled=["id_transacao", "data", "descricao", "conta", "tipo", "valor"],
                column_config={
                    "id_transacao": None,
                    "data": "Data",
                    "descricao": "Descrição",
                    "titular": st.column_config.SelectboxColumn("Titular", options=lista_titulares, required=True),
                    "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
                    "subcategoria": st.column_config.SelectboxColumn("Subcategoria", options=todas_subs, required=True),
                    "conta": "Conta",
                    "tipo": "Tipo",
                    "valor": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f"),
                },
                key="editor_lancamentos",
            )

            if st.button("Salvar Alterações na Planilha", type="primary", key="ext_salvar_alteracoes_btn"):
                mapa_edicao = df_editado.set_index("id_transacao")[["titular", "categoria", "subcategoria"]].to_dict("index")
                df_atualizado = df_lanc.copy()
                for idx, r in df_atualizado.iterrows():
                    tid = r["id_transacao"]
                    if tid in mapa_edicao:
                        df_atualizado.at[idx, "titular"] = mapa_edicao[tid]["titular"]
                        df_atualizado.at[idx, "categoria"] = mapa_edicao[tid]["categoria"]
                        df_atualizado.at[idx, "subcategoria"] = mapa_edicao[tid]["subcategoria"]
                reescrever_lancamentos(df_atualizado)
                st.success("Alterações salvas na planilha!")
                st.rerun()

# ==============================================================================
# ABA 4: MAIS & METAS (CARTÕES, MEMBROS, CATEGORIAS, ORÇAMENTO & REGRAS)
# ==============================================================================
with aba_config:
    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">💳 Cartões de Crédito (Limite e Fechamento)</span>'
            '<span class="mb-card-badge">Faturas</span></div>',
            unsafe_allow_html=True,
        )
        st.caption("Cadastre o nome do cartão exatamente como você importa nos lançamentos (ex: Nubank, Itaú Visa) para calcular o limite disponível.")
        cartoes_editado = st.data_editor(
            df_cartoes[["cartao", "titular", "limite_total", "dia_fechamento", "dia_vencimento"]],
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "cartao": st.column_config.TextColumn("Nome do Cartão", required=True),
                "titular": st.column_config.SelectboxColumn("Titular", options=lista_titulares, default="Família / Casa", required=True),
                "limite_total": st.column_config.NumberColumn("Limite Total (R$)", min_value=0.0, format="R$ %.2f", required=True),
                "dia_fechamento": st.column_config.NumberColumn("Dia Fechamento", min_value=1, max_value=31, step=1, default=5),
                "dia_vencimento": st.column_config.NumberColumn("Dia Vencimento", min_value=1, max_value=31, step=1, default=12),
            },
            key="editor_cartoes_credito",
        )
        if st.button("Salvar Cartões de Crédito", type="primary", key="cfg_salvar_cartoes_btn"):
            salvar_cartoes_tabela(cartoes_editado)
            st.success("Cartões de crédito atualizados com sucesso!")
            st.rerun()

    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">👨‍👩‍👧‍👦 Membros / Titulares da Família</span>'
            '<span class="mb-card-badge">Perfis</span></div>',
            unsafe_allow_html=True,
        )
        membros_editado = st.data_editor(
            df_membros[["titular", "perfil"]],
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "titular": st.column_config.TextColumn("Nome do Titular / Membro", required=True),
                "perfil": st.column_config.TextColumn("Perfil / Observação", default="Membro"),
            },
            key="editor_membros",
        )
        if st.button("Salvar Membros da Família", key="cfg_salvar_membros_btn"):
            salvar_membros_tabela(membros_editado)
            st.success("Lista de membros atualizada com sucesso!")
            st.rerun()

    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">🎯 Planejamento Mensal (Metas de Orçamento)</span>'
            '<span class="mb-card-badge">Tetos</span></div>',
            unsafe_allow_html=True,
        )
        orc_editado = st.data_editor(
            df_orc[["categoria", "subcategoria", "limite_mensal"]],
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
                "subcategoria": st.column_config.TextColumn("Subcategoria", default="Geral"),
                "limite_mensal": st.column_config.NumberColumn("Limite Mensal (R$)", min_value=0.0, format="R$ %.2f"),
            },
            key="editor_orcamento",
        )
        if st.button("Salvar Metas de Orçamento", key="cfg_salvar_orc_btn"):
            salvar_orcamento_tabela(orc_editado)
            st.success("Orçamento atualizado com sucesso!")
            st.rerun()

    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">🏷️ Categorias e Subcategorias</span>'
            '<span class="mb-card-badge">Estrutura</span></div>',
            unsafe_allow_html=True,
        )
        c_cfg1, c_cfg2, c_cfg3 = st.columns([1.4, 1.4, 1])
        with c_cfg1:
            cat_nova = st.text_input("Nome da Categoria", placeholder="Ex: Lazer, Investimentos...", key="cfg_nova_categoria")
        with c_cfg2:
            sub_nova = st.text_input("Nome da Subcategoria", placeholder="Ex: Cinema, Renda Fixa...", key="cfg_nova_subcategoria")
        with c_cfg3:
            tipo_novo = st.selectbox("Natureza", ["Despesa", "Receita"], key="cfg_natureza_nova")

        if st.button("Salvar Nova Categoria / Subcategoria", key="cfg_salvar_cat_btn"):
            if cat_nova.strip():
                adicionar_categoria_subcategoria(cat_nova, sub_nova, tipo_novo)
                st.success(f"Cadastrado: **{cat_nova.strip()}** › **{sub_nova.strip() or 'Geral'}**")
                st.rerun()
            else:
                st.warning("Digite o nome da categoria.")

        with st.expander("Ver árvore completa de Categorias e Subcategorias"):
            st.dataframe(df_cat.sort_values(["tipo", "categoria", "subcategoria"]), use_container_width=True, hide_index=True)

    with st.expander("🤖 Gerenciar Regras Automáticas de Classificação (De-Para)"):
        todas_subs_cfg = sorted(list({s for subs in mapa_cats.values() for s in subs}))
        regras_editadas = st.data_editor(
            df_regras[["palavra_chave", "categoria", "subcategoria"]],
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "palavra_chave": st.column_config.TextColumn("Palavra-chave no Extrato", required=True),
                "categoria": st.column_config.SelectboxColumn("Categoria", options=lista_categorias, required=True),
                "subcategoria": st.column_config.SelectboxColumn("Subcategoria", options=todas_subs_cfg, required=True),
            },
            key="editor_regras_de_para",
        )
        if st.button("Salvar Regras Automáticas", key="cfg_salvar_regras_btn"):
            salvar_regras_tabela(regras_editadas)
            st.success("Regras automáticas atualizadas!")
            st.rerun()
