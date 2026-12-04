"""Banco da plataforma: SQLite local ou Postgres do Supabase com RLS (`banco_postgres.py`, ADR 0008).

Os dois ficam atrás da mesma interface: `abrir_banco(cfg)` devolve um banco com `criar_tenant`,
`criar_usuario`, `autenticar`, `ping` e `repo(tenant, email, papel)`.

Toda leitura e escrita passa por `Repo`, que recebe o tenant na construção e filtra
por ele em todas as consultas: é o equivalente local da RLS.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Self

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tenants (id TEXT PRIMARY KEY, nome TEXT NOT NULL, criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS usuarios (
  email TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL,
  papel TEXT NOT NULL CHECK (papel IN ('admin','gestor','analista','revisor','demandante','operador','leitor')),
  senha_hash TEXT NOT NULL, trocar_senha INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS fontes (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL,
  tipo TEXT NOT NULL, caminho TEXT NOT NULL, criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS demandas (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), autor TEXT NOT NULL,
  pergunta TEXT NOT NULL, fontes TEXT NOT NULL, status TEXT NOT NULL,
  grill TEXT NOT NULL DEFAULT '[]', respostas TEXT NOT NULL DEFAULT '{}',
  resultado TEXT NOT NULL DEFAULT '{}', criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cargas (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), fonte_id INTEGER NOT NULL REFERENCES fontes(id),
  saas TEXT NOT NULL, entidade TEXT NOT NULL, variaveis TEXT NOT NULL DEFAULT '{}', chave TEXT NOT NULL DEFAULT 'id',
  modo TEXT NOT NULL DEFAULT 'real', hora INTEGER NOT NULL DEFAULT 6, cota_diaria INTEGER,
  marca_dagua REAL, ultima_execucao REAL, ultimo_status TEXT NOT NULL DEFAULT 'nunca', ultimo_aviso TEXT NOT NULL DEFAULT '',
  dia_cota TEXT NOT NULL DEFAULT '', chamadas_no_dia INTEGER NOT NULL DEFAULT 0, ativa INTEGER NOT NULL DEFAULT 1,
  criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, demanda_id INTEGER, ator TEXT NOT NULL,
  acao TEXT NOT NULL, detalhe TEXT NOT NULL, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS demo_eventos (
  id INTEGER PRIMARY KEY, em REAL NOT NULL, etapa TEXT NOT NULL, duracao_ms INTEGER, faixa_tamanho TEXT,
  n_colunas INTEGER, visual TEXT, motivo TEXT);
CREATE TABLE IF NOT EXISTS tenant_modulos (
  tenant_id TEXT NOT NULL REFERENCES tenants(id), modulo TEXT NOT NULL, ligado INTEGER NOT NULL,
  atualizado_em REAL NOT NULL, atualizado_por TEXT NOT NULL, PRIMARY KEY (tenant_id, modulo));
CREATE TABLE IF NOT EXISTS indicadores (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL, demanda_id INTEGER,
  origem TEXT NOT NULL DEFAULT 'analise' CHECK (origem IN ('analise','modelo','livre','crm','financeiro')), fonte_id INTEGER, medida TEXT NOT NULL, periodo TEXT NOT NULL CHECK (periodo IN ('mes','total')), meta REAL,
  sentido TEXT NOT NULL DEFAULT 'maior' CHECK (sentido IN ('maior','menor')), ativo INTEGER NOT NULL DEFAULT 1,
  criado_por TEXT NOT NULL, criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS indicador_valores (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), indicador_id INTEGER NOT NULL REFERENCES indicadores(id),
  em REAL NOT NULL, valor REAL, anterior REAL, variacao REAL, ate TEXT, rotulo TEXT NOT NULL DEFAULT '', alertas TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS preferencias_email (
  tenant_id TEXT NOT NULL REFERENCES tenants(id), email TEXT NOT NULL,
  resumo TEXT NOT NULL CHECK (resumo IN ('nenhum','diario','semanal')), alertas INTEGER NOT NULL,
  atualizado_em REAL NOT NULL, PRIMARY KEY (tenant_id, email));
CREATE TABLE IF NOT EXISTS envios_email (
  id INTEGER PRIMARY KEY, envio TEXT NOT NULL, dia TEXT NOT NULL, em REAL NOT NULL, tenant_id TEXT NOT NULL, email TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('resumo','alerta')), chave TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('enviado','cota','falhou')));
CREATE INDEX IF NOT EXISTS envios_email_dia ON envios_email (dia, status);
CREATE INDEX IF NOT EXISTS envios_email_chave ON envios_email (tenant_id, email, chave);
CREATE TABLE IF NOT EXISTS crm_etapas (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL, ordem INTEGER NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('aberta','ganho','perdido')));
CREATE TABLE IF NOT EXISTS crm_motivos (id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS crm_campos (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), entidade TEXT NOT NULL CHECK (entidade IN ('cliente','oportunidade')),
  nome TEXT NOT NULL, tipo TEXT NOT NULL CHECK (tipo IN ('texto','numero','data','lista')), opcoes TEXT NOT NULL DEFAULT '[]', ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS crm_clientes (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL, documento TEXT, email TEXT, telefone TEXT,
  responsavel TEXT NOT NULL, campos TEXT NOT NULL DEFAULT '{}', criado_em REAL NOT NULL, criado_por TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS crm_contatos (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), cliente_id INTEGER NOT NULL REFERENCES crm_clientes(id),
  nome TEXT NOT NULL, email TEXT, telefone TEXT, cargo TEXT);
CREATE TABLE IF NOT EXISTS crm_oportunidades (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), cliente_id INTEGER NOT NULL REFERENCES crm_clientes(id),
  titulo TEXT NOT NULL, valor REAL NOT NULL DEFAULT 0, etapa_id INTEGER NOT NULL REFERENCES crm_etapas(id), responsavel TEXT NOT NULL,
  previsao TEXT, status TEXT NOT NULL CHECK (status IN ('aberta','ganha','perdida')), motivo_id INTEGER REFERENCES crm_motivos(id),
  motivo_obs TEXT, fechada_em REAL, campos TEXT NOT NULL DEFAULT '{}', criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS crm_atividades (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), tipo TEXT NOT NULL CHECK (tipo IN ('ligacao','reuniao','tarefa')),
  descricao TEXT NOT NULL, prazo TEXT NOT NULL, cliente_id INTEGER NOT NULL REFERENCES crm_clientes(id),
  oportunidade_id INTEGER REFERENCES crm_oportunidades(id), responsavel TEXT NOT NULL, feita INTEGER NOT NULL DEFAULT 0,
  feita_em REAL, criado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tarefas (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), titulo TEXT NOT NULL, descricao TEXT,
  responsavel TEXT NOT NULL, prazo TEXT NOT NULL, situacao TEXT NOT NULL CHECK (situacao IN ('a_fazer','fazendo','feita','cancelada')),
  origem TEXT NOT NULL DEFAULT 'manual' CHECK (origem IN ('manual','indicador','analise','crm_cliente','crm_oportunidade')),
  origem_id INTEGER, origem_rotulo TEXT, recorrencia TEXT CHECK (recorrencia IN ('semanal','mensal')),
  criado_por TEXT NOT NULL, criado_em REAL NOT NULL, concluida_em REAL);
CREATE INDEX IF NOT EXISTS tarefas_resp ON tarefas (tenant_id, responsavel, situacao, prazo);
CREATE TABLE IF NOT EXISTS fin_config (
  tenant_id TEXT PRIMARY KEY REFERENCES tenants(id), saldo_inicial REAL NOT NULL DEFAULT 0, saldo_data TEXT,
  origem TEXT NOT NULL DEFAULT 'lastro' CHECK (origem IN ('lastro','erp')), erp TEXT, plano TEXT, atualizado_em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fin_categorias (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), nome TEXT NOT NULL,
  grupo_dre TEXT NOT NULL CHECK (grupo_dre IN ('receita_bruta','impostos','custos','despesas','financeiras')), ativa INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS fin_contas (
  id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), tipo TEXT NOT NULL CHECK (tipo IN ('pagar','receber')),
  descricao TEXT NOT NULL, parceiro TEXT, categoria_id INTEGER REFERENCES fin_categorias(id), vencimento TEXT NOT NULL, valor REAL NOT NULL,
  situacao TEXT NOT NULL CHECK (situacao IN ('aberta','quitada','cancelada')), pago_em TEXT, valor_pago REAL, grupo TEXT, parcela TEXT,
  criado_por TEXT NOT NULL, criado_em REAL NOT NULL);
CREATE INDEX IF NOT EXISTS fin_contas_venc ON fin_contas (tenant_id, vencimento);
CREATE TABLE IF NOT EXISTS fin_fechamentos (
  tenant_id TEXT NOT NULL REFERENCES tenants(id), mes TEXT NOT NULL, retrato TEXT NOT NULL, fechado INTEGER NOT NULL DEFAULT 1,
  fechado_por TEXT NOT NULL, fechado_em REAL NOT NULL, PRIMARY KEY (tenant_id, mes));
CREATE TABLE IF NOT EXISTS erros_api (
  id INTEGER PRIMARY KEY, em REAL NOT NULL, metodo TEXT NOT NULL, rota TEXT NOT NULL, status INTEGER NOT NULL, mensagem TEXT);
CREATE TABLE IF NOT EXISTS metricas_api (
  hora REAL PRIMARY KEY, requisicoes INTEGER NOT NULL DEFAULT 0, erros_4xx INTEGER NOT NULL DEFAULT 0,
  erros_5xx INTEGER NOT NULL DEFAULT 0, latencia_ms INTEGER NOT NULL DEFAULT 0);
"""

