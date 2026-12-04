"""LST-61 (ADR 0012): módulos por empresa, papéis por módulo e cota grátis conferida no servidor."""

from __future__ import annotations

import dataclasses

import pytest

from lastro import modulos
from lastro.config import RAIZ


def _em_breve(monkeypatch, mid: str) -> None:
    """Desde o LST-69 nenhum módulo do catálogo está "em breve": o teste marca um de mentira."""
    monkeypatch.setitem(modulos.MODULOS, mid, dataclasses.replace(modulos.MODULOS[mid], estado="em_breve"))


def test_padrao_mantem_o_que_ja_existia_e_em_breve_nunca_liga(monkeypatch):
    lig = modulos.ligados({})
    assert lig["analises"] and lig["conectores"] and lig["bi"] and lig["inicio"] and lig["configuracoes"]
    assert lig["indicadores"]  # LST-64: disponível e ligado por padrão
    assert not any(lig[m] for m in ("crm", "tarefas", "financeiro"))  # CRM, Tarefas e Financeiro (LST-67 a 69) começam desligados
    assert modulos.ligados({"financeiro": True})["financeiro"] is True and modulos.ligados({"inicio": False})["inicio"] is True
    _em_breve(monkeypatch, "financeiro")
    assert modulos.ligados({"financeiro": True})["financeiro"] is False
    assert modulos.ligados({"crm": True})["crm"] is True and modulos.ligados({"tarefas": True})["tarefas"] is True
    assert modulos.ligados({"bi": False})["bi"] is False


def test_permissoes_por_papel_montam_o_menu():
    assert set(modulos.permissoes({}, "admin")) == {"inicio", "analises", "conectores", "bi", "indicadores", "configuracoes"}
    leitor = modulos.permissoes({}, "leitor")
    assert set(leitor) == {"inicio", "analises", "indicadores"} and leitor["analises"] == ["ver"] and leitor["indicadores"] == ["ver"]
    assert "criar" in modulos.permissoes({}, "gestor")["analises"] and "configuracoes" not in modulos.permissoes({}, "gestor")
    with pytest.raises(modulos.ModuloDesligado):
        modulos.exigir({"analises": False}, "admin", "analises", "criar")
    with pytest.raises(PermissionError):
        modulos.exigir({}, "operador", "analises", "criar")


def test_cota_conferida_antes_de_passar_do_limite():
    modulos.conferir_cota("conectores", "fontes", 9)
    with pytest.raises(modulos.CotaEsgotada, match="fontes conectadas"):
        modulos.conferir_cota("conectores", "fontes", 10)
    modulos.conferir_cota("bi", "qualquer", 10**6)  # sem cota definida: sem limite
    assert set(modulos.PLANOS_MODULOS["consulta"]) <= set(modulos.MODULOS)


