"""LST-73 · R3 volume (só no ambiente local; produção usa só V4, com poucas requisições).

Uso: QA_URL=http://127.0.0.1:8001 QA_SENHA=... uv run python docs/testes/LST-73/roteiros/volume.py [--linhas 100000 500000]
V1: base grande ponta a ponta (envio, abrir, grill, executar, aprovar, painel, Pergunte) com tempo de cada etapa.
V2: carga nos endpoints principais com 10 e 50 clientes simultâneos (p50, p95, erros).
Grava docs/testes/LST-73/volume/resultado.json.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import os
import random
import statistics
import tempfile
import time
from pathlib import Path

import httpx

from lastro.cli import DEMO_SENHA

URL = os.environ.get("QA_URL", "http://127.0.0.1:8001").rstrip("/")
SAIDA = Path(__file__).resolve().parent.parent / "volume" / "resultado.json"
VENDEDORES = [f"Vendedor {i:02d}" for i in range(40)]
UFS = ["SP", "RJ", "MG", "SC", "PR", "RS", "BA", "PE", "DF", "GO"]


def entrar(cli: httpx.Client, email: str, senha: str) -> dict:
    r = cli.post("/api/login", json={"email": email, "senha": senha})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def base(linhas: int, pasta: Path) -> Path:
    arq = pasta / f"qa_lst73_vol_{linhas}.csv"
    rnd = random.Random(73)
    with arq.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["contrato_id", "empresa", "vendedor", "estado", "segmento", "status", "data_orcamento", "valor_orcado", "valor_vendido"])
        for i in range(linhas):
            orc = round(rnd.uniform(1_000, 90_000), 2)
            st = rnd.choice(["Fechado", "Fechado", "Aberto", "Perdido"])
            w.writerow([f"V{i:07d}", rnd.choice(["alfa", "beta", "gama", "delta"]), rnd.choice(VENDEDORES), rnd.choice(UFS),
                        rnd.choice(["industrial", "comercial", "servicos"]), st,
                        f"20{rnd.randint(24, 26)}-{rnd.randint(1, 11):02d}-{rnd.randint(1, 28):02d}", orc,
                        round(orc * rnd.uniform(0.7, 1.0), 2) if st == "Fechado" else 0])
    return arq


def etapa(tempos: dict, nome: str, f):  # noqa: ANN001, ANN201
    t0 = time.perf_counter()
    r = f()
    tempos[nome] = round(time.perf_counter() - t0, 2)
    if r.status_code >= 400:
        raise RuntimeError(f"{nome}: {r.status_code} {r.text[:300]}")
    tempos[f"{nome}_kb"] = round(len(r.content) / 1024)
    return r.json() if "json" in r.headers.get("content-type", "") else {}


def v1(cli: httpx.Client, adm: dict, rev: dict, linhas: int, pasta: Path) -> dict:
    arq = base(linhas, pasta)
    tempos: dict = {"linhas": linhas, "mb": round(arq.stat().st_size / 1e6, 1)}
    try:
        with arq.open("rb") as f:
            fonte = etapa(tempos, "envio", lambda: cli.post("/api/fontes", headers=adm, files={"arquivo": (arq.name, f, "text/csv")},
                                                               data={"nome": f"qa_vol_{linhas}"}))
        fid = fonte.get("id") or fonte.get("fonte", {}).get("id")
        d = etapa(tempos, "abrir", lambda: cli.post("/api/demandas", headers=adm, json={
            "pergunta": f"QA LST-73 volume {linhas}: quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?", "fontes": [fid]}))
        resp = {g["id"]: (g.get("sugestao") or g.get("padrao") or (g.get("opcoes") or [""])[0] or "") for g in d.get("grill", [])}
        etapa(tempos, "grill", lambda: cli.post(f"/api/demandas/{d['id']}/grill", headers=adm, json=resp))
        ex = etapa(tempos, "executar", lambda: cli.post(f"/api/demandas/{d['id']}/executar", headers=adm))
        tempos["status_pos_execucao"] = ex.get("status")
        tempos["auditoria"] = str(ex.get("auditoria"))[:300]
        etapa(tempos, "aprovar", lambda: cli.post(f"/api/demandas/{d['id']}/revisao", headers=rev, json={"aprovado": True, "parecer": "QA LST-73 volume"}))
        etapa(tempos, "dashboard", lambda: cli.get(f"/api/demandas/{d['id']}/dashboard", headers=adm))
        etapa(tempos, "pergunte", lambda: cli.post(f"/api/demandas/{d['id']}/pergunte", headers=adm, json={"pergunta": "quanto foi vendido por mês?"}))
        tempos["demanda"] = d["id"]
        tempos["situacao"] = "passou"
    except Exception as e:  # noqa: BLE001
        tempos["situacao"] = "falhou"
        tempos["erro"] = str(e)[:400]
    tempos["total_s"] = round(sum(v for k, v in tempos.items() if k in ("envio", "abrir", "grill", "executar", "aprovar", "dashboard", "pergunte")), 2)
    arq.unlink(missing_ok=True)
    return tempos


def v2(adm: dict, demanda: int | None) -> list[dict]:
    rotas = ["/api/inicio", "/api/demandas", "/api/crm/clientes", "/api/tarefas", "/api/financeiro/contas", "/api/indicadores"]
    if demanda:
        rotas.append(f"/api/demandas/{demanda}/dashboard")
    saida = []
    for clientes in (10, 50):
        for rota in rotas:
            def um(_: int, rota: str = rota) -> tuple[float, int]:
                t0 = time.perf_counter()
                try:
                    st = httpx.get(URL + rota, headers=adm, timeout=120).status_code
                except httpx.HTTPError:
                    st = 0
                return time.perf_counter() - t0, st
            with cf.ThreadPoolExecutor(clientes) as ex:
                res = list(ex.map(um, range(clientes * 4)))
            ts = sorted(t for t, _ in res)
            saida.append({"rota": rota, "clientes": clientes, "pedidos": len(res), "p50_ms": round(statistics.median(ts) * 1000),
                          "p95_ms": round(ts[int(len(ts) * 0.95) - 1] * 1000), "erros": sum(1 for _, s in res if s >= 400 or s == 0)})
            print(saida[-1])
    return saida


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--linhas", type=int, nargs="*", default=[100_000, 500_000])
    a = ap.parse_args()
    cli = httpx.Client(base_url=URL, timeout=1800)
    adm = entrar(cli, "admin@demo.lastro", DEMO_SENHA)
    rev = entrar(cli, "rui@demo.lastro", DEMO_SENHA)
    resultado: dict = {"url": URL, "quando": time.strftime("%Y-%m-%d %H:%M:%S"), "v1": [], "v2": []}
    with tempfile.TemporaryDirectory() as tmp:
        for n in a.linhas:
            r = v1(cli, adm, rev, n, Path(tmp))
            print(r)
            resultado["v1"].append(r)
    ok = [r for r in resultado["v1"] if r.get("situacao") == "passou"]
    resultado["v2"] = v2(adm, ok[-1]["demanda"] if ok else None)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {SAIDA}")


if __name__ == "__main__":
    main()
