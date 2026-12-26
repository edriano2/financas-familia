"""Testes mock: conversão Pluggy + persistência SQLite (sem Google/rede)."""
import os
import tempfile

os.environ["FINANCAS_DB"] = os.path.join(tempfile.mkdtemp(), "teste.db")

import pandas as pd

import sqlite_services as db
from pluggy_importacao import converter_transacoes

CONTAS = {
    "c1": {"institution": "Itaú", "type": "BANK", "subtype": "CHECKING_ACCOUNT"},
    "c2": {"institution": "Banco do Brasil", "type": "BANK", "subtype": "CHECKING_ACCOUNT"},
    "k1": {"institution": "Itaú", "type": "CREDIT"},
}


def test_conversao():
    txs = [
        {"id": "t1", "accountId": "c1", "date": "2026-12-20", "amount": -100.0,
         "type": "DEBIT", "description": "SUPERMERCADO X", "category": "Groceries"},
        {"id": "t2", "accountId": "c1", "date": "2026-12-21", "amount": -500.0,
         "type": "DEBIT", "description": "TRANSFERENCIA PIX", "category": "Transfer - Same person"},
        {"id": "t3", "accountId": "c1", "date": "2026-12-11", "amount": -14588.85,
         "type": "DEBIT", "description": "PAGAMENTO FATURA", "category": "Credit card payment"},
        {"id": "t4", "accountId": "k1", "date": "2026-12-16", "amount": 96.93,
         "type": "DEBIT", "description": "MALWEE 01/10", "category": "Clothing"},
        {"id": "t5", "accountId": "k1", "date": "2026-12-11", "amount": -14588.85,
         "type": "CREDIT", "description": "PAGAMENTO DEBITO AUTOMATICO"},
        {"id": "t6", "accountId": "c2", "date": "2026-12-05", "amount": 1900.0,
         "type": "CREDIT", "description": "INSS", "category": "Pension"},
        {"id": "t7", "accountId": "c1", "date": "2026-12-22", "amount": -80.0,
         "type": "DEBIT", "description": "COMPRA 123",
         "merchant": {"name": "AUTO POSTO CENTRAL"}},
    ]
    df = converter_transacoes(txs, CONTAS, cartao_itau="Itaú Personalité")
    assert len(df) == 6  # crédito de pagamento no cartão não duplica
    por_id = {r["chave_origem"]: r for _, r in df.iterrows()}
    assert por_id["t1"]["conta"] == "Conta Itaú" and por_id["t1"]["tipo"] == "Despesa"
    assert por_id["t2"]["categoria"] == "Transferências"  # fora do operacional
    assert por_id["t3"]["categoria"] == "Pagamento de fatura"
    assert por_id["t4"]["conta"] == "Itaú Personalité"
    assert (por_id["t4"]["parcela_atual"], por_id["t4"]["parcelas_total"]) == ("1", "10")
    assert por_id["t6"]["conta"] == "Conta Banco do Brasil" and por_id["t6"]["tipo"] == "Receita"
    assert "AUTO POSTO CENTRAL" in por_id["t7"]["categoria_pluggy"]
    # reimportação: mesmo id estável para a conciliação vincular, não duplicar
    df2 = converter_transacoes(txs, CONTAS, cartao_itau="Itaú Personalité")
    assert list(df["id_transacao"]) == list(df2["id_transacao"])


def test_sqlite_sem_google():
    lanc, cat, membros, regras, orc, cartoes, _ = db.carregar_dados()
    assert not cat.empty and not membros.empty and not cartoes.empty
    assert not db.carregar_usuarios().empty
    df = converter_transacoes(
        [{"id": "x1", "accountId": "c1", "date": "2026-12-20", "amount": -50.0,
          "type": "DEBIT", "description": "PADARIA"}], CONTAS)
    db.salvar_lancamentos(df)
    lanc2 = db.carregar_dados()[0]
    assert len(lanc2) == len(lanc) + 1 and float(lanc2.iloc[-1]["valor"]) == 50.0
    linha_pluggy = converter_transacoes(
        [{"id": "incremental-1", "accountId": "c1", "date": "2026-12-21",
          "amount": -80.0, "type": "DEBIT", "description": "AUTO POSTO"}], CONTAS
    )
    linha_pluggy.loc[:, "categoria"] = "Transporte"
    linha_pluggy.loc[:, "subcategoria"] = "Combustível"
    linha_pluggy.loc[:, "classificacao_manual"] = "Sim"
    primeira = db.persistir_lancamentos_pluggy_incremental(linha_pluggy)
    segunda = db.persistir_lancamentos_pluggy_incremental(linha_pluggy)
    assert primeira["novos"] == 1
    assert segunda["inalterados"] == 1 and segunda["novos"] == 0
    salvo = db.carregar_dados()[0]
    salvo = salvo[salvo["chave_origem"].eq("incremental-1")].iloc[0]
    assert salvo["categoria"] == "Transporte" and salvo["classificacao_manual"] == "Sim"
    db.salvar_fatura({"cartao": "Itaú Personalité", "mes_fatura": "2027-01",
                      "total_fatura": "100.00"})
    assert len(db.carregar_faturas()) == 1
    nome, aviso = db.arquivar_arquivo_local(b"a;b", "extrato.csv", "text/csv", "2026-12")
    assert nome == "extrato.csv"
    # backup/restauração
    backup = db.exportar_backup()
    db.reescrever_lancamentos(lanc2.iloc[:0])
    assert db.carregar_dados()[0].empty
    db.restaurar_backup(backup)
    assert len(db.carregar_dados()[0]) == len(lanc2) + 1
    assert db.gerar_linha_backup_secrets().startswith('backup_sqlite_b64 = "')


if __name__ == "__main__":
    test_conversao()
    test_sqlite_sem_google()
    print("OK")
