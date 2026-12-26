"""Testes do app completo com Google Sheets simulado, sem conexão externa."""
from pathlib import Path
import unittest
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
import sqlite_services as gs
from test_financeiro import cartoes, lanc


class Interface(unittest.TestCase):
    def abrir(self, tela="inicio", vazio=False, perfil="Administrador"):
        dados = pd.DataFrame([lanc()]).reindex(columns=gs.ABAS_PADRAO["Lancamentos"], fill_value="").fillna("")
        if vazio:
            dados = dados.iloc[:0]
        pacote = (dados, pd.DataFrame(gs.CATEGORIAS_INICIAIS, columns=gs.ABAS_PADRAO["Categorias"]),
                  pd.DataFrame(gs.MEMBROS_INICIAIS, columns=gs.ABAS_PADRAO["Membros"]),
                  pd.DataFrame(columns=gs.ABAS_PADRAO["Regras_De_Para"]),
                  pd.DataFrame(gs.ORCAMENTO_INICIAL, columns=gs.ABAS_PADRAO["Orcamento"]), cartoes(), "Teste")
        self.patcher = patch.object(gs, "carregar_dados", return_value=pacote)
        self.dados_mock = self.patcher.start()
        self.faturas_patcher = patch.object(gs, "carregar_faturas", return_value=pd.DataFrame(columns=gs.ABAS_PADRAO["Faturas"]))
        self.rateios_patcher = patch.object(gs, "carregar_rateios", return_value=pd.DataFrame(columns=gs.ABAS_PADRAO["Rateios"]))
        self.faturas_mock = self.faturas_patcher.start()
        self.rateios_mock = self.rateios_patcher.start()
        self.grupos_patcher = patch.object(gs, "carregar_grupos_gastos", return_value=pd.DataFrame(columns=["categoria", "grupo"]))
        self.grupos_patcher.start()
        self.addCleanup(self.grupos_patcher.stop)
        self.addCleanup(self.faturas_patcher.stop)
        self.addCleanup(self.rateios_patcher.stop)
        self.addCleanup(self.patcher.stop)
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30)
        for key, value in dict(autenticado=True, usuario_logado="teste", nome_usuario_logado="Teste",
                               perfil_usuario_logado=perfil, tela_ativa=tela).items():
            app.session_state[key] = value
        app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        return app

    def test_inicio_e_navegacao_faturas(self):
        app = self.abrir()
        app.button(key="home_faturas").click().run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(m.label == "Total de faturas a pagar neste mês" for m in app.metric))

    def test_cartoes_operacoes(self):
        app = self.abrir("cartoes")
        operacao = next(s for s in app.selectbox if s.label == "Operação")
        operacao.select("Pagamento de fatura").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(s.label == "Conta bancária de saída" for s in app.selectbox))
        next(s for s in app.selectbox if s.label == "Operação").select("Estorno no cartão").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))

    def test_dre_e_caixa(self):
        app = self.abrir("relatorios")
        app.segmented_control[0].set_value("Fluxo de Caixa").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(m.label == "Saldo final" for m in app.metric))

    def test_dados_vazios(self):
        for tela in ("inicio", "analises", "relatorios", "cartoes"):
            with self.subTest(tela=tela):
                self.abrir(tela, vazio=True)
                self.patcher.stop()

    def test_visualizador_sem_formulario_de_operacao(self):
        app = self.abrir("cartoes", perfil="Visualizador")
        self.assertFalse(any(s.label == "Operação" for s in app.selectbox))

    @unittest.skip("importação de arquivos removida do app")
    def test_tela_importacao(self):
        app = self.abrir("lancar")
        app.segmented_control(key="imp_modo_entrada").set_value("Importar arquivo").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(s.label == "Cartão Itaú para o CSV e a fatura PDF" for s in app.selectbox))
        self.assertEqual(len(app.get("file_uploader")), 1)

    def test_compra_parcelada_salva_total_exato(self):
        app = self.abrir("cartoes")
        next(n for n in app.text_input if n.label == "Valor total (R$)").input("100,00")
        next(n for n in app.number_input if n.label == "Número de parcelas").set_value(3)
        with patch.object(gs, "salvar_lancamentos") as salvar:
            next(b for b in app.button if b.label == "Salvar operação").click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            registros = salvar.call_args.args[0]
            self.assertEqual(len(registros), 3)
            self.assertAlmostEqual(registros["valor"].sum(), 100.)

    def test_pagamento_salva_vinculo_e_conta_bancaria(self):
        app = self.abrir("cartoes")
        next(s for s in app.selectbox if s.label == "Operação").select("Pagamento de fatura").run()
        next(n for n in app.text_input if n.label == "Valor total (R$)").input("80,00")
        with patch.object(gs, "salvar_lancamentos") as salvar:
            next(b for b in app.button if b.label == "Salvar operação").click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            registro = salvar.call_args.args[0].iloc[0]
            self.assertEqual(registro["categoria"], "Pagamento de fatura")
            self.assertEqual(registro["cartao_fatura"], "Master Itaú")
            self.assertEqual(registro["conta"], "Conta Itaú")

    def test_seletor_de_cartoes_mes_ano(self):
        app = self.abrir("cartoes")
        self.assertTrue(any(s.label == "Mês" for s in app.selectbox))
        self.assertTrue(any(s.label == "Ano" for s in app.selectbox))
        self.assertFalse(any(d.label == "Mês de referência" for d in app.date_input))

    def test_membros_removidos_do_menu(self):
        app = self.abrir("mais")
        self.assertFalse(any("Membros da família" in b.label for b in app.button))

    def test_ocultacao_manage_app_somente_nao_admin(self):
        app = self.abrir("inicio", perfil="Visualizador")
        css = "\n".join(m.value for m in app.markdown)
        self.assertIn('header[data-testid="stHeader"], #MainMenu', css)

    def test_depara_simula_sem_erros(self):
        app = self.abrir("depara")
        next(i for i in app.text_input if i.label == "Testar uma descrição").input("Mercado São Paulo").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))

    def test_extrato_edita_categoria_e_subcategoria(self):
        app = self.abrir("extrato")
        next(b for b in app.button if b.label == "Editar").click().run()
        next(s for s in app.selectbox if s.key and s.key.startswith("edit_categoria_")).select("Saúde").run()
        with patch.object(gs, "reescrever_lancamentos") as salvar:
            app.button(key="salvar_categoria_lancamento").click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            registro = salvar.call_args.args[0].iloc[0]
            self.assertEqual(registro["categoria"], "Saúde")
            self.assertEqual(registro["classificacao_manual"], "Sim")
            self.assertEqual(registro["valor"], 100.)

    def test_extrato_divide_sem_duplicar_financeiro(self):
        app = self.abrir("extrato")
        next(b for b in app.button if b.label == "Editar").click().run()
        app.segmented_control(key="acao_editar_lancamento").set_value("Dividir lançamento").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        with patch.object(gs, "salvar_rateio") as salvar:
            app.button(key="salvar_rateio").click().run()
            self.assertEqual(len(app.exception), 0, str(app.exception))
            partes = salvar.call_args.args[1]
            self.assertEqual(len(partes), 2)
            self.assertEqual(partes["valor"].sum(), 100.)

    def test_cancelar_edicao_no_card_nao_grava(self):
        app = self.abrir("extrato")
        next(b for b in app.button if b.label == "Editar").click().run()
        with patch.object(gs, "reescrever_lancamentos") as salvar:
            app.button(key="cancelar_edicao_lancamento").click().run()
            salvar.assert_not_called()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertFalse(any(i.label == "Lançamento para editar ou dividir" for i in app.selectbox))

    def test_visualizador_nao_tem_botoes_de_edicao_no_extrato(self):
        app = self.abrir("extrato", perfil="Visualizador")
        self.assertFalse(any(b.label == "Editar" for b in app.button))

    def test_valor_em_formato_invalido_nao_grava_compra(self):
        app = self.abrir("cartoes")
        next(i for i in app.text_input if i.label == "Valor total (R$)").input("1,234.56")
        with patch.object(gs, "salvar_lancamentos") as salvar:
            next(b for b in app.button if b.label == "Salvar operação").click().run()
            salvar.assert_not_called()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(app.error)

    def test_fechamento_de_mes_conferido(self):
        app = self.abrir("cartoes")
        self.dados_mock.return_value[0]["status_conciliacao"] = "Conciliado"
        self.dados_mock.return_value[0]["mes_fatura"] = "2026-11"
        self.faturas_mock.return_value = pd.DataFrame([dict(cartao="Master Itaú", mes_fatura="2026-11", fechamento="2026-11-04",
            vencimento="2026-11-11", total_fatura=100., limite_total=1000., limite_utilizado=100., total_futuro=0., status="Conferida", arquivo_origem="teste.pdf", hash_arquivo="teste")])
        app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        with patch.object(gs, "salvar_fatura") as salvar:
            next(b for b in app.button if b.label == "Concluir conciliação do mês").click().run()
            self.assertEqual(salvar.call_args.args[0]["status"], "Mês conciliado")


if __name__ == "__main__":
    unittest.main()
