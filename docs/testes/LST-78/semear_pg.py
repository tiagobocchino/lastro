"""LST-78 · Semeia o servidor de servir_pg.sh: empresa, admin e uma análise aprovada (pela API), módulos do dia a dia ligados.
Uso: QA_URL=http://127.0.0.1:8010 LASTRO_BANCO_URL=postgresql://postgres@127.0.0.1:5433/<banco> uv run python docs/testes/LST-78/semear_pg.py"""

import os
from pathlib import Path

import httpx

from lastro.banco_postgres import BancoPostgres

RAIZ = Path(__file__).resolve().parents[3]
URL = os.environ["QA_URL"]
b = BancoPostgres(os.environ["LASTRO_BANCO_URL"])
b.criar_tenant("acme", "Acme")
for e, papel in (("ana", "demandante"), ("rui", "revisor"), ("adm", "admin")):
    b.criar_usuario("acme", f"{e}@acme", e.title(), papel, "senha-longa-de-teste")
b.fechar()
c = httpx.Client(base_url=URL, timeout=120)
cab = lambda e: {"Authorization": "Bearer " + c.post("/api/login", json={"email": e, "senha": "senha-longa-de-teste"}).json()["token"]}  # noqa: E731
adm, ana = cab("adm@acme"), cab("ana@acme")
fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", (RAIZ / "exemplos" / "orcamentos.csv").read_bytes(), "text/csv")}).json()["id"]
for i, perg in enumerate(["Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?"] + [f"Quanto vendemos no mês {m}?" for m in range(1, 9)]):
    did = c.post("/api/demandas", headers=ana, json={"pergunta": perg, "fontes": [fid]}).json()["id"]
    if i == 0:
        c.post(f"/api/demandas/{did}/grill", headers=ana, json={"geral:revisor": "Rui"})
        c.post(f"/api/demandas/{did}/executar", headers=ana)
        c.post(f"/api/demandas/{did}/revisao", headers=cab("rui@acme"), json={"aprovada": True, "comentario": "ok"})
for m in ("tarefas", "financeiro", "crm"):
    c.put(f"/api/modulos/{m}", headers=adm, json={"ligado": True})
print("semeado: 9 análises (1 aprovada), módulos ligados")
