import hashlib
import unittest
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from conciliacao import conflitos_de_vinculo, aplicar_plano, ErroVinculoDuplicado
from importacao_ui import assinatura
from test_financeiro import cartoes, lanc


class ConflitosVinculo(unittest.TestCase):
    def dados(self):
        original = lanc()
        original.update(id_transacao="historico-1", descricao="Compra no histórico")
        registros = []
        for i in range(2):
            r = lanc()
            r.update(id_transacao=f"fonte-{i}", descricao=f"Compra importada {i+1}")
            registros.append(dict(numero=i, registro=r, destino="historico-1" if i == 0 else "",
                                  candidatos=["historico-1"], revisar=i == 1, motivo="Automático" if i == 0 else "Revisar"))
        return pd.DataFrame([original]), registros

    def abrir(self, ocultar=False, conta="Conta Itaú"):
        base, plano = self.dados()
        c = cartoes()
        conteudo = b"arquivo-de-teste"
        self.prefixo = "revisar_" + hashlib.sha256(conteudo).hexdigest()[:12]
        app = AppTest.from_string("""
import pandas as pd
import streamlit as st
from importacao_ui import tela_importacao
if st.session_state.get('mostrar_teste', True):
    tela_importacao(st.session_state['base_teste'], st.session_state['cartoes_teste'],
                    pd.DataFrame(), st.session_state['ocultar_teste'])
else:
    st.caption('Outra tela de teste')
""", default_timeout=30)
        app.session_state["base_teste"] = base
        app.session_state["cartoes_teste"] = c
        app.session_state["ocultar_teste"] = ocultar
        app.session_state["importacao_analisada"] = dict(plano=plano, fatura=None, assinatura=assinatura(base),
            assinatura_cartoes=assinatura(c), conteudo=conteudo, nome="extrato.csv", conta=conta, cartao="Master Itaú")
        app.session_state[self.prefixo + "_1"] = "historico-1"
        app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        return app

    def test_identifica_ambas_ocorrencias_antes_de_alterar_o_historico(self):
        base, plano = self.dados()
        escolhas = {1: "historico-1"}
        conflito = conflitos_de_vinculo(plano, escolhas)
        self.assertEqual([i["numero"] for i in conflito["historico-1"]], [0, 1])
        copia = base.copy(deep=True)
        with self.assertRaisesRegex(ErroVinculoDuplicado, "itens 1, 2"):
            aplicar_plano(base, plano, escolhas)
        pd.testing.assert_frame_equal(base, copia)

    def test_destaca_os_dois_itens_e_permite_corrigir_o_automatico(self):
        app = self.abrir()
        self.assertTrue(any("2 itens têm vínculos duplicados" in e.value for e in app.error))
        self.assertTrue(any("Item 1" in e.value for e in app.error))
        self.assertTrue(any("Item 2" in e.value for e in app.error))
        self.assertTrue(any("Compra no histórico" in m.value for m in app.markdown))
        self.assertTrue(app.button(key="confirmar_importacao").disabled)
        self.assertTrue(any(s.label == "Correspondência do item 1" for s in app.selectbox))
        self.assertTrue(any(s.label == "Correspondência do item 2" for s in app.selectbox))
        tabela = app.dataframe[0].value
        self.assertEqual(tabela["Situação"].tolist(), ["Vínculo duplicado", "Vínculo duplicado"])
        app.selectbox(key=self.prefixo + "_0").select("NOVO").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertFalse(app.error)
        self.assertFalse(app.button(key="confirmar_importacao").disabled)
        self.assertEqual(app.selectbox(key=self.prefixo + "_0").value, "NOVO")

    def test_desfazer_a_escolha_nao_restaura_vinculo_automatico(self):
        app = self.abrir()
        app.selectbox(key=self.prefixo + "_0").select("PENDENTE").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(app.button(key="confirmar_importacao").disabled)
        self.assertTrue(any("Resolva as correspondências pendentes" in i.value for i in app.info))

    def test_destaques_respeitam_ocultacao_de_valores(self):
        app = self.abrir(ocultar=True)
        texto = " ".join(m.value for m in app.markdown)
        self.assertNotIn("R$ 100,00", texto)
        self.assertEqual(app.dataframe[0].value["Valor"].tolist(), ["••••", "••••"])

    def test_trocas_atualizam_tabela_contadores_e_preservam_escolhas_anteriores(self):
        app = self.abrir()
        app.selectbox(key=self.prefixo + "_0").select("NOVO").run()
        contadores = {m.label: m.value for m in app.metric}
        self.assertEqual(contadores, {"Novos": "1", "Correspondentes": "1", "Revisar": "0", "Ignorados": "0"})
        self.assertEqual(app.dataframe[0].value["Situação"].tolist(), ["Incluir como novo", "Vinculado ao histórico"])
        app.selectbox(key=self.prefixo + "_1").select("IGNORAR").run()
        self.assertEqual(app.selectbox(key=self.prefixo + "_0").value, "NOVO")
        self.assertEqual(app.dataframe[0].value["Situação"].tolist(), ["Incluir como novo", "Ignorado"])
        contadores = {m.label: m.value for m in app.metric}
        self.assertEqual(contadores["Novos"], "1")
        self.assertEqual(contadores["Correspondentes"], "0")
        self.assertEqual(contadores["Ignorados"], "1")
        self.assertFalse(app.button(key="confirmar_importacao").disabled)

    def test_escolha_sobrevive_a_limpeza_do_estado_do_widget(self):
        app = self.abrir(conta="Conta Itaú 9386")
        app.selectbox(key=self.prefixo + "_0").select("NOVO").run()
        app.session_state["mostrar_teste"] = False
        app.run()
        app.session_state["mostrar_teste"] = True
        app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertEqual(app.selectbox(key=self.prefixo + "_0").value, "NOVO")
        self.assertEqual(app.text_input(key="import_conta").value, "Conta Itaú 9386")
        self.assertEqual(app.dataframe[0].value.iloc[0]["Situação"], "Incluir como novo")

    def test_confirmar_grava_a_proposta_atualizada_uma_vez(self):
        import sqlite_services as gs
        app = self.abrir()
        base, _ = self.dados()
        app.selectbox(key=self.prefixo + "_0").select("NOVO").run()
        with patch.object(gs, "reescrever_lancamentos") as salvar, \
             patch.object(gs, "carregar_dados", return_value=(base, None, None, None, None, cartoes())), \
             patch.object(gs, "carregar_faturas", return_value=pd.DataFrame()), \
             patch.object(gs, "arquivar_arquivo_local", return_value=("", "")):
            app.button(key="confirmar_importacao").click().run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        salvar.assert_called_once()
        gravado = salvar.call_args.args[0]
        self.assertEqual(set(gravado["id_transacao"]), {"historico-1", "fonte-0"})
        self.assertEqual(len(gravado), 2)

    def test_aviso_de_pagamento_ignorado_tambem_atualiza(self):
        app = self.abrir()
        app.session_state["importacao_analisada"]["plano"][0]["registro"]["categoria"] = "Pagamento de fatura"
        app.run()
        self.assertTrue(any("Pagamento de fatura reconhecido" in w.value for w in app.warning))
        app.selectbox(key=self.prefixo + "_0").select("IGNORAR").run()
        self.assertFalse(any("Pagamento de fatura reconhecido" in w.value for w in app.warning))


if __name__ == "__main__":
    unittest.main()
