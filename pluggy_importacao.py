"""Converte transações do Pluggy Passport para o schema de importação do app.

A saída alimenta o mesmo fluxo de conciliação de CSV/OFX/PDF:
padronizar_importacao -> aplicar_regras_classificacao -> planejar_importacao.
Transferências entre contas, aplicações/resgates e saques entram marcados
como "Transferências" (fora do resultado operacional); pagamento de fatura
na conta corrente entra como "Pagamento de fatura"; o crédito de pagamento
no cartão é ignorado (não duplica a saída da conta).
"""
import hashlib
import re

import pandas as pd

_TRANSFER = ("transfer", "same person", "investment", "aplicação", "aplicacao",
             "resgate", "withdrawal", "saque", "cash withdrawal")
_PAG_FATURA = ("credit card payment", "pagamento de fatura", "pagamento fatura",
               "fatura paga", "pagto fatura")


def _hash(conta, tx_id):
    return hashlib.sha256(f"pluggy|{conta}|{tx_id}".encode()).hexdigest()[:16]


def _parcela(tx, descricao):
    for chave_n, chave_q in (("installmentNumber", "totalInstallments"),
                             ("installmentsNumber", "installmentsTotal")):
        try:
            n, q = int(tx.get(chave_n) or 0), int(tx.get(chave_q) or 0)
        except (TypeError, ValueError):
            n = q = 0
        if n and q:
            return str(n), str(q)
    m = re.search(r"(?:\(|\s)(\d{1,2})/(\d{1,2})\)?$", descricao)
    return (str(int(m.group(1))), str(int(m.group(2)))) if m else ("", "")


def _conta(tx, contas_por_id, cartao_itau):
    info = contas_por_id.get(tx.get("accountId"), {}) or {}
    inst = str(info.get("institution") or "").lower()
    if str(info.get("type") or "").upper() == "CREDIT":
        return ("Ourocard BB" if "brasil" in inst else cartao_itau or "Master Itaú"), True
    if "brasil" in inst:
        return "Conta Banco do Brasil", False
    return "Conta Itaú", False


def converter_transacoes(transacoes, contas_por_id, cartao_itau="",
                         titular="Família / Casa"):
    registros = []
    for tx in transacoes or []:
        data = str(tx.get("date") or tx.get("datetime") or "")[:10]
        if len(data) != 10:
            continue
        descricao = re.sub(r"\s+", " ", str(tx.get("description") or "Lançamento Pluggy")).strip()
        valor = abs(float(tx.get("amount") or 0))
        if not valor:
            continue
        conta, eh_cartao = _conta(tx, contas_por_id, cartao_itau)
        tipo_tx = str(tx.get("type") or "").upper()
        merchant = tx.get("merchant") or {}
        if not isinstance(merchant, dict):
            merchant = {}
        merchant_nome = " ".join(
            str(merchant.get(k) or "").strip()
            for k in ("name", "businessName", "business_name", "nameRaw")
            if str(merchant.get(k) or "").strip()
        )
        categoria_origem = " ".join(
            str(v).strip() for v in (tx.get("category"), merchant_nome) if str(v or "").strip()
        )
        texto = f"{descricao} {categoria_origem}".lower()
        categoria, subcategoria, manual = "A Classificar", "Geral", ""
        if eh_cartao:
            if tipo_tx == "CREDIT" or float(tx.get("amount") or 0) < 0:
                if "antecipa" in texto:  # desconto de antecipação é receita
                    tipo = "Receita"
                else:  # pagamento da fatura já sai da conta corrente
                    continue
            else:
                tipo = "Despesa"
        else:
            tipo = "Receita" if tipo_tx == "CREDIT" or float(tx.get("amount") or 0) > 0 else "Despesa"
            if tipo == "Despesa" and any(p in texto for p in _PAG_FATURA):
                categoria, manual = "Pagamento de fatura", "Sim"
            elif any(p in texto for p in _TRANSFER):
                categoria, subcategoria, manual = (
                    "Transferências", "Transferência entre contas", "Sim")
        n_parc, q_parc = _parcela(tx, descricao) if eh_cartao else ("", "")
        if q_parc and f"({n_parc}/{q_parc})" not in descricao:
            descricao = f"{descricao} ({n_parc}/{q_parc})"
        tx_id = str(tx.get("id") or _hash(conta, f"{data}|{descricao}|{valor}"))
        registros.append({
            "id_transacao": _hash(conta, tx_id),
            "data": data, "mes_ref": data[:7], "conta": conta, "titular": titular,
            "categoria_pluggy": categoria_origem,
            "descricao": descricao, "valor": round(valor, 2), "tipo": tipo,
            "categoria": categoria, "subcategoria": subcategoria,
            "arquivo_origem": "Pluggy (BB/Itaú)", "origem_importacao": "Pluggy",
            "chave_origem": tx_id, "conta_origem": conta,
            # conta_bancaria_id fica vazio: o UUID do Pluggy não casa com a
            # identidade agência:conta do OFX e bloquearia a conciliação.
            "conta_bancaria_id": "",
            "parcela_atual": n_parc, "parcelas_total": q_parc,
            "status_conciliacao": "", "classificacao_manual": manual,
        })
    return pd.DataFrame(registros)
