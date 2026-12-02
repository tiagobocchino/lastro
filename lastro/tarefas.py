"""Tarefas e ações (card LST-68, plano `docs/planos/plataforma-modular.md`, fase 4).

Regras do grill de 02/12:
- cota grátis de 300 tarefas abertas por empresa (a fazer e fazendo); feitas e canceladas não contam;
- admin e gestor criam para qualquer pessoa da empresa e veem a equipe; operador e analista criam só para si;
  os demais (leitor, revisor, demandante) recebem tarefas e mudam a situação só das suas;
- situações: a fazer, fazendo, feita e cancelada; "atrasada" é calculada pelo prazo;
- origem com link: manual, alerta de indicador, análise aprovada, cliente ou oportunidade do CRM;
- recorrência semanal ou mensal: ao concluir, a próxima nasce com o novo prazo.

`TarefasRepo` serve ao SQLite e ao Postgres como o `CrmRepo`: o banco entrega o executor (SQL com `%s`), e no
Postgres a RLS da migração 0019 é a primeira trava; o filtro de dono daqui é a segunda.
"""

from __future__ import annotations

import calendar
import re
import time
from collections.abc import Callable
from datetime import date, timedelta

PAPEIS_EQUIPE = frozenset({"admin", "gestor"})
PAPEIS_CRIAM = frozenset({"admin", "gestor", "operador", "analista"})
COTA_ABERTAS = 300
SITUACOES = {"a_fazer": "a fazer", "fazendo": "fazendo", "feita": "feita", "cancelada": "cancelada"}
ABERTAS = ("a_fazer", "fazendo")
ORIGENS = {"manual": "manual", "indicador": "alerta de indicador", "analise": "análise", "crm_cliente": "cliente do CRM",
           "crm_oportunidade": "oportunidade do CRM"}
RECORRENCIAS = {"": "não repete", "semanal": "toda semana", "mensal": "todo mês"}
PRAZO_ACAO_DIAS = 7  # "criar ação" de um alerta: prazo padrão

Executor = Callable[[str, tuple], list[dict]]


class TarefaInvalida(ValueError):
    pass


class TarefaCotaEsgotada(PermissionError):
    pass


class TarefaNaoEncontrada(LookupError):
    pass


def _texto(v: object, campo: str, obrigatorio: bool = False, maximo: int = 200) -> str | None:
    t = " ".join(str(v if v is not None else "").split())
    if obrigatorio and not t:
        raise TarefaInvalida(f"preencha {campo}")
    if len(t) > maximo:
        raise TarefaInvalida(f"{campo} passa de {maximo} caracteres")
    return t or None


def _prazo(v: object) -> str:
    if v in (None, ""):
        raise TarefaInvalida("informe o prazo")
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError as e:
        raise TarefaInvalida("prazo: data inválida") from e


def _email(v: object) -> str | None:
    e = str(v or "").strip().lower()
    if e and not re.fullmatch(r"[^@\s]+@[^@\s]+", e):
        raise TarefaInvalida(f"e-mail inválido: {e}")
    return e or None


def proximo_prazo(prazo: str, recorrencia: str) -> str:
    """Semanal: +7 dias. Mensal: mesmo dia no mês seguinte (ou o último dia, se o mês for mais curto)."""
    d = date.fromisoformat(prazo)
    if recorrencia == "semanal":
        return (d + timedelta(days=7)).isoformat()
    ano, mes = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1])).isoformat()


