"""LST-67 pela API: módulo ligado pelo admin, papéis, importação com prévia, indicadores prontos e Início."""

from __future__ import annotations

import importlib
from datetime import date, timedelta

import pytest

CSV = (
    "Razão Social;CNPJ;E-mail;Celular;Segmento\n"
    "Padaria Sol;11.222.333/0001-44;sol@padaria.com;61 9999-0000;Varejo\n"
    "Padaria Sol (de novo);11222333000144;;;Varejo\n"
    "Clínica Vida;;vida@clinica.com;;Saúde\n"
    ";;sem@nome.com;;\n"
    "Hotel Central;;nao-e-email;;Turismo\n"
)


@pytest.fixture
def portal(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    for t in ("acme", "outra"):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        for papel, nome in (("admin", "adm"), ("gestor", "gi"), ("operador", "ana"), ("operador", "beto"), ("leitor", "lei")):
            modulo.banco.criar_usuario(t, f"{nome}@{t}", nome.title(), papel, "senha-longa-de-teste")
    c = TestClient(modulo.app)
    tokens: dict[str, dict] = {}

    def cab(email: str) -> dict:
        if email not in tokens:
            tokens[email] = {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}
        return tokens[email]

    for t in ("acme", "outra"):
        assert c.put("/api/modulos/crm", headers=cab(f"adm@{t}"), json={"ligado": True}).status_code == 200
    return modulo, c, cab


def test_modulo_desligado_e_papeis(portal, monkeypatch, tmp_path):
    _, c, cab = portal
    assert c.get("/api/crm", headers=cab("lei@acme")).status_code == 403  # leitor não usa o CRM
    c.put("/api/modulos/crm", headers=cab("adm@outra"), json={"ligado": False})
    assert c.get("/api/crm", headers=cab("ana@outra")).status_code == 403
    me = c.get("/api/me", headers=cab("ana@acme")).json()
    assert "crm" in me["modulos"] and "configurar" not in me["modulos"]["crm"]
    d = c.get("/api/crm", headers=cab("ana@acme")).json()  # o 1º acesso de um operador já tem o funil padrão
    assert [e["nome"] for e in d["etapas"]][:2] == ["Novo", "Qualificado"] and d["pode_configurar"] is False and d["equipe"] == []
    assert c.put("/api/crm/etapas", headers=cab("ana@acme"), json=[{"nome": "x"}]).status_code == 403
    assert {u["email"] for u in c.get("/api/crm", headers=cab("gi@acme")).json()["equipe"]} == {"adm@acme", "gi@acme", "ana@acme", "beto@acme"}


def test_fluxo_cliente_oportunidade_kanban_e_isolamento(portal):
    _, c, cab = portal
    cli = c.post("/api/crm/clientes", headers=cab("ana@acme"), json={"nome": "Padaria Sol", "documento": "11.222.333/0001-44"}).json()
    assert cli["responsavel"] == "ana@acme"
    dup = c.post("/api/crm/clientes", headers=cab("beto@acme"), json={"nome": "Outra Padaria", "documento": "11222333000144"})
    assert dup.status_code == 409 and "Padaria Sol" in dup.json()["detail"]  # avisa repetido mesmo sem ver o cliente
    assert c.get(f"/api/crm/clientes/{cli['id']}", headers=cab("beto@acme")).status_code == 404
    assert c.get(f"/api/crm/clientes/{cli['id']}", headers=cab("adm@outra")).status_code == 404
    op = c.post("/api/crm/oportunidades", headers=cab("ana@acme"), json={"cliente_id": cli["id"], "titulo": "Pães", "valor": 1200}).json()
    etapas = {e["nome"]: e["id"] for e in c.get("/api/crm", headers=cab("ana@acme")).json()["etapas"]}
    r = c.post(f"/api/crm/oportunidades/{op['id']}/mover", headers=cab("ana@acme"), json={"etapa_id": etapas["Perdido"]})
    assert r.status_code == 400 and "motivo" in r.json()["detail"]
    motivo = c.get("/api/crm", headers=cab("ana@acme")).json()["motivos"][0]["id"]
    r = c.post(f"/api/crm/oportunidades/{op['id']}/mover", headers=cab("ana@acme"), json={"etapa_id": etapas["Perdido"], "motivo_id": motivo})
    assert r.json()["status"] == "perdida"
    assert c.post(f"/api/crm/oportunidades/{op['id']}/mover", headers=cab("beto@acme"), json={"etapa_id": etapas["Novo"]}).status_code == 404
    assert [o["titulo"] for o in c.get("/api/crm/oportunidades", headers=cab("gi@acme")).json()] == ["Pães"]
    assert c.get("/api/crm/oportunidades", headers=cab("beto@acme")).json() == []
    c.post(f"/api/crm/clientes/{cli['id']}/contatos", headers=cab("ana@acme"), json={"nome": "Rita", "cargo": "compras"})
    assert c.get(f"/api/crm/clientes/{cli['id']}", headers=cab("ana@acme")).json()["contatos"][0]["nome"] == "Rita"


def test_importacao_com_previa_e_repetidos(portal):
    _, c, cab = portal
    seg = c.post("/api/crm/campos", headers=cab("gi@acme"), json={"entidade": "cliente", "nome": "Segmento", "tipo": "lista",
                                                                   "opcoes": ["Varejo", "Saúde", "Turismo"]}).json()[0]["id"]
    c.post("/api/crm/clientes", headers=cab("adm@acme"), json={"nome": "Já existia", "email": "vida@clinica.com"})
    r = c.post("/api/crm/importar/previa", headers=cab("ana@acme"), files={"arquivo": ("clientes.csv", CSV.encode(), "text/csv")}).json()
    assert r["mapa"] == {"Razão Social": "nome", "CNPJ": "documento", "E-mail": "email", "Celular": "telefone", "Segmento": f"campo:{seg}"}
    p = r["previa"]
    assert (p["total"], p["validos"], p["n_repetidos"], p["n_erros"]) == (5, 1, 2, 2)  # 2º Padaria Sol e Clínica Vida são repetidos
    assert {e["linha"] for e in p["erros"]} == {5, 6} and p["amostra"][0]["nome"] == "Padaria Sol"
    assert c.post(f"/api/crm/importar/{r['token']}", headers=cab("beto@acme"), json={"mapa": r["mapa"]}).status_code == 404  # é da Ana
    out = c.post(f"/api/crm/importar/{r['token']}", headers=cab("ana@acme"), json={"mapa": r["mapa"]}).json()
    assert (out["criados"], out["n_repetidos"], out["n_erros"]) == (1, 2, 2)
    novo = c.get("/api/crm/clientes", headers=cab("ana@acme")).json()
    assert [(x["nome"], x["documento"], x["campos"][str(seg)]) for x in novo] == [("Padaria Sol", "11222333000144", "Varejo")]
    assert c.post(f"/api/crm/importar/{r['token']}", headers=cab("ana@acme"), json={"mapa": r["mapa"]}).status_code == 404  # usada
    sem_nome = c.post("/api/crm/importar/previa", headers=cab("ana@acme"), files={"arquivo": ("x.csv", b"a;b\n1;2\n", "text/csv")}).json()
    assert sem_nome["previa"] is None and sem_nome["mapa"] == {}
    assert c.post("/api/crm/importar/previa", headers=cab("ana@acme"), files={"arquivo": ("x.txt", b"oi", "text/plain")}).status_code == 400


def test_cota_do_crm_na_api(portal, monkeypatch):
    from lastro import crm

    _, c, cab = portal
    monkeypatch.setattr(crm, "COTA_CLIENTES", 1)
    assert c.post("/api/crm/clientes", headers=cab("ana@acme"), json={"nome": "A"}).status_code == 200
    r = c.post("/api/crm/clientes", headers=cab("beto@acme"), json={"nome": "B"})
    assert r.status_code == 429 and "cota" in r.json()["detail"]
    mods = {m["id"]: m for m in c.get("/api/modulos", headers=cab("adm@acme")).json()["modulos"]}
    assert mods["crm"]["cotas"][0]["usado"] == 1 and mods["conectores"]["cotas"][0]["usado"] == 0  # o instantâneo não gasta fonte


def test_indicadores_prontos_do_crm(portal):
    modulo, c, cab = portal
    cli = c.post("/api/crm/clientes", headers=cab("gi@acme"), json={"nome": "Hotel"}).json()
    etapas = {e["nome"]: e["id"] for e in c.get("/api/crm", headers=cab("gi@acme")).json()["etapas"]}
    motivo = c.get("/api/crm", headers=cab("gi@acme")).json()["motivos"][0]["id"]
    ops = [c.post("/api/crm/oportunidades", headers=cab("gi@acme"), json={"cliente_id": cli["id"], "titulo": f"o{i}", "valor": v}).json()["id"]
           for i, v in enumerate((1000, 500, 300))]
    c.post(f"/api/crm/oportunidades/{ops[0]}/mover", headers=cab("gi@acme"), json={"etapa_id": etapas["Ganho"]})
    c.post(f"/api/crm/oportunidades/{ops[1]}/mover", headers=cab("gi@acme"), json={"etapa_id": etapas["Perdido"], "motivo_id": motivo})
    pr = c.get("/api/crm/indicadores", headers=cab("gi@acme")).json()
    assert [p["chave"] for p in pr["prontos"]] == ["ganho_mes", "aberto_funil", "conversao", "novos_clientes"] and pr["pode_ativar"]
    assert c.post("/api/crm/indicadores/ganho_mes", headers=cab("ana@acme")).status_code == 403  # operador não mexe em indicadores
    for k in ("ganho_mes", "aberto_funil", "conversao", "novos_clientes"):
        assert c.post(f"/api/crm/indicadores/{k}", headers=cab("gi@acme")).status_code == 200
    assert c.post("/api/crm/indicadores/ganho_mes", headers=cab("gi@acme")).status_code == 400  # já ativo
    vals = {i["nome"]: i["atual"]["valor"] for i in c.get("/api/indicadores", headers=cab("gi@acme")).json()["indicadores"]}
    assert vals == {"Valor ganho no mês": 1000.0, "Valor em aberto no funil": 300.0, "Taxa de conversão": 0.5, "Novos clientes no mês": 1.0}
    c.post(f"/api/crm/oportunidades/{ops[2]}/mover", headers=cab("gi@acme"), json={"etapa_id": etapas["Ganho"]})  # recalcula sozinho
    vals = {i["nome"]: i["atual"]["valor"] for i in c.get("/api/indicadores", headers=cab("gi@acme")).json()["indicadores"]}
    assert vals["Valor ganho no mês"] == 1300.0 and vals["Valor em aberto no funil"] == 0.0 and vals["Taxa de conversão"] == pytest.approx(2 / 3)
    fontes = {f["nome"] for f in modulo.banco.repo("acme").fontes()}
    assert {"crm_oportunidades", "crm_clientes"} <= fontes and not modulo.banco.repo("outra").fontes()


def test_atividades_no_inicio_do_responsavel(portal):
    _, c, cab = portal
    cli = c.post("/api/crm/clientes", headers=cab("ana@acme"), json={"nome": "Oficina"}).json()
    ontem = (date.today() - timedelta(days=1)).isoformat()  # noqa: DTZ011
    a = c.post("/api/crm/atividades", headers=cab("ana@acme"), json={"tipo": "ligacao", "descricao": "retornar", "prazo": ontem, "cliente_id": cli["id"]}).json()
    item = next(x for x in c.get("/api/inicio", headers=cab("ana@acme")).json()["atencao"] if "CRM" in x["texto"])
    assert (item["rota"], item["nivel"], item["alvo"]) == ("crm", "erro", "atividades")
    assert not [x for x in c.get("/api/inicio", headers=cab("gi@acme")).json()["atencao"] if "CRM" in x["texto"]]
    c.post(f"/api/crm/atividades/{a['id']}/concluir", headers=cab("ana@acme"), json={"feita": True})
    assert not [x for x in c.get("/api/inicio", headers=cab("ana@acme")).json()["atencao"] if "CRM" in x["texto"]]
