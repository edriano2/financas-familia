"""Cliente Pluggy Passport (MCP + OAuth) para o Finanças da Família.

Segurança: nenhum token fica no código/repositório. Tokens vêm de
st.secrets (pluggy_refresh_token + pluggy_client_id) ou do fluxo de
autorização por código (device flow) feito pelo próprio Edriano no app.
O token que o Muse usa fica no cofre do Muse e NÃO é exportável;
por isso o app faz a sua própria autorização no Pluggy Passport.
"""
import base64, hashlib, json, re, secrets, time, urllib.error, urllib.parse, urllib.request

MCP = "https://mcp.passport.pluggy.ai/mcp"
AUTH = "https://auth.passport.pluggy.ai"
RESOURCE = "https://mcp.passport.pluggy.ai/mcp"
ESCOPOS = "openid profile email offline_access"


class PluggyErro(RuntimeError):
    pass


def _post(url, dados, form=False, token=None, timeout=45):
    if form:
        corpo = urllib.parse.urlencode(dados).encode()
        tipo = "application/x-www-form-urlencoded"
    else:
        corpo = json.dumps(dados).encode()
        tipo = "application/json"
    cab = {"Content-Type": tipo, "Accept": "application/json, text/event-stream"}
    if token:
        cab["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=corpo, headers=cab, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            bruto = r.read().decode("utf-8", "ignore")
            return r.status, dict(r.headers), bruto
    except urllib.error.HTTPError as e:
        bruto = e.read().decode("utf-8", "ignore") if e.fp else ""
        return e.code, dict(e.headers or {}), bruto
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise PluggyErro(f"Sem conexão com o Pluggy ({e}).") from None


def _json(bruto):
    try:
        return json.loads(bruto)
    except Exception:
        return {}


# --------------------------------------------------------------- OAuth
# Causa do erro de 25/12/2026 (testado nos endpoints públicos): o registro
# dinâmico recusa payload sem redirect_uris/response_types (HTTP 400
# invalid_client_metadata) e o device flow responde "Device authorization
# is not enabled for this application". O caminho que funciona é
# authorization_code + PKCE, com retorno para a URL do próprio app.
def registrar_cliente(redirect_uri):
    """Registra cliente público (sem segredo) para authorization_code+PKCE."""
    status, _, bruto = _post(f"{AUTH}/oauth2/register", {
        "client_name": "Finanças da Família",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "redirect_uris": [redirect_uri],
        "scope": ESCOPOS,
        "token_endpoint_auth_method": "none",
    })
    dados = _json(bruto)
    if status not in (200, 201) or not dados.get("client_id"):
        detalhe = dados.get("error_description") or dados.get("error") or f"HTTP {status}"
        raise PluggyErro(f"O Pluggy não aceitou registrar o app ({detalhe}). "
                         "Confira se o endereço do app está certo e tente de novo.")
    return dados["client_id"]


def novo_pkce():
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


def url_autorizacao(client_id, redirect_uri, challenge, state):
    params = {"response_type": "code", "client_id": client_id,
              "redirect_uri": redirect_uri, "scope": ESCOPOS, "state": state,
              "code_challenge": challenge, "code_challenge_method": "S256",
              "resource": RESOURCE}
    return f"{AUTH}/oauth2/authorize?" + urllib.parse.urlencode(params)


def trocar_codigo(client_id, code, redirect_uri, verifier):
    status, _, bruto = _post(f"{AUTH}/oauth2/token", {
        "grant_type": "authorization_code", "code": code,
        "client_id": client_id, "redirect_uri": redirect_uri,
        "code_verifier": verifier, "resource": RESOURCE}, form=True)
    dados = _json(bruto)
    if status != 200 or not dados.get("access_token"):
        detalhe = dados.get("error_description") or dados.get("error") or f"HTTP {status}"
        raise PluggyErro(f"Não consegui concluir a autorização ({detalhe}). "
                         "Gere o link de novo na tela Importar.")
    return dados


def renovar_token(client_id, refresh_token):
    status, _, bruto = _post(f"{AUTH}/oauth2/token", {
        "grant_type": "refresh_token", "refresh_token": refresh_token,
        "client_id": client_id, "resource": RESOURCE}, form=True)
    dados = _json(bruto)
    if status != 200 or not dados.get("access_token"):
        detalhe = dados.get("error_description") or dados.get("error") or f"HTTP {status}"
        codigo = dados.get("error") or ""
        if codigo == "invalid_client":
            raise PluggyErro(f"Pluggy recusou o cliente dos Secrets ({detalhe}). "
                             "O pluggy_client_id pode estar errado ou de um registro antigo: "
                             "reconecte na tela Importar e cole as duas linhas novas nos Secrets.")
        if codigo == "invalid_grant":
            raise PluggyErro(f"Refresh token recusado ({detalhe}). Ele pode ter rotacionado "
                             "ou expirado: reconecte na tela Importar e atualize os Secrets.")
        raise PluggyErro(f"Não consegui renovar a autorização do Pluggy ({detalhe}). "
                         "Reconecte na tela Importar e atualize os Secrets.")
    return dados  # access_token, refresh_token (pode rotacionar), expires_in


# --------------------------------------------------------------- MCP
class Mcp:
    def __init__(self, access_token):
        self.token = access_token
        self.session = None
        self.seq = 0
        self.protocolo = "2025-11-25"

    def _chamar(self, metodo, params, notificacao=False):
        self.seq += 1
        corpo = {"jsonrpc": "2.0", "method": metodo, "params": params}
        if not notificacao:
            corpo["id"] = self.seq
        cab = {"MCP-Protocol-Version": self.protocolo}
        if self.session:
            cab["Mcp-Session-Id"] = self.session
        # _post não aceita cab extras; monta direto
        req = urllib.request.Request(MCP, data=json.dumps(corpo).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Accept": "application/json, text/event-stream",
                                              "Authorization": f"Bearer {self.token}", **cab})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.headers.get("Mcp-Session-Id"):
                    self.session = r.headers["Mcp-Session-Id"]
                bruto = r.read().decode("utf-8", "ignore")
                if notificacao:
                    return None
                return self._resultado(bruto, self.seq)
        except urllib.error.HTTPError as e:
            corpo = ""
            try:
                corpo = e.read().decode("utf-8", "ignore")[:200]
            except Exception:
                pass
            if e.code in (401, 403):
                raise PluggyErro(f"Pluggy recusou o acesso (HTTP {e.code}: {corpo or 'token vencido ou sem aprovação'}). "
                                 "Reconecte na tela Importar.") from None
            raise PluggyErro(f"Pluggy respondeu HTTP {e.code}: {corpo}") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise PluggyErro("Sem conexão com o Pluggy.") from None

    @staticmethod
    def _resultado(bruto, req_id):
        mensagens = []
        for linha in bruto.splitlines():
            if linha.startswith("data:"):
                mensagens.append(linha[5:].strip())
        if not mensagens:
            mensagens = [bruto]
        for m in mensagens:
            try:
                msg = json.loads(m)
            except Exception:
                continue
            if msg.get("id") != req_id:
                continue
            if "error" in msg:
                erro = msg["error"]
                detalhe = erro.get("message") if isinstance(erro, dict) else str(erro)
                raise PluggyErro(f"Pluggy retornou erro na consulta: {detalhe}")
            return msg.get("result") or {}
        raise PluggyErro("Resposta do Pluggy não reconhecida.")

    def conectar(self):
        r = self._chamar("initialize", {"protocolVersion": self.protocolo, "capabilities": {},
                                        "clientInfo": {"name": "financas-familia", "version": "3"}})
        if r.get("protocolVersion"):
            self.protocolo = r["protocolVersion"]
        self._chamar("notifications/initialized", {}, notificacao=True)

    def ferramenta(self, nome, argumentos=None):
        r = self._chamar("tools/call", {"name": nome, "arguments": argumentos or {}})
        if r.get("isError"):
            raise PluggyErro(self._detalhe_erro(nome, r))
        for parte in r.get("content") or []:
            if parte.get("type") == "text":
                try:
                    return json.loads(parte["text"])
                except Exception:
                    return {"texto": parte["text"]}
        return r

    @staticmethod
    def _detalhe_erro(nome, r):
        """Detalha erro MCP: texto, structuredContent e _meta do Pluggy."""
        textos = [p.get("text", "") for p in (r.get("content") or [])
                  if isinstance(p, dict) and p.get("type") == "text" and p.get("text")]
        bruto = " ".join(textos).strip()
        dados = {}
        for t in textos:
            try:
                d = json.loads(t)
                if isinstance(d, dict) and d.get("error"):
                    dados = d; break
            except Exception:
                pass
        if not dados and isinstance(r.get("structuredContent"), dict):
            dados = r["structuredContent"]
        meta = r.get("_meta") or {}
        codigo = dados.get("error") or meta.get("pluggy/error_code") or ""
        msg = dados.get("message") or bruto
        if codigo == "approval_required":
            par = ""
            m = re.search(r"pairing ID[^:]*:\s*([A-Za-z0-9]+)", msg or "")
            if m:
                par = f" Código de pareamento: {m.group(1)}."
            return (f"Pluggy pede aprovação deste app ({nome}).{par} "
                    "Abra https://passport.pluggy.ai/acessos , aprove o acesso do "
                    "Finanças da Família e toque em Atualizar agora de novo.")
        if codigo == "account_not_verified":
            return (f"Pluggy: conta ainda não verificada ({nome}). Conclua a verificação em "
                    "https://passport.pluggy.ai e tente de novo.")
        detalhe = msg or json.dumps(r, ensure_ascii=False)[:300]
        return f"Pluggy: erro em {nome}" + (f" [{codigo}]" if codigo else "") + f": {detalhe[:400]}"


