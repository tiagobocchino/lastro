"""LST-80 · verificação em produção sem login: limite do corpo JSON (413 com cabeçalhos de segurança),
rotas de análises e leituras por papel fechadas para quem não tem sessão.
Uso: python docs/testes/LST-80/producao/verificar.py [URL]   Grava resultado.json ao lado."""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path

URL = (sys.argv[1] if len(sys.argv) > 1 else "https://lastro-api-73zx.onrender.com").rstrip("/")
CAB = ["content-security-policy", "x-frame-options", "strict-transport-security", "x-content-type-options", "referrer-policy"]
testes = []

def pedir(metodo, rota, corpo=None):
    req = urllib.request.Request(URL + rota, method=metodo, data=corpo,
                                 headers={"content-type": "application/json", "user-agent": "lastro-qa"})
    try:
        r = urllib.request.urlopen(req, timeout=60)
        return r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}

def anota(id_, cenario, ok, resultado):
    testes.append({"id": id_, "cenario": cenario, "situacao": "passou" if ok else "falhou", "resultado": resultado})
    print(("ok " if ok else "XX ") + f"{id_}: {resultado}")

grande = json.dumps({"pergunta": "x" * 1_100_000}).encode()
st, h = pedir("POST", "/api/demandas/1/pergunte", grande)
faltam = [c for c in CAB if c not in h]
anota("P1", "corpo JSON acima de 1 MB", st == 413 and not faltam, f"HTTP {st}; cabeçalhos ausentes: {faltam or 'nenhum'}")

rotas = ["/api/demandas", "/api/demandas/1", "/api/fontes", "/api/cargas", "/api/saas", "/api/bi/erros"]
fechadas = {r: pedir("GET", r)[0] for r in rotas}
anota("P2", "leituras sem sessão", all(c in (401, 403) for c in fechadas.values()), json.dumps(fechadas))

st, _ = pedir("POST", "/api/demandas/1/pergunte", json.dumps({"pergunta": "y" * 301}).encode())
anota("P3", "pergunta de 301 caracteres sem sessão", st in (401, 403, 422), f"HTTP {st} (sem sessão a autenticação responde antes)")

saida = Path(__file__).with_name("resultado.json")
saida.write_text(json.dumps({"url": URL, "quando": time.strftime("%Y-%m-%d %H:%M:%S"), "testes": testes}, ensure_ascii=False, indent=2), encoding="utf-8")
sys.exit(0 if all(t["situacao"] == "passou" for t in testes) else 1)
