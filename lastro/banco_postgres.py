"""Banco da plataforma no Postgres do Supabase, com a RLS valendo também para o backend (ADR 0008).

Cada operação do `RepoPostgres` roda numa transação aberta como `authenticated`, com as claims
do usuário em `request.jwt.claims`. As políticas de `supabase/migrations` decidem o que a linha
mostra; o filtro por tenant no SQL fica como segunda trava, não como a única.
"""

from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from typing import Iterator

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .banco import (
    CAMPOS_CARGA_ATUALIZAVEIS,
    SQL_METRICA,
    confere_senha,
    evento_demo,
    gerar_senha_provisoria,
    hash_senha,
    hora_cheia,
    validar_nova_senha,
)


def claims(tenant: str, email: str, papel: str) -> str:
    return json.dumps({"role": "authenticated", "email": email.lower(), "app_metadata": {"tenant_id": tenant, "papel": papel}})


class BancoPostgres:
    def __init__(self, url: str, max_conexoes: int = 4):
        # prepare_threshold=None: o pooler do Supabase em modo transação não aceita prepared statements.
        # autocommit=True: a transação é aberta à mão, junto com as claims, numa ida só ao banco (LST-78).
        kwargs = {"row_factory": dict_row, "prepare_threshold": None, "autocommit": True}
        self.pool = ConnectionPool(url, min_size=1, max_size=max_conexoes, open=True, kwargs=kwargs)
        # Dono do banco num pool à parte: um pedido em lote segura uma conexão de `pool` e pode pedir uma leitura de
        # dono; quem segura uma conexão de `pool_dono` nunca espera outra, então não há espera em círculo (LST-78).
        self.pool_dono = ConnectionPool(url, min_size=1, max_size=max_conexoes, open=True, kwargs=kwargs)
        self._local = threading.local()  # lote aberto nesta thread (um pedido síncrono roda inteiro numa thread)

    @contextmanager
    def _como(self, tenant: str, email: str, papel: str) -> Iterator[Connection]:
        """Transação como `authenticated` com as claims do usuário. BEGIN, papel e claims vão numa ida só (LST-78:
        eram três). Dentro de um `lote` do mesmo usuário, reaproveita a transação aberta."""
        chave = (tenant, email.lower(), papel)
        aberta = getattr(self._local, "lote", None)
        if aberta is not None and aberta[0] == chave:
            yield aberta[1]
            return
        with self.pool.connection() as con:
            con.execute(sql.SQL("BEGIN; SELECT set_config('role', 'authenticated', true), set_config('request.jwt.claims', {}, true)")
                        .format(sql.Literal(claims(tenant, email, papel))))
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            con.execute("COMMIT")

    @contextmanager
    def lote(self, tenant: str, email: str, papel: str) -> Iterator[None]:
        """Uma transação para várias leituras do mesmo pedido (LST-78): cada consulta deixa de pagar BEGIN, claims e COMMIT."""
        if getattr(self._local, "lote", None) is not None:
            yield
            return
        with self._como(tenant, email, papel) as con:
            self._local.lote = ((tenant, email.lower(), papel), con)
            try:
                yield
            finally:
                self._local.lote = None

    def em_lote(self) -> bool:
        return getattr(self._local, "lote", None) is not None

    @contextmanager
    def _dono(self) -> Iterator[Connection]:
        """Conexão do dono do banco: só para login (antes de saber o tenant) e cadastro de tenant."""
        with self.pool_dono.connection() as con, con.transaction():
            yield con

    @contextmanager
    def _dono_leitura(self) -> Iterator[Connection]:
        """Dono do banco para um comando só (leitura ou um INSERT atômico): sem BEGIN/COMMIT, uma ida (LST-78)."""
        with self.pool_dono.connection() as con:
            yield con

    def ping(self) -> None:
        with self._dono() as con:
            con.execute("SELECT 1").fetchone()

    def registrar_metrica(self, status: int, ms: int, agora: float | None = None) -> None:
        agora = time.time() if agora is None else agora
        sql = SQL_METRICA.format(t="interno.metricas_api", h="to_timestamp(%s)", p="%s")
        with self._dono_leitura() as con:
            con.execute(sql, (hora_cheia(agora), int(400 <= status < 500), int(status >= 500), ms))

    def registrar_erro(self, metodo: str, rota: str, status: int, mensagem: str | None) -> None:
        with self._dono() as con:
            con.execute("INSERT INTO interno.erros_api (metodo, rota, status, mensagem) VALUES (%s,%s,%s,%s)",
                        (metodo, rota[:200], status, (mensagem or "")[:500] or None))
            con.execute("DELETE FROM interno.erros_api WHERE em < now() - interval '30 days'")

    def erros(self, limite: int = 50) -> list[dict]:
        with self._dono() as con:
            return [dict(r) for r in con.execute("SELECT * FROM interno.erros_api ORDER BY id DESC LIMIT %s", (limite,))]

    def registrar_demo(self, etapa: str, **campos: object) -> None:
        e = evento_demo(etapa, **campos)  # type: ignore[arg-type]
        with self._dono() as con:
            con.execute("INSERT INTO interno.demo_eventos (etapa, duracao_ms, faixa_tamanho, n_colunas, visual, motivo) "
                        "VALUES (%s,%s,%s,%s,%s,%s)", tuple(e.values()))

    def eventos_demo(self) -> list[dict]:
        with self._dono() as con:
            return [dict(r) for r in con.execute(
                "SELECT etapa, duracao_ms, faixa_tamanho, n_colunas, visual, motivo FROM interno.demo_eventos ORDER BY id")]

    def metricas(self) -> list[dict]:
        with self._dono() as con:
            return [dict(r) for r in con.execute(
                "SELECT extract(epoch FROM hora)::float AS hora, requisicoes, erros_4xx, erros_5xx, latencia_ms "
                "FROM interno.metricas_api ORDER BY hora")]

    def criar_tenant(self, tenant_id: str, nome: str) -> None:
        with self._dono() as con:
            con.execute("INSERT INTO tenants (id, nome) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING", (tenant_id, nome))

    def nome_tenant(self, tenant_id: str) -> str | None:
        with self._dono_leitura() as con:
            r = con.execute("SELECT nome FROM tenants WHERE id = %s", (tenant_id,)).fetchone()
        return r["nome"] if r else None

    def criar_usuario(self, tenant_id: str, email: str, nome: str, papel: str, senha: str) -> None:
        with self._dono() as con:
            r = con.execute(
                # Só demo e primeiro admin. Nunca move um e-mail de empresa: conflito com outra empresa falha.
                "INSERT INTO usuarios (email, tenant_id, nome, papel, senha_hash) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT (email) DO UPDATE SET nome=excluded.nome, papel=excluded.papel, senha_hash=excluded.senha_hash "
                "WHERE usuarios.tenant_id = excluded.tenant_id RETURNING email",
                (email.lower(), tenant_id, nome, papel, hash_senha(senha)),
            ).fetchone()
            if r is None:
                raise PermissionError("este e-mail já pertence a outra empresa")

    def trancar_usuario(self, tenant_id: str, email: str) -> bool:
        """Bloqueia o login trocando a senha por uma aleatória que ninguém conhece. Não apaga: o rastro aponta para o usuário."""
        import secrets

        with self._dono() as con:
            r = con.execute("UPDATE usuarios SET senha_hash=%s WHERE email=%s AND tenant_id=%s RETURNING email",
                            (hash_senha(secrets.token_urlsafe(32)), email.lower(), tenant_id)).fetchone()
            if r is not None:  # quem sai da equipe para de receber os números por e-mail (LST-66)
                con.execute(_SQL_PREF, (tenant_id, email.lower(), "nenhum", False))
        return r is not None

    def autenticar(self, email: str, senha: str) -> dict | None:
        with self._dono() as con:
            u = con.execute("SELECT u.*, t.nome AS empresa FROM usuarios u LEFT JOIN tenants t ON t.id = u.tenant_id "
                            "WHERE u.email=%s", (email.lower(),)).fetchone()
        if u and confere_senha(senha, u["senha_hash"]):
            return u
        return None

    def tenant_do_email(self, email: str) -> str | None:
        with self._dono() as con:
            r = con.execute("SELECT tenant_id FROM usuarios WHERE email=%s", (email.lower(),)).fetchone()
        return r["tenant_id"] if r else None

    # ---- contas (LST-32): conexão de dono, sempre filtrando pela empresa ---------------------
    def senha_provisoria(self, tenant: str, email: str, nome: str, papel: str) -> str:
        email = email.lower()
        senha = gerar_senha_provisoria()
        with self._dono() as con:
            dono = con.execute("SELECT tenant_id FROM usuarios WHERE email=%s FOR UPDATE", (email,)).fetchone()
            if dono and dono["tenant_id"] != tenant:
                raise PermissionError("este e-mail já pertence a outra empresa")
            if dono:
                con.execute("UPDATE usuarios SET nome=%s, papel=%s, senha_hash=%s, trocar_senha=true WHERE email=%s AND tenant_id=%s",
                            (nome, papel, hash_senha(senha), email, tenant))
            else:
                con.execute("INSERT INTO usuarios (email, tenant_id, nome, papel, senha_hash, trocar_senha) VALUES (%s,%s,%s,%s,%s,true)",
                            (email, tenant, nome, papel, hash_senha(senha)))
        return senha

    def trocar_senha(self, email: str, atual: str, nova: str) -> bool:
        if not self.autenticar(email, atual):
            return False
        validar_nova_senha(atual, nova)
        with self._dono() as con:
            con.execute("UPDATE usuarios SET senha_hash=%s, trocar_senha=false WHERE email=%s", (hash_senha(nova), email.lower()))
        return True

    def usuarios(self, tenant: str) -> list[dict]:
        with self._dono_leitura() as con:
            return [dict(r) for r in con.execute(
                "SELECT email, nome, papel, trocar_senha FROM usuarios WHERE tenant_id=%s ORDER BY email", (tenant,))]

    def repo(self, tenant: str, email: str = "sistema@lastro", papel: str = "admin") -> RepoPostgres:
        return RepoPostgres(self, tenant, email, papel)

    def cargas_ativas(self) -> list[dict]:
        """Todas as empresas: só o executor agendado usa (conexão de dono)."""
        with self._dono() as con:
            return [dict(r) for r in con.execute(f"SELECT {_COLS_CARGA} FROM cargas WHERE ativa ORDER BY id").fetchall()]

    # ---- e-mail (LST-66): o agendador lê todas as empresas; o contador da cota é global --------
    def destinatarios_email(self) -> list[dict]:
        with self._dono() as con:
            return [dict(r) for r in con.execute(
                "SELECT u.tenant_id, u.email, u.nome, u.papel, p.resumo, p.alertas FROM usuarios u "
                "LEFT JOIN preferencias_email p ON p.tenant_id=u.tenant_id AND p.email=u.email ORDER BY u.tenant_id, u.email")]

    def descadastrar_email(self, tenant: str, email: str) -> bool:
        """Pelo link do e-mail, sem login: o token assinado já provou quem é."""
        with self._dono() as con:
            if not con.execute("SELECT 1 FROM usuarios WHERE tenant_id=%s AND email=%s", (tenant, email.lower())).fetchone():
                return False
            con.execute(_SQL_PREF, (tenant, email.lower(), "nenhum", False))
        return True

    def ja_enviados(self, tenant: str, email: str, chaves: list[str]) -> set[str]:
        if not chaves:
            return set()
        with self._dono() as con:
            return {r["chave"] for r in con.execute(
                "SELECT DISTINCT chave FROM interno.envios_email WHERE tenant_id=%s AND email=%s AND chave = ANY(%s)",
                (tenant, email.lower(), chaves))}

    def registrar_envio(self, tenant: str, email: str, tipo: str, chaves: list[str], status: str, dia: str, envio: str) -> None:
        with self._dono() as con:
            with con.cursor() as cur:
                cur.executemany("INSERT INTO interno.envios_email (envio, dia, tenant_id, email, tipo, chave, status) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                                [(envio, dia, tenant, email.lower(), tipo, c, status) for c in chaves])
            con.execute("DELETE FROM interno.envios_email WHERE em < now() - interval '90 days'")

    def envios_no_dia(self, dia: str) -> int:
        with self._dono() as con:
            return int(con.execute("SELECT count(DISTINCT envio) AS n FROM interno.envios_email WHERE dia=%s AND status='enviado'",
                                   (dia,)).fetchone()["n"])

    def retidos_por_cota(self, tenant: str, dia: str) -> int:
        with self._dono_leitura() as con:
            return int(con.execute("SELECT count(DISTINCT envio) AS n FROM interno.envios_email WHERE tenant_id=%s AND dia=%s AND status='cota'",
                                   (tenant, dia)).fetchone()["n"])

    def crm(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (CrmRepo; import tardio)
        """Cada chamada do CRM é uma transação com as claims do usuário: a RLS da 0018 decide o que ele vê."""
        from .crm import CrmRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            with self._como(tenant, email, papel) as con:
                cur = con.execute(sql, params)
                return [dict(r) for r in cur.fetchall()] if cur.description else []

        return CrmRepo(executar, tenant, email, papel, sql_uso="SELECT clientes, oportunidades FROM crm_uso()")

    def tarefas(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (TarefasRepo; import tardio)
        """Como o CRM: cada chamada com as claims do usuário; a RLS da 0019 decide o que ele vê."""
        from .tarefas import TarefasRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            with self._como(tenant, email, papel) as con:
                cur = con.execute(sql, params)
                return [dict(r) for r in cur.fetchall()] if cur.description else []

        return TarefasRepo(executar, tenant, email, papel, sql_uso="SELECT abertas FROM tarefas_uso()")

    def financeiro(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (FinanceiroRepo; import tardio)
        """Como as tarefas: cada chamada com as claims do usuário; a RLS da 0020 só abre o Financeiro a admin e gestor."""
        from .financeiro import FinanceiroRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            with self._como(tenant, email, papel) as con:
                cur = con.execute(sql, params)
                return [dict(r) for r in cur.fetchall()] if cur.description else []

        return FinanceiroRepo(executar, tenant, email, papel, sql_uso="SELECT n FROM fin_uso()")

    def fechar(self) -> None:
        self.pool.close()
        self.pool_dono.close()


_SQL_PREF = ("INSERT INTO preferencias_email (tenant_id, email, resumo, alertas) VALUES (%s,%s,%s,%s) ON CONFLICT (tenant_id, email) "
             "DO UPDATE SET resumo=excluded.resumo, alertas=excluded.alertas, atualizado_em=now()")

_COLS_CARGA = (
    "id, tenant_id, fonte_id, saas, entidade, variaveis, chave, modo, hora, cota_diaria, marca_dagua, ultima_execucao, "
    "ultimo_status, ultimo_aviso, dia_cota, chamadas_no_dia, ativa, extract(epoch FROM criado_em)::float AS criado_em"
)


class RepoPostgres:
    """Mesma interface do `Repo` do SQLite; cada chamada é uma transação com as claims do usuário."""

    def __init__(self, banco: BancoPostgres, tenant: str, email: str, papel: str):
        self.banco, self.tenant, self.email, self.papel = banco, tenant, email.lower(), papel
        self._modulos: dict[str, bool] | None = None

    def _con(self):  # noqa: ANN202
        return self.banco._como(self.tenant, self.email, self.papel)

    @contextmanager
    def lote(self) -> Iterator[None]:
        """Leituras de um pedido numa transação só (LST-78)."""
        try:
            with self.banco.lote(self.tenant, self.email, self.papel):
                yield
        finally:
            self._modulos = None

    def registrar(self, ator: str, acao: str, detalhe: dict | str, demanda_id: int | None = None) -> None:
        if isinstance(detalhe, str):
            detalhe = {"texto": detalhe}
        with self._con() as con:
            con.execute(
                "INSERT INTO eventos (tenant_id, demanda_id, ator, acao, detalhe) VALUES (%s,%s,%s,%s,%s)",
                (self.tenant, demanda_id, ator, acao, Jsonb(json.loads(json.dumps(detalhe, default=str)))),
            )

    def eventos(self, demanda_id: int) -> list[dict]:
        with self._con() as con:
            rows = con.execute(
                "SELECT ator, acao, detalhe::text AS detalhe, extract(epoch FROM em)::float AS em FROM eventos "
                "WHERE tenant_id=%s AND demanda_id=%s ORDER BY id",
                (self.tenant, demanda_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def adicionar_fonte(self, nome: str, tipo: str, caminho: str) -> int:
        with self._con() as con:
            r = con.execute(
                "INSERT INTO fontes (tenant_id, nome, tipo, caminho) VALUES (%s,%s,%s,%s) RETURNING id",
                (self.tenant, nome, tipo, caminho),
            ).fetchone()
        return int(r["id"])

    def fontes(self, ids: list[int] | None = None) -> list[dict]:
        with self._con() as con:
            rows = con.execute(
                "SELECT id, tenant_id, nome, tipo, caminho, extract(epoch FROM criado_em)::float AS criado_em "
                "FROM fontes WHERE tenant_id=%s ORDER BY id",
                (self.tenant,),
            ).fetchall()
        return [dict(r) for r in rows if ids is None or r["id"] in ids]

    def criar_demanda(self, autor: str, pergunta: str, fontes: list[int]) -> int:
        validas = {f["id"] for f in self.fontes()}
        if not set(fontes) <= validas:
            raise PermissionError("fonte fora deste tenant")
        with self._con() as con:
            r = con.execute(
                "INSERT INTO demandas (tenant_id, autor, pergunta, fontes, status) VALUES (%s,%s,%s,%s,'nova') RETURNING id",
                (self.tenant, autor.lower(), pergunta, fontes),
            ).fetchone()
        return int(r["id"])

    def demanda(self, demanda_id: int) -> dict | None:
        with self._con() as con:
            r = con.execute(
                "SELECT id, tenant_id, autor, pergunta, fontes, status, grill, respostas, resultado, "
                "extract(epoch FROM criado_em)::float AS criado_em FROM demandas WHERE tenant_id=%s AND id=%s",
                (self.tenant, demanda_id),
            ).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["fontes"] = [int(x) for x in d["fontes"]]
        return d

    def demandas(self) -> list[dict]:
        with self._con() as con:
            rows = con.execute(
                "SELECT id, tenant_id, autor, pergunta, fontes, status, grill, respostas, resultado, "
                "extract(epoch FROM criado_em)::float AS criado_em FROM demandas WHERE tenant_id=%s ORDER BY id DESC",
                (self.tenant,),
            ).fetchall()
        return [{**dict(r), "fontes": [int(x) for x in r["fontes"]]} for r in rows]  # uma consulta, não uma por análise (LST-78)

    # ---- cargas agendadas (LST-7) ----------------------------------------------------
    def criar_carga(self, fonte_id: int, saas: str, entidade: str, variaveis: dict, chave: str = "id", modo: str = "real",
                    hora: int = 6, cota_diaria: int | None = None, marca_dagua: float | None = None) -> int:
        if fonte_id not in {f["id"] for f in self.fontes()}:
            raise PermissionError("fonte fora deste tenant")
        with self._con() as con:
            r = con.execute(
                "INSERT INTO cargas (tenant_id, fonte_id, saas, entidade, variaveis, chave, modo, hora, cota_diaria, marca_dagua) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (self.tenant, fonte_id, saas, entidade, Jsonb(variaveis), chave, modo, hora, cota_diaria, marca_dagua),
            ).fetchone()
        return int(r["id"])

    # ---- indicadores (LST-64) ---------------------------------------------------------------
    def indicadores(self) -> list[dict]:
        with self._con() as con:
            return [dict(r) for r in con.execute("SELECT * FROM indicadores WHERE tenant_id=%s AND ativo ORDER BY id", (self.tenant,))]

    def indicador(self, ind_id: int) -> dict | None:
        with self._con() as con:
            r = con.execute("SELECT * FROM indicadores WHERE tenant_id=%s AND id=%s AND ativo", (self.tenant, ind_id)).fetchone()
        return dict(r) if r else None

    def criar_indicador(self, nome: str, demanda_id: int | None, medida: dict, periodo: str, meta: float | None, sentido: str, autor: str,
                        origem: str = "analise", fonte_id: int | None = None) -> int:
        with self._con() as con:
            r = con.execute("INSERT INTO indicadores (tenant_id, nome, demanda_id, origem, fonte_id, medida, periodo, meta, sentido, criado_por) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                            (self.tenant, nome, demanda_id, origem, fonte_id, Jsonb(medida), periodo, meta, sentido, autor)).fetchone()
        return int(r["id"])

    def desativar_indicador(self, ind_id: int) -> None:
        with self._con() as con:
            con.execute("UPDATE indicadores SET ativo=false WHERE tenant_id=%s AND id=%s", (self.tenant, ind_id))

    def gravar_valor_indicador(self, ind_id: int, snap: dict) -> None:
        with self._con() as con:
            con.execute("INSERT INTO indicador_valores (tenant_id, indicador_id, em, valor, anterior, variacao, ate, rotulo, alertas) "
                        "VALUES (%s,%s,to_timestamp(%s),%s,%s,%s,%s,%s,%s)",
                        (self.tenant, ind_id, snap.get("em", time.time()), snap.get("valor"), snap.get("anterior"), snap.get("variacao"),
                         snap.get("ate"), snap.get("rotulo", ""), Jsonb(snap.get("alertas", []))))

    def valores_indicador(self, ind_id: int, limite: int = 24) -> list[dict]:
        with self._con() as con:
            rows = [dict(r) for r in con.execute(
                "SELECT id, indicador_id, extract(epoch FROM em) AS em, valor, anterior, variacao, ate::text AS ate, rotulo, alertas "
                "FROM indicador_valores WHERE tenant_id=%s AND indicador_id=%s ORDER BY em DESC, id DESC LIMIT %s", (self.tenant, ind_id, limite))]
        return [r | {"em": float(r["em"])} for r in reversed(rows)]

    # ---- e-mail (LST-66): a RLS só deixa cada um ver e mudar a própria preferência ------------
    def preferencia_email(self, email: str) -> dict | None:
        with self._con() as con:
            r = con.execute("SELECT resumo, alertas FROM preferencias_email WHERE tenant_id=%s AND email=%s",
                            (self.tenant, email.lower())).fetchone()
        return {"resumo": r["resumo"], "alertas": bool(r["alertas"])} if r else None

    def definir_preferencia_email(self, email: str, resumo: str, alertas: bool) -> None:
        with self._con() as con:
            con.execute(_SQL_PREF, (self.tenant, email.lower(), resumo, alertas))

    # ---- módulos (LST-61, ADR 0012) --------------------------------------------------------
    def modulos(self) -> dict[str, bool]:
        if self._modulos is not None:  # dentro de um lote a escolha não muda: uma leitura por tela (LST-78)
            return dict(self._modulos)
        with self._con() as con:
            escolhas = {r["modulo"]: r["ligado"] for r in con.execute(
                "SELECT modulo, ligado FROM tenant_modulos WHERE tenant_id=%s", (self.tenant,))}
        if self.banco.em_lote():
            self._modulos = escolhas
        return dict(escolhas)

    def definir_modulo(self, modulo: str, ligado: bool, autor: str) -> None:
        with self._con() as con:
            con.execute("INSERT INTO tenant_modulos (tenant_id, modulo, ligado, atualizado_por) VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT (tenant_id, modulo) DO UPDATE SET ligado=excluded.ligado, atualizado_em=now(), "
                        "atualizado_por=excluded.atualizado_por", (self.tenant, modulo, ligado, autor))

    def uso_cota(self) -> dict[str, int]:
        with self._con() as con:
            r = con.execute(
                "SELECT (SELECT count(*) FROM demandas WHERE tenant_id=%s "
                "        AND criado_em >= date_trunc('month', now() AT TIME ZONE 'America/Sao_Paulo') AT TIME ZONE 'America/Sao_Paulo') AS analises,"
                "       (SELECT count(*) FROM fontes WHERE tenant_id=%s AND nome NOT IN ('crm_oportunidades','crm_clientes','fin_contas')) AS fontes,"
                "       (SELECT count(*) FROM indicadores WHERE tenant_id=%s AND ativo) AS indicadores,"
                "       u.clientes AS crm_clientes, u.oportunidades AS crm_oportunidades, (SELECT abertas FROM tarefas_uso()) AS tarefas, (SELECT n FROM fin_uso()) AS fin"
                " FROM crm_uso() u",
                (self.tenant, self.tenant, self.tenant)).fetchone()
        return {"analises_mes": int(r["analises"]), "fontes": int(r["fontes"]), "indicadores": int(r["indicadores"]),
                "crm_clientes": int(r["crm_clientes"]), "crm_oportunidades": int(r["crm_oportunidades"]), "tarefas_abertas": int(r["tarefas"]),
                "fin_lancamentos_mes": int(r["fin"])}

    def cargas(self) -> list[dict]:
        with self._con() as con:
            return [dict(r) for r in con.execute(f"SELECT {_COLS_CARGA} FROM cargas WHERE tenant_id=%s ORDER BY id", (self.tenant,))]

    def carga(self, carga_id: int) -> dict | None:
        with self._con() as con:
            r = con.execute(f"SELECT {_COLS_CARGA} FROM cargas WHERE tenant_id=%s AND id=%s", (self.tenant, carga_id)).fetchone()
        return dict(r) if r else None

    def atualizar_carga(self, carga_id: int, **campos: object) -> None:
        if not set(campos) <= CAMPOS_CARGA_ATUALIZAVEIS:
            raise ValueError(sorted(set(campos) - CAMPOS_CARGA_ATUALIZAVEIS))
        sets = ", ".join(f"{k}=%s" for k in campos)
        with self._con() as con:
            con.execute(f"UPDATE cargas SET {sets} WHERE tenant_id=%s AND id=%s", (*campos.values(), self.tenant, carga_id))

    def atualizar_demanda(self, demanda_id: int, **campos: object) -> None:
        sets, vals = [], []
        for k, v in campos.items():
            if k not in {"status", "grill", "respostas", "resultado"}:
                raise ValueError(k)
            sets.append(f"{k}=%s")
            if k == "status":
                vals.append(v)
            else:
                vals.append(Jsonb(json.loads(v) if isinstance(v, str) else json.loads(json.dumps(v, default=str))))
        with self._con() as con:
            con.execute(f"UPDATE demandas SET {', '.join(sets)} WHERE tenant_id=%s AND id=%s", (*vals, self.tenant, demanda_id))

