"""Histórico mensal das faturas do cartão (vencimento, valor e fonte).

Mesma rotina conferida na conversa com o Edriano: os meses recentes vêm de
``get_credit_cards`` -> ``bills[]`` (vencimento + ``totalAmount``) do Pluggy
Passport; os meses sem bill vêm do pagamento registrado da fatura na conta
corrente. Sem Pluggy, o app cai para os dados locais já gravados (total
informado na tela, fatura conciliada por PDF e pagamento vinculado).
"""
import re
import unicodedata

_MES_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# Descrições/categorias do débito que paga a fatura na conta corrente.
_PADROES_PAGAMENTO = (
    "fatura paga", "pagamento de fatura", "pagamento fatura",
    "credit card payment", "fatura person", "pers black",
    "pagamento cartao", "pagamento cartão",
)


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def _valor(bruto):
    try:
        valor = abs(float(bruto))
    except (TypeError, ValueError):
        return None
    return round(valor, 2) if valor > 0 else None


def _item(mes, valor, vencimento, fonte):
    return {"mes": mes, "valor": valor, "vencimento": vencimento or "", "fonte": fonte}


def faturas_dos_cartoes_pluggy(cartoes):
    """bills[] de get_credit_cards -> {mes_vencimento: item} (só Itaú)."""
    historico = {}
    for cartao in cartoes or []:
        if not isinstance(cartao, dict):
            continue
        instituicao = _normalizar(cartao.get("institution") or cartao.get("name"))
        if "ita" not in instituicao:
            continue
        for bill in cartao.get("bills") or []:
            if not isinstance(bill, dict):
                continue
            vencimento = str(bill.get("dueDate") or "")[:10]
            mes = vencimento[:7]
            valor = _valor(bill.get("totalAmount"))
            if _MES_RE.match(mes) and valor is not None:
                historico[mes] = _item(mes, valor, vencimento, "Fatura do banco (Pluggy)")
    return historico


def pagamentos_das_transacoes_pluggy(transacoes, contas_por_id=None):
    """Pagamento registrado da fatura na conta -> {mes: item}.

    Só débitos fora do cartão, com descrição/categoria de pagamento de
    fatura, até o dia 20 do mês (vencimento ~dia 11). Isso deixa fora
    antecipações extras de parcelas, que não são o valor da fatura.
    Havendo mais de um no mês, vale o mais perto do dia 11.
    """
    contas_por_id = contas_por_id or {}
    candidatos = {}
    for tx in transacoes or []:
        if not isinstance(tx, dict):
            continue
        conta = contas_por_id.get(tx.get("accountId")) or {}
        if str(conta.get("type") or "").upper() == "CREDIT":
            continue
        texto = _normalizar(f"{tx.get('description') or ''} {tx.get('category') or ''}")
        if not any(p in texto for p in _PADROES_PAGAMENTO):
            continue
        data = str(tx.get("date") or "")[:10]
        mes = data[:7]
        valor = _valor(tx.get("amount"))
        if not _MES_RE.match(mes) or valor is None:
            continue
        try:
            dia = int(data[8:10])
        except ValueError:
            continue
        if dia > 20:
            continue
        candidatos.setdefault(mes, []).append((abs(dia - 11), -valor, data, valor))
    historico = {}
    for mes, lista in candidatos.items():
        _, _, data, valor = sorted(lista)[0]
        historico[mes] = _item(mes, valor, data, "Pagamento registrado (Pluggy)")
    return historico


def mesclar_historico(*fontes):
    """Junta fontes {mes: item}; a primeira fonte vence em cada mês."""
    historico = {}
    for fonte in fontes:
        for mes, item in (fonte or {}).items():
            if _MES_RE.match(str(mes)) and mes not in historico and item:
                valor = _valor(item.get("valor") if isinstance(item, dict) else item)
                if valor is not None:
                    historico[mes] = _item(
                        mes, valor,
                        item.get("vencimento", "") if isinstance(item, dict) else "",
                        item.get("fonte", "") if isinstance(item, dict) else "")
    return dict(sorted(historico.items()))


def _de_mapa_valores(mapa, fonte):
    return {mes: _item(mes, _valor(valor), "", fonte)
            for mes, valor in (mapa or {}).items() if _valor(valor) is not None}


def historico_local(lancamentos=None, oficiais=None, faturas_banco=None,
                    historico_salvo=None, faturas_conciliadas=None):
    """Fallback sem Pluggy: informado > banco salvo > conciliado > pagamento."""
    conciliadas = {}
    if faturas_conciliadas is not None and len(faturas_conciliadas):
        for _, r in faturas_conciliadas.iterrows():
            mes = str(r.get("mes_fatura") or "")
            valor = _valor(r.get("total_fatura"))
            if _MES_RE.match(mes) and valor is not None:
                conciliadas[mes] = _item(mes, valor, str(r.get("vencimento") or "")[:10],
                                         "Fatura conciliada (PDF)")
    pagamentos = {}
    if lancamentos is not None and len(lancamentos):
        candidatos = {}
        for _, r in lancamentos.iterrows():
            if str(r.get("categoria") or "") != "Pagamento de fatura":
                continue
            if str(r.get("tipo") or "") not in ("", "Despesa"):
                continue
            data = str(r.get("data") or "")[:10]
            mes = str(r.get("mes_fatura") or "")
            if not _MES_RE.match(mes):
                mes = data[:7]
                try:
                    if int(data[8:10]) > 20:
                        continue
                except ValueError:
                    continue
            valor = _valor(r.get("valor"))
            if _MES_RE.match(mes) and valor is not None:
                try:
                    distancia = abs(int(data[8:10]) - 11)
                except ValueError:
                    distancia = 99
                candidatos.setdefault(mes, []).append((distancia, -valor, data, valor))
        for mes, lista in candidatos.items():
            _, _, data, valor = sorted(lista)[0]
            pagamentos[mes] = _item(mes, valor, data, "Pagamento registrado")
    return mesclar_historico(
        _de_mapa_valores(oficiais, "Total informado na tela"),
        _de_mapa_valores(faturas_banco, "Fatura do banco (Pluggy)"),
        historico_salvo or {},
        conciliadas,
        pagamentos,
    )


def resumo_do_ano(historico, ano):
    """Linhas jan–dez do ano com valor, total e média dos meses presentes."""
    linhas = [historico[f"{ano:04d}-{m:02d}"] for m in range(1, 13)
              if f"{ano:04d}-{m:02d}" in (historico or {})]
    total = round(sum(i["valor"] for i in linhas), 2)
    media = round(total / len(linhas), 2) if linhas else 0.0
    return linhas, total, media
