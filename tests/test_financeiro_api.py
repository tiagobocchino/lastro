"""LST-69 pela API: módulo e papéis, lançamentos, baixa, fluxo, DRE, fechamento, modo ERP, importação e indicadores."""

from __future__ import annotations

import importlib
from datetime import date, timedelta

import pytest

HOJE = date.today()  # noqa: DTZ011  (data local do servidor, como o CRM)
MES = HOJE.isoformat()[:7]


def _d(dias: int) -> str:
    return (HOJE + timedelta(days=dias)).isoformat()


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
        assert c.put("/api/modulos/financeiro", headers=cab(f"adm@{t}"), json={"ligado": True}).status_code == 200
    return modulo, c, cab


def test_papeis_e_modulo(portal):
    _, c, cab = portal
    for quem in ("ana@acme", "nina@acme", "lei@acme"):
        assert c.get("/api/financeiro", headers=cab(quem)).status_code == 403
    gi = c.get("/api/financeiro", headers=cab("gi@acme")).json()
    assert gi["pode_configurar"] is False and gi["cota"] == 300 and gi["origem"] == "lastro"
    assert "financeiro" in c.get("/api/me", headers=cab("gi@acme")).json()["modulos"]
    assert c.post("/api/financeiro/plano", headers=cab("gi@acme"), json={"escolha": "servicos"}).status_code == 403
    assert c.put("/api/financeiro/config", headers=cab("gi@acme"), json={"saldo_inicial": 1}).status_code == 403
    c.put("/api/modulos/financeiro", headers=cab("adm@outra"), json={"ligado": False})
    assert c.get("/api/financeiro", headers=cab("adm@outra")).status_code == 403


def test_lancar_baixar_fluxo_dre_e_isolamento(portal):
    _, c, cab = portal
    adm, gi = cab("adm@acme"), cab("gi@acme")
    cats = {x["nome"]: x["id"] for x in c.post("/api/financeiro/plano", headers=adm, json={"escolha": "servicos"}).json()}
    c.put("/api/financeiro/config", headers=adm, json={"saldo_inicial": 1000, "saldo_data": _d(-60)})
    r = c.post("/api/financeiro/contas", headers=gi, json={"tipo": "receber", "descricao": "Projeto", "vencimento": _d(-5), "valor": "3.000,00",
                                                           "categoria_id": cats["Serviços prestados"]})
    assert r.status_code == 200
    rid = r.json()["ids"][0]
    ids = c.post("/api/financeiro/contas", headers=gi, json={"tipo": "pagar", "descricao": "Aluguel", "vencimento": _d(3), "valor": 800,
                                                             "categoria_id": cats["Aluguel e condomínio"], "repeticao": "mensal"}).json()["ids"]
    assert len(ids) == 12
    assert c.post("/api/financeiro/contas", headers=gi, json={"tipo": "pagar", "descricao": "x", "vencimento": "ontem", "valor": 1}).status_code == 400
    ini = c.get("/api/financeiro", headers=gi).json()
    assert ini["resumo"]["receber_vencido"] == 3000 and ini["resumo"]["pagar_semana"] == 800 and ini["uso"] == 13
    b = c.post(f"/api/financeiro/contas/{rid}/baixa", headers=gi, json={"pago_em": _d(-1), "valor_pago": "2.950"})
    assert b.status_code == 200 and b.json()["situacao"] == "quitada"
    assert c.get("/api/financeiro", headers=gi).json()["resumo"]["saldo_hoje"] == 3950
    assert c.get("/api/financeiro/contas?filtro=quitadas", headers=gi).json()["total"] == 1
    assert c.get("/api/financeiro/contas?tipo=pagar&busca=alug", headers=gi).json()["total"] == 12
    assert c.get("/api/financeiro/contas?filtro=nada", headers=gi).status_code == 400
    fl = c.get("/api/financeiro/fluxo?periodo=semana", headers=gi).json()
    assert len(fl["linhas"]) == 13 and fl["saldo_hoje"] == 3950
    assert c.get("/api/financeiro/fluxo?periodo=ano", headers=gi).status_code == 400
    dre = c.get(f"/api/financeiro/dre?mes={_d(-5)[:7]}", headers=gi).json()
    assert next(g for g in dre["grupos"] if g["grupo"] == "receita_bruta")["total"] == 2950
    assert c.get("/api/financeiro/dre?mes=2026-13", headers=gi).status_code == 400
    assert c.get("/api/financeiro/contas", headers=cab("adm@outra")).json()["total"] == 0
    assert c.post(f"/api/financeiro/contas/{rid}/estorno", headers=cab("adm@outra")).status_code == 404
    can = c.post(f"/api/financeiro/contas/{ids[2]}/cancelar", headers=gi, json={"serie": True}).json()
    assert can["canceladas"] == 10


