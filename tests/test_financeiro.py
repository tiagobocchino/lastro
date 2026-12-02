"""Financeiro (LST-69): regras do grill de 02/12 sobre o SQLite; a RLS do Postgres está em test_postgres.py."""

from __future__ import annotations

import time
from datetime import date

import pytest

from lastro import financeiro as fin
from lastro.banco import BancoSqlite


@pytest.fixture
def banco(tmp_path):
    b = BancoSqlite(tmp_path / "lastro.db")
    b.criar_tenant("t1", "Empresa 1")
    b.criar_tenant("t2", "Empresa 2")
    return b


def repo(banco, papel="admin", tenant="t1"):
    return banco.financeiro(tenant, f"{papel}@x.com", papel)


def conta(**kw):
    return {"tipo": "pagar", "descricao": "Aluguel", "vencimento": "2026-12-10", "valor": "1.500,00"} | kw


def test_so_admin_e_gestor(banco):
    for papel in ("operador", "analista", "leitor", "demandante", "revisor"):
        with pytest.raises(PermissionError):
            repo(banco, papel).contas()
    assert repo(banco, "gestor").criar(conta())
    with pytest.raises(PermissionError):
        repo(banco, "gestor").aplicar_plano("servicos")
    with pytest.raises(PermissionError):
        repo(banco, "gestor").fechar("2026-11", {})


def test_isolamento_entre_empresas(banco):
    repo(banco).criar(conta())
    assert repo(banco, tenant="t2").contas() == []


def test_valida_e_converte_valor_e_data(banco):
    r = repo(banco)
    [cid] = r.criar(conta(valor="R$ 1.234,56", vencimento="05/01/2027"))
    c = r.conta(cid)
    assert (c["valor"], c["vencimento"], c["situacao"]) == (1234.56, "2027-01-05", "aberta")
    for ruim in ({"valor": "0"}, {"valor": "abc"}, {"vencimento": "31/02/2026"}, {"tipo": "outro"}, {"descricao": " "}):
        with pytest.raises(fin.FinanceiroInvalido):
            r.criar(conta(**ruim))


def test_categoria_precisa_combinar_com_o_tipo(banco):
    r = repo(banco)
    cats = {c["nome"]: c["id"] for c in r.aplicar_plano("servicos")}
    r.criar(conta(categoria_id=cats["Aluguel e condomínio"]))
    with pytest.raises(fin.FinanceiroInvalido):
        r.criar(conta(tipo="receber", categoria_id=cats["Aluguel e condomínio"]))
    assert r.criar(conta(tipo="receber", categoria_id=cats["Rendimentos e juros recebidos"]))  # financeiras aceitam os dois


def test_plano_modelo_ou_branco(banco):
    r = repo(banco)
    assert r.aplicar_plano("branco") == [] and r.config()["plano"] == "branco"
    n = len(r.aplicar_plano("comercio"))
    assert n == len(fin.MODELOS["comercio"][1]) and len(r.aplicar_plano("comercio")) == n  # não duplica
    r.salvar_categoria({"nome": "Consultoria", "grupo_dre": "receita_bruta"})
    with pytest.raises(fin.FinanceiroInvalido):
        r.salvar_categoria({"nome": "consultoria", "grupo_dre": "despesas"})


def test_repeticao_mensal_e_parcelas(banco):
    r = repo(banco)
    ids = r.criar(conta(vencimento="2026-01-31", repeticao="mensal"))
    venc = [r.conta(i)["vencimento"] for i in ids]
    assert len(ids) == 12 and venc[:3] == ["2026-01-31", "2026-02-28", "2026-03-31"]
    ids = r.criar(conta(valor="100", repeticao="parcelas", parcelas=3))
    cs = [r.conta(i) for i in ids]
    assert [c["valor"] for c in cs] == [33.33, 33.33, 33.34] and [c["parcela"] for c in cs] == ["1/3", "2/3", "3/3"]
    with pytest.raises(fin.FinanceiroInvalido):
        r.criar(conta(repeticao="parcelas", parcelas=1))
    assert r.cancelar(ids[1], grupo=True) == 2 and r.conta(ids[0])["situacao"] == "aberta"


