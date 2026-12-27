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
                         "Gere o link de novo na tela Pluggy.")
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
                             "reconecte na tela Pluggy e cole as duas linhas novas nos Secrets.")
        if codigo == "invalid_grant":
            raise PluggyErro(f"Refresh token recusado ({detalhe}). Ele pode ter rotacionado "
                             "ou expirado: reconecte na tela Pluggy e atualize os Secrets.")
        raise PluggyErro(f"Não consegui renovar a autorização do Pluggy ({detalhe}). "
                         "Reconecte na tela Pluggy e atualize os Secrets.")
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
                                 "Reconecte na tela Pluggy.") from None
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


def buscar_tudo(access_token, de, ate, max_paginas=12, progresso=None):
    """Busca saldos, cartão, investimentos e transações do período.

    ``progresso`` é opcional e recebe (fração entre 0 e 1, etapa),
    permitindo que a interface acompanhe a consulta sem afetar clientes
    que chamam esta função sem callback.
    """
    progresso = progresso or (lambda fracao, etapa: None)
    progresso(0.05, "Conectando ao Pluggy…")
    mcp = Mcp(access_token)
    mcp.conectar()
    progresso(0.15, "Consultando saldos das contas…")
    saldos = mcp.ferramenta("get_balances").get("accounts") or []
    contas_por_id = {a.get("id"): a for a in saldos}
    transacoes, cursor = [], None
    for pagina in range(max_paginas):
        progresso(0.20 + 0.65 * (pagina / max_paginas),
                  f"Buscando lançamentos no banco ({pagina + 1}/{max_paginas})…")
        args = {"from": str(de), "to": str(ate), "pageSize": 100}
        if cursor:
            args["cursor"] = cursor
        r = mcp.ferramenta("search_transactions", args)
        transacoes += r.get("transactions") or []
        cursor = r.get("nextCursor")
        if not cursor:
            break
    progresso(0.90, "Consultando investimentos…")
    investimentos = 0.0
    itens_inv = []
    try:
        inv = mcp.ferramenta("get_investments")
        lista = inv.get("investments") or inv.get("positions") or []
        investimentos = round(sum(float(i.get("balance") or i.get("amount") or 0)
                                  for i in lista), 2)
        itens_inv = [{"nome": str(i.get("name") or i.get("type") or "Investimento"),
                      "valor": float(i.get("balance") or i.get("amount") or 0),
                      "tipo": str(i.get("type") or "")} for i in lista]
    except PluggyErro:
        pass
    progresso(0.95, "Finalizando consulta bancária…")
    return {"contas": saldos, "contas_por_id": contas_por_id,
            "transacoes": transacoes, "investimentos": investimentos,
            "investimentos_itens": itens_inv,
            "faturas_banco": totais_de_fatura(mcp, saldos),
            "buscado_em": time.time()}


def totais_de_fatura(mcp, contas):
    """Importa os valores oficiais das faturas de cartão disponibilizados pelo Pluggy.

    O mês é agrupado pela data de vencimento; os dados são usados como fonte
    prioritária no painel, sem estimar o valor a partir das compras quando o
    Pluggy já disponibilizou a fatura.
    """
    totais = {}
    try:
        ferramentas = mcp._chamar("tools/list", {}).get("tools") or []
        candidatas = [t for t in ferramentas
                      if any(x in t.get("name", "").lower()
                             for x in ("bill", "invoice", "statement"))]
        # Prioriza ferramentas de listagem/consulta de faturas.
        candidatas.sort(key=lambda t: (0 if any(x in t.get("name", "").lower()
                                                for x in ("list", "get", "search")) else 1,
                                       t.get("name", "")))
        if not candidatas:
            return totais
        for conta in contas:
            if conta.get("type") != "CREDIT":
                continue
            inst = (conta.get("institution") or "").lower()
            if "ita" not in inst:
                continue
            for ferramenta in candidatas:
                props = (ferramenta.get("inputSchema") or {}).get("properties") or {}
                campo_conta = next((c for c in props if "account" in c.lower()), None)
                args = {campo_conta: conta.get("id")} if campo_conta else {}
                try:
                    resposta = mcp.ferramenta(ferramenta["name"], args)
                except PluggyErro:
                    continue
                if not isinstance(resposta, dict):
                    continue
                lista = (resposta.get("bills") or resposta.get("invoices")
                         or resposta.get("results") or resposta.get("creditCardBills")
                         or resposta.get("items") or [])
                if isinstance(lista, dict):
                    lista = lista.get("items") or lista.get("results") or []
                if not isinstance(lista, list):
                    continue
                for fatura in lista:
                    if not isinstance(fatura, dict):
                        continue
                    data = (fatura.get("dueDate") or fatura.get("due_date")
                            or fatura.get("paymentDate") or fatura.get("payment_date")
                            or fatura.get("closingDate") or fatura.get("closing_date")
                            or fatura.get("referenceMonth") or fatura.get("reference_month"))
                    mes = str(data or "")[:7]
                    valor = next((fatura.get(k) for k in
                                  ("totalAmount", "total_amount", "total", "amount", "balance", "value")
                                  if fatura.get(k) is not None), None)
                    if len(mes) == 7 and mes[4:5] == "-" and valor is not None:
                        totais[mes] = round(float(valor), 2)
                if totais:
                    break
    except (PluggyErro, ValueError, TypeError, AttributeError):
        # Falha na API de faturas não deve interromper a importação de transações.
        return totais
    return totais


def resumir_saldos(dados):
    itau = bb = fatura = limite = 0.0
    contas = []
    for a in dados["contas"]:
        inst = (a.get("institution") or "").lower()
        saldo = float(a.get("balance") or 0)
        if a.get("type") == "CREDIT" and "ita" in inst:
            fatura, limite = saldo, float(a.get("creditLimit") or limite)
        elif a.get("subtype") == "CHECKING_ACCOUNT":
            banco = "Banco do Brasil" if "brasil" in inst else ("Itaú" if "ita" in inst else "")
            if banco:
                final = "".join(c for c in str(a.get("number") or "") if c.isdigit())[-4:]
                contas.append({"banco": banco, "final": final, "saldo": saldo})
            if banco == "Banco do Brasil":
                bb += saldo
            elif banco == "Itaú":
                itau += saldo
    return {"itau_corrente": itau, "bb_corrente": bb, "fatura_aberta": fatura,
            "limite": limite, "investimentos": dados.get("investimentos") or 0.0,
            "faturas_banco": dados.get("faturas_banco") or {},
            "contas": contas, "investimentos_itens": dados.get("investimentos_itens") or []}
