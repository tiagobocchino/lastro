"""LST-58: medidas calculadas no painel (conversão, variação mês a mês e mês até hoje).

Regras do grill do Tiago (01/12): conversão por valor (principal) e por quantidade; o mês é o do orçamento (coorte);
"hoje" é o último dia com dado; o mês anterior vai até o mesmo dia, limitado ao fim do mês; o mês corrente aparece
como parcial; vale no painel e no Power BI (mesma regra em DAX).
"""

from __future__ import annotations

import shutil

import duckdb
import pytest

from lastro import paineis, painel_html
from lastro.banco import BancoSqlite
from lastro.config import RAIZ, carregar
from lastro.servico import Plataforma
from tests.test_paineis import (
    demanda,  # noqa: F401  (fixture: demanda aprovada com gold real, só contratos fechados)
)


@pytest.fixture(scope="module")
def carteira(tmp_path_factory):
    """A carteira inteira (fechados, perdidos e em aberto): perdido e em aberto têm valor vendido 0."""
    mp = pytest.MonkeyPatch()
    mp.setenv("LASTRO_HOME", str(tmp_path_factory.mktemp("carteira")))
    cfg = carregar()
    b = BancoSqlite(cfg.banco)
    b.criar_tenant("acme", "Acme")
    repo = b.repo("acme", "adm@acme", "admin")
    dest = cfg.pasta_tenant("acme") / "fontes" / "orcamentos.csv"
    dest.parent.mkdir(parents=True)
    shutil.copy(RAIZ / "exemplos" / "orcamentos.csv", dest)
    fid = repo.adicionar_fonte("orcamentos", "arquivo", str(dest))
    p = Plataforma(cfg, repo)
    d = p.abrir("adm@acme", "Quanto foi orçado e vendido por vendedor?", [fid])
    respostas = {"geral:revisor": "Rui", "orcamentos:filtro": "", "orcamentos:medida": "valor_orcado"}
    d = p.revisar(p.executar(p.responder_grill(d["id"], "adm@acme", respostas)["id"], "adm@acme")["id"], "adm@acme", True, "ok")
    yield d, p.pasta_demanda(d["id"]) / "gold"
    mp.undo()


def _aplica(spec: dict, cat: dict, pedido: str) -> tuple[dict, str]:
    return paineis.mudar(spec, paineis.interpretar(pedido, spec, cat), cat)


def _sql(gold, consulta: str):
    con = duckdb.connect()
    try:
        return con.execute(consulta.replace("FATO", f"read_parquet('{gold / 'fato.parquet'}')")).fetchall()
    finally:
        con.close()


def test_pedidos_reais_dos_testadores_viram_medidas(carteira):
    """As quatro frases da demanda 19 (26/11), como o testador escreveu, com os erros de digitação."""
    d, gold = carteira
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec = paineis.inicial(d, gold)
    spec, frase = _aplica(spec, cat, "nova medida valor vendido dividido por valor orçado")
    razao = spec["medidas"][-1]
    assert razao["agregacao"] == "razao" and "divisão por zero" in frase
    assert {spec_m["coluna"] for spec_m in spec["medidas"] if spec_m["id"] in (razao["numerador"], razao["denominador"])} == {"valor_vendido", "valor_orcado"}
    spec, frase = _aplica(spec, cat, "adicione um gráfico de conversão mês a mês com valor vendido x valor orçado")
    v = spec["visuais"][-1]
    assert (v["tipo"], v.get("eixo"), v["medida"]) == ("linha", "ano_mes", razao["id"])  # reaproveita a razão
    spec, _ = _aplica(spec, cat, "adicione um gráfico de evoução mes a mes com o % de evolução")
    v = spec["visuais"][-1]
    assert (v["tipo"], v["eixo"], v["comparar"]) == ("linha", "ano_mes", "mes_anterior")
    spec, _ = _aplica(spec, cat, "Adicione os valores de evolulção mensal comparando os valores desse mês x valores do mês passado até o mesmo dia")
    v = spec["visuais"][-1]
    assert (v["tipo"], v["periodo"]) == ("kpi", "mes_ate_hoje") and "eixo" not in v
    with pytest.raises(paineis.PedidoInvalido, match="já existe no painel"):  # duplo clique não duplica
        _aplica(spec, cat, "compare este mês com o mês passado até o mesmo dia")
    with pytest.raises(paineis.PedidoInvalido, match="faz parte de uma razão"):
        paineis.mudar(spec, {"op": "remover_medida", "id": razao["numerador"]}, cat)
    assert "medida calculada" in str(pytest.raises(paineis.PedidoInvalido, paineis.interpretar, "mostre a taxa de churn", spec, cat).value)


