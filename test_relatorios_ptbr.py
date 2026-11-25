import unittest
from datetime import date
import pandas as pd
from ptbr import numero_ptbr, numero_br, moeda_br, data_iso, data_br, mes_iso, mes_br
from financeiro import competencia_fatura, ajustar_competencias, fluxo_caixa
from relatorios import detalhar_dre, serie_caixa
from relatorios_ui import figura_caixa, html_distribuicao
from test_financeiro import cartoes, lanc


class PadraoBrasileiro(unittest.TestCase):
    def test_moeda_e_percentuais(self):
        self.assertEqual(numero_br(1234.56), "1.234,56")
        self.assertEqual(moeda_br(1234.56), "R$ 1.234,56")
        self.assertEqual(moeda_br(1234.56, True), "••••")

    def test_entrada_brasileira_sem_ambiguidade(self):
        self.assertEqual(numero_ptbr("1.234,56"), 1234.56)
        self.assertEqual(numero_ptbr("R$ -1.000,00"), -1000.)
        self.assertEqual(numero_ptbr("1.234"), 1234.)
        self.assertEqual(numero_ptbr("12,5"), 12.5)
        for invalido in ["1234.56", "1,234.56", "NaN", "inf", "texto", "1,234"]:
            with self.subTest(valor=invalido), self.assertRaises(ValueError):
                numero_ptbr(invalido)

    def test_datas_sem_inversao_dia_mes(self):
        self.assertEqual(data_iso("03/04/2026"), "2026-04-03")
        self.assertEqual(data_br("2026-04-03"), "03/04/2026")
        self.assertEqual(data_br(date(2026, 11, 25)), "25/11/2026")
        self.assertEqual(data_iso("31/02/2026"), "")

    def test_meses(self):
        self.assertEqual(mes_iso("11/2026"), "2026-11")
        self.assertEqual(mes_br("2026-11"), "11/2026")
        self.assertEqual(mes_br("2026-11", True), "Novembro de 2026")


class CompetenciaFatura(unittest.TestCase):
    def test_mes_anterior_e_virada_do_ano(self):
        self.assertEqual(competencia_fatura("2026-11"), "2026-10")
        self.assertEqual(competencia_fatura("2027-01"), "2026-12")

    def test_ajuste_preserva_data_id_e_pagamentos_bancarios(self):
        compra = lanc(data="2026-10-15", mes_fatura="2026-11")
        compra["id_transacao"] = "compra"
        banco = lanc(data="2026-11-11", conta="Conta Itaú", cartao_fatura="Master Itaú", mes_fatura="2026-11")
        banco["categoria"] = "Pagamento de fatura"
        base = pd.DataFrame([compra, banco])
        ajustado = ajustar_competencias(base, cartoes())
        self.assertEqual(ajustado.iloc[0]["mes_ref"], "2026-10")
        self.assertEqual(ajustado.iloc[0]["mes_fatura"], "2026-11")
        self.assertEqual(ajustado.iloc[0]["data"], "2026-10-15")
        self.assertEqual(ajustado.iloc[0]["id_transacao"], "compra")
        self.assertEqual(ajustado.iloc[1]["mes_ref"], "2026-11")
        pd.testing.assert_frame_equal(ajustado, ajustar_competencias(ajustado, cartoes()))
        self.assertEqual(base.iloc[0]["mes_ref"], "2026-10")

    def test_competencia_personalizada_propagada_para_parcelas_futuras(self):
        linhas = pd.DataFrame([lanc(mes_fatura="2026-11", base_limite="2026-11"), lanc(mes_fatura="2026-12", base_limite="2026-11")])
        faturas = pd.DataFrame([dict(cartao="Master Itaú", mes_fatura="2026-11", mes_competencia="2026-09")])
        ajustado = ajustar_competencias(linhas, cartoes(), faturas)
        self.assertEqual(ajustado["mes_ref"].tolist(), ["2026-09", "2026-10"])


class RelatoriosGerenciais(unittest.TestCase):
    def base(self):
        registros = []
        for cat, valor in [("Moradia", 4500.), ("Alimentação", 1800.), ("Lazer", 1500.)]:
            r = lanc(conta="Conta Itaú", valor=valor)
            r["categoria"] = cat
            registros.append(r)
        r = lanc(conta="Conta Itaú", valor=9800., tipo="Receita")
        r["categoria"] = "Receitas"
        registros.append(r)
        return pd.DataFrame(registros)

    def test_grupos_renda_e_sobra(self):
        r = detalhar_dre(self.base(), cartoes(), "2026-11")
        self.assertEqual(r["renda"], 9800.)
        self.assertEqual(r["despesas"], 7800.)
        self.assertEqual(r["sobra"], 2000.)
        self.assertAlmostEqual(r["grupos"]["% da renda"].sum() + r["sobra"]/r["renda"]*100, 100.)
        self.assertIn("R$ 4.500,00", html_distribuicao(r))

    def test_organizacao_customizada_nao_muda_resultado(self):
        r = detalhar_dre(self.base(), cartoes(), "2026-11", mapa_grupos={"Moradia": "Estilo de vida"})
        self.assertEqual(r["sobra"], 2000.)
        self.assertEqual(r["grupos"].set_index("Grupo").loc["Custos fixos", "Despesa líquida"], 0.)

    def test_sem_dados_e_sem_renda(self):
        r = detalhar_dre(pd.DataFrame(), cartoes(), "2026-11")
        self.assertEqual(r["renda"], 0.)
        self.assertEqual(r["sobra"], 0.)
        self.assertIn("Sem renda", html_distribuicao(r))
        self.assertNotIn("nan", html_distribuicao(r).lower())
        self.assertNotIn("período da renda", html_distribuicao(r))
        deficit = detalhar_dre(self.base(), cartoes(), "2026-11")
        deficit["sobra"] = -2450.
        self.assertIn("25,0% da renda em falta", html_distribuicao(deficit))
        self.assertIn("width:25.000%", html_distribuicao(deficit))

    def test_caixa_semana_preserva_totais_e_saldo(self):
        abertura, movimentos, diario = fluxo_caixa(self.base(), cartoes(), "2026-11", 500.)
        s = serie_caixa(diario, movimentos)
        self.assertEqual(len(s), 5)
        self.assertEqual(s["Entradas"].sum(), 9800.)
        self.assertEqual(s["Saídas"].sum(), 7800.)
        self.assertEqual(s.iloc[-1]["Saldo"], abertura+2000.)
        fig = figura_caixa(s)
        self.assertEqual([t.name for t in fig.data], ["Entradas", "Saídas", "Saldo em conta"])
        self.assertTrue(all("," in t for t in fig.layout.yaxis.ticktext))

    def test_grafico_de_caixa_sem_movimento(self):
        _, m, d = fluxo_caixa(pd.DataFrame(), cartoes(), "2026-02")
        s = serie_caixa(d, m)
        self.assertEqual(len(s), 4)
        self.assertEqual(s["Saldo"].sum(), 0.)
        self.assertEqual(len(figura_caixa(s).data), 3)


if __name__ == "__main__":
    unittest.main()