FONTES_CRM = ("crm_oportunidades", "crm_clientes", "fin_contas")  # instantâneos do CRM e do Financeiro (LST-67 e 69): fora da cota de fontes
FONTES_CRM_SQL = "('crm_oportunidades','crm_clientes','fin_contas')"

SQL_METRICA = (  # uma linha por hora (LST-26); o mesmo SQL serve ao SQLite e ao Postgres
    "INSERT INTO {t} (hora, requisicoes, erros_4xx, erros_5xx, latencia_ms) VALUES ({h}, 1, {p}, {p}, {p}) "
    "ON CONFLICT (hora) DO UPDATE SET requisicoes = {t}.requisicoes + 1, erros_4xx = {t}.erros_4xx + excluded.erros_4xx, "
    "erros_5xx = {t}.erros_5xx + excluded.erros_5xx, latencia_ms = {t}.latencia_ms + excluded.latencia_ms"
)


DEMO_ETAPAS = {"subiu", "recusou", "painel", "painel_falhou", "desistiu", "clicou_contato"}
DEMO_FAIXAS = {"até 100 KB", "100 KB a 1 MB", "1 a 5 MB"}
DEMO_VISUAIS = {"ranking", "tabela", "evolucao", "numero"}
DEMO_MOTIVOS = {"formato", "tamanho", "linhas", "leitura", "limite_ip", "fila", "prazo"}


