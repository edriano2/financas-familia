"""Histórico de faturas: bills do Pluggy + pagamento registrado + fallback."""
import pandas as pd

from faturas_historico import (faturas_dos_cartoes_pluggy, historico_local,
                               mesclar_historico, pagamentos_das_transacoes_pluggy,
                               resumo_do_ano)

CARTOES = [{
    "institution": "Itaú", "type": "CREDIT",
    "bills": [
        {"dueDate": "2026-12-11", "totalAmount": 14588.85},
        {"dueDate": "2026-11-11", "totalAmount": 8689.84},
        {"dueDate": "2026-07-11", "totalAmount": 8815.89},
    ],
}, {
    "institution": "Banco do Brasil", "type": "CREDIT",
    "bills": [{"dueDate": "2026-12-10", "totalAmount": 999.0}],
}]

CONTAS = {"cc": {"type": "BANK", "institution": "Itaú"},
          "card": {"type": "CREDIT", "institution": "Itaú"}}

TRANSACOES = [
    {"accountId": "cc", "date": "2026-01-12", "amount": -16726.98,
     "description": "FATURA PAGA PERSONNALITE", "category": "Credit card payment"},
    {"accountId": "cc", "date": "2026-03-11", "amount": -13146.59,
     "description": "FATURA PAGA PERSONNALITE", "category": "Credit card payment"},
    # antecipação extra de parcelas: fora da janela do vencimento
    {"accountId": "cc", "date": "2026-03-23", "amount": -9617.04,
     "description": "FATURA PAGA PERSONNALITE", "category": "Credit card payment"},
    # crédito no cartão não é pagamento registrado na conta
    {"accountId": "card", "date": "2026-02-11", "amount": -16424.86,
     "description": "Pagamento de fatura", "category": "Credit card payment"},
    {"accountId": "cc", "date": "2026-02-11", "amount": -16424.86,
     "description": "FATURA PAGA PERSONNALITE", "category": "Credit card payment"},
]


def test_bills_do_pluggy_so_itau():
    historico = faturas_dos_cartoes_pluggy(CARTOES)
    assert historico["2026-12"]["valor"] == 14588.85
    assert historico["2026-12"]["fonte"].startswith("Fatura do banco")
    assert "2026-12" in historico and len(historico) == 3


def test_pagamento_registrado_sem_antecipacao():
    historico = pagamentos_das_transacoes_pluggy(TRANSACOES, CONTAS)
    assert historico["2026-01"]["valor"] == 16726.98
    assert historico["2026-02"]["valor"] == 16424.86
    assert historico["2026-03"]["valor"] == 13146.59  # não os 9617.04 do dia 23


def test_mescla_bills_vencem_pagamento():
    historico = mesclar_historico(
        faturas_dos_cartoes_pluggy(CARTOES),
        pagamentos_das_transacoes_pluggy(TRANSACOES, CONTAS))
    linhas, total, media = resumo_do_ano(historico, 2026)
    assert [i["mes"] for i in linhas] == ["2026-01", "2026-02", "2026-03",
                                          "2026-07", "2026-11", "2026-12"]
    assert total == round(16726.98 + 16424.86 + 13146.59 + 8815.89
                           + 8689.84 + 14588.85, 2)
    assert media == round(total / 6, 2)


def test_fallback_local_prioridades():
    lancamentos = pd.DataFrame([
        {"categoria": "Pagamento de fatura", "tipo": "Despesa",
         "data": "2026-01-12", "mes_fatura": "2026-01", "valor": 16726.98},
        {"categoria": "Pagamento de fatura", "tipo": "Despesa",
         "data": "2026-02-11", "mes_fatura": "", "valor": 16424.86},
    ])
    historico = historico_local(
        lancamentos=lancamentos,
        oficiais={"2026-01": 17000.0},
        faturas_banco={"2026-12": 14588.85})
    assert historico["2026-01"]["valor"] == 17000.0
    assert historico["2026-01"]["fonte"] == "Total informado na tela"
    assert historico["2026-02"]["valor"] == 16424.86
    assert historico["2026-12"]["fonte"].startswith("Fatura do banco")


def test_pluggy_client_usa_get_credit_cards():
    import pluggy_client

    class McpFalso:
        def ferramenta(self, nome, argumentos=None):
            assert nome == "get_credit_cards"
            return {"creditCards": CARTOES}

    historico = pluggy_client.historico_faturas(McpFalso(), TRANSACOES, CONTAS)
    assert historico["2026-12"]["valor"] == 14588.85
    assert historico["2026-01"]["valor"] == 16726.98
    totais = pluggy_client.totais_de_fatura(McpFalso(), transacoes=TRANSACOES,
                                            contas_por_id=CONTAS)
    assert totais == {"2026-12": 14588.85, "2026-11": 8689.84, "2026-07": 8815.89}