@pytest.fixture
def portal(monkeypatch, tmp_path):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    for t in ("acme", "outra"):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        for papel in ("admin", "gestor", "operador", "leitor"):
            modulo.banco.criar_usuario(t, f"{papel}@{t}", papel.title(), papel, "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def cab(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    return modulo, c, cab


def _csv(c, adm, nome="vendas"):
    return c.post("/api/fontes", headers=adm, files={"arquivo": (f"{nome}.csv", (RAIZ / "exemplos" / "orcamentos.csv").read_bytes(), "text/csv")})


def test_me_devolve_empresa_papel_e_o_menu(portal):
    _, c, cab = portal
    me = c.get("/api/me", headers=cab("gestor@acme")).json()
    assert me["empresa"] == "Empresa acme" and me["papel"] == "gestor" and "criar" in me["modulos"]["analises"]
    assert "configuracoes" not in me["modulos"]
    assert set(c.get("/api/me", headers=cab("leitor@acme")).json()["modulos"]) == {"inicio", "analises", "indicadores"}


def test_admin_liga_e_desliga_modulo_e_a_api_respeita(portal, monkeypatch):
    _, c, cab = portal
    adm, ges = cab("admin@acme"), cab("gestor@acme")
    assert c.get("/api/modulos", headers=ges).status_code == 403  # só admin vê Configurações
    cat = {m["id"]: m for m in c.get("/api/modulos", headers=adm).json()["modulos"]}
    assert cat["analises"]["ligado"] and cat["indicadores"]["ligado"] and cat["financeiro"]["estado"] == "disponivel" and not cat["financeiro"]["ligado"] and not cat["tarefas"]["ligado"] and not cat["crm"]["ligado"] and cat["conectores"]["cotas"][0]["usado"] == 0
    fid = _csv(c, adm).json()["id"]
    assert c.put("/api/modulos/analises", headers=ges, json={"ligado": False}).status_code == 403
    assert c.put("/api/modulos/analises", headers=adm, json={"ligado": False}).status_code == 200
    r = c.post("/api/demandas", headers=ges, json={"pergunta": "Quanto cada vendedor vendeu?", "fontes": [fid]})
    assert r.status_code == 403 and "não está ligado" in r.json()["detail"]
    assert "analises" not in c.get("/api/me", headers=ges).json()["modulos"]
    c.put("/api/modulos/analises", headers=adm, json={"ligado": True})
    assert c.post("/api/demandas", headers=ges, json={"pergunta": "Quanto cada vendedor vendeu?", "fontes": [fid]}).status_code == 200
    assert c.put("/api/modulos/inicio", headers=adm, json={"ligado": False}).status_code == 409  # essencial
    _em_breve(monkeypatch, "financeiro")
    assert c.put("/api/modulos/financeiro", headers=adm, json={"ligado": True}).status_code == 409  # em breve
    assert c.put("/api/modulos/nada", headers=adm, json={"ligado": True}).status_code == 404
    # a escolha de uma empresa não vaza para a outra
    c.put("/api/modulos/bi", headers=adm, json={"ligado": False})
    assert "bi" in c.get("/api/me", headers=cab("admin@outra")).json()["modulos"]
    assert c.get("/api/bi", headers=adm).status_code == 403


def test_papeis_novos_operador_nao_abre_analise_e_cota_de_fontes(portal, monkeypatch):
    _, c, cab = portal
    adm = cab("admin@acme")
    fid = _csv(c, adm).json()["id"]
    r = c.post("/api/demandas", headers=cab("operador@acme"), json={"pergunta": "Quanto vendemos?", "fontes": [fid]})
    assert r.status_code == 403
    conv = c.post("/api/usuarios", headers=adm, json={"email": "nova@acme", "nome": "Nova", "papel": "analista"})
    assert conv.status_code == 200 and conv.json()["papel"] == "analista"
    assert c.post("/api/usuarios", headers=adm, json={"email": "x@acme", "nome": "X", "papel": "chefe"}).status_code == 400
    con = modulos.MODULOS["conectores"]  # cota de 2 fontes para o teste
    monkeypatch.setitem(modulos.MODULOS, "conectores", dataclasses.replace(con, cotas=(modulos.Cota("fontes", 2, "total", "fontes conectadas"),)))
    assert _csv(c, adm, "segunda").status_code == 200
    r = _csv(c, adm, "terceira")
    assert r.status_code == 429 and "cota grátis" in r.json()["detail"]


def test_portal_monta_o_menu_pelo_me_e_fala_a_lingua_do_dono():
    """LST-62: a casca vem de /api/me (menu por módulo), Configurações ficam fora do uso diário, sem jargão na frente."""
    js = (RAIZ / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    assert 'api("/api/me")' in js and "me.menu.map" in js and "telaModulos" in js
    for velho in ("nova demanda", "abrir demanda", "aba-conta", "Nenhuma demanda"):
        assert velho not in js, velho
    assert 'type="file" accept' not in js.replace('class="so-leitor" type="file" accept', "")  # sem o botão nativo em inglês
    html = (RAIZ / "lastro" / "web" / "index.html").read_text(encoding="utf-8")
    assert ".menu-usuario[hidden] { display: none }" in html and "background: var(--ouro); color: var(--sobre-ouro)" in html


def test_analises_desligado_fecha_todas_as_leituras_da_demanda(portal):
    """LST-80 (SEG-07): com Análises desligado, nenhuma rota de demanda responde, nem as de leitura."""
    _, c, cab = portal
    adm, ges = cab("admin@acme"), cab("gestor@acme")
    fid = _csv(c, adm).json()["id"]
    did = c.post("/api/demandas", headers=ges, json={"pergunta": "Quanto cada vendedor vendeu?", "fontes": [fid]}).json()["id"]
    assert c.get(f"/api/demandas/{did}", headers=ges).status_code == 200
    assert c.put("/api/modulos/analises", headers=adm, json={"ligado": False}).status_code == 200
    rotas = ["/api/demandas", f"/api/demandas/{did}", f"/api/demandas/{did}/arquivo/pipeline", f"/api/demandas/{did}/painel",
             f"/api/demandas/{did}/dashboard", f"/api/demandas/{did}/painel/html", f"/api/demandas/{did}/conversa",
             f"/api/demandas/{did}/relatorio/powerbi", f"/api/demandas/{did}/relatorio/looker"]
    for quem in (adm, ges):
        abertas = {r: c.get(r, headers=quem).status_code for r in rotas}
        assert all(v == 403 for v in abertas.values()), abertas
    assert c.post(f"/api/demandas/{did}/pergunte", headers=adm, json={"pergunta": "x"}).status_code == 403
    assert c.post(f"/api/demandas/{did}/conversa", headers=adm, json={"pergunta": "x"}).status_code == 403