class TarefasRepo:
    SQL_USO = "SELECT count(*) AS abertas FROM tarefas WHERE tenant_id=%s AND situacao IN ('a_fazer','fazendo')"
    COLS = ("id, titulo, descricao, responsavel, prazo, situacao, origem, origem_id, origem_rotulo, recorrencia, "
            "criado_por, criado_em, concluida_em")

    def __init__(self, executar: Executor, tenant: str, email: str, papel: str, sql_uso: str | None = None):
        if sql_uso:
            self.SQL_USO = sql_uso
        self._x, self.tenant, self.email, self.papel = executar, tenant, email.lower(), papel
        self.equipe = papel in PAPEIS_EQUIPE
        self.cria = papel in PAPEIS_CRIAM

    def _dono(self) -> tuple[str, tuple]:
        return "(tenant_id=%s AND (%s OR responsavel=%s))", (self.tenant, self.equipe, self.email)

    def uso(self) -> int:
        r = self._x(self.SQL_USO, () if "%s" not in self.SQL_USO else (self.tenant,))
        return int(r[0]["abertas"])

    # ---- leitura --------------------------------------------------------------------------------
    def lista(self, filtro: str = "minhas", hoje: str | None = None) -> list[dict]:
        """minhas | equipe | atrasadas | concluidas. A equipe vê a empresa; os outros só as suas, em qualquer filtro."""
        hoje = hoje or date.today().isoformat()  # noqa: DTZ011  (data local do servidor, como o CRM)
        onde, p = self._dono()
        if filtro == "minhas":
            cond, extra = "responsavel=%s AND situacao IN ('a_fazer','fazendo')", (self.email,)
        elif filtro == "equipe":
            if not self.equipe:
                raise PermissionError("só admin e gestor veem as tarefas da equipe")
            cond, extra = "situacao IN ('a_fazer','fazendo')", ()
        elif filtro == "atrasadas":
            cond, extra = "situacao IN ('a_fazer','fazendo') AND prazo < %s", (hoje,)
        elif filtro == "concluidas":
            cond, extra = "situacao IN ('feita','cancelada')", ()
        else:
            raise TarefaInvalida("filtro desconhecido")
        ordem = "concluida_em DESC" if filtro == "concluidas" else "prazo, id"
        return self._x(f"SELECT {self.COLS} FROM tarefas WHERE {onde} AND {cond} ORDER BY {ordem} LIMIT 500", p + extra)

    def tarefa(self, tid: int) -> dict:
        onde, p = self._dono()
        r = self._x(f"SELECT {self.COLS} FROM tarefas WHERE {onde} AND id=%s", (*p, int(tid)))
        if not r:
            raise TarefaNaoEncontrada("tarefa não encontrada")
        return r[0]

    def da_pessoa(self, email: str, situacoes: tuple[str, ...] = ABERTAS) -> list[dict]:
        """Usado pelo agendador (repo da equipe) para o resumo e o lembrete da véspera."""
        ph = ",".join(["%s"] * len(situacoes))
        return self._x(f"SELECT {self.COLS} FROM tarefas WHERE tenant_id=%s AND responsavel=%s AND situacao IN ({ph}) ORDER BY prazo, id",
                       (self.tenant, email.lower(), *situacoes))

    def atencao(self, hoje: str | None = None) -> dict[str, int]:
        """As do próprio usuário: atrasadas e do dia (para o Início)."""
        hoje = hoje or date.today().isoformat()  # noqa: DTZ011  (data local do servidor, como o CRM)
        r = self._x("SELECT sum(CASE WHEN prazo < %s THEN 1 ELSE 0 END) AS atrasadas, sum(CASE WHEN prazo = %s THEN 1 ELSE 0 END) AS hoje "
                    "FROM tarefas WHERE tenant_id=%s AND responsavel=%s AND situacao IN ('a_fazer','fazendo')", (hoje, hoje, self.tenant, self.email))
        return {"atrasadas": int(r[0]["atrasadas"] or 0), "hoje": int(r[0]["hoje"] or 0)}

    # ---- escrita --------------------------------------------------------------------------------
    def _responsavel(self, v: object) -> str:
        r = _email(v) or self.email
        if not self.equipe and r != self.email:
            raise PermissionError("só admin e gestor criam tarefa para outra pessoa")
        return r

    def criar(self, dados: dict, origem_rotulo: str | None = None) -> int:
        if not self.cria:
            raise PermissionError(f"o papel '{self.papel}' não cria tarefas")
        if self.uso() >= COTA_ABERTAS:
            raise TarefaCotaEsgotada(f"a cota grátis de {COTA_ABERTAS} tarefas abertas acabou; conclua ou cancele as antigas")
        origem = dados.get("origem") or "manual"
        if origem not in ORIGENS:
            raise TarefaInvalida("origem desconhecida")
        origem_id = int(dados.get("origem_id") or 0) or None
        if origem != "manual" and not origem_id:
            raise TarefaInvalida("a tarefa com origem precisa do link para ela")
        rec = dados.get("recorrencia") or ""
        if rec not in RECORRENCIAS:
            raise TarefaInvalida("a recorrência é semanal ou mensal")
        return self._inserir(_texto(dados.get("titulo"), "o título", True), _texto(dados.get("descricao"), "a descrição", False, 2000),
                             self._responsavel(dados.get("responsavel")), _prazo(dados.get("prazo")), origem,
                             origem_id if origem != "manual" else None, _texto(origem_rotulo, "a origem") if origem != "manual" else None, rec)

    def _inserir(self, titulo: str | None, descricao: str | None, responsavel: str, prazo: str, origem: str,
                 origem_id: int | None, rotulo: str | None, rec: str) -> int:
        return self._x("INSERT INTO tarefas (tenant_id, titulo, descricao, responsavel, prazo, situacao, origem, origem_id, origem_rotulo, "
                       "recorrencia, criado_por, criado_em) VALUES (%s,%s,%s,%s,%s,'a_fazer',%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, titulo, descricao, responsavel, prazo, origem, origem_id, rotulo, rec or None, self.email, time.time()))[0]["id"]

    def atualizar(self, tid: int, dados: dict) -> None:
        """Título, descrição, prazo, responsável e recorrência: quem criou (se ainda for o responsável) ou a equipe."""
        t = self.tarefa(tid)
        if not self.equipe and t["criado_por"] != self.email:
            raise PermissionError("só quem criou a tarefa ou a equipe mudam os dados dela; você muda a situação")
        rec = dados.get("recorrencia", t["recorrencia"] or "") or ""
        if rec not in RECORRENCIAS:
            raise TarefaInvalida("a recorrência é semanal ou mensal")
        onde, p = self._dono()
        self._x(f"UPDATE tarefas SET titulo=%s, descricao=%s, prazo=%s, responsavel=%s, recorrencia=%s WHERE {onde} AND id=%s RETURNING id",
                (_texto(dados.get("titulo", t["titulo"]), "o título", True), _texto(dados.get("descricao", t["descricao"]), "a descrição", False, 2000),
                 _prazo(dados.get("prazo", t["prazo"])), self._responsavel(dados.get("responsavel", t["responsavel"])), rec or None, *p, int(tid)))

    def mudar_situacao(self, tid: int, situacao: str) -> dict:
        """Devolve {"proxima": id} quando a conclusão de uma recorrente gerou a próxima."""
        if situacao not in SITUACOES:
            raise TarefaInvalida("situação desconhecida")
        t = self.tarefa(tid)
        if t["situacao"] == situacao:
            return {}
        reabrindo = t["situacao"] not in ABERTAS and situacao in ABERTAS
        if reabrindo and self.uso() >= COTA_ABERTAS:
            raise TarefaCotaEsgotada(f"a cota grátis de {COTA_ABERTAS} tarefas abertas acabou")
        fim = time.time() if situacao in ("feita", "cancelada") else None
        onde, p = self._dono()
        self._x(f"UPDATE tarefas SET situacao=%s, concluida_em=%s WHERE {onde} AND id=%s RETURNING id", (situacao, fim, *p, int(tid)))
        if situacao == "feita" and t["recorrencia"] and t["situacao"] in ABERTAS:
            # a próxima nasce no nome do mesmo responsável; não passa pela cota (uma fechou, outra abriu)
            return {"proxima": self._inserir(t["titulo"], t["descricao"], t["responsavel"], proximo_prazo(t["prazo"], t["recorrencia"]),
                                             t["origem"], t["origem_id"], t["origem_rotulo"], t["recorrencia"])}
        return {}


def titulo_acao(nome_indicador: str, situacao: str | None = None) -> str:
    return f"Agir sobre: {nome_indicador}" + (f" ({situacao})" if situacao else "")


def prazo_acao(hoje: date | None = None) -> str:
    return ((hoje or date.today()) + timedelta(days=PRAZO_ACAO_DIAS)).isoformat()  # noqa: DTZ011  (data local do servidor, como o CRM)
