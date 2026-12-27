import pandas as pd
from financeiro import aplicar_fatura_banco, preparar, resumo_faturas

def test_fatura_banco_em_resumo_inteiro():
    # Reproduz o log: total int64 (0) recebendo 14588.85 no pandas 3.
    resumo = pd.DataFrame([{"cartao": "Itaú Personnalité", "vencimento": "2026-12-11",
                            "total": 0, "a_pagar": 0, "pago": 0, "status": "Fechada"}])
    assert str(resumo["total"].dtype) == "int64"
    out = aplicar_fatura_banco(resumo, {"faturas_banco": {"2026-12": 14588.85}}, hoje="2026-12-20")
    assert out.at[0, "total"] == 14588.85 and str(out["total"].dtype) == "float64"

def test_valor_inteiro_vira_float():
    df = preparar(pd.DataFrame([{"conta": "Itaú", "data": "2026-12-01", "tipo": "Despesa",
                                 "categoria": "Mercado", "valor": 100}]), pd.DataFrame())
    assert str(df["valor"].dtype) == "float64"
