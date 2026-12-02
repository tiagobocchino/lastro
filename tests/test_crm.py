"""LST-67: CRM e vendas. Grill de 02/12: funil padrão, cota de 200 clientes e 100 oportunidades abertas, operador só
no que é dele, campos personalizados, motivo de perda de lista e atividades vencidas no Início."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from lastro import crm
from lastro.banco import BancoSqlite


@pytest.fixture
def banco(tmp_path):
    b = BancoSqlite(tmp_path / "lastro.db")
    for t in ("acme", "outra"):
        b.criar_tenant(t, t.title())
    b.crm("acme", "adm@acme", "admin").garantir_padroes()
    b.crm("outra", "adm@outra", "admin").garantir_padroes()
    return b


def test_padroes_do_funil_e_motivos(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    assert [(e["nome"], e["tipo"]) for e in adm.etapas()] == crm.ETAPAS_PADRAO
    assert [m["nome"] for m in adm.motivos()] == crm.MOTIVOS_PADRAO
    adm.garantir_padroes()  # não duplica
    assert len(adm.etapas()) == 6
    with pytest.raises(PermissionError):
        crm.CrmRepo(lambda s, p: [], "acme", "x@acme", "leitor")


def test_operador_so_ve_e_mexe_no_que_e_dele(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    ana, beto = banco.crm("acme", "ana@acme", "operador"), banco.crm("acme", "beto@acme", "operador")
    c_ana = ana.criar_cliente({"nome": "Padaria Sol", "email": "contato@sol.com"})
    c_beto = beto.criar_cliente({"nome": "Mercado Bom"})
    with pytest.raises(PermissionError):
        ana.criar_cliente({"nome": "X", "responsavel": "beto@acme"})
    assert [c["nome"] for c in ana.clientes()] == ["Padaria Sol"]
    assert {c["nome"] for c in adm.clientes()} == {"Padaria Sol", "Mercado Bom"}
    assert {c["nome"] for c in banco.crm("acme", "gi@acme", "gestor").clientes()} == {"Padaria Sol", "Mercado Bom"}
    with pytest.raises(crm.CrmNaoEncontrado):
        ana.cliente(c_beto)
    with pytest.raises(crm.CrmNaoEncontrado):
        ana.criar_oportunidade({"cliente_id": c_beto, "titulo": "roubada", "valor": 10})
    with pytest.raises(crm.CrmNaoEncontrado):
        ana.adicionar_contato(c_beto, {"nome": "Zé"})
    op = ana.criar_oportunidade({"cliente_id": c_ana, "titulo": "Pães 2027", "valor": "1.500,50", "previsao": "2027-01-10"})
    assert ana.oportunidade(op)["valor"] == 1500.5 and beto.oportunidades() == []
    with pytest.raises(crm.CrmNaoEncontrado):
        beto.mover(op, adm.etapas()[1]["id"])
    adm.atualizar_cliente(c_ana, {"responsavel": "beto@acme"})  # a equipe passa a carteira adiante
    assert ana.clientes() == [] and [c["nome"] for c in beto.clientes()] == ["Mercado Bom", "Padaria Sol"]
    # a outra empresa não vê nada
    assert banco.crm("outra", "adm@outra", "admin").clientes() == []
    with pytest.raises(crm.CrmNaoEncontrado):
        banco.crm("outra", "adm@outra", "admin").cliente(c_ana)


def test_kanban_ganho_perdido_e_reabrir(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    cid = adm.criar_cliente({"nome": "Hotel Central"})
    op = adm.criar_oportunidade({"cliente_id": cid, "titulo": "Diárias", "valor": 900})
    et = {e["nome"]: e["id"] for e in adm.etapas()}
    assert adm.oportunidade(op)["etapa_id"] == et["Novo"]
    assert adm.mover(op, et["Proposta"])["status"] == "aberta"
    with pytest.raises(crm.CrmInvalido):
        adm.mover(op, et["Perdido"])  # sem motivo
    preco = adm.motivos()[0]["id"]
    o = adm.mover(op, et["Perdido"], preco, "achou caro")
    assert (o["status"], o["motivo_id"], o["motivo_obs"]) == ("perdida", preco, "achou caro") and o["fechada_em"]
    o = adm.mover(op, et["Ganho"])
    assert (o["status"], o["motivo_id"]) == ("ganha", None)
    assert adm.mover(op, et["Negociação"])["fechada_em"] is None
    with pytest.raises(crm.CrmInvalido):
        adm.criar_oportunidade({"cliente_id": cid, "titulo": "x", "etapa_id": et["Ganho"]})


def test_etapas_editaveis_so_pela_equipe(banco):
    adm, op = banco.crm("acme", "adm@acme", "admin"), banco.crm("acme", "ana@acme", "operador")
    et = adm.etapas()
    with pytest.raises(PermissionError):
        op.salvar_etapas([{"id": et[0]["id"], "nome": "Lead"}])
    abertas = [e for e in et if e["tipo"] == "aberta"]
    nova = adm.salvar_etapas([{"id": abertas[1]["id"], "nome": "Qualificado"}, {"id": abertas[0]["id"], "nome": "Lead"},
                              {"nome": "Visita"}, {"id": abertas[3]["id"], "nome": "Negociação"},
                              {"id": et[4]["id"], "nome": "Fechado"}])
    assert [e["nome"] for e in nova] == ["Qualificado", "Lead", "Visita", "Negociação", "Fechado", "Perdido"]
    cid = adm.criar_cliente({"nome": "C"})
    adm.criar_oportunidade({"cliente_id": cid, "titulo": "t", "etapa_id": nova[2]["id"]})
    with pytest.raises(crm.CrmInvalido):  # apagar etapa com oportunidade
        adm.salvar_etapas([{"id": nova[0]["id"], "nome": "Qualificado"}])


def test_campos_personalizados(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    seg = adm.criar_campo("cliente", "Segmento", "lista", ["Varejo", "Serviços"])
    fat = adm.criar_campo("cliente", "Faturamento anual", "numero")
    desde = adm.criar_campo("oportunidade", "Primeiro contato", "data")
    with pytest.raises(crm.CrmInvalido):
        adm.criar_campo("cliente", "Segmento", "texto")  # repetido
    with pytest.raises(crm.CrmInvalido):
        adm.criar_campo("cliente", "Origem", "lista", [])
    with pytest.raises(PermissionError):
        banco.crm("acme", "ana@acme", "operador").criar_campo("cliente", "X", "texto")
    cid = adm.criar_cliente({"nome": "Loja", "campos": {str(seg): "Varejo", str(fat): "1.200.000,00", "999": "ignorado"}})
    assert adm.cliente(cid)["campos"] == {str(seg): "Varejo", str(fat): 1200000.0}
    with pytest.raises(crm.CrmInvalido):
        adm.criar_cliente({"nome": "Loja 2", "campos": {str(seg): "Indústria"}})
    op = adm.criar_oportunidade({"cliente_id": cid, "titulo": "t", "campos": {str(desde): "2026-11-30"}})
    assert adm.oportunidade(op)["campos"] == {str(desde): "2026-11-30"}
    for i in range(7):
        adm.criar_campo("cliente", f"c{i}", "texto")
    with pytest.raises(crm.CrmInvalido):
        adm.criar_campo("cliente", "o 11º", "texto")
    adm.remover_campo(fat)
    assert len(adm.campos()) == 9


def test_cota_conta_a_empresa_inteira(banco, monkeypatch):
    monkeypatch.setattr(crm, "COTA_CLIENTES", 2)
    monkeypatch.setattr(crm, "COTA_OPORTUNIDADES", 1)
    ana, beto = banco.crm("acme", "ana@acme", "operador"), banco.crm("acme", "beto@acme", "operador")
    c1 = ana.criar_cliente({"nome": "A"})
    beto.criar_cliente({"nome": "B"})
    assert ana.uso() == {"crm_clientes": 2, "crm_oportunidades": 0}  # o operador conta também o que não vê
    with pytest.raises(crm.CrmCotaEsgotada):
        ana.criar_cliente({"nome": "C"})
    banco.crm("outra", "adm@outra", "admin").criar_cliente({"nome": "outra empresa não gasta a cota da Acme"})
    op = ana.criar_oportunidade({"cliente_id": c1, "titulo": "1"})
    with pytest.raises(crm.CrmCotaEsgotada):
        ana.criar_oportunidade({"cliente_id": c1, "titulo": "2"})
    ganho = next(e["id"] for e in ana.etapas() if e["tipo"] == "ganho")
    ana.mover(op, ganho)  # fechada não conta
    op2 = ana.criar_oportunidade({"cliente_id": c1, "titulo": "2"})
    assert op2
    with pytest.raises(crm.CrmCotaEsgotada):  # reabrir a ganha passaria da cota
        ana.mover(op, ana.etapas()[0]["id"])


def test_repetidos_e_busca(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    a = adm.criar_cliente({"nome": "Clínica Vida", "documento": "12.345.678/0001-90", "email": "Oi@Vida.com"})
    adm.criar_cliente({"nome": "Academia Forte", "email": "forte@x.com"})
    assert [r["id"] for r in adm.repetidos("12345678000190", None)] == [a]
    assert [r["id"] for r in adm.repetidos(None, "oi@vida.com")] == [a] and adm.repetidos(None, "oi@vida.com", exceto=a) == []
    assert [c["nome"] for c in adm.clientes("vida")] == ["Clínica Vida"]
    assert [c["nome"] for c in adm.clientes("12.345")] == ["Clínica Vida"]
    assert [c["nome"] for c in adm.clientes("forte@")] == ["Academia Forte"]
    with pytest.raises(crm.CrmInvalido):
        adm.criar_cliente({"nome": "x", "email": "não é e-mail"})


def test_atividades_e_atencao_do_inicio(banco):
    ana = banco.crm("acme", "ana@acme", "operador")
    cid = ana.criar_cliente({"nome": "Oficina"})
    op = ana.criar_oportunidade({"cliente_id": cid, "titulo": "Revisão"})
    hoje = date(2026, 12, 2)
    ana.criar_atividade({"tipo": "ligacao", "descricao": "retornar", "prazo": (hoje - timedelta(days=1)).isoformat(), "cliente_id": cid})
    a2 = ana.criar_atividade({"tipo": "reuniao", "descricao": "visita", "prazo": hoje.isoformat(), "oportunidade_id": op})
    ana.criar_atividade({"tipo": "tarefa", "descricao": "proposta", "prazo": (hoje + timedelta(days=3)).isoformat(), "cliente_id": cid})
    with pytest.raises(crm.CrmInvalido):
        ana.criar_atividade({"tipo": "almoço", "descricao": "x", "prazo": "2026-12-02", "cliente_id": cid})
    with pytest.raises(crm.CrmInvalido):
        ana.criar_atividade({"tipo": "tarefa", "descricao": "x", "prazo": "2026-12-02"})
    assert [a["texto"] for a in ana.atencao(hoje)] == ["1 atividade vencida no CRM", "1 atividade do CRM para hoje"]
    assert ana.atividades(oportunidade_id=op)[0]["cliente"] == "Oficina"
    ana.concluir_atividade(a2)
    assert [a["texto"] for a in ana.atencao(hoje)] == ["1 atividade vencida no CRM"]
    assert banco.crm("acme", "adm@acme", "admin").atencao(hoje) == []  # o Início mostra só as do próprio usuário
    with pytest.raises(crm.CrmNaoEncontrado):
        banco.crm("acme", "beto@acme", "operador").concluir_atividade(a2)


def test_exportar_achata_campos(banco):
    adm = banco.crm("acme", "adm@acme", "admin")
    seg = adm.criar_campo("oportunidade", "Origem", "lista", ["Site", "Indicação"])
    cid = adm.criar_cliente({"nome": "Loja"})
    op = adm.criar_oportunidade({"cliente_id": cid, "titulo": "t", "valor": 100, "campos": {str(seg): "Site"}})
    adm.mover(op, next(e["id"] for e in adm.etapas() if e["tipo"] == "perdido"), adm.motivos()[1]["id"])
    t = adm.exportar()
    o = t["crm_oportunidades"][0]
    assert (o["status"], o["etapa"], o["motivo_perda"], o["Origem"], o["cliente"]) == ("perdida", "Perdido", "Concorrente", "Site", "Loja")
    assert o["fechada_em"] and t["crm_clientes"][0]["nome"] == "Loja"
