import unittest
from pathlib import Path
import pandas as pd
from conciliacao import aplicar_plano, planejar_importacao, padronizar_importacao
from financeiro import resumo_faturas
from test_financeiro import cartoes, lanc
from classificacao import *


def regra(**kwargs):
    return dict(palavra_chave="DROGAL", categoria="Saúde", subcategoria="Farmácia", **kwargs)


class ClassificacaoERateios(unittest.TestCase):
    def test_ignora_acentos_pontuacao_e_caixa(self):
        r, status = resolver_regra(dict(descricao="D R O G A L*Lençóis", conta="", tipo="Despesa"), pd.DataFrame([regra()]))
        self.assertEqual(r["categoria"], "Saúde")

    def test_regra_especifica_e_prioridade(self):
        rs = pd.DataFrame([dict(palavra_chave="UBER", categoria="Transporte", subcategoria="App", modo="Contém"),
                           dict(palavra_chave="UBER EATS", categoria="Alimentação", subcategoria="Delivery", modo="Contém")])
        r, _ = resolver_regra(dict(descricao="Uber Eats São Paulo"), rs)
        self.assertEqual(r["categoria"], "Alimentação")
        rs.loc[0, "prioridade"] = 1
        r, _ = resolver_regra(dict(descricao="Uber Eats São Paulo"), rs)
        self.assertEqual(r["categoria"], "Transporte")

    def test_conflito_nao_classifica(self):
        rs = pd.DataFrame([dict(palavra_chave="MERCADO", categoria="Alimentação", subcategoria="Geral"),
                           dict(palavra_chave="MERCADO", categoria="Outros", subcategoria="Geral")])
        r, status = resolver_regra(dict(descricao="Mercado Central"), rs)
        self.assertIsNone(r)
        self.assertEqual(status, "Conflito de regras")

    def test_manual_e_pagamento_protegidos(self):
        rs = pd.DataFrame([regra()])
        for row in [dict(descricao="Drogal", classificacao_manual="Sim"), dict(descricao="Drogal", categoria="Pagamento de fatura")]:
            self.assertIsNone(resolver_regra(row, rs)[0])

    def test_escopo_e_regra_inativa(self):
        rs = pd.DataFrame([regra(conta="Itaú", tipo="Despesa", ativo="Sim")])
        self.assertIsNone(resolver_regra(dict(descricao="Drogal", conta="Nubank", tipo="Despesa"), rs)[0])
        self.assertIsNotNone(resolver_regra(dict(descricao="Drogal", conta="Conta Itaú", tipo="Despesa"), rs)[0])
        rs["ativo"] = "Não"
        self.assertIsNone(resolver_regra(dict(descricao="Drogal", conta="Conta Itaú", tipo="Despesa"), rs)[0])

    def test_rateio_preserva_total_e_pai(self):
        tx = lanc(valor=100.)
        partes = pd.DataFrame([dict(categoria="Saúde", subcategoria="Farmácia", valor=35.01), dict(categoria="Alimentação", subcategoria="Mercado", valor=64.99)])
        rs = validar_rateio(tx, partes, {"Saúde": ["Farmácia"], "Alimentação": ["Mercado"]})
        expandido = aplicar_rateios(pd.DataFrame([tx]), rs)
        self.assertEqual(len(expandido), 2)
        self.assertEqual(expandido.valor.sum(), 100.)
        self.assertEqual(expandido.id_transacao_pai.nunique(), 1)
        from financeiro import dre, fluxo_caixa
        receita, despesa, detalhe = dre(pd.DataFrame([tx]), cartoes(), "2026-11", rs)
        self.assertEqual(despesa, 100.)
        self.assertEqual(len(detalhe), 2)
        self.assertEqual(resumo_faturas(pd.DataFrame([tx]), cartoes(), "2026-11").iloc[0]["total"], 100.)

    def test_rateio_valida_soma_e_subcategoria(self):
        tx = lanc()
        mapa = {"Saúde": ["Farmácia"], "Outros": ["Geral"]}
        partes = pd.DataFrame([dict(categoria="Saúde", subcategoria="Farmácia", valor=60.), dict(categoria="Outros", subcategoria="Geral", valor=50.)])
        with self.assertRaises(ValueError):
            validar_rateio(tx, partes, mapa)
        partes.loc[1, "valor"] = 40.
        partes.loc[1, "subcategoria"] = "Farmácia"
        with self.assertRaises(ValueError):
            validar_rateio(tx, partes, mapa)


if __name__ == "__main__":
    unittest.main()