def test_cota_de_300_por_mes(banco, monkeypatch):
    r = repo(banco)
    monkeypatch.setattr(fin, "COTA_MES", 13)
    r.criar(conta(repeticao="mensal"))
    r.criar(conta())
    with pytest.raises(fin.FinanceiroCotaEsgotada):
        r.criar(conta())
    banco.con.execute("UPDATE fin_contas SET criado_em = ?", (time.time() - 40 * 86400,))  # mês passado não conta
    assert r.criar(conta()) and r.uso() == 1
    assert banco.repo("t1", "a@x.com", "admin").uso_cota()["fin_lancamentos_mes"] == 1


def test_baixa_estorno_e_cancelamento(banco):
    r = repo(banco)
    [cid] = r.criar(conta(valor="1000"))
    r.baixar(cid, "2026-12-12", "1020")  # pagou com juros
    c = r.conta(cid)
    assert (c["situacao"], c["pago_em"], c["valor_pago"]) == ("quitada", "2026-12-12", 1020.0)
    with pytest.raises(fin.FinanceiroInvalido):
        r.baixar(cid, "2026-12-12")
    with pytest.raises(fin.FinanceiroInvalido):
        r.atualizar(cid, {"valor": 5})
    r.estornar(cid)
    assert r.conta(cid)["situacao"] == "aberta" and r.conta(cid)["pago_em"] is None
    r.baixar(cid, "2026-12-12")
    assert r.conta(cid)["valor_pago"] == 1000.0
    [c2] = r.criar(conta())
    r.cancelar(c2)
    assert r.conta(c2)["situacao"] == "cancelada"


def test_mes_fechado_trava_e_admin_reabre(banco):
    r, g = repo(banco), repo(banco, "gestor")
    [cid] = g.criar(conta(vencimento="2026-11-10"))
    r.fechar("2026-11", {"x": 1})
    for f in (lambda: g.criar(conta(vencimento="2026-11-20")), lambda: g.baixar(cid, "2026-12-01"),
              lambda: g.atualizar(cid, {"valor": 9}), lambda: g.cancelar(cid)):
        with pytest.raises(fin.MesFechado):
            f()
    [c2] = g.criar(conta(vencimento="2026-12-05"))
    with pytest.raises(fin.MesFechado):
        g.baixar(c2, "2026-11-30")  # pagar com data num mês fechado também muda o retrato
    assert [f["mes"] for f in r.fechamentos()] == ["2026-11"]
    with pytest.raises(PermissionError):
        g.reabrir("2026-11")
    r.reabrir("2026-11")
    g.baixar(cid, "2026-12-01")
    assert r.fechamentos() == []
    r.fechar("2026-11", {"y": 2})  # fecha de novo com o retrato novo
    assert r.fechamentos()[0]["retrato"] == {"y": 2}


def test_config_saldo_e_origem(banco):
    r = repo(banco)
    assert r.config()["origem"] == "lastro"
    c = r.salvar_config({"saldo_inicial": "2500,50", "saldo_data": "01/12/2026"})
    assert (c["saldo_inicial"], c["saldo_data"]) == (2500.5, "2026-12-01")
    with pytest.raises(fin.FinanceiroInvalido):
        r.salvar_config({"origem": "erp"})  # sem fonte
    with pytest.raises(PermissionError):
        repo(banco, "gestor").salvar_config({"saldo_inicial": 1})


# ---- cálculos puros -------------------------------------------------------------------------------------

def _c(tipo, venc, valor, situacao="aberta", pago=None, vp=None, cat=None, grupo=None):
    return {"tipo": tipo, "descricao": "x", "vencimento": venc, "valor": valor, "situacao": situacao, "pago_em": pago,
            "valor_pago": vp, "categoria": cat, "grupo_dre": grupo}


