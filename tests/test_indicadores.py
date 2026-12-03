"""LST-64: indicadores com metas e alertas, recalculados com as regras aprovadas depois de cada carga.

O valor do indicador tem de bater com o SQL escrito à mão sobre os mesmos dados; o período "mes" segue as regras do
LST-58 (último dia com dado, mês anterior até o mesmo dia, limitado ao fim do mês).
"""

from __future__ import annotations

import importlib
import shutil

import duckdb
import pytest

from lastro import indicadores
from lastro.config import RAIZ

PERGUNTA = "Quanto foi orçado e vendido por vendedor?"
RESPOSTAS = {"geral:revisor": "Rui", "orcamentos:filtro": "", "orcamentos:medida": "valor_orcado"}


def test_calcular_mes_e_total_batem_com_sql():
    con = duckdb.connect()
    con.execute("CREATE TABLE fato AS SELECT * FROM (VALUES (DATE '2026-02-10', 5.0), (DATE '2026-02-28', 7.0), "
                "(DATE '2026-03-01', 1.0), (DATE '2026-03-31', 2.0), (DATE '2099-01-01', 500.0)) t(data, valor)")
    m = {"coluna": "valor", "agregacao": "soma", "nome": "Valor"}
    r = indicadores.calcular(con, m, "mes")  # a data no futuro não vira "hoje"; fevereiro vai até 28
    assert (r["valor"], r["anterior"], r["ate"]) == (3.0, 12.0, "2026-03-31") and r["variacao"] == pytest.approx(3 / 12 - 1)
    assert r["rotulo"] == "01 a 31/mar vs 01 a 28/fev"
    assert indicadores.calcular(con, m, "total")["valor"] == 515.0
    with pytest.raises(indicadores.IndicadorInvalido):
        indicadores.calcular(con, m, "ano")
    con.close()


def test_alertas_de_meta_e_de_piora_nos_dois_sentidos():
    calc = {"valor": 80.0, "variacao": -0.2}
    a = indicadores.alertas({"nome": "Vendas", "meta": 100.0, "sentido": "maior"}, calc)
    assert [x["tipo"] for x in a] == ["meta", "piora"] and "abaixo da meta" in a[0]["texto"] and "caiu 20%" in a[1]["texto"]
    assert indicadores.alertas({"nome": "Vendas", "meta": 50.0, "sentido": "maior"}, {"valor": 80.0, "variacao": -0.05}) == []
    custo = indicadores.alertas({"nome": "Custo", "meta": 50.0, "sentido": "menor"}, {"valor": 80.0, "variacao": 0.3})
    assert [x["tipo"] for x in custo] == ["meta", "piora"] and "acima da meta" in custo[0]["texto"] and "subiu 30%" in custo[1]["texto"]
    assert indicadores.alertas({"nome": "X", "meta": None, "sentido": "maior"}, {"valor": None, "variacao": None}) == []


@pytest.fixture
def aprovada(monkeypatch, tmp_path):
    """Uma análise aprovada sobre uma cópia da planilha de orçamentos (que o teste pode mudar, como uma carga)."""
    from lastro.banco import BancoSqlite
    from lastro.config import carregar
    from lastro.servico import Plataforma

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    b = BancoSqlite(cfg.banco)
    b.criar_tenant("acme", "Acme")
    repo = b.repo("acme", "adm@acme", "admin")
    dest = cfg.pasta_tenant("acme") / "fontes" / "orcamentos.csv"
    dest.parent.mkdir(parents=True)
    shutil.copy(RAIZ / "exemplos" / "orcamentos.csv", dest)
    fid = repo.adicionar_fonte("orcamentos", "arquivo", str(dest))
    p = Plataforma(cfg, repo)
    d = p.abrir("adm@acme", PERGUNTA, [fid])
    d = p.revisar(p.executar(p.responder_grill(d["id"], "adm@acme", RESPOSTAS)["id"], "adm@acme")["id"], "adm@acme", True, "ok")
    return p, d, dest, fid


