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
# CONFIGURAÇÃO DA PÁGINA & DESIGN SYSTEM MOBILLS (RESPONSIVO CELULAR + PC)
# ==============================================================================
st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💜",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MOBILLS_PALETTE = [
    "#0EA5E9", "#8B5CF6", "#EF4444", "#2563EB",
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
    "Educação": ("📚", "#8B5CF6", "#EDE9FE"),
    "Receitas": ("💰", "#00B86B", "#D1FAE5"),
    "Outros": ("📦", "#F97316", "#FFEDD5"),
    "A Classificar": ("🏷️", "#7C3AED", "#F3E8FF"),
}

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
        val = st.segmented_control(
            rotulo,
            options=opcoes,
            default=default,
            selection_mode="single",
            label_visibility="collapsed",
            key=key,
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
            --mobills-pill-idle-bg: #211C36;
            --mobills-pill-idle-txt: #CBD5E1;
            --mobills-user-soft: #231F38;
            --mobills-user-txt: #CBD5E1;
            --shadow-card: 0 4px 16px rgba(0, 0, 0, 0.35);
            --shadow-hero: 0 10px 26px rgba(76, 29, 149, 0.45);
        """
        dark_overrides = """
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
        """
    else:
        tokens_css = """
            --mobills-bg: #F4F5F9;
            --mobills-card: #FFFFFF;
            --mobills-card-alt: #F1F2F6;
            --mobills-border: #E6E8F0;
            --mobills-text: #1E1B4B;
            --mobills-text-sec: #64748B;
            --mobills-row-line: #F1F5F9;
            --mobills-track-bg: #EDE9FE;
            --mobills-pill-soft: #F3E8FF;
            --mobills-pill-soft-txt: #6D28D9;
            --mobills-pill-idle-bg: #F1F3F9;
            --mobills-pill-idle-txt: #475569;
            --mobills-user-soft: #F1F5F9;
            --mobills-user-txt: #334155;
            --shadow-card: 0 3px 14px rgba(76, 29, 149, 0.04);
            --shadow-hero: 0 8px 24px rgba(91, 33, 182, 0.24);
        """
        dark_overrides = ""

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        /* ZERO ANIMAÇÕES E TRANSIÇÕES */
        *, *::before, *::after {{
            animation: none !important;
            animation-duration: 0s !important;
            transition: none !important;
            transition-duration: 0s !important;
            scroll-behavior: auto !important;
        }}
        div[data-testid="stStatusWidget"],
        div[data-testid="stDecoration"],
        .stSpinner {{
            display: none !important;
        }}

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
            display: none !important;
        }}

        /* LINHA TOTAL DO APP (FULL WIDTH) */
        .block-container {{
            padding-top: 0.65rem !important;
            padding-bottom: 4.5rem !important;
            padding-left: 1.15rem !important;
            padding-right: 1.15rem !important;
            max-width: 100% !important;
            width: 100% !important;
        }}

        /* =====================================================================
           LINHAS COMPACTAS INLINE (CABEÇALHO E TERMÔMETRO) EM QUALQUER TELA
           ===================================================================== */
        div[data-testid="stHorizontalBlock"]:has(.mb-inline-row) {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 5px !important;
            margin-bottom: 0 !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-inline-row) > div[data-testid="stColumn"] {{
            width: auto !important;
            min-width: 0 !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-inline-row) > div[data-testid="stColumn"]:first-child {{
            flex: 1 1 auto !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-inline-row) > div[data-testid="stColumn"]:not(:first-child) {{
            flex: 0 0 auto !important;
        }}

        /* CABEÇALHO UNIFICADO MOBILLS (BOTÃO SAIR NO CABEÇALHO) */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.mb-header-anchor) {{
            background: linear-gradient(135deg, #4C1D95 0%, #6D28D9 60%, #7C3AED 100%) !important;
            border: none !important;
            border-radius: 18px !important;
            padding: 9px 12px !important;
            box-shadow: var(--shadow-hero) !important;
            margin-bottom: 8px !important;
        }}
        .mb-header-brand {{
            display: flex;
            align-items: center;
            gap: 9px;
            color: #FFFFFF !important;
            min-width: 0;
        }}
        .mb-header-logo {{
            width: 34px;
            height: 34px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.18);
            border: 1.5px solid rgba(255, 255, 255, 0.35);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1rem;
            flex-shrink: 0;
        }}
        .mb-header-title {{
            font-size: 0.96rem;
            font-weight: 800;
            color: #FFFFFF !important;
            line-height: 1.15;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-header-sub {{
            font-size: 0.7rem;
            color: rgba(255, 255, 255, 0.84) !important;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.mb-header-anchor) div.stButton > button {{
            background: rgba(255, 255, 255, 0.16) !important;
            color: #FFFFFF !important;
            border: 1px solid rgba(255, 255, 255, 0.28) !important;
            min-height: 34px !important;
            height: 34px !important;
            padding: 0 9px !important;
            border-radius: 999px !important;
            font-size: 0.78rem !important;
            font-weight: 700 !important;
            white-space: nowrap !important;
        }}

        /* =====================================================================
           TERMÔMETRO DE ATUALIZAÇÃO SEMPRE VISÍVEL
           ===================================================================== */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.mb-thermo-anchor) {{
            background: var(--mobills-card) !important;
            border: 1px solid var(--mobills-border) !important;
            border-radius: 14px !important;
            padding: 7px 12px !important;
            margin-bottom: 8px !important;
            box-shadow: var(--shadow-card) !important;
        }}
        .mb-thermo-wrap {{
            display: flex;
            flex-direction: column;
            gap: 4px;
            min-width: 0;
        }}
        .mb-thermo-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            font-size: 0.74rem;
        }}
        .mb-thermo-label {{
            font-weight: 700;
            color: var(--mobills-text);
            display: flex;
            align-items: center;
            gap: 5px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-thermo-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #00B86B;
            display: inline-block;
            flex-shrink: 0;
        }}
        .mb-thermo-time {{
            color: var(--mobills-text-sec);
            font-weight: 600;
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
            flex-shrink: 0;
        }}
        .mb-thermo-bar-bg {{
            width: 100%;
            height: 5px;
            border-radius: 999px;
            background: var(--mobills-track-bg);
            overflow: hidden;
        }}
        .mb-thermo-bar-fill {{
            height: 100%;
            border-radius: 999px;
            background: linear-gradient(90deg, #00B86B 0%, #7C3AED 100%);
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.mb-thermo-anchor) div.stButton > button {{
            min-height: 32px !important;
            height: 32px !important;
            padding: 0 10px !important;
            border-radius: 999px !important;
            font-size: 0.76rem !important;
            background: var(--mobills-pill-soft) !important;
            color: var(--mobills-pill-soft-txt) !important;
            border: none !important;
            white-space: nowrap !important;
        }}

        /* =====================================================================
           ABAS DE NAVEGAÇÃO MOBILLS
           ===================================================================== */
        div[data-testid="stTabs"] [role="tablist"] {{
            background-color: var(--mobills-card);
            padding: 4px;
            border-radius: 15px;
            border: 1px solid var(--mobills-border);
            box-shadow: var(--shadow-card);
            gap: 4px;
            overflow-x: auto;
            flex-wrap: nowrap !important;
            scrollbar-width: none;
            margin-bottom: 10px;
        }}
        div[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar {{ display: none; }}
        div[data-testid="stTabs"] button[role="tab"] {{
            border-radius: 11px !important;
            padding: 8px 13px !important;
            font-weight: 700 !important;
            font-size: 0.83rem !important;
            color: var(--mobills-text-sec) !important;
            background: transparent !important;
            border: none !important;
            white-space: nowrap !important;
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            background: #6D28D9 !important;
            color: #FFFFFF !important;
        }}
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] [data-baseweb="tab-border"] {{
            display: none !important;
        }}

        /* =====================================================================
           PÍLULAS DE FILTRO FÁCIL (CORES CLARAS/ROXAS — SEM BOTÃO PRETO!)
           ===================================================================== */
        div[data-testid="stSegmentedControl"] {{
            width: 100% !important;
        }}
        div[data-testid="stSegmentedControl"] > div {{
            display: flex !important;
            flex-wrap: wrap !important;
            gap: 6px !important;
            background: transparent !important;
            border: none !important;
        }}
        div[data-testid="stSegmentedControl"] button {{
            background-color: var(--mobills-pill-idle-bg) !important;
            color: var(--mobills-pill-idle-txt) !important;
            border: 1px solid var(--mobills-border) !important;
            border-radius: 999px !important;
            font-weight: 700 !important;
            font-size: 0.79rem !important;
            padding: 6px 13px !important;
            min-height: 34px !important;
            white-space: nowrap !important;
            flex: 0 0 auto !important;
        }}
        div[data-testid="stSegmentedControl"] button[aria-checked="true"],
        div[data-testid="stSegmentedControl"] button[aria-selected="true"],
        div[data-testid="stSegmentedControl"] button[kind="segmented_controlActive"] {{
            background-color: #6D28D9 !important;
            color: #FFFFFF !important;
            border-color: #6D28D9 !important;
        }}
        div[data-testid="stSegmentedControl"] button[aria-checked="true"] p,
        div[data-testid="stSegmentedControl"] button[aria-selected="true"] p {{
            color: #FFFFFF !important;
        }}

        /* SELETOR DE MÊS CENTRALIZADO (< Outubro 2026 >) */
        div[data-testid="stHorizontalBlock"]:has(.mb-month-nav) {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            justify-content: space-between !important;
            margin: 8px 0 6px 0 !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-month-nav) > div[data-testid="stColumn"] {{
            width: auto !important;
            min-width: 0 !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-month-nav) > div[data-testid="stColumn"]:nth-child(2) {{
            flex: 1 1 auto !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.mb-month-nav) div.stButton > button {{
            min-height: 36px !important;
            height: 36px !important;
            width: 38px !important;
            padding: 0 !important;
            border-radius: 999px !important;
            background: var(--mobills-pill-soft) !important;
            color: var(--mobills-pill-soft-txt) !important;
            border: 1px solid var(--mobills-border) !important;
            font-weight: 800 !important;
        }}
        .mb-month-label {{
            height: 36px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.96rem;
            font-weight: 800;
            color: var(--mobills-text);
            white-space: nowrap;
        }}

        /* =====================================================================
           LISTA RANKEADA MOBILLS (ÍCONE CIRCULAR + VALOR + PORCENTAGEM)
           ===================================================================== */
        .mb-rank-list {{ margin-top: 4px; }}
        .mb-rank-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 11px 2px;
            border-bottom: 1px solid var(--mobills-row-line);
            gap: 10px;
        }}
        .mb-rank-row:last-child {{ border-bottom: none; }}
        .mb-rank-left {{
            display: flex;
            align-items: center;
            gap: 11px;
            min-width: 0;
            flex: 1;
        }}
        .mb-rank-circle {{
            width: 40px;
            height: 40px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.08rem;
            color: #FFFFFF !important;
            flex-shrink: 0;
        }}
        .mb-rank-title {{
            font-size: 0.9rem;
            font-weight: 700;
            color: var(--mobills-text);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-rank-sub {{
            font-size: 0.74rem;
            color: var(--mobills-text-sec);
            font-weight: 500;
            white-space: nowrap;
        }}
        .mb-rank-right {{
            text-align: right;
            font-variant-numeric: tabular-nums;
            flex-shrink: 0;
        }}
        .mb-rank-val {{
            font-size: 0.92rem;
            font-weight: 800;
            color: var(--mobills-red);
        }}
        .mb-rank-pct {{
            font-size: 0.74rem;
            font-weight: 600;
            color: var(--mobills-text-sec);
        }}

        /* RESUMO SALDO / RECEITAS / DESPESAS */
        .mb-summary-strip {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 9px;
            margin-bottom: 10px;
        }}
        .mb-sum-card {{
            background: var(--mobills-card);
            border: 1px solid var(--mobills-border);
            border-radius: 15px;
            padding: 11px 13px;
            box-shadow: var(--shadow-card);
            display: flex;
            align-items: center;
            gap: 10px;
            min-width: 0;
        }}
        .mb-sum-dot {{
            width: 32px;
            height: 32px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.92rem;
            color: #FFFFFF !important;
            flex-shrink: 0;
        }}
        .mb-sum-lbl {{
            font-size: 0.72rem;
            font-weight: 600;
            color: var(--mobills-text-sec);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .mb-sum-val {{
            font-size: clamp(0.92rem, 2vw, 1.12rem);
            font-weight: 800;
            color: var(--mobills-text);
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
        }}

        /* CARTÕES DE CRÉDITO & ORÇAMENTO */
        .mb-card-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
            gap: 8px;
        }}
        .mb-card-title {{
            font-size: 0.95rem;
            font-weight: 800;
            color: var(--mobills-text);
            margin: 0;
        }}
        .mb-card-badge {{
            font-size: 0.72rem;
            font-weight: 700;
            color: var(--mobills-pill-soft-txt);
            background: var(--mobills-pill-soft);
            padding: 3px 10px;
            border-radius: 999px;
            white-space: nowrap;
        }}
        .mb-cc-item {{
            padding: 10px 0;
            border-bottom: 1px solid var(--mobills-row-line);
        }}
        .mb-cc-item:last-child {{ border-bottom: none; }}
        .mb-cc-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 6px;
        }}
        .mb-cc-left {{ display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1; }}
        .mb-cc-chip {{
            width: 36px; height: 36px; border-radius: 11px;
            background: linear-gradient(135deg, #5B21B6 0%, #8B5CF6 100%);
            color: #FFFFFF !important;
            display: flex; align-items: center; justify-content: center; font-size: 1rem; flex-shrink: 0;
        }}
        .mb-cc-name {{
            font-size: 0.88rem; font-weight: 800; color: var(--mobills-text);
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }}
        .mb-cc-dates {{ font-size: 0.72rem; color: var(--mobills-text-sec); }}
        .mb-cc-status {{
            font-size: 0.7rem; font-weight: 700; padding: 2px 8px; border-radius: 999px;
            white-space: nowrap; flex-shrink: 0;
        }}
        .mb-cc-status.open {{ background: #E6F9F0; color: #009E5C; }}
        .mb-cc-status.today {{ background: #FEF3C7; color: #B45309; }}
        .mb-cc-status.closed {{ background: #FFEBEE; color: #E11D48; }}
        .mb-cc-nums {{
            display: flex; justify-content: space-between; font-size: 0.75rem;
            color: var(--mobills-text-sec); margin-top: 5px; font-variant-numeric: tabular-nums;
        }}
        .mb-cc-nums strong {{ color: var(--mobills-text); }}
        .mb-progress-bg {{
            width: 100%; height: 8px; background: var(--mobills-track-bg);
            border-radius: 999px; overflow: hidden;
        }}
        .mb-progress-bar {{ height: 100%; border-radius: 999px; }}

        .mb-budget-item {{ padding: 9px 0; border-bottom: 1px solid var(--mobills-row-line); }}
        .mb-budget-item:last-child {{ border-bottom: none; }}
        .mb-budget-head {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 5px; gap: 8px; }}
        .mb-budget-cat-left {{ display: flex; align-items: center; gap: 9px; min-width: 0; }}
        .mb-budget-circle {{
            width: 30px; height: 30px; border-radius: 50%; flex-shrink: 0;
            display: flex; align-items: center; justify-content: center; font-size: 0.9rem;
        }}
        .mb-budget-title {{ font-size: 0.85rem; font-weight: 700; color: var(--mobills-text); }}
        .mb-budget-right {{ text-align: right; font-variant-numeric: tabular-nums; flex-shrink: 0; }}
        .mb-budget-spent {{ font-size: 0.83rem; font-weight: 800; color: var(--mobills-text); }}
        .mb-budget-rem {{ font-size: 0.71rem; color: var(--mobills-text-sec); }}

        /* TIMELINE DE TRANSAÇÕES */
        .mb-date-header {{
            font-size: 0.76rem; font-weight: 800; text-transform: uppercase;
            letter-spacing: 0.04em; color: var(--mobills-pill-soft-txt); margin: 12px 2px 6px 2px;
        }}
        .mb-tx-card {{
            background: var(--mobills-card);
            border: 1px solid var(--mobills-border);
            border-radius: 16px;
            padding: 10px 14px;
            margin-bottom: 7px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            box-shadow: var(--shadow-card);
        }}
        .mb-tx-left {{ display: flex; align-items: center; gap: 11px; min-width: 0; flex: 1; }}
        .mb-tx-icon {{
            width: 38px; height: 38px; border-radius: 50%;
            display: flex; align-items: center; justify-content: center; font-size: 1rem; flex-shrink: 0;
        }}
        .mb-tx-body {{ min-width: 0; flex: 1; }}
        .mb-tx-title {{
            font-size: 0.87rem; font-weight: 700; color: var(--mobills-text);
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-bottom: 2px;
        }}
        .mb-tx-sub {{
            display: flex; flex-wrap: wrap; align-items: center; gap: 5px;
            font-size: 0.72rem; color: var(--mobills-text-sec);
        }}
        .mb-tag-cat {{
            background: var(--mobills-pill-soft); color: var(--mobills-pill-soft-txt);
            padding: 1px 7px; border-radius: 999px; font-weight: 700;
        }}
        .mb-tag-user {{
            background: var(--mobills-user-soft); color: var(--mobills-user-txt);
            padding: 1px 7px; border-radius: 999px; font-weight: 600;
        }}
        .mb-tx-val {{
            font-size: 0.92rem; font-weight: 800; font-variant-numeric: tabular-nums;
            white-space: nowrap; flex-shrink: 0;
        }}
        .mb-tx-val.rec {{ color: var(--mobills-green) !important; }}
        .mb-tx-val.desp {{ color: var(--mobills-red) !important; }}

        /* TELA DE LOGIN */
        .mobills-login-card {{
            background: linear-gradient(135deg, #3B0764 0%, #6D28D9 60%, #8B5CF6 100%);
            color: #FFFFFF !important;
            padding: 28px 22px;
            border-radius: 22px;
            text-align: center;
            box-shadow: var(--shadow-hero);
            margin-bottom: 14px;
        }}
        .mobills-login-card * {{ color: #FFFFFF !important; }}

        div.stButton > button {{
            min-height: 44px !important;
            border-radius: 13px !important;
            font-weight: 700 !important;
            font-size: 0.88rem !important;
        }}
        div.stButton > button[kind="primary"] {{
            background: #6D28D9 !important;
            border: none !important;
            color: #FFFFFF !important;
        }}

        /* =====================================================================
           REGRAS EXCLUSIVAS PARA CELULAR (<= 768px): EMPILHA COLUNAS 100% LARGURA
           ===================================================================== */
        @media (max-width: 768px) {{
            .block-container {{
                padding-top: 0.45rem !important;
                padding-bottom: 5rem !important;
                padding-left: 0.6rem !important;
                padding-right: 0.6rem !important;
            }}
            .mb-header-sub {{
                display: none !important;
            }}
            .mb-header-title {{
                font-size: 0.88rem !important;
            }}
            .mb-header-logo {{
                width: 30px !important;
                height: 30px !important;
                font-size: 0.9rem !important;
            }}
            div[data-testid="stVerticalBlockBorderWrapper"]:has(.mb-header-anchor) div.stButton > button {{
                padding: 0 7px !important;
                height: 32px !important;
                min-height: 32px !important;
                font-size: 0.74rem !important;
            }}
            /* Força TODAS as colunas padrão do Streamlit a empilharem em 100% no celular */
            div[data-testid="stHorizontalBlock"]:not(:has(.mb-inline-row)):not(:has(.mb-month-nav)) {{
                flex-direction: column !important;
                flex-wrap: wrap !important;
                gap: 8px !important;
            }}
            div[data-testid="stHorizontalBlock"]:not(:has(.mb-inline-row)):not(:has(.mb-month-nav)) > div[data-testid="stColumn"] {{
                width: 100% !important;
                flex: 1 1 100% !important;
                min-width: 100% !important;
            }}
            /* Faixa compacta de Saldo (linha inteira) + Receitas / Despesas (lado a lado) */
            .mb-summary-strip {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 7px;
            }}
            .mb-summary-strip .mb-sum-card:first-child {{
                grid-column: 1 / -1;
            }}
            .mb-sum-card {{
                padding: 9px 11px;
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
                <div style="font-size: 2.2rem; margin-bottom: 6px;">💜</div>
                <div style="font-size: 1.35rem; font-weight: 800;">Finanças da Família</div>
                <div style="font-size: 0.82rem; opacity: 0.88; margin-top: 4px;">
                    Acesso protegido • Celular & Computador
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
            bgcolor="#4C1D95",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
            font_color="#FFFFFF",
        ),
    )
    fig.update_yaxes(gridcolor=cor_grid)
    return fig


def renderizar_cabecalho_unificado(qtd_lanc: int):
    with st.container(border=True):
        st.markdown('<span class="mb-header-anchor"></span>', unsafe_allow_html=True)
        c_brand, c_layout, c_eye, c_dark, c_exit = st.columns([4, 0.65, 0.6, 0.6, 0.95])
        with c_brand:
            st.markdown(
                f"""
                <span class="mb-inline-row"></span>
                <div class="mb-header-brand">
                    <div class="mb-header-logo">💜</div>
                    <div style="min-width:0;">
                        <div class="mb-header-title">Finanças da Família</div>
                        <div class="mb-header-sub">Gestão Integrada • {qtd_lanc} lançamentos</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_layout:
            eh_celular = st.session_state.get("layout_celular", True)
            icone_tela = "🖥️" if eh_celular else "📱"
            ajuda_tela = "Alternar para layout PC (2 colunas)" if eh_celular else "Alternar para layout Celular (1 coluna)"
            if st.button(icone_tela, key="hdr_btn_layout", help=ajuda_tela):
                st.session_state["layout_celular"] = not eh_celular
                st.rerun()
        with c_eye:
            icone_olho = "🙈" if st.session_state.get("ocultar_valores", False) else "👁️"
            if st.button(icone_olho, key="hdr_btn_ocultar", help="Ocultar ou mostrar valores"):
                st.session_state["ocultar_valores"] = not st.session_state.get("ocultar_valores", False)
                st.rerun()
        with c_dark:
            icone_tema = "☀️" if st.session_state.get("modo_escuro_mobills", False) else "🌙"
            if st.button(icone_tema, key="hdr_btn_tema", help="Alternar modo claro/escuro"):
                st.session_state["modo_escuro_mobills"] = not st.session_state.get("modo_escuro_mobills", False)
                st.rerun()
        with c_exit:
            if st.button("🔒 Sair", key="hdr_btn_sair"):
                st.session_state["autenticado"] = False
                st.rerun()


def renderizar_termometro_atualizacao(hora_sync: str, pct_classificado: float):
    with st.container(border=True):
        st.markdown('<span class="mb-thermo-anchor"></span>', unsafe_allow_html=True)
        c_info, c_btn = st.columns([4.5, 1.05])
        with c_info:
            st.markdown(
                f"""
                <span class="mb-inline-row"></span>
                <div class="mb-thermo-wrap">
                    <div class="mb-thermo-top">
                        <span class="mb-thermo-label">
                            <span class="mb-thermo-dot"></span>
                            Online • {pct_classificado:.0f}% classificados
                        </span>
                        <span class="mb-thermo-time">{html.escape(hora_sync)}</span>
                    </div>
                    <div class="mb-thermo-bar-bg">
                        <div class="mb-thermo-bar-fill" style="width: 100%;"></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_btn:
            if st.button("🔄 Atualizar", key="thermo_btn_sync"):
                st.cache_data.clear()
                st.rerun()


def renderizar_lista_rankeada_mobills(
    df_agrupado: pd.DataFrame,
    col_nome: str,
    total_geral: float,
    ocultar: bool,
    modo: str = "categoria",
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
            icone, cor_cat, _ = CATEGORIA_STYLE.get(nome_raw, ("📌", cor_ciclo, "#F3E8FF"))
            cor_fundo = cor_cat
            subtitulo = f"Porcentagem • {qtd} lanç." if qtd > 0 else "Porcentagem"
        elif modo == "conta":
            icone = "💳"
            cor_fundo = cor_ciclo
            subtitulo = f"Conta / Cartão • {qtd} lanç."
        else:
            icone = "👤"
            cor_fundo = cor_ciclo
            subtitulo = f"Membro • {qtd} lanç."

        linhas_html.append(
            f"""
            <div class="mb-rank-row">
                <div class="mb-rank-left">
                    <div class="mb-rank-circle" style="background: {cor_fundo};">{icone}</div>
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
        st.caption("Cadastre os cartões da família na aba **⚙️ Cartões** para acompanhar limite e fechamento.")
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
            cor_barra = "#6D28D9"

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
                            <div class="mb-cc-name">{html.escape(nome_cartao)} <span style="font-weight:500; font-size:0.74rem; opacity:0.78;">({html.escape(tit_cartao)})</span></div>
                            <div class="mb-cc-dates">Fecha todo dia {dia_fech:02d} • Vence dia {dia_venc:02d}</div>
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
):
    with st.container(border=True):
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
                    CATEGORIA_STYLE.get(str(v), ("📌", MOBILLS_PALETTE[i % len(MOBILLS_PALETTE)], "#F3E8FF"))[1]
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
                )