def test_fechamento_trava_reabre_com_motivo_e_rastro(portal):
    mod, c, cab = portal
    adm, gi = cab("adm@acme"), cab("gi@acme")
    cid = c.post("/api/financeiro/contas", headers=gi, json={"tipo": "pagar", "descricao": "Energia", "vencimento": MES + "-01", "valor": 200}).json()["ids"][0]
    f = c.get(f"/api/financeiro/fechamento?mes={MES}", headers=gi).json()
    assert not f["fechado"] and f["pendencias"][0]["motivos"] == ["em aberto", "sem categoria"] and f["pode_fechar"] is False
    assert c.post(f"/api/financeiro/fechamento/{MES}", headers=gi).status_code == 403
    f = c.post(f"/api/financeiro/fechamento/{MES}", headers=adm).json()
    assert f["fechado"] and f["retrato"]["dre"]["resultado"] == -200 and f["pendencias"] == []
    assert c.post(f"/api/financeiro/contas/{cid}/baixa", headers=gi, json={"pago_em": MES + "-02"}).status_code == 409
    assert c.post(f"/api/financeiro/fechamento/{MES}/reabrir", headers=adm, json={}).status_code == 400  # sem motivo
    r = c.post(f"/api/financeiro/fechamento/{MES}/reabrir", headers=adm, json={"motivo": "faltou a nota da energia"})
    assert r.status_code == 200 and not r.json()["fechado"]
    acoes = {r["acao"]: r["detalhe"] for r in mod.banco.con.execute("SELECT acao, detalhe FROM eventos WHERE tenant_id='acme'").fetchall()}
    assert "fin_fechou_mes" in acoes and "faltou a nota da energia" in acoes["fin_reabriu_mes"]


def test_modo_erp_so_leitura_com_omie(portal, tmp_path):
    mod, c, cab = portal
    adm = cab("adm@acme")
    csv = tmp_path / "omie_contas_receber.csv"
    csv.write_text("codigo_lancamento_omie,data_vencimento,valor_documento,status_titulo,codigo_categoria\n"
                   f"1,{date.fromisoformat(_d(-10)).strftime('%d/%m/%Y')},1000.00,RECEBIDO,1.01.01\n"
                   f"2,{date.fromisoformat(_d(10)).strftime('%d/%m/%Y')},500.00,A VENCER,1.01.01\n"
                   f"3,{date.fromisoformat(_d(10)).strftime('%d/%m/%Y')},70.00,CANCELADO,1.01.01\n", encoding="utf-8")
    fid = mod.banco.repo("acme", "adm@acme", "admin").adicionar_fonte("omie_contas_receber", "arquivo", str(csv))
    assert any(f["id"] == fid for f in c.get("/api/financeiro/erp", headers=adm).json()["fontes"])
    prop = c.get(f"/api/financeiro/erp/{fid}", headers=adm).json()
    assert prop["tipo"] == "receber" and prop["mapa"]["vencimento"] == "data_vencimento"
    assert prop["situacoes"] == {"quitada": ["RECEBIDO"], "cancelada": ["CANCELADO"]}
    erp = {"fontes": [{"id": fid, "tipo": prop["tipo"], "mapa": prop["mapa"], "situacoes": prop["situacoes"]}]}
    assert c.put("/api/financeiro/config", headers=adm, json={"origem": "erp", "erp": {"fontes": [{"id": 999, "tipo": "receber", "mapa": {}}]}}).status_code == 400
    assert c.put("/api/financeiro/config", headers=adm, json={"origem": "erp", "erp": erp}).status_code == 200
    contas = c.get("/api/financeiro/contas?filtro=todas", headers=adm).json()["contas"]
    assert [x["situacao"] for x in contas] == ["quitada", "aberta", "cancelada"]
    assert c.get("/api/financeiro", headers=adm).json()["resumo"]["saldo_hoje"] == 1000
    r = c.post("/api/financeiro/contas", headers=adm, json={"tipo": "pagar", "descricao": "x", "vencimento": _d(1), "valor": 1})
    assert r.status_code == 409 and "ERP" in r.json()["detail"]
    assert c.get(f"/api/financeiro/fechamento?mes={_d(-10)[:7]}", headers=adm).json()["retrato"]["dre"]["resultado"] >= 1000
    # a carga do conector republica o Financeiro
    from lastro import financeiro_fonte
    assert financeiro_fonte.depois_da_carga(mod.banco, mod.cfg, "acme", fid) is True
    assert financeiro_fonte.depois_da_carga(mod.banco, mod.cfg, "acme", fid + 1000) is False