# --------------------------------------------------------------- classificação
TRANSFERENCIA = ("transfer", "same person", "credit card payment", "investment",
                 "cash", "withdrawal", "saque", "pagamento de fatura", "aplicação",
                 "resgate", "transferência")
CATEGORIAS = [
    (("groceries", "supermarket", "mercado", "mazeto", "joaquim", "açougue", "acougue",
      "daniel lopes", "padaria", "sal da terra", "saldaterra"), "Alimentação (incl. restaurantes)"),
    (("eating out", "restaurant", "restaurante", "borelli", "patricia galegos", "lanche",
      "sorvete"), "Alimentação (incl. restaurantes)"),
    (("gas station", "fuel", "posto", "tigrão", "tigrao"), "Combustível"),
    (("pharmacy", "farmácia", "farmacia", "drogal", "drogaria", "saúde", "saude",
      "andré bazuco", "andre bazuco", "óculos", "oculos"), "Saúde e farmácia"),
    (("clothing", "malwee", "donna", "maria elisa", "mercado livre", "mercadolivre",
      "shopee", "presente"), "Vestuário e presentes"),
    (("telecom", "vivo", "internet", "phone"), "Internet e telefone"),
    (("electricity", "energia"), "Energia"),
    (("water", "água", "agua"), "Água"),
    (("education", "escola", "school"), "Escola"),
    (("home", "casa", "sonho store", "colchão", "colchao"), "Casa e manutenção"),
    (("salary", "salário", "salario"), "Salário"),
    (("pension", "inss", "aposentadoria"), "INSS"),
]


