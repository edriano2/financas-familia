"""Verificação estática mínima do contrato de inicialização do app."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent
app = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
sync = ast.parse((ROOT / "sincronizacao.py").read_text(encoding="utf-8"))
imports = [n for n in ast.walk(app) if isinstance(n, ast.ImportFrom)
           and n.module == "sincronizacao"]
requested = {alias.name for node in imports for alias in node.names}
defined = {n.name for n in sync.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
missing = requested - defined
if missing:
    raise SystemExit("Funções ausentes em sincronizacao.py: " + ", ".join(sorted(missing)))
assert "faturas_oficiais" in requested
assert "saldos" in defined
print("Contrato app.py ↔ sincronizacao.py: OK")
