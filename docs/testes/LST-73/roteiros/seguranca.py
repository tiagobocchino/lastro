"""LST-73 · R2 segurança da API (local por padrão).

Uso: QA_SENHA=<senha dos usuários de QA> QA_URL=http://127.0.0.1:8000 uv run python docs/testes/LST-73/roteiros/seguranca.py
Grava docs/testes/LST-73/seguranca/resultado.json. Só lê e cria poucos registros marcados "QA LST-73"; não apaga nada.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from lastro.cli import DEMO_SENHA

URL = os.environ.get("QA_URL", "http://127.0.0.1:8000").rstrip("/")
SENHA = os.environ["QA_SENHA"]
SAIDA = Path(__file__).resolve().parent.parent / "seguranca" / "resultado.json"
PAPEIS = {
    "admin": ("admin@demo.lastro", DEMO_SENHA), "revisor": ("rui@demo.lastro", DEMO_SENHA),
    "demandante": ("ana@demo.lastro", DEMO_SENHA), "gestor": ("gestor@qa.lastro", SENHA),
    "analista": ("analista@qa.lastro", SENHA), "operador": ("operador@qa.lastro", SENHA), "leitor": ("leitor@qa.lastro", SENHA),
}
achados: list[dict] = []


def pedir(metodo: str, caminho: str, corpo=None, token: str | None = None, cab: dict | None = None):  # noqa: ANN001
    h = {"Content-Type": "application/json", **(cab or {})}
    if token:
        h["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(URL + caminho, data=None if corpo is None else json.dumps(corpo).encode(), method=metodo, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return x.status, x.read(), dict(x.headers), time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers), time.perf_counter() - t0


def achar(item: str, gravidade: str, titulo: str, evidencia: str) -> None:
    achados.append({"item": item, "gravidade": gravidade, "titulo": titulo, "evidencia": evidencia})
    print(f"[{gravidade}] {item} {titulo}: {evidencia}")


def entrar(email: str, senha: str) -> str:
    st, b, _, _ = pedir("POST", "/api/login", {"email": email, "senha": senha})
    assert st == 200, (email, st, b[:200])
    return json.loads(b)["token"]


tok = {p: entrar(*c) for p, c in PAPEIS.items()}
outra = entrar("admin@outra.lastro", SENHA)

# Módulos opcionais ligados na demo para a matriz (o admin pode ligar; nada é apagado).
for m in ("crm", "tarefas", "financeiro"):
    pedir("PUT", f"/api/modulos/{m}", {"ligado": True}, tok["admin"])

# ---- S1 · matriz papel × rota ------------------------------------------------------------------------------------
TODOS = set(PAPEIS)
DEM = {"admin", "gestor", "analista", "demandante"}
# (método, caminho, corpo, papéis que DEVEM passar, de onde vem a regra)
MATRIZ = [
    ("GET", "/api/inicio", None, TODOS, "inicio/ver: todos"),
    ("GET", "/api/modulos", None, {"admin"}, "configuracoes: admin"),
    ("GET", "/api/usuarios", None, {"admin"}, "admin"),
    ("GET", "/api/demandas", None, TODOS, "analises/ver: todos"),
    ("GET", "/api/demandas/1", None, TODOS, "analises/ver: todos"),
    ("GET", "/api/demandas/1/arquivo/pipeline", None, TODOS, "analises/ver: todos"),
    ("GET", "/api/fontes", None, DEM, "quem cria análise escolhe a fonte; baixa: lista de nomes"),
    ("GET", "/api/cargas", None, {"admin", "gestor", "analista"}, "conectores/ver; baixa: agenda de cargas"),
    ("GET", "/api/saas", None, {"admin", "gestor", "analista"}, "conectores/ver; baixa: catálogo público"),
    ("GET", "/api/bi", None, {"admin"}, "bi: admin"),
    ("GET", "/api/bi/erros?texto=erro", None, {"admin", "analista"}, "bi/ver; baixa: base de erros conhecidos"),
    ("GET", "/api/conta/llm", None, TODOS, "só diz se há chave e o modelo, sem o valor"),
    ("GET", "/api/indicadores", None, TODOS, "indicadores/ver: todos"),
    ("GET", "/api/crm", None, {"admin", "gestor", "operador"}, "crm/ver"),
    ("GET", "/api/crm/clientes", None, {"admin", "gestor", "operador"}, "crm/ver"),
    ("GET", "/api/tarefas", None, TODOS, "tarefas/ver: todos"),
    ("GET", "/api/financeiro/contas", None, {"admin", "gestor"}, "financeiro/ver"),
    ("GET", "/api/financeiro/dre", None, {"admin", "gestor"}, "financeiro/ver"),
    ("POST", "/api/demandas", {"pergunta": "QA LST-73 matriz", "fontes": [1]}, DEM, "analises/criar"),
    ("POST", "/api/demandas/1/conversa", {"pergunta": "QA LST-73: quantos registros?"}, DEM | {"revisor"}, "analises (conversa)"),
    ("POST", "/api/crm/clientes", {"nome": "QA LST-73 matriz"}, {"admin", "gestor", "operador"}, "crm/gerenciar"),
    ("POST", "/api/tarefas", {"titulo": "QA LST-73 matriz"}, {"admin", "gestor", "operador", "analista"}, "tarefas/gerenciar"),
]
matriz = []
for metodo, caminho, corpo, devem, regra in MATRIZ:
    linha = {"rota": f"{metodo} {caminho}", "regra": regra, "status": {}}
    for papel, t in tok.items():
        st, b, _, _ = pedir(metodo, caminho, corpo, t)
        linha["status"][papel] = st
        passou = st < 400 or st in (400, 409, 422, 429)  # passou da autorização e parou na regra de negócio
        if papel in devem and not passou:
            achar("S1", "média", f"{papel} bloqueado em {metodo} {caminho}", f"esperado acesso ({regra}); recebeu {st}")
        if papel not in devem and st < 400:
            achar("S1", "alta" if metodo != "GET" else ("baixa" if "baixa:" in regra else "média"), f"{papel} acessa {metodo} {caminho}",
                  f"esperado 403 ({regra}); recebeu {st}")
    matriz.append(linha)

# ---- S2 · módulo desligado ---------------------------------------------------------------------------------------
for m, rota in (("crm", "/api/crm/clientes"), ("tarefas", "/api/tarefas"), ("financeiro", "/api/financeiro/contas"),
                ("analises", "/api/demandas"), ("bi", "/api/bi")):
    pedir("PUT", f"/api/modulos/{m}", {"ligado": False}, tok["admin"])
    st, *_ = pedir("GET", rota, None, tok["admin"])
    if st < 400:
        achar("S2", "média", f"módulo {m} desligado e {rota} responde", f"admin recebeu {st} com o módulo desligado")
    if m == "analises":
        for r2 in ("/api/demandas/1", "/api/demandas/1/arquivo/pipeline", "/api/demandas/1/painel/html"):
            st2, *_ = pedir("GET", r2, None, tok["admin"])
            if st2 < 400:
                achar("S2", "média", f"Análises desligado e {r2} responde", f"recebeu {st2}")
    pedir("PUT", f"/api/modulos/{m}", {"ligado": True}, tok["admin"])

# ---- S3 · isolamento entre empresas ------------------------------------------------------------------------------
_, b, *_ = pedir("GET", "/api/crm/clientes", None, tok["admin"])
clientes = json.loads(b) if b else []
cid = (clientes[0] if isinstance(clientes, list) and clientes else (clientes.get("clientes") or [{}])[0] if isinstance(clientes, dict) else {}).get("id")
for caminho in ["/api/demandas/1", "/api/demandas/1/arquivo/relatorio", "/api/demandas/1/painel", "/api/demandas/1/painel/html",
                "/api/demandas/1/conversa", "/api/demandas/1/dashboard", "/api/fontes/1/exportar?formato=csv"] + (
                    [f"/api/crm/clientes/{cid}"] if cid else []):
    st, b, *_ = pedir("GET", caminho, None, outra)
    if st < 400:
        achar("S3", "crítica", f"outra empresa lê {caminho}", f"admin da qa-outra recebeu {st} ({len(b)} bytes)")
_, b, *_ = pedir("GET", "/api/demandas", None, outra)
if b"QA LST-73" in b or b"vendedor" in b:
    achar("S3", "crítica", "lista de demandas vaza entre empresas", "a outra empresa vê demandas da demo")

# ---- S4 · autenticação -------------------------------------------------------------------------------------------
t = tok["leitor"]
adulterado = t[:-3] + ("aaa" if not t.endswith("aaa") else "bbb")
for nome, token in (("adulterado", adulterado), ("vazio", ""), ("lixo", "abc.def")):
    st, *_ = pedir("GET", "/api/me", None, token or None)
    if st != 401:
        achar("S4", "crítica", f"token {nome} aceito", f"GET /api/me deu {st}")
erros = []
for i in range(30):
    st, *_ = pedir("POST", "/api/login", {"email": "admin@demo.lastro", "senha": f"errada-{i}"})
    erros.append(st)
if 429 not in erros:
    achar("S4", "alta", "login sem limite de tentativas", f"30 senhas erradas seguidas: {sorted(set(erros))}, nenhum 429 nem bloqueio")
st, *_ = pedir("POST", "/api/login", {"email": "admin@demo.lastro", "senha": DEMO_SENHA})
login_depois = st

# ---- S5 · cabeçalhos ---------------------------------------------------------------------------------------------
cabecalhos = {}
for caminho in ("/", "/site/", "/api/me"):
    _, _, h, _ = pedir("GET", caminho, None, tok["admin"] if caminho.startswith("/api") else None)
    hl = {k.lower(): v for k, v in h.items()}
    faltam = [c for c in ("content-security-policy", "x-frame-options", "strict-transport-security", "x-content-type-options",
                          "referrer-policy") if c not in hl]
    cabecalhos[caminho] = faltam
if any(cabecalhos.values()):
    achar("S5", "média", "cabeçalhos de segurança ausentes", "; ".join(f"{k}: {', '.join(v)}" for k, v in cabecalhos.items() if v))
_, _, h, _ = pedir("OPTIONS", "/api/me", None, None, {"Origin": "https://atacante.exemplo", "Access-Control-Request-Method": "GET"})
cors = {k.lower(): v for k, v in h.items() if k.lower().startswith("access-control")}

# ---- S6 · entradas -----------------------------------------------------------------------------------------------
st, *_ = pedir("GET", "/api/demandas/1/arquivo/..%2F..%2F..%2Fetc%2Fpasswd", None, tok["admin"])
if st == 200:
    achar("S6", "crítica", "caminho com .. no arquivo da demanda", f"recebeu {st}")
grande = {"pergunta": "x" * 2_000_000}
st, _, _, dur = pedir("POST", "/api/demandas/1/pergunte", grande, tok["admin"])
if st < 400:
    achar("S6", "baixa", "Pergunte aceita 2 MB de texto", f"recebeu {st} em {dur:.1f}s; não há limite de tamanho")
xss = '<img src=x onerror="window.__xss=1">QA LST-73'
st_xss, b_xss, *_ = pedir("POST", "/api/crm/clientes", {"nome": xss}, tok["admin"])

# ---- S7 · segredos -----------------------------------------------------------------------------------------------
_, cfgb, *_ = pedir("GET", "/api/config")
vazamentos = []
for caminho in ("/", "/web/app.js", "/site/", "/site/demo.js", "/api/config"):
    _, b, *_ = pedir("GET", caminho)
    for marca in (b"AIza", b"sb_secret_", b"sk-", b"BREVO", b"LASTRO_SEGREDO"):
        if marca in b:
            vazamentos.append(f"{caminho}: {marca.decode()}")
if vazamentos:
    achar("S7", "alta", "possível segredo servido", "; ".join(vazamentos))
_, b, *_ = pedir("GET", "/api/conta/llm", None, tok["admin"])
if b"AIza" in b:
    achar("S7", "alta", "chave de IA devolvida inteira", "GET /api/conta/llm")

# ---- S8 · BI ------------------------------------------------------------------------------------------------------
for nome, cab in (("sem chave", {}), ("chave inválida", {"X-Lastro-Chave": "invalida-qa", "User-Agent": "PowerBI"})):
    st, *_ = pedir("GET", "/bi/v1/tabelas", None, None, cab)
    if st < 400:
        achar("S8", "crítica", f"/bi/v1/tabelas {nome}", f"recebeu {st}")

SAIDA.parent.mkdir(parents=True, exist_ok=True)
SAIDA.write_text(json.dumps({"url": URL, "quando": time.strftime("%Y-%m-%d %H:%M:%S"), "achados": achados, "matriz": matriz,
                             "cabecalhos_ausentes": cabecalhos, "cors": cors, "login_apos_30_erros": login_depois,
                             "xss_cliente": {"status": st_xss}, "config_publica": cfgb.decode()[:200]},
                            ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(achados)} achados → {SAIDA}")