def classificar(tx, conta):
    desc = (tx.get("description") or "").strip()
    cat_pluggy = (tx.get("category") or "").lower()
    texto = f"{desc} {cat_pluggy}".lower()
    valor = float(tx.get("amount") or 0)
    # Cartão: compra é despesa (valor vem positivo); crédito no cartão é
    # pagamento/desconto de fatura -> transferência (fora dos totais).
    if conta == "Cartão Itaú":
        if tx.get("type") == "CREDIT" or valor < 0:
            if "desc antecipa" in texto:
                return abs(valor), "receita", "Outras receitas"
            return abs(valor), "transferencia", "Pagamento de fatura"
        valor = -abs(valor)
    if any(p in texto for p in TRANSFERENCIA):
        return valor, "transferencia", "Transferência entre contas"
    for chaves, categoria in CATEGORIAS:
        if any(k in texto for k in chaves):
            tipo = "receita" if valor > 0 else "despesa"
            return valor, tipo, categoria
    if valor > 0:
        return valor, "receita", "Outras receitas"
    return valor, "despesa", "A classificar"


def conta_da_tx(tx, contas_por_id):
    info = contas_por_id.get(tx.get("accountId"), {})
    inst = (info.get("institution") or "").lower()
    if info.get("type") == "CREDIT":
        return "Cartão Itaú"
    if "brasil" in inst:
        return "BB"
    return "Itaú"