def test_recalcula_com_as_regras_aprovadas_e_acompanha_a_carga(aprovada):
    p, d, dest, fid = aprovada
    medida = indicadores.medida_da_analise(d, None)
    assert medida == {"coluna": "valor_orcado", "agregacao": "soma", "nome": "Valor orçado", "formato": "moeda"}
    iid = p.repo.criar_indicador("Orçado", d["id"], medida, "total", 1e12, "maior", "adm@acme")
    snap = indicadores.atualizar(p, p.repo.indicador(iid))
    gold = p.pasta_demanda(d["id"]) / "gold" / "fato.parquet"
    con = duckdb.connect()
    esperado = con.execute(f"SELECT sum(valor_orcado) FROM read_parquet('{gold}')").fetchone()[0]
    con.close()
    assert snap["valor"] == pytest.approx(esperado) and [a["tipo"] for a in snap["alertas"]] == ["meta"]
    # uma carga nova acrescenta um orçamento: o indicador muda, o gold aprovado não
    linhas = dest.read_text(encoding="utf-8").splitlines()
    cab, ultima = linhas[0].split(","), linhas[1].split(",")
    nova = dict(zip(cab, ultima, strict=True)) | {"valor_orcado": "1000000", "contrato_id": "C99999"}  # contrato novo (a chave aprovada)
    dest.write_text("\n".join([*linhas, ",".join(nova[c] for c in cab)]) + "\n", encoding="utf-8")
    assert indicadores.atualizar_empresa(p, fid) == 1
    assert indicadores.atualizar_empresa(p, fid + 1000) == 0  # outra fonte: nada a recalcular
    hist = p.repo.valores_indicador(iid)
    assert len(hist) == 2 and hist[-1]["valor"] > hist[0]["valor"]
    con = duckdb.connect()
    assert con.execute(f"SELECT sum(valor_orcado) FROM read_parquet('{gold}')").fetchone()[0] == pytest.approx(esperado)
    con.close()


def test_periodo_mes_no_indicador_bate_com_sql_do_mes_ate_hoje(aprovada):
    p, d, _, _ = aprovada
    iid = p.repo.criar_indicador("Orçado no mês", d["id"], indicadores.medida_da_analise(d, None), "mes", None, "maior", "adm@acme")
    snap = indicadores.atualizar(p, p.repo.indicador(iid))
    gold = p.pasta_demanda(d["id"]) / "gold" / "fato.parquet"
    con = duckdb.connect()
    F = f"read_parquet('{gold}')"
    ult = con.execute(f"SELECT max(data) FROM {F} WHERE data <= current_date").fetchone()[0]
    atual, ant = con.execute(
        f"SELECT sum(valor_orcado) FILTER (WHERE data >= date_trunc('month', DATE '{ult}') AND data <= DATE '{ult}'), "
        f"sum(valor_orcado) FILTER (WHERE data >= date_trunc('month', DATE '{ult}') - INTERVAL 1 MONTH "
        f"AND data <= DATE '{ult}' - INTERVAL 1 MONTH) FROM {F}").fetchone()
    con.close()
    assert snap["ate"] == ult.isoformat() and snap["valor"] == pytest.approx(atual or 0)
    assert snap["anterior"] == (pytest.approx(ant) if ant else None)


def test_erro_de_calculo_vira_aviso_no_historico(aprovada):
    p, d, dest, _ = aprovada
    iid = p.repo.criar_indicador("Quebrado", d["id"], {"coluna": "nao_existe", "agregacao": "soma", "nome": "X"}, "total", None, "maior", "a")
    dest.unlink()  # a fonte sumiu
    snap = indicadores.atualizar(p, p.repo.indicador(iid))
    assert snap["valor"] is None and snap["alertas"][0]["tipo"] == "erro"
    assert p.repo.valores_indicador(iid)[-1]["alertas"][0]["tipo"] == "erro"


