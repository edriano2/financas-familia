"""Logos opcionais não podem interromper consultas financeiras."""
import base64
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from bancos import logo_banco

class LogosBancos(unittest.TestCase):
    def setUp(self):
        logo_banco.cache_clear()
        self.addCleanup(logo_banco.cache_clear)

    def test_bb_sem_asset_ou_sem_permissao_usa_monograma_valido(self):
        for erro in (FileNotFoundError(), PermissionError()):
            with self.subTest(erro=type(erro).__name__):
                logo_banco.cache_clear()
                with patch("bancos.Path.read_bytes", side_effect=erro):
                    uri = logo_banco("BB CC 123")
                self.assertTrue(uri.startswith("data:image/svg+xml;base64,"))
                svg = ElementTree.fromstring(base64.b64decode(uri.split(",", 1)[1]))
                self.assertEqual(svg.find("{http://www.w3.org/2000/svg}text").text, "BB")

    def test_bb_preserva_imagem_quando_disponivel(self):
        imagem = b"PNG-original"
        with patch("bancos.Path.read_bytes", return_value=imagem):
            uri = logo_banco("Banco do Brasil")
        self.assertTrue(uri.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(uri.split(",", 1)[1]), imagem)
