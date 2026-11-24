from datetime import date, datetime
import html
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from google_services import (
    adicionar_categoria_subcategoria,
    carregar_dados,
    reescrever_lancamentos,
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
# CONFIGURAÇÃO DA PÁGINA & DESIGN SYSTEM RESPONSIVO (MOBILE + DESKTOP)
# ==============================================================================
st.set_page_config(
    page_title="Finanças da Família",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PALETA_CATEGORIAS = [
    "#2563EB", "#0D9488", "#D97706", "#7C3AED",
    "#E11D48", "#059669", "#EA580C", "#4F46E5",
    "#0284C7", "#65A30D", "#DB2777", "#475569",
]

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
}

ICONES_CATEGORIA = {
    "Alimentação": "🛒",
    "Moradia": "🏠",
    "Transporte": "🚗",
    "Saúde": "💊",
    "Lazer": "✈️",
    "Assinaturas": "📱",
    "Educação": "📚",
    "Receitas": "💰",
    "Outros": "📦",
    "A Classificar": "🏷️",
}


def injetar_design_system():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

        :root {
            --bg-canvas: #F4F6FA;
            --bg-surface: #FFFFFF;
            --border-subtle: #E2E8F0;
            --text-primary: #0F172A;
            --text-secondary: #475569;
            --text-muted: #64748B;
            --brand-primary: #1E3A8A;
            --brand-accent: #2563EB;
            --income-color: #059669;
            --income-bg: #ECFDF5;
            --expense-color: #E11D48;
            --expense-bg: #FFF1F2;
            --warn-color: #D97706;
            --warn-bg: #FFFBEB;
            --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.05), 0 1px 2px rgba(15, 23, 42, 0.03);
            --shadow-md: 0 4px 14px rgba(15, 23, 42, 0.06);
            --radius-lg: 16px;
            --radius-md: 12px;
        }

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
            color: var(--text-primary);
        }

        .stApp {
            background-color: var(--bg-canvas);
        }

        /* Oculta elementos padrão desnecessários mantendo estabilidade */
        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }
        header[data-testid="stHeader"] {
            background: transparent !important;
        }

        .block-container {
            padding-top: 1.4rem !important;
            padding-bottom: 3.5rem !important;
            max-width: 1120px !important;
        }

        /* Cabeçalho Executivo do App */
        .app-topbar {
            background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
            color: #FFFFFF;
            padding: 18px 22px;
            border-radius: var(--radius-lg);
            margin-bottom: 16px;
            box-shadow: var(--shadow-md);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
        }
        .app-topbar-title {
            font-size: 1.25rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            margin: 0;
            line-height: 1.2;
        }
        .app-topbar-sub {
            font-size: 0.82rem;
            color: #CBD5E1;
            margin: 3px 0 0 0;
        }
        .app-topbar-badge {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.22);
            color: #F8FAFC;
            padding: 6px 12px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            white-space: nowrap;
        }

        /* Navegação em Abas Estilo Pill (Scroll horizontal suave no celular) */
        div[data-testid="stTabs"] [role="tablist"] {
            background-color: #E2E8F0;
            padding: 5px;
            border-radius: 14px;
            gap: 6px;
            overflow-x: auto;
            flex-wrap: nowrap !important;
            scrollbar-width: none;
            margin-bottom: 14px;
        }
        div[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar {
            display: none;
        }
        div[data-testid="stTabs"] button[role="tab"] {
            border-radius: 10px !important;
            padding: 9px 16px !important;
            font-weight: 600 !important;
            font-size: 0.88rem !important;
            color: var(--text-secondary) !important;
            background: transparent !important;
            border: none !important;
            white-space: nowrap !important;
            transition: all 0.18s ease;
        }
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
            background-color: #FFFFFF !important;
            color: var(--brand-primary) !important;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08) !important;
        }
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] [data-baseweb="tab-border"] {
            display: none !important;
        }

        /* Grid Responsivo de KPIs: 4 colunas no PC, 2x2 no Celular */
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 14px;
            margin: 10px 0 18px 0;
        }
        .kpi-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--radius-lg);
            padding: 16px 18px;
            box-shadow: var(--shadow-sm);
            position: relative;
            overflow: hidden;
        }
        .kpi-card::before {
            content: "";
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 4px;
            background: var(--accent, #2563EB);
        }
        .kpi-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
        }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--text-muted);
        }
        .kpi-icon {
            width: 30px;
            height: 30px;
            border-radius: 8px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 0.95rem;
            background: var(--icon-bg, #EFF6FF);
        }
        .kpi-value {
            font-size: clamp(1.15rem, 2.2vw, 1.55rem);
            font-weight: 800;
            color: var(--text-primary);
            font-variant-numeric: tabular-nums;
            letter-spacing: -0.02em;
            line-height: 1.2;
            margin-bottom: 6px;
        }
        .kpi-badge {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 999px;
            background: #F1F5F9;
            color: var(--text-secondary);
        }
        .kpi-badge.pos { background: var(--income-bg); color: var(--income-color); }
        .kpi-badge.neg { background: var(--expense-bg); color: var(--expense-color); }

        /* Faixa de Métricas Secundárias (3 colunas PC -> 1 ou 3 compactas Mobile) */
        .mini-stats-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 12px;
            margin-bottom: 18px;
        }
        .mini-stat {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--radius-md);
            padding: 12px 15px;
            display: flex;
            flex-direction: column;
            gap: 3px;
        }
        .mini-stat-label {
            font-size: 0.75rem;
            font-weight: 600;
            color: var(--text-muted);
        }
        .mini-stat-val {
            font-size: 1.02rem;
            font-weight: 700;
            color: var(--text-primary);
            font-variant-numeric: tabular-nums;
        }
        .mini-stat-sub {
            font-size: 0.74rem;
            color: var(--text-secondary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* Card de Seção / Gráfico */
        .section-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--radius-lg);
            padding: 16px 18px;
            box-shadow: var(--shadow-sm);
            margin-bottom: 14px;
        }
        .section-title {
            font-size: 0.96rem;
            font-weight: 700;
            color: var(--text-primary);
            margin: 0 0 2px 0;
        }
        .section-sub {
            font-size: 0.78rem;
            color: var(--text-muted);
            margin: 0 0 10px 0;
        }

        /* Barras Visuais de Orçamento */
        .budget-row {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--radius-md);
            padding: 12px 14px;
            margin-bottom: 9px;
        }
        .budget-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.85rem;
            margin-bottom: 6px;
            gap: 8px;
        }
        .budget-cat {
            font-weight: 700;
            color: var(--text-primary);
        }
        .budget-nums {
            font-variant-numeric: tabular-nums;
            color: var(--text-secondary);
            font-size: 0.8rem;
            text-align: right;
        }
        .budget-track {
            width: 100%;
            height: 8px;
            background: #E2E8F0;
            border-radius: 999px;
            overflow: hidden;
        }
        .budget-fill {
            height: 100%;
            border-radius: 999px;
            transition: width 0.3s ease;
        }

        /* Feed de Transações Estilo Fintech (Perfeito no Celular) */
        .tx-item {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: var(--radius-md);
            padding: 12px 14px;
            margin-bottom: 8px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }
        .tx-left {
            display: flex;
            align-items: center;
            gap: 11px;
            min-width: 0;
            flex: 1;
        }
        .tx-avatar {
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: #F1F5F9;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.1rem;
            flex-shrink: 0;
        }
        .tx-info {
            min-width: 0;
            flex: 1;
        }
        .tx-desc {
            font-size: 0.88rem;
            font-weight: 700;
            color: var(--text-primary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            margin-bottom: 3px;
        }
        .tx-meta {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 5px;
            font-size: 0.74rem;
            color: var(--text-muted);
        }
        .tx-pill {
            background: #EFF6FF;
            color: #1D4ED8;
            padding: 1px 7px;
            border-radius: 6px;
            font-weight: 600;
        }
        .tx-pill-member {
            background: #F1F5F9;
            color: #334155;
            padding: 1px 7px;
            border-radius: 6px;
            font-weight: 600;
        }
        .tx-right {
            text-align: right;
            flex-shrink: 0;
        }
        .tx-amount {
            font-size: 0.94rem;
            font-weight: 800;
            font-variant-numeric: tabular-nums;
        }
        .tx-amount.rec { color: var(--income-color); }
        .tx-amount.desp { color: var(--expense-color); }
        .tx-date {
            font-size: 0.72rem;
            color: var(--text-muted);
            margin-top: 2px;
        }

        /* Tela de Login Centralizada */
        .login-hero {
            background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
            color: #FFFFFF;
            padding: 26px 22px;
            border-radius: var(--radius-lg);
            text-align: center;
            margin-bottom: 16px;
            box-shadow: var(--shadow-md);
        }
        .login-hero-icon {
            font-size: 2.2rem;
            margin-bottom: 6px;
        }
        .login-hero-title {
            font-size: 1.35rem;
            font-weight: 800;
            margin: 0;
        }
        .login-hero-sub {
            font-size: 0.84rem;
            color: #CBD5E1;
            margin: 6px 0 0 0;
        }

        /* Controles Touch-Friendly (Celular & PC) */
        div.stButton > button {
            min-height: 46px !important;
            border-radius: 12px !important;
            font-weight: 600 !important;
            font-size: 0.92rem !important;
            transition: transform 0.1s ease, box-shadow 0.15s ease !important;
        }
        div.stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%) !important;
            border: none !important;
            box-shadow: 0 3px 10px rgba(37, 99, 235, 0.25) !important;
        }

        /* Ajustes Específicos para Celular (<= 768px) */
        @media (max-width: 768px) {
            .block-container {
                padding-top: 0.85rem !important;
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
            }
            .app-topbar {
                padding: 14px 16px;
                border-radius: 14px;
            }
            .app-topbar-title {
                font-size: 1.08rem;
            }
            .kpi-grid {
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 10px;
            }
            .kpi-card {
                padding: 13px 13px;
                border-radius: 14px;
            }
            .kpi-value {
                font-size: 1.12rem;
            }
            .mini-stats-grid {
                grid-template-columns: 1fr;
                gap: 8px;
            }
            .mini-stat {
                flex-direction: row;
                align-items: center;
                justify-content: space-between;
                padding: 10px 14px;
            }
            .section-card {
                padding: 13px 14px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def formatar_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def verificar_acesso() -> bool:
    pin_correto = str(st.secrets.get("app_config", {}).get("family_pin", ""))
    if not pin_correto:
        return True

    if st.session_state.get("autenticado"):
        return True

    _, col_centro, _ = st.columns([1, 1.35, 1])
    with col_centro:
        st.markdown(
            """
            <div class="login-hero">
                <div class="login-hero-icon">👨‍👩‍👧‍👦</div>
                <h1 class="login-hero-title">Finanças da Família</h1>
                <p class="login-hero-sub">Controle compartilhado • Celular & Computador</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.container(border=True):
            pin_digitado = st.text_input(
                "PIN de Acesso da Casa",
                type="password",
                max_chars=8,
                placeholder="Digite o código numérico",
                key="login_pin_input",
            )
            if st.button("Desbloquear Painel", type="primary", use_container_width=True, key="login_entrar_btn"):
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


def aplicar_tema_plotly(fig, altura: int = 310):
    fig.update_layout(
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#1E293B", size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
        margin=dict(t=14, b=10, l=8, r=8),
        height=altura,
        hoverlabel=dict(
            bgcolor="#0F172A",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
            font_color="#FFFFFF",
        ),
    )
    return fig


def renderizar_kpis_html(
    receitas: float,
    despesas: float,
    saldo: float,
    taxa_poupanca: float,
    delta_rec: str | None,
    delta_desp: str | None,
):
    badge_rec = (
        f'<span class="kpi-badge pos">{html.escape(delta_rec)}</span>'
        if delta_rec
        else '<span class="kpi-badge">Entradas no mês</span>'
    )
    if delta_desp:
        cls_d = "neg" if delta_desp.startswith("+") else "pos"
        badge_desp = f'<span class="kpi-badge {cls_d}">{html.escape(delta_desp)}</span>'
    else:
        badge_desp = '<span class="kpi-badge">Saídas no mês</span>'

    cor_saldo = "#059669" if saldo >= 0 else "#E11D48"
    bg_saldo = "#ECFDF5" if saldo >= 0 else "#FFF1F2"
    cls_saldo = "pos" if saldo >= 0 else "neg"
    txt_saldo = "Superávit no período" if saldo >= 0 else "Déficit no período"

    cor_poup = "#2563EB" if taxa_poupanca >= 10 else ("#D97706" if taxa_poupanca > 0 else "#64748B")
    bg_poup = "#EFF6FF" if taxa_poupanca >= 10 else ("#FFFBEB" if taxa_poupanca > 0 else "#F1F5F9")

    st.markdown(
        f"""
        <div class="kpi-grid">
            <div class="kpi-card" style="--accent: #059669; --icon-bg: #ECFDF5;">
                <div class="kpi-header">
                    <span class="kpi-label">Receitas</span>
                    <span class="kpi-icon">📈</span>
                </div>
                <div class="kpi-value">{formatar_brl(receitas)}</div>
                {badge_rec}
            </div>
            <div class="kpi-card" style="--accent: #E11D48; --icon-bg: #FFF1F2;">
                <div class="kpi-header">
                    <span class="kpi-label">Despesas</span>
                    <span class="kpi-icon">📉</span>
                </div>
                <div class="kpi-value">{formatar_brl(despesas)}</div>
                {badge_desp}
            </div>
            <div class="kpi-card" style="--accent: {cor_saldo}; --icon-bg: {bg_saldo};">
                <div class="kpi-header">
                    <span class="kpi-label">Saldo Líquido</span>
                    <span class="kpi-icon">⚖️</span>
                </div>
                <div class="kpi-value">{formatar_brl(saldo)}</div>
                <span class="kpi-badge {cls_saldo}">{txt_saldo}</span>
            </div>
            <div class="kpi-card" style="--accent: {cor_poup}; --icon-bg: {bg_poup};">
                <div class="kpi-header">
                    <span class="kpi-label">Taxa Poupança</span>
                    <span class="kpi-icon">🎯</span>
                </div>
                <div class="kpi-value">{taxa_poupanca:.1f}%</div>
                <span class="kpi-badge">Meta ideal: ≥ 20%</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def renderizar_barras_orcamento(comp_df: pd.DataFrame):
    blocos = []
    for _, r in comp_df.iterrows():
        cat = html.escape(str(r["categoria"]))
        icone = ICONES_CATEGORIA.get(str(r["categoria"]), "📌")
        orc = float(r["Orçado"])
        real = float(r["Realizado"])
        pct = float(r["Pct_Uso"])
        largura = min(pct, 100.0)

        if orc <= 0:
            cor = "#64748B"
            status_txt = f"{formatar_brl(real)} (Sem meta)"
        elif pct > 100:
            cor = "#E11D48"
            status_txt = f"{formatar_brl(real)} / {formatar_brl(orc)} ({pct:.0f}% • Estourou)"
        elif pct >= 80:
            cor = "#D97706"
            status_txt = f"{formatar_brl(real)} / {formatar_brl(orc)} ({pct:.0f}% • Atenção)"
        else:
            cor = "#059669"
            status_txt = f"{formatar_brl(real)} / {formatar_brl(orc)} ({pct:.0f}%)"

        blocos.append(
            f"""
            <div class="budget-row">
                <div class="budget-top">
                    <span class="budget-cat">{icone} {cat}</span>
                    <span class="budget-nums">{status_txt}</span>
                </div>
                <div class="budget-track">
                    <div class="budget-fill" style="width: {largura:.1f}%; background: {cor};"></div>
                </div>
            </div>
            """
        )
    st.markdown("".join(blocos), unsafe_allow_html=True)


# ==============================================================================
# INICIALIZAÇÃO DO APP
# ==============================================================================
injetar_design_system()

if not verificar_acesso():
    st.stop()

df_lanc, df_cat, df_membros, df_regras, df_orc = carregar_dados()
mapa_cats = obter_mapa_categorias(df_cat)
lista_categorias = sorted(list(mapa_cats.keys()))

lista_titulares = sorted(
    list(
        {t for t in df_membros["titular"].dropna().tolist() if str(t).strip()}
        | {t for t in df_lanc["titular"].dropna().tolist() if str(t).strip()}
        | {"Família / Casa"}
    )
)

# Cabeçalho Superior Profissional
col_top1, col_top2 = st.columns([5, 1])
with col_top1:
    st.markdown(
        f"""
        <div class="app-topbar">
            <div>
                <div class="app-topbar-title">👨‍👩‍👧‍👦 Finanças da Família</div>
                <div class="app-topbar-sub">Painel integrado • {len(df_lanc)} lançamentos na base</div>
            </div>
            <div class="app-topbar-badge">☁️ Google Sheets Sync</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with col_top2:
    if st.button("🔒 Sair", use_container_width=True, key="btn_bloquear_topo"):
        st.session_state["autenticado"] = False
        st.rerun()

aba_painel, aba_importar, aba_extrato, aba_config = st.tabs(
    ["📊 Visão Geral", "➕ Importar & Lançar", "🧾 Extrato", "⚙️ Cadastros & Metas"]
)

# ==============================================================================
# ABA 1: VISÃO GERAL ANALÍTICA (RESPONSIVA PC & CELULAR)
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

    with st.expander("🔍 Filtros do Painel (Mês, Membro, Conta e Categoria)", expanded=True):
        col_f1, col_f2, col_f3, col_f4 = st.columns(4)
        with col_f1:
            mes_sel = st.selectbox(
                "Mês de Referência",
                meses_disponiveis,
                index=meses_disponiveis.index(mes_default),
                key="painel_filtro_mes",
            )
        with col_f2:
            titulares_filtro = ["Todos"] + sorted(df_lanc["titular"].dropna().unique().tolist())
            titular_sel = st.selectbox("Titular / Membro", titulares_filtro, index=0, key="painel_filtro_titular")
        with col_f3:
            contas = ["Todas"] + sorted(df_lanc["conta"].dropna().unique().tolist())
            conta_sel = st.selectbox("Conta / Cartão", contas, index=0, key="painel_filtro_conta")
        with col_f4:
            cats_filtro = ["Todas"] + sorted(df_lanc["categoria"].dropna().unique().tolist())
            cat_sel = st.selectbox("Categoria", cats_filtro, index=0, key="painel_filtro_categoria")

    df_mes = df_lanc[df_lanc["mes_ref"] == mes_sel].copy()
    df_ant = df_lanc[df_lanc["mes_ref"] == mes_anterior_str(mes_sel)].copy()

    if titular_sel != "Todos":
        df_mes = df_mes[df_mes["titular"] == titular_sel]
        df_ant = df_ant[df_ant["titular"] == titular_sel]
    if conta_sel != "Todas":
        df_mes = df_mes[df_mes["conta"] == conta_sel]
        df_ant = df_ant[df_ant["conta"] == conta_sel]
    if cat_sel != "Todas":
        df_mes = df_mes[df_mes["categoria"] == cat_sel]
        df_ant = df_ant[df_ant["categoria"] == cat_sel]

    receitas = df_mes[df_mes["tipo"] == "Receita"]["valor"].sum()
    despesas = df_mes[df_mes["tipo"] == "Despesa"]["valor"].sum()
    saldo = receitas - despesas
    taxa_poupanca = ((saldo / receitas) * 100) if receitas > 0 else 0.0

    rec_ant = df_ant[df_ant["tipo"] == "Receita"]["valor"].sum()
    desp_ant = df_ant[df_ant["tipo"] == "Despesa"]["valor"].sum()

    delta_rec = f"{((receitas - rec_ant) / rec_ant * 100):+.1f}% vs mês ant." if rec_ant > 0 else None
    delta_desp = f"{((despesas - desp_ant) / desp_ant * 100):+.1f}% vs mês ant." if desp_ant > 0 else None

    # Cards Principais em Grid Responsivo (4 colunas no PC, 2x2 no Celular)
    renderizar_kpis_html(receitas, despesas, saldo, taxa_poupanca, delta_rec, delta_desp)

    df_desp = df_mes[df_mes["tipo"] == "Despesa"].copy()
    if df_desp.empty:
        st.info(
            f"Nenhuma despesa encontrada para **{mes_sel}** com os filtros atuais. "
            "Use a aba **➕ Importar & Lançar** para subir um extrato ou registrar um gasto."
        )
    else:
        qtd_tx = len(df_desp)
        ticket_medio = despesas / qtd_tx if qtd_tx else 0.0
        maior_gasto = df_desp.loc[df_desp["valor"].idxmax()]

        st.markdown(
            f"""
            <div class="mini-stats-grid">
                <div class="mini-stat">
                    <span class="mini-stat-label">🧾 Qtd. de Despesas</span>
                    <span class="mini-stat-val">{qtd_tx} lançamentos</span>
                </div>
                <div class="mini-stat">
                    <span class="mini-stat-label">📊 Ticket Médio</span>
                    <span class="mini-stat-val">{formatar_brl(ticket_medio)}</span>
                </div>
                <div class="mini-stat">
                    <span class="mini-stat-label">🔥 Maior Gasto ({html.escape(str(maior_gasto['titular']))})</span>
                    <span class="mini-stat-val">{formatar_brl(maior_gasto['valor'])}</span>
                    <span class="mini-stat-sub">{html.escape(str(maior_gasto['descricao']))}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Linha 1: Conta/Cartão e Titular/Membro
        col_ct1, col_ct2 = st.columns(2)
        with col_ct1:
            with st.container(border=True):
                st.markdown('<div class="section-title">💳 Gastos por Conta / Cartão</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Comparativo por meio de pagamento</div>', unsafe_allow_html=True)
                resumo_conta = (
                    df_desp.groupby("conta", as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=False)
                )
                resumo_conta["pct"] = (resumo_conta["valor"] / despesas * 100).round(1)
                resumo_conta["texto"] = resumo_conta.apply(
                    lambda r: f"{formatar_brl(r['valor'])} ({r['pct']:.0f}%)", axis=1
                )
                fig_conta = px.bar(
                    resumo_conta,
                    x="conta",
                    y="valor",
                    text="texto",
                    color="conta",
                    color_discrete_sequence=PALETA_CATEGORIAS,
                )
                fig_conta.update_traces(textposition="outside", marker_line_width=0)
                fig_conta.update_layout(
                    showlegend=False,
                    xaxis_title="",
                    yaxis_title="",
                    yaxis=dict(showticklabels=False, showgrid=False, range=[0, resumo_conta["valor"].max() * 1.26]),
                    xaxis=dict(showgrid=False),
                )
                aplicar_tema_plotly(fig_conta, altura=285)
                st.plotly_chart(fig_conta, use_container_width=True, config=PLOTLY_CONFIG, key="chart_gastos_conta")

        with col_ct2:
            with st.container(border=True):
                st.markdown('<div class="section-title">👤 Gastos por Titular / Membro</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Participação por pessoa da família</div>', unsafe_allow_html=True)
                resumo_tit = (
                    df_desp.groupby("titular", as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=False)
                )
                resumo_tit["pct"] = (resumo_tit["valor"] / despesas * 100).round(1)
                resumo_tit["texto"] = resumo_tit.apply(
                    lambda r: f"{formatar_brl(r['valor'])} ({r['pct']:.0f}%)", axis=1
                )
                fig_tit = px.bar(
                    resumo_tit,
                    x="titular",
                    y="valor",
                    text="texto",
                    color="titular",
                    color_discrete_sequence=PALETA_CATEGORIAS[1:],
                )
                fig_tit.update_traces(textposition="outside", marker_line_width=0)
                fig_tit.update_layout(
                    showlegend=False,
                    xaxis_title="",
                    yaxis_title="",
                    yaxis=dict(showticklabels=False, showgrid=False, range=[0, resumo_tit["valor"].max() * 1.26]),
                    xaxis=dict(showgrid=False),
                )
                aplicar_tema_plotly(fig_tit, altura=285)
                st.plotly_chart(fig_tit, use_container_width=True, config=PLOTLY_CONFIG, key="chart_gastos_titular")

        # Linha 2: Categoria e Subcategoria
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            with st.container(border=True):
                st.markdown('<div class="section-title">🍩 Distribuição por Categoria</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Peso percentual de cada grupo</div>', unsafe_allow_html=True)
                resumo_cat = (
                    df_desp.groupby("categoria", as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=False)
                )
                fig_cat = px.pie(
                    resumo_cat,
                    values="valor",
                    names="categoria",
                    hole=0.58,
                    color_discrete_sequence=PALETA_CATEGORIAS,
                )
                fig_cat.update_traces(
                    textposition="inside",
                    textinfo="percent+label",
                    marker=dict(line=dict(color="#FFFFFF", width=2)),
                )
                fig_cat.update_layout(
                    showlegend=False,
                    annotations=[
                        dict(
                            text=f"<b>Total</b><br>{formatar_brl(despesas)}",
                            x=0.5,
                            y=0.5,
                            font_size=12,
                            showarrow=False,
                        )
                    ],
                )
                aplicar_tema_plotly(fig_cat, altura=305)
                st.plotly_chart(fig_cat, use_container_width=True, config=PLOTLY_CONFIG, key="chart_dist_categoria")

        with col_g2:
            with st.container(border=True):
                st.markdown('<div class="section-title">🔎 Top Subcategorias</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Detalhamento dos maiores ofensores</div>', unsafe_allow_html=True)
                resumo_sub = (
                    df_desp.groupby(["categoria", "subcategoria"], as_index=False)["valor"]
                    .sum()
                    .sort_values("valor", ascending=True)
                )
                resumo_sub["rotulo"] = resumo_sub["categoria"] + " › " + resumo_sub["subcategoria"]
                resumo_sub["texto"] = resumo_sub["valor"].apply(formatar_brl)
                fig_sub = px.bar(
                    resumo_sub.tail(10),
                    x="valor",
                    y="rotulo",
                    orientation="h",
                    text="texto",
                    color="categoria",
                    color_discrete_sequence=PALETA_CATEGORIAS,
                )
                fig_sub.update_traces(textposition="outside", marker_line_width=0)
                fig_sub.update_layout(
                    showlegend=False,
                    xaxis_title="",
                    yaxis_title="",
                    xaxis=dict(showticklabels=False, showgrid=False, range=[0, resumo_sub["valor"].max() * 1.32]),
                    yaxis=dict(showgrid=False),
                )
                aplicar_tema_plotly(fig_sub, altura=305)
                st.plotly_chart(fig_sub, use_container_width=True, config=PLOTLY_CONFIG, key="chart_detalhe_subcat")

        # Controle Visual de Orçamento (Excelente leitura em Celular e PC)
        with st.container(border=True):
            st.markdown('<div class="section-title">🎯 Acompanhamento de Metas (Orçado vs. Realizado)</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-sub">Consumo do orçamento mensal por categoria</div>', unsafe_allow_html=True)

            real_cat = df_desp.groupby("categoria", as_index=False)["valor"].sum().rename(columns={"valor": "Realizado"})
            orc_cat = df_orc.groupby("categoria", as_index=False)["limite_mensal"].sum().rename(columns={"limite_mensal": "Orçado"})
            comp_df = pd.merge(orc_cat, real_cat, on="categoria", how="outer").fillna(0.0)
            comp_df["Saldo_Orc"] = comp_df["Orçado"] - comp_df["Realizado"]
            comp_df["Pct_Uso"] = comp_df.apply(
                lambda r: (r["Realizado"] / r["Orçado"] * 100) if r["Orçado"] > 0 else (100.0 if r["Realizado"] > 0 else 0.0),
                axis=1,
            )
            comp_df = comp_df.sort_values(["Pct_Uso", "Realizado"], ascending=[False, False])
            renderizar_barras_orcamento(comp_df)

            with st.expander("Ver tabela numérica completa (Orçado x Realizado x Saldo)"):
                comp_view = pd.DataFrame({
                    "Categoria": comp_df["categoria"],
                    "Orçado": comp_df["Orçado"].apply(formatar_brl),
                    "Realizado": comp_df["Realizado"].apply(formatar_brl),
                    "Saldo": comp_df["Saldo_Orc"].apply(formatar_brl),
                    "% Uso": comp_df["Pct_Uso"].apply(lambda x: f"{x:.1f}%"),
                })
                st.dataframe(comp_view, use_container_width=True, hide_index=True)

        # Matriz Cruzada Titular x Conta
        with st.container(border=True):
            st.markdown('<div class="section-title">🧩 Matriz Cruzada: Membro da Família × Conta / Cartão</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-sub">Distribuição consolidada por responsável e cartão</div>', unsafe_allow_html=True)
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
            st.dataframe(matriz_tc.map(formatar_brl), use_container_width=True)

        # Linha 3: Evolução Mensal e Curva Acumulada
        col_e1, col_e2 = st.columns(2)
        with col_e1:
            with st.container(border=True):
                st.markdown('<div class="section-title">📅 Evolução Mensal</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Histórico comparativo de Receitas e Despesas</div>', unsafe_allow_html=True)
                df_evo = df_lanc.copy()
                if titular_sel != "Todos":
                    df_evo = df_evo[df_evo["titular"] == titular_sel]
                if conta_sel != "Todas":
                    df_evo = df_evo[df_evo["conta"] == conta_sel]
                evo_grp = df_evo.groupby(["mes_ref", "tipo"], as_index=False)["valor"].sum()
                fig_evo = px.bar(
                    evo_grp,
                    x="mes_ref",
                    y="valor",
                    color="tipo",
                    barmode="group",
                    color_discrete_map={"Receita": "#059669", "Despesa": "#E11D48"},
                )
                fig_evo.update_traces(marker_line_width=0)
                fig_evo.update_layout(
                    xaxis_title="",
                    yaxis_title="",
                    legend_title="",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                aplicar_tema_plotly(fig_evo, altura=280)
                st.plotly_chart(fig_evo, use_container_width=True, config=PLOTLY_CONFIG, key="chart_evolucao_mensal")

        with col_e2:
            with st.container(border=True):
                st.markdown('<div class="section-title">📈 Curva Acumulada no Mês</div>', unsafe_allow_html=True)
                st.markdown('<div class="section-sub">Velocidade de consumo ao longo dos dias</div>', unsafe_allow_html=True)
                diario = df_desp.groupby("data", as_index=False)["valor"].sum().sort_values("data")
                diario["Acumulado"] = diario["valor"].cumsum()
                fig_acum = go.Figure()
                fig_acum.add_trace(
                    go.Scatter(
                        x=diario["data"],
                        y=diario["Acumulado"],
                        mode="lines+markers",
                        fill="tozeroy",
                        fillcolor="rgba(37, 99, 235, 0.10)",
                        line=dict(color="#2563EB", width=2.5),
                        marker=dict(size=6, color="#1E3A8A"),
                    )
                )
                fig_acum.update_layout(xaxis_title="", yaxis_title="")
                aplicar_tema_plotly(fig_acum, altura=280)
                st.plotly_chart(fig_acum, use_container_width=True, config=PLOTLY_CONFIG, key="chart_curva_acumulada")

# ==============================================================================
# ABA 2: IMPORTAR EXTRATO/FATURA OU LANÇAMENTO RÁPIDO MANUAL
# ==============================================================================
with aba_importar:
    modo_entrada = st.radio(
        "Escolha o modo de registro",
        ["📄 Importar Extrato / Fatura (OFX ou PDF)", "✍️ Lançamento Rápido Manual (Pix / Dinheiro)"],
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
            st.markdown('<div class="section-title">✍️ Registrar Lançamento Avulso</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-sub">Ideal para registrar Pix, dinheiro ou compras avulsas direto pelo celular</div>', unsafe_allow_html=True)

            m_c1, m_c2, m_c3 = st.columns([1, 1, 1])
            with m_c1:
                man_data = st.date_input("Data", value=date.today(), format="DD/MM/YYYY", key="man_data")
            with m_c2:
                man_tipo = st.selectbox("Tipo", ["Despesa", "Receita"], key="man_tipo")
            with m_c3:
                man_valor = st.number_input("Valor (R$)", min_value=0.01, step=10.0, format="%.2f", key="man_valor")

            m_c4, m_c5 = st.columns([1.5, 1])
            with m_c4:
                man_desc = st.text_input("Descrição", placeholder="Ex: Feira livre, Pix escola...", key="man_desc")
            with m_c5:
                contas_existentes = sorted([c for c in df_lanc["conta"].dropna().unique().tolist() if str(c).strip()])
                man_conta = st.text_input(
                    "Conta / Meio",
                    value=contas_existentes[0] if contas_existentes else "Conta Corrente / Pix",
                    key="man_conta",
                )

            m_c6, m_c7, m_c8 = st.columns(3)
            with m_c6:
                man_tit = st.selectbox("Titular / Membro", lista_titulares, key="man_titular")
            with m_c7:
                idx_cat_padrao = lista_categorias.index("Receitas") if (man_tipo == "Receita" and "Receitas" in lista_categorias) else 0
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
                    st.success("Lançamento registrado com sucesso!")
                    st.rerun()

    else:
        with st.container(border=True):
            st.markdown('<div class="section-title">📤 Importar Extrato Bancário ou Fatura</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-sub">Arquiva o original no Google Drive e classifica os lançamentos automaticamente</div>', unsafe_allow_html=True)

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
# ABA 3: EXTRATO (FEED MOBILE + EDIÇÃO EM LOTE PC)
# ==============================================================================
with aba_extrato:
    if df_lanc.empty:
        st.info("Ainda não há lançamentos gravados.")
    else:
        f_col1, f_col2, f_col3, f_col4 = st.columns([1.4, 1, 1, 1])
        with f_col1:
            busca = st.text_input("Buscar descrição", placeholder="Ex: Supermercado, Uber...", key="ext_filtro_busca")
        with f_col2:
            filtro_mes_ext = st.selectbox(
                "Mês",
                ["Todos"] + sorted(df_lanc["mes_ref"].unique().tolist(), reverse=True),
                key="ext_filtro_mes",
            )
        with f_col3:
            filtro_tit_ext = st.selectbox(
                "Titular",
                ["Todos"] + sorted(df_lanc["titular"].unique().tolist()),
                key="ext_filtro_titular",
            )
        with f_col4:
            filtro_cat_ext = st.selectbox(
                "Categoria",
                ["Todas"] + sorted(df_lanc["categoria"].unique().tolist()),
                key="ext_filtro_categoria",
            )

        df_view = df_lanc.sort_values("data", ascending=False).copy()
        if busca.strip():
            df_view = df_view[df_view["descricao"].str.contains(busca, case=False, na=False)]
        if filtro_mes_ext != "Todos":
            df_view = df_view[df_view["mes_ref"] == filtro_mes_ext]
        if filtro_tit_ext != "Todos":
            df_view = df_view[df_view["titular"] == filtro_tit_ext]
        if filtro_cat_ext != "Todas":
            df_view = df_view[df_view["categoria"] == filtro_cat_ext]

        modo_extrato = st.radio(
            "Modo de visualização do extrato",
            ["📱 Feed Visual (Ideal Celular)", "🖥️ Tabela Editável em Lote (Ideal PC)"],
            horizontal=True,
            label_visibility="collapsed",
            key="ext_modo_visualizacao",
        )

        if modo_extrato.startswith("📱"):
            st.caption(f"Exibindo {min(len(df_view), 60)} de {len(df_view)} lançamentos filtrados.")
            cards_html = []
            for _, r in df_view.head(60).iterrows():
                cat = str(r["categoria"])
                sub = str(r["subcategoria"])
                icone = ICONES_CATEGORIA.get(cat, "💳")
                desc_safe = html.escape(str(r["descricao"]))
                tit_safe = html.escape(str(r["titular"]))
                conta_safe = html.escape(str(r["conta"]))
                cat_sub_safe = html.escape(f"{cat} › {sub}")
                data_br = "/".join(str(r["data"])[:10].split("-")[::-1])
                eh_rec = r["tipo"] == "Receita"
                sinal = "+" if eh_rec else "-"
                cls_val = "rec" if eh_rec else "desp"

                cards_html.append(
                    f"""
                    <div class="tx-item">
                        <div class="tx-left">
                            <div class="tx-avatar">{icone}</div>
                            <div class="tx-info">
                                <div class="tx-desc">{desc_safe}</div>
                                <div class="tx-meta">
                                    <span class="tx-pill">{cat_sub_safe}</span>
                                    <span class="tx-pill-member">👤 {tit_safe}</span>
                                    <span>• {conta_safe}</span>
                                </div>
                            </div>
                        </div>
                        <div class="tx-right">
                            <div class="tx-amount {cls_val}">{sinal} {formatar_brl(r['valor'])}</div>
                            <div class="tx-date">{data_br}</div>
                        </div>
                    </div>
                    """
                )
            st.markdown("".join(cards_html), unsafe_allow_html=True)

        else:
            st.caption("Clique diretamente nas células de **Titular**, **Categoria** ou **Subcategoria** para editar e salvar:")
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
# ABA 4: CADASTROS (MEMBROS, CATEGORIAS, REGRAS & METAS)
# ==============================================================================
with aba_config:
    with st.container(border=True):
        st.markdown('<div class="section-title">👨‍👩‍👧‍👦 1. Membros / Titulares da Família</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-sub">Adicione ou edite os responsáveis da casa (use o ícone + no final da tabela para incluir)</div>', unsafe_allow_html=True)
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
        if st.button("Salvar Membros da Família", type="primary", key="cfg_salvar_membros_btn"):
            salvar_membros_tabela(membros_editado)
            st.success("Lista de membros atualizada com sucesso!")
            st.rerun()

    with st.container(border=True):
        st.markdown('<div class="section-title">🏷️ 2. Categorias e Subcategorias</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-sub">Crie novas ramificações para detalhar seus relatórios</div>', unsafe_allow_html=True)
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

    with st.container(border=True):
        st.markdown('<div class="section-title">🎯 3. Metas de Orçamento Mensal</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-sub">Defina o teto mensal de gastos por categoria para alimentar as barras de progresso</div>', unsafe_allow_html=True)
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

    with st.expander("🤖 4. Gerenciar Regras Automáticas de Classificação (De-Para)"):
        st.caption("Palavras-chave que classificam automaticamente os extratos e faturas importados:")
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
