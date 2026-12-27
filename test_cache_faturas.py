import pandas as pd

from financeiro import itens_faturas, resumo_faturas

CARTOES = pd.DataFrame([dict(cartao="Itaú Personalité", instituicao="Itaú", titular="x", limite_total=1000.0,
                             dia_fechamento=4, dia_vencimento=11, aliases="")])


def _dados(valor):
    return pd.DataFrame([dict(conta="Itaú Personalité", data="2026-11-20", tipo="Despesa", valor=valor,
                              categoria="A Classificar", mes_fatura="2026-12")])


def test_cache_acompanha_mudanca_dos_dados():
    assert resumo_faturas(_dados(100.0), CARTOES, "2026-12").total.sum() == 100
    assert resumo_faturas(_dados(87.5), CARTOES, "2026-12").total.sum() == 87.5


def test_quem_altera_o_retorno_nao_suja_o_cache():
    primeiro = itens_faturas(_dados(100.0), CARTOES)
    primeiro["valor"] = 0.0
    assert itens_faturas(_dados(100.0), CARTOES).valor.sum() == 100