def renderizar_blocos_cartoes_e_metas(
    df_cartoes: pd.DataFrame,
    df_desp: pd.DataFrame,
    df_orc: pd.DataFrame,
    mes_sel: str,
    titular_sel: str,
    ocultar_valores: bool,
):
    with st.container(border=True):
        limite_global = df_cartoes["limite_total"].sum() if not df_cartoes.empty else 0.0
        badge_lim = f"Limite: {formatar_brl(limite_global, ocultar_valores)}" if limite_global > 0 else "Limites"
        st.markdown(
            f'<div class="mb-card-header"><span class="mb-card-title">💳 Cartões de Crédito</span>'
            f'<span class="mb-card-badge">{badge_lim}</span></div>',
            unsafe_allow_html=True,
        )
        renderizar_cartoes_credito_mobills(df_cartoes, df_desp, mes_sel, titular_sel, ocultar_valores)

    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">🎯 Planejamento Mensal</span>'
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


# ==============================================================================
# INICIALIZAÇÃO DO APLICATIVO
# ==============================================================================
if "modo_escuro_mobills" not in st.session_state:
    st.session_state["modo_escuro_mobills"] = False
if "ocultar_valores" not in st.session_state:
    st.session_state["ocultar_valores"] = False
if "layout_celular" not in st.session_state:
    st.session_state["layout_celular"] = True

