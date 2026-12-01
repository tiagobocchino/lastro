"""LST-65: modelos do setor comércio e serviços e configuração livre com aviso de risco.

Os modelos rodam na base simulada (vendas e títulos) e na planilha de exemplo, e os totais batem com o gabarito
(pandas, com as mesmas regras) ou com o SQL escrito à mão. O grill confirma as regras (ADR 0011); a aprovação cria os
indicadores do modelo.
"""

from __future__ import annotations

import dataclasses
import importlib
import shutil

import duckdb
import pandas as pd
import pytest

from lastro import indicadores, modelos_setor, modulos
from lastro.config import RAIZ
from lastro.simulados import financeiro, vendas

FILTRO_ETL = ("valores_produtos > 0 AND CAST(data_criacao AS DATE) >= DATE '2024-01-01' "
              "AND NOT coalesce(regexp_matches(cliente_nome, '(?i)teste'), false) AND NOT coalesce(regexp_matches(projeto_nome, '(?i)teste'), false)")


def _colunas(caminho) -> list[dict]:
    con = duckdb.connect()
    try:
        con.execute(f"CREATE VIEW v AS SELECT * FROM read_csv_auto('{caminho}')")
        return modelos_setor.colunas_da_fonte(con, "v")
    finally:
        con.close()


@pytest.fixture(scope="module")
def bases(tmp_path_factory):
    d = tmp_path_factory.mktemp("bases")
    vb = vendas.gerar(semente=36, contratos_por_empresa=300)
    vendas.exportar(vb, d)
    tit = financeiro.gerar()
    financeiro.exportar(tit, d)
    shutil.copy(RAIZ / "exemplos" / "orcamentos.csv", d / "orcamentos.csv")
    return d, vb, tit


def test_propoe_so_os_modelos_que_cabem(bases):
    d, _, _ = bases
    orc = {m["id"]: m for m in modelos_setor.propor(_colunas(d / "orcamentos.csv"))}
    assert list(orc) == ["vendas"] and orc["vendas"]["colunas"]["valor da venda"] == "valor_vendido"
    assert orc["vendas"]["colunas"]["valor orçado"] == "valor_orcado" and "cliente" in orc["vendas"]["sem"]
    assert "Novos clientes" not in [i["nome"] for i in orc["vendas"]["indicadores"]]  # sem cliente, sem novos clientes
    con = {m["id"]: m for m in modelos_setor.propor(_colunas(d / "contratos.csv"))}
    assert list(con) == ["vendas"] and con["vendas"]["colunas"]["data do fechamento"] == "data_aprovacao"
    assert con["vendas"]["colunas"]["cliente"] == "cliente_nome" and len(con["vendas"]["indicadores"]) == 5
    tit = {m["id"]: m for m in modelos_setor.propor(_colunas(d / "titulos.csv"))}
    assert list(tit) == ["titulos"] and tit["titulos"]["colunas"]["vencimento"] == "vencimento"
    assert modelos_setor.propor(_colunas(d / "funcionarios.csv")) == []


@pytest.fixture
def plat(monkeypatch, tmp_path):
    from lastro.banco import BancoSqlite
    from lastro.config import carregar
    from lastro.servico import Plataforma

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    b = BancoSqlite(cfg.banco)
    b.criar_tenant("acme", "Acme")
    repo = b.repo("acme", "adm@acme", "admin")
    p = Plataforma(cfg, repo)

    def rodar(arquivo, modelo: str, respostas: dict[str, str]) -> tuple[dict, list[dict]]:
        dest = cfg.pasta_tenant("acme") / "fontes" / arquivo.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(arquivo, dest)
        fid = repo.adicionar_fonte(arquivo.stem, "arquivo", str(dest))
        d = p.abrir("adm@acme", modelos_setor.MODELOS[modelo].pergunta, [fid], sementes=modelos_setor.sementes(modelo, _colunas(dest)))
        grill = d["grill"]
        d = p.responder_grill(d["id"], "adm@acme", {"geral:revisor": "Rui"} | respostas)
        d = p.revisar(p.executar(d["id"], "adm@acme")["id"], "adm@acme", True, "ok")
        return d, grill

    return p, rodar