def _listar_ferramentas(mcp):
    """Lê o catálogo MCP para não presumir parâmetros de uma ferramenta."""
    resposta = mcp._chamar("tools/list", {})
    return resposta.get("tools") or []


def _ferramenta_transacoes(ferramentas):
    candidatas = []
    for ferramenta in ferramentas:
        nome = str(ferramenta.get("name") or "")
        desc = str(ferramenta.get("description") or "")
        texto = f"{nome} {desc}".casefold()
        if "transaction" in texto and any(p in texto for p in ("search", "list", "fetch", "get")):
            candidatas.append(ferramenta)
    # Prefere uma ferramenta de pesquisa/listagem explícita.
    candidatas.sort(key=lambda f: (
        0 if "search" in str(f.get("name", "")).casefold() else 1,
        0 if "transaction" in str(f.get("name", "")).casefold() else 1,
    ))
    if not candidatas:
        raise PluggyErro("O Passport não disponibilizou uma ferramenta de consulta de transações. "
                         "Verifique a aprovação do app e as ferramentas habilitadas.")
    return candidatas[0]


def _argumentos_transacoes(schema, account_id, de, ate, cursor=None):
    props = (schema or {}).get("properties") or {}
    args = {}
    aliases = {
        "accountId": account_id, "account_id": account_id,
        "dateFrom": str(de), "dateTo": str(ate),
        "from": str(de), "to": str(ate),
        "startDate": str(de), "endDate": str(ate),
        "pageSize": 100, "limit": 100, "page_size": 100,
    }
    for nome, valor in aliases.items():
        if nome in props:
            args[nome] = valor
    if cursor:
        for nome in ("cursor", "after", "next", "pageToken", "page_token"):
            if nome in props:
                args[nome] = cursor
                break
    obrigatorios = (schema or {}).get("required") or []
    faltantes = [n for n in obrigatorios if n not in args]
    if faltantes:
        raise PluggyErro("A ferramenta de transações exige parâmetros não reconhecidos: "
                         + ", ".join(faltantes) + ". Atualize o conector Passport.")
    return args


def _extrair_lista_transacoes(resposta):
    if isinstance(resposta, list):
        return resposta, None
    if not isinstance(resposta, dict):
        return [], None
    for chave in ("transactions", "results", "data", "items"):
        valor = resposta.get(chave)
        if isinstance(valor, list):
            return valor, (resposta.get("nextCursor") or resposta.get("next")
                           or resposta.get("nextPageToken") or resposta.get("cursor"))
    # Alguns servidores MCP encapsulam a resposta em "result".
    interno = resposta.get("result")
    if isinstance(interno, dict):
        return _extrair_lista_transacoes(interno)
    return [], None


