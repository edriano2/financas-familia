"""Persistência local em SQLite (substitui Google Sheets/Drive).

Mesma interface pública do antigo google_services.py: as telas só trocam
o import. Banco em dados/financas.db (ou FINANCAS_DB / app_config.db_path).

ATENÇÃO Streamlit Cloud: o disco é efêmero — reinício/redeploy pode apagar
o banco. Mitigações: exportar_backup()/restaurar_backup() (arquivo) e a
linha `backup_sqlite_b64` nos Secrets, restaurada na inicialização quando
o banco está vazio. Sem Google: nenhuma dependência externa além de pandas.
"""
import base64
import gzip
import hashlib
import io
import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

try:  # constantes do projeto; fallback mantém o módulo testável isolado
    from conciliacao import EXTRAS, FATURA_COLUNAS
    from classificacao import REGRA_COLUNAS, RATEIO_COLUNAS
except Exception:  # pragma: no cover
    EXTRAS = ["origem_importacao", "chave_origem", "conta_origem", "conta_bancaria_id",
              "parcela_atual", "parcelas_total", "status_conciliacao", "base_limite",
              "classificacao_manual", "regra_aplicada", "regra_status", "ids_importacao",
              "categoria_pluggy"]
    FATURA_COLUNAS = ["cartao", "mes_fatura", "fechamento", "vencimento", "total_fatura",
                      "limite_total", "limite_utilizado", "total_futuro", "status",
                      "arquivo_origem", "hash_arquivo", "mes_competencia"]
    REGRA_COLUNAS = ["palavra_chave", "categoria", "subcategoria", "modo", "prioridade",
                     "conta", "tipo", "ativo", "categoria_origem", "subcategoria_origem"]
    RATEIO_COLUNAS = ["id_transacao", "categoria", "subcategoria", "valor"]

TABELAS = {
    "Lancamentos": ["id_transacao", "data", "mes_ref", "conta", "titular", "descricao",
                    "valor", "tipo", "categoria", "subcategoria", "arquivo_origem",
                    "cartao_fatura", "mes_fatura", *EXTRAS],
    "Faturas": FATURA_COLUNAS,
    "Rateios": RATEIO_COLUNAS,
    "Grupos_Gastos": ["categoria", "grupo"],
    "Categorias": ["categoria", "subcategoria", "tipo"],
    "Membros": ["titular", "perfil"],
    "Regras_De_Para": REGRA_COLUNAS,
    "Orcamento": ["categoria", "subcategoria", "limite_mensal"],
    "Cartoes": ["cartao", "instituicao", "titular", "limite_total",
                "dia_fechamento", "dia_vencimento", "aliases"],
    "Usuarios": ["usuario", "nome_exibicao", "senha_hash", "perfil", "ativo"],
}
ABAS_PADRAO = TABELAS  # compatibilidade com testes/telas existentes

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




_CATEGORIAS = [["Alimentação", "Supermercado", "Despesa"], ["Alimentação", "Restaurante / Delivery", "Despesa"],
               ["Alimentação", "Padaria / Açougue", "Despesa"], ["Moradia", "Energia / Água / Gás", "Despesa"],
               ["Moradia", "Internet / Telefone", "Despesa"], ["Transporte", "Combustível", "Despesa"],
               ["Saúde", "Farmácia", "Despesa"], ["Educação", "Escola / Cursos / Livros", "Despesa"],
               ["Outros", "Diversos", "Despesa"], ["Receitas", "Salário / Pró-labore", "Receita"],
               ["Receitas", "Rendimentos / Reembolsos", "Receita"]]
_MEMBROS = [["Família / Casa", "Despesas Compartilhadas"], ["Edriano", "Responsável"],
            ["Luciane", "Responsável"], ["Dependentes", "Filhos / Outros"]]
_CARTOES = [["Itaú Personalité", "Itaú", "Família / Casa", "123116.00", "4", "11", ""]]


def _secrets():
    try:
        import streamlit as st
        return st.secrets
    except Exception:
        return {}


def caminho_banco():
    cfg = {}
    try:
        cfg = dict(_secrets().get("app_config", {}) or {})
    except Exception:
        pass
    return Path(os.environ.get("FINANCAS_DB") or cfg.get("db_path") or "dados/financas.db")


def _conectar():
    caminho = caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=10000")
    return con


def _limpar_cache():
    try:
        import streamlit as st
        st.cache_data.clear()
    except Exception:
        pass


def gerar_hash_senha(senha):
    return hashlib.sha256(f"financas_familia_auth_v1:{str(senha).strip()}".encode()).hexdigest()


