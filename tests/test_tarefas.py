"""LST-68: tarefas e ações. Grill de 02/12: cota de 300 abertas, equipe atribui e o resto cria só para si, quatro
situações, origem com link e recorrência semanal ou mensal."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from lastro import tarefas
from lastro.banco import BancoSqlite

HOJE = date.today()  # noqa: DTZ011  (data local do servidor, como o CRM)
ONTEM, AMANHA = (HOJE - timedelta(days=1)).isoformat(), (HOJE + timedelta(days=1)).isoformat()


@pytest.fixture
def banco(tmp_path):
    b = BancoSqlite(tmp_path / "lastro.db")
    for t in ("acme", "outra"):
        b.criar_tenant(t, t.title())
    return b


def test_equipe_atribui_e_os_outros_so_para_si(banco):
    adm = banco.tarefas("acme", "adm@acme", "admin")
    ana, lei = banco.tarefas("acme", "ana@acme", "operador"), banco.tarefas("acme", "lei@acme", "leitor")
    t_lei = adm.criar({"titulo": "Conferir caixa", "prazo": AMANHA, "responsavel": "lei@acme"})
    t_ana = ana.criar({"titulo": "Ligar para fornecedor", "prazo": ONTEM})
    with pytest.raises(PermissionError):
        ana.criar({"titulo": "x", "prazo": AMANHA, "responsavel": "lei@acme"})
    with pytest.raises(PermissionError):  # leitor recebe, não cria
        lei.criar({"titulo": "x", "prazo": AMANHA})
    assert [t["titulo"] for t in lei.lista("minhas")] == ["Conferir caixa"]
    assert [t["id"] for t in ana.lista("minhas")] == [t_ana] and len(adm.lista("equipe")) == 2
    with pytest.raises(PermissionError):
        ana.lista("equipe")
    with pytest.raises(tarefas.TarefaNaoEncontrada):
        ana.tarefa(t_lei)
    lei.mudar_situacao(t_lei, "fazendo")  # o leitor muda a situação das suas
    with pytest.raises(PermissionError):  # mas não os dados de uma tarefa que ele não criou
        lei.atualizar(t_lei, {"titulo": "outro"})
    assert [t["id"] for t in adm.lista("atrasadas")] == [t_ana] and ana.lista("atrasadas")[0]["id"] == t_ana
    assert ana.atencao() == {"atrasadas": 1, "hoje": 0} and lei.atencao() == {"atrasadas": 0, "hoje": 0}
    assert banco.tarefas("outra", "adm@outra", "admin").lista("equipe") == []


def test_situacoes_concluidas_e_cota(banco, monkeypatch):
    adm = banco.tarefas("acme", "adm@acme", "admin")
    t1 = adm.criar({"titulo": "a", "prazo": AMANHA})
    t2 = adm.criar({"titulo": "b", "prazo": AMANHA})
    adm.mudar_situacao(t1, "feita")
    adm.mudar_situacao(t2, "cancelada")
    assert adm.lista("minhas") == [] and {t["situacao"] for t in adm.lista("concluidas")} == {"feita", "cancelada"}
    assert adm.uso() == 0 and banco.repo("acme", "adm@acme", "admin").uso_cota()["tarefas_abertas"] == 0
    monkeypatch.setattr(tarefas, "COTA_ABERTAS", 1)
    adm.criar({"titulo": "c", "prazo": AMANHA})
    with pytest.raises(tarefas.TarefaCotaEsgotada):
        adm.criar({"titulo": "d", "prazo": AMANHA})
    with pytest.raises(tarefas.TarefaCotaEsgotada):  # reabrir também confere
        adm.mudar_situacao(t1, "a_fazer")
    with pytest.raises(tarefas.TarefaInvalida):
        adm.mudar_situacao(t1, "atrasada")


def test_origem_com_link_e_validacao(banco):
    adm = banco.tarefas("acme", "adm@acme", "admin")
    tid = adm.criar({"titulo": "Agir sobre: Vendas", "prazo": AMANHA, "origem": "indicador", "origem_id": 7}, origem_rotulo="Vendas no mês")
    t = adm.tarefa(tid)
    assert (t["origem"], t["origem_id"], t["origem_rotulo"]) == ("indicador", 7, "Vendas no mês")
    with pytest.raises(tarefas.TarefaInvalida):
        adm.criar({"titulo": "x", "prazo": AMANHA, "origem": "analise"})  # sem o link
    with pytest.raises(tarefas.TarefaInvalida):
        adm.criar({"titulo": "x", "prazo": AMANHA, "origem": "planilha", "origem_id": 1})
    with pytest.raises(tarefas.TarefaInvalida):
        adm.criar({"titulo": "", "prazo": AMANHA})
    with pytest.raises(tarefas.TarefaInvalida):
        adm.criar({"titulo": "x", "prazo": "31/12"})
    assert tarefas.titulo_acao("Vendas", "fora da meta") == "Agir sobre: Vendas (fora da meta)"
    assert tarefas.prazo_acao(date(2026, 12, 2)) == "2026-12-09"


def test_recorrencia_gera_a_proxima_ao_concluir(banco):
    ana = banco.tarefas("acme", "ana@acme", "operador")
    tid = ana.criar({"titulo": "Fechar caixa", "prazo": "2027-01-31", "recorrencia": "mensal"})
    prox = ana.mudar_situacao(tid, "feita")["proxima"]
    t = ana.tarefa(prox)
    assert (t["prazo"], t["situacao"], t["recorrencia"], t["responsavel"]) == ("2027-02-28", "a_fazer", "mensal", "ana@acme")
    assert ana.mudar_situacao(tid, "feita") == {}  # sem nova ocorrência repetida
    sem = ana.criar({"titulo": "Reunião", "prazo": "2027-01-04", "recorrencia": "semanal"})
    assert ana.tarefa(ana.mudar_situacao(sem, "feita")["proxima"])["prazo"] == "2027-01-11"
    canc = ana.criar({"titulo": "x", "prazo": "2027-01-04", "recorrencia": "semanal"})
    assert ana.mudar_situacao(canc, "cancelada") == {}  # cancelar não gera a próxima
    assert tarefas.proximo_prazo("2027-12-15", "mensal") == "2028-01-15"
    with pytest.raises(tarefas.TarefaInvalida):
        ana.criar({"titulo": "x", "prazo": AMANHA, "recorrencia": "diaria"})