@pytest.fixture
def portal(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from lastro.servico import Plataforma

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

    adm = cab("admin@acme")
    fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", (RAIZ / "exemplos" / "orcamentos.csv").read_bytes(), "text/csv")}).json()["id"]
    p = Plataforma(modulo.cfg, modulo.banco.repo("acme", "admin@acme", "admin"))
    d = p.abrir("admin@acme", PERGUNTA, [fid])
    d = p.revisar(p.executar(p.responder_grill(d["id"], "admin@acme", RESPOSTAS)["id"], "admin@acme")["id"], "admin@acme", True, "ok")
    return c, cab, d


def test_api_cria_lista_recalcula_e_remove_com_papel_e_isolamento(portal):
    c, cab, d = portal
    adm, ges, lei = cab("admin@acme"), cab("gestor@acme"), cab("leitor@acme")
    lista = c.get("/api/indicadores", headers=ges).json()
    assert lista["pode_gerenciar"] and [a["id"] for a in lista["analises"]] == [d["id"]] and lista["cota"]["limite"] == 10
    novo = {"demanda_id": d["id"], "nome": "Orçado", "periodo": "total", "meta": 1, "sentido": "maior"}
    assert c.post("/api/indicadores", headers=lei, json=novo).status_code == 403  # leitor só vê
    assert c.post("/api/indicadores", headers=ges, json=novo | {"periodo": "ano"}).status_code == 400
    r = c.post("/api/indicadores", headers=ges, json=novo)
    assert r.status_code == 200 and r.json()["atual"]["valor"] > 1 and r.json()["atual"]["alertas"] == []
    iid = r.json()["id"]
    vista = c.get("/api/indicadores", headers=lei).json()
    assert not vista["pode_gerenciar"] and "analises" not in vista and vista["indicadores"][0]["nome"] == "Orçado"
    assert c.post(f"/api/indicadores/{iid}/recalcular", headers=ges).json()["historico"].__len__() == 2
    # outra empresa não vê nem mexe
    out = cab("admin@outra")
    assert c.get("/api/indicadores", headers=out).json()["indicadores"] == []
    assert c.post(f"/api/indicadores/{iid}/recalcular", headers=out).status_code == 404
    assert c.delete(f"/api/indicadores/{iid}", headers=out).status_code == 404
    assert c.post("/api/indicadores", headers=out, json=novo).status_code in (404, 409)
    # meta alta: o alerta aparece na tela inicial
    alto = c.post("/api/indicadores", headers=adm, json=novo | {"nome": "Meta alta", "meta": 1e15}).json()
    atencao = c.get("/api/inicio", headers=lei).json()["atencao"]
    assert any(a["tipo"] == "indicador" and a["alvo"] == alto["id"] and "abaixo da meta" in a["texto"] for a in atencao)
    assert c.delete(f"/api/indicadores/{iid}", headers=ges).status_code == 200
    assert [i["id"] for i in c.get("/api/indicadores", headers=ges).json()["indicadores"]] == [alto["id"]]


def test_portal_tem_a_tela_de_indicadores():
    js = (RAIZ / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    assert "indicadores: { lado: false" in js and "async function telaIndicadores" in js and 'api("/api/indicadores")' in js
    assert "ver de onde vem" in js and "confirmar remoção" in js


def test_banco_local_do_lst64_ganha_o_esquema_novo_sem_perder_nada(tmp_path):
    """LST-65: o SQLite criado no LST-64 (demanda_id obrigatório, sem origem) é refeito na abertura, com as linhas."""
    import sqlite3

    from lastro.banco import BancoSqlite

    arq = tmp_path / "lastro.db"
    con = sqlite3.connect(arq)
    con.executescript("""
        CREATE TABLE tenants (id TEXT PRIMARY KEY, nome TEXT);
        CREATE TABLE indicadores (id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL, demanda_id INTEGER NOT NULL,
          medida TEXT NOT NULL, periodo TEXT NOT NULL, meta REAL, sentido TEXT NOT NULL DEFAULT 'maior', ativo INTEGER NOT NULL DEFAULT 1,
          criado_por TEXT NOT NULL, criado_em REAL NOT NULL);
        INSERT INTO tenants VALUES ('acme', 'Acme');
        INSERT INTO indicadores VALUES (7, 'acme', 'Vendas', 3, '{}', 'mes', 10, 'maior', 1, 'a', 1.0);
    """)
    con.commit()
    con.close()
    r = BancoSqlite(arq).repo("acme", "a@acme", "admin")
    assert r.indicador(7)["origem"] == "analise" and r.indicador(7)["demanda_id"] == 3
    novo = r.criar_indicador("Livre", None, {"expr": "1"}, "total", None, "maior", "a", origem="livre", fonte_id=1)
    assert r.indicador(novo)["demanda_id"] is None and novo > 7