injetar_estilo_mobills(st.session_state["modo_escuro_mobills"])

if not verificar_acesso():
    st.stop()

df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync = carregar_dados()
ocultar_valores = st.session_state["ocultar_valores"]
modo_escuro = st.session_state["modo_escuro_mobills"]
layout_celular = st.session_state["layout_celular"]

mapa_cats = obter_mapa_categorias(df_cat)
lista_categorias = sorted(list(mapa_cats.keys()))

lista_titulares = sorted(
    list(
        {t for t in df_membros["titular"].dropna().tolist() if str(t).strip()}
        | {t for t in df_lanc["titular"].dropna().tolist() if str(t).strip()}
        | {"Família / Casa"}
    )
)

total_lancamentos = len(df_lanc)
qtd_classificados = int((df_lanc["categoria"] != "A Classificar").sum()) if total_lancamentos > 0 else 0
pct_classificado = (qtd_classificados / total_lancamentos * 100) if total_lancamentos > 0 else 100.0

# 1. Cabeçalho Roxo Unificado com Botão Sair + Alternador Celular/PC + Ocultar + Tema
renderizar_cabecalho_unificado(total_lancamentos)

# 2. Termômetro de Atualização Sempre Visível
renderizar_termometro_atualizacao(hora_sync, pct_classificado)

