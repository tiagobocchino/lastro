"""LST-53: Looker Studio por modelo. Link da Linking API, compatibilidade por colunas e roteiro gerado."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from lastro import looker

RAIZ = Path(__file__).resolve().parent.parent
# colunas reais das tabelas prontas da base simulada (bi.tabelas_da_empresa, 30/11)
VENDAS = {"id", "motivo_perda", "company", "status_nome", "cliente_nome", "cliente_cidade", "cliente_estado", "cliente_regiao",
          "projeto_cidade", "projeto_estado", "projeto_regiao", "vendedor_nome", "grupo_nome", "data", "ano", "mes", "ano_mes",
          "valores_produtos", "valores_desconto", "registros"}
PRODUTOS = {"id", "company", "contrato_status", "cliente_nome", "projeto_estado", "projeto_regiao", "produto_descricao", "data",
            "ano", "mes", "ano_mes", "valor_contrato", "quantidade", "valores_unitario", "valores_total", "registros"}
RH = {"id", "ativo", "company", "cargo_nome", "setor_nome", "data", "ano", "mes", "ano_mes", "registros"}
RAIZ_COLUNAS = {c for c in VENDAS | PRODUTOS | RH if "_" in c or c in ("company", "registros", "quantidade")}  # "ano" e "data" também são palavras
ID = "1a2B3c4D-5e6F_7g8H9i"
PLANILHA = "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms"


def _serve(cols: set[str]) -> set[str]:
    return {m["chave"] for m in looker.compativeis(cols) if m["serve"]}


def test_cada_tabela_da_base_simulada_tem_o_seu_modelo_e_so_os_que_cabem():
    assert _serve(VENDAS) == {"vendas", "funil"}  # mesma tabela de contratos: quem escolhe é o usuário
    assert _serve(PRODUTOS) == {"produtos"}
    assert _serve(RH) == {"rh"}
    rh = next(m for m in looker.compativeis(RH) if m["chave"] == "vendas")
    assert "vendedor_nome" in rh["faltam"] and "valores_produtos" in rh["faltam"]


def test_link_copia_o_modelo_e_troca_a_fonte_pela_aba_da_demanda():
    url = looker.link(looker.MODELOS["vendas"], ID, PLANILHA, 1234567, "Lastro · Vendas por vendedor · demanda 15")
    partes = urlsplit(url)
    assert f"{partes.scheme}://{partes.netloc}{partes.path}" == "https://lookerstudio.google.com/reporting/create"
    q = {k: v[0] for k, v in parse_qs(partes.query).items()}
    assert q == {"c.reportId": ID, "c.mode": "edit", "r.reportName": "Lastro · Vendas por vendedor · demanda 15",
                 "ds.ds0.connector": "googleSheets", "ds.ds0.spreadsheetId": PLANILHA, "ds.ds0.worksheetId": "1234567",
                 "ds.ds0.hasHeader": "true", "ds.ds0.refreshFields": "true",
                 "ds.ds0.datasourceName": "Lastro · Vendas por vendedor · demanda 15"}


@pytest.mark.parametrize("rid,pid,aba", [("x&c.mode=view", PLANILHA, 1), (ID, "../outra", 1), (ID, PLANILHA, -1), (ID, PLANILHA, True)])
def test_link_recusa_valor_que_poderia_injetar_parametro(rid, pid, aba):
    with pytest.raises(looker.ErroLooker):
        looker.link(looker.MODELOS["rh"], rid, pid, aba, "x")


def test_id_do_modelo_aceita_o_link_colado_do_navegador(monkeypatch):
    m = looker.MODELOS["funil"]
    monkeypatch.delenv(m.variavel, raising=False)
    assert m.report_id() is None  # sem cadastro
    monkeypatch.setenv(m.variavel, f"https://lookerstudio.google.com/reporting/{ID}/page/p_abc")
    assert m.report_id() == ID
    monkeypatch.setenv(m.variavel, ID)
    assert m.report_id() == ID
    monkeypatch.setenv(m.variavel, "não é um id")
    assert m.report_id() is None
    assert next(x for x in looker.compativeis(VENDAS) if x["chave"] == "funil")["cadastrado"] is False


def test_roteiro_cobre_cada_modelo_e_so_cita_colunas_que_o_modelo_exige():
    for m in looker.MODELOS.values():
        assert m.paginas and all(p.visuais for p in m.paginas)
        assert set(m.filtros) <= m.colunas
        citadas = {c for p in m.paginas for v in p.visuais for c in RAIZ_COLUNAS if c in v.split(" ") or f"{c}," in v or f"{c})" in v}
        assert citadas <= m.colunas, (m.chave, citadas - m.colunas)


def test_documento_do_roteiro_esta_em_dia_com_o_codigo():
    doc = (RAIZ / "docs" / "looker" / "roteiro-modelos.md").read_text(encoding="utf-8")
    assert doc == looker.roteiro_md(), "rode: uv run python -m lastro.looker > docs/looker/roteiro-modelos.md"
