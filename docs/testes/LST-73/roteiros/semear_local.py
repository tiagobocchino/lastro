"""LST-73: usuários de QA no ambiente LOCAL (nunca em produção): um por papel na empresa demo e uma segunda empresa.

Uso: LASTRO_HOME=<pasta local> QA_SENHA=<senha> uv run python docs/testes/LST-73/roteiros/semear_local.py
A senha vem do ambiente; nada de senha neste arquivo.
"""

import os

from lastro.banco import abrir_banco
from lastro.config import carregar

assert os.environ.get("LASTRO_AMBIENTE", "local") != "producao", "só no ambiente local"
senha = os.environ["QA_SENHA"]
b = abrir_banco(carregar())
for papel in ("gestor", "analista", "operador", "leitor"):
    b.criar_usuario("demo", f"{papel}@qa.lastro", f"QA {papel}", papel, senha)
b.criar_tenant("qa-outra", "Outra Empresa QA")
b.criar_usuario("qa-outra", "admin@outra.lastro", "Admin da outra", "admin", senha)
print("ok: 4 papéis na demo e a empresa qa-outra")
