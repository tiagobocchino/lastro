"""LST-83 · Dados de vitrine para as capturas da landing (só servidor local).

Uso:
    QA_DEMO_SENHA=<senha da demo> uv run python docs/testes/LST-83/semear_vitrine.py [--url http://127.0.0.1:8002] [--fase N]

Pré-requisito: `uv run lastro demo` já rodou nesse LASTRO_HOME (empresa demo, uma análise em revisão).
Liga CRM, Tarefas e Financeiro, aprova as análises, cria indicadores com meta, e semeia CRM, tarefas e contas
de uma pequena construtora fictícia. Cada fase confere o que já existe antes de criar, então dá para rodar de novo.
Recusa qualquer URL que não seja 127.0.0.1: nunca aponte para produção.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from urllib.parse import urlparse

HOJE = date(2026, 12, 3)
SENHA = os.environ.get("QA_DEMO_SENHA", "")
ADMIN, ANA, RUI = "admin@demo.lastro", "ana@demo.lastro", "rui@demo.lastro"
CARLA, PAULO = "carla@demo.lastro", "paulo@demo.lastro"
URL = ""


def pedir(metodo: str, caminho: str, token: str | None = None, corpo: object = None, ok_erro: tuple[int, ...] = ()) -> object:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(URL + caminho, data=None if corpo is None else json.dumps(corpo).encode(), method=metodo, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            return json.loads(x.read() or b"null")
    except urllib.error.HTTPError as e:
        if e.code in ok_erro:
            return {"_erro": e.code, "detail": json.loads(e.read() or b"{}").get("detail")}
        raise SystemExit(f"{metodo} {caminho} -> {e.code}: {e.read()[:300]!r}") from e


def entrar(email: str) -> str:
    return pedir("POST", "/api/login", corpo={"email": email, "senha": SENHA})["token"]


def dia(n: int) -> str:
    return (HOJE + timedelta(days=n)).isoformat()


# ---- fase 1: módulos, equipe e análises aprovadas ------------------------------------------------

def fase_modulos(adm: str) -> None:
    for mid in ("crm", "tarefas", "financeiro", "indicadores"):
        pedir("PUT", f"/api/modulos/{mid}", adm, {"ligado": True})
    equipe = {u["email"] for u in pedir("GET", "/api/usuarios", adm)}
    for email, nome, papel in ((CARLA, "Carla Mendes", "gestor"), (PAULO, "Paulo Ribeiro", "operador")):
        if email not in equipe:
            pedir("POST", "/api/usuarios", adm, {"email": email, "nome": nome, "papel": papel})  # a senha provisória não é guardada
    print("módulos ligados; equipe:", sorted(equipe | {CARLA, PAULO}))


def fase_analises(ana: str, rui: str) -> None:
    for d in pedir("GET", "/api/demandas", ana):
        if d["status"] == "grill":
            respostas = dict(d.get("respostas") or {})
            for q in d["grill"]:
                respostas.setdefault(q["id"], q.get("sugestao") or "nenhum")
            respostas["orcamentos:medida"] = "valor_orcado"
            pedir("POST", f"/api/demandas/{d['id']}/grill", ana, respostas)
            d = pedir("GET", f"/api/demandas/{d['id']}", ana)
        if d["status"] in ("pronta", "aguardando_execucao", "grill_respondido", "respondida"):
            pedir("POST", f"/api/demandas/{d['id']}/executar", ana, ok_erro=(400, 409))
    pareceres = {1: "Conferi os totais por vendedor com o relatório comercial de junho. Bate, pode usar.",
                 2: "Valores orçados conferidos por segmento. Aprovado para acompanhar no mês."}
    for d in pedir("GET", "/api/demandas", rui):
        if d["status"] == "em_revisao":
            pedir("POST", f"/api/demandas/{d['id']}/revisao", rui, {"aprovado": True, "parecer": pareceres.get(d["id"], "Conferido e aprovado.")})
    for d in pedir("GET", "/api/demandas", rui):
        print("análise", d["id"], d["status"], "·", d["pergunta"])


# ---- fase 2: indicadores com meta ------------------------------------------------------------------

INDICADORES = [  # (análise, nome, período, meta, sentido)
    (1, "Valor vendido em contratos fechados", "total", 15_000_000.0, "maior"),
    (2, "Valor orçado no mês", "mes", 2_500_000.0, "maior"),
]


def fase_indicadores(adm: str) -> None:
    existentes = {i["nome"] for i in pedir("GET", "/api/indicadores", adm)["indicadores"]}
    for did, nome, periodo, meta, sentido in INDICADORES:
        if nome not in existentes:
            r = pedir("POST", "/api/indicadores", adm, {"demanda_id": did, "nome": nome, "periodo": periodo, "meta": meta, "sentido": sentido},
                      ok_erro=(409,))
            print("indicador", nome, "->", r.get("_erro") or (r.get("atual") or {}).get("valor"))
    if "Ticket médio dos contratos fechados" not in existentes:
        fonte = next(f for f in pedir("GET", "/api/fontes", adm) if f["nome"] == "orcamentos")
        r = pedir("POST", "/api/indicadores/livre", adm, {
            "fonte_id": fonte["id"], "nome": "Ticket médio dos contratos fechados", "coluna": "valor_vendido", "agregacao": "media",
            "filtro_coluna": "status", "filtro_valor": "Fechado", "periodo": "total", "meta": 65_000.0, "sentido": "maior", "aceite": True})
        print("indicador livre ->", (r.get("atual") or {}).get("valor"))
    for i in pedir("GET", "/api/indicadores", adm)["indicadores"]:
        if len(i["historico"]) < 2:  # o segundo cálculo faz o histórico aparecer no cartão
            pedir("POST", f"/api/indicadores/{i['id']}/recalcular", adm)


# ---- fase 3: CRM --------------------------------------------------------------------------------------

CLIENTES = [  # nome, documento, e-mail, telefone, responsável
    ("Construtora Horizonte Ltda", "12.345.678/0001-90", "compras@horizonte.com.br", "(61) 3344-1020", CARLA),
    ("Condomínio Jardim das Acácias", "23.456.789/0001-01", "sindico@jardimacacias.com.br", "(61) 3255-8890", PAULO),
    ("Mercado Bom Preço", "34.567.890/0001-12", "gerencia@bompreco.com.br", "(62) 3218-4455", CARLA),
    ("Clínica Vida Plena", "45.678.901/0001-23", "adm@vidaplena.com.br", "(61) 3366-7012", PAULO),
    ("Escola Pequeno Saber", "56.789.012/0001-34", "diretoria@pequenosaber.com.br", "(61) 3399-2210", CARLA),
    ("Padaria Trigo de Ouro", "67.890.123/0001-45", "contato@trigodeouro.com.br", "(61) 3201-5566", PAULO),
    ("Marcenaria Souza & Filhos", "78.901.234/0001-56", "orcamento@marcenariasouza.com.br", "(62) 3091-7788", CARLA),
    ("Hotel Serra Azul", "89.012.345/0001-67", "manutencao@hotelserraazul.com.br", "(61) 3480-1199", PAULO),
]
OPORTUNIDADES = [  # cliente, título, valor, etapa, responsável, previsão (dias)
    ("Construtora Horizonte Ltda", "Reforma do galpão de estoque", 186_000, "Negociação", CARLA, 12),
    ("Condomínio Jardim das Acácias", "Impermeabilização da cobertura", 74_500, "Proposta", PAULO, 20),
    ("Mercado Bom Preço", "Ampliação da área de vendas", 128_000, "Qualificado", CARLA, 35),
    ("Clínica Vida Plena", "Adequação de salas e acessibilidade", 52_300, "Proposta", PAULO, 18),
    ("Escola Pequeno Saber", "Reforma do pátio coberto", 96_800, "Novo", CARLA, 45),
    ("Hotel Serra Azul", "Troca do piso dos quartos", 61_200, "Ganho", PAULO, -5),
    ("Padaria Trigo de Ouro", "Fachada e letreiro", 18_900, "Novo", PAULO, 30),
]
ATIVIDADES = [  # cliente, oportunidade, tipo, descrição, prazo (dias), responsável
    ("Construtora Horizonte Ltda", "Reforma do galpão de estoque", "reuniao", "Visita técnica ao galpão com o engenheiro", 0, ADMIN),
    ("Condomínio Jardim das Acácias", "Impermeabilização da cobertura", "ligacao", "Retornar ao síndico sobre a proposta revisada", -2, ADMIN),
    ("Mercado Bom Preço", "Ampliação da área de vendas", "tarefa", "Enviar cronograma preliminar da obra", 4, CARLA),
]


def fase_crm(adm: str) -> None:
    base = pedir("GET", "/api/crm", adm)
    etapas = {e["nome"]: e["id"] for e in base["etapas"]}
    clientes = {c["nome"]: c["id"] for c in pedir("GET", "/api/crm/clientes", adm)}
    for nome, doc, email, tel, resp in CLIENTES:
        if nome not in clientes:
            clientes[nome] = pedir("POST", "/api/crm/clientes", adm, {"nome": nome, "documento": doc, "email": email, "telefone": tel,
                                                                       "responsavel": resp})["id"]
    ops = {o["titulo"]: o for o in pedir("GET", "/api/crm/oportunidades", adm)}
    for cli, titulo, valor, etapa, resp, prev in OPORTUNIDADES:
        if titulo not in ops:
            aberta = etapa if etapa not in ("Ganho", "Perdido") else "Negociação"
            o = pedir("POST", "/api/crm/oportunidades", adm, {"cliente_id": clientes[cli], "titulo": titulo, "valor": valor,
                                                                "etapa_id": etapas[aberta], "responsavel": resp, "previsao": dia(prev)})
            if etapa != aberta:
                pedir("POST", f"/api/crm/oportunidades/{o['id']}/mover", adm, {"etapa_id": etapas[etapa]})
            ops[titulo] = o
    feitas = {a["descricao"] for a in pedir("GET", "/api/crm/atividades", adm)}
    for cli, op, tipo, desc, prazo, resp in ATIVIDADES:
        if desc not in feitas:
            pedir("POST", "/api/crm/atividades", adm, {"tipo": tipo, "descricao": desc, "prazo": dia(prazo), "cliente_id": clientes[cli],
                                                        "oportunidade_id": ops[op]["id"], "responsavel": resp})
    prontos = pedir("GET", "/api/crm/indicadores", adm)["prontos"]
    for p in prontos:
        if p["chave"] == "aberto_funil" and not p["ativo"]:
            pedir("POST", "/api/crm/indicadores/aberto_funil", adm)
    print("CRM:", len(clientes), "clientes,", len(ops), "oportunidades")


# ---- fase 4: tarefas -----------------------------------------------------------------------------------

TAREFAS = [  # título, descrição, responsável, prazo (dias)
    ("Fechar medição da obra do Hotel Serra Azul", "Conferir as quantidades com o mestre de obras antes de faturar.", PAULO, -3),
    ("Cotar cimento e argamassa para dezembro", "Pedir preço a três fornecedores; prazo de entrega até dia 15.", CARLA, 0),
    ("Revisar contrato da Construtora Horizonte", "Cláusula de reajuste e cronograma de pagamento.", ADMIN, 2),
    ("Agendar vistoria do Condomínio Jardim das Acácias", None, PAULO, 5),
    ("Atualizar a planilha de custos por obra", "Lançar as notas de novembro.", CARLA, 9),
]


def fase_tarefas(adm: str) -> None:
    existentes = {t["titulo"] for t in pedir("GET", "/api/tarefas?filtro=equipe", adm)["tarefas"]}
    for titulo, desc, resp, prazo in TAREFAS:
        if titulo not in existentes:
            pedir("POST", "/api/tarefas", adm, {"titulo": titulo, "descricao": desc, "responsavel": resp, "prazo": dia(prazo)})
    inds = [i for i in pedir("GET", "/api/indicadores", adm)["indicadores"] if i["meta"] is not None]
    abaixo = next((i for i in inds if i["atual"] and i["atual"].get("valor") is not None and i["atual"]["valor"] < i["meta"]), None)
    if abaixo and not any(t.startswith("Plano de ação") or "Agir sobre" in t for t in existentes):
        acao = pedir("GET", f"/api/tarefas/acao?origem=indicador&origem_id={abaixo['id']}", adm)
        pedir("POST", "/api/tarefas", adm, {"titulo": acao["titulo"], "descricao": acao["descricao"], "responsavel": CARLA, "prazo": acao["prazo"],
                                             "origem": "indicador", "origem_id": abaixo["id"]})
    lista = pedir("GET", "/api/tarefas?filtro=equipe", adm)["tarefas"]
    fazer = next((t for t in lista if t["titulo"].startswith("Revisar contrato") and t["situacao"] == "a_fazer"), None)
    if fazer:
        pedir("POST", f"/api/tarefas/{fazer['id']}/situacao", adm, {"situacao": "fazendo"})
    print("tarefas:", len(lista))


# ---- fase 5: financeiro --------------------------------------------------------------------------------

CONTAS = [  # tipo, descrição, parceiro, categoria, vencimento, valor, pago em (ou None)
    ("receber", "Medição 3 · reforma de salas", "Clínica Vida Plena", "Serviços prestados", "2026-11-25", 38_400.00, "2026-11-25"),
    ("receber", "Medição final · troca de piso", "Hotel Serra Azul", "Serviços prestados", "2026-12-01", 61_200.00, "2026-12-02"),
    ("receber", "Manutenção predial · dezembro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2026-12-05", 6_800.00, None),
    ("receber", "Sinal · reforma do galpão", "Construtora Horizonte Ltda", "Serviços prestados", "2026-12-10", 55_800.00, None),
    ("receber", "Medição 1 · ampliação", "Mercado Bom Preço", "Serviços prestados", "2026-12-18", 42_000.00, None),
    ("receber", "Pequenos reparos · forro", "Padaria Trigo de Ouro", "Serviços prestados", "2026-11-28", 3_150.00, None),
    ("receber", "Manutenção predial · janeiro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2027-01-05", 6_800.00, None),
    ("receber", "Medição 2 · ampliação", "Mercado Bom Preço", "Serviços prestados", "2027-01-15", 42_000.00, None),
    ("pagar", "Folha de pagamento · novembro", "Equipe de obra", "Salários e encargos", "2026-12-05", 34_600.00, None),
    ("pagar", "Cimento, areia e argamassa", "Depósito Central de Materiais", "Materiais usados no serviço", "2026-12-02", 12_480.00, "2026-12-02"),
    ("pagar", "Empreitada de elétrica", "Eletro Lima Instalações", "Terceiros e subcontratados", "2026-12-08", 9_800.00, None),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2026-12-10", 4_200.00, None),
    ("pagar", "Simples Nacional · novembro", "Receita Federal", "Impostos sobre serviços (ISS, Simples)", "2026-12-20", 7_950.00, None),
    ("pagar", "Contabilidade · dezembro", "Escritório Contábil Alvorada", "Contabilidade e serviços", "2026-12-15", 1_350.00, None),
    ("pagar", "Internet e telefonia", "Conecta Telecom", "Energia, água e internet", "2026-12-01", 389.90, "2026-12-01"),
    ("pagar", "Locação de andaimes", "Andaimes Brasília", "Terceiros e subcontratados", "2026-11-20", 2_700.00, "2026-11-21"),
    ("receber", "Medição 1 · reforma de salas", "Clínica Vida Plena", "Serviços prestados", "2026-09-15", 31_200.00, "2026-09-16"),
    ("receber", "Manutenção predial · setembro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2026-09-05", 6_800.00, "2026-09-05"),
    ("receber", "Medição 2 · reforma de salas", "Clínica Vida Plena", "Serviços prestados", "2026-10-15", 34_500.00, "2026-10-15"),
    ("receber", "Manutenção predial · outubro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2026-10-05", 6_800.00, "2026-10-06"),
    ("receber", "Manutenção predial · novembro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2026-11-05", 6_800.00, "2026-11-05"),
    ("pagar", "Folha de pagamento · setembro", "Equipe de obra", "Salários e encargos", "2026-10-05", 33_900.00, "2026-10-05"),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2026-09-10", 4_200.00, "2026-09-10"),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2026-10-10", 4_200.00, "2026-10-09"),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2026-11-10", 4_200.00, "2026-11-10"),
    ("pagar", "Folha de pagamento · outubro", "Equipe de obra", "Salários e encargos", "2026-11-05", 34_100.00, "2026-11-05"),
    ("pagar", "Bloco, ferragem e tinta", "Depósito Central de Materiais", "Materiais usados no serviço", "2026-10-20", 9_870.00, "2026-10-20"),
    ("receber", "Medição 3 · ampliação", "Mercado Bom Preço", "Serviços prestados", "2027-02-15", 44_000.00, None),
    ("receber", "Manutenção predial · fevereiro", "Condomínio Jardim das Acácias", "Mensalidades e contratos", "2027-02-05", 6_800.00, None),
    ("pagar", "Folha de pagamento · janeiro", "Equipe de obra", "Salários e encargos", "2027-02-05", 34_600.00, None),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2027-02-10", 4_200.00, None),
    ("pagar", "Folha de pagamento · dezembro", "Equipe de obra", "Salários e encargos", "2027-01-05", 34_600.00, None),
    ("pagar", "Aluguel do galpão", "Imobiliária Planalto", "Aluguel e condomínio", "2027-01-10", 4_200.00, None),
]


def fase_financeiro(adm: str) -> None:
    ini = pedir("GET", "/api/financeiro", adm)
    if not ini["categorias"]:
        pedir("POST", "/api/financeiro/plano", adm, {"escolha": "servicos"})
    if ini["config"].get("saldo_data") != "2026-09-01":
        pedir("PUT", "/api/financeiro/config", adm, {"saldo_inicial": 42_000.00, "saldo_data": "2026-09-01"})
    cats = {c["nome"]: c["id"] for c in pedir("GET", "/api/financeiro", adm)["categorias"]}
    feitas = {(c["descricao"], c["vencimento"]) for c in pedir("GET", "/api/financeiro/contas?filtro=todas", adm)["contas"]}
    for tipo, desc, parc, cat, venc, valor, pago in CONTAS:
        if (desc, venc) in feitas:
            continue
        cid = pedir("POST", "/api/financeiro/contas", adm, {"tipo": tipo, "descricao": desc, "parceiro": parc, "categoria_id": cats[cat],
                                                            "vencimento": venc, "valor": valor})["ids"][0]
        if pago:
            pedir("POST", f"/api/financeiro/contas/{cid}/baixa", adm, {"pago_em": pago})
    r = pedir("GET", "/api/financeiro", adm)["resumo"]
    print("financeiro:", r)


NOMES = {"tenant": ("demo", "Obra Viva Construções"),
         "usuarios": {ADMIN: "Marcos Andrade", ANA: "Ana Ferreira", RUI: "Rui Carvalho"}}


def nomes_locais(db: str) -> None:
    """Opcional: troca só os nomes de exibição da demo ("Empresa Demo", "Admin da Demo"...) direto no SQLite local.
    Não existe rota para isso; só serve ao banco de um LASTRO_HOME descartável, nunca ao Postgres."""
    import sqlite3
    from pathlib import Path

    if not Path(db).is_file() or not db.endswith(".db"):
        sys.exit("--nomes-locais espera o caminho do lastro.db local")
    with sqlite3.connect(db) as c:
        c.execute("UPDATE tenants SET nome=? WHERE id=?", NOMES["tenant"][::-1])
        for email, nome in NOMES["usuarios"].items():
            c.execute("UPDATE usuarios SET nome=? WHERE email=? AND tenant_id='demo'", (nome, email))
    print("nomes de exibição trocados em", db)


FASES = {1: "módulos e análises", 2: "indicadores", 3: "CRM", 4: "tarefas", 5: "financeiro"}


def main() -> None:
    global URL  # noqa: PLW0603
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("QA_URL", "http://127.0.0.1:8002"))
    ap.add_argument("--fase", type=int, action="append", help="só estas fases (padrão: todas)")
    ap.add_argument("--nomes-locais", metavar="LASTRO_DB", help="troca os nomes de exibição da demo no SQLite local (opcional)")
    a = ap.parse_args()
    u = urlparse(a.url)
    if u.scheme != "http" or u.hostname != "127.0.0.1":
        sys.exit("recuso: este script só semeia um servidor local em http://127.0.0.1")
    if not SENHA:
        sys.exit("defina QA_DEMO_SENHA com a senha da demo")
    URL = a.url.rstrip("/")
    if a.nomes_locais:
        nomes_locais(a.nomes_locais)
    fases = a.fase or list(FASES)
    adm = entrar(ADMIN)
    if 1 in fases:
        fase_modulos(adm)
        fase_analises(entrar(ANA), entrar(RUI))
    if 2 in fases:
        fase_indicadores(adm)
    if 3 in fases:
        fase_crm(adm)
    if 4 in fases:
        fase_tarefas(adm)
    if 5 in fases:
        fase_financeiro(adm)


if __name__ == "__main__":
    main()