def _total(p, d, nome: str) -> float | None:
    """O indicador do modelo calculado no período total (para bater com o gabarito, que não corta por mês)."""
    ind = next(i for i in p.repo.indicadores() if i["nome"] == nome)
    return indicadores.recalcular(d, p.repo.fontes(d["fontes"]), p.pasta_demanda(d["id"]), ind | {"periodo": "total"})["valor"]


def test_modelo_de_vendas_na_base_simulada_bate_com_o_gabarito(bases, plat):
    d0, vb, _ = bases
    p, rodar = plat
    d, grill = rodar(d0 / "contratos.csv", "vendas", {"contratos:filtro": FILTRO_ETL, "contratos:chave": "id"})
    q = {g["id"]: g for g in grill}
    assert q["modelo:fechado"]["sugestao"] == "Aprovado" and "Perdido" in q["modelo:fechado"]["opcoes"]  # o grill pergunta a regra
    assert q["contratos:medida"]["sugestao"] == "valores_produtos" and q["contratos:data"]["sugestao"] == "data_criacao"
    nomes = [i["nome"] for i in p.repo.indicadores()]
    assert nomes == ["Faturamento", "Ticket médio", "Novos clientes", "Conversão (valor)", "Conversão (quantidade)"]
    assert all(i["origem"] == "modelo" and i["demanda_id"] == d["id"] for i in p.repo.indicadores())
    gab = vendas.gabarito(vb)
    cart = vendas.carteira(vb)
    aprov = cart[cart["status_nome"] == "Aprovado"]
    assert _total(p, d, "Faturamento") == pytest.approx(gab["vendido_total"])
    assert _total(p, d, "Conversão (valor)") == pytest.approx(gab["vendido_total"] / gab["orcado_total"])
    assert _total(p, d, "Conversão (quantidade)") == pytest.approx(len(aprov) / len(cart))
    assert _total(p, d, "Ticket médio") == pytest.approx(gab["vendido_total"] / len(aprov))
    assert _total(p, d, "Novos clientes") == aprov["cliente_nome"].str.strip().nunique()
    # o período do mês (o que a tela mostra) bate com o SQL à mão sobre a silver aprovada
    silver = p.pasta_demanda(d["id"]) / "gold" / "silver.parquet"
    con = duckdb.connect()
    F = (f"(SELECT *, coalesce(CAST(data_aprovacao AS DATE), CAST(data_criacao AS DATE)) AS dv FROM read_parquet('{silver}'))")
    ult = con.execute(f"SELECT max(dv) FROM {F} WHERE dv <= current_date").fetchone()[0]
    fat = con.execute(f"SELECT sum(valores_produtos) FROM {F} WHERE status_nome = 'Aprovado' "
                      f"AND dv >= date_trunc('month', DATE '{ult}') AND dv <= DATE '{ult}'").fetchone()[0]
    con.close()
    snap = p.repo.valores_indicador(next(i["id"] for i in p.repo.indicadores() if i["nome"] == "Faturamento"))[-1]
    assert snap["ate"] == ult.isoformat() and snap["valor"] == pytest.approx(fat or 0)


def test_modelo_de_vendas_na_planilha_de_exemplo(bases, plat):
    d0, _, _ = bases
    p, rodar = plat
    d, grill = rodar(d0 / "orcamentos.csv", "vendas", {})
    assert next(g for g in grill if g["id"] == "modelo:fechado")["sugestao"] == "Fechado"
    assert [i["nome"] for i in p.repo.indicadores()] == ["Faturamento", "Ticket médio", "Conversão (valor)", "Conversão (quantidade)"]
    df = pd.read_csv(d0 / "orcamentos.csv").drop_duplicates(subset=["contrato_id"], keep="last")
    fech = df[df["status"] == "Fechado"]
    assert _total(p, d, "Faturamento") == pytest.approx(fech["valor_vendido"].sum())
    assert _total(p, d, "Conversão (valor)") == pytest.approx(fech["valor_vendido"].sum() / df["valor_orcado"].sum())
    assert _total(p, d, "Ticket médio") == pytest.approx(fech["valor_vendido"].sum() / len(fech))