def test_conversao_por_valor_e_por_quantidade_batem_com_sql(carteira):
    d, gold = carteira
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec = paineis.inicial(d, gold)
    spec, _ = _aplica(spec, cat, "adicione um cartão de conversão")
    spec, _ = _aplica(spec, cat, "adicione um cartão de conversão em quantidade")
    spec, _ = _aplica(spec, cat, "adicione uma tabela de conversão por vendedor")
    valor, qtd, tab = spec["visuais"][-3:]
    assert "quantidade" in next(m["nome"] for m in spec["medidas"] if m["id"] == qtd["medida"])
    vend, orc, fechados, todos = _sql(gold, "SELECT sum(valor_vendido), sum(valor_orcado), count_if(valor_vendido > 0), "
                                            "count(valor_orcado) FROM FATO")[0]
    assert 0 < fechados < todos  # a carteira tem perdidos e em aberto: a conversão em quantidade não é 100%
    dd = paineis.dados(spec, gold)
    assert dd[valor["id"]] == pytest.approx(vend / orc) and dd[qtd["id"]] == pytest.approx(fechados / todos)
    k = painel_html.contas(spec, painel_html.cubo(spec, gold))  # o painel interativo faz a mesma conta
    assert k[valor["id"]] == pytest.approx(vend / orc) and k[qtd["id"]] == pytest.approx(fechados / todos)
    por_vendedor = dict(_sql(gold, f"SELECT vendedor, sum(valor_vendido) / sum(valor_orcado) FROM FATO JOIN "
                                   f"read_parquet('{gold / 'dim_vendedor.parquet'}') USING (vendedor_id) GROUP BY 1"))
    for nome, r, pct in k[tab["id"]]["linhas"]:
        assert r == pytest.approx(por_vendedor[nome]) and pct is None  # razão não tem "% do total"
    h = paineis.html_painel(spec, gold, "01/12/2026 10:00")
    assert f"{vend / orc * 100:.1f}".replace(".", ",") + "%" in h  # razão aparece em %


def test_divisao_por_zero_fica_vazia_e_nao_quebra(tmp_path):
    gold = tmp_path
    duckdb.sql(f"COPY (SELECT 1 AS id, 10.0 AS vendido, 0.0 AS orcado) TO '{gold / 'fato.parquet'}' (FORMAT parquet)")
    med = {"v": {"id": "v", "coluna": "vendido", "agregacao": "soma"}, "o": {"id": "o", "coluna": "orcado", "agregacao": "soma"}}
    r = {"id": "r", "nome": "r", "agregacao": "razao", "numerador": "v", "denominador": "o"}
    assert _sql(gold, f"SELECT {paineis._agg_sql(r, med).replace('fato.', '')} FROM FATO")[0][0] is None
    ix = {"v__s": 0, "o__s": 1}
    assert painel_html._valor(r, [[10.0, 0.0]], ix, med | {"r": r}) is None
    assert painel_html.fmt(r, None) == "—" and painel_html.fmt(r, 0.931) == "93,1%"


