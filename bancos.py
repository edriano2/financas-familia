"""Identidade dos bancos usada no painel, nas faturas e nos detalhes."""
import base64
import html
import re
from functools import lru_cache
from pathlib import Path
from financeiro import normalizar


def instituicao(nome):
    n = normalizar(nome)
    if "itau" in n or "personalit" in n or "personnalit" in n:
        return "Itaú"
    if "banco do brasil" in n or "bancodobrasil" in n or "bb" in n.split() or "ourocard" in n:
        return "Banco do Brasil"
    for chave, rotulo in [("nubank", "Nubank"), ("bradesco", "Bradesco"), ("santander", "Santander"), ("caixa", "Caixa"), ("inter", "Inter"), ("c6", "C6 Bank")]:
        if chave in n:
            return rotulo
    return "Outro"


def nome_exibicao(nome):
    """Só para a tela: o nome gravado (e os vínculos) não mudam."""
    limpo = re.sub(r"(?i)\bperson+alit[eé]\b", "", str(nome))
    limpo = " ".join(limpo.split()).strip(" -·")
    return limpo or "Itaú"


@lru_cache(maxsize=32)
def logo_banco(nome):
    banco = instituicao(nome)
    if banco == "Banco do Brasil":
        try:
            imagem = (Path(__file__).parent / "assets" / "bb.png").read_bytes()
        except OSError:
            # A ausência do logo na publicação não deve interromper a consulta.
            svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#F9DD16"/><text x="32" y="41" text-anchor="middle" font-family="Arial" font-size="25" font-weight="700" fill="#003399">BB</text></svg>'
        else:
            return "data:image/png;base64," + base64.b64encode(imagem).decode()
    elif banco == "Itaú":
        svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#EC7000"/><rect x="7" y="7" width="50" height="50" rx="10" fill="#003399"/><text x="32" y="40" text-anchor="middle" font-family="Arial" font-size="20" font-weight="900" fill="white">itaú</text></svg>'
    else:
        cores = {"Nubank": "#820AD1", "Bradesco": "#CC092F", "Santander": "#EC0000", "Caixa": "#0066A8", "Inter": "#FF7A00"}
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="{cores.get(banco, "#6B7280")}"/><text x="32" y="40" text-anchor="middle" font-family="Arial" font-size="19" font-weight="700" fill="white">{html.escape(banco[:2].upper())}</text></svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
