"""LST-50: linhagem automática por painel (Mermaid) e notebook de conferência que recalcula cada visual."""

from __future__ import annotations

import os
import re

import pandas as pd
import pytest

from lastro import linhagem, paineis
from tests.test_paineis import (  # noqa: F401  (fixtures: demanda aprovada com gold real)
    api_aprovada,
    demanda,
)


def _spec_variado(d: dict, gold) -> dict:
    """Painel inicial + uma medida de cada agregação e os dois tipos de eixo (dimensão e tempo)."""
    cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    spec = paineis.inicial(d, gold)
    for op in ({"op": "adicionar_medida", "coluna": "valor_orcado", "agregacao": "media"},
               {"op": "adicionar_medida", "coluna": "valor_vendido", "agregacao": "contagem"},
               {"op": "adicionar_medida", "coluna": "valor_orcado", "agregacao": "maximo"}):
        spec, _ = paineis.mudar(spec, op, cat)
    ids = [m["id"] for m in spec["medidas"]]
    for mid, eixo, tipo in ((ids[1], "estado", "barras"), (ids[2], "ano_mes", "linha"), (ids[3], None, "kpi")):
        op = {"op": "adicionar_visual", "tipo": tipo, "medida": mid}
        if eixo:
            op["eixo"] = eixo
        spec, _ = paineis.mudar(spec, op, cat)
    return spec


def test_mermaid_liga_fonte_regras_tabelas_e_cada_visual(demanda):  # noqa: F811
    d, gold = demanda
    spec = _spec_variado(d, gold)
    m = linhagem.mermaid(d, spec, "painel_1_quanto_cada_vendedor")
    assert m.startswith("flowchart LR") and 'fonte["fonte: orcamentos"]' in m
    assert "recorte: status = 'Fechado'" in m and "sem repetir por: contrato_id" in m  # regras do grill na silver
    assert "Rui" not in m  # o revisor não é regra de dado
    for v in spec["visuais"]:
        assert re.search(rf"pronta --> {v['id']}\(\[", m), v["id"]
    assert "dim_estado --> pronta" in m and "dim_data --> pronta" in m
    assert '"' not in "".join(re.findall(r'\["([^\]]*)"\]', m)).replace("'", "")  # rótulos sem aspas soltas


def test_notebook_recalcula_cada_visual_e_bate_com_o_painel(demanda, tmp_path):  # noqa: F811
    d, gold = demanda
    spec = _spec_variado(d, gold)
    nb = linhagem.notebook(d, spec, paineis.dados(spec, gold))
    codigo = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(codigo) == 1 + len(spec["visuais"])  # preparação + uma célula por visual
    antes = os.getcwd()
    os.chdir(gold)
    try:
        ns: dict = {}
        for c in codigo:
            exec(c, ns)  # noqa: S102  (o notebook que o revisor roda)
    finally:
        os.chdir(antes)


def test_notebook_acusa_quando_o_painel_nao_bate_com_o_gold(demanda):  # noqa: F811
    d, gold = demanda
    spec = paineis.inicial(d, gold)
    valores = paineis.dados(spec, gold)
    valores["v1"] = float(valores["v1"]) + 1000  # painel mostrando um total errado
    nb = linhagem.notebook(d, spec, valores)
    antes = os.getcwd()
    os.chdir(gold)
    try:
        ns: dict = {}
        celulas = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
        exec(celulas[0], ns)  # noqa: S102
        with pytest.raises(AssertionError):
            exec(celulas[1], ns)  # noqa: S102
    finally:
        os.chdir(antes)


def test_markdown_tem_o_diagrama_as_regras_e_os_visuais(demanda):  # noqa: F811
    d, gold = demanda
    spec = paineis.inicial(d, gold)
    md = linhagem.markdown(d, spec, paineis.dados(spec, gold), None, "30/11/2026 12:00")
    assert "```mermaid\nflowchart LR" in md and "Revisor de negócio: Rui" in md
    assert "- **recorte:** `status = 'Fechado'`" in md
    assert len(re.findall(r"^\| v\d+ · ", md, re.MULTILINE)) == len(spec["visuais"])
    total = pd.read_parquet(gold / "fato.parquet")["valor_vendido"].sum()
    assert linhagem._br(total) in md and "," in linhagem._br(total)[-3:]  # 14.030.477,92, como no painel
    assert "soma(valor_vendido) por vendedor" in linhagem.mermaid(d, spec)


def test_linhagem_e_notebook_pelo_portal(api_aprovada):  # noqa: F811
    import json

    _, c, cab, ana, rui, did = api_aprovada
    assert c.get(f"/api/demandas/{did}/painel/linhagem", headers=ana).status_code == 409  # ainda não aprovada
    c.post(f"/api/demandas/{did}/revisao", headers=rui, json={"aprovado": True, "parecer": "ok"})
    assert c.get(f"/api/demandas/{did}/painel/notebook", headers=ana).status_code == 409  # sem painel
    c.post(f"/api/demandas/{did}/painel", headers=ana)
    r = c.get(f"/api/demandas/{did}/painel/linhagem", headers=ana)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert f'linhagem_demanda_{did}.md' in r.headers["content-disposition"] and "```mermaid" in r.text
    assert "tabela pronta" not in r.text  # BI desligado: a linhagem para no gold
    nb = c.get(f"/api/demandas/{did}/painel/notebook", headers=ana)
    assert nb.status_code == 200 and json.loads(nb.content)["nbformat"] == 4
    assert c.get(f"/api/demandas/{did}/painel/linhagem", headers=cab("ana@outra")).status_code == 404  # outra empresa
