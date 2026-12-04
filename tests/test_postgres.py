"""LST-6: Postgres do Supabase com RLS. Roda com LASTRO_TESTE_PG apontando para um Postgres
onde o teste possa criar bancos (ex.: postgresql://postgres@localhost:54329/postgres)."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

from lastro.banco import BancoSqlite
from lastro.config import RAIZ, carregar
from lastro.servico import Plataforma

PG = os.environ.get("LASTRO_TESTE_PG", "")
pytestmark = pytest.mark.skipif(not PG, reason="defina LASTRO_TESTE_PG para testar o Postgres")
MIGRACOES = [RAIZ / "supabase" / "teste" / "auth_simulado.sql", *sorted((RAIZ / "supabase" / "migrations").glob("*.sql"))]
EXEMPLO = RAIZ / "exemplos" / "orcamentos.csv"


@pytest.fixture(scope="module")
def url_pg():
    import psycopg

    nome = f"lastro_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(PG, autocommit=True) as adm:
        adm.execute(f"CREATE DATABASE {nome}")
    url = PG.rsplit("/", 1)[0] + f"/{nome}"
    with psycopg.connect(url, autocommit=True) as con:
        tem_cron = con.execute("SELECT 1 FROM pg_available_extensions WHERE name='pg_cron'").fetchone()
        for arq in MIGRACOES:
            if "pg_cron" in arq.read_text() and not tem_cron:
                continue  # agenda do Supabase (plano C): o Postgres local não tem a extensão
            con.execute(arq.read_text())
    yield url
    with psycopg.connect(PG, autocommit=True) as adm:
        adm.execute(f"DROP DATABASE {nome} WITH (FORCE)")


@pytest.fixture
def banco_pg(url_pg):
    from lastro.banco_postgres import BancoPostgres

    b = BancoPostgres(url_pg, max_conexoes=12)
    yield b
    b.fechar()


@pytest.fixture(params=["sqlite", "postgres"])
def banco(request, tmp_path):
    if request.param == "sqlite":
        b = BancoSqlite(tmp_path / "lastro.db")
    else:
        b = request.getfixturevalue("banco_pg")
    sufixo = uuid.uuid4().hex[:6]
    a, o = f"acme{sufixo}", f"outra{sufixo}"
    for t in (a, o):
        b.criar_tenant(t, t.title())
    return b, a, o


# --- Mesma interface nos dois bancos ---------------------------------------------------

def test_repo_faz_o_mesmo_nos_dois_bancos(banco):
    b, a, _ = banco
    r = b.repo(a, f"ana@{a}", "admin")
    fid = r.adicionar_fonte("orcamentos", "arquivo", "/x.csv")
    did = r.criar_demanda(f"ana@{a}", "Quanto vendemos?", [fid])
    r.atualizar_demanda(did, status="grill", respostas={"orcamentos:medida": "valor_vendido"})
    r.registrar("ana", "abriu_demanda", {"fontes": [fid]}, did)
    d = r.demanda(did)
    assert d["status"] == "grill" and d["fontes"] == [fid] and d["respostas"] == {"orcamentos:medida": "valor_vendido"}
    assert [x["id"] for x in r.demandas()] == [did]
    ev = r.eventos(did)
    assert ev[0]["acao"] == "abriu_demanda" and json.loads(ev[0]["detalhe"]) == {"fontes": [fid]}
    assert isinstance(ev[0]["em"], float)


def test_outro_tenant_nao_ve_nem_usa_nada(banco):
    b, a, o = banco
    ra = b.repo(a, f"ana@{a}", "admin")
    fid = ra.adicionar_fonte("orcamentos", "arquivo", "/x.csv")
    did = ra.criar_demanda(f"ana@{a}", "Quanto vendemos?", [fid])
    ro = b.repo(o, f"zed@{o}", "admin")
    assert ro.fontes() == [] and ro.demandas() == [] and ro.demanda(did) is None
    with pytest.raises(PermissionError):
        ro.criar_demanda(f"zed@{o}", "pergunta", [fid])


def test_login_proprio_nos_dois_bancos(banco):
    b, a, _ = banco
    b.criar_usuario(a, "Rui@Acme.com", "Rui", "revisor", "senha123")
    u = b.autenticar("rui@acme.com", "senha123")
    assert u["tenant_id"] == a and u["papel"] == "revisor"
    assert b.autenticar("rui@acme.com", "errada") is None


# --- RLS direto no SQL, com dois tokens (sem o filtro por tenant do Repo) -----------------

@pytest.fixture
def dois_tokens(banco_pg):
    from lastro.banco_postgres import claims

    a, o = f"a{uuid.uuid4().hex[:6]}", f"b{uuid.uuid4().hex[:6]}"
    for t in (a, o):
        banco_pg.criar_tenant(t, t)
        r = banco_pg.repo(t, f"adm@{t}", "admin")
        fid = r.adicionar_fonte("f", "arquivo", "/f.csv")
        r.registrar("adm", "x", {}, r.criar_demanda(f"adm@{t}", "p", [fid]))

    def como(tenant: str, papel: str = "admin", email: str | None = None):
        con = banco_pg.pool.getconn()
        con.execute("SET ROLE authenticated")
        con.execute("SELECT set_config('request.jwt.claims', %s, false)", (claims(tenant, email or f"adm@{tenant}", papel),))
        con.commit()  # papel e claims de sessão sobrevivem aos rollbacks dos erros esperados
        return con

    abertas = []

    def abrir(*args, **kw):
        con = como(*args, **kw)
        abertas.append(con)
        return con

    yield a, o, abrir
    for con in abertas:
        con.rollback()
        con.execute("RESET ROLE")
        con.execute("RESET request.jwt.claims")
        con.commit()
        banco_pg.pool.putconn(con)


def test_rls_select_so_devolve_o_proprio_tenant(dois_tokens):
    a, o, como = dois_tokens
    con = como(a)
    for tabela in ("fontes", "demandas", "eventos", "tenants"):
        coluna = "id" if tabela == "tenants" else "tenant_id"
        vistos = {r[coluna] for r in con.execute(f"SELECT {coluna} FROM {tabela}").fetchall()}
        assert vistos == {a}, tabela


def test_rls_nao_grava_nem_altera_outro_tenant(dois_tokens):
    import psycopg

    a, o, como = dois_tokens
    con = como(a)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        con.execute("INSERT INTO fontes (tenant_id, nome, tipo, caminho) VALUES (%s,'x','arquivo','/x')", (o,))
    con.rollback()
    con.execute("SET ROLE authenticated")
    alteradas = con.execute("UPDATE demandas SET status='aprovada' WHERE tenant_id=%s", (o,)).rowcount
    assert alteradas == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        con.execute("INSERT INTO eventos (tenant_id, ator, acao, detalhe) VALUES (%s,'x','x','{}')", (o,))
    con.rollback()
    con.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # mover a própria demanda para outro tenant
        con.execute("UPDATE demandas SET tenant_id=%s WHERE tenant_id=%s", (o, a))


def test_rls_respeita_papel_e_autor(dois_tokens):
    import psycopg

    a, _, como = dois_tokens
    dem = como(a, "demandante", f"ana@{a}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # só admin conecta fonte
        dem.execute("INSERT INTO fontes (tenant_id, nome, tipo, caminho) VALUES (%s,'x','arquivo','/x')", (a,))
    dem.rollback()
    dem.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # não abre demanda em nome de outro
        dem.execute("INSERT INTO demandas (tenant_id, autor, pergunta, fontes, status) VALUES (%s,'outro@x','p','{}','nova')", (a,))
    leitor = como(a, "leitor")
    assert leitor.execute("UPDATE demandas SET status='aprovada'").rowcount == 0


def test_rls_fecha_senhas_rastro_e_chave_anon(dois_tokens):
    import psycopg

    a, _, como = dois_tokens
    for sql in ("SELECT * FROM usuarios", "DELETE FROM eventos", "DELETE FROM demandas", "INSERT INTO tenants (id, nome) VALUES ('z','z')"):
        con = como(a)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            con.execute(sql)
    anon = como(a)
    anon.execute("SET ROLE anon")
    for tabela in ("tenants", "fontes", "demandas", "eventos", "usuarios", "perfis"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            anon.execute(f"SELECT 1 FROM {tabela}")
        anon.rollback()
        anon.execute("SET ROLE anon")


# --- Ciclo completo de uma demanda no Postgres ------------------------------------------

def test_ciclo_completo_no_postgres(banco_pg, monkeypatch, tmp_path: Path):
    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    t = f"c{uuid.uuid4().hex[:6]}"
    banco_pg.criar_tenant(t, t)
    destino = cfg.pasta_tenant(t) / "fontes" / "orcamentos.csv"
    destino.parent.mkdir(parents=True)
    shutil.copy(EXEMPLO, destino)
    fid = banco_pg.repo(t, f"adm@{t}", "admin").adicionar_fonte("orcamentos", "arquivo", str(destino))

    ana = Plataforma(cfg, banco_pg.repo(t, f"ana@{t}", "demandante"))
    d = ana.abrir(f"ana@{t}", "Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?", [fid])
    d = ana.executar(ana.responder_grill(d["id"], f"ana@{t}", {"geral:revisor": "Rui"})["id"], f"ana@{t}")
    assert d["status"] == "em_revisao" and d["resultado"]["auditoria"]["aprovado_camada1"]
    assert d["resultado"]["resposta"]["total"] == pytest.approx(14030477.92, abs=0.01)

    rui = Plataforma(cfg, banco_pg.repo(t, f"rui@{t}", "revisor"))
    d = rui.revisar(d["id"], f"rui@{t}", True, "Confere com o notebook.")
    assert d["status"] == "aprovada"
    acoes = [e["acao"] for e in banco_pg.repo(t, f"ana@{t}", "leitor").eventos(d["id"])]
    assert acoes[0] == "abriu_demanda" and acoes[-1] == "revisou"


# --- LST-9: cofre no Vault --------------------------------------------------------------

def test_cofre_supabase_guarda_atualiza_e_authenticated_nao_le(banco_pg):
    import psycopg

    from lastro.cofre import CofreSupabase

    cofre = CofreSupabase(banco_pg)
    nome = f"lastro:t{uuid.uuid4().hex[:6]}:oauth:contaazul"
    cofre.guardar(nome, '{"refresh_token": "rt-1"}')
    cofre.guardar(nome, '{"refresh_token": "rt-2"}')  # rotação: atualiza, não duplica
    assert cofre.ler(nome) == '{"refresh_token": "rt-2"}' and cofre.ler("nao-existe") is None
    with banco_pg.repo("acme", "adm@acme", "admin")._con() as con:  # noqa: SLF001
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            con.execute("SELECT * FROM vault.decrypted_secrets")


# --- LST-7: cargas agendadas --------------------------------------------------------------

def test_cargas_mesma_interface_e_isoladas(banco):
    b, a, o = banco
    ra = b.repo(a, f"adm@{a}", "admin")
    fid = ra.adicionar_fonte("sienge_contratos", "arquivo", "/x.csv")
    cid = ra.criar_carga(fid, "sienge", "contratos_venda", {"subdominio": "acme"}, hora=7, cota_diaria=100)
    ra.atualizar_carga(cid, ultimo_status="ok", marca_dagua=123.5, dia_cota="2026-11-24", chamadas_no_dia=3)
    c = ra.carga(cid)
    assert (c["saas"], c["variaveis"], c["hora"], c["cota_diaria"], c["marca_dagua"], c["chamadas_no_dia"], c["ativa"]) == (
        "sienge", {"subdominio": "acme"}, 7, 100, 123.5, 3, True)
    ro = b.repo(o, f"zed@{o}", "admin")
    assert ro.cargas() == [] and ro.carga(cid) is None
    with pytest.raises(PermissionError):
        ro.criar_carga(fid, "sienge", "contratos_venda", {})
    assert cid in {x["id"] for x in b.cargas_ativas()}  # o executor (dono) vê todas as empresas


def test_rls_carga_so_admin_cria_e_ninguem_mexe_na_de_outro(dois_tokens, banco_pg):
    import psycopg

    a, o, como = dois_tokens
    fid_o = banco_pg.repo(o, f"adm@{o}", "admin").fontes()[0]["id"]
    banco_pg.repo(o, f"adm@{o}", "admin").criar_carga(fid_o, "sienge", "clientes", {})
    con = como(a)
    assert con.execute("SELECT count(*) AS n FROM cargas WHERE tenant_id=%s", (o,)).fetchone()["n"] == 0
    assert con.execute("UPDATE cargas SET ativa=false WHERE tenant_id=%s", (o,)).rowcount == 0
    dem = como(a, "demandante", f"ana@{a}")
    fid_a = banco_pg.repo(a, f"adm@{a}", "admin").fontes()[0]["id"]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        dem.execute("INSERT INTO cargas (tenant_id, fonte_id, saas, entidade) VALUES (%s,%s,'sienge','clientes')", (a, fid_a))


def test_contas_nos_dois_bancos(banco):
    """LST-32: senha provisória obriga a troca; um admin não toma o e-mail de outra empresa."""
    from lastro.banco import SenhaInvalida

    b, a, o = banco
    b.criar_usuario(a, f"ana@{a}", "Ana", "demandante", "senha-da-ana-forte")
    prov = b.senha_provisoria(a, f"rui@{a}", "Rui", "revisor")
    assert bool(b.autenticar(f"rui@{a}", prov)["trocar_senha"]) is True
    assert b.trocar_senha(f"rui@{a}", "errada-qualquer-coisa", "nova-senha-bem-longa") is False
    with pytest.raises(SenhaInvalida):
        b.trocar_senha(f"rui@{a}", prov, "curta")
    assert b.trocar_senha(f"rui@{a}", prov, "nova-senha-bem-longa") is True
    assert bool(b.autenticar(f"rui@{a}", "nova-senha-bem-longa")["trocar_senha"]) is False
    with pytest.raises(PermissionError):
        b.senha_provisoria(o, f"ana@{a}", "Ana", "admin")
    with pytest.raises(PermissionError):
        b.criar_usuario(o, f"ana@{a}", "Ana", "admin", "outra-senha-longa")
    assert b.autenticar(f"ana@{a}", "senha-da-ana-forte")["tenant_id"] == a
    assert [u["email"] for u in b.usuarios(o)] == []
    assert [u["email"] for u in b.usuarios(a)] == [f"ana@{a}", f"rui@{a}"]


# --- Monitoramento (LST-26) -------------------------------------------------------------

@pytest.fixture
def monitor(url_pg):
    import psycopg

    con = psycopg.connect(url_pg, autocommit=True)
    for t in ("interno.alertas", "interno.verificacoes", "interno.emails", "interno.metricas_api", "net.pedidos", "net._http_response"):
        con.execute(f"TRUNCATE {t}")
    con.execute("DELETE FROM vault.secrets WHERE name LIKE 'lastro_%'")
    con.execute("SELECT vault.create_secret('https://api.exemplo', 'lastro_url_api')")
    yield con
    con.close()


def _responder(con, status: int, corpo: str = '{"estado":"ok","banco":"ok"}') -> None:
    pedido = con.execute("SELECT max(pedido) FROM interno.verificacoes").fetchone()[0]
    con.execute("INSERT INTO net._http_response (id, status_code, content) VALUES (%s, %s, %s)", (pedido, status, corpo))


def _alertas(con) -> dict:
    return dict(con.execute("SELECT tipo, fechado_em IS NULL FROM interno.alertas").fetchall())


def test_api_fora_do_ar_abre_alerta_e_fecha_quando_volta(monitor):
    con = monitor
    con.execute("SELECT interno.monitorar()")
    url, = con.execute("SELECT url FROM net.pedidos WHERE metodo='GET'").fetchone()
    assert url == "https://api.exemplo/saude"
    _responder(con, 503, "")
    con.execute("SELECT interno.monitorar()")
    assert _alertas(con) == {}  # uma falha só não é queda
    _responder(con, 200, '{"estado":"ok","banco":"erro"}')  # respondeu, mas sem banco: também é falha
    con.execute("SELECT interno.monitorar()")
    assert _alertas(con) == {"fora_do_ar": True}
    assert con.execute("SELECT enviado FROM interno.emails").fetchall() == [(False,)]  # sem Resend: fica no painel
    con.execute("SELECT vault.create_secret('re_chave_falsa', 'lastro_resend_chave')")
    con.execute("SELECT vault.create_secret('alertas@exemplo.com', 'lastro_alerta_email')")
    _responder(con, 200)
    con.execute("SELECT interno.monitorar()")
    assert _alertas(con) == {"fora_do_ar": False}
    url, corpo, cab = con.execute("SELECT url, corpo, cabecalhos FROM net.pedidos WHERE metodo='POST'").fetchone()
    assert url == "https://api.resend.com/emails" and corpo["to"] == ["alertas@exemplo.com"]
    assert cab["Authorization"] == "Bearer re_chave_falsa" and "normalizado" in corpo["subject"]
    assert con.execute("SELECT disponibilidade_pct FROM painel.disponibilidade_dia").fetchone()[0] == pytest.approx(Decimal("33.33"))


def test_pedido_sem_resposta_vira_falha(monitor):
    con = monitor
    con.execute("SELECT interno.monitorar()")
    con.execute("UPDATE interno.verificacoes SET em = now() - interval '5 minutes'")
    con.execute("SELECT interno.monitorar()")
    assert con.execute("SELECT ok FROM interno.verificacoes WHERE resolvida").fetchall() == [(False,)]


def test_taxa_de_5xx_e_limite_gratuito(monitor, banco_pg):
    con = monitor
    for i in range(30):
        banco_pg.registrar_metrica(500 if i < 3 else 200, 40)
    assert banco_pg.metricas()[0]["requisicoes"] == 30
    con.execute("SELECT interno.avaliar_alertas()")
    assert _alertas(con) == {"erros_5xx": True}  # 3 de 30 = 10%, acima de 5%
    con.execute("UPDATE interno.limites SET valor = 0.001 WHERE nome = 'banco_mb'")
    try:
        con.execute("SELECT interno.avaliar_alertas()")
        assert _alertas(con)["banco_cheio"] is True
    finally:
        con.execute("UPDATE interno.limites SET valor = 500 WHERE nome = 'banco_mb'")
    r = con.execute("SELECT requisicoes, erros_5xx, taxa_5xx FROM painel.requisicoes_dia").fetchone()
    assert r[0] == 30 and r[1] == 3 and float(r[2]) == 0.1


def test_painel_leitor_so_le_as_views(monitor, url_pg):
    import psycopg

    con = monitor
    with psycopg.connect(url_pg) as leitor:
        leitor.execute("SET ROLE painel_leitor")
        for v in ("requisicoes_dia", "disponibilidade_dia", "demandas_dia", "cargas", "uso_gratuito", "alertas"):
            leitor.execute(f"SELECT * FROM painel.{v}").fetchall()
        for proibido in ("SELECT * FROM interno.metricas_api", "SELECT * FROM public.usuarios", "SELECT interno.monitorar()",
                         "SELECT * FROM vault.decrypted_secrets"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                leitor.execute(proibido)
            leitor.rollback()
            leitor.execute("SET ROLE painel_leitor")
    assert con.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='painel_leitor'").fetchone() == (False,)


def test_painel_html_a_partir_do_banco(monitor, url_pg, banco_pg):
    from lastro.painel import gerar

    banco_pg.registrar_metrica(200, 120)
    h = gerar(url_pg)
    assert "Operação do Lastro" in h and "storage" in h and "banco" in h


# --- BI self-service por empresa (LST-33) ---------------------------------------------------

def _empresa_com_gold(banco_pg, cfg, aprovar: bool = True):
    t = f"b{uuid.uuid4().hex[:6]}"
    banco_pg.criar_tenant(t, t)
    destino = cfg.pasta_tenant(t) / "fontes" / "orçamentos 2025.csv"
    destino.parent.mkdir(parents=True)
    shutil.copy(EXEMPLO, destino)
    adm = banco_pg.repo(t, f"adm@{t}", "admin")
    fid = adm.adicionar_fonte("Orçamentos 2025", "arquivo", str(destino))
    plat = Plataforma(cfg, adm)
    d = plat.abrir(f"adm@{t}", "Quanto cada vendedor vendeu, em valor vendido, nos contratos fechados?", [fid])
    d = plat.executar(plat.responder_grill(d["id"], f"adm@{t}", {"geral:revisor": "Rui"})["id"], f"adm@{t}")
    if aprovar:
        plat.revisar(d["id"], f"adm@{t}", True, "ok")
    return t, adm, plat, d["id"]


def _entrar_como(url_pg: str, cred: dict, senha: str | None = None):
    import psycopg

    base = psycopg.conninfo.conninfo_to_dict(url_pg)
    return psycopg.connect(host="127.0.0.1", port=base.get("port", 5432), dbname=base["dbname"],
                           user=cred["usuario"], password=cred["senha"] if senha is None else senha, autocommit=True)


def test_bi_publica_fontes_e_gold_e_isola_as_empresas(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    import psycopg

    from lastro.bi import AcessoBI

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    a, repo_a, plat_a, did = _empresa_com_gold(banco_pg, cfg)
    o, repo_o, plat_o, _ = _empresa_com_gold(banco_pg, cfg, aprovar=False)
    bi = AcessoBI(banco_pg, url_pg)
    cred_a, cred_o = bi.gerar_credencial(a), bi.gerar_credencial(o)
    assert a not in cred_a["usuario"] and cred_a["usuario"].startswith("bi_")  # nome opaco: não revela a empresa
    pub = bi.publicar(a, repo_a, plat_a.pasta)
    bi.publicar(o, repo_o, plat_o.pasta)
    nomes = {t["tabela"]: t["linhas"] for t in pub["tabelas"]}
    linhas_csv = len(EXEMPLO.read_text(encoding="utf-8").splitlines()) - 1
    assert nomes["fonte_orcamentos_2025"] == linhas_csv and pub["avisos"] == []
    assert {f"d{did}_fato", f"d{did}_silver"} <= set(nomes) and any(n.startswith(f"d{did}_dim_") for n in nomes)

    with _entrar_como(url_pg, cred_a) as c:
        # o BI enxerga só o próprio schema, já no search_path
        assert c.execute("SELECT count(*) FROM fonte_orcamentos_2025").fetchone()[0] == linhas_csv
        assert c.execute(f"SELECT sum(valor_vendido) FROM d{did}_fato").fetchone()[0] is not None
        painel = next(n for n in nomes if n.startswith(f"painel_{did}_"))  # LST-46: tabela pronta, mesmo total da fato
        assert c.execute(f"SELECT round(sum(valor_vendido)::numeric, 2), sum(registros) FROM {painel}").fetchone() == \
            c.execute(f"SELECT round(sum(valor_vendido)::numeric, 2), count(*) FROM d{did}_fato").fetchone()
        visiveis = {r[0] for r in c.execute(
            "SELECT table_schema FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')")}
        assert visiveis == {cred_a["usuario"]}
        proibidos = [
            f"SELECT * FROM {cred_o['usuario']}.fonte_orcamentos_2025",  # outra empresa
            "SELECT * FROM public.usuarios", "SELECT * FROM public.demandas", "SELECT * FROM interno.bi_acessos",
            "SELECT * FROM vault.decrypted_secrets", "SELECT interno.monitorar()",
        ]
        for q in proibidos:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(q)
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):  # 1ª trava: sessão só leitura
            c.execute("DELETE FROM fonte_orcamentos_2025")
        c.execute("SET default_transaction_read_only = off")
        for q in ("DELETE FROM fonte_orcamentos_2025", "CREATE TABLE x (a int)", "CREATE TABLE public.x (a int)"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):  # 2ª trava: sem privilégio de escrita
                c.execute(q)

    # a empresa sem demanda aprovada só tem a fonte
    with _entrar_como(url_pg, cred_o) as c:
        assert [r[0] for r in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()")] == ["fonte_orcamentos_2025"]


def test_bi_senha_troca_e_desliga(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    import psycopg

    from lastro.bi import AcessoBI

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    t = f"s{uuid.uuid4().hex[:6]}"
    banco_pg.criar_tenant(t, t)
    bi = AcessoBI(banco_pg, url_pg)
    velha = bi.gerar_credencial(t)
    nova = bi.gerar_credencial(t)  # trocar a senha mantém usuário e schema
    assert nova["usuario"] == velha["usuario"] and nova["senha"] != velha["senha"] and len(nova["senha"]) >= 32
    exige_senha = True
    try:
        _entrar_como(url_pg, nova, senha="errada").close()
        exige_senha = False  # Postgres local em trust: a senha não é conferida
    except psycopg.OperationalError:
        pass
    if exige_senha:
        with pytest.raises(psycopg.OperationalError):
            _entrar_como(url_pg, velha)  # a senha antiga para de valer
    _entrar_como(url_pg, nova).close()
    assert bi.testar(nova | {"host": "127.0.0.1"})["ok"]
    assert not bi.testar(nova | {"host": "127.0.0.1", "senha": "errada"})["ok"] or not exige_senha
    bi.desligar(t)
    with pytest.raises(psycopg.OperationalError):
        _entrar_como(url_pg, nova)
    assert bi.acesso(t)["ativo"] is False
    assert "senha" not in bi.acesso(t) and nova["senha"] not in str(bi.acesso(t))  # a senha não fica no registro


def test_bi_publicacao_atomica_e_fonte_quebrada_vira_aviso(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    from lastro.bi import AcessoBI

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    t = f"q{uuid.uuid4().hex[:6]}"
    banco_pg.criar_tenant(t, t)
    pasta = cfg.pasta_tenant(t) / "fontes"
    pasta.mkdir(parents=True)
    (pasta / "boa.csv").write_text("id,valor\n1,10\n2,20\n")
    (pasta / "ruim.parquet").write_text("isto não é parquet")
    repo = banco_pg.repo(t, "adm@x", "admin")
    repo.adicionar_fonte("boa", "arquivo", str(pasta / "boa.csv"))
    repo.adicionar_fonte("ruim", "arquivo", str(pasta / "ruim.parquet"))
    bi = AcessoBI(banco_pg, url_pg)
    cred = bi.gerar_credencial(t)
    r = bi.publicar(t, repo, cfg.pasta_tenant(t))
    assert [x["tabela"] for x in r["tabelas"]] == ["fonte_boa"] and "fonte ruim" in r["avisos"][0]
    (pasta / "boa.csv").write_text("id,valor\n1,10\n2,20\n3,30\n")
    bi.publicar(t, repo, cfg.pasta_tenant(t))
    with _entrar_como(url_pg, cred) as c:
        assert c.execute("SELECT count(*), sum(valor) FROM fonte_boa").fetchone() == (3, 60)
    assert bi.acesso(t)["tabelas"][0]["linhas"] == 3


def test_bi_conexao_pelo_pooler_do_supabase(banco_pg):
    from lastro.bi import AcessoBI

    url = "postgresql://postgres.abcdefghijklmnop:x@aws-1-sa-east-1.pooler.supabase.com:6543/postgres"
    c = AcessoBI(banco_pg, url).conexao("bi_0123456789")
    assert c == {"host": "aws-1-sa-east-1.pooler.supabase.com", "porta": 5432, "banco": "postgres",
                 "usuario": "bi_0123456789.abcdefghijklmnop", "ssl": "obrigatório"}


def test_bi_pelo_portal_no_postgres(url_pg, monkeypatch, tmp_path: Path):
    """Fluxo do admin: liga o BI, recebe a senha uma vez, a fonte já está lá; aprovação republica."""
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    t = f"p{uuid.uuid4().hex[:6]}"
    modulo.banco.criar_tenant(t, t)
    modulo.banco.criar_usuario(t, f"adm@{t}", "Adm", "admin", "senha-longa-de-teste")
    modulo.banco.criar_usuario(t, f"ana@{t}", "Ana", "demandante", "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def cab(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    adm = cab(f"adm@{t}")
    assert c.get("/api/bi", headers=adm).json() == {"disponivel": True, "ligado": False}
    c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", EXEMPLO.read_bytes(), "text/csv")})
    assert c.post("/api/bi/credencial", headers=cab(f"ana@{t}")).status_code == 403
    r = c.post("/api/bi/credencial", headers=adm).json()
    assert [x["tabela"] for x in r["publicado"]["tabelas"]] == ["fonte_orcamentos"]
    assert r["teste"]["ok"] and "1 tabelas visíveis, sessão só leitura: sim" in r["teste"]["detalhe"]
    estado = c.get("/api/bi", headers=adm).json()
    assert estado["ligado"] and estado["conexao"]["usuario"] == r["credencial"]["usuario"]
    assert r["credencial"]["senha"] not in str(estado)  # a senha não volta de novo
    with _entrar_como(url_pg, r["credencial"]) as con:
        assert con.execute("SELECT count(*) FROM fonte_orcamentos").fetchone()[0] > 0
    assert c.delete("/api/bi/credencial", headers=adm).json() == {"ligado": False}
    modulo.banco.fechar()


def test_funil_da_demo_no_postgres(monitor, banco_pg, url_pg):
    import psycopg

    con = monitor
    con.execute("TRUNCATE interno.demo_eventos")
    for etapa, campos in (("subiu", {"faixa_tamanho": "até 100 KB", "n_colunas": 9}), ("subiu", {}), ("painel", {"visual": "ranking", "duracao_ms": 800}),
                          ("clicou_contato", {"visual": "ranking"}), ("recusou", {"motivo": "limite_ip"})):
        banco_pg.registrar_demo(etapa, **campos)
    assert [e["etapa"] for e in banco_pg.eventos_demo()] == ["subiu", "subiu", "painel", "clicou_contato", "recusou"]
    linha = con.execute("SELECT subiram, paineis, clicaram, recusas, ms_medio_painel FROM painel.demo_funil_dia").fetchone()
    assert linha == (2, 1, 1, 1, 800)
    with pytest.raises(psycopg.errors.CheckViolation):  # texto livre não entra nem por SQL direto
        con.execute("INSERT INTO interno.demo_eventos (etapa, motivo) VALUES ('recusou', 'cpf do cliente 123')")
    with psycopg.connect(url_pg) as leitor:
        leitor.execute("SET ROLE painel_leitor")
        assert leitor.execute("SELECT count(*) FROM painel.demo_funil_dia").fetchone()[0] == 1
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            leitor.execute("SELECT * FROM interno.demo_eventos")


def test_bi_publicar_depois_do_disco_zerado_mantem_o_que_ja_estava(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """Deploy no Render zera o disco: publicar de novo não pode apagar o BI do cliente."""
    import shutil

    from lastro.bi import AcessoBI

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    cfg = carregar()
    a, repo_a, plat_a, did = _empresa_com_gold(banco_pg, cfg)
    bi = AcessoBI(banco_pg, url_pg)
    cred = bi.gerar_credencial(a)
    antes = {t["tabela"] for t in bi.publicar(a, repo_a, plat_a.pasta)["tabelas"]}
    shutil.rmtree(plat_a.pasta / "demandas")  # o disco do servidor foi zerado
    for f in repo_a.fontes():
        Path(f["caminho"]).unlink()
    r = bi.publicar(a, repo_a, plat_a.pasta)
    assert {t["tabela"] for t in r["tabelas"] if t.get("mantida")} == antes
    assert any(f"demanda {did}" in x for x in r["avisos"]) and any("fonte" in x for x in r["avisos"])
    with _entrar_como(url_pg, cred) as c:
        assert c.execute(f"SELECT count(*) FROM d{did}_fato").fetchone()[0] > 0


def test_bi_por_https_com_chave_de_leitura(url_pg, monkeypatch, tmp_path: Path):
    """LST-47: o Power BI lê a tabela publicada por HTTPS com a chave; sem certificado do Supabase e sem gateway."""
    import importlib

    import duckdb
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    c = TestClient(modulo.app)
    empresas = {}
    for t in (f"h{uuid.uuid4().hex[:6]}", f"h{uuid.uuid4().hex[:6]}"):
        modulo.banco.criar_tenant(t, t)
        modulo.banco.criar_usuario(t, f"adm@{t}", "Adm", "admin", "senha-longa-de-teste")
        cab = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"adm@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
        c.post("/api/fontes", headers=cab, files={"arquivo": ("orcamentos.csv", EXEMPLO.read_bytes(), "text/csv")})
        assert c.post("/api/bi/chave", headers=cab).status_code == 409  # sem BI ligado não há chave
        c.post("/api/bi/credencial", headers=cab)
        r = c.post("/api/bi/chave", headers=cab).json()
        assert r["chave"].startswith("lst_") and r["cabecalho"] == "X-Lastro-Chave" and r["base"] == "http://testserver/bi/v1/"
        estado = c.get("/api/bi", headers=cab).json()
        assert estado["chave_ativa"] and r["chave"] not in str(estado)  # a chave não volta de novo
        empresas[t] = (cab, r["chave"])
    (_, (cab1, chave1)), (t2, (_, chave2)) = empresas.items()
    # o endereço público vem do pedido (Render manda Host e X-Forwarded-Proto), não de variável de ambiente
    monkeypatch.setenv("LASTRO_URL_PUBLICA", "https://endereco-errado.exemplo")
    r = c.post("/api/bi/chave", headers=cab1 | {"X-Forwarded-Proto": "https", "Host": "lastro.exemplo"}).json()
    assert r["base"] == "https://lastro.exemplo/bi/v1/"
    chave1 = r["chave"]

    assert c.get("/bi/v1/").status_code == 200  # a URL base responde sem chave (teste de conexão do Service)
    assert c.get("/bi/v1/tabelas").status_code == 401
    assert c.get("/bi/v1/fonte_orcamentos.parquet", headers={"X-Lastro-Chave": "lst_inventada"}).status_code == 401
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": chave1}).json() == {"tabelas": ["fonte_orcamentos"]}
    # tolerância: espaço nas pontas e maiúsculas não contam (o usuário digita a chave à mão no Power BI)
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": "  " + chave1.upper() + " "}).status_code == 200
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": '"' + chave1 + '"'}).status_code == 200  # aspas coladas junto
    # recusa guarda só o motivo, nunca a chave
    with modulo.banco._dono() as con:
        motivos = [r["motivo"] for r in con.execute("SELECT motivo FROM interno.bi_recusas ORDER BY id DESC LIMIT 3")]
    assert motivos == ["desconhecida", "sem_cabecalho"] or set(motivos) >= {"desconhecida", "sem_cabecalho"}
    resp = c.get("/bi/v1/fonte_orcamentos.parquet", headers={"X-Lastro-Chave": chave1})
    assert resp.status_code == 200 and resp.headers["content-type"] == "application/vnd.apache.parquet"
    arq = tmp_path / "baixado.parquet"
    arq.write_bytes(resp.content)
    linhas_csv = len(EXEMPLO.read_text(encoding="utf-8").splitlines()) - 1
    assert duckdb.sql(f"SELECT count(*) FROM '{arq}'").fetchall()[0][0] == linhas_csv
    # nome malicioso ou de tabela inexistente não vira SQL
    for nome in ("pg_shadow", "x;drop table y", "..%2Fsenha"):
        assert c.get(f"/bi/v1/{nome}.parquet", headers={"X-Lastro-Chave": chave1}).status_code in (404, 422)
    # cada chave só enxerga a própria empresa: as duas têm 'fonte_orcamentos', cada uma no seu schema
    assert c.get("/bi/v1/fonte_orcamentos.parquet", headers={"X-Lastro-Chave": chave2}).status_code == 200
    assert c.get("/api/bi", headers=cab1).json()["chave_usada_em"]
    # trocar a chave invalida a anterior; revogar corta o acesso
    nova = c.post("/api/bi/chave", headers=cab1).json()["chave"]
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": chave1}).status_code == 401
    assert c.delete("/api/bi/chave", headers=cab1).json() == {"chave_ativa": False}
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": nova}).status_code == 401
    # desligar o BI também corta a chave
    assert c.delete("/api/bi/credencial", headers=empresas[t2][0]).status_code == 200
    assert c.get("/bi/v1/tabelas", headers={"X-Lastro-Chave": chave2}).status_code == 401
    modulo.banco.fechar()


def test_bi_parquet_mantem_os_tipos_do_postgres_com_vazios(banco_pg, url_pg):
    """Achado em produção (25/11): id com vazio virava DOUBLE e coluna toda vazia virava NULL no Parquet."""
    import duckdb

    from lastro.bi import AcessoBI

    t = f"k{uuid.uuid4().hex[:6]}"
    banco_pg.criar_tenant(t, t)
    bi = AcessoBI(banco_pg, url_pg)
    esquema = bi.gerar_credencial(t)["usuario"].split(".")[0]
    with banco_pg._dono() as con:
        con.execute(f'CREATE TABLE "{esquema}".tipos (id bigint, dim_id bigint, vazio_id bigint, valor numeric(12,2), '
                    "nome text, vazio_txt text, ok boolean, dia date)")
        con.execute(f'INSERT INTO "{esquema}".tipos VALUES (1, 10, NULL, 1.5, %s, NULL, true, %s), (2, NULL, NULL, NULL, NULL, NULL, NULL, NULL)',
                    ("Ana", "2026-01-02"))
    import tempfile
    from pathlib import Path as P

    with tempfile.TemporaryDirectory() as d:
        arq = P(d) / "t.parquet"
        arq.write_bytes(bi.parquet(esquema, "tipos"))
        tipos = {r[0]: r[1] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{arq}'").fetchall()}
        assert tipos == {"id": "BIGINT", "dim_id": "BIGINT", "vazio_id": "BIGINT", "valor": "DOUBLE", "nome": "VARCHAR",
                         "vazio_txt": "VARCHAR", "ok": "BOOLEAN", "dia": "DATE"}
        assert duckdb.sql(f"SELECT sum(valor), count(dim_id) FROM '{arq}'").fetchall() == [(1.5, 1)]


def test_planilha_google_do_bi_pelo_portal(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-48: o admin autoriza o Google uma vez; a planilha recebe as tabelas prontas e acompanha cada publicação."""
    import importlib
    from urllib.parse import parse_qs

    import httpx
    from fastapi.testclient import TestClient

    from tests.google_falso import GoogleFalso

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    monkeypatch.setenv("LASTRO_OAUTH_GOOGLE_SHEETS_CLIENT_ID", "app-google")
    monkeypatch.setenv("LASTRO_OAUTH_GOOGLE_SHEETS_CLIENT_SECRET", "segredo-google")
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    g = GoogleFalso()
    monkeypatch.setattr(modulo, "_cliente_oauth", lambda: httpx.Client(transport=g.transporte()))
    t, _, _, did = _empresa_com_gold(banco_pg, carregar())
    modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
    c = TestClient(modulo.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"chefe@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    c.post("/api/bi/credencial", headers=adm)
    assert c.get("/api/bi", headers=adm).json()["planilha"] == {"autorizada": False, "id": None, "url": None, "enviada_em": None}
    assert c.post("/api/bi/planilha/enviar", headers=adm).status_code == 409  # sem autorização do Google

    url = c.post("/api/bi/planilha/autorizar", headers=adm).json()["url"]
    q = parse_qs(url.split("?", 1)[1])
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?") and q["client_id"] == ["app-google"]
    assert q["scope"] == ["https://www.googleapis.com/auth/drive.file"] and q["access_type"] == ["offline"]
    r = c.get("/oauth/retorno", params={"code": "codigo", "state": q["state"][0]}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?autorizado=planilha_bi"

    estado = c.get("/api/bi", headers=adm).json()["planilha"]  # a volta da autorização já fez o primeiro envio
    assert estado["autorizada"] and estado["id"] in g.planilhas and estado["url"].endswith("/edit") and estado["enviada_em"]
    abas = g.planilhas[estado["id"]]["abas"]
    painel = next(n for n in abas if n.startswith(f"painel_{did}_"))
    valores = abas[painel]["valores"]
    cab = valores[0]
    i_valor, i_reg = cab.index("valor_vendido"), cab.index("registros")
    with modulo.banco._dono() as con:
        esquema = con.execute("SELECT nome FROM interno.bi_acessos WHERE tenant_id = %s", (t,)).fetchone()["nome"]
        total, n = con.execute(f'SELECT round(sum(valor_vendido)::numeric, 2), count(*) FROM "{esquema}"."{painel}"').fetchone().values()
    assert round(sum(v[i_valor] or 0 for v in valores[1:] if v[i_valor] != ""), 2) == float(total)
    assert sum(v[i_reg] for v in valores[1:]) == n

    pedidos_antes = len(g.pedidos)  # publicar de novo regrava a mesma planilha, sem criar outra
    pub = c.post("/api/bi/publicar", headers=adm).json()
    assert pub["planilha"]["planilha_id"] == estado["id"] and len(g.planilhas) == 1 and len(g.pedidos) > pedidos_antes

    assert c.delete("/api/bi/planilha", headers=adm).json() == {"autorizada": False}
    assert c.get("/api/bi", headers=adm).json()["planilha"]["autorizada"] is False
    pub = c.post("/api/bi/publicar", headers=adm).json()
    assert "planilha" not in pub  # desconectada: publicar não mexe mais na planilha
    modulo.banco.fechar()


def test_relatorio_powerbi_de_entrega_pelo_portal(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-52: o relatório sai da tabela pronta publicada, com as colunas reais do BI, e só de demanda aprovada."""
    import importlib
    import io
    import zipfile

    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    t, _, _, did = _empresa_com_gold(banco_pg, carregar())
    modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
    c = TestClient(modulo.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"chefe@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    assert c.get(f"/api/demandas/{did}/relatorio/powerbi", headers=adm).status_code == 409  # BI desligado
    c.post("/api/bi/credencial", headers=adm)
    r = c.get(f"/api/demandas/{did}/relatorio/powerbi", headers=adm)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    tab = next(n for n in z.namelist() if "/tables/painel_" in n)
    tmdl = z.read(tab).decode()
    assert "measure 'Total valor vendido' = SUM(" in tmdl and '"http://testserver/"' in z.read(
        f"Lastro_relatorio_{did}.SemanticModel/definition/expressions.tmdl").decode()
    assert any(n.endswith("pages/visao_geral/page.json") for n in z.namelist())
    modulo.banco.fechar()


def test_looker_por_modelo_pelo_portal(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-53: o link só sai com modelo cadastrado, colunas que o modelo usa e a aba da demanda na planilha do cliente."""
    import importlib
    from urllib.parse import parse_qs, urlsplit

    import httpx
    from fastapi.testclient import TestClient

    from tests.google_falso import GoogleFalso

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    monkeypatch.setenv("LASTRO_OAUTH_GOOGLE_SHEETS_CLIENT_ID", "app-google")
    monkeypatch.setenv("LASTRO_OAUTH_GOOGLE_SHEETS_CLIENT_SECRET", "segredo-google")
    for chave in ("VENDAS", "FUNIL", "PRODUTOS", "RH"):
        monkeypatch.delenv(f"LASTRO_LOOKER_{chave}", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    g = GoogleFalso()
    monkeypatch.setattr(modulo, "_cliente_oauth", lambda: httpx.Client(transport=g.transporte()))
    t, _, _, did = _empresa_com_gold(banco_pg, carregar())
    modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
    c = TestClient(modulo.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"chefe@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    rota = f"/api/demandas/{did}/relatorio/looker"
    assert c.get(rota, headers=adm).status_code == 409  # BI desligado
    c.post("/api/bi/credencial", headers=adm)
    e = c.get(rota, headers=adm).json()
    assert e["tabela"].startswith(f"painel_{did}_") and e["planilha"] == {"autorizada": False, "enviada": False}
    # exemplo de orçamentos não tem vendedor_nome nem valores_produtos: nenhum modelo da base simulada serve, e o portal diz por quê
    assert all(not m["serve"] and m["faltam"] for m in e["modelos"])
    assert c.post(rota, params={"modelo": "vendas"}, headers=adm).status_code == 409
    assert c.post(rota, params={"modelo": "inexistente"}, headers=adm).status_code == 404

    # um modelo que só usa o que a tabela tem, cadastrado com o link colado do navegador
    from lastro import looker

    with modulo.banco._dono() as con:
        cols = {x["column_name"] for x in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s", (e["tabela"],))}
    teste = looker.Modelo("teste", "Teste", "teste", frozenset({"registros"} & cols), (looker.Pagina("P", ("Cartão: registros",)),), ())
    monkeypatch.setitem(looker.MODELOS, "teste", teste)
    assert c.post(rota, params={"modelo": "teste"}, headers=adm).status_code == 409  # não cadastrado
    monkeypatch.setenv("LASTRO_LOOKER_TESTE", "https://lookerstudio.google.com/reporting/AbCdEfGh123456/page/p_x")
    r = c.post(rota, params={"modelo": "teste"}, headers=adm)
    assert r.status_code == 409 and "planilha" in r.json()["detail"]  # sem a conta Google

    url = c.post("/api/bi/planilha/autorizar", headers=adm).json()["url"]
    c.get("/oauth/retorno", params={"code": "codigo", "state": parse_qs(url.split("?", 1)[1])["state"][0]}, follow_redirects=False)
    pid = c.get("/api/bi", headers=adm).json()["planilha"]["id"]
    r = c.post(rota, params={"modelo": "teste"}, headers=adm)
    assert r.status_code == 200, r.text
    q = {k: v[0] for k, v in parse_qs(urlsplit(r.json()["url"]).query).items()}
    aba = g.planilhas[pid]["abas"][e["tabela"]]
    assert q["c.reportId"] == "AbCdEfGh123456" and q["ds.ds0.spreadsheetId"] == pid and q["ds.ds0.worksheetId"] == str(aba["id"])
    assert q["ds.ds0.connector"] == "googleSheets" and q["c.mode"] == "edit"

    del g.planilhas[pid]["abas"][e["tabela"]]  # o cliente apagou a aba: o portal pede um novo envio em vez de gerar link quebrado
    assert c.post(rota, params={"modelo": "teste"}, headers=adm).status_code == 409
    modulo.banco.fechar()


def test_conectar_ao_bi_conferencia_por_tabela_e_erros_conhecidos(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-49: o total de controle de cada tabela bate com o SQL direto no BI e ignora id, ano e mês."""
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    t, _, _, did = _empresa_com_gold(banco_pg, carregar())
    modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
    modulo.banco.criar_usuario(t, f"ana@{t}", "Ana", "demandante", "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def entrar(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    adm = entrar(f"chefe@{t}")
    assert c.get("/api/bi/conferencia", headers=adm).status_code == 409  # BI desligado
    c.post("/api/bi/credencial", headers=adm)
    assert c.get("/api/bi/conferencia", headers=entrar(f"ana@{t}")).status_code == 403  # só admin vê o BI
    r = c.get("/api/bi/conferencia", headers=adm).json()
    assert set(r["ferramentas"]) == {"powerbi", "datastudio", "postgres"} and r["erros"]
    tab = next(x for x in r["tabelas"] if x["tabela"].startswith(f"painel_{did}_"))
    colunas = {x["coluna"]: x["soma"] for x in tab["totais"]}
    assert "valor_vendido" in colunas and "registros" in colunas and not {"id", "ano", "mes"} & set(colunas)
    with modulo.banco._dono() as con:
        esquema = con.execute("SELECT nome FROM interno.bi_acessos WHERE tenant_id = %s", (t,)).fetchone()["nome"]
        soma, n = con.execute(f'SELECT round(sum(valor_vendido)::numeric, 2), count(*) FROM "{esquema}"."{tab["tabela"]}"').fetchone().values()
    assert colunas["valor_vendido"] == float(soma) and tab["linhas"] == n == colunas["registros"]
    assert c.get("/api/bi/erros", params={"texto": "Premium_ASWL_Error"}, headers=adm).json()["erros"][0]["ferramenta"] == "powerbi"
    modulo.banco.fechar()


def test_reenvio_simultaneo_no_postgres_roda_uma_vez(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-59: no banco de produção, duas execuções simultâneas da mesma demanda viram uma (a outra, 409)."""
    import importlib
    import time

    from fastapi.testclient import TestClient

    from lastro.agents import construtores
    from tests.test_reenvio import _ao_mesmo_tempo

    original = construtores.Arquiteto.executar
    monkeypatch.setattr(construtores.Arquiteto, "executar", lambda self, ctx: (time.sleep(0.4), original(self, ctx))[1])
    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    t = f"r{uuid.uuid4().hex[:6]}"
    modulo.banco.criar_tenant(t, t)
    modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
    c = TestClient(modulo.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"chefe@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", EXEMPLO.read_bytes(), "text/csv")}).json()["id"]
    did = c.post("/api/demandas", headers=adm, json={"pergunta": "Quanto cada vendedor vendeu, em valor vendido?", "fontes": [fid]}).json()["id"]
    c.post(f"/api/demandas/{did}/grill", headers=adm, json={"geral:revisor": "Rui"})
    r = _ao_mesmo_tempo(lambda: c.post(f"/api/demandas/{did}/executar", headers=adm), lambda: c.post(f"/api/demandas/{did}/executar", headers=adm))
    assert sorted(x.status_code for x in r) == [200, 409]
    with modulo.banco._dono() as con:
        n = con.execute("SELECT count(*) AS n FROM eventos WHERE tenant_id = %s AND demanda_id = %s AND acao = 'executou'", (t, did)).fetchone()["n"]
    assert n == 1
    modulo.banco.fechar()


def test_modulos_e_papeis_novos_no_postgres(banco_pg, url_pg, monkeypatch, tmp_path: Path):
    """LST-61: a migração 0014 aceita os papéis novos, o RLS deixa o gestor abrir análise e os módulos não vazam."""
    import importlib

    import psycopg
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    a, b = f"m{uuid.uuid4().hex[:6]}", f"n{uuid.uuid4().hex[:6]}"
    for t in (a, b):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        modulo.banco.criar_usuario(t, f"chefe@{t}", "Chefe", "admin", "senha-longa-de-teste")
        modulo.banco.criar_usuario(t, f"gestor@{t}", "Gestora", "gestor", "senha-longa-de-teste")
    with pytest.raises(psycopg.errors.CheckViolation):
        modulo.banco.criar_usuario(a, f"x@{a}", "X", "chefe", "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def cab(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    adm, ges = cab(f"chefe@{a}"), cab(f"gestor@{a}")
    fid = c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", EXEMPLO.read_bytes(), "text/csv")}).json()["id"]
    r = c.post("/api/demandas", headers=ges, json={"pergunta": "Quanto cada vendedor vendeu?", "fontes": [fid]})
    assert r.status_code == 200, r.text  # o RLS novo deixa o gestor abrir análise
    assert c.get("/api/me", headers=ges).json()["empresa"] == f"Empresa {a}"
    cat = {m["id"]: m for m in c.get("/api/modulos", headers=adm).json()["modulos"]}
    assert cat["analises"]["cotas"][0]["usado"] == 1 and cat["conectores"]["cotas"][0]["usado"] == 1
    assert c.put("/api/modulos/bi", headers=adm, json={"ligado": False}).status_code == 200
    assert modulo.banco.repo(a, f"chefe@{a}", "admin").modulos() == {"bi": False}
    assert modulo.banco.repo(b, f"chefe@{b}", "admin").modulos() == {}  # RLS: a outra empresa não vê nem herda
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # gestor não grava módulo nem pelo banco
        modulo.banco.repo(a, f"gestor@{a}", "gestor").definir_modulo("bi", True, f"gestor@{a}")
    modulo.banco.fechar()


def test_indicadores_nos_dois_bancos_e_isolados(banco):
    """LST-64: indicador e histórico com a mesma interface; outra empresa não vê."""
    b, a, o = banco
    r = b.repo(a, f"adm@{a}", "admin")
    fid = r.adicionar_fonte("f", "arquivo", "/f.csv")
    did = r.criar_demanda(f"adm@{a}", "p", [fid])
    iid = r.criar_indicador("Vendas", did, {"coluna": "v", "agregacao": "soma", "nome": "V"}, "mes", 100.0, "maior", f"adm@{a}")
    r.gravar_valor_indicador(iid, {"valor": 80.0, "anterior": 100.0, "variacao": -0.2, "ate": "2026-11-30", "rotulo": "x",
                                   "alertas": [{"tipo": "meta", "texto": "abaixo"}], "em": 1.0})
    r.gravar_valor_indicador(iid, {"valor": 90.0, "anterior": None, "variacao": None, "ate": None, "rotulo": "y", "alertas": [], "em": 2.0})
    ind = r.indicador(iid)
    assert ind["nome"] == "Vendas" and ind["medida"]["coluna"] == "v" and ind["meta"] == 100.0 and ind["ativo"]
    hist = r.valores_indicador(iid)
    assert [h["valor"] for h in hist] == [80.0, 90.0] and hist[0]["alertas"][0]["tipo"] == "meta" and hist[0]["ate"] == "2026-11-30"
    assert r.uso_cota()["indicadores"] == 1
    outra = b.repo(o, f"adm@{o}", "admin")
    assert outra.indicadores() == [] and outra.indicador(iid) is None and outra.valores_indicador(iid) == []
    outra.desativar_indicador(iid)  # não mexe no de outra empresa
    assert r.indicador(iid)
    r.desativar_indicador(iid)
    assert r.indicadores() == [] and r.valores_indicador(iid)  # o histórico fica


def test_rls_indicadores_por_papel_e_empresa(dois_tokens):
    import psycopg

    a, o, como = dois_tokens
    adm = como(a)
    did = adm.execute("SELECT id FROM demandas LIMIT 1").fetchone()["id"]
    novo = "INSERT INTO indicadores (tenant_id, nome, demanda_id, medida, periodo, criado_por) VALUES (%s,'v',%s,'{}','mes','x') RETURNING id"
    iid = adm.execute(novo, (a, did)).fetchone()["id"]
    adm.execute("INSERT INTO indicador_valores (tenant_id, indicador_id, valor) VALUES (%s,%s,1)", (a, iid))
    adm.commit()
    leitor = como(a, "leitor")
    assert leitor.execute("SELECT count(*) AS n FROM indicador_valores").fetchone()["n"] == 1  # leitor vê
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # mas não cria
        leitor.execute(novo, (a, did))
    leitor.rollback()
    leitor.execute("SET ROLE authenticated")
    assert leitor.execute("UPDATE indicadores SET meta=1").rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # ninguém apaga histórico
        leitor.execute("DELETE FROM indicador_valores")
    outra = como(o)
    assert outra.execute("SELECT count(*) AS n FROM indicadores").fetchone()["n"] == 0
    assert outra.execute("UPDATE indicadores SET meta=1").rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        outra.execute("INSERT INTO indicador_valores (tenant_id, indicador_id, valor) VALUES (%s,%s,1)", (a, iid))


def test_indicador_livre_e_de_modelo_nos_dois_bancos(banco):
    """LST-65: indicador livre não tem análise (tem fonte); o de modelo guarda a origem."""
    b, a, _ = banco
    r = b.repo(a, f"adm@{a}", "admin")
    fid = r.adicionar_fonte("f", "arquivo", "/f.csv")
    did = r.criar_demanda(f"adm@{a}", "p", [fid])
    livre = r.criar_indicador("Livre", None, {"tipo": "livre", "expr": "sum(v)"}, "total", None, "maior", f"adm@{a}", origem="livre", fonte_id=fid)
    mod = r.criar_indicador("Fat", did, {"tipo": "modelo"}, "mes", None, "maior", f"adm@{a}", origem="modelo")
    assert (r.indicador(livre)["origem"], r.indicador(livre)["fonte_id"], r.indicador(livre)["demanda_id"]) == ("livre", fid, None)
    assert r.indicador(mod)["origem"] == "modelo" and r.indicador(mod)["fonte_id"] is None


def test_rls_indicador_livre_so_admin(dois_tokens):
    import psycopg

    a, _, como = dois_tokens
    adm = como(a)
    fid = adm.execute("SELECT id FROM fontes LIMIT 1").fetchone()["id"]
    livre = ("INSERT INTO indicadores (tenant_id, nome, origem, fonte_id, medida, periodo, criado_por) "
             "VALUES (%s,'v','livre',%s,'{}','total','x') RETURNING id")
    assert adm.execute(livre, (a, fid)).fetchone()["id"]
    adm.commit()
    gestor = como(a, "gestor")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # o gestor gerencia indicadores, mas não a configuração livre
        gestor.execute(livre, (a, fid))
    gestor.rollback()
    gestor.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.CheckViolation):  # livre sem fonte não existe
        adm.execute("INSERT INTO indicadores (tenant_id, nome, origem, medida, periodo, criado_por) VALUES (%s,'v','livre','{}','total','x')", (a,))


# --- E-mail (LST-66) ----------------------------------------------------------------------

def test_emails_mesma_interface_e_contador_global(banco):
    from lastro import emails

    b, a, o = banco
    for t in (a, o):
        b.criar_usuario(t, f"adm@{t}", "Adm", "admin", "senha-longa-de-teste")
        b.criar_usuario(t, f"lei@{t}", "Lei", "leitor", "senha-longa-de-teste")
    b.repo(a, f"lei@{a}", "leitor").definir_preferencia_email(f"lei@{a}", "diario", True)
    assert b.repo(a, f"lei@{a}", "leitor").preferencia_email(f"LEI@{a}") == {"resumo": "diario", "alertas": True}
    dest = {(d["tenant_id"], d["email"]): d for d in b.destinatarios_email() if d["tenant_id"] in (a, o)}
    assert len(dest) == 4 and dest[(a, f"lei@{a}")]["resumo"] == "diario" and dest[(o, f"lei@{o}")]["resumo"] is None
    b.registrar_envio(a, f"adm@{a}", "alerta", ["k1", "k2"], "enviado", "2026-12-04", uuid.uuid4().hex)
    b.registrar_envio(o, f"adm@{o}", "resumo", ["k3"], "cota", "2026-12-04", uuid.uuid4().hex)
    assert b.ja_enviados(a, f"adm@{a}", ["k1", "k3", "k9"]) == {"k1"} and b.ja_enviados(o, f"adm@{o}", []) == set()
    assert b.envios_no_dia("2026-12-04") >= 1 and b.retidos_por_cota(o, "2026-12-04") == 1 and b.retidos_por_cota(a, "2026-12-04") == 0
    assert b.descadastrar_email(o, f"adm@{o}") and not b.descadastrar_email(o, f"adm@{a}")
    assert emails.preferencia(b.repo(o, f"adm@{o}").preferencia_email(f"adm@{o}"), "admin") == {"resumo": "nenhum", "alertas": False}
    assert b.trancar_usuario(a, f"lei@{a}") and b.repo(a, f"lei@{a}", "leitor").preferencia_email(f"lei@{a}")["resumo"] == "nenhum"


def test_rls_preferencia_de_email_so_a_propria(dois_tokens):
    import psycopg

    a, o, como = dois_tokens
    ana = como(a, "leitor", f"ana@{a}")
    ana.execute("INSERT INTO preferencias_email (tenant_id, email, resumo, alertas) VALUES (%s,%s,'diario',true)", (a, f"ana@{a}"))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # não liga e-mail para o colega
        ana.execute("INSERT INTO preferencias_email (tenant_id, email, resumo, alertas) VALUES (%s,%s,'diario',true)", (a, f"adm@{a}"))
    ana.rollback()
    adm = como(a, "admin")
    adm.execute("INSERT INTO preferencias_email (tenant_id, email, resumo, alertas) VALUES (%s,%s,'semanal',true)", (a, f"adm@{a}"))
    adm.commit()
    assert adm.execute("SELECT count(*) AS n FROM preferencias_email WHERE email=%s", (f"ana@{a}",)).fetchone()["n"] == 0
    assert adm.execute("UPDATE preferencias_email SET resumo='nenhum' WHERE email<>%s", (f"adm@{a}",)).rowcount == 0
    outro = como(o, "admin")
    assert outro.execute("SELECT count(*) AS n FROM preferencias_email").fetchone()["n"] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # o registro de envios é interno
        outro.execute("SELECT * FROM interno.envios_email")


# --- CRM (LST-67) ---------------------------------------------------------------------------

def test_crm_mesma_interface_nos_dois_bancos(banco):
    from lastro import crm

    b, a, o = banco
    adm = b.crm(a, f"adm@{a}", "admin")
    adm.garantir_padroes()
    b.crm(o, f"adm@{o}", "admin").garantir_padroes()
    ana, beto = b.crm(a, f"ana@{a}", "operador"), b.crm(a, f"beto@{a}", "operador")
    c1 = ana.criar_cliente({"nome": "Padaria", "documento": "11.222.333/0001-44"})
    beto.criar_cliente({"nome": "Mercado"})
    assert [c["nome"] for c in ana.clientes()] == ["Padaria"] and len(adm.clientes()) == 2
    assert ana.uso() == {"crm_clientes": 2, "crm_oportunidades": 0}  # a cota olha a empresa toda
    with pytest.raises(PermissionError):
        ana.criar_cliente({"nome": "x", "responsavel": f"beto@{a}"})
    op = ana.criar_oportunidade({"cliente_id": c1, "titulo": "t", "valor": 10})
    perdido = next(e["id"] for e in ana.etapas() if e["tipo"] == "perdido")
    assert ana.mover(op, perdido, ana.motivos()[0]["id"])["status"] == "perdida"
    ana.adicionar_contato(c1, {"nome": "Rita"})
    ana.criar_atividade({"tipo": "ligacao", "descricao": "x", "prazo": "2000-01-01", "cliente_id": c1})
    assert ana.atencao()[0]["nivel"] == "erro" and beto.atividades() == []
    with pytest.raises(crm.CrmNaoEncontrado):
        beto.cliente(c1)
    assert b.crm(o, f"adm@{o}", "admin").clientes() == [] and b.crm(o, f"adm@{o}", "admin").uso()["crm_clientes"] == 0
    with pytest.raises(PermissionError):
        ana.criar_campo("cliente", "x", "texto")


def test_rls_crm_operador_e_outra_empresa(dois_tokens, banco_pg):
    import psycopg

    a, o, como = dois_tokens
    b = banco_pg
    b.crm(a, f"adm@{a}", "admin").garantir_padroes()
    c_ana = b.crm(a, f"ana@{a}", "operador").criar_cliente({"nome": "da Ana"})
    c_beto = b.crm(a, f"beto@{a}", "operador").criar_cliente({"nome": "do Beto"})
    ana = como(a, "operador", f"ana@{a}")
    assert [r["nome"] for r in ana.execute("SELECT nome FROM crm_clientes").fetchall()] == ["da Ana"]
    assert ana.execute("UPDATE crm_clientes SET nome='x' WHERE id=%s", (c_beto,)).rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # passar o próprio cliente para outro
        ana.execute("UPDATE crm_clientes SET responsavel=%s WHERE id=%s", (f"beto@{a}", c_ana))
    ana.rollback()
    ana.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # contato em cliente que não vê
        ana.execute("INSERT INTO crm_contatos (tenant_id, cliente_id, nome) VALUES (%s,%s,'z')", (a, c_beto))
    ana.rollback()
    ana.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # operador não mexe no funil
        ana.execute("INSERT INTO crm_etapas (tenant_id, nome, ordem, tipo) VALUES (%s,'x',9,'aberta')", (a,))
    ana.rollback()
    ana.execute("SET ROLE authenticated")
    assert ana.execute("SELECT clientes FROM crm_uso()").fetchone()["clientes"] == 2
    leitor = como(a, "leitor", f"lei@{a}")
    assert leitor.execute("SELECT count(*) AS n FROM crm_clientes").fetchone()["n"] == 0
    assert leitor.execute("SELECT count(*) AS n FROM crm_etapas").fetchone()["n"] == 0
    outro = como(o, "admin")
    assert outro.execute("SELECT count(*) AS n FROM crm_clientes").fetchone()["n"] == 0
    assert outro.execute("SELECT clientes FROM crm_uso()").fetchone()["clientes"] == 0


def test_tarefas_mesma_interface_nos_dois_bancos(banco):
    from lastro import tarefas

    b, a, o = banco
    adm, ana = b.tarefas(a, f"adm@{a}", "admin"), b.tarefas(a, f"ana@{a}", "operador")
    t1 = adm.criar({"titulo": "Conferir", "prazo": "2000-01-01", "responsavel": f"ana@{a}"})
    adm.criar({"titulo": "Minha", "prazo": "2999-01-01"})
    assert [t["id"] for t in ana.lista("atrasadas")] == [t1] and len(adm.lista("equipe")) == 2
    assert ana.uso() == 2 and b.repo(a, f"adm@{a}", "admin").uso_cota()["tarefas_abertas"] == 2
    with pytest.raises(PermissionError):
        ana.criar({"titulo": "x", "prazo": "2999-01-01", "responsavel": f"adm@{a}"})
    prox = ana.criar({"titulo": "Semanal", "prazo": "2999-01-01", "recorrencia": "semanal"})
    assert ana.tarefa(ana.mudar_situacao(prox, "feita")["proxima"])["prazo"] == "2999-01-08"
    assert ana.atencao()["atrasadas"] == 1
    with pytest.raises(tarefas.TarefaNaoEncontrada):
        b.tarefas(o, f"adm@{o}", "admin").tarefa(t1)
    assert b.tarefas(o, f"adm@{o}", "admin").uso() == 0


def test_rls_tarefas_dono_e_outra_empresa(dois_tokens, banco_pg):
    import psycopg

    a, o, como = dois_tokens
    t_ana = banco_pg.tarefas(a, f"adm@{a}", "admin").criar({"titulo": "da Ana", "prazo": "2999-01-01", "responsavel": f"ana@{a}"})
    t_beto = banco_pg.tarefas(a, f"adm@{a}", "admin").criar({"titulo": "do Beto", "prazo": "2999-01-01", "responsavel": f"beto@{a}"})
    ana = como(a, "leitor", f"ana@{a}")
    assert [r["titulo"] for r in ana.execute("SELECT titulo FROM tarefas").fetchall()] == ["da Ana"]
    assert ana.execute("UPDATE tarefas SET situacao='feita' WHERE id=%s", (t_beto,)).rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # passar a própria tarefa para outro
        ana.execute("UPDATE tarefas SET responsavel=%s WHERE id=%s", (f"beto@{a}", t_ana))
    ana.rollback()
    ana.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # nem apagar
        ana.execute("DELETE FROM tarefas WHERE id=%s", (t_ana,))
    ana.rollback()
    ana.execute("SET ROLE authenticated")
    assert ana.execute("SELECT abertas FROM tarefas_uso()").fetchone()["abertas"] == 2
    ges = como(a, "gestor", f"ges@{a}")
    assert ges.execute("SELECT count(*) AS n FROM tarefas").fetchone()["n"] == 2
    outro = como(o, "admin")
    assert outro.execute("SELECT count(*) AS n FROM tarefas").fetchone()["n"] == 0
    assert outro.execute("SELECT abertas FROM tarefas_uso()").fetchone()["abertas"] == 0


def test_financeiro_mesma_interface_nos_dois_bancos(banco):
    from lastro import financeiro as fin

    b, a, o = banco
    adm, ges = b.financeiro(a, f"adm@{a}", "admin"), b.financeiro(a, f"ges@{a}", "gestor")
    cats = {c["nome"]: c["id"] for c in adm.aplicar_plano("servicos")}
    adm.salvar_config({"saldo_inicial": 100, "saldo_data": "2026-01-01"})
    ids = ges.criar({"tipo": "receber", "descricao": "Contrato", "vencimento": "2026-02-10", "valor": 300, "categoria_id": cats["Serviços prestados"],
                     "repeticao": "parcelas", "parcelas": 3})
    ges.baixar(ids[0], "2026-02-11", 310)
    assert ges.uso() == 3 and b.repo(a, f"adm@{a}", "admin").uso_cota()["fin_lancamentos_mes"] == 3
    contas = ges.contas()
    assert [c["categoria"] for c in contas] == ["Serviços prestados"] * 3 and contas[0]["valor_pago"] == 310
    assert fin.saldo_realizado(contas, adm.config(), "2026-12-31") == 410
    adm.fechar("2026-02", fin.retrato(contas, adm.config(), "2026-02"))
    with pytest.raises(fin.MesFechado):
        ges.estornar(ids[0])
    assert adm.fechamentos()[0]["retrato"]["dre"]["resultado"] == 310
    with pytest.raises(PermissionError):
        b.financeiro(a, f"op@{a}", "operador").contas()
    assert b.financeiro(o, f"adm@{o}", "admin").contas() == [] and b.financeiro(o, f"adm@{o}", "admin").uso() == 0


def test_rls_financeiro_papeis_e_outra_empresa(dois_tokens, banco_pg):
    import psycopg

    a, o, como = dois_tokens
    banco_pg.financeiro(a, f"adm@{a}", "admin").criar({"tipo": "pagar", "descricao": "Aluguel", "vencimento": "2999-01-01", "valor": 10})
    op = como(a, "operador", f"op@{a}")
    assert op.execute("SELECT count(*) AS n FROM fin_contas").fetchone()["n"] == 0  # operador não vê o Financeiro
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        op.execute("INSERT INTO fin_contas (tenant_id, tipo, descricao, vencimento, valor, situacao, criado_por, criado_em) "
                   "VALUES (%s,'pagar','x','2999-01-01',1,'aberta','op',0)", (a,))
    op.rollback()
    ges = como(a, "gestor", f"ges@{a}")
    assert ges.execute("SELECT count(*) AS n FROM fin_contas").fetchone()["n"] == 1
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # categoria e fechamento são do admin
        ges.execute("INSERT INTO fin_categorias (tenant_id, nome, grupo_dre) VALUES (%s,'x','despesas')", (a,))
    ges.rollback()
    ges.execute("SET ROLE authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # ninguém apaga conta
        ges.execute("DELETE FROM fin_contas")
    ges.rollback()
    ges.execute("SET ROLE authenticated")
    assert ges.execute("SELECT n FROM fin_uso()").fetchone()["n"] == 1
    outro = como(o, "admin")
    assert outro.execute("SELECT count(*) AS n FROM fin_contas").fetchone()["n"] == 0


# ---- LST-78: idas ao banco por pedido no Postgres ----------------------------------------------

def test_consultas_por_pedido_do_inicio_no_postgres(url_pg, tmp_path, monkeypatch):
    """Início, Indicadores, Análises e Tarefas: uma transação por tela, aberta numa ida só (antes: 59 idas no Início)."""
    import importlib

    import psycopg
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    from lastro import api

    api = importlib.reload(api)
    t = f"idas{uuid.uuid4().hex[:6]}"
    api.banco.criar_tenant(t, "Idas")
    api.banco.criar_usuario(t, f"adm@{t}", "Adm", "admin", "senha-longa-de-teste")
    c = TestClient(api.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"adm@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    c.post("/api/fontes", headers=adm, files={"arquivo": ("orcamentos.csv", EXEMPLO.read_bytes(), "text/csv")})
    c.put("/api/modulos/tarefas", headers=adm, json={"ligado": True})
    idas = [0]
    original = psycopg.Connection.execute

    def contar(self, *a, **k):
        idas[0] += 1
        return original(self, *a, **k)

    monkeypatch.setattr(psycopg.Connection, "execute", contar)
    limites = {"/api/inicio": 16, "/api/indicadores": 8, "/api/demandas": 6, "/api/tarefas": 8, "/api/me": 6}
    medidas = {}
    for rota in limites:
        c.get(rota, headers=adm)
        idas[0] = 0
        assert c.get(rota, headers=adm).status_code == 200
        medidas[rota] = idas[0]
    api.banco.fechar()
    assert all(medidas[r] <= limites[r] for r in limites), medidas


def test_consultas_por_pedido_lotes_simultaneos_sem_impasse(url_pg, tmp_path, monkeypatch):
    """Vários Inícios ao mesmo tempo com pool pequeno: o lote segura uma conexão e as leituras de dono pedem outra.
    Se as duas viessem do mesmo pool, todos esperariam todos (impasse até o timeout do pool)."""
    import importlib
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from lastro.banco_postgres import BancoPostgres

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.setenv("LASTRO_BANCO_URL", url_pg)
    from lastro import api

    api = importlib.reload(api)
    api.banco.fechar()
    api.banco = BancoPostgres(url_pg, max_conexoes=2)
    for pool in (api.banco.pool, getattr(api.banco, "pool_dono", api.banco.pool)):
        pool.timeout = 5
    t = f"simul{uuid.uuid4().hex[:6]}"
    api.banco.criar_tenant(t, "Simultâneo")
    api.banco.criar_usuario(t, f"adm@{t}", "Adm", "admin", "senha-longa-de-teste")
    c = TestClient(api.app)
    adm = {"Authorization": "Bearer " + c.post("/api/login", json={"email": f"adm@{t}", "senha": "senha-longa-de-teste"}).json()["token"]}
    original = api.banco.usuarios

    def devagar(tenant):  # alarga a janela em que o lote está aberto e a leitura de dono é pedida
        import time

        time.sleep(0.3)
        return original(tenant)

    monkeypatch.setattr(api.banco, "usuarios", devagar)
    with ThreadPoolExecutor(8) as ex:
        status = list(ex.map(lambda _: TestClient(api.app).get("/api/inicio", headers=adm).status_code, range(8)))
    api.banco.fechar()
    assert status == [200] * 8, status