def test_importar_planilha(portal):
    _, c, cab = portal
    gi = cab("gi@acme")
    csv = ("Tipo;Descrição;Fornecedor;Vencimento;Valor;Pagamento\n"
           f"pagar;Internet;Operadora;{_d(5)};199,90;\n"
           f"receber;Venda;Cliente A;{_d(-2)};1.000,00;{_d(-1)}\n"
           "talvez;?;;2026-01-01;1;\n").encode()
    r = c.post("/api/financeiro/importar/previa", headers=gi, files={"arquivo": ("contas.csv", csv, "text/csv")})
    assert r.status_code == 200
    j = r.json()
    assert j["previa"]["validos"] == 2 and j["previa"]["n_erros"] == 1
    out = c.post(f"/api/financeiro/importar/{j['token']}", headers=gi, json={"mapa": j["mapa"]}).json()
    assert out["criadas"] == 2
    assert c.get("/api/financeiro/contas?filtro=quitadas", headers=gi).json()["total"] == 1
    assert c.post(f"/api/financeiro/importar/{j['token']}", headers=gi, json={"mapa": j["mapa"]}).status_code == 404  # usada uma vez


def test_indicadores_prontos_e_fonte_em_analises(portal):
    mod, c, cab = portal
    gi = cab("gi@acme")
    c.post("/api/financeiro/contas", headers=gi, json={"tipo": "receber", "descricao": "Venda", "vencimento": _d(-3), "valor": 900})
    c.post("/api/financeiro/contas", headers=gi, json={"tipo": "pagar", "descricao": "Compra", "vencimento": _d(10), "valor": 400})
    pr = c.get("/api/financeiro/indicadores", headers=gi).json()
    assert [p["chave"] for p in pr["prontos"]] == ["saldo_30", "receber_vencido", "resultado_mes", "despesas_mes"] and pr["pode_ativar"]
    for chave in ("saldo_30", "receber_vencido"):
        assert c.post(f"/api/financeiro/indicadores/{chave}", headers=gi).status_code == 200
    assert c.post("/api/financeiro/indicadores/saldo_30", headers=gi).status_code == 400  # já ativo
    inds = {i["nome"]: i["atual"]["valor"] for i in c.get("/api/indicadores", headers=gi).json()["indicadores"]}
    assert inds["Saldo projetado em 30 dias"] == 500 and inds["A receber vencido"] == 900
    fontes = {f["nome"] for f in mod.banco.repo("acme", "adm@acme", "admin").fontes()}
    assert "fin_contas" in fontes and mod.banco.repo("acme", "adm@acme", "admin").uso_cota()["fontes"] == 0  # fora da cota
    # baixa recalcula o indicador
    cid = next(x["id"] for x in c.get("/api/financeiro/contas?tipo=receber", headers=gi).json()["contas"])
    c.post(f"/api/financeiro/contas/{cid}/baixa", headers=gi, json={"pago_em": _d(0)})
    inds = {i["nome"]: i["atual"]["valor"] for i in c.get("/api/indicadores", headers=gi).json()["indicadores"]}
    assert inds["A receber vencido"] == 0 and inds["Saldo projetado em 30 dias"] == 500
