"""LST-17: falhas achadas na revisão antes da nuvem."""

from __future__ import annotations

import pytest

from lastro.somente_leitura import EscritaBloqueada, verificar


@pytest.mark.parametrize("sql", [
    "SELECT 1 FROM v WHERE 1=1 OR (SELECT count(*) FROM read_text('/etc/passwd'))>0",
    "SELECT * FROM '/home/outra_empresa/fontes/x.csv'",
    "SELECT * FROM v JOIN 'x.parquet' USING (id)",
    "SELECT getenv('LASTRO_SEGREDO')",
    "SELECT * FROM read_csv_auto('/tmp/a.csv')",
    "SELECT * FROM glob('/home/*')",
    "SELECT * FROM read_parquet('s3://bucket/x')",
    "SELECT current_setting('home_directory')",
])
def test_trava_recusa_leitura_de_arquivo_e_ambiente(sql):
    with pytest.raises(EscritaBloqueada):
        verificar(sql)


def test_trava_continua_aceitando_consultas_normais():
    for sql in ["SELECT status, sum(valor) FROM fato GROUP BY 1", "SELECT 'texto com read_csv dentro' AS x", "status = 'Fechado'"]:
        verificar(sql if sql.startswith("SELECT") else f"SELECT 1 FROM v WHERE {sql}")


def test_variavel_de_host_maliciosa_nao_monta_url():
    from lastro.saas.motor import Credencial, Leitor

    with pytest.raises(ValueError, match="subdominio"):
        Leitor("kommo", {"token": "x"}, {"subdominio": "atacante.com/x?"})
    l = Leitor("google_sheets", {"token": "x"}, {"planilha_id": "abc", "aba": "Vendas 2026/../x"})
    assert l._url("/values/{aba}").endswith("/values/Vendas%202026%2F..%2Fx")
    assert l._url("/values/{aba}").startswith("https://sheets.googleapis.com/")
    _ = Credencial


def test_producao_sem_segredo_forte_nao_sobe(monkeypatch, tmp_path):
    from lastro.config import carregar

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_AMBIENTE", "producao")
    monkeypatch.delenv("LASTRO_SEGREDO", raising=False)
    with pytest.raises(RuntimeError, match="LASTRO_SEGREDO"):
        carregar()
    monkeypatch.setenv("LASTRO_SEGREDO", "curto")
    with pytest.raises(RuntimeError):
        carregar()
    monkeypatch.setenv("LASTRO_SEGREDO", "x" * 40)
    assert carregar().segredo == "x" * 40


def test_upload_acima_do_limite_volta_413(monkeypatch, tmp_path):
    import importlib

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_UPLOAD_MAX_MB", "1")
    from fastapi.testclient import TestClient

    from lastro import api

    importlib.reload(api)
    api.banco.criar_tenant("acme", "Acme")
    api.banco.criar_usuario("acme", "adm@acme", "Adm", "admin", "senha123")
    c = TestClient(api.app)
    tok = c.post("/api/login", json={"email": "adm@acme", "senha": "senha123"}).json()["token"]
    grande = b"a,b\n" + b"1,2\n" * 400_000  # ~1,6 MB
    r = c.post("/api/fontes", headers={"Authorization": f"Bearer {tok}"}, files={"arquivo": ("x.csv", grande, "text/csv")})
    assert r.status_code == 413
    ok = c.post("/api/fontes", headers={"Authorization": f"Bearer {tok}"}, files={"arquivo": ("y.csv", b"a,b\n1,2\n", "text/csv")})
    assert ok.status_code == 200


@pytest.fixture
def api_login(monkeypatch, tmp_path):
    import importlib

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    from fastapi.testclient import TestClient

    from lastro import api
    from lastro.limite_login import LimiteLogin

    importlib.reload(api)
    api.banco.criar_tenant("acme", "Acme")
    api.banco.criar_usuario("acme", "adm@acme", "Adm", "admin", "senha-certa-123")
    agora = [1000.0]
    api.limite_login = LimiteLogin(relogio=lambda: agora[0])
    return api, TestClient(api.app), agora


