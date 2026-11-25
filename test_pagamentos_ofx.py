from datetime import datetime, date
from types import SimpleNamespace
from unittest.mock import patch
import unittest
import pandas as pd
from parsers import parse_ofx, aplicar_regras_classificacao, eh_pagamento_fatura_itau
from conciliacao import padronizar_importacao, vincular_pagamentos_ofx, planejar_importacao, aplicar_plano
from financeiro import resumo_faturas, dre, fluxo_caixa
from test_financeiro import cartoes, lanc


class PagamentosOFX(unittest.TestCase):
    def importar(self, descricoes, valor=100.):
        transacoes = [SimpleNamespace(memo=d, payee="", amount=-valor, date=datetime(2026, 11, 13), id=f"FITID-{i}") for i, d in enumerate(descricoes)]
        conta = SimpleNamespace(account_id="9386029053", routing_number="0341", statement=SimpleNamespace(transactions=transacoes))
        with patch("parsers.OfxParser.parse", return_value=SimpleNamespace(accounts=[conta])):
            df = parse_ofx(b"<OFX>", "Conta Itaú", "extrato.ofx")
        return padronizar_importacao(df, cartoes())

    def faturas(self):
        return pd.DataFrame([dict(cartao="Master Itaú", mes_fatura="2026-11", fechamento="2026-11-04", vencimento="2026-11-11", total_fatura=500., limite_total=1000., limite_utilizado=500., total_futuro=0., status="Conferida")])

    def compra(self):
        return pd.DataFrame([lanc(data="2026-10-15", valor=500., mes_fatura="2026-11")])

    def test_tres_historicos_reconhecidos_e_depara_nao_desfaz(self):
        df = self.importar(["FATURA PAGA PERSONNALITE", "FATURA PERSON MC BLACK", "PERS BLACK 3619-7399"])
        self.assertEqual(df["categoria"].tolist(), ["Pagamento de fatura"]*3)
        regras = pd.DataFrame([dict(palavra_chave="FATURA", categoria="Outros", subcategoria="Geral")])
        self.assertTrue(aplicar_regras_classificacao(df, regras)["categoria"].eq("Pagamento de fatura").all())
        self.assertTrue(eh_pagamento_fatura_itau(" fatura   paga Personnalité "))
        self.assertFalse(eh_pagamento_fatura_itau("Pagamento Fatura de Água"))
        self.assertFalse(eh_pagamento_fatura_itau("PERS BLACK 1111-2222"))

    def test_pagamento_sai_do_caixa_sem_repetir_despesa_e_restaura_limite(self):
        df = self.importar(["FATURA PAGA PERSONNALITE", "FATURA PERSON MC BLACK", "PERS BLACK 3619-7399"])
        pagamentos = vincular_pagamentos_ofx(df, self.compra(), cartoes())
        self.assertTrue(pagamentos["cartao_fatura"].eq("Master Itaú").all())
        self.assertTrue(pagamentos["mes_fatura"].eq("").all())
        historico = pd.concat([self.compra(), pagamentos], ignore_index=True)
        self.assertEqual(dre(historico, cartoes(), "2026-11")[:2], (0., 0.))
        _, movimentos, diario = fluxo_caixa(historico, cartoes(), "2026-11", 1000.)
        self.assertEqual(len(movimentos), 3)
        self.assertEqual(diario.iloc[-1]["Saldo"], 700.)
        r = resumo_faturas(historico, cartoes(), "2026-11", hoje=date(2026, 11, 25)).iloc[0]
        self.assertEqual(r["utilizado"], 200.)
        self.assertEqual(r["disponivel"], 800.)

    def test_mes_da_fatura_univoco_vinculado_inclusive_pagamento_parcial(self):
        novo = vincular_pagamentos_ofx(self.importar(["FATURA PERSON MC BLACK"]), self.compra(), cartoes(), self.faturas())
        self.assertEqual(novo.iloc[0]["mes_fatura"], "2026-11")
        self.assertEqual(novo.iloc[0]["status_conciliacao"], "Pagamento vinculado")

    def test_duas_faturas_em_aberto_exigem_confirmar_mes(self):
        oficiais = self.faturas()
        outra = oficiais.iloc[0].to_dict()
        outra.update(mes_fatura="2026-10", fechamento="2026-10-04", vencimento="2026-10-11")
        oficiais = pd.concat([oficiais, pd.DataFrame([outra])], ignore_index=True)
        novo = vincular_pagamentos_ofx(self.importar(["PERS BLACK 3619-7399"]), self.compra(), cartoes(), oficiais)
        self.assertEqual(novo.iloc[0]["mes_fatura"], "")
        self.assertIn("mês a confirmar", novo.iloc[0]["status_conciliacao"])

    def test_reimportacao_corrige_categoria_antiga_sem_duplicar_pagamento(self):
        dados = self.importar(["FATURA PAGA PERSONNALITE"])
        antigo = dados.copy()
        antigo["categoria"] = "Outros"
        historico = pd.concat([self.compra(), antigo], ignore_index=True)
        vinculado = vincular_pagamentos_ofx(dados, historico, cartoes(), self.faturas())
        resultado, novos, _ = aplicar_plano(historico, planejar_importacao(historico, vinculado, cartoes()))
        self.assertEqual(novos, 0)
        self.assertEqual(len(resultado), 2)
        self.assertEqual(resultado.iloc[1]["categoria"], "Pagamento de fatura")
        self.assertEqual(resultado.iloc[1]["mes_fatura"], "2026-11")
        repetido = vincular_pagamentos_ofx(dados, resultado, cartoes(), self.faturas())
        resultado, novos, _ = aplicar_plano(resultado, planejar_importacao(resultado, repetido, cartoes()))
        self.assertEqual(novos, 0)
        r = resumo_faturas(resultado, cartoes(), "2026-11", hoje=date(2026, 11, 25), faturas=self.faturas()).iloc[0]
        self.assertEqual(r["pago"], 100.)
        self.assertEqual(r["a_pagar"], 400.)
        self.assertEqual(r["disponivel"], 600.)


if __name__ == "__main__":
    unittest.main()
