import os, re, tempfile, unittest
from unittest.mock import patch

import autorizacao
import recuperacao
import sqlite_services as db


class Acesso(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.enviados = []
        for p in (patch.dict(os.environ, {"FINANCAS_DB": os.path.join(pasta.name, "t.db")}),
                  patch.object(autorizacao, "_config", lambda: ("a@b.com", "k")),
                  patch.object(autorizacao, "INTERVALO", 0),
                  patch.object(autorizacao, "_enviar",
                               lambda e, s, t: self.enviados.append(t) or True)):
            p.start()
            self.addCleanup(p.stop)
        db._limpar_cache()

    def codigo(self, finalidade):
        autorizacao.solicitar(finalidade)
        return re.search(r"\d{6}", self.enviados[-1]).group()

    def test_cadastro_unico_e_recuperacao(self):
        self.assertFalse(recuperacao.cadastrar_admin("E", "dono", "senha123", "senha123", "x")[0])
        self.assertTrue(recuperacao.cadastrar_admin(
            "E", "dono", "senha123", "senha123", self.codigo("cadastro"))[0])
        self.assertFalse(recuperacao.cadastrar_admin(
            "X", "outro", "senha123", "senha123", self.codigo("cadastro"))[0])
        self.assertTrue(recuperacao.redefinir_senha(self.codigo("senha"), "nova123", "nova123")[0])
        db._limpar_cache()
        ativos = db.carregar_usuarios().query("ativo == 'Sim'")
        self.assertEqual(list(ativos["usuario"]), ["dono"])
        self.assertEqual(ativos.iloc[0]["senha_hash"], db.gerar_hash_senha("nova123"))

    def test_backup_nao_leva_token(self):
        db.meta_definir("pluggy_refresh_local", "segredo-xyz")
        self.assertNotIn(b"segredo-xyz", db.exportar_backup())


if __name__ == "__main__":
    unittest.main()
