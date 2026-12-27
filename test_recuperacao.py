import os, tempfile, unittest
from unittest.mock import patch

import autorizacao
import recuperacao
import sqlite_services as db


class Recuperacao(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for p in (patch.dict(os.environ, {"FINANCAS_DB": os.path.join(pasta.name, "t.db")}),
                  patch.object(autorizacao, "verificar",
                               lambda finalidade, codigo: codigo == "codigo-teste-123")):
            p.start()
            self.addCleanup(p.stop)
        db.meta_definir("admin_principal", "edriano")

    def test_redefine_senha_do_administrador(self):
        ok, _ = recuperacao.redefinir_senha("codigo-teste-123", "nova123", "nova123")
        self.assertTrue(ok)
        db._limpar_cache()
        linha = db.carregar_usuarios().set_index("usuario").loc["edriano"]
        self.assertEqual(linha["senha_hash"], db.gerar_hash_senha("nova123"))
        self.assertEqual(linha["perfil"], "Administrador")

    def test_codigo_errado_bloqueia(self):
        ok, msg = recuperacao.redefinir_senha("errado", "nova123", "nova123")
        self.assertFalse(ok)
        self.assertIn("inválido", msg)

    def test_backup_nao_leva_token(self):
        db.meta_definir("pluggy_refresh_local", "segredo-xyz")
        self.assertNotIn(b"segredo-xyz", db.exportar_backup())


if __name__ == "__main__":
    unittest.main()