HOJE = date(2026, 12, 15)
CFG = {"saldo_inicial": 1000.0, "saldo_data": "2026-10-01"}
CONTAS = [
    _c("receber", "2026-11-05", 5000, "quitada", "2026-11-06", 5000, "Serviços", "receita_bruta"),
    _c("pagar", "2026-11-10", 1000, "quitada", "2026-11-10", 1050, "Aluguel", "despesas"),
    _c("pagar", "2026-11-20", 500, "quitada", "2026-11-20", 500, "ISS", "impostos"),
    _c("pagar", "2026-11-25", 300, "aberta"),  # vencida em aberto, sem categoria
    _c("receber", "2026-12-20", 2000),
    _c("pagar", "2026-12-28", 800, cat="Terceiros", grupo="custos"),
    _c("receber", "2026-12-01", 999, "cancelada"),
    _c("receber", "2026-09-01", 777, "quitada", "2026-09-02", 777),  # antes da data do saldo: já está no saldo inicial
]


def test_saldo_realizado_e_projetado():
    assert fin.saldo_realizado(CONTAS, CFG, "2026-12-15") == 1000 + 5000 - 1050 - 500
    # projetado 30 dias: + 2000 a receber − 800 − 300 vencida
    assert fin.saldo_projetado(CONTAS, CFG, 30, HOJE) == 4450 + 2000 - 800 - 300


def test_fluxo_mensal():
    f = fin.fluxo(CONTAS, CFG, "mes", HOJE)
    linhas = {l["rotulo"]: l for l in f["linhas"]}
    nov, dez = linhas["11/2026"], linhas["12/2026"]
    assert (nov["entradas_realizadas"], nov["saidas_realizadas"], nov["entradas_previstas"]) == (5000, 1550, 0)
    assert nov["saldo"] == 4450 and nov["passado"]
    assert (dez["entradas_previstas"], dez["saidas_previstas"]) == (2000, 1100)  # a vencida de novembro entra em dezembro
    assert dez["saldo"] == 4450 + 2000 - 1100 and dez["atual"]
    assert len(f["linhas"]) == 10 and f["saldo_hoje"] == 4450


def test_fluxo_semanal():
    f = fin.fluxo(CONTAS, CFG, "semana", HOJE)
    assert len(f["linhas"]) == 13 and sum(l["atual"] for l in f["linhas"]) == 1
    assert f["linhas"][-1]["saldo"] == f["saldo_hoje"] + 2000 - 1100


def test_dre_por_competencia():
    d = fin.dre(CONTAS, "2026-11")
    g = {x["grupo"]: x["total"] for x in d["grupos"]}
    assert g == {"receita_bruta": 5000, "impostos": 500, "custos": 0, "despesas": 1050 + 300, "financeiras": 0}
    assert (d["receita_liquida"], d["resultado"]) == (4500, 3150)
    sem = next(x for x in d["grupos"] if x["grupo"] == "despesas")["categorias"]
    assert {"nome": "Sem categoria", "total": 300} in sem


def test_pendencias_e_retrato_e_comparacao():
    p = fin.pendencias(CONTAS, "2026-11")
    assert len(p) == 1 and p[0]["motivos"] == ["em aberto", "sem categoria"]
    r = fin.retrato(CONTAS, CFG, "2026-11")
    assert r["caixa"] == {"saldo_inicio": 1000, "entradas": 5000, "saidas": 1550, "saldo_fim": 4450} and r["pendencias"] == 1
    ant = fin.retrato(CONTAS, CFG, "2026-10")
    comp = {x["nome"]: x for x in fin.comparar(r, ant)}
    assert comp["Resultado do mês"]["atual"] == 3150 and comp["Resultado do mês"]["variacao"] is None  # outubro zerado


# ---- ERP e planilha -------------------------------------------------------------------------------------

