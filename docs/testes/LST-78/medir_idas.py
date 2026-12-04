"""LST-78 · Conta as idas ao banco (comandos que chegam ao Postgres) em cada pedido das telas lentas.

Sobe um banco novo no Postgres indicado (migrações do Supabase + auth simulado), semeia uma empresa com uma análise
aprovada pela própria API e conta, no log do servidor (log_statement=all, csvlog), os comandos de cada pedido.
Cada comando é uma ida e volta: com ~120 ms entre o Render (Virgínia) e o Supabase (São Paulo), idas × 0,12 s ≈ tempo.

Com PG_PROXY=<porta> (proxy_latencia.py na frente do mesmo Postgres), o app fala com o banco pelo proxy e o roteiro
mede também o tempo de cada pedido (média de 5, depois de aquecer).

Uso: LASTRO_TESTE_PG=postgresql://postgres@127.0.0.1:5433/postgres PG_LOG=/tmp/pglastro/log PG_PROXY=6433 \
     uv run python docs/testes/LST-78/medir_idas.py [saida.json]
"""

from __future__ import annotations

import glob
import importlib
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import psycopg

RAIZ = Path(__file__).resolve().parents[3]
PG = os.environ["LASTRO_TESTE_PG"]
LOG = os.environ.get("PG_LOG", "/tmp/pglastro/log")
ROTAS = ["/api/me", "/api/inicio", "/api/indicadores", "/api/demandas", "/api/tarefas", "/api/demandas/1"]
RTT = 0.12  # segundos por ida e volta Virgínia ↔ São Paulo (estimativa usada no card)


def banco_novo() -> str:
    nome = f"lastro_medida_{uuid.uuid4().hex[:6]}"
    with psycopg.connect(PG, autocommit=True) as adm:
        adm.execute(f"CREATE DATABASE {nome}")
    url = PG.rsplit("/", 1)[0] + f"/{nome}"
    migracoes = [RAIZ / "supabase" / "teste" / "auth_simulado.sql", *sorted((RAIZ / "supabase" / "migrations").glob("*.sql"))]
    with psycopg.connect(url, autocommit=True) as con:
        tem_cron = con.execute("SELECT 1 FROM pg_available_extensions WHERE name='pg_cron'").fetchone()
        for arq in migracoes:
            if "pg_cron" in arq.read_text() and not tem_cron:
                continue
            con.execute(arq.read_text())
    return url


def arquivo_log() -> Path:
    return Path(max(glob.glob(f"{LOG}/*.csv")))


def comandos(desde: int, banco: str) -> list[str]:
    """Comandos registrados no log desde a posição `desde`, só do banco da medida."""
    import csv

    with arquivo_log().open(encoding="utf-8") as f:
        f.seek(desde)
        linhas = list(csv.reader(f))
    out = []
    for c in linhas:
        if len(c) > 13 and c[2] == banco and c[13].startswith(("statement:", "execute")):
            out.append(c[13].split(":", 1)[1].strip()[:90])
    return out


def main() -> None:
    url = banco_novo()
    banco_nome = url.rsplit("/", 1)[1]
    os.environ["LASTRO_HOME"] = tempfile.mkdtemp(prefix="lastro-medida-")
    proxy = os.environ.get("PG_PROXY")
    os.environ["LASTRO_BANCO_URL"] = url.replace(":" + url.split(":")[-1].split("/")[0], f":{proxy}", 1) if proxy else url
    sys.path.insert(0, str(RAIZ))
    from fastapi.testclient import TestClient

    from lastro import api

    api = importlib.reload(api)
    api.banco.criar_tenant("acme", "Acme")
    for e, papel in (("ana", "demandante"), ("rui", "revisor"), ("adm", "admin")):
        api.banco.criar_usuario("acme", f"{e}@acme", e.title(), papel, "senha-longa-de-teste")
    c = TestClient(api.app)
    cab = lambda e: {"Authorization": "Bearer " + c.post("/api/login", json={"email": e, "senha": "senha-longa-de-teste"}).json()["token"]}  # noqa: E731
    adm, ana = cab("adm@acme"), cab("ana@acme")
    fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", (RAIZ / "exemplos" / "orcamentos.csv").read_bytes(), "text/csv")}).json()["id"]
    did = c.post("/api/demandas", headers=ana, json={"pergunta": "Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?", "fontes": [fid]}).json()["id"]
    c.post(f"/api/demandas/{did}/grill", headers=ana, json={"geral:revisor": "Rui"})
    c.post(f"/api/demandas/{did}/executar", headers=ana)
    c.post(f"/api/demandas/{did}/revisao", headers=cab("rui@acme"), json={"aprovada": True, "comentario": "ok"})
    for m in ("tarefas", "financeiro", "crm"):
        c.put(f"/api/modulos/{m}", headers=adm, json={"ligado": True})
    medidas = []
    for rota in ROTAS:
        c.get(rota, headers=adm)  # aquece (import, cache de arquivos)
        inicio = arquivo_log().stat().st_size
        r = c.get(rota, headers=adm)
        cmds = comandos(inicio, banco_nome)
        tempos = []
        for _ in range(5 if os.environ.get("PG_PROXY") else 0):
            t0 = time.perf_counter()
            c.get(rota, headers=adm)
            tempos.append(time.perf_counter() - t0)
        media = round(sum(tempos) / len(tempos), 2) if tempos else None
        medidas.append({"rota": rota, "status": r.status_code, "idas": len(cmds), "estimativa_s": round(len(cmds) * RTT, 1),
                        "media_s_com_120ms": media, "transacoes": sum(1 for x in cmds if x.upper().startswith("BEGIN")), "comandos": cmds})
        print(f"{rota:22} HTTP {r.status_code}  {len(cmds):3} idas ao banco  ≈ {len(cmds) * RTT:5.1f} s"
              + (f"  · medido com 120 ms: {media:5.2f} s" if media is not None else ""))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps({"rtt_s": RTT, "medidas": medidas}, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        api.banco.fechar()
    except RuntimeError:
        pass  # o TestClient ainda segura uma thread do pool; o banco de medida cai junto no DROP abaixo
    with psycopg.connect(PG, autocommit=True) as a:
        a.execute(f"DROP DATABASE {banco_nome} WITH (FORCE)")


if __name__ == "__main__":
    main()
