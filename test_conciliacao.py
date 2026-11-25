import unittest
from pathlib import Path
import pandas as pd
from conciliacao import aplicar_plano, planejar_importacao, padronizar_importacao
from importacao_ui import preparar_arquivo, conferir_fatura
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


class ConciliacaoIncremental(unittest.TestCase):
    def test_compra_e_estorno_nao_se_confundem_mesmo_com_hash_legado(self):
        compra = lanc()
        credito = lanc(tipo="Receita")
        credito["id_transacao"] = compra["id_transacao"]
        antigo = pd.DataFrame([compra])
        plano = planejar_importacao(antigo, pd.DataFrame([credito]), cartoes())
        resultado, n, _ = aplicar_plano(antigo, plano)
        self.assertEqual(n, 1)
        self.assertEqual(resultado["tipo"].nunique(), 2)

    def test_reimportacao_nao_duplica_e_preserva_manual(self):
        novo = pd.DataFrame([lanc()])
        velho = novo.copy()
        velho["categoria"] = "Saúde"
        velho["subcategoria"] = "Farmácia"
        velho["classificacao_manual"] = "Sim"
        plano = planejar_importacao(velho, novo, cartoes())
        resultado, n, a = aplicar_plano(velho, plano)
        self.assertEqual(n, 0)
        self.assertEqual(resultado.iloc[0]["categoria"], "Saúde")

    def test_ambiguidades_bloqueiam_gravacao(self):
        a = lanc(); b = lanc(); a["descricao"] = "Mercado A"; b["descricao"] = "Compra diferente"
        a["id_transacao"] = "a"; b["id_transacao"] = "b"
        plano = planejar_importacao(pd.DataFrame([a]), pd.DataFrame([b]), cartoes())
        self.assertTrue(plano[0]["revisar"])
        with self.assertRaises(ValueError):
            aplicar_plano(pd.DataFrame([a]), plano)

    def test_ocorrencias_iguais_nao_sao_descartadas(self):
        registros = pd.DataFrame([lanc(), lanc()])
        vazio = registros.iloc[:0]
        result, n, _ = aplicar_plano(vazio, planejar_importacao(vazio, registros, cartoes()))
        self.assertEqual(n, 2)
        self.assertEqual(result.id_transacao.nunique(), 2)
        plano = planejar_importacao(result, registros, cartoes())
        result2, n, _ = aplicar_plano(result, plano)
        self.assertEqual(n, 0)
        self.assertEqual(len(result2), 2)

    def test_csv_parcela_futura_nao_cai_no_mes_da_primeira(self):
        r = lanc(data="2026-10-10", parcela_atual="2", parcelas_total="2")
        d = padronizar_importacao(pd.DataFrame([r]), cartoes())
        self.assertEqual(d.iloc[0]["mes_fatura"], "2026-12")


AMOSTRAS = Path.home() / "Downloads"
@unittest.skipUnless(all((AMOSTRAS / n).exists() for n in ["extrato.csv", "Fatura.pdf", "Extrato Conta Corrente-251120261139.ofx"]), "Arquivos particulares de teste não acompanham o projeto")
class ArquivosFornecidos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from google_services import ABAS_PADRAO
        cls.c = cartoes()
        cls.regras = pd.DataFrame(columns=REGRA_COLUNAS)
        cls.vazio = pd.DataFrame(columns=ABAS_PADRAO["Lancamentos"])
        cls.csv = preparar_arquivo((AMOSTRAS / "extrato.csv").read_bytes(), "extrato.csv", cls.vazio, cls.c, cls.regras, cartao="Master Itaú")
        cls.base, _, _ = aplicar_plano(cls.vazio, cls.csv["plano"])
        cls.pdf = preparar_arquivo((AMOSTRAS / "Fatura.pdf").read_bytes(), "Fatura.pdf", cls.base, cls.c, cls.regras, cartao="Master Itaú")
        cls.escolhas = {i["numero"]: i["candidatos"][0] for i in cls.pdf["plano"] if i["revisar"]}
        cls.conciliado, _, _ = aplicar_plano(cls.base, cls.pdf["plano"], cls.escolhas)

    def test_pdf_soma_atual_e_futura_exata(self):
        atuais = [i["registro"] for i in self.pdf["plano"] if i["registro"]["status_conciliacao"] == "Conciliado"]
        futuros = [i["registro"] for i in self.pdf["plano"] if i["registro"]["status_conciliacao"] == "Previsto"]
        self.assertEqual(len(atuais), 99)
        self.assertAlmostEqual(sum(r["valor"] for r in atuais), 8689.84)
        self.assertAlmostEqual(sum(r["valor"] for r in futuros), 6265.41)

    def test_fatura_conciliada_sem_pendencias(self):
        soma, pendencias = conferir_fatura(self.conciliado, self.c, self.pdf["fatura"])
        self.assertEqual(soma, 8689.84)
        self.assertEqual(pendencias, 0)

    def test_reimportar_csv_e_pdf_apos_conciliar(self):
        for nome in ["extrato.csv", "Fatura.pdf"]:
            a = preparar_arquivo((AMOSTRAS / nome).read_bytes(), nome, self.conciliado, self.c, self.regras, cartao="Master Itaú")
            self.assertFalse(any(i["revisar"] for i in a["plano"]))
            r, n, _ = aplicar_plano(self.conciliado, a["plano"])
            self.assertEqual(n, 0)
            self.assertEqual(len(r), len(self.conciliado))

    def test_limite_nao_duplica_parcelas_futuras(self):
        f = self.pdf["fatura"]
        r = resumo_faturas(self.conciliado, self.c, "2026-11", faturas=pd.DataFrame([f])).iloc[0]
        self.assertEqual(r["utilizado"], 14955.49)
        self.assertEqual(r["disponivel"], 93794.51)

    def test_ofx_casamento_de_conta_sem_duplicar(self):
        nome = "Extrato Conta Corrente-251120261139.ofx"
        a = preparar_arquivo((AMOSTRAS / nome).read_bytes(), nome, self.base, self.c, self.regras, cartao="Master Itaú")
        self.assertEqual(len(a["plano"]), 48)
        self.assertTrue(all(i["registro"]["conta_bancaria_id"] == "9386:2905" for i in a["plano"]))
        # Correspondências de descrições bancárias diferentes exigem revisão explícita.
        escolhas = {i["numero"]: i["candidatos"][0] for i in a["plano"] if i["revisar"]}
        r, _, _ = aplicar_plano(self.base, a["plano"], escolhas)
        a2 = preparar_arquivo((AMOSTRAS / nome).read_bytes(), nome, r, self.c, self.regras, cartao="Master Itaú")
        self.assertFalse(any(i["revisar"] for i in a2["plano"]))
        _, n, _ = aplicar_plano(r, a2["plano"])
        self.assertEqual(n, 0)


if __name__ == "__main__":
    unittest.main()