def inferir_instituicao_por_nome(nome):
    try:
        from bancos import instituicao
        reconhecida = instituicao(nome)
        if reconhecida != "Outro":
            return reconhecida
    except Exception:
        pass
    txt = str(nome).lower()
    for chave, inst in (("itaú", "Itaú"), ("itau", "Itaú"), ("personalit", "Itaú"),
                        ("nubank", "Nubank"), ("bradesco", "Bradesco"),
                        ("banco do brasil", "Banco do Brasil"), ("ourocard", "Banco do Brasil"),
                        ("santander", "Santander"), ("caixa", "Caixa"), ("inter", "Inter")):
        if chave in txt:
            return inst
    return "Outro"


def _criar_tabelas(con):
    for tabela, colunas in TABELAS.items():
        cols = ", ".join(f'"{c}" TEXT' for c in colunas)
        con.execute(f'CREATE TABLE IF NOT EXISTS "{tabela}" ({cols})')
    con.execute("CREATE TABLE IF NOT EXISTS _meta (chave TEXT PRIMARY KEY, valor TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS _arquivos (nome TEXT, mime TEXT, mes_ref TEXT, conteudo BLOB)")


def _contar(con, tabela):
    return con.execute(f'SELECT COUNT(*) FROM "{tabela}"').fetchone()[0]


def _inserir(con, tabela, linhas):
    colunas = TABELAS[tabela]
    con.executemany(
        f'INSERT INTO "{tabela}" ({",".join(chr(34)+c+chr(34) for c in colunas)}) '
        f'VALUES ({",".join("?" * len(colunas))})',
        [[str(v) if v is not None else "" for v in linha] for linha in linhas])


def _admin_inicial():
    cfg = {}
    try:
        cfg = dict(_secrets().get("app_config", {}) or {})
    except Exception:
        pass
    usuario = str(cfg.get("admin_usuario") or "edriano").strip().lower()
    senha = str(cfg.get("admin_senha_inicial") or cfg.get("family_pin") or "").strip()
    return [[usuario, usuario.capitalize(), gerar_hash_senha(senha) if senha else "",
             "Administrador", "Sim"]]


def inicializar_banco_uma_vez():
    con = _conectar()
    try:
        _criar_tabelas(con)
        vazio = all(_contar(con, t) == 0 for t in TABELAS)
        if vazio:
            _restaurar_backup_secrets(con)
            vazio = all(_contar(con, t) == 0 for t in TABELAS)
        if vazio:
            _inserir(con, "Categorias", _CATEGORIAS)
            _inserir(con, "Membros", _MEMBROS)
            _inserir(con, "Cartoes", _CARTOES)
            _inserir(con, "Usuarios", _admin_inicial())
        con.commit()
        return True
    finally:
        con.close()


inicializar_planilha_uma_vez = inicializar_banco_uma_vez  # compatibilidade


def _ler_tabela(con, tabela):
    colunas = TABELAS[tabela]
    linhas = con.execute(
        f'SELECT {",".join(chr(34)+c+chr(34) for c in colunas)} FROM "{tabela}"').fetchall()
    return pd.DataFrame([list(l) for l in linhas], columns=colunas)


def _ler_todas_tabelas():
    inicializar_banco_uma_vez()
    con = _conectar()
    try:
        _criar_tabelas(con)
        dfs = {t: _ler_tabela(con, t) for t in TABELAS}
    finally:
        con.close()
    return dfs, datetime.now().strftime("%d/%m/%Y %H:%M:%S")


_ler_todas_abas_batch = _ler_todas_tabelas  # compatibilidade


def _substituir(tabela, df):
    inicializar_banco_uma_vez()
    colunas = TABELAS[tabela]
    dados = df.copy().fillna("") if df is not None else pd.DataFrame(columns=colunas)
    for c in colunas:
        if c not in dados:
            dados[c] = ""
    con = _conectar()
    try:
        _criar_tabelas(con)
        with con:
            con.execute(f'DELETE FROM "{tabela}"')
            _inserir(con, tabela, dados[colunas].astype(str).values.tolist())
    finally:
        con.close()
    _limpar_cache()


def _acrescentar(tabela, df):
    if df is None or len(df) == 0:
        return
    inicializar_banco_uma_vez()
    colunas = TABELAS[tabela]
    dados = df.copy().fillna("")
    for c in colunas:
        if c not in dados:
            dados[c] = ""
    con = _conectar()
    try:
        _criar_tabelas(con)
        with con:
            _inserir(con, tabela, dados[colunas].astype(str).values.tolist())
    finally:
        con.close()
    _limpar_cache()