def test_variacao_mes_a_mes_com_mes_parcial():
    serie = [("2026-01", 100.0), ("2026-02", 150.0), ("2026-04", 90.0), ("2026-05", 45.0)]
    out = painel_html.com_variacao(serie, "2026-05-20")
    assert out[0] == ("2026-01", 100.0, None, False)  # sem mês anterior na série
    assert out[1][2] == pytest.approx(0.5) and out[2][2] is None  # março não existe: abril fica sem variação
    assert out[3][2] == pytest.approx(-0.5) and out[3][3] is True  # maio até dia 20: parcial
    assert painel_html.com_variacao(serie, "2026-05-31")[3][3] is False  # mês completo não é parcial
    assert painel_html.mes_anterior("2026-01") == "2025-12"


def test_variacao_mes_a_mes_no_painel_bate_com_sql(demanda):  # noqa: F811
    d, gold = demanda
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec, _ = _aplica(paineis.inicial(d, gold), cat, "adicione uma tabela de evolução mês a mês")
    v = spec["visuais"][-1]
    assert (v["tipo"], v["comparar"]) == ("tabela", "mes_anterior")
    serie = dict(_sql(gold, f"SELECT ano_mes, sum(valor_vendido) FROM FATO JOIN read_parquet('{gold / 'dim_data.parquet'}') USING (data) GROUP BY 1"))
    for dados_v in (paineis.dados(spec, gold)[v["id"]], painel_html.contas(spec, painel_html.cubo(spec, gold))[v["id"]]):
        for mes, valor, var, _ in dados_v:
            ant = serie.get(paineis.mes_anterior(mes))
            assert valor == pytest.approx(serie[mes])
            assert var == (pytest.approx(serie[mes] / ant - 1) if ant else None)
    h = paineis.html_painel(spec, gold, "01/12/2026 10:00")
    assert "vs mês anterior" in h


def test_mes_ate_hoje_limita_ao_fim_do_mes_anterior(tmp_path):
    """31/03 compara com 01 a 28/02 (fevereiro não tem 31): a mesma regra do EDATE do Power BI."""
    con = duckdb.connect()
    con.execute("CREATE TABLE fato AS SELECT * FROM (VALUES (DATE '2026-02-10', 5.0), (DATE '2026-02-28', 7.0), "
                "(DATE '2026-03-01', 1.0), (DATE '2026-03-31', 2.0), (DATE '2026-01-31', 99.0)) t(data, valor)")
    r = paineis.mes_ate_hoje(con, "sum(valor)", paineis.ultimo_dia(con))
    assert r == {"ate": "2026-03-31", "atual": 3.0, "anterior": 12.0, "variacao": pytest.approx(3 / 12 - 1)}
    con.execute("INSERT INTO fato VALUES (DATE '2026-04-15', 4.0), (DATE '2026-03-16', 50.0)")
    r = paineis.mes_ate_hoje(con, "sum(valor)", paineis.ultimo_dia(con))  # 15/04: março conta só até 15/03
    assert (r["atual"], r["anterior"]) == (4.0, 1.0)
    con.close()
    assert painel_html.rotulo_mtd("2026-03-31") == "01 a 31/mar vs 01 a 28/fev"
    assert painel_html.rotulo_mtd("2026-01-15") == "01 a 15/jan vs 01 a 15/dez"