def test_modelo_de_titulos_na_base_simulada_bate_com_o_gabarito(bases, plat):
    d0, _, tit = bases
    p, rodar = plat
    _, grill = rodar(d0 / "titulos.csv", "titulos", {"titulos:chave": "titulo_id"})  # recorte: a sugestão do grill
    q = {g["id"]: g["sugestao"] for g in grill}
    assert (q["modelo:receber"], q["modelo:pagar"], q["titulos:data"]) == ("receber", "pagar", "vencimento")
    assert q["titulos:filtro"] == "nenhum"  # "pagar" na pergunta do modelo não vira recorte (achado no QA)
    gab = financeiro.gabarito(tit)
    vals = {i["nome"]: p.repo.valores_indicador(i["id"])[-1]["valor"] for i in p.repo.indicadores()}
    assert vals["Inadimplência"] == pytest.approx(gab["inadimplencia"])
    assert vals["Contas a pagar da semana"] == pytest.approx(gab["pagar_semana"])
    ind = next(i for i in p.repo.indicadores() if i["nome"] == "Inadimplência")
    assert ind["sentido"] == "menor" and ind["medida"]["formato"] == "pct"


def test_aprovar_respeita_a_cota_de_indicadores(bases, plat, monkeypatch):
    d0, _, _ = bases
    p, rodar = plat
    mod = modulos.MODULOS["indicadores"]
    monkeypatch.setitem(modulos.MODULOS, "indicadores", dataclasses.replace(mod, cotas=(modulos.Cota("indicadores", 2, "total", "indicadores ativos"),)))
    d, _ = rodar(d0 / "orcamentos.csv", "vendas", {})
    assert len(p.repo.indicadores()) == 2
    assert any(e["acao"] == "cota_indicadores" for e in p.repo.eventos(d["id"]))


def test_medida_livre_confere_colunas_e_escapa_valores(bases):
    d0, _, _ = bases
    cols = _colunas(d0 / "orcamentos.csv")
    with pytest.raises(ValueError, match="não tem a coluna"):
        modelos_setor.medida_livre(cols, "nada", "soma", None, None, None, "total", "x")
    with pytest.raises(ValueError, match="não é numérica"):
        modelos_setor.medida_livre(cols, "vendedor", "soma", None, None, None, "total", "x")
    with pytest.raises(ValueError, match="precisa de uma coluna de data"):
        modelos_setor.medida_livre(cols, "valor_vendido", "soma", None, None, None, "mes", "x")
    m = modelos_setor.medida_livre(cols, "valor_vendido", "soma", "data_orcamento", "status", "x' OR '1'='1", "total", "x")
    con = duckdb.connect()
    con.execute(f"CREATE VIEW f AS SELECT * FROM read_csv_auto('{d0 / 'orcamentos.csv'}')")
    assert indicadores.calcular(con, m, "total", fonte_view="f")["valor"] is None  # o valor vira texto, não SQL
    con.close()


