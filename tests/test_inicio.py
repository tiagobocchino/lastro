"""LST-63: tela inicial do dono. Números das análises aprovadas, o que precisa de atenção por papel e primeiros passos."""

from __future__ import annotations

from lastro import inicio
from tests.test_paineis import (
    api_aprovada,  # noqa: F401  (fixture: portal com uma análise pronta)
)


def _d(i, status, total=None):
    r = {"resposta": {"total": total, "linhas": [[1]]}, "modelo": {"medida": "valor_vendido"}, "revisao": {"revisor": "Rui"}} if total else {}
    return {"id": i, "pergunta": f"pergunta {i}", "status": status, "resultado": r}


DEMANDAS = [_d(1, "aprovada", 100.5), _d(2, "em_revisao"), _d(3, "grill"), _d(4, "reprovada"), _d(5, "aprovada", 7)]
CARGAS = [{"ultimo_status": "ok", "saas": "omie"}, {"ultimo_status": "falhou", "saas": "rdstation_crm"}]


def test_cada_papel_so_ve_o_que_pode_resolver():
    adm = inicio.montar(DEMANDAS, CARGAS, {"analises_mes": 3, "fontes": 9}, {}, "admin", 9, 1)
    tipos = {a["tipo"] for a in adm["atencao"]}
    assert tipos == {"revisao", "parada", "reprovada", "carga", "cota"}
    carga = next(a for a in adm["atencao"] if a["tipo"] == "carga")
    assert (carga["rota"], carga["alvo"], carga["nivel"]) == ("conectores", "rdstation_crm", "erro")
    cota = next(a for a in adm["atencao"] if a["tipo"] == "cota")
    assert "9 de 10" in cota["texto"] and cota["nivel"] == "aviso"  # 90% da cota de fontes
    revisor = inicio.montar(DEMANDAS, CARGAS, {}, {}, "revisor", 9, 1)
    assert {a["tipo"] for a in revisor["atencao"]} == {"revisao"} and revisor["passos"] == []
    leitor = inicio.montar(DEMANDAS, CARGAS, {}, {}, "leitor", 9, 1)
    assert leitor["atencao"] == [] and len(leitor["numeros"]) == 2  # vê os números, não tem o que resolver


def test_numeros_so_das_aprovadas_e_cota_esgotada_vira_erro():
    r = inicio.montar(DEMANDAS, [], {"analises_mes": 30, "fontes": 0}, {}, "admin", 0, 1)
    assert [n["id"] for n in r["numeros"]] == [1, 5] and r["numeros"][0]["valor"] == 100.5 and r["numeros"][0]["medida"] == "valor vendido"
    cota = next(a for a in r["atencao"] if a["tipo"] == "cota")
    assert cota["nivel"] == "erro" and "30 de 30" in cota["texto"]
    assert inicio.montar(DEMANDAS, [], {"analises_mes": 30}, {"analises": False}, "admin", 0, 1)["numeros"]  # números ficam; o portal não chama análises desligadas


def test_primeiros_passos_da_empresa_nova():
    novo = inicio.montar([], [], {}, {}, "admin", 0, 1)
    assert [p["feito"] for p in novo["passos"]] == [False, False, False, False] and novo["numeros"] == [] and novo["atencao"] == []
    pronto = inicio.montar(DEMANDAS, [], {}, {}, "admin", 1, 3)
    assert all(p["feito"] for p in pronto["passos"])
    assert next(p for p in pronto["passos"] if p["id"] == "equipe")["alvo"] == "equipe"


def test_numero_da_tela_inicial_bate_com_o_painel_da_analise(api_aprovada):  # noqa: F811
    from lastro import paineis

    modulo, c, cab, ana, rui, did = api_aprovada
    assert c.get("/api/inicio", headers=ana).json()["numeros"] == []  # ainda em revisão
    assert any(a["tipo"] == "revisao" for a in c.get("/api/inicio", headers=rui).json()["atencao"])
    c.post(f"/api/demandas/{did}/revisao", headers=rui, json={"aprovado": True, "parecer": "ok"})
    c.post(f"/api/demandas/{did}/painel", headers=ana)
    num = c.get("/api/inicio", headers=ana).json()["numeros"]
    assert len(num) == 1 and num[0]["id"] == did and num[0]["revisor"] == "Rui"
    repo = modulo.banco.repo("acme", "ana@acme", "demandante")
    from lastro.servico import Plataforma

    plat = Plataforma(modulo.cfg, repo)
    spec = paineis.atual(plat.pasta_demanda(did))
    kpi = paineis.dados(spec, plat.pasta_demanda(did) / "gold")["v1"]
    assert abs(num[0]["valor"] - kpi) < 0.01  # o número do início é o do cartão principal do painel
    assert c.get("/api/inicio", headers=cab("ana@outra")).json()["numeros"] == []  # outra empresa não vê


# ---- LST-78: idas ao banco por pedido ------------------------------------------------------------

def _contar_sql(modulo):
    """Conta os comandos SQL que chegam ao SQLite (proxy das idas ao banco no Postgres)."""
    n = [0]
    modulo.banco.con.set_trace_callback(lambda _sql: n.__setitem__(0, n[0] + 1))
    return n


def test_consultas_por_pedido_da_lista_nao_crescem_com_as_analises(api_aprovada):  # noqa: F811
    """N+1 da lista de análises: uma consulta para todas, não uma por análise."""
    modulo, c, cab, ana, _, _ = api_aprovada
    adm = cab("adm@acme")
    n = _contar_sql(modulo)
    c.get("/api/demandas", headers=adm)
    com_uma = n[0]
    fid = c.get("/api/fontes", headers=adm).json()[0]["id"]
    for i in range(5):
        c.post("/api/demandas", headers=ana, json={"pergunta": f"Quanto vendemos no mês {i + 1}?", "fontes": [fid]})
    n[0] = 0
    assert len(c.get("/api/demandas", headers=adm).json()) == 6
    assert n[0] == com_uma, f"lista com 1 análise: {com_uma} comandos; com 6: {n[0]}"


def test_consultas_por_pedido_metrica_gravada_depois_da_resposta(api_aprovada):  # noqa: F811
    """A métrica da requisição não segura a resposta: vai como tarefa de fundo (BackgroundTask)."""
    from starlette.background import BackgroundTask

    modulo, c, cab, _, _, _ = api_aprovada
    vistos = []
    original = modulo.medir

    async def espiao(request, call_next):
        r = await original(request, call_next)
        vistos.append(r.background)
        return r

    for m in modulo.app.user_middleware:
        if getattr(m, "kwargs", {}).get("dispatch") is original:
            m.kwargs["dispatch"] = espiao
    modulo.app.middleware_stack = modulo.app.build_middleware_stack()
    c.get("/api/demandas", headers=cab("adm@acme"))
    assert vistos and isinstance(vistos[-1], BackgroundTask)
