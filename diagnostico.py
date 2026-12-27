"""Diagnóstico da sincronização nos logs (sem tokens, descrições, valores ou números de conta)."""
import re
import sys

PREFIXO = "[SYNC]"


def limpar(texto):
    """Mascara links, tokens, IDs e sequências numéricas de mensagens de erro."""
    texto = re.sub(r"https?://\S+", "<link>", str(texto))
    texto = re.sub(r"[A-Za-z0-9_\-.=]{16,}", "<oculto>", texto)
    texto = re.sub(r"\d{4,}", "<num>", texto)
    return " ".join(texto.split())[:200]


def log(mensagem):
    try:
        print(f"{PREFIXO} {mensagem}", file=sys.stdout, flush=True)
    except Exception:
        pass  # diagnóstico nunca pode derrubar o app


def falha(etapa, erro):
    log(f"FALHA em {etapa}: {type(erro).__name__}: {limpar(erro)}")


def resumo_pluggy(contas, transacoes):
    try:
        por_id = {c.get("id"): c for c in contas}
        for n, c in enumerate(contas, 1):
            do_c = [t for t in transacoes if t.get("accountId") == c.get("id")]
            datas = [str(t.get("date") or "")[:10] for t in do_c if t.get("date")]
            pend = sum(str(t.get("status") or "").upper() == "PENDING" for t in do_c)
            frescor = {k: str(v)[:25] for k, v in c.items()
                       if re.search("updat|sync|status", k, re.I) and isinstance(v, (str, int, float))}
            log(f"conta {n} {c.get('institution')} {c.get('type')}: {len(do_c)} lançamentos, "
                f"mais recente {max(datas, default='nenhum')}, pendentes {pend}, "
                f"campos de atualização {frescor or 'não informados'}")
        fora = sum(t.get("accountId") not in por_id for t in transacoes)
        if fora:
            log(f"{fora} lançamentos de contas que não vieram nos saldos")
    except Exception as erro:
        falha("resumo do Pluggy", erro)


def resumo_banco(rotulo, df):
    try:
        datas = df["data"].astype(str).str[:10] if len(df) else []
        chaves = df["chave_origem"].fillna("").astype(str) if "chave_origem" in df else None
        repetidos = 0 if chaves is None else int(chaves[chaves != ""].duplicated().sum())
        log(f"banco {rotulo}: {len(df)} linhas, data mais recente {max(datas, default='nenhuma')}, "
            f"linhas repetindo o mesmo ID do Pluggy: {repetidos}")
    except Exception as erro:
        falha("resumo do banco", erro)


def divergencias(existentes, novos):
    """Mesmo ID do Pluggy já gravado com valor ou data diferentes dos recebidos agora."""
    try:
        if existentes.empty or novos.empty or "chave_origem" not in existentes:
            log("comparação por ID: sem base para comparar")
            return
        antigos = {}
        for r in existentes.to_dict("records"):
            if r.get("chave_origem"):
                antigos.setdefault(str(r["chave_origem"]), []).append(r)
        conhecidos = valor = data = 0
        for r in novos.to_dict("records"):
            iguais = antigos.get(str(r.get("chave_origem")))
            if not iguais:
                continue
            conhecidos += 1
            valor += all(abs(float(a["valor"]) - float(r["valor"])) > .005 for a in iguais)
            data += all(str(a["data"])[:10] != str(r["data"])[:10] for a in iguais)
        log(f"comparação por ID: {conhecidos} já conhecidos, {valor} com valor diferente, "
            f"{data} com data diferente")
    except Exception as erro:
        falha("comparação por ID", erro)