def test_mes_ate_hoje_no_painel_bate_com_sql(carteira):
    d, gold = carteira
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec, _ = _aplica(paineis.inicial(d, gold), cat, "compare este mês com o mês passado até o mesmo dia")
    v = spec["visuais"][-1]
    ult = _sql(gold, "SELECT max(data) FROM FATO WHERE data <= current_date")[0][0]
    assert _sql(gold, "SELECT max(data) FROM FATO")[0][0] > ult  # a data no futuro de propósito (exemplos/gerar_orcamentos.py) não vira "hoje"
    atual, ant = _sql(gold, f"SELECT sum(valor_orcado) FILTER (WHERE data >= date_trunc('month', DATE '{ult}') AND data <= DATE '{ult}'), "
                            f"sum(valor_orcado) FILTER (WHERE data >= date_trunc('month', DATE '{ult}') - INTERVAL 1 MONTH "
                            f"AND data <= DATE '{ult}' - INTERVAL 1 MONTH) FROM FATO")[0]
    fixo = paineis.dados(spec, gold)[v["id"]]
    k = painel_html.contas(spec, painel_html.cubo(spec, gold))[v["id"]]  # o cubo, com a marca "até o dia"
    for r in (fixo, k):
        assert r["ate"] == ult.isoformat() and r["atual"] == pytest.approx(atual or 0) and r["anterior"] == (pytest.approx(ant) if ant else None)
    assert painel_html.contas(spec, painel_html.cubo(spec, gold))["medida"] == spec["visuais"][0]["medida"]  # cartões não mudam
    h = paineis.html_painel(spec, gold, "01/12/2026 10:00")
    assert painel_html.rotulo_mtd(ult.isoformat()) in h


def test_power_bi_tem_a_mesma_regra_em_dax(carteira):
    d, gold = carteira
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec = paineis.inicial(d, gold)
    for pedido in ("adicione um cartão de conversão", "adicione um cartão de conversão em quantidade",
                   "adicione um gráfico de evolução mês a mês", "compare este mês com o mês passado até o mesmo dia"):
        spec, _ = _aplica(spec, cat, pedido)
    arqs = paineis.projeto_powerbi(spec, gold, {"via": "https", "api": "https://lastro.exemplo/"})
    tmdl = next(v for k, v in arqs.items() if k.endswith(f"d{d['id']}_fato.tmdl"))
    assert "DIVIDE([Valor vendido], [Valor orçado])" in tmdl and "formatString: 0.0%" in tmdl
    assert f"CALCULATE(COUNTROWS(d{d['id']}_fato), d{d['id']}_fato[valor_vendido] > 0)" in tmdl
    assert "EDATE(Ultimo, -1)" in tmdl and "REMOVEFILTERS()" in tmdl and "<= TODAY()" in tmdl  # mês anterior até o mesmo dia, limitado ao fim do mês
    assert "EOMONTH(Inicio, 0)" in tmdl and "var. mês anterior" in tmdl
    nomes = [ln.split(" = ")[0].strip() for ln in tmdl.splitlines() if ln.strip().startswith("measure ")]
    assert len(nomes) == len(set(nomes))  # nenhuma medida repetida
    colunas = {ln.strip().removeprefix("column ").strip("'").lower() for ln in tmdl.splitlines() if ln.strip().startswith("column ")}
    assert not {n.removeprefix("measure ").strip("'").lower() for n in nomes} & colunas  # nem com nome de coluna


def test_notebook_de_conferencia_recalcula_as_medidas_calculadas(carteira):
    """LST-50 + LST-58: o notebook refaz razão, variação e mês até hoje com pandas e bate com o painel."""
    import os

    from lastro import linhagem

    d, gold = carteira
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec = paineis.inicial(d, gold)
    for pedido in ("adicione um cartão de conversão", "adicione um cartão de conversão em quantidade",
                   "adicione um gráfico de conversão mês a mês", "adicione uma tabela de evolução mês a mês",
                   "compare este mês com o mês passado até o mesmo dia"):
        spec, _ = _aplica(spec, cat, pedido)
    assert spec["visuais"][-3]["titulo"].endswith("por mês")
    nb = linhagem.notebook(d, spec, paineis.dados(spec, gold))
    assert "÷" in linhagem.mermaid(d, spec)
    antes = os.getcwd()
    os.chdir(gold)
    try:
        ns: dict = {}
        for c in (c for c in nb["cells"] if c["cell_type"] == "code"):
            exec("".join(c["source"]), ns)  # noqa: S102
    finally:
        os.chdir(antes)