def test_login_limite_por_email_com_espera_crescente(api_login):
    """LST-76 (SEG-03 do LST-73): 30 senhas erradas seguidas davam 401 e a certa entrava logo depois."""
    api, c, agora = api_login
    errado = {"email": "adm@acme", "senha": "errada"}
    assert [c.post("/api/login", json=errado).status_code for _ in range(5)] == [401] * 5
    r = c.post("/api/login", json={"email": "adm@acme", "senha": "senha-certa-123"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) == 60  # mesmo com a senha certa
    agora[0] += 61
    assert c.post("/api/login", json=errado).status_code == 401  # 6ª errada: a espera dobra
    r = c.post("/api/login", json=errado)
    assert r.status_code == 429 and int(r.headers["retry-after"]) == 120
    agora[0] += 121
    assert c.post("/api/login", json={"email": "ADM@acme", "senha": "senha-certa-123"}).status_code == 200
    assert c.post("/api/login", json=errado).status_code == 401  # acertou: zera a conta do e-mail
    acoes = [r[0] for r in api.banco.con.execute("SELECT acao FROM eventos WHERE tenant_id='acme'").fetchall()]
    assert "login_barrado" in acoes  # a tentativa barrada fica no rastro da empresa


def test_login_limite_por_ip(api_login):
    _, c, agora = api_login
    cab = {"x-forwarded-for": "203.0.113.9"}
    for i in range(20):
        assert c.post("/api/login", headers=cab, json={"email": f"x{i}@fora", "senha": "x"}).status_code == 401
    assert c.post("/api/login", headers=cab, json={"email": "adm@acme", "senha": "senha-certa-123"}).status_code == 429
    assert c.post("/api/login", headers={"x-forwarded-for": "198.51.100.7"}, json={"email": "adm@acme", "senha": "senha-certa-123"}).status_code == 200
    agora[0] += 901
    assert c.post("/api/login", headers=cab, json={"email": "adm@acme", "senha": "senha-certa-123"}).status_code == 200


# ---- LST-79: cabeçalhos de segurança ----------------------------------------------------------

CABECALHOS = ("content-security-policy", "x-frame-options", "strict-transport-security",
              "x-content-type-options", "referrer-policy")


@pytest.fixture
def cliente(api_login):
    return api_login[1]


def _diretivas(csp: str) -> dict[str, list[str]]:
    return {p.split()[0]: p.split()[1:] for p in (x.strip() for x in csp.split(";")) if p}


@pytest.mark.parametrize("rota", ["/", "/site/", "/web/", "/web/app.js", "/api/me", "/saude"])
def test_cabecalhos_de_seguranca_em_toda_resposta(cliente, rota):
    r = cliente.get(rota)
    faltando = [c for c in CABECALHOS if c not in r.headers]
    assert not faltando, f"{rota} sem {faltando}"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "max-age=31536000" in r.headers["strict-transport-security"]


def test_cabecalhos_csp_sem_unsafe_inline_para_scripts(cliente):
    d = _diretivas(cliente.get("/").headers["content-security-policy"])
    assert "'unsafe-inline'" not in d["script-src"] and "'unsafe-eval'" not in d["script-src"]
    assert d["frame-ancestors"] == ["'none'"]
    assert d["object-src"] == ["'none'"]


def test_cabecalhos_csp_libera_o_script_do_painel_pelo_hash(cliente):
    """O painel roda no iframe srcdoc com sandbox, que herda a CSP da página: o script dele entra pelo hash."""
    import base64
    import hashlib

    from lastro import painel_html

    hash_ = base64.b64encode(hashlib.sha256(painel_html._SCRIPT.encode()).digest()).decode()
    assert f"'sha256-{hash_}'" in _diretivas(cliente.get("/").headers["content-security-policy"])["script-src"]


def test_cabecalhos_site_sem_script_inline_executavel():
    """Todo script do site vem de arquivo (o JSON-LD não executa): a CSP não precisa de hash para a landing."""
    import re
    from pathlib import Path

    html = (Path(__file__).parent.parent / "site" / "index.html").read_text(encoding="utf-8")
    inline = [m for m in re.finditer(r"<script(?P<attrs>[^>]*)>(?P<corpo>.*?)</script>", html, re.DOTALL)
              if "src=" not in m["attrs"] and "application/ld+json" not in m["attrs"]]
    assert not inline, "script inline no site: mover para arquivo"


def test_cabecalhos_docs_da_api_continuam_abrindo(cliente):
    """O /docs do FastAPI usa script de CDN e inline: fica sem CSP, com os outros quatro cabeçalhos."""
    r = cliente.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"


# ---- LST-80: leituras por papel seguem o catálogo de módulos -----------------------------------

PAPEIS_TODOS = ("admin", "gestor", "analista", "revisor", "demandante", "operador", "leitor")
LEITURAS = {  # rota → papéis que leem (o resto recebe 403)
    "/api/fontes": {"admin", "gestor", "analista", "demandante"},  # quem vê Conectores ou abre análise (escolhe a fonte)
    "/api/cargas": {"admin", "gestor", "analista"},  # Conectores · ver
    "/api/saas": {"admin", "gestor", "analista"},
    "/api/bi/erros?texto=refresh": {"admin", "analista"},  # BI · ver
}


def test_leitura_por_papel_de_fontes_cargas_saas_e_bi(api_login):
    api, c, _ = api_login
    for papel in PAPEIS_TODOS[1:]:
        api.banco.criar_usuario("acme", f"{papel}@acme", papel.title(), papel, "senha-certa-123")
    cab = {p: {"Authorization": "Bearer " + c.post("/api/login", json={"email": "adm@acme" if p == "admin" else f"{p}@acme",
                                                                       "senha": "senha-certa-123"}).json()["token"]} for p in PAPEIS_TODOS}
    erradas = {(rota, p, r.status_code) for rota, quem in LEITURAS.items() for p in PAPEIS_TODOS
               if (r := c.get(rota, headers=cab[p])).status_code != (200 if p in quem else 403)}
    assert not erradas, sorted(erradas)