def buscar_tudo(access_token, de, ate, max_paginas=100, progresso=None):
    """Busca saldos e transações; progresso recebe (fração, etapa)."""
    progresso = progresso or (lambda fracao, etapa: None)
    progresso(0.02, "Conectando ao Pluggy…")
    mcp = Mcp(access_token)
    mcp.conectar()
    saldos = mcp.ferramenta("get_balances").get("accounts") or []
    progresso(0.10, f"Contas localizadas: {len(saldos)}. Preparando consulta…")
    contas_por_id = {a.get("id"): a for a in saldos if a.get("id")}
    ferramentas = _listar_ferramentas(mcp)
    ferramenta = _ferramenta_transacoes(ferramentas)
    nome_ferramenta = ferramenta["name"]
    schema = ferramenta.get("inputSchema") or {}
    propriedades = schema.get("properties") or {}
    if not any(k in propriedades for k in ("accountId", "account_id")):
        raise PluggyErro(
            f"A ferramenta {nome_ferramenta} não declara filtro por conta no schema MCP. "
            "A consulta foi interrompida para evitar importar transações incompletas ou duplicadas."
        )
    transacoes, ids_vistos = [], set()
    erros_contas = []

    total_contas = max(len(contas_por_id), 1)
    for indice_conta, conta_id in enumerate(contas_por_id, start=1):
        cursor = None
        pagina = 0
        concluida = False
        while pagina < max_paginas:
            fracao_base = 0.12 + 0.72 * ((indice_conta - 1) / total_contas)
            progresso(min(0.84, fracao_base), f"Consultando conta {indice_conta}/{total_contas} — página {pagina + 1}…")
            args = _argumentos_transacoes(schema, conta_id, de, ate, cursor)
            resposta = mcp.ferramenta(nome_ferramenta, args)
            lote, proximo = _extrair_lista_transacoes(resposta)
            for tx in lote:
                if not isinstance(tx, dict):
                    continue
                # Não deduplica por data/valor/descrição: usa apenas o ID do provedor.
                tx_id = str(tx.get("id") or "")
                if tx_id:
                    chave = (str(tx.get("accountId") or conta_id), tx_id)
                    if chave in ids_vistos:
                        continue
                    ids_vistos.add(chave)
                tx.setdefault("accountId", conta_id)
                transacoes.append(tx)
            pagina += 1
            progresso(min(0.84, fracao_base + 0.72 / total_contas * min(pagina / 10, 0.9)),
                      f"Conta {indice_conta}/{total_contas}: {len(transacoes)} lançamentos recebidos — página {pagina}.")
            if not proximo:
                concluida = True
                break
            cursor = proximo
        if not concluida and pagina >= max_paginas:
            erros_contas.append(str(conta_id) + " (limite de páginas atingido)")

    if erros_contas:
        raise PluggyErro("A consulta de transações ficou incompleta nas contas: "
                         + ", ".join(erros_contas) +
                         ". Nenhum resultado parcial foi apresentado como sincronização completa.")

    progresso(0.88, "Consultando investimentos…")
    investimentos = 0.0
    try:
        inv = mcp.ferramenta("get_investments")
        lista = inv.get("investments") or inv.get("positions") or []
        investimentos = round(sum(float(i.get("balance") or i.get("amount") or 0)
                                  for i in lista), 2)
    except PluggyErro:
        pass
    progresso(0.96, f"Consulta concluída: {len(transacoes)} lançamentos recebidos. Preparando gravação…")
    return {"contas": saldos, "contas_por_id": contas_por_id,
            "transacoes": transacoes, "investimentos": investimentos,
            "buscado_em": time.time()}


def resumir_saldos(dados):
    itau = bb = fatura = limite = 0.0
    for a in dados["contas"]:
        inst = (a.get("institution") or "").lower()
        saldo = float(a.get("balance") or 0)
        if a.get("type") == "CREDIT" and "ita" in inst:
            fatura, limite = saldo, float(a.get("creditLimit") or limite)
        elif a.get("subtype") == "CHECKING_ACCOUNT":
            if "brasil" in inst:
                bb = saldo
            elif "ita" in inst:
                itau = saldo
    return {"itau_corrente": itau, "bb_corrente": bb, "fatura_aberta": fatura,
            "limite": limite, "investimentos": dados.get("investimentos") or 0.0}
