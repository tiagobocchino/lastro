"""CRM e vendas (card LST-67, plano `docs/planos/plataforma-modular.md`, fase 3).

O módulo grava no banco do Lastro (a fonte do cliente continua só em leitura, ADR 0002). Regras do grill de 02/12:
- funil com Novo → Qualificado → Proposta → Negociação e as colunas finais Ganho e Perdido; admin e gestor mudam;
- cota grátis de 200 clientes e 100 oportunidades abertas, contada no servidor; contatos e atividades não contam;
- o operador vê e mexe só no que é dele (responsável); gestor e admin veem a equipe;
- campos personalizados de texto, número, data e lista, até 10 por empresa;
- motivo de perda de uma lista editável, com observação;
- atividade vencida aparece no Início do responsável (não vira e-mail).

`CrmRepo` é a mesma classe para o SQLite e o Postgres: o banco entrega um executor que roda o SQL (com `%s`) já
preso à empresa e, no Postgres, com as claims do usuário (a RLS da migração 0018 é a primeira trava). O filtro de
dono no SQL daqui é a segunda.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Callable
from datetime import date
from typing import Any

PAPEIS_EQUIPE = frozenset({"admin", "gestor"})  # veem e mexem em tudo da empresa
PAPEIS_CRM = frozenset({"admin", "gestor", "operador"})
COTA_CLIENTES = 200
COTA_OPORTUNIDADES = 100
MAX_CAMPOS = 10
ETAPAS_PADRAO = [("Novo", "aberta"), ("Qualificado", "aberta"), ("Proposta", "aberta"), ("Negociação", "aberta"),
                 ("Ganho", "ganho"), ("Perdido", "perdido")]
MOTIVOS_PADRAO = ["Preço", "Concorrente", "Sem resposta", "Sem orçamento", "Outro"]
TIPOS_CAMPO = {"texto": "texto", "numero": "número", "data": "data", "lista": "lista"}
TIPOS_ATIVIDADE = {"ligacao": "ligação", "reuniao": "reunião", "tarefa": "tarefa"}

Executor = Callable[[str, tuple], list[dict]]


class CrmInvalido(ValueError):
    pass


class CrmCotaEsgotada(PermissionError):
    pass


class CrmNaoEncontrado(LookupError):
    pass


def _email(v: str | None) -> str | None:
    v = (v or "").strip().lower()
    if v and not re.fullmatch(r"[^@\s]+@[^@\s]+", v):
        raise CrmInvalido(f"e-mail inválido: {v}")
    return v or None


def _texto(v: object, campo: str, obrigatorio: bool = False, maximo: int = 200) -> str | None:
    t = " ".join(str(v if v is not None else "").split())
    if obrigatorio and not t:
        raise CrmInvalido(f"preencha {campo}")
    if len(t) > maximo:
        raise CrmInvalido(f"{campo} passa de {maximo} caracteres")
    return t or None


def _data(v: object, campo: str) -> str | None:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError as e:
        raise CrmInvalido(f"{campo}: data inválida") from e


def _numero(v: object, campo: str) -> float | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).replace("R$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError as e:
        raise CrmInvalido(f"{campo}: número inválido") from e


def documento_limpo(v: object) -> str | None:
    d = re.sub(r"\D", "", str(v or ""))
    return d or None


class CrmRepo:
    SQL_USO = ("SELECT (SELECT count(*) FROM crm_clientes WHERE tenant_id=%s) AS clientes, "
               "(SELECT count(*) FROM crm_oportunidades WHERE tenant_id=%s AND status='aberta') AS oportunidades")

    def __init__(self, executar: Executor, tenant: str, email: str, papel: str, sql_uso: str | None = None):
        if sql_uso:
            self.SQL_USO = sql_uso
        if papel not in PAPEIS_CRM:
            raise PermissionError(f"o papel '{papel}' não usa o CRM")
        self._x, self.tenant, self.email, self.papel = executar, tenant, email.lower(), papel
        self.equipe = papel in PAPEIS_EQUIPE

    # o filtro de dono: equipe vê tudo, operador só o que tem o e-mail dele como responsável
    def _dono(self, alias: str = "") -> tuple[str, tuple]:
        a = f"{alias}." if alias else ""
        return f"({a}tenant_id=%s AND (%s OR {a}responsavel=%s))", (self.tenant, self.equipe, self.email)

    def _resp(self, responsavel: str | None) -> str:
        r = _email(responsavel) or self.email
        if not self.equipe and r != self.email:
            raise PermissionError("o operador só cadastra no próprio nome")
        return r

    # ---- configuração -------------------------------------------------------------------------
    def garantir_padroes(self) -> None:
        """Na primeira vez da empresa: etapas e motivos padrão. Só a equipe grava configuração."""
        if not self.equipe or self.etapas():
            return
        for i, (nome, tipo) in enumerate(ETAPAS_PADRAO):
            self._x("INSERT INTO crm_etapas (tenant_id, nome, ordem, tipo) VALUES (%s,%s,%s,%s) RETURNING id", (self.tenant, nome, i, tipo))
        for nome in MOTIVOS_PADRAO:
            self._x("INSERT INTO crm_motivos (tenant_id, nome, ativo) VALUES (%s,%s,%s) RETURNING id", (self.tenant, nome, True))

    def etapas(self) -> list[dict]:
        return self._x("SELECT id, nome, ordem, tipo FROM crm_etapas WHERE tenant_id=%s ORDER BY ordem, id", (self.tenant,))

    def _exigir_equipe(self) -> None:
        if not self.equipe:
            raise PermissionError("só admin e gestor mudam a configuração do CRM")

    def salvar_etapas(self, etapas: list[dict]) -> list[dict]:
        """Lista completa das etapas abertas, na ordem (renomear, reordenar, criar). Ganho e Perdido ficam no fim."""
        self._exigir_equipe()
        atuais = {e["id"]: e for e in self.etapas()}
        abertas = [e for e in etapas if (atuais.get(e.get("id")) or {}).get("tipo", "aberta") == "aberta"]
        if not abertas:
            raise CrmInvalido("o funil precisa de pelo menos uma etapa aberta")
        if len(abertas) > 12:
            raise CrmInvalido("até 12 etapas abertas")
        mantidas = set()
        for i, e in enumerate(abertas):
            nome = _texto(e.get("nome"), "o nome da etapa", True, 40)
            if e.get("id") in atuais:
                self._x("UPDATE crm_etapas SET nome=%s, ordem=%s WHERE tenant_id=%s AND id=%s RETURNING id", (nome, i, self.tenant, e["id"]))
                mantidas.add(e["id"])
            else:
                self._x("INSERT INTO crm_etapas (tenant_id, nome, ordem, tipo) VALUES (%s,%s,%s,'aberta') RETURNING id", (self.tenant, nome, i))
        for eid, e in atuais.items():
            if e["tipo"] != "aberta":
                nome = next((_texto(x.get("nome"), "o nome da etapa", True, 40) for x in etapas if x.get("id") == eid), e["nome"])
                self._x("UPDATE crm_etapas SET nome=%s, ordem=%s WHERE tenant_id=%s AND id=%s RETURNING id",
                        (nome, 100 + (e["tipo"] == "perdido"), self.tenant, eid))
            elif eid not in mantidas:
                em_uso = self._x("SELECT count(*) AS n FROM crm_oportunidades WHERE tenant_id=%s AND etapa_id=%s", (self.tenant, eid))[0]["n"]
                if em_uso:
                    raise CrmInvalido(f"a etapa {e['nome']} tem oportunidades: mova-as antes de apagar")
                self._x("DELETE FROM crm_etapas WHERE tenant_id=%s AND id=%s RETURNING id", (self.tenant, eid))
        return self.etapas()

    def motivos(self, todos: bool = False) -> list[dict]:
        rows = self._x("SELECT id, nome, ativo FROM crm_motivos WHERE tenant_id=%s ORDER BY id", (self.tenant,))
        return [r | {"ativo": bool(r["ativo"])} for r in rows if todos or r["ativo"]]

    def salvar_motivo(self, nome: str, motivo_id: int | None = None, ativo: bool = True) -> None:
        self._exigir_equipe()
        nome = _texto(nome, "o motivo", True, 60)
        if motivo_id:
            self._x("UPDATE crm_motivos SET nome=%s, ativo=%s WHERE tenant_id=%s AND id=%s RETURNING id", (nome, ativo, self.tenant, motivo_id))
        else:
            self._x("INSERT INTO crm_motivos (tenant_id, nome, ativo) VALUES (%s,%s,%s) RETURNING id", (self.tenant, nome, True))

    def campos(self, entidade: str | None = None) -> list[dict]:
        rows = self._x("SELECT id, entidade, nome, tipo, opcoes FROM crm_campos WHERE tenant_id=%s AND ativo=%s ORDER BY id", (self.tenant, True))
        out = [r | {"opcoes": json.loads(r["opcoes"] or "[]")} for r in rows]
        return [c for c in out if entidade is None or c["entidade"] == entidade]

    def criar_campo(self, entidade: str, nome: str, tipo: str, opcoes: list[str] | None = None) -> int:
        self._exigir_equipe()
        if entidade not in ("cliente", "oportunidade"):
            raise CrmInvalido("o campo é de cliente ou de oportunidade")
        if tipo not in TIPOS_CAMPO:
            raise CrmInvalido(f"tipo de campo desconhecido: {tipo}")
        if len(self.campos()) >= MAX_CAMPOS:
            raise CrmInvalido(f"até {MAX_CAMPOS} campos personalizados por empresa")
        nome = _texto(nome, "o nome do campo", True, 40)
        if any(c["nome"].lower() == nome.lower() and c["entidade"] == entidade for c in self.campos()):
            raise CrmInvalido(f"já existe o campo {nome}")
        ops = [o for o in (_texto(x, "a opção", False, 40) for x in (opcoes or [])) if o]
        if tipo == "lista" and not ops:
            raise CrmInvalido("a lista precisa de opções")
        return self._x("INSERT INTO crm_campos (tenant_id, entidade, nome, tipo, opcoes, ativo) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, entidade, nome, tipo, json.dumps(ops if tipo == "lista" else [], ensure_ascii=False), True))[0]["id"]

    def remover_campo(self, campo_id: int) -> None:
        self._exigir_equipe()
        self._x("UPDATE crm_campos SET ativo=%s WHERE tenant_id=%s AND id=%s RETURNING id", (False, self.tenant, campo_id))

    def _valores_campos(self, entidade: str, valores: dict | None) -> str:
        defs = {str(c["id"]): c for c in self.campos(entidade)}
        out = {}
        for k, v in (valores or {}).items():
            c = defs.get(str(k))
            if not c or v in (None, ""):
                continue
            if c["tipo"] == "numero":
                out[str(k)] = _numero(v, c["nome"])
            elif c["tipo"] == "data":
                out[str(k)] = _data(v, c["nome"])
            elif c["tipo"] == "lista":
                if v not in c["opcoes"]:
                    raise CrmInvalido(f"{c['nome']}: escolha uma das opções")
                out[str(k)] = v
            else:
                out[str(k)] = _texto(v, c["nome"], False, 500)
        return json.dumps(out, ensure_ascii=False)

    # ---- cota ---------------------------------------------------------------------------------
    def uso(self) -> dict[str, int]:
        """Conta a empresa inteira (inclusive o que o operador não vê): a cota é da empresa."""
        r = self._x(self.SQL_USO, (self.tenant, self.tenant) if self.SQL_USO.count("%s") == 2 else ())[0]
        return {"crm_clientes": int(r["clientes"]), "crm_oportunidades": int(r["oportunidades"])}

    # ---- clientes e contatos ------------------------------------------------------------------
    def clientes(self, busca: str = "", limite: int = 200) -> list[dict]:
        onde, p = self._dono("c")
        if busca:
            like = f"%{busca.strip().lower()}%"
            onde += " AND (lower(c.nome) LIKE %s OR lower(coalesce(c.email,'')) LIKE %s OR coalesce(c.documento,'') LIKE %s)"
            p += (like, like, f"%{documento_limpo(busca) or busca.strip()}%")
        rows = self._x(f"SELECT c.*, (SELECT count(*) FROM crm_oportunidades o WHERE o.tenant_id=c.tenant_id AND o.cliente_id=c.id AND o.status='aberta') AS abertas "
                       f"FROM crm_clientes c WHERE {onde} ORDER BY lower(c.nome) LIMIT %s", (*p, limite))
        return [r | {"campos": json.loads(r["campos"] or "{}")} for r in rows]

    def cliente(self, cliente_id: int) -> dict:
        onde, p = self._dono()
        r = self._x(f"SELECT * FROM crm_clientes WHERE {onde} AND id=%s", (*p, cliente_id))
        if not r:
            raise CrmNaoEncontrado("cliente não encontrado")
        c = r[0] | {"campos": json.loads(r[0]["campos"] or "{}")}
        c["contatos"] = self._x("SELECT id, nome, email, telefone, cargo FROM crm_contatos WHERE tenant_id=%s AND cliente_id=%s ORDER BY id", (self.tenant, cliente_id))
        return c

    def repetidos(self, documento: str | None, email: str | None, exceto: int | None = None) -> list[dict]:
        """Clientes da empresa com o mesmo documento ou e-mail (olha a empresa toda: evita contato duplicado)."""
        doc, em = documento_limpo(documento), _email(email)
        if not doc and not em:
            return []
        return self._x("SELECT id, nome, responsavel FROM crm_clientes WHERE tenant_id=%s AND id<>%s AND ((%s AND documento=%s) OR (%s AND email=%s))",
                       (self.tenant, exceto or 0, bool(doc), doc or "", bool(em), em or ""))

    def criar_cliente(self, dados: dict, contar_cota: bool = True) -> int:
        if contar_cota and self.uso()["crm_clientes"] >= COTA_CLIENTES:
            raise CrmCotaEsgotada(f"a cota grátis de {COTA_CLIENTES} clientes acabou; fale com o Lastro para ampliar")
        return self._x("INSERT INTO crm_clientes (tenant_id, nome, documento, email, telefone, responsavel, campos, criado_em, criado_por) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, _texto(dados.get("nome"), "o nome", True), documento_limpo(dados.get("documento")), _email(dados.get("email")),
                        _texto(dados.get("telefone"), "o telefone", False, 40), self._resp(dados.get("responsavel")),
                        self._valores_campos("cliente", dados.get("campos")), time.time(), self.email))[0]["id"]

    def atualizar_cliente(self, cliente_id: int, dados: dict) -> None:
        atual = self.cliente(cliente_id)
        onde, p = self._dono()
        self._x(f"UPDATE crm_clientes SET nome=%s, documento=%s, email=%s, telefone=%s, responsavel=%s, campos=%s WHERE {onde} AND id=%s RETURNING id",
                (_texto(dados.get("nome", atual["nome"]), "o nome", True), documento_limpo(dados.get("documento", atual["documento"])),
                 _email(dados.get("email", atual["email"])), _texto(dados.get("telefone", atual["telefone"]), "o telefone", False, 40),
                 self._resp(dados.get("responsavel", atual["responsavel"])),
                 self._valores_campos("cliente", dados.get("campos", atual["campos"])), *p, cliente_id))

    def adicionar_contato(self, cliente_id: int, dados: dict) -> int:
        self.cliente(cliente_id)  # só no cliente que a pessoa vê
        return self._x("INSERT INTO crm_contatos (tenant_id, cliente_id, nome, email, telefone, cargo) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, cliente_id, _texto(dados.get("nome"), "o nome do contato", True), _email(dados.get("email")),
                        _texto(dados.get("telefone"), "o telefone", False, 40), _texto(dados.get("cargo"), "o cargo", False, 60)))[0]["id"]

    def remover_contato(self, cliente_id: int, contato_id: int) -> None:
        self.cliente(cliente_id)
        self._x("DELETE FROM crm_contatos WHERE tenant_id=%s AND cliente_id=%s AND id=%s RETURNING id", (self.tenant, cliente_id, contato_id))

    # ---- oportunidades ------------------------------------------------------------------------
    def oportunidades(self, status: str | None = None) -> list[dict]:
        onde, p = self._dono("o")
        if status:
            onde += " AND o.status=%s"
            p += (status,)
        rows = self._x(f"SELECT o.*, c.nome AS cliente FROM crm_oportunidades o LEFT JOIN crm_clientes c ON c.tenant_id=o.tenant_id AND c.id=o.cliente_id "
                       f"WHERE {onde} ORDER BY o.criado_em DESC", p)
        return [r | {"campos": json.loads(r["campos"] or "{}")} for r in rows]

    def oportunidade(self, op_id: int) -> dict:
        onde, p = self._dono()
        r = self._x(f"SELECT * FROM crm_oportunidades WHERE {onde} AND id=%s", (*p, op_id))
        if not r:
            raise CrmNaoEncontrado("oportunidade não encontrada")
        return r[0] | {"campos": json.loads(r[0]["campos"] or "{}")}

    def criar_oportunidade(self, dados: dict) -> int:
        if self.uso()["crm_oportunidades"] >= COTA_OPORTUNIDADES:
            raise CrmCotaEsgotada(f"a cota grátis de {COTA_OPORTUNIDADES} oportunidades abertas acabou; feche as antigas ou fale com o Lastro")
        cliente_id = int(dados.get("cliente_id") or 0)
        self.cliente(cliente_id)
        etapas = [e for e in self.etapas() if e["tipo"] == "aberta"]
        etapa = int(dados.get("etapa_id") or etapas[0]["id"])
        if etapa not in {e["id"] for e in etapas}:
            raise CrmInvalido("escolha uma etapa aberta do funil")
        return self._x("INSERT INTO crm_oportunidades (tenant_id, cliente_id, titulo, valor, etapa_id, responsavel, previsao, status, campos, criado_em) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s,'aberta',%s,%s) RETURNING id",
                       (self.tenant, cliente_id, _texto(dados.get("titulo"), "o título", True), _numero(dados.get("valor"), "o valor") or 0.0,
                        etapa, self._resp(dados.get("responsavel")), _data(dados.get("previsao"), "a previsão"),
                        self._valores_campos("oportunidade", dados.get("campos")), time.time()))[0]["id"]

    def atualizar_oportunidade(self, op_id: int, dados: dict) -> None:
        atual = self.oportunidade(op_id)
        onde, p = self._dono()
        self._x(f"UPDATE crm_oportunidades SET titulo=%s, valor=%s, responsavel=%s, previsao=%s, campos=%s WHERE {onde} AND id=%s RETURNING id",
                (_texto(dados.get("titulo", atual["titulo"]), "o título", True), _numero(dados.get("valor", atual["valor"]), "o valor") or 0.0,
                 self._resp(dados.get("responsavel", atual["responsavel"])), _data(dados.get("previsao", atual["previsao"]), "a previsão"),
                 self._valores_campos("oportunidade", dados.get("campos", atual["campos"])), *p, op_id))

    def mover(self, op_id: int, etapa_id: int, motivo_id: int | None = None, motivo_obs: str | None = None) -> dict:
        """Arrastar no kanban. Para Ganho fecha como ganha; para Perdido exige o motivo. Voltar reabre (conta na cota)."""
        atual = self.oportunidade(op_id)
        etapa = next((e for e in self.etapas() if e["id"] == etapa_id), None)
        if not etapa:
            raise CrmInvalido("etapa desconhecida")
        status = {"aberta": "aberta", "ganho": "ganha", "perdido": "perdida"}[etapa["tipo"]]
        if status == "perdida":
            if not motivo_id or motivo_id not in {m["id"] for m in self.motivos()}:
                raise CrmInvalido("escolha o motivo da perda")
        else:
            motivo_id, motivo_obs = None, None
        if status == "aberta" and atual["status"] != "aberta" and self.uso()["crm_oportunidades"] >= COTA_OPORTUNIDADES:
            raise CrmCotaEsgotada(f"a cota grátis de {COTA_OPORTUNIDADES} oportunidades abertas acabou")
        fechada = None if status == "aberta" else (atual["fechada_em"] if atual["status"] == status else time.time())
        onde, p = self._dono()
        self._x(f"UPDATE crm_oportunidades SET etapa_id=%s, status=%s, motivo_id=%s, motivo_obs=%s, fechada_em=%s WHERE {onde} AND id=%s RETURNING id",
                (etapa_id, status, motivo_id, _texto(motivo_obs, "a observação", False, 500), fechada, *p, op_id))
        return self.oportunidade(op_id)

    # ---- atividades ---------------------------------------------------------------------------
    def atividades(self, pendentes: bool = False, cliente_id: int | None = None, oportunidade_id: int | None = None) -> list[dict]:
        onde, p = self._dono("a")
        if pendentes:
            onde += " AND a.feita=%s"
            p += (False,)
        if cliente_id:
            onde += " AND a.cliente_id=%s"
            p += (cliente_id,)
        if oportunidade_id:
            onde += " AND a.oportunidade_id=%s"
            p += (oportunidade_id,)
        rows = self._x(f"SELECT a.*, c.nome AS cliente, o.titulo AS oportunidade FROM crm_atividades a "
                       f"LEFT JOIN crm_clientes c ON c.tenant_id=a.tenant_id AND c.id=a.cliente_id "
                       f"LEFT JOIN crm_oportunidades o ON o.tenant_id=a.tenant_id AND o.id=a.oportunidade_id "
                       f"WHERE {onde} ORDER BY a.feita, a.prazo, a.id", p)
        return [r | {"feita": bool(r["feita"])} for r in rows]

    def criar_atividade(self, dados: dict) -> int:
        tipo = dados.get("tipo")
        if tipo not in TIPOS_ATIVIDADE:
            raise CrmInvalido("a atividade é ligação, reunião ou tarefa")
        cliente_id = int(dados.get("cliente_id") or 0) or None
        op_id = int(dados.get("oportunidade_id") or 0) or None
        if op_id:
            cliente_id = self.oportunidade(op_id)["cliente_id"]
        if not cliente_id:
            raise CrmInvalido("ligue a atividade a um cliente ou a uma oportunidade")
        self.cliente(cliente_id)
        prazo = _data(dados.get("prazo"), "o prazo")
        if not prazo:
            raise CrmInvalido("informe o prazo")
        return self._x("INSERT INTO crm_atividades (tenant_id, tipo, descricao, prazo, cliente_id, oportunidade_id, responsavel, feita, criado_em) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, tipo, _texto(dados.get("descricao"), "a descrição", True, 300), prazo, cliente_id, op_id,
                        self._resp(dados.get("responsavel")), False, time.time()))[0]["id"]

    def concluir_atividade(self, atividade_id: int, feita: bool = True) -> None:
        onde, p = self._dono()
        r = self._x(f"UPDATE crm_atividades SET feita=%s, feita_em=%s WHERE {onde} AND id=%s RETURNING id",
                    (feita, time.time() if feita else None, *p, atividade_id))
        if not r:
            raise CrmNaoEncontrado("atividade não encontrada")

    def atencao(self, hoje: date | None = None) -> list[dict]:
        """Para o Início: atividades do próprio usuário vencidas ou de hoje (mesmo o gestor só vê as dele aqui)."""
        hoje = hoje or date.today()  # noqa: DTZ011
        rows = self._x("SELECT prazo FROM crm_atividades WHERE tenant_id=%s AND responsavel=%s AND feita=%s AND prazo <= %s",
                       (self.tenant, self.email, False, hoje.isoformat()))
        vencidas = sum(r["prazo"] < hoje.isoformat() for r in rows)
        hoje_n = len(rows) - vencidas
        out = []
        if vencidas:
            out.append({"tipo": "crm", "nivel": "erro", "texto": f"{vencidas} {'atividade vencida' if vencidas == 1 else 'atividades vencidas'} no CRM"})
        if hoje_n:
            out.append({"tipo": "crm", "nivel": "acao", "texto": f"{hoje_n} {'atividade' if hoje_n == 1 else 'atividades'} do CRM para hoje"})
        return out

    # ---- exportação para Indicadores e Análises -----------------------------------------------
    def exportar(self) -> dict[str, list[dict]]:
        """Tabelas planas do CRM inteiro da empresa (chame com a visão da equipe), com os campos personalizados abertos."""
        nomes_ops = {str(c["id"]): c["nome"] for c in self.campos("oportunidade")}
        nomes_cli = {str(c["id"]): c["nome"] for c in self.campos("cliente")}
        etapas = {e["id"]: e["nome"] for e in self.etapas()}
        motivos = {m["id"]: m["nome"] for m in self.motivos(todos=True)}
        dia = lambda t: date.fromtimestamp(t).isoformat() if t else None  # noqa: DTZ012
        ops = [{"oportunidade_id": o["id"], "titulo": o["titulo"], "cliente": o["cliente"], "cliente_id": o["cliente_id"], "valor": o["valor"],
                "etapa": etapas.get(o["etapa_id"]), "status": o["status"], "responsavel": o["responsavel"], "previsao": o["previsao"],
                "criada_em": dia(o["criado_em"]), "fechada_em": dia(o["fechada_em"]), "motivo_perda": motivos.get(o["motivo_id"]),
                **{nomes_ops[k]: v for k, v in o["campos"].items() if k in nomes_ops}} for o in self.oportunidades()]
        clis = [{"cliente_id": c["id"], "nome": c["nome"], "responsavel": c["responsavel"], "criado_em": dia(c["criado_em"]),
                 "oportunidades_abertas": c["abertas"], **{nomes_cli[k]: v for k, v in c["campos"].items() if k in nomes_cli}}
                for c in self.clientes(limite=100000)]
        return {"crm_oportunidades": ops, "crm_clientes": clis}


# ---- importação de planilha (grill: mapear colunas, prévia, repetidos avisados) ------------

ALVOS = {"nome": "nome", "documento": "documento (CPF/CNPJ)", "email": "e-mail", "telefone": "telefone", "responsavel": "responsável (e-mail)"}
_PISTAS = {
    "nome": ("nome", "razao social", "razão social", "cliente", "empresa", "fantasia"),
    "documento": ("cnpj", "cpf", "documento", "doc"),
    "email": ("email", "e-mail", "e mail"),
    "telefone": ("telefone", "celular", "whatsapp", "fone", "tel"),
    "responsavel": ("responsavel", "responsável", "vendedor", "dono"),
}
MAX_LINHAS_IMPORTACAO = 2000


def ler_planilha(caminho: Any) -> tuple[list[str], list[dict]]:
    """CSV (vírgula ou ponto e vírgula) ou Excel, tudo como texto: a validação é a do cadastro."""
    from pathlib import Path

    import pandas as pd

    p = Path(caminho)
    if p.suffix.lower() == ".xlsx":
        df = pd.read_excel(p, dtype=str)
    elif p.suffix.lower() == ".csv":
        df = pd.read_csv(p, dtype=str, sep=None, engine="python", encoding="utf-8-sig")
    else:
        raise CrmInvalido("use CSV ou Excel (.xlsx)")
    df = df.dropna(how="all")
    if len(df) > MAX_LINHAS_IMPORTACAO:
        raise CrmInvalido(f"até {MAX_LINHAS_IMPORTACAO} linhas por importação")
    colunas = [" ".join(str(c).split()) for c in df.columns]
    df.columns = colunas
    return colunas, [{k: (None if v is None or (isinstance(v, float) and math.isnan(v)) else str(v).strip()) for k, v in r.items()}
                     for r in df.to_dict("records")]


def _norm(t: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c)).replace("_", " ").strip()


def propor_mapa(colunas: list[str], campos: list[dict]) -> dict[str, str]:
    """Coluna da planilha → alvo (`nome`, `email`… ou `campo:<id>`). Cada alvo uma vez; o resto fica de fora."""
    mapa: dict[str, str] = {}
    usados: set[str] = set()
    for col in colunas:
        n = _norm(col)
        alvo = next((a for a, pistas in _PISTAS.items() if a not in usados and any(n == _norm(x) or n.startswith(_norm(x) + " ") for x in pistas)), None)
        if not alvo:
            alvo = next((f"campo:{c['id']}" for c in campos if c["entidade"] == "cliente" and _norm(c["nome"]) == n and f"campo:{c['id']}" not in usados), None)
        if alvo:
            mapa[col], _ = alvo, usados.add(alvo)
    return mapa


def _linha_para_cliente(linha: dict, mapa: dict[str, str]) -> dict:
    dados: dict[str, Any] = {"campos": {}}
    for col, alvo in mapa.items():
        v = linha.get(col)
        if alvo.startswith("campo:"):
            dados["campos"][alvo.split(":", 1)[1]] = v
        elif alvo in ALVOS:
            dados[alvo] = v
    return dados


def previa_importacao(repo: CrmRepo, linhas: list[dict], mapa: dict[str, str], amostra: int = 5) -> dict:
    """O que vai acontecer, sem gravar: válidos, com erro, repetidos (na planilha e no CRM) e quantos cabem na cota."""
    if "nome" not in mapa.values():
        raise CrmInvalido("escolha a coluna do nome")
    validos, erros, repetidos = [], [], []
    vistos: set[str] = set()
    for i, linha in enumerate(linhas, start=2):  # linha 1 é o cabeçalho
        d = _linha_para_cliente(linha, mapa)
        try:
            _texto(d.get("nome"), "o nome", True)
            em = _email(d.get("email"))
            doc = documento_limpo(d.get("documento"))
            repo._valores_campos("cliente", d["campos"])
            if not repo.equipe and _email(d.get("responsavel")) not in (None, repo.email):
                raise CrmInvalido("o operador só importa no próprio nome")
        except CrmInvalido as e:
            erros.append({"linha": i, "motivo": str(e)})
            continue
        chaves = {k for k in (f"d:{doc}" if doc else "", f"e:{em}" if em else "") if k}
        if chaves & vistos or repo.repetidos(doc, em):
            repetidos.append({"linha": i, "nome": d.get("nome")})
            continue
        vistos |= chaves
        validos.append(d)
    livre = max(0, COTA_CLIENTES - repo.uso()["crm_clientes"])
    return {"total": len(linhas), "validos": len(validos), "cabem": min(livre, len(validos)), "erros": erros[:20], "n_erros": len(erros),
            "repetidos": repetidos[:20], "n_repetidos": len(repetidos), "amostra": validos[:amostra], "_validos": validos}


def importar(repo: CrmRepo, linhas: list[dict], mapa: dict[str, str]) -> dict:
    """Grava os válidos que cabem na cota. Repetidos e linhas com erro ficam de fora, e a resposta diz quantos."""
    prev = previa_importacao(repo, linhas, mapa)
    criados = [repo.criar_cliente(d, contar_cota=False) for d in prev["_validos"][:prev["cabem"]]]
    return {"criados": len(criados), "fora_da_cota": prev["validos"] - prev["cabem"], "n_repetidos": prev["n_repetidos"], "n_erros": prev["n_erros"],
            "erros": prev["erros"]}
