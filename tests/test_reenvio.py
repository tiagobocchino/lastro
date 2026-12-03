"""LST-59: clique duplo com o servidor lento. Duas requisições da mesma demanda ao mesmo tempo: só uma roda."""

from __future__ import annotations

import threading
import time

import pytest

from lastro.config import RAIZ
from tests.test_paineis import (
    api_aprovada,  # noqa: F401  (fixture: portal com uma demanda pronta para rodar)
)


def _ao_mesmo_tempo(*chamadas):
    resultados: list = [None] * len(chamadas)
    largada = threading.Barrier(len(chamadas))

    def rodar(i, f):
        largada.wait()
        resultados[i] = f()

    ts = [threading.Thread(target=rodar, args=(i, f)) for i, f in enumerate(chamadas)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return resultados


@pytest.fixture
def lento(monkeypatch):
    """Agentes 0,4 s mais lentos: a segunda requisição sempre chega com a primeira ainda rodando."""
    from lastro.agents import construtores

    original = construtores.Arquiteto.executar

    def devagar(self, ctx):
        time.sleep(0.4)
        return original(self, ctx)

    monkeypatch.setattr(construtores.Arquiteto, "executar", devagar)


def _eventos(modulo, did: int, acao: str) -> int:
    return sum(1 for e in modulo.banco.repo("acme", "x@acme", "admin").eventos(did) if e["acao"] == acao)


def test_execucao_simultanea_roda_uma_vez_e_a_outra_recebe_409(api_aprovada, lento):  # noqa: F811
    modulo, c, cab, ana, _, _ = api_aprovada  # a fixture já rodou a demanda: abre outra, pronta para rodar
    fid = c.get("/api/fontes", headers=cab("adm@acme")).json()[0]["id"]
    nova = c.post("/api/demandas", headers=ana, json={"pergunta": "Quanto cada vendedor vendeu, em valor vendido?", "fontes": [fid]}).json()["id"]
    g = _ao_mesmo_tempo(*[lambda: c.post(f"/api/demandas/{nova}/grill", headers=ana, json={"geral:revisor": "Rui"})] * 3)
    assert sorted(r.status_code for r in g).count(200) == 1 and all(r.status_code in (200, 409) for r in g)
    assert _eventos(modulo, nova, "respondeu_grill") == 1
    r1, r2 = _ao_mesmo_tempo(lambda: c.post(f"/api/demandas/{nova}/executar", headers=ana),
                             lambda: c.post(f"/api/demandas/{nova}/executar", headers=ana))
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    recusa = r1 if r1.status_code == 409 else r2
    assert "aguarde terminar" in recusa.json()["detail"]
    assert _eventos(modulo, nova, "executou") == 1
    depois = c.post(f"/api/demandas/{nova}/executar", headers=ana)  # terminou: o status recusa, não roda de novo
    assert depois.status_code == 409 and "em_revisao" in depois.json()["detail"]
    assert _eventos(modulo, nova, "executou") == 1


def test_a_trava_e_por_demanda_e_e_solta_mesmo_com_erro():
    from lastro import servico

    with servico._sozinho("acme", 1, "rodando"):
        with servico._sozinho("acme", 2, "rodando"), servico._sozinho("outra", 1, "rodando"):
            pass  # outra demanda e outra empresa não esperam
        with pytest.raises(servico.EmAndamento), servico._sozinho("acme", 1, "rodando"):
            pass
    with pytest.raises(RuntimeError), servico._sozinho("acme", 1, "rodando"):
        raise RuntimeError("agente quebrou")
    with servico._sozinho("acme", 1, "rodando"):  # a trava foi solta
        pass


def test_portal_desabilita_o_grill_e_a_execucao_enquanto_espera():
    js = (RAIZ / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    grill = js[js.index("async function enviarGrill"):js.index("async function executar")]
    assert "if (b.disabled) return;" in grill and "b.disabled = true" in grill
    executar = js[js.index("async function executar"):js.index("// Partes da demanda")]
    assert "if (b.disabled) return;" in executar


def test_login_devolve_o_nome_da_empresa_para_a_tela(api_aprovada):  # noqa: F811
    """LST-60: o portal mostra o nome da empresa; o identificador interno fica só no token."""
    modulo, c, *_ = api_aprovada
    r = c.post("/api/login", json={"email": "ana@acme", "senha": "senha-longa-de-teste"}).json()
    assert r["tenant"] == "acme" and r["empresa"] == "acme"  # a fixture cria a empresa com nome igual ao id
    with modulo.banco.con:
        modulo.banco.con.execute("UPDATE tenants SET nome = 'Acme Exemplo' WHERE id = 'acme'")
    assert c.post("/api/login", json={"email": "ana@acme", "senha": "senha-longa-de-teste"}).json()["empresa"] == "Acme Exemplo"
    js = (RAIZ / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    assert "${esc(sessao.tenant)}" not in js and "${esc(me.empresa)}" in js  # LST-62: o cabeçalho usa /api/me


def test_inicio_e_demandas_simultaneos_no_sqlite(api_aprovada):  # noqa: F811
    """LST-77: conexão SQLite única usada por várias threads dava "bad parameter or other API misuse" e 500."""
    modulo, c, cab, ana, rui, _ = api_aprovada
    assert not modulo.banco.__class__.__name__.endswith("Postgres")
    adm = cab("adm@acme")
    for _ in range(3):
        rs = _ao_mesmo_tempo(*[lambda h=h: c.get("/api/inicio", headers=h) for h in (ana, rui, adm, ana)],
                             *[lambda h=h: c.get("/api/demandas", headers=h) for h in (ana, rui, adm, ana)])
        assert [r.status_code for r in rs] == [200] * 8, [r.text[:120] for r in rs if r.status_code != 200]
