import pandas as pd

import diagnostico as diag


def test_limpar_oculta_segredos():
    s = diag.limpar("erro token abcdefghij1234567890XYZ em https://x.y/?code=1 conta 123456")
    assert "abcdefghij" not in s and "code=" not in s and "123456" not in s


def test_divergencias_e_repetidos(capsys):
    antigo = pd.DataFrame([{"chave_origem": "x", "valor": 100.0, "data": "2026-12-10"}])
    novo = pd.DataFrame([{"chave_origem": "x", "valor": 87.5, "data": "2026-12-10"}])
    diag.divergencias(antigo, novo)
    diag.resumo_banco("depois", pd.concat([antigo, novo]))
    saida = capsys.readouterr().out
    assert "1 com valor diferente" in saida and "mesmo ID do Pluggy: 1" in saida
    assert "87.5" not in saida
