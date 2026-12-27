"""Cliente Pluggy Passport (MCP + OAuth) para o Finanças da Família.

Segurança: nenhum token fica no código/repositório. Tokens vêm de
st.secrets (pluggy_refresh_token + pluggy_client_id) ou do fluxo de
autorização por código (device flow) feito pelo próprio Edriano no app.
O token que o Muse usa fica no cofre do Muse e NÃO é exportável;
por isso o app faz a sua própria autorização no Pluggy Passport.
"""
import base64, hashlib, json, re, secrets, time, urllib.error, urllib.parse, urllib.request

import diagnostico as diag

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


def buscar_tudo(access_token, de, ate, max_paginas=30, progresso=None):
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
    # Busca mês a mês, paginando até acabar cada mês: uma busca única do
    # ano inteiro parava nas transações mais recentes (limite de páginas)
    # e os meses antigos (jan–jun) nunca chegavam.
    from datetime import date as _date, timedelta as _td
    de_d = _date.fromisoformat(str(de)[:10]); ate_d = _date.fromisoformat(str(ate)[:10])
    janelas, cursor_mes = [], de_d
    while cursor_mes <= ate_d:
        fim_mes = (cursor_mes.replace(day=28) + _td(days=4)).replace(day=1) - _td(days=1)
        janelas.append((cursor_mes, min(fim_mes, ate_d)))
        cursor_mes = fim_mes + _td(days=1)
    transacoes, vistos = [], set()
    for idx, (ini_j, fim_j) in enumerate(janelas):
        progresso(0.20 + 0.65 * (idx / max(len(janelas), 1)),
                  f"Buscando lançamentos {ini_j:%m/%Y} ({idx + 1}/{len(janelas)})…")
        cursor = None
        for _pagina in range(max_paginas):
            args = {"from": ini_j.isoformat(), "to": fim_j.isoformat(), "pageSize": 100}
            if cursor:
                args["cursor"] = cursor
            r = mcp.ferramenta("search_transactions", args)
            for tx in r.get("transactions") or []:
                chave = tx.get("id") or id(tx)
                if chave not in vistos:
                    vistos.add(chave); transacoes.append(tx)
            cursor = r.get("nextCursor")
            if not cursor:
                break
        if cursor:
            diag.log(f"ATENÇÃO: {ini_j:%m/%Y} truncado no limite de páginas")
    diag.resumo_pluggy(saldos, transacoes)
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
        diag.log(f"investimentos: {len(lista)} posições")
    except PluggyErro as erro:
        diag.falha("investimentos (o app grava zero)", erro)
    progresso(0.95, "Consultando faturas do cartão…")
    historico = historico_faturas(mcp, transacoes, contas_por_id)
    return {"contas": saldos, "contas_por_id": contas_por_id,
            "transacoes": transacoes, "investimentos": investimentos,
            "investimentos_itens": itens_inv,
            "faturas_banco": {mes: item["valor"] for mes, item in historico.items()
                              if item["fonte"].startswith("Fatura do banco")},
            "faturas_historico": historico,
            "buscado_em": time.time()}


def historico_faturas(mcp, transacoes=None, contas_por_id=None):
    """Histórico mensal das faturas Itaú: bills[] + pagamento registrado.

    O Pluggy Passport não tem ferramenta de listar bills; o caminho é
    ``get_credit_cards``, que traz ``bills[]`` (vencimento + totalAmount)
    dos meses recentes. Os meses sem bill vêm do pagamento registrado
    da fatura nas transações da conta corrente.
    """
    from faturas_historico import (faturas_dos_cartoes_pluggy, mesclar_historico,
                                   pagamentos_das_transacoes_pluggy)
    cartoes = []
    try:
        cartoes = mcp.ferramenta("get_credit_cards").get("creditCards") or []
    except (PluggyErro, AttributeError) as erro:
        diag.falha("cartões/faturas", erro)  # sem cartões, o app segue com o cálculo local
    # Pagamentos de fatura do ano todo (e do anterior), direto nas contas
    # correntes: independe do período escolhido na sincronização, então
    # jan–jun aparecem mesmo sincronizando só os últimos meses.
    pagamentos_extra = []
    try:
        from datetime import date as _date
        hoje = _date.today()
        inicio = _date(hoje.year - 1, 1, 1)
        for conta_id, conta in (contas_por_id or {}).items():
            if str((conta or {}).get("type") or "").upper() == "CREDIT":
                continue
            # O Pluggy aceita no máximo 366 dias por consulta: um ano por vez.
            janelas = [(inicio, _date(hoje.year - 1, 12, 31)), (_date(hoje.year, 1, 1), hoje)]
            for ini_j, fim_j in janelas:
              cursor = None
              for _pagina in range(40):
                args = {"accountId": conta_id, "from": ini_j.isoformat(),
                        "to": fim_j.isoformat(), "pageSize": 100}
                if cursor:
                    args["cursor"] = cursor
                r = mcp.ferramenta("search_transactions", args)
                pagamentos_extra += r.get("transactions") or []
                cursor = r.get("nextCursor")
                if not cursor:
                    break
    except (PluggyErro, AttributeError) as erro:
        diag.falha("pagamentos de fatura", erro)
    historico = mesclar_historico(
        faturas_dos_cartoes_pluggy(cartoes),
        pagamentos_das_transacoes_pluggy(
            list(transacoes or []) + pagamentos_extra, contas_por_id),
    )
    # Fatura aberta do mês atual: saldo do cartão já líquido de
    # antecipações/pagamentos, no próximo vencimento após a última bill.
    for cartao in cartoes:
        if "ita" not in str(cartao.get("institution") or cartao.get("name") or "").lower():
            continue
        saldo = float(cartao.get("balance") or 0)
        vencimentos = sorted(str(b.get("dueDate") or "")[:10]
                             for b in cartao.get("bills") or [] if b.get("dueDate"))
        if saldo > 0 and vencimentos:
            from datetime import date as _date
            ultimo = _date.fromisoformat(vencimentos[-1])
            prox = _date(ultimo.year + (ultimo.month == 12), ultimo.month % 12 + 1,
                         min(ultimo.day, 28))
            mes = prox.strftime("%Y-%m")
            if mes not in historico:
                historico[mes] = {"mes": mes, "valor": round(saldo, 2),
                                  "vencimento": prox.isoformat(),
                                  "fonte": "Fatura aberta (Pluggy, já com antecipados/pagos)"}
        break
    return dict(sorted(historico.items()))


def totais_de_fatura(mcp, contas=None, transacoes=None, contas_por_id=None):
    """Total oficial das faturas fechadas do Itaú, por mês de vencimento."""
    return {mes: item["valor"] for mes, item in
            historico_faturas(mcp, transacoes, contas_por_id).items()
            if item["fonte"].startswith("Fatura do banco")}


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
            "faturas_historico": dados.get("faturas_historico") or {},
            "cartao_itau": {"fatura_aberta": fatura, "limite": limite},
            "contas": contas, "investimentos_itens": dados.get("investimentos_itens") or []}
