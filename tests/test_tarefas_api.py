"""LST-68 pela API e pelo e-mail: módulo ligado, papéis, "criar ação" de alerta, análise e CRM, Início e lembretes."""

from __future__ import annotations

import importlib
from datetime import date, datetime, timedelta

import pytest

from lastro import emails
from lastro.banco import BancoSqlite

HOJE = date.today()  # noqa: DTZ011  (data local do servidor, como o CRM)
ONTEM, AMANHA = (HOJE - timedelta(days=1)).isoformat(), (HOJE + timedelta(days=1)).isoformat()


@pytest.fixture
def portal(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    for t in ("acme", "outra"):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        for papel, nome in (("admin", "adm"), ("gestor", "gi"), ("operador", "ana"), ("analista", "nina"), ("leitor", "lei")):
            modulo.banco.criar_usuario(t, f"{nome}@{t}", nome.title(), papel, "senha-longa-de-teste")
    c = TestClient(modulo.app)
    tokens: dict[str, dict] = {}

    def cab(email: str) -> dict:
        if email not in tokens:
            tokens[email] = {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}
        return tokens[email]

    for t in ("acme", "outra"):
        assert c.put("/api/modulos/tarefas", headers=cab(f"adm@{t}"), json={"ligado": True}).status_code == 200
    return modulo, c, cab


def test_papeis_listas_e_isolamento(portal):
    _, c, cab = portal
    adm, ana, lei = cab("adm@acme"), cab("ana@acme"), cab("lei@acme")
    r = c.post("/api/tarefas", headers=adm, json={"titulo": "Conferir estoque", "prazo": ONTEM, "responsavel": "lei@acme"})
    assert r.status_code == 200 and r.json()["situacao"] == "a_fazer"
    tid = r.json()["id"]
    assert c.post("/api/tarefas", headers=ana, json={"titulo": "x", "prazo": AMANHA, "responsavel": "lei@acme"}).status_code == 403
    assert c.post("/api/tarefas", headers=ana, json={"titulo": "Ligar", "prazo": AMANHA}).status_code == 200
    assert c.post("/api/tarefas", headers=lei, json={"titulo": "x", "prazo": AMANHA}).status_code == 403  # leitor não cria
    d = c.get("/api/tarefas", headers=lei).json()
    assert [t["id"] for t in d["tarefas"]] == [tid] and d["pode_criar"] is False and d["equipe"] == []
    assert c.get("/api/tarefas?filtro=equipe", headers=ana).status_code == 403
    assert len(c.get("/api/tarefas?filtro=equipe", headers=cab("gi@acme")).json()["tarefas"]) == 2
    assert c.post(f"/api/tarefas/{tid}/situacao", headers=lei, json={"situacao": "fazendo"}).json()["tarefa"]["situacao"] == "fazendo"
    assert c.post(f"/api/tarefas/{tid}/situacao", headers=ana, json={"situacao": "feita"}).status_code == 404  # não é dela
    assert c.put(f"/api/tarefas/{tid}", headers=lei, json={"titulo": "outro"}).status_code == 403
    ini = c.get("/api/inicio", headers=lei).json()["atencao"]
    assert any(a["tipo"] == "tarefas" and a["rota"] == "tarefas" and a["nivel"] == "erro" for a in ini)
    assert c.get("/api/tarefas", headers=cab("adm@outra")).json()["tarefas"] == []
    c.put("/api/modulos/tarefas", headers=cab("adm@outra"), json={"ligado": False})
    assert c.get("/api/tarefas", headers=cab("adm@outra")).status_code == 403


def test_criar_acao_de_alerta_analise_e_crm(portal):
    modulo, c, cab = portal
    adm = cab("adm@acme")
    r = modulo.banco.repo("acme", "adm@acme", "admin")
    iid = r.criar_indicador("Faturamento", None, {"coluna": "valor", "agregacao": "soma", "nome": "Valor"}, "mes", 1000.0, "maior",
                            "adm@acme", origem="livre", fonte_id=1)
    r.gravar_valor_indicador(iid, {"valor": 10.0, "anterior": None, "variacao": None, "ate": HOJE.isoformat(), "rotulo": "x",
                                   "alertas": [{"tipo": "alerta", "texto": "Faturamento abaixo da meta"}], "em": 1.0})
    ini = c.get("/api/inicio", headers=adm).json()["atencao"]
    alerta = next(a for a in ini if a["alvo"] == iid)
    assert alerta["acao"] == {"origem": "indicador", "origem_id": iid}
    pre = c.get(f"/api/tarefas/acao?origem=indicador&origem_id={iid}", headers=adm).json()
    assert pre["titulo"] == "Agir sobre: Faturamento" and pre["responsavel"] == "adm@acme" and pre["descricao"] == "Faturamento abaixo da meta"
    assert pre["prazo"] == (HOJE + timedelta(days=7)).isoformat()
    t = c.post("/api/tarefas", headers=adm, json=pre).json()
    assert (t["origem"], t["origem_id"], t["origem_rotulo"]) == ("indicador", iid, "Faturamento")
    assert c.get("/api/tarefas/acao?origem=indicador&origem_id=999", headers=adm).status_code == 404
    assert c.get(f"/api/tarefas/acao?origem=indicador&origem_id={iid}", headers=cab("lei@acme")).status_code == 403  # leitor não cria
    # análise: só aprovada
    did = r.criar_demanda("adm@acme", "Quanto vendemos por vendedor?", [])
    assert c.get(f"/api/tarefas/acao?origem=analise&origem_id={did}", headers=adm).status_code == 404
    r.atualizar_demanda(did, status="aprovada")
    assert c.get(f"/api/tarefas/acao?origem=analise&origem_id={did}", headers=adm).json()["origem_rotulo"] == "Quanto vendemos por vendedor?"
    # CRM: precisa do módulo ligado e o operador só enxerga o cliente dele
    assert c.get("/api/tarefas/acao?origem=crm_cliente&origem_id=1", headers=adm).status_code == 403
    c.put("/api/modulos/crm", headers=adm, json={"ligado": True})
    cli = c.post("/api/crm/clientes", headers=cab("gi@acme"), json={"nome": "Padaria Sol"}).json()["id"]
    assert c.get(f"/api/tarefas/acao?origem=crm_cliente&origem_id={cli}", headers=cab("ana@acme")).status_code == 404
    pre = c.get(f"/api/tarefas/acao?origem=crm_cliente&origem_id={cli}", headers=cab("gi@acme")).json()
    assert pre["titulo"] == "Acompanhar: Padaria Sol"
    assert c.post("/api/tarefas", headers=adm, json={"titulo": "x", "prazo": AMANHA, "origem": "crm_cliente", "origem_id": 9999}).status_code == 404


def test_recorrente_e_cota_pela_api(portal, monkeypatch):
    from lastro import tarefas

    _, c, cab = portal
    ana = cab("nina@acme")  # analista cria para si
    tid = c.post("/api/tarefas", headers=ana, json={"titulo": "Relatório", "prazo": "2027-01-04", "recorrencia": "semanal"}).json()["id"]
    r = c.post(f"/api/tarefas/{tid}/situacao", headers=ana, json={"situacao": "feita"}).json()
    assert r["tarefa"]["situacao"] == "feita" and r["proxima"]
    assert c.get("/api/tarefas", headers=ana).json()["tarefas"][0]["prazo"] == "2027-01-11"
    assert c.post("/api/tarefas", headers=ana, json={"titulo": "y", "prazo": "amanhã"}).status_code == 400
    monkeypatch.setattr(tarefas, "COTA_ABERTAS", 1)
    r = c.post("/api/tarefas", headers=ana, json={"titulo": "y", "prazo": AMANHA})
    assert r.status_code == 429 and "cota" in r.json()["detail"]


# ---- e-mail: véspera e atrasadas no resumo -----------------------------------------------------

class BrevoFalsa:
    def __init__(self):
        self.enviados: list[dict] = []

    def __call__(self, corpo: dict) -> None:
        self.enviados.append(corpo)

    def para(self, email: str) -> list[dict]:
        return [x for x in self.enviados if x["to"][0]["email"] == email]


@pytest.fixture
def banco(tmp_path):
    b = BancoSqlite(tmp_path / "lastro.db")
    for t in ("acme", "outra"):
        b.criar_tenant(t, t.title())
        for papel in ("admin", "operador"):
            b.criar_usuario(t, f"{papel}@{t}", papel.title(), papel, "senha-longa-de-teste")
    b.repo("acme", "admin@acme", "admin").definir_modulo("tarefas", True, "admin@acme")
    return b


def test_lembrete_da_vespera_e_resumo_com_atrasadas(banco):
    agora = datetime(2026, 12, 3, 18, 17, tzinfo=emails.FUSO)  # quinta, 18h17
    adm = banco.tarefas("acme", "admin@acme", "admin")
    adm.criar({"titulo": "Pagar fornecedor", "prazo": "2026-12-04"})  # vence amanhã
    adm.criar({"titulo": "Conferir caixa", "prazo": "2026-12-01"})  # atrasada
    adm.criar({"titulo": "Do operador", "prazo": "2026-12-04", "responsavel": "operador@acme"})
    banco.repo("outra", "admin@outra", "admin")  # módulo desligado na outra: nada de tarefa por lá
    brevo = BrevoFalsa()
    emails.rodar(banco, "https://lastro.exemplo", "s" * 40, agora=agora, transporte=brevo)
    meus = brevo.para("admin@acme")
    assert [m["subject"] for m in meus] == ["Acme: uma tarefa vence amanhã"]  # semanal só na sexta; o lembrete sai hoje
    assert "Pagar fornecedor" in meus[0]["textContent"] and "Conferir caixa" not in meus[0]["textContent"]
    assert brevo.para("operador@acme") == []  # operador começa com alertas desligados
    emails.rodar(banco, "https://lastro.exemplo", "s" * 40, agora=agora + timedelta(hours=1), transporte=brevo)
    assert len(brevo.para("admin@acme")) == 1  # não repete
    antes = datetime(2026, 12, 3, 10, 17, tzinfo=emails.FUSO)
    adm.criar({"titulo": "Outra de amanhã", "prazo": "2026-12-04"})
    b2 = BrevoFalsa()
    emails.rodar(banco, "https://lastro.exemplo", "s" * 40, agora=antes, transporte=b2)
    assert b2.enviados == []  # o lembrete espera as 18h
    # resumo diário: sem indicador, mas com tarefa atrasada, o e-mail sai com a lista
    banco.repo("acme", "operador@acme", "operador").definir_preferencia_email("operador@acme", "diario", False)
    adm.criar({"titulo": "Atrasada do operador", "prazo": "2026-11-30", "responsavel": "operador@acme"})
    b3 = BrevoFalsa()
    emails.rodar(banco, "https://lastro.exemplo", "s" * 40, agora=agora, transporte=b3)
    op = b3.para("operador@acme")
    assert len(op) == 1 and "1 tarefa atrasada" in op[0]["subject"] and "Atrasada do operador" in op[0]["textContent"]
    assert "Do operador" not in op[0]["textContent"]  # a de amanhã não é atrasada, e o lembrete dele está desligado
