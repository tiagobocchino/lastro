"""LST-78 · Tempos das telas em produção: média de 5 pedidos (depois de um para acordar o serviço) por rota.

Uso: QA_EMAIL=... QA_SENHA=... uv run python docs/testes/LST-73/roteiros/tempos_producao.py --max-inicio 2 [--saida arq.json]
A conta é a de QA de produção (nunca a de um cliente). Sai com código 1 se /api/inicio passar de --max-inicio segundos.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time

import httpx

URL = os.environ.get("QA_URL", "https://lastro-api-73zx.onrender.com").rstrip("/")
ROTAS = ["/api/me", "/api/inicio", "/api/indicadores", "/api/demandas", "/api/tarefas"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-inicio", type=float, default=2.0)
    ap.add_argument("--saida")
    a = ap.parse_args()
    c = httpx.Client(base_url=URL, timeout=120)
    c.get("/saude")  # acorda o serviço gratuito do Render
    tok = c.post("/api/login", json={"email": os.environ["QA_EMAIL"], "senha": os.environ["QA_SENHA"]}).json()["token"]
    cab = {"Authorization": f"Bearer {tok}"}
    medidas = {}
    for rota in ROTAS:
        c.get(rota, headers=cab)
        tempos = []
        for _ in range(5):
            t0 = time.perf_counter()
            r = c.get(rota, headers=cab)
            tempos.append(time.perf_counter() - t0)
        medidas[rota] = {"status": r.status_code, "media_s": round(statistics.mean(tempos), 2), "tempos": [round(t, 2) for t in tempos]}
        print(f"{rota:20} HTTP {r.status_code}  média {medidas[rota]['media_s']:5.2f} s  {medidas[rota]['tempos']}")
    if a.saida:
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump({"url": URL, "quando": time.strftime("%Y-%m-%d %H:%M"), "medidas": medidas}, f, ensure_ascii=False, indent=1)
    ok = medidas["/api/inicio"]["media_s"] < a.max_inicio
    print(f"/api/inicio {'abaixo' if ok else 'ACIMA'} de {a.max_inicio} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