def evento_demo(etapa: str, duracao_ms: int | None = None, faixa_tamanho: str | None = None, n_colunas: int | None = None,
                visual: str | None = None, motivo: str | None = None) -> dict:
    """Evento do funil da demonstração (LST-44) só com valores de lista fechada: nada do visitante entra."""
    if etapa not in DEMO_ETAPAS:
        raise ValueError(f"etapa desconhecida: {etapa}")
    return {"etapa": etapa, "duracao_ms": int(duracao_ms) if duracao_ms is not None else None,
            "faixa_tamanho": faixa_tamanho if faixa_tamanho in DEMO_FAIXAS else None,
            "n_colunas": int(n_colunas) if isinstance(n_colunas, int) and 0 <= n_colunas <= 10_000 else None,
            "visual": visual if visual in DEMO_VISUAIS else None, "motivo": motivo if motivo in DEMO_MOTIVOS else None}


def hora_cheia(agora: float) -> float:
    return agora - agora % 3600

CAMPOS_CARGA_ATUALIZAVEIS = {"marca_dagua", "ultima_execucao", "ultimo_status", "ultimo_aviso", "dia_cota", "chamadas_no_dia", "ativa", "hora", "cota_diaria"}
PAPEIS_QUE_DEMANDAM = {"admin", "gestor", "analista", "demandante"}  # LST-61: gestor e analista também abrem análises
PAPEIS_QUE_REVISAM = {"admin", "revisor"}


class _Resultado:
    """Cursor já lido: as linhas saem dentro da trava, então outra thread não intercala um fetch no meio."""

    def __init__(self, cur: sqlite3.Cursor) -> None:
        self.description = cur.description
        self._linhas = cur.fetchall() if cur.description else []
        self.lastrowid, self.rowcount, self._i = cur.lastrowid, cur.rowcount, 0

    def fetchone(self) -> Any:
        if self._i >= len(self._linhas):
            return None
        self._i += 1
        return self._linhas[self._i - 1]

    def fetchall(self) -> list:
        resto, self._i = self._linhas[self._i:], len(self._linhas)
        return resto

    def __iter__(self) -> Iterator:
        return iter(self.fetchall())


class ConexaoSerializada:
    """Uma conexão SQLite para o servidor inteiro, usada por várias threads do FastAPI. O `sqlite3` do Python não aceita
    duas threads no mesmo objeto ao mesmo tempo ("bad parameter or other API misuse", LST-77): cada chamada passa por
    uma trava. Só o modo local usa SQLite; produção é Postgres."""

    def __init__(self, con: sqlite3.Connection) -> None:
        self._con, self._trava = con, threading.RLock()

    def execute(self, sql: str, params: Any = ()) -> _Resultado:
        with self._trava:
            return _Resultado(self._con.execute(sql, params))

    def executemany(self, sql: str, params: Any) -> _Resultado:
        with self._trava:
            return _Resultado(self._con.executemany(sql, params))

    def executescript(self, sql: str) -> None:
        with self._trava:
            self._con.executescript(sql)

    def commit(self) -> None:
        with self._trava:
            self._con.commit()

    def rollback(self) -> None:
        with self._trava:
            self._con.rollback()

    def close(self) -> None:
        with self._trava:
            self._con.close()

    def __enter__(self) -> Self:  # `with con:` é uma transação: a trava fica com esta thread até o fim
        self._trava.acquire()
        self._con.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self._con.__exit__(*exc)
        finally:
            self._trava.release()

    def __getattr__(self, nome: str) -> Any:
        return getattr(self._con, nome)