@pytest.fixture
def portal(monkeypatch, tmp_path, bases):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    for t in ("acme", "outra"):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        for papel in ("admin", "gestor", "leitor"):
            modulo.banco.criar_usuario(t, f"{papel}@{t}", papel.title(), papel, "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def cab(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    return modulo, c, cab


def test_api_propoe_ao_conectar_e_abre_a_analise_do_modelo(portal, bases):
    d0, _, _ = bases
    _, c, cab = portal
    adm, ges = cab("admin@acme"), cab("gestor@acme")
    up = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", (d0 / "orcamentos.csv").read_bytes(), "text/csv")}).json()
    assert [m["id"] for m in up["modelos"]] == ["vendas"]
    tit = c.post("/api/fontes", headers=adm, files={"arquivo": ("titulos.csv", (d0 / "titulos.csv").read_bytes(), "text/csv")}).json()
    r = c.get(f"/api/modelos?fonte_id={up['id']}", headers=ges).json()
    assert r["setor"] == "Comércio e serviços" and r["modelos"][0]["id"] == "vendas" and any(x["nome"] == "status" for x in r["colunas"])
    assert c.get(f"/api/modelos?fonte_id={up['id']}", headers=cab("leitor@acme")).status_code == 403
    assert c.get(f"/api/modelos?fonte_id={up['id']}", headers=cab("admin@outra")).status_code == 404  # fonte de outra empresa
    assert c.post("/api/modelos/titulos/usar", headers=ges, json={"fonte_id": up["id"]}).status_code == 409  # não cabe
    d = c.post("/api/modelos/vendas/usar", headers=ges, json={"fonte_id": up["id"]})
    assert d.status_code == 200 and d.json()["status"] == "grill"
    det = c.get(f"/api/demandas/{d.json()['id']}", headers=ges).json()
    assert any(g["id"] == "modelo:fechado" for g in det["grill"])
    assert [m["id"] for m in c.get(f"/api/modelos?fonte_id={tit['id']}", headers=ges).json()["modelos"]] == ["titulos"]


def test_api_configuracao_livre_so_admin_com_aceite_no_rastro(portal, bases):
    d0, _, _ = bases
    modulo, c, cab = portal
    adm = cab("admin@acme")
    fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", (d0 / "orcamentos.csv").read_bytes(), "text/csv")}).json()["id"]
    novo = {"fonte_id": fid, "nome": "Vendido fechado", "coluna": "valor_vendido", "agregacao": "soma", "filtro_coluna": "status",
            "filtro_valor": "Fechado", "periodo": "total", "meta": 1, "sentido": "maior"}
    assert c.post("/api/indicadores/livre", headers=cab("gestor@acme"), json=novo | {"aceite": True}).status_code == 403
    r = c.post("/api/indicadores/livre", headers=adm, json=novo)
    assert r.status_code == 400 and "aviso de risco" in r.json()["detail"]
    assert c.post("/api/indicadores/livre", headers=adm, json=novo | {"aceite": True, "coluna": "vendedor"}).status_code == 400
    r = c.post("/api/indicadores/livre", headers=adm, json=novo | {"aceite": True})
    assert r.status_code == 200, r.text
    df = pd.read_csv(d0 / "orcamentos.csv")
    assert r.json()["origem"] == "livre" and r.json()["demanda_id"] is None
    assert r.json()["atual"]["valor"] == pytest.approx(df.loc[df["status"] == "Fechado", "valor_vendido"].sum())  # fonte crua, sem regra
    rastro = modulo.banco.con.execute("SELECT ator, detalhe FROM eventos WHERE tenant_id='acme' AND acao='aceitou_risco_config_livre'").fetchall()
    assert len(rastro) == 1 and rastro[0]["ator"] == "admin@acme" and "por sua conta e risco" in rastro[0]["detalhe"]
    lista = c.get("/api/indicadores", headers=adm).json()
    assert lista["pode_livre"] and "conta e risco" in lista["aviso_livre"]
    assert not c.get("/api/indicadores", headers=cab("gestor@acme")).json()["pode_livre"]
    iid = r.json()["id"]
    assert c.post(f"/api/indicadores/{iid}/recalcular", headers=adm).json()["atual"]["valor"] == r.json()["atual"]["valor"]
    assert c.get("/api/indicadores", headers=cab("admin@outra")).json()["indicadores"] == []


def test_portal_tem_modelos_e_configuracao_livre():
    js = (RAIZ / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    assert "modelos prontos" in js and "/api/modelos/${b.dataset.usar}/usar" in js and "/api/indicadores/livre" in js
    assert "Por sua conta e risco." in js and 'id="l-aceite"' in js and "data-ir-modelos" in js