def test_erp_omie_formato_oficial():
    linhas = [
        {"codigo_lancamento_omie": "1", "data_vencimento": "10/11/2026", "valor_documento": "1500.5", "status_titulo": "RECEBIDO",
         "codigo_categoria": "1.01.02", "codigo_cliente_fornecedor": "77"},
        {"codigo_lancamento_omie": "2", "data_vencimento": "10/12/2026", "valor_documento": "200", "status_titulo": "A VENCER"},
        {"codigo_lancamento_omie": "3", "data_vencimento": "10/12/2026", "valor_documento": "200", "status_titulo": "CANCELADO"},
        {"codigo_lancamento_omie": "4", "data_vencimento": "10/12/2026", "valor_documento": "50", "status_titulo": "PAGTO PARCIAL"},
        {"codigo_lancamento_omie": "5", "data_vencimento": "sem data", "valor_documento": "50", "status_titulo": "A VENCER"},
    ]
    mapa = fin.propor_mapa_erp(list(linhas[0]))
    assert mapa == {"id": "codigo_lancamento_omie", "vencimento": "data_vencimento", "valor": "valor_documento", "situacao": "status_titulo",
                    "parceiro": "codigo_cliente_fornecedor", "categoria": "codigo_categoria"}
    sits = fin.propor_situacoes(["RECEBIDO", "A VENCER", "CANCELADO", "PAGTO PARCIAL", "ATRASADO", "EM ABERTO", "LIQUIDADO"])
    assert sits == {"quitada": ["RECEBIDO", "LIQUIDADO"], "cancelada": ["CANCELADO"]}
    contas, ruins = fin.contas_do_erp(linhas, "receber", mapa, sits)
    assert ruins == 1 and [c["situacao"] for c in contas] == ["quitada", "aberta", "cancelada", "aberta"]
    assert contas[0]["pago_em"] == "2026-11-10" and contas[0]["valor_pago"] == 1500.5  # sem data de baixa: usa o vencimento


def test_erp_com_coluna_de_tipo_e_data_de_pagamento():
    linhas = [{"titulo_id": "T1", "tipo": "receber", "vencimento": "2026-11-01", "valor": "10", "data_pagamento": "2026-11-03"},
              {"titulo_id": "T2", "tipo": "pagar", "vencimento": "2026-11-01", "valor": "4", "data_pagamento": None},
              {"titulo_id": "T1", "tipo": "receber", "vencimento": "2026-11-01", "valor": "12", "data_pagamento": "2026-11-03"}]
    mapa = fin.propor_mapa_erp(list(linhas[0]))
    contas, _ = fin.contas_do_erp(linhas, "coluna", mapa, {})
    assert [(c["id_erp"], c["tipo"], c["valor"], c["situacao"]) for c in contas] == [("T2", "pagar", 4, "aberta"), ("T1", "receber", 12, "quitada")]


def test_importar_planilha(banco, monkeypatch):
    r = repo(banco)
    r.aplicar_plano("servicos")
    r.fechar("2026-10", {})
    linhas = [
        {"Tipo": "Receber", "Descrição": "Projeto A", "Cliente": "ACME", "Categoria": "serviços prestados", "Vencimento": "10/11/2026", "Valor": "1.000,00", "Pagamento": "12/11/2026"},
        {"Tipo": "pagar", "Descrição": "Aluguel", "Cliente": "", "Categoria": "", "Vencimento": "2026-11-10", "Valor": "800", "Pagamento": ""},
        {"Tipo": "x", "Descrição": "?", "Cliente": "", "Categoria": "", "Vencimento": "2026-11-10", "Valor": "1", "Pagamento": ""},
        {"Tipo": "pagar", "Descrição": "Velha", "Cliente": "", "Categoria": "", "Vencimento": "2026-10-10", "Valor": "1", "Pagamento": ""},
        {"Tipo": "pagar", "Descrição": "Cat", "Cliente": "", "Categoria": "Inexistente", "Vencimento": "2026-11-10", "Valor": "1", "Pagamento": ""},
    ]
    mapa = fin.propor_mapa_planilha(list(linhas[0]))
    assert set(mapa.values()) == {"tipo", "descricao", "parceiro", "categoria", "vencimento", "valor", "pago_em"}
    prev = fin.previa_planilha(r, linhas, mapa)
    assert (prev["validos"], prev["n_erros"]) == (2, 3)
    assert {e["linha"] for e in prev["erros"]} == {4, 5, 6}
    monkeypatch.setattr(fin, "COTA_MES", 1)
    out = fin.importar_planilha(r, linhas, mapa)
    assert (out["criadas"], out["fora_da_cota"]) == (1, 1)
    c = r.contas()[0]
    assert (c["situacao"], c["pago_em"], c["valor_pago"], c["categoria"]) == ("quitada", "2026-11-12", 1000.0, "Serviços prestados")