def conectar(caminho: Path) -> ConexaoSerializada:
    con = sqlite3.connect(caminho, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    colunas = {r["name"] for r in con.execute("PRAGMA table_info(usuarios)")}
    if "trocar_senha" not in colunas:  # banco local criado antes do LST-32
        con.execute("ALTER TABLE usuarios ADD COLUMN trocar_senha INTEGER NOT NULL DEFAULT 0")
        con.commit()
    ind = {r["name"]: r for r in con.execute("PRAGMA table_info(indicadores)")}
    sql_ind = con.execute("SELECT sql FROM sqlite_master WHERE name='indicadores'").fetchone()[0]
    if "origem" not in ind or ind["demanda_id"]["notnull"] or "'financeiro'" not in sql_ind:
        extra = ", origem, fonte_id" if "origem" in ind else ""  # do LST-65 em diante (origens 'crm' e 'financeiro'): mantém origem e fonte
        # Banco local criado no LST-64: demanda_id era obrigatório e não havia origem nem fonte (LST-65). O SQLite não
        # muda NOT NULL com ALTER: refaz a tabela com o esquema novo e copia as linhas (ids mantidos, histórico intacto).
        con.executescript(f"""
            PRAGMA foreign_keys=OFF;
            ALTER TABLE indicadores RENAME TO indicadores_lst64;
            {ESQUEMA[ESQUEMA.index("CREATE TABLE IF NOT EXISTS indicadores ("):ESQUEMA.index("CREATE TABLE IF NOT EXISTS indicador_valores")]}
            INSERT INTO indicadores (id, tenant_id, nome, demanda_id, medida, periodo, meta, sentido, ativo, criado_por, criado_em{extra})
              SELECT id, tenant_id, nome, demanda_id, medida, periodo, meta, sentido, ativo, criado_por, criado_em{extra} FROM indicadores_lst64;
            DROP TABLE indicadores_lst64;
            PRAGMA foreign_keys=ON;
        """)
    return ConexaoSerializada(con)


SENHA_MINIMA = 12


class SenhaInvalida(ValueError):
    pass


def validar_nova_senha(atual: str, nova: str) -> None:
    if len(nova) < SENHA_MINIMA:
        raise SenhaInvalida(f"a nova senha precisa de pelo menos {SENHA_MINIMA} caracteres")
    if nova == atual:
        raise SenhaInvalida("a nova senha precisa ser diferente da atual")


def gerar_senha_provisoria() -> str:
    import secrets  # noqa: PLC0415

    return secrets.token_urlsafe(12)  # 16 caracteres; trocada no primeiro login


def hash_senha(senha: str, sal: bytes | None = None) -> str:
    sal = sal or os.urandom(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1)
    return sal.hex() + "$" + h.hex()


def confere_senha(senha: str, guardado: str) -> bool:
    sal, _ = guardado.split("$", 1)
    return hmac.compare_digest(hash_senha(senha, bytes.fromhex(sal)), guardado)


def emitir_token(segredo: str, email: str, tenant: str, papel: str, validade_s: int = 8 * 3600, trocar_senha: bool = False) -> str:
    dados = {"e": email, "t": tenant, "p": papel, "x": int(time.time()) + validade_s}
    if trocar_senha:  # senha provisória: o servidor só aceita a troca até ela acontecer (LST-32)
        dados["m"] = 1
    carga = json.dumps(dados).encode()
    b = urlsafe_b64encode(carga).decode().rstrip("=")
    assinatura = hmac.new(segredo.encode(), b.encode(), hashlib.sha256).hexdigest()
    return f"{b}.{assinatura}"


def ler_token(segredo: str, token: str) -> dict | None:
    try:
        b, assinatura = token.rsplit(".", 1)
    except ValueError:
        return None
    esperado = hmac.new(segredo.encode(), b.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperado, assinatura):
        return None
    carga = json.loads(urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    if carga["x"] < time.time():
        return None
    return carga


def criar_tenant(con: sqlite3.Connection, tenant_id: str, nome: str) -> None:
    con.execute("INSERT OR IGNORE INTO tenants VALUES (?,?,?)", (tenant_id, nome, time.time()))
    con.commit()


def criar_usuario(con: sqlite3.Connection, tenant_id: str, email: str, nome: str, papel: str, senha: str) -> None:
    # Só para a demo e a criação do primeiro admin (CLI). Convite pela tela usa senha_provisoria().
    # Nenhum dos dois move um e-mail de uma empresa para outra.
    dono = con.execute("SELECT tenant_id FROM usuarios WHERE email=?", (email.lower(),)).fetchone()
    if dono and dono["tenant_id"] != tenant_id:
        raise PermissionError("este e-mail já pertence a outra empresa")
    con.execute(
        "INSERT OR REPLACE INTO usuarios (email, tenant_id, nome, papel, senha_hash) VALUES (?,?,?,?,?)",
        (email.lower(), tenant_id, nome, papel, hash_senha(senha)),
    )
    con.commit()


def autenticar(con: sqlite3.Connection, email: str, senha: str) -> sqlite3.Row | None:
    u = con.execute("SELECT u.*, t.nome AS empresa FROM usuarios u LEFT JOIN tenants t ON t.id = u.tenant_id WHERE u.email=?",
                    (email.lower(),)).fetchone()
    if u and confere_senha(senha, u["senha_hash"]):
        return u
    return None


class Repo:
    """Acesso a dados preso a um tenant. Não existe método que leia outro tenant."""

    def __init__(self, con: sqlite3.Connection, tenant: str):
        self.con = con
        self.tenant = tenant

    def registrar(self, ator: str, acao: str, detalhe: dict | str, demanda_id: int | None = None) -> None:
        if not isinstance(detalhe, str):
            detalhe = json.dumps(detalhe, ensure_ascii=False, default=str)
        self.con.execute(
            "INSERT INTO eventos (tenant_id, demanda_id, ator, acao, detalhe, em) VALUES (?,?,?,?,?,?)",
            (self.tenant, demanda_id, ator, acao, detalhe, time.time()),
        )
        self.con.commit()

    def eventos(self, demanda_id: int) -> list[dict]:
        rows = self.con.execute(
            "SELECT ator, acao, detalhe, em FROM eventos WHERE tenant_id=? AND demanda_id=? ORDER BY id", (self.tenant, demanda_id)
        ).fetchall()
        return [dict(r) for r in rows]

    def adicionar_fonte(self, nome: str, tipo: str, caminho: str) -> int:
        cur = self.con.execute(
            "INSERT INTO fontes (tenant_id, nome, tipo, caminho, criado_em) VALUES (?,?,?,?,?)",
            (self.tenant, nome, tipo, caminho, time.time()),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fontes(self, ids: list[int] | None = None) -> list[dict]:
        rows = self.con.execute("SELECT * FROM fontes WHERE tenant_id=? ORDER BY id", (self.tenant,)).fetchall()
        lista = [dict(r) for r in rows]
        return [f for f in lista if ids is None or f["id"] in ids]

    def criar_demanda(self, autor: str, pergunta: str, fontes: list[int]) -> int:
        validas = {f["id"] for f in self.fontes()}
        if not set(fontes) <= validas:
            raise PermissionError("fonte fora deste tenant")
        cur = self.con.execute(
            "INSERT INTO demandas (tenant_id, autor, pergunta, fontes, status, criado_em) VALUES (?,?,?,?,?,?)",
            (self.tenant, autor, pergunta, json.dumps(fontes), "nova", time.time()),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def lote(self):  # noqa: ANN201
        """No SQLite local não há ida e volta de rede: o lote do Postgres (LST-78) aqui não faz nada."""
        from contextlib import nullcontext

        return nullcontext()

    def demanda(self, demanda_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM demandas WHERE tenant_id=? AND id=?", (self.tenant, demanda_id)).fetchone()
        if r is None:
            return None
        d = dict(r)
        for k in ("fontes", "grill", "respostas", "resultado"):
            d[k] = json.loads(d[k])
        return d

    def demandas(self) -> list[dict]:
        out = []
        for r in self.con.execute("SELECT * FROM demandas WHERE tenant_id=? ORDER BY id DESC", (self.tenant,)).fetchall():
            d = dict(r)
            for k in ("fontes", "grill", "respostas", "resultado"):
                d[k] = json.loads(d[k])
            out.append(d)
        return out  # uma consulta, não uma por análise (LST-78)

    # ---- cargas agendadas (LST-7) ----------------------------------------------------
    def criar_carga(self, fonte_id: int, saas: str, entidade: str, variaveis: dict, chave: str = "id", modo: str = "real",
                    hora: int = 6, cota_diaria: int | None = None, marca_dagua: float | None = None) -> int:
        if fonte_id not in {f["id"] for f in self.fontes()}:
            raise PermissionError("fonte fora deste tenant")
        cur = self.con.execute(
            "INSERT INTO cargas (tenant_id, fonte_id, saas, entidade, variaveis, chave, modo, hora, cota_diaria, marca_dagua, criado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (self.tenant, fonte_id, saas, entidade, json.dumps(variaveis), chave, modo, hora, cota_diaria, marca_dagua, time.time()),
        )
        self.con.commit()
        return int(cur.lastrowid)

    # ---- módulos (LST-61, ADR 0012) --------------------------------------------------------
    def modulos(self) -> dict[str, bool]:
        """Escolhas da empresa; o que não está aqui segue o padrão do catálogo (lastro.modulos.ligados)."""
        rows = self.con.execute("SELECT modulo, ligado FROM tenant_modulos WHERE tenant_id=?", (self.tenant,)).fetchall()
        return {r["modulo"]: bool(r["ligado"]) for r in rows}

    def definir_modulo(self, modulo: str, ligado: bool, autor: str) -> None:
        self.con.execute("INSERT INTO tenant_modulos (tenant_id, modulo, ligado, atualizado_em, atualizado_por) VALUES (?,?,?,?,?) "
                         "ON CONFLICT (tenant_id, modulo) DO UPDATE SET ligado=excluded.ligado, atualizado_em=excluded.atualizado_em, "
                         "atualizado_por=excluded.atualizado_por", (self.tenant, modulo, int(ligado), time.time(), autor))
        self.con.commit()

    def uso_cota(self) -> dict[str, int]:
        """Uso da cota grátis, contado nas tabelas que já existem: análises abertas no mês corrente e fontes."""
        inicio = time.mktime(time.localtime()[:2] + (1, 0, 0, 0, 0, 0, -1))
        analises = self.con.execute("SELECT count(*) FROM demandas WHERE tenant_id=? AND criado_em >= ?", (self.tenant, inicio)).fetchone()[0]
        fontes = self.con.execute(f"SELECT count(*) FROM fontes WHERE tenant_id=? AND nome NOT IN {FONTES_CRM_SQL}", (self.tenant,)).fetchone()[0]
        ind = self.con.execute("SELECT count(*) FROM indicadores WHERE tenant_id=? AND ativo=1", (self.tenant,)).fetchone()[0]
        cli = self.con.execute("SELECT count(*) FROM crm_clientes WHERE tenant_id=?", (self.tenant,)).fetchone()[0]
        ops = self.con.execute("SELECT count(*) FROM crm_oportunidades WHERE tenant_id=? AND status='aberta'", (self.tenant,)).fetchone()[0]
        tar = self.con.execute("SELECT count(*) FROM tarefas WHERE tenant_id=? AND situacao IN ('a_fazer','fazendo')", (self.tenant,)).fetchone()[0]
        fin = self.con.execute("SELECT count(*) FROM fin_contas WHERE tenant_id=? AND criado_em >= ?", (self.tenant, inicio)).fetchone()[0]
        return {"analises_mes": int(analises), "fontes": int(fontes), "indicadores": int(ind), "crm_clientes": int(cli), "crm_oportunidades": int(ops),
                "tarefas_abertas": int(tar), "fin_lancamentos_mes": int(fin)}

    # ---- indicadores (LST-64) ---------------------------------------------------------------
    def indicadores(self) -> list[dict]:
        rows = self.con.execute("SELECT * FROM indicadores WHERE tenant_id=? AND ativo=1 ORDER BY id", (self.tenant,)).fetchall()
        return [dict(r) | {"medida": json.loads(r["medida"]), "ativo": bool(r["ativo"])} for r in rows]

    def indicador(self, ind_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM indicadores WHERE tenant_id=? AND id=? AND ativo=1", (self.tenant, ind_id)).fetchone()
        return dict(r) | {"medida": json.loads(r["medida"]), "ativo": True} if r else None

    def criar_indicador(self, nome: str, demanda_id: int | None, medida: dict, periodo: str, meta: float | None, sentido: str, autor: str,
                        origem: str = "analise", fonte_id: int | None = None) -> int:
        cur = self.con.execute(
            "INSERT INTO indicadores (tenant_id, nome, demanda_id, origem, fonte_id, medida, periodo, meta, sentido, criado_por, criado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (self.tenant, nome, demanda_id, origem, fonte_id, json.dumps(medida, ensure_ascii=False), periodo, meta, sentido, autor, time.time()))
        self.con.commit()
        return int(cur.lastrowid)

    def desativar_indicador(self, ind_id: int) -> None:
        self.con.execute("UPDATE indicadores SET ativo=0 WHERE tenant_id=? AND id=?", (self.tenant, ind_id))
        self.con.commit()

    def gravar_valor_indicador(self, ind_id: int, snap: dict) -> None:
        self.con.execute("INSERT INTO indicador_valores (tenant_id, indicador_id, em, valor, anterior, variacao, ate, rotulo, alertas) "
                         "VALUES (?,?,?,?,?,?,?,?,?)", (self.tenant, ind_id, snap.get("em", time.time()), snap.get("valor"), snap.get("anterior"),
                                                         snap.get("variacao"), snap.get("ate"), snap.get("rotulo", ""),
                                                         json.dumps(snap.get("alertas", []), ensure_ascii=False)))
        self.con.commit()

    def valores_indicador(self, ind_id: int, limite: int = 24) -> list[dict]:
        rows = self.con.execute("SELECT * FROM indicador_valores WHERE tenant_id=? AND indicador_id=? ORDER BY em DESC, id DESC LIMIT ?",
                                (self.tenant, ind_id, limite)).fetchall()
        return [dict(r) | {"alertas": json.loads(r["alertas"])} for r in reversed(rows)]

    # ---- e-mail (LST-66): a preferência é de cada usuário, só ele muda a sua -----------------
    def preferencia_email(self, email: str) -> dict | None:
        r = self.con.execute("SELECT resumo, alertas FROM preferencias_email WHERE tenant_id=? AND email=?", (self.tenant, email.lower())).fetchone()
        return {"resumo": r["resumo"], "alertas": bool(r["alertas"])} if r else None

    def definir_preferencia_email(self, email: str, resumo: str, alertas: bool) -> None:
        self.con.execute("INSERT INTO preferencias_email VALUES (?,?,?,?,?) ON CONFLICT (tenant_id, email) DO UPDATE SET "
                         "resumo=excluded.resumo, alertas=excluded.alertas, atualizado_em=excluded.atualizado_em",
                         (self.tenant, email.lower(), resumo, int(alertas), time.time()))
        self.con.commit()

    def cargas(self) -> list[dict]:
        rows = self.con.execute("SELECT * FROM cargas WHERE tenant_id=? ORDER BY id", (self.tenant,)).fetchall()
        return [_carga_sqlite(r) for r in rows]

    def carga(self, carga_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM cargas WHERE tenant_id=? AND id=?", (self.tenant, carga_id)).fetchone()
        return _carga_sqlite(r) if r else None

    def atualizar_carga(self, carga_id: int, **campos: object) -> None:
        if not set(campos) <= CAMPOS_CARGA_ATUALIZAVEIS:
            raise ValueError(sorted(set(campos) - CAMPOS_CARGA_ATUALIZAVEIS))
        sets = ", ".join(f"{k}=?" for k in campos)
        self.con.execute(f"UPDATE cargas SET {sets} WHERE tenant_id=? AND id=?", (*campos.values(), self.tenant, carga_id))
        self.con.commit()

    def atualizar_demanda(self, demanda_id: int, **campos: object) -> None:
        sets, vals = [], []
        for k, v in campos.items():
            if k not in {"status", "grill", "respostas", "resultado"}:
                raise ValueError(k)
            sets.append(f"{k}=?")
            vals.append(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))
        self.con.execute(f"UPDATE demandas SET {', '.join(sets)} WHERE tenant_id=? AND id=?", (*vals, self.tenant, demanda_id))
        self.con.commit()


def _carga_sqlite(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["variaveis"] = json.loads(d["variaveis"])
    d["ativa"] = bool(d["ativa"])
    return d


class BancoSqlite:
    """Banco local (desenvolvimento e testes). Mesma interface do `BancoPostgres`."""

    def __init__(self, caminho: Path):
        self.con = conectar(caminho)

    def ping(self) -> None:
        self.con.execute("SELECT 1").fetchone()

    def registrar_metrica(self, status: int, ms: int, agora: float | None = None) -> None:
        agora = time.time() if agora is None else agora
        sql = SQL_METRICA.format(t="metricas_api", h="?", p="?")
        self.con.execute(sql, (hora_cheia(agora), int(400 <= status < 500), int(status >= 500), ms))
        self.con.commit()

    def registrar_erro(self, metodo: str, rota: str, status: int, mensagem: str | None) -> None:
        self.con.execute("INSERT INTO erros_api (em, metodo, rota, status, mensagem) VALUES (?,?,?,?,?)",
                         (time.time(), metodo, rota[:200], status, (mensagem or "")[:500] or None))
        self.con.execute("DELETE FROM erros_api WHERE em < ?", (time.time() - 30 * 86400,))
        self.con.commit()

    def erros(self, limite: int = 50) -> list[dict]:
        return [dict(r) for r in self.con.execute("SELECT * FROM erros_api ORDER BY id DESC LIMIT ?", (limite,))]

    def metricas(self) -> list[dict]:
        return [dict(r) for r in self.con.execute("SELECT * FROM metricas_api ORDER BY hora")]

    def registrar_demo(self, etapa: str, **campos: object) -> None:
        e = evento_demo(etapa, **campos)  # type: ignore[arg-type]
        self.con.execute("INSERT INTO demo_eventos (em, etapa, duracao_ms, faixa_tamanho, n_colunas, visual, motivo) VALUES (?,?,?,?,?,?,?)",
                         (time.time(), *e.values()))
        self.con.commit()

    def eventos_demo(self) -> list[dict]:
        return [dict(r) for r in self.con.execute("SELECT * FROM demo_eventos ORDER BY id")]

    def criar_tenant(self, tenant_id: str, nome: str) -> None:
        criar_tenant(self.con, tenant_id, nome)

    def nome_tenant(self, tenant_id: str) -> str | None:
        r = self.con.execute("SELECT nome FROM tenants WHERE id=?", (tenant_id,)).fetchone()
        return r["nome"] if r else None

    def criar_usuario(self, tenant_id: str, email: str, nome: str, papel: str, senha: str) -> None:
        criar_usuario(self.con, tenant_id, email, nome, papel, senha)

    def trancar_usuario(self, tenant_id: str, email: str) -> bool:
        """Bloqueia o login trocando a senha por uma aleatória que ninguém conhece. Não apaga: o rastro aponta para o usuário."""
        import secrets

        c = self.con.execute("UPDATE usuarios SET senha_hash=? WHERE email=? AND tenant_id=?",
                             (hash_senha(secrets.token_urlsafe(32)), email.lower(), tenant_id))
        self.con.commit()
        if c.rowcount:  # quem sai da equipe para de receber os números por e-mail (LST-66)
            Repo(self.con, tenant_id).definir_preferencia_email(email, "nenhum", False)
        return c.rowcount > 0

    def autenticar(self, email: str, senha: str) -> dict | None:
        u = autenticar(self.con, email, senha)
        return dict(u) if u else None

    def tenant_do_email(self, email: str) -> str | None:
        r = self.con.execute("SELECT tenant_id FROM usuarios WHERE email=?", (email.lower(),)).fetchone()
        return r["tenant_id"] if r else None

    # ---- contas (LST-32) -----------------------------------------------------------------
    def senha_provisoria(self, tenant: str, email: str, nome: str, papel: str) -> str:
        email = email.lower()
        dono = self.con.execute("SELECT tenant_id FROM usuarios WHERE email=?", (email,)).fetchone()
        if dono and dono["tenant_id"] != tenant:
            raise PermissionError("este e-mail já pertence a outra empresa")
        senha = gerar_senha_provisoria()
        if dono:
            self.con.execute("UPDATE usuarios SET nome=?, papel=?, senha_hash=?, trocar_senha=1 WHERE email=? AND tenant_id=?",
                             (nome, papel, hash_senha(senha), email, tenant))
        else:
            self.con.execute("INSERT INTO usuarios (email, tenant_id, nome, papel, senha_hash, trocar_senha) VALUES (?,?,?,?,?,1)",
                             (email, tenant, nome, papel, hash_senha(senha)))
        self.con.commit()
        return senha

    def trocar_senha(self, email: str, atual: str, nova: str) -> bool:
        u = autenticar(self.con, email, atual)
        if not u:
            return False
        validar_nova_senha(atual, nova)
        self.con.execute("UPDATE usuarios SET senha_hash=?, trocar_senha=0 WHERE email=?", (hash_senha(nova), email.lower()))
        self.con.commit()
        return True

    def usuarios(self, tenant: str) -> list[dict]:
        rows = self.con.execute("SELECT email, nome, papel, trocar_senha FROM usuarios WHERE tenant_id=? ORDER BY email", (tenant,))
        return [dict(r) | {"trocar_senha": bool(r["trocar_senha"])} for r in rows]

    def repo(self, tenant: str, email: str = "sistema@lastro", papel: str = "admin") -> Repo:  # noqa: ARG002
        return Repo(self.con, tenant)

    def cargas_ativas(self) -> list[dict]:
        """Todas as empresas: só o executor agendado usa (conexão de dono)."""
        return [_carga_sqlite(r) for r in self.con.execute("SELECT * FROM cargas WHERE ativa=1 ORDER BY id").fetchall()]

    # ---- e-mail (LST-66): o agendador lê todas as empresas; o contador da cota é global --------
    def destinatarios_email(self) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT u.tenant_id, u.email, u.nome, u.papel, p.resumo, p.alertas FROM usuarios u "
            "LEFT JOIN preferencias_email p ON p.tenant_id=u.tenant_id AND p.email=u.email ORDER BY u.tenant_id, u.email")]

    def descadastrar_email(self, tenant: str, email: str) -> bool:
        if not self.con.execute("SELECT 1 FROM usuarios WHERE tenant_id=? AND email=?", (tenant, email.lower())).fetchone():
            return False
        Repo(self.con, tenant).definir_preferencia_email(email, "nenhum", False)
        return True

    def ja_enviados(self, tenant: str, email: str, chaves: list[str]) -> set[str]:
        if not chaves:
            return set()
        marcas = ",".join("?" * len(chaves))
        return {r["chave"] for r in self.con.execute(
            f"SELECT DISTINCT chave FROM envios_email WHERE tenant_id=? AND email=? AND chave IN ({marcas})", (tenant, email.lower(), *chaves))}

    def registrar_envio(self, tenant: str, email: str, tipo: str, chaves: list[str], status: str, dia: str, envio: str) -> None:
        agora = time.time()
        self.con.executemany("INSERT INTO envios_email (envio, dia, em, tenant_id, email, tipo, chave, status) VALUES (?,?,?,?,?,?,?,?)",
                             [(envio, dia, agora, tenant, email.lower(), tipo, c, status) for c in chaves])
        self.con.execute("DELETE FROM envios_email WHERE em < ?", (agora - 90 * 86400,))
        self.con.commit()

    def envios_no_dia(self, dia: str) -> int:
        return self.con.execute("SELECT count(DISTINCT envio) FROM envios_email WHERE dia=? AND status='enviado'", (dia,)).fetchone()[0]

    def retidos_por_cota(self, tenant: str, dia: str) -> int:
        return self.con.execute("SELECT count(DISTINCT envio) FROM envios_email WHERE tenant_id=? AND dia=? AND status='cota'",
                                (tenant, dia)).fetchone()[0]

    def crm(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (CrmRepo; import tardio)
        from .crm import CrmRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            cur = self.con.execute(sql.replace("%s", "?"), params)
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            self.con.commit()
            return rows

        return CrmRepo(executar, tenant, email, papel)

    def tarefas(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (TarefasRepo; import tardio)
        from .tarefas import TarefasRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            cur = self.con.execute(sql.replace("%s", "?"), params)
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            self.con.commit()
            return rows

        return TarefasRepo(executar, tenant, email, papel)

    def financeiro(self, tenant: str, email: str, papel: str):  # noqa: ANN201  (FinanceiroRepo; import tardio)
        from .financeiro import FinanceiroRepo

        def executar(sql: str, params: tuple) -> list[dict]:
            cur = self.con.execute(sql.replace("%s", "?"), params)
            rows = [dict(r) for r in cur.fetchall()] if cur.description else []
            self.con.commit()
            return rows

        return FinanceiroRepo(executar, tenant, email, papel)

    def fechar(self) -> None:
        self.con.close()


def abrir_banco(cfg):  # noqa: ANN001, ANN201  (Config; evita import circular)
    """Postgres do Supabase quando LASTRO_BANCO_URL existe; senão, SQLite em LASTRO_HOME."""
    if cfg.banco_url:
        from .banco_postgres import (
            BancoPostgres,  # noqa: PLC0415  (psycopg só com o extra postgres)
        )

        return BancoPostgres(cfg.banco_url)
    return BancoSqlite(cfg.banco)
