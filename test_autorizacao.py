import os, re, tempfile, unittest
from unittest.mock import patch

import autorizacao


class Autorizacao(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.enviados = []
        for p in (patch.dict(os.environ, {"FINANCAS_DB": os.path.join(pasta.name, "t.db")}),
                  patch.object(autorizacao, "_config", lambda: ("5511999999999", "k")),
                  patch.object(autorizacao, "_enviar",
                               lambda n, c, t: self.enviados.append(t) or True)):
            p.start()
            self.addCleanup(p.stop)

    def test_codigo_vale_uma_vez_e_so_para_o_pedido(self):
        self.assertTrue(autorizacao.solicitar("conta", "ana", "pedido")[0])
        codigo = re.search(r"\d{6}", self.enviados[0]).group()
        self.assertFalse(autorizacao.verificar("conta", "outro", codigo))
        self.assertTrue(autorizacao.verificar("conta", "ana", codigo))
        self.assertFalse(autorizacao.verificar("conta", "ana", codigo))
        self.assertFalse(autorizacao.solicitar("conta", "ana", "pedido")[0])


if __name__ == "__main__":
    unittest.main()
