"""Inicialização anterior ao login, sem acessar a planilha real."""
from pathlib import Path
from types import ModuleType
import importlib
import sys
import unittest
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
import sqlite_services as gs
import recuperacao


APP = Path(__file__).with_name("app.py")


class Inicializacao(unittest.TestCase):
    @patch.object(recuperacao, "admin_principal", lambda: "edriano")
    def test_login_nao_depende_da_funcao_antiga_de_membros(self):
        modulo = ModuleType("sqlite_services")
        for nome in dir(gs):
            if nome != "salvar_membros_tabela":
                setattr(modulo, nome, getattr(gs, nome))
        modulo.carregar_usuarios = lambda: pd.DataFrame(columns=gs.ABAS_PADRAO["Usuarios"])
        with patch.dict(sys.modules, {"sqlite_services": modulo}):
            app = AppTest.from_file(str(APP), default_timeout=30)
            app.secrets["app_config"] = {"family_pin": "teste_local"}
            app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(b.label == "Entrar" for b in app.button))

    @patch.object(recuperacao, "admin_principal", lambda: "edriano")
    def test_pacote_completo_exibe_login_sem_sessao_autenticada(self):
        app = AppTest.from_file(str(APP), default_timeout=30)
        app.secrets["app_config"] = {"family_pin": "teste_local"}
        usuarios = pd.DataFrame(columns=gs.ABAS_PADRAO["Usuarios"])
        with patch.object(gs, "carregar_usuarios", return_value=usuarios), patch.object(gs, "carregar_dados") as carregar:
            app.run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(any(b.label == "Entrar" for b in app.button))
        self.assertTrue(any(i.label == "Usuário" for i in app.text_input))
        self.assertTrue(any(i.label == "Senha" for i in app.text_input))
        carregar.assert_not_called()

    def test_sqlite_services_antigo_mostra_arquivo_e_funcoes_ausentes(self):
        antigo = ModuleType("sqlite_services")
        for nome in dir(gs):
            if nome not in ("carregar_faturas", "carregar_rateios"):
                setattr(antigo, nome, getattr(gs, nome))
        with patch.dict(sys.modules, {"sqlite_services": antigo}):
            app = AppTest.from_file(str(APP), default_timeout=30).run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertTrue(app.error)
        mensagem = " ".join(m.value for m in app.markdown)
        self.assertIn("sqlite_services.py está incompatível", mensagem)
        self.assertIn("carregar_faturas", mensagem)
        self.assertIn("carregar_rateios", mensagem)
        self.assertFalse(any(b.label == "Entrar" for b in app.button))

    def test_dependencia_ausente_mostra_nome_sem_exibir_secrets(self):
        original = importlib.import_module
        def importar(nome, package=None):
            if nome == "sqlite_services":
                raise ModuleNotFoundError("No module named pandas", name="pandas")
            return original(nome, package)
        with patch("importlib.import_module", side_effect=importar):
            app = AppTest.from_file(str(APP), default_timeout=30).run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        mensagem = " ".join(m.value for m in app.markdown)
        self.assertIn("Módulo ausente: pandas", mensagem)
        self.assertTrue(app.error)


if __name__ == "__main__":
    unittest.main()