def _numero(serie):
    def conv(v):
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).strip().replace("R$", "").replace(" ", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        try:
            return float(s or 0)
        except ValueError:
            return 0.0
    return serie.apply(conv)


# ------------------------------------------------------------------ usuários
def carregar_usuarios():
    dfs, _ = _ler_todas_tabelas()
    df = dfs["Usuarios"].copy()
    if df.empty:
        return pd.DataFrame(_admin_inicial(), columns=TABELAS["Usuarios"])
    df["usuario"] = df["usuario"].astype(str).str.strip().str.lower()
    df["perfil"] = df["perfil"].astype(str).str.strip().replace("", "Visualizador")
    df["ativo"] = df["ativo"].astype(str).str.strip().replace("", "Sim")
    return df


def salvar_usuarios_tabela(df):
    dados = df.copy().fillna("")
    dados["usuario"] = dados["usuario"].astype(str).str.strip().str.lower()
    _substituir("Usuarios", dados[dados["usuario"] != ""])


# ------------------------------------------------------------------ dados
def carregar_dados():
    dfs, hora_sync = _ler_todas_tabelas()
    df_lanc, df_cat = dfs["Lancamentos"].copy(), dfs["Categorias"].copy()
    df_membros, df_regras = dfs["Membros"].copy(), dfs["Regras_De_Para"].copy()
    df_orc, df_cartoes = dfs["Orcamento"].copy(), dfs["Cartoes"].copy()
    if not df_lanc.empty:
        df_lanc["valor"] = _numero(df_lanc["valor"])
        df_lanc["titular"] = df_lanc["titular"].astype(str).str.strip().replace("", "Família / Casa")
        df_lanc["categoria"] = df_lanc["categoria"].astype(str).str.strip().replace("", "A Classificar")
        df_lanc["subcategoria"] = df_lanc["subcategoria"].astype(str).str.strip().replace("", "Geral")
        try:
            from ptbr import data_iso, mes_iso
            df_lanc["data"] = df_lanc["data"].map(data_iso)
            df_lanc["mes_ref"] = [mes_iso(m) if str(m).strip() else str(d)[:7]
                                  for m, d in zip(df_lanc["mes_ref"], df_lanc["data"])]
        except Exception:
            pass
    if df_cat.empty:
        df_cat = pd.DataFrame(_CATEGORIAS, columns=TABELAS["Categorias"])
    if df_membros.empty:
        df_membros = pd.DataFrame(_MEMBROS, columns=TABELAS["Membros"])
    if not df_orc.empty:
        df_orc["limite_mensal"] = _numero(df_orc["limite_mensal"])
    if not df_cartoes.empty:
        df_cartoes["instituicao"] = df_cartoes.apply(
            lambda r: str(r["instituicao"]).strip() or inferir_instituicao_por_nome(r["cartao"]), axis=1)
        df_cartoes["limite_total"] = _numero(df_cartoes["limite_total"])
        df_cartoes["dia_fechamento"] = pd.to_numeric(df_cartoes["dia_fechamento"], errors="coerce").fillna(4).astype(int)
        df_cartoes["dia_vencimento"] = pd.to_numeric(df_cartoes["dia_vencimento"], errors="coerce").fillna(11).astype(int)
    try:
        from financeiro import ajustar_competencias
        df_lanc = ajustar_competencias(df_lanc, df_cartoes, dfs.get("Faturas"))
    except Exception:
        pass
    return df_lanc, df_cat, df_membros, df_regras, df_orc, df_cartoes, hora_sync


def salvar_lancamentos(novos_df):
    _acrescentar("Lancamentos", novos_df)


def reescrever_lancamentos(df_atualizado):
    _substituir("Lancamentos", df_atualizado)


def persistir_lancamentos_pluggy_incremental(df):
    """Insere/atualiza somente lançamentos Pluggy, preservando campos locais.

    A chave primária lógica é id_transacao. Campos de classificação manual,
    titular, observações, rateios e conciliação existentes nunca são apagados
    por uma atualização vinda do banco.
    """
    if df is None or df.empty:
        return {"novos": 0, "atualizados": 0, "inalterados": 0}
    colunas = TABELAS["Lancamentos"]
    dados = df.copy().fillna("")
    for c in colunas:
        if c not in dados:
            dados[c] = ""
    dados = dados[dados["origem_importacao"].astype(str).str.casefold().eq("pluggy")]
    if dados.empty:
        return {"novos": 0, "atualizados": 0, "inalterados": 0}

    campos_fonte = [
        "data", "mes_ref", "conta", "descricao", "valor", "tipo",
        "arquivo_origem", "origem_importacao", "chave_origem", "conta_origem",
        "categoria_pluggy", "parcela_atual", "parcelas_total",
    ]
    contadores = {"novos": 0, "atualizados": 0, "inalterados": 0}
    con = _conectar()
    try:
        _criar_tabelas(con)
        with con:
            for _, linha in dados.iterrows():
                registro = {c: str(linha.get(c, "") if linha.get(c) is not None else "") for c in colunas}
                ident = registro["id_transacao"]
                if not ident:
                    continue
                atual = con.execute(
                    'SELECT * FROM "Lancamentos" WHERE "id_transacao"=? LIMIT 1', (ident,)
                ).fetchone()
                if atual is None:
                    _inserir(con, "Lancamentos", [[registro[c] for c in colunas]])
                    contadores["novos"] += 1
                    continue
                atual = dict(zip(colunas, atual))
                alteracoes = {c: registro[c] for c in campos_fonte if atual.get(c, "") != registro[c]}
                # Atualização automática só pode classificar se o usuário ainda não classificou.
                categoria_manual = str(atual.get("classificacao_manual", "")).casefold() == "sim"
                categoria_atual = str(atual.get("categoria", "")).strip()
                if not categoria_manual and categoria_atual in ("", "A Classificar"):
                    for c in ("categoria", "subcategoria", "regra_aplicada", "regra_status"):
                        if atual.get(c, "") != registro.get(c, ""):
                            alteracoes[c] = registro.get(c, "")
                # Preserva vínculo de fatura, conciliação, titular e campos locais.
                if alteracoes:
                    set_sql = ", ".join(f'"{c}"=?' for c in alteracoes)
                    con.execute(
                        f'UPDATE "Lancamentos" SET {set_sql} WHERE "id_transacao"=?',
                        [*alteracoes.values(), ident],
                    )
                    contadores["atualizados"] += 1
                else:
                    contadores["inalterados"] += 1
    finally:
        con.close()
    _limpar_cache()
    return contadores


def carregar_faturas():
    return _ler_todas_tabelas()[0]["Faturas"].copy()


def salvar_fatura(fatura):
    df = carregar_faturas()
    if not df.empty:
        df = df[~(df["cartao"].eq(fatura["cartao"]) & df["mes_fatura"].eq(fatura["mes_fatura"]))]
    _substituir("Faturas", pd.concat([df, pd.DataFrame([fatura])], ignore_index=True).fillna(""))


def adicionar_categoria_subcategoria(categoria, subcategoria, tipo="Despesa"):
    _acrescentar("Categorias", pd.DataFrame(
        [[categoria.strip(), (subcategoria or "").strip() or "Geral", tipo.strip()]],
        columns=TABELAS["Categorias"]))


def salvar_membros_tabela(df):
    dados = df.copy().fillna("")
    _substituir("Membros", dados[dados["titular"].astype(str).str.strip() != ""])


def salvar_novas_regras(regras_novas):
    if regras_novas:
        _acrescentar("Regras_De_Para", pd.DataFrame(
            [[kw.upper().strip(), cat.strip(), (sub or "").strip() or "Geral"]
             for kw, cat, sub in regras_novas], columns=["palavra_chave", "categoria", "subcategoria"]))


def salvar_regras_tabela(df):
    dados = df.copy().fillna("")
    for c in REGRA_COLUNAS:
        if c not in dados:
            dados[c] = ""
    _substituir("Regras_De_Para", dados[dados["palavra_chave"].astype(str).str.strip() != ""])


def carregar_rateios():
    df = _ler_todas_tabelas()[0]["Rateios"].copy()
    if not df.empty:
        df["valor"] = _numero(df["valor"])
    return df


def salvar_rateio(id_transacao, partes):
    df = carregar_rateios()
    df = df[df["id_transacao"].astype(str).ne(str(id_transacao))]
    _substituir("Rateios", pd.concat([df, partes], ignore_index=True).fillna(""))


def salvar_orcamento_tabela(df):
    dados = df.copy().fillna("")
    _substituir("Orcamento", dados[dados["categoria"].astype(str).str.strip() != ""])


def salvar_cartoes_tabela(df):
    dados = df.copy().fillna("")
    dados = dados[dados["cartao"].astype(str).str.strip() != ""].copy()
    if not dados.empty:
        dados["instituicao"] = dados.apply(
            lambda r: str(r.get("instituicao", "")).strip() or inferir_instituicao_por_nome(r["cartao"]), axis=1)
    _substituir("Cartoes", dados)


def salvar_categorias_tabela(df):
    dados = df.copy().fillna("") if df is not None else pd.DataFrame(columns=TABELAS["Categorias"])
    for c in TABELAS["Categorias"]:
        if c not in dados:
            dados[c] = "Geral" if c == "subcategoria" else ("Despesa" if c == "tipo" else "")
    dados["categoria"] = dados["categoria"].astype(str).str.strip()
    dados["subcategoria"] = dados["subcategoria"].astype(str).str.strip().replace("", "Geral")
    dados["tipo"] = dados["tipo"].astype(str).str.strip().replace("", "Despesa")
    _substituir("Categorias", dados[dados["categoria"] != ""].drop_duplicates(
        subset=["categoria", "subcategoria"], keep="last"))


def carregar_grupos_gastos():
    return _ler_todas_tabelas()[0]["Grupos_Gastos"].copy()


def salvar_grupos_gastos(df):
    dados = df[["categoria", "grupo"]].fillna("").copy()
    try:
        from relatorios import GRUPOS_GASTOS
        valido = dados["grupo"].isin(GRUPOS_GASTOS).all()
    except Exception:
        valido = True
    if dados["categoria"].eq("").any() or not valido or dados["categoria"].duplicated().any():
        raise ValueError("Cada categoria precisa de um único grupo de gastos válido.")
    _substituir("Grupos_Gastos", dados)


# ------------------------------------------------------------------ arquivos/backup
def arquivar_arquivo_local(file_bytes, filename, mime_type, mes_ref):
    """Substitui o upload ao Drive: guarda o arquivo importado no SQLite."""
    inicializar_banco_uma_vez()
    con = _conectar()
    try:
        _criar_tabelas(con)
        with con:
            con.execute("INSERT INTO _arquivos VALUES (?,?,?,?)",
                        (filename, mime_type, mes_ref, sqlite3.Binary(file_bytes or b"")))
    finally:
        con.close()
    return filename, "Arquivo arquivado no banco local."


def meta_obter(chave, padrao=""):
    inicializar_banco_uma_vez()
    con = _conectar()
    try:
        _criar_tabelas(con)
        linha = con.execute("SELECT valor FROM _meta WHERE chave=?", (chave,)).fetchone()
        return linha[0] if linha else padrao
    finally:
        con.close()


def meta_definir(chave, valor):
    inicializar_banco_uma_vez()
    con = _conectar()
    try:
        _criar_tabelas(con)
        with con:
            con.execute("INSERT INTO _meta VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
                        (chave, str(valor)))
    finally:
        con.close()


def exportar_backup():
    inicializar_banco_uma_vez()
    origem = _conectar()
    destino_io = io.BytesIO()
    try:
        destino = sqlite3.connect(":memory:")
        origem.backup(destino)
        with destino:  # credenciais não viajam no backup
            destino.execute("DELETE FROM _meta WHERE chave IN "
                            "('pluggy_refresh_local', 'pluggy_oauth_pendente')")
        destino.execute("VACUUM")
        destino_io.write(destino.serialize())
        destino.close()
    finally:
        origem.close()
    return destino_io.getvalue()


def restaurar_backup(conteudo):
    if not conteudo:
        raise ValueError("Backup vazio.")
    caminho = caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".restaurando")
    temporario.write_bytes(conteudo)
    teste = sqlite3.connect(temporario)  # valida antes de substituir
    try:
        teste.execute("SELECT name FROM sqlite_master LIMIT 1").fetchone()
    finally:
        teste.close()
    temporario.replace(caminho)
    for sufixo in ("-wal", "-shm"):
        Path(str(caminho) + sufixo).unlink(missing_ok=True)
    _limpar_cache()


def gerar_linha_backup_secrets():
    bruto = gzip.compress(exportar_backup())
    return 'backup_sqlite_b64 = "' + base64.b64encode(bruto).decode() + '"'


def _restaurar_backup_secrets(con):
    try:
        linha = str(_secrets().get("backup_sqlite_b64")
                    or (_secrets().get("app_config", {}) or {}).get("backup_sqlite_b64")
                    or "").strip().strip('"\'')
    except Exception:
        linha = ""
    if not linha:
        return False
    try:
        conteudo = gzip.decompress(base64.b64decode(linha))
        origem = sqlite3.connect(":memory:")
        origem.deserialize(conteudo)
        origem.backup(con)
        origem.close()
        return True
    except Exception:
        return False