# 3. Abas Principais Estilo Mobills
aba_painel, aba_lancar, aba_extrato, aba_config = st.tabs(
    ["📊 Gráficos", "➕ Lançar", "🧾 Extrato", "⚙️ Cartões"]
)

# ==============================================================================
# ABA 1: GRÁFICOS & INÍCIO (ADAPTADO PARA CELULAR E PC)
# ==============================================================================
with aba_painel:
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

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    if titular_sel != "Todos":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
    if conta_sel != "Todas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]

    receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas

    cor_saldo_dot = "#6D28D9" if saldo >= 0 else "#FF3B5C"
    st.markdown(
        f"""
        <div class="mb-summary-strip">
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: {cor_saldo_dot};">⚖️</div>
                <div>
                    <div class="mb-sum-lbl">Saldo ({html.escape(formatar_mes_extenso(mes_sel))})</div>
                    <div class="mb-sum-val">{formatar_brl(saldo, ocultar_valores)}</div>
                </div>
            </div>
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: #00B86B;">↑</div>
                <div>
                    <div class="mb-sum-lbl">Receitas</div>
                    <div class="mb-sum-val" style="color: #00B86B;">{formatar_brl(receitas, ocultar_valores)}</div>
                </div>
            </div>
            <div class="mb-sum-card">
                <div class="mb-sum-dot" style="background: #FF3B5C;">↓</div>
                <div>
                    <div class="mb-sum-lbl">Despesas</div>
                    <div class="mb-sum-val" style="color: #FF3B5C;">{formatar_brl(despesas, ocultar_valores)}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    df_desp = df_mes[df_mes["tipo"] == "Despesa"].copy()

    if layout_celular:
        # MODO CELULAR: EMPILHAMENTO NATIVO EM 100% DA LARGURA DA TELA
        renderizar_bloco_grafico_mobills(
            df_lanc, df_desp, mes_sel, meses_disponiveis, idx_mes,
            titular_sel, conta_sel, despesas, ocultar_valores, modo_escuro,
        )
        renderizar_blocos_cartoes_e_metas(
            df_cartoes, df_desp, df_orc, mes_sel, titular_sel, ocultar_valores,
        )
    else:
        # MODO PC: DUAS COLUNAS LADO A LADO EM LINHA TOTAL
        col_esq, col_dir = st.columns([1.25, 1])
        with col_esq:
            renderizar_bloco_grafico_mobills(
                df_lanc, df_desp, mes_sel, meses_disponiveis, idx_mes,
                titular_sel, conta_sel, despesas, ocultar_valores, modo_escuro,
            )
        with col_dir:
            renderizar_blocos_cartoes_e_metas(
                df_cartoes, df_desp, df_orc, mes_sel, titular_sel, ocultar_valores,
            )

# ==============================================================================
# ABA 2: NOVO LANÇAMENTO RÁPIDO OU IMPORTAR ARQUIVO
# ==============================================================================
with aba_lancar:
    modo_entrada = seletor_pilulas(
        "Modo",
        ["✍️ Lançamento Rápido", "📤 Importar OFX / PDF"],
        "✍️ Lançamento Rápido",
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
                        "arquivo_origem": "Lançamento Manual",
                    }])
                    salvar_lancamentos(df_manual)
                    st.session_state["ultimo_mes_importado"] = mes_str
                    st.session_state["mes_sel_painel"] = mes_str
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
                nome_conta = st.text_input(
                    "Nome da Conta ou Cartão",
                    value="Itaú Personalité",
                    placeholder="Ex: Itaú Personalité, Itaú CC",
                    key="imp_nome_conta",
                )
            with col_i2:
                titular_arquivo = st.selectbox("Titular Padrão do Arquivo", lista_titulares, index=0, key="imp_titular_padrao")
            with col_i3:
                ano_fatura = st.number_input("Ano (PDF)", min_value=2020, max_value=2035, value=datetime.now().year, key="imp_ano_fatura")

            arquivo = st.file_uploader("Selecione o arquivo OFX ou PDF", type=["ofx", "pdf"], key="imp_file_uploader")

            if arquivo and nome_conta.strip():
                if st.button("Processar Arquivo", type="primary", use_container_width=True, key="imp_processar_btn"):
                    file_bytes = arquivo.getvalue()
                    ext = arquivo.name.split(".")[-1].lower()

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
                    mes_imp = df_pend["mes_ref"].mode()[0]
                    st.session_state["ultimo_mes_importado"] = mes_imp
                    st.session_state["mes_sel_painel"] = mes_imp
                    del st.session_state["df_pendente"]
                    st.success("Lançamentos gravados na planilha da família com sucesso!")
                    st.rerun()

# ==============================================================================
# ABA 3: EXTRATO (TIMELINE AGRUPADA POR DATA + EDIÇÃO EM TABELA)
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
            <div class="mb-summary-strip">
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#6D28D9;">⚖️</div>
                    <div>
                        <div class="mb-sum-lbl">Balanço filtrado</div>
                        <div class="mb-sum-val">{formatar_brl(saldo_f, ocultar_valores)}</div>
                    </div>
                </div>
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#00B86B;">↑</div>
                    <div>
                        <div class="mb-sum-lbl">Receitas</div>
                        <div class="mb-sum-val" style="color:#00B86B;">{formatar_brl(rec_f, ocultar_valores)}</div>
                    </div>
                </div>
                <div class="mb-sum-card">
                    <div class="mb-sum-dot" style="background:#FF3B5C;">↓</div>
                    <div>
                        <div class="mb-sum-lbl">Despesas</div>
                        <div class="mb-sum-val" style="color:#FF3B5C;">{formatar_brl(desp_f, ocultar_valores)}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        modo_extrato = seletor_pilulas(
            "Visualização",
            ["📱 Timeline por Data", "🖥️ Edição em Tabela"],
            "📱 Timeline por Data",
            key="ext_modo_visualizacao",
        )

        if modo_extrato.startswith("📱"):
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
            st.caption("Clique nas células de **Titular**, **Categoria**, **Subcategoria** ou **Conta** para editar e salvar:")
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

            if st.button("Salvar Alterações na Planilha", type="primary", key="ext_salvar_alteracoes_btn"):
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
                st.success("Alterações salvas na planilha!")
                st.rerun()

# ==============================================================================
# ABA 4: CARTÕES & CONFIGURAÇÕES
# ==============================================================================
with aba_config:
    with st.container(border=True):
        st.markdown(
            '<div class="mb-card-header"><span class="mb-card-title">💳 Cartões de Crédito (Limite e Fechamento)</span>'
            '<span class="mb-card-badge">Faturas</span></div>',
            unsafe_allow_html=True,
        )

        tem_itau = (
            not df_cartoes.empty
            and df_cartoes["cartao"].astype(str).str.lower().str.contains("personalit").any()
        )
        if not tem_itau:
            if st.button(
                "⚡ Cadastrar Itaú Personalité (R$ 123.116,00 • Fecha dia 04)",
                use_container_width=True,
                key="btn_quick_itau_personalite",
            ):
                novo_itau = pd.DataFrame([{
                    "cartao": "Itaú Personalité",
                    "titular": "Família / Casa",
                    "limite_total": 123116.00,
                    "dia_fechamento": 4,
                    "dia_vencimento": 11,
                }])
                df_comb = pd.concat([df_cartoes, novo_itau], ignore_index=True)
                salvar_cartoes_tabela(df_comb)
                st.success("Itaú Personalité cadastrado com sucesso!")
                st.rerun()

        st.caption("O nome do cartão deve ser igual ao nome da conta nos lançamentos para somar a fatura automaticamente.")
        cartoes_editado = st.data_editor(
            df_cartoes[["cartao", "titular", "limite_total", "dia_fechamento", "dia_vencimento"]],
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "cartao": st.column_config.TextColumn("Nome do Cartão", required=True),
                "titular": st.column_config.SelectboxColumn("Titular", options=lista_titulares, default="Família / Casa", required=True),
                "limite_total": st.column_config.NumberColumn("Limite Total (R$)", min_value=0.0, format="R$ %.2f", required=True),
                "dia_fechamento": st.column_config.NumberColumn("Dia Fechamento", min_value=1, max_value=31, step=1, default=4),
                "dia_vencimento": st.column_config.NumberColumn("Dia Vencimento", min_value=1, max_value=31, step=1, default=11),
            },
            key="editor_cartoes_credito",
        )
        if st.button("Salvar Cartões de Crédito", type="primary", use_container_width=True, key="cfg_salvar_cartoes_btn"):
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
        if st.button("Salvar Membros da Família", use_container_width=True, key="cfg_salvar_membros_btn"):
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
        if st.button("Salvar Metas de Orçamento", use_container_width=True, key="cfg_salvar_orc_btn"):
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

        if st.button("Salvar Nova Categoria / Subcategoria", use_container_width=True, key="cfg_salvar_cat_btn"):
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
        if st.button("Salvar Regras Automáticas", use_container_width=True, key="cfg_salvar_regras_btn"):
            salvar_regras_tabela(regras_editadas)
            st.success("Regras automáticas atualizadas!")
            st.rerun()
