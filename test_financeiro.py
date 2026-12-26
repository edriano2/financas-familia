import unittest
from datetime import date
from unittest.mock import patch, MagicMock
import pandas as pd
from financeiro import *


def cartoes():
    return pd.DataFrame([
        ["Master Itáu final 1234", "Itaú", "Ana", 1000., 4, 11],
        ["Itaú Mastercard 5678", "Itaú", "Beto", 1000., 4, 11],
    ], columns=["cartao", "instituicao", "titular", "limite_total", "dia_fechamento", "dia_vencimento"])


def lanc(data="2026-11-02", conta="Master Itaú", valor=100., tipo="Despesa", **extras):
    return dict(id_transacao=str(extras), data=data, mes_ref=data[:7], conta=conta,
                valor=valor, tipo=tipo, descricao="Compra", categoria="Alimentação",
                subcategoria="Geral", titular="Ana", arquivo_origem="Teste", **extras)


class RegrasFinanceiras(unittest.TestCase):
    def test_agrupa_master_e_limite_compartilhado(self):
        c = agrupar_cartoes(cartoes())
        self.assertEqual(len(c), 1)
        self.assertEqual(c.iloc[0]["limite_total"], 1000.)
        self.assertEqual(resolver_cartao("MASTER ITAU", cartoes()), "Master Itaú")
        self.assertEqual(nome_agrupado("Itaú agência 123"), "Conta Itaú")
        self.assertEqual(nome_agrupado("Nubank"), "Nubank")

    def test_aliases_preservam_nome_original(self):
        c = cartoes()
        c["aliases"] = ["Cartão de casa;Credito antigo", ""]
        dados = pd.DataFrame([lanc(conta="Crédito antigo")])
        preparado = preparar(dados, c)
        self.assertEqual(preparado.iloc[0]["_cartao"], "Master Itaú")
        self.assertEqual(dados.iloc[0]["conta"], "Crédito antigo")

    def test_fatura_importada_com_mes_explicito(self):
        dados = pd.DataFrame([lanc(data="2026-01-01", mes_fatura="2026-11")])
        r = resumo_faturas(dados, cartoes(), "2026-11", date(2026, 11, 3)).iloc[0]
        self.assertEqual(r["total"], 100.)

    def test_ciclo_no_dia_do_fechamento_e_apos(self):
        self.assertEqual(mes_da_compra(date(2026, 11, 4), 4, 11), "2026-11")
        self.assertEqual(mes_da_compra(date(2026, 11, 5), 4, 11), "2026-12")

    def test_vencimento_mes_seguinte_e_fevereiro(self):
        self.assertEqual(mes_da_compra(date(2026, 12, 28), 28, 7), "2027-01")
        self.assertEqual(ciclo_fatura("2026-02", 31, 5)[1], date(2026, 1, 31))
        self.assertEqual(ciclo_fatura("2026-03", 31, 5)[1], date(2026, 2, 28))

    def test_parcelas_futuras_comprometem_limite(self):
        dados = pd.DataFrame([lanc(), lanc(data="2026-12-02", valor=100.)])
        r = resumo_faturas(dados, cartoes(), "2026-11", date(2026, 11, 3)).iloc[0]
        self.assertEqual(r["total"], 100.)
        self.assertEqual(r["utilizado"], 200.)
        self.assertEqual(r["disponivel"], 800.)
        self.assertEqual(r["status"], "Aberta")

    def test_pagamento_parcial_e_estorno(self):
        pagamento = lanc(conta="Itaú", valor=40., cartao_fatura="Master Itaú", mes_fatura="2026-11")
        pagamento["categoria"] = "Pagamento de fatura"
        dados = pd.DataFrame([lanc(), lanc(valor=10., tipo="Receita"), pagamento])
        r = resumo_faturas(dados, cartoes(), "2026-11", date(2026, 11, 10)).iloc[0]
        self.assertEqual(r["total"], 90.)
        self.assertEqual(r["a_pagar"], 50.)
        self.assertEqual(r["disponivel"], 950.)
        self.assertEqual(r["status"], "Fechada")

    def test_paga_e_vencida(self):
        p = lanc(conta="Banco", cartao_fatura="Master Itaú", mes_fatura="2026-11")
        p["categoria"] = "Pagamento de fatura"
        r = resumo_faturas(pd.DataFrame([lanc(), p]), cartoes(), "2026-11", date(2026, 11, 25)).iloc[0]
        self.assertEqual(r["status"], "Paga")
        self.assertEqual(r["disponivel"], 1000.)
        r = resumo_faturas(pd.DataFrame([lanc()]), cartoes(), "2026-11", date(2026, 11, 25)).iloc[0]
        self.assertEqual(r["status"], "Vencida")

    def test_fatura_vazia_nao_paga_e_pagamento_futuro(self):
        p = lanc(data="2026-12-01", conta="Banco", cartao_fatura="Master Itaú", mes_fatura="2026-11")
        p["categoria"] = "Pagamento de fatura"
        r = resumo_faturas(pd.DataFrame([lanc(), p]), cartoes(), "2026-11", date(2026, 11, 3)).iloc[0]
        self.assertEqual(r["a_pagar"], 100.)
        self.assertEqual(r["utilizado"], 100.)
        r = resumo_faturas(pd.DataFrame(), cartoes(), "2026-12", date(2026, 11, 3)).iloc[0]
        self.assertEqual(r["status"], "Futura")

    def test_dre_nao_duplica_pagamento_e_reduz_estorno(self):
        p = lanc(conta="Banco", cartao_fatura="Master Itaú", mes_fatura="2026-11")
        p["categoria"] = "Pagamento de fatura"
        dados = pd.DataFrame([lanc(), p, lanc(valor=10., tipo="Receita"), lanc(conta="Banco", valor=1000., tipo="Receita")])
        receita, despesa, _ = dre(dados, cartoes(), "2026-11")
        self.assertEqual(receita, 1000.)
        self.assertEqual(despesa, 90.)

    def test_caixa_so_movimenta_banco_e_acumula_historico(self):
        dados = pd.DataFrame([lanc(), lanc(data="2026-10-02", conta="Itaú", valor=1000., tipo="Receita"), lanc(conta="Itaú", valor=40.)])
        abertura, movimentos, diario = fluxo_caixa(dados, cartoes(), "2026-11", 500.)
        self.assertEqual(abertura, 1500.)
        self.assertEqual(len(movimentos), 1)
        self.assertEqual(diario.iloc[-1]["Saldo"], 1460.)

    def test_sem_dados(self):
        self.assertEqual(dre(pd.DataFrame(), cartoes(), "2026-11")[:2], (0., 0.))
        a, m, d = fluxo_caixa(pd.DataFrame(), cartoes(), "2026-11")
        self.assertEqual(a, 0.)
        self.assertEqual(len(d), 30)
        self.assertTrue(m.empty)

    def test_persistencia_preserva_vinculos(self):
        import os, tempfile
        import sqlite_services as gs
        d = lanc(conta="Banco", cartao_fatura="Master Itaú", mes_fatura="2026-11")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FINANCAS_DB": os.path.join(tmp, "t.db")}):
                gs.salvar_lancamentos(pd.DataFrame([d]))
                lidos = gs._ler_todas_tabelas()[0]["Lancamentos"]
                self.assertEqual(lidos.iloc[0][["cartao_fatura", "mes_fatura"]].tolist(), ["Master Itaú", "2026-11"])
                gs.reescrever_lancamentos(pd.DataFrame([d]))
                lidos = gs._ler_todas_tabelas()[0]["Lancamentos"]
                self.assertEqual(lidos.iloc[0][["cartao_fatura", "mes_fatura"]].tolist(), ["Master Itaú", "2026-11"])

if __name__ == "__main__":
    unittest.main()
