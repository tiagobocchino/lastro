"""Financeiro (card LST-69, plano `docs/planos/plataforma-modular.md`, fase 5).

Regras do grill de 02/12:
- admin e gestor veem e lançam; só o admin fecha o mês, mexe nas categorias e na configuração (saldo, origem);
- cota grátis de 300 lançamentos por mês (contas criadas no mês, à mão ou por importação); o que vem do ERP não conta;
- baixa total, com data e valor efetivo (a diferença é juro ou desconto); situações: aberta, quitada e cancelada;
  "vencida" sai do vencimento; não há pagamento parcial;
- um caixa só, com saldo inicial ajustável; o fluxo soma o realizado e projeta o previsto; sem conciliação bancária;
- modo ERP, só leitura (ADR 0002): as contas vêm da última carga do conector; fluxo, DRE e fechamento são os mesmos;
- categorias por modelo ou lista em branco; cada categoria tem um grupo da DRE;
- fechamento: trava o mês e guarda o retrato (DRE e caixa), compara com o anterior e lista pendências; o admin reabre;
- repetição mensal (12 meses) e parcelado em N.

`FinanceiroRepo` serve ao SQLite e ao Postgres como o `TarefasRepo`: o banco entrega o executor (SQL com `%s`), e no
Postgres a RLS da migração 0020 é a primeira trava; o papel conferido aqui é a segunda. Os cálculos (fluxo, DRE,
retrato) são funções puras sobre listas de contas, para servir igual ao Lastro e ao ERP.
"""

from __future__ import annotations

import calendar
import json
import math
import re
import time
import unicodedata
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

PAPEIS = frozenset({"admin", "gestor"})
COTA_MES = 300
TIPOS = {"receber": "a receber", "pagar": "a pagar"}
SITUACOES = {"aberta": "em aberto", "quitada": "quitada", "cancelada": "cancelada"}
GRUPOS = {  # grupo da DRE → (nome, sinal no resultado, tipos de conta que aceita)
    "receita_bruta": ("Receita bruta", 1, ("receber",)),
    "impostos": ("Impostos sobre vendas", -1, ("pagar",)),
    "custos": ("Custos", -1, ("pagar",)),
    "despesas": ("Despesas operacionais", -1, ("pagar",)),
    "financeiras": ("Resultado financeiro", 0, ("receber", "pagar")),  # receber soma, pagar subtrai
}
MODELOS = {
    "servicos": ("Prestação de serviços", [
        ("Serviços prestados", "receita_bruta"), ("Mensalidades e contratos", "receita_bruta"),
        ("Impostos sobre serviços (ISS, Simples)", "impostos"),
        ("Terceiros e subcontratados", "custos"), ("Materiais usados no serviço", "custos"),
        ("Salários e encargos", "despesas"), ("Aluguel e condomínio", "despesas"), ("Energia, água e internet", "despesas"),
        ("Contabilidade e serviços", "despesas"), ("Marketing", "despesas"), ("Sistemas e assinaturas", "despesas"),
        ("Rendimentos e juros recebidos", "financeiras"), ("Tarifas bancárias e juros pagos", "financeiras")]),
    "comercio": ("Comércio", [
        ("Vendas de mercadorias", "receita_bruta"), ("Outras receitas de vendas", "receita_bruta"),
        ("Impostos sobre vendas (ICMS, Simples)", "impostos"),
        ("Compra de mercadorias", "custos"), ("Frete de compras", "custos"),
        ("Salários e encargos", "despesas"), ("Comissões", "despesas"), ("Aluguel e condomínio", "despesas"),
        ("Energia, água e internet", "despesas"), ("Contabilidade e serviços", "despesas"), ("Marketing", "despesas"),
        ("Rendimentos e juros recebidos", "financeiras"), ("Tarifas bancárias e juros pagos", "financeiras")]),
}
REPETICOES = ("", "mensal", "parcelas")
MESES_REPETICAO = 12
MAX_PARCELAS = 48
ORIGENS = ("lastro", "erp")

Executor = Callable[[str, tuple], list[dict]]


class FinanceiroInvalido(ValueError):
    pass


class FinanceiroCotaEsgotada(PermissionError):
    pass


class FinanceiroNaoEncontrado(LookupError):
    pass


class MesFechado(PermissionError):
    pass


class SoLeitura(PermissionError):
    """Modo ERP: as contas vêm do conector e não se digitam nem se baixam no Lastro."""


# ---- validação ------------------------------------------------------------------------------------------

def _texto(v: object, campo: str, obrigatorio: bool = False, maximo: int = 200) -> str | None:
    t = " ".join(str(v if v is not None else "").split())
    if obrigatorio and not t:
        raise FinanceiroInvalido(f"preencha {campo}")
    if len(t) > maximo:
        raise FinanceiroInvalido(f"{campo} passa de {maximo} caracteres")
    return t or None


def data_iso(v: object, campo: str = "a data", obrigatorio: bool = True) -> str | None:
    """Aceita AAAA-MM-DD (e data e hora) e DD/MM/AAAA, que é como o Omie e as planilhas mandam."""
    s = str(v if v is not None else "").strip()
    if not s or s.lower() in ("nan", "none", "nat"):
        if obrigatorio:
            raise FinanceiroInvalido(f"informe {campo}")
        return None
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s[:10])
    try:
        d = date(int(m[3]), int(m[2]), int(m[1])) if m else date.fromisoformat(s[:10])
    except ValueError as e:
        raise FinanceiroInvalido(f"{campo}: data inválida ({s[:20]})") from e
    return d.isoformat()


def valor(v: object, campo: str = "o valor") -> float:
    """Número positivo; aceita "1.234,56", "1234.56" e "R$ 1.234,56"."""
    if isinstance(v, (int, float)):
        n = float(v)
    else:
        s = re.sub(r"[^\d,.\-]", "", str(v or ""))
        if "," in s or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # "1.234,56" e "2.950" (milhar), como se escreve no Brasil
            s = s.replace(".", "").replace(",", ".")
        try:
            n = float(s)
        except ValueError as e:
            raise FinanceiroInvalido(f"{campo}: número inválido") from e
    if math.isnan(n) or n <= 0:
        raise FinanceiroInvalido(f"{campo} precisa ser maior que zero")
    return round(n, 2)


def mes_de(d: str) -> str:
    return d[:7]


def _mes_valido(m: object) -> str:
    s = str(m or "")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s):
        raise FinanceiroInvalido("mês inválido (use AAAA-MM)")
    return s


def somar_meses(d: date, n: int) -> date:
    total = d.month - 1 + n
    ano, mes = d.year + total // 12, total % 12 + 1
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def mes_anterior(m: str) -> str:
    return somar_meses(date.fromisoformat(m + "-01"), -1).isoformat()[:7]


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


# ---- repositório ----------------------------------------------------------------------------------------

class FinanceiroRepo:
    SQL_USO = "SELECT count(*) AS n FROM fin_contas WHERE tenant_id=%s AND criado_em >= %s"
    COLS = ("c.id, c.tipo, c.descricao, c.parceiro, c.categoria_id, c.vencimento, c.valor, c.situacao, c.pago_em, c.valor_pago, "
            "c.grupo, c.parcela, c.criado_por, c.criado_em, cat.nome AS categoria, cat.grupo_dre")

    def __init__(self, executar: Executor, tenant: str, email: str, papel: str, sql_uso: str | None = None):
        if sql_uso:
            self.SQL_USO = sql_uso
        self._x, self.tenant, self.email, self.papel = executar, tenant, email.lower(), papel
        self.admin = papel == "admin"

    def _exigir(self, admin: bool = False) -> None:
        if self.papel not in PAPEIS:
            raise PermissionError("só admin e gestor usam o Financeiro")
        if admin and not self.admin:
            raise PermissionError("só o admin faz isso no Financeiro")

    # ---- configuração ---------------------------------------------------------------------------
    def config(self) -> dict:
        r = self._x("SELECT saldo_inicial, saldo_data, origem, erp, plano FROM fin_config WHERE tenant_id=%s", (self.tenant,))
        c = r[0] if r else {"saldo_inicial": 0.0, "saldo_data": None, "origem": "lastro", "erp": None, "plano": None}
        erp = c.get("erp")
        return {"saldo_inicial": float(c["saldo_inicial"] or 0), "saldo_data": c["saldo_data"], "origem": c["origem"] or "lastro",
                "erp": (json.loads(erp) if isinstance(erp, str) else erp) or {}, "plano": c["plano"]}

    def salvar_config(self, dados: dict) -> dict:
        self._exigir(admin=True)
        atual = self.config()
        saldo = dados.get("saldo_inicial", atual["saldo_inicial"])
        try:
            saldo = round(float(str(saldo).replace(",", ".")) if not isinstance(saldo, (int, float)) else float(saldo), 2)
        except ValueError as e:
            raise FinanceiroInvalido("saldo inicial: número inválido") from e
        sdata = data_iso(dados.get("saldo_data", atual["saldo_data"]), "a data do saldo", obrigatorio=False)
        origem = dados.get("origem", atual["origem"])
        if origem not in ORIGENS:
            raise FinanceiroInvalido("a origem é o Lastro ou o ERP")
        erp = dados.get("erp", atual["erp"]) or {}
        if origem == "erp" and not erp.get("fontes"):
            raise FinanceiroInvalido("escolha a fonte do ERP com as contas")
        plano = dados.get("plano", atual["plano"])
        self._x("INSERT INTO fin_config (tenant_id, saldo_inicial, saldo_data, origem, erp, plano, atualizado_em) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (tenant_id) DO UPDATE SET saldo_inicial=excluded.saldo_inicial, saldo_data=excluded.saldo_data, "
                "origem=excluded.origem, erp=excluded.erp, plano=excluded.plano, atualizado_em=excluded.atualizado_em RETURNING tenant_id",
                (self.tenant, saldo, sdata, origem, json.dumps(erp, ensure_ascii=False), plano, time.time()))
        return self.config()

    # ---- categorias -----------------------------------------------------------------------------
    def categorias(self, todas: bool = False) -> list[dict]:
        self._exigir()
        cond = "" if todas else " AND ativa"
        return self._x(f"SELECT id, nome, grupo_dre, ativa FROM fin_categorias WHERE tenant_id=%s{cond} ORDER BY grupo_dre, nome", (self.tenant,))

    def aplicar_plano(self, escolha: str) -> list[dict]:
        """`servicos`/`comercio` cria as categorias do modelo (as que ainda não existem); `branco` só registra a escolha."""
        self._exigir(admin=True)
        if escolha != "branco" and escolha not in MODELOS:
            raise FinanceiroInvalido("modelo desconhecido")
        if escolha != "branco":
            existentes = {_norm(c["nome"]) for c in self.categorias(todas=True)}
            for nome, grupo in MODELOS[escolha][1]:
                if _norm(nome) not in existentes:
                    self._inserir_categoria(nome, grupo)
        self.salvar_config({"plano": escolha})
        return self.categorias()

    def _inserir_categoria(self, nome: str, grupo: str) -> int:
        return self._x("INSERT INTO fin_categorias (tenant_id, nome, grupo_dre, ativa) VALUES (%s,%s,%s,%s) RETURNING id",
                       (self.tenant, nome, grupo, True))[0]["id"]

    def salvar_categoria(self, dados: dict) -> int:
        self._exigir(admin=True)
        nome = _texto(dados.get("nome"), "o nome da categoria", True, 80)
        grupo = dados.get("grupo_dre")
        if grupo not in GRUPOS:
            raise FinanceiroInvalido("escolha o grupo da DRE")
        cid = int(dados.get("id") or 0)
        repetida = [c for c in self.categorias(todas=True) if _norm(c["nome"]) == _norm(nome or "") and c["id"] != cid]
        if repetida:
            raise FinanceiroInvalido("já existe uma categoria com esse nome")
        if not cid:
            return self._inserir_categoria(nome or "", grupo)
        r = self._x("UPDATE fin_categorias SET nome=%s, grupo_dre=%s, ativa=%s WHERE tenant_id=%s AND id=%s RETURNING id",
                    (nome, grupo, bool(dados.get("ativa", True)), self.tenant, cid))
        if not r:
            raise FinanceiroNaoEncontrado("categoria não encontrada")
        return cid

    def _categoria(self, cid: object, tipo: str) -> int | None:
        if cid in (None, "", 0, "0"):
            return None
        c = next((c for c in self.categorias(todas=True) if c["id"] == int(str(cid))), None)
        if not c:
            raise FinanceiroInvalido("categoria não encontrada")
        if tipo not in GRUPOS[c["grupo_dre"]][2]:
            raise FinanceiroInvalido(f"a categoria {c['nome']} não serve para conta {TIPOS[tipo]}")
        return c["id"]

    # ---- fechamento (trava) ---------------------------------------------------------------------
    def fechamentos(self) -> list[dict]:
        self._exigir()
        rows = self._x("SELECT mes, retrato, fechado_por, fechado_em FROM fin_fechamentos WHERE tenant_id=%s AND fechado ORDER BY mes DESC", (self.tenant,))
        for r in rows:
            r["retrato"] = json.loads(r["retrato"]) if isinstance(r["retrato"], str) else r["retrato"]
        return rows

    def meses_fechados(self) -> set[str]:
        return {r["mes"] for r in self._x("SELECT mes FROM fin_fechamentos WHERE tenant_id=%s AND fechado", (self.tenant,))}

    def _livre(self, *datas: str | None) -> None:
        fechados = self.meses_fechados()
        for d in datas:
            if d and mes_de(d) in fechados:
                raise MesFechado(f"o mês {mes_de(d)[5:]}/{mes_de(d)[:4]} está fechado; o admin reabre para mexer")

    def fechar(self, mes: str, retrato: dict) -> None:
        self._exigir(admin=True)
        mes = _mes_valido(mes)
        if mes in self.meses_fechados():
            raise FinanceiroInvalido("este mês já está fechado")
        self._x("INSERT INTO fin_fechamentos (tenant_id, mes, retrato, fechado, fechado_por, fechado_em) VALUES (%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (tenant_id, mes) DO UPDATE SET retrato=excluded.retrato, fechado=excluded.fechado, "
                "fechado_por=excluded.fechado_por, fechado_em=excluded.fechado_em RETURNING mes",
                (self.tenant, mes, json.dumps(retrato, ensure_ascii=False), True, self.email, time.time()))

    def reabrir(self, mes: str) -> None:
        self._exigir(admin=True)
        mes = _mes_valido(mes)
        if not self._x("UPDATE fin_fechamentos SET fechado=%s WHERE tenant_id=%s AND mes=%s AND fechado RETURNING mes", (False, self.tenant, mes)):
            raise FinanceiroInvalido("este mês não está fechado")

    # ---- contas ---------------------------------------------------------------------------------
    def uso(self, agora: float | None = None) -> int:
        inicio = time.mktime(time.localtime(agora)[:2] + (1, 0, 0, 0, 0, 0, -1))
        r = self._x(self.SQL_USO, (self.tenant, inicio) if "%s" in self.SQL_USO else ())
        return int(r[0]["n"])

    def contas(self) -> list[dict]:
        """Todas as contas da empresa (para a lista e os cálculos). Canceladas vêm junto; os cálculos as ignoram."""
        self._exigir()
        return self._x(f"SELECT {self.COLS} FROM fin_contas c LEFT JOIN fin_categorias cat ON cat.id = c.categoria_id "
                       "WHERE c.tenant_id=%s ORDER BY c.vencimento, c.id LIMIT 20000", (self.tenant,))

    def conta(self, cid: int) -> dict:
        self._exigir()
        r = self._x(f"SELECT {self.COLS} FROM fin_contas c LEFT JOIN fin_categorias cat ON cat.id = c.categoria_id "
                    "WHERE c.tenant_id=%s AND c.id=%s", (self.tenant, int(cid)))
        if not r:
            raise FinanceiroNaoEncontrado("conta não encontrada")
        return r[0]

    def _dados(self, dados: dict) -> dict:
        tipo = dados.get("tipo")
        if tipo not in TIPOS:
            raise FinanceiroInvalido("a conta é a pagar ou a receber")
        return {"tipo": tipo, "descricao": _texto(dados.get("descricao"), "a descrição", True),
                "parceiro": _texto(dados.get("parceiro"), "o cliente ou fornecedor", False, 120),
                "categoria_id": self._categoria(dados.get("categoria_id"), tipo),
                "vencimento": data_iso(dados.get("vencimento"), "o vencimento"), "valor": valor(dados.get("valor"))}

    def preparar(self, dados: dict) -> list[dict]:
        """As contas que um lançamento gera (uma, 12 mensais ou N parcelas), já validadas, sem gravar."""
        d = self._dados(dados)
        rep = dados.get("repeticao") or ""
        if rep not in REPETICOES:
            raise FinanceiroInvalido("a repetição é mensal ou parcelada")
        venc = date.fromisoformat(d["vencimento"])
        if rep == "mensal":
            return [d | {"vencimento": somar_meses(venc, i).isoformat(), "parcela": f"{i + 1}/{MESES_REPETICAO}"} for i in range(MESES_REPETICAO)]
        if rep == "parcelas":
            try:
                n = int(dados.get("parcelas") or 0)
            except ValueError as e:
                raise FinanceiroInvalido("número de parcelas inválido") from e
            if not 2 <= n <= MAX_PARCELAS:
                raise FinanceiroInvalido(f"parcelado vai de 2 a {MAX_PARCELAS} vezes")
            base = round(d["valor"] / n, 2)
            ultima = round(d["valor"] - base * (n - 1), 2)
            return [d | {"vencimento": somar_meses(venc, i).isoformat(), "valor": ultima if i == n - 1 else base, "parcela": f"{i + 1}/{n}"}
                    for i in range(n)]
        return [d | {"parcela": None}]

    def criar(self, dados: dict, contar_cota: bool = True) -> list[int]:
        self._exigir()
        novas = self.preparar(dados)
        self._livre(*(n["vencimento"] for n in novas))
        if contar_cota and self.uso() + len(novas) > COTA_MES:
            raise FinanceiroCotaEsgotada(f"a cota grátis de {COTA_MES} lançamentos por mês acabou"
                                         + (f" (este lançamento gera {len(novas)} contas)" if len(novas) > 1 else ""))
        grupo = f"{int(time.time() * 1000)}-{self.email[:20]}" if len(novas) > 1 else None
        return [self._inserir(n, grupo) for n in novas]

    def _inserir(self, d: dict, grupo: str | None, situacao: str = "aberta", pago_em: str | None = None, valor_pago: float | None = None) -> int:
        return self._x("INSERT INTO fin_contas (tenant_id, tipo, descricao, parceiro, categoria_id, vencimento, valor, situacao, pago_em, "
                       "valor_pago, grupo, parcela, criado_por, criado_em) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (self.tenant, d["tipo"], d["descricao"], d["parceiro"], d["categoria_id"], d["vencimento"], d["valor"], situacao,
                        pago_em, valor_pago, grupo, d.get("parcela"), self.email, time.time()))[0]["id"]

    def atualizar(self, cid: int, dados: dict) -> None:
        c = self.conta(cid)
        if c["situacao"] != "aberta":
            raise FinanceiroInvalido("só conta em aberto muda; estorne a baixa antes")
        d = self._dados({k: dados.get(k, c[k]) for k in ("tipo", "descricao", "parceiro", "categoria_id", "vencimento", "valor")})
        self._livre(c["vencimento"], d["vencimento"])
        self._x("UPDATE fin_contas SET tipo=%s, descricao=%s, parceiro=%s, categoria_id=%s, vencimento=%s, valor=%s "
                "WHERE tenant_id=%s AND id=%s RETURNING id",
                (d["tipo"], d["descricao"], d["parceiro"], d["categoria_id"], d["vencimento"], d["valor"], self.tenant, int(cid)))

    def baixar(self, cid: int, pago_em: object, valor_pago: object = None) -> None:
        c = self.conta(cid)
        if c["situacao"] != "aberta":
            raise FinanceiroInvalido("só conta em aberto recebe baixa")
        dia = data_iso(pago_em, "a data do pagamento")
        vp = valor(valor_pago if valor_pago not in (None, "") else c["valor"], "o valor pago")
        self._livre(c["vencimento"], dia)
        self._x("UPDATE fin_contas SET situacao='quitada', pago_em=%s, valor_pago=%s WHERE tenant_id=%s AND id=%s RETURNING id",
                (dia, vp, self.tenant, int(cid)))

    def estornar(self, cid: int) -> None:
        """Desfaz a baixa (ou o cancelamento): a conta volta a ficar em aberto."""
        c = self.conta(cid)
        if c["situacao"] == "aberta":
            raise FinanceiroInvalido("a conta já está em aberto")
        self._livre(c["vencimento"], c["pago_em"])
        self._x("UPDATE fin_contas SET situacao='aberta', pago_em=NULL, valor_pago=NULL WHERE tenant_id=%s AND id=%s RETURNING id",
                (self.tenant, int(cid)))

    def cancelar(self, cid: int, grupo: bool = False) -> int:
        """Cancela a conta (ou ela e as seguintes em aberto da mesma série). Devolve quantas cancelou."""
        c = self.conta(cid)
        if c["situacao"] != "aberta":
            raise FinanceiroInvalido("só conta em aberto é cancelada")
        alvo = [c]
        if grupo and c["grupo"]:
            alvo = [o for o in self.contas() if o["grupo"] == c["grupo"] and o["situacao"] == "aberta" and o["vencimento"] >= c["vencimento"]]
        self._livre(*(o["vencimento"] for o in alvo))
        for o in alvo:
            self._x("UPDATE fin_contas SET situacao='cancelada' WHERE tenant_id=%s AND id=%s RETURNING id", (self.tenant, o["id"]))
        return len(alvo)


# ---- cálculos (Lastro e ERP) ----------------------------------------------------------------------------

def _ativas(contas: list[dict]) -> list[dict]:
    return [c for c in contas if c.get("situacao") != "cancelada"]


def _sinal(c: dict) -> int:
    return 1 if c["tipo"] == "receber" else -1


def efetivo(c: dict) -> float:
    return float(c["valor_pago"] if c.get("situacao") == "quitada" and c.get("valor_pago") is not None else c["valor"])


def saldo_realizado(contas: list[dict], cfg: dict, ate: str) -> float:
    """Saldo inicial + o que entrou − o que saiu, pagos da data do saldo até `ate` (inclusive)."""
    desde = cfg.get("saldo_data") or "0000-01-01"
    mov = sum(_sinal(c) * efetivo(c) for c in contas if c.get("situacao") == "quitada" and c.get("pago_em") and desde <= c["pago_em"] <= ate)
    return round(float(cfg.get("saldo_inicial") or 0) + mov, 2)


def _periodos(periodo: str, hoje: date) -> list[tuple[date, date, str]]:
    if periodo == "semana":
        ini = hoje - timedelta(days=hoje.weekday()) - timedelta(weeks=4)
        return [(ini + timedelta(weeks=i), ini + timedelta(weeks=i, days=6), (ini + timedelta(weeks=i)).strftime("%d/%m")) for i in range(13)]
    if periodo == "mes":
        out = []
        for i in range(-3, 7):
            d = somar_meses(hoje.replace(day=1), i)
            out.append((d, d.replace(day=calendar.monthrange(d.year, d.month)[1]), f"{d.month:02d}/{d.year}"))
        return out
    raise FinanceiroInvalido("o fluxo é por semana ou por mês")


def fluxo(contas: list[dict], cfg: dict, periodo: str = "mes", hoje: date | None = None) -> dict:
    """Realizado (pelo dia do pagamento) e previsto (pelo vencimento) por período, com o saldo de cada um.
    Conta em aberto e já vencida entra como prevista no período de hoje: ainda é dinheiro esperado."""
    hoje = hoje or date.today()  # noqa: DTZ011  (data local do servidor, como o CRM)
    ativas = _ativas(contas)
    pers = _periodos(periodo, hoje)
    saldo = saldo_realizado(ativas, cfg, (pers[0][0] - timedelta(days=1)).isoformat())
    linhas = []
    for ini, fim, rotulo in pers:
        i, f = ini.isoformat(), fim.isoformat()
        pagos = [c for c in ativas if c.get("situacao") == "quitada" and c.get("pago_em") and i <= c["pago_em"] <= f
                 and c["pago_em"] >= (cfg.get("saldo_data") or "0000-01-01")]
        abertas = []
        if fim >= hoje:
            abertas = [c for c in ativas if c.get("situacao") == "aberta"
                       and (i <= c["vencimento"] <= f or (ini <= hoje <= fim and c["vencimento"] < i))]
        ent_r = sum(efetivo(c) for c in pagos if c["tipo"] == "receber")
        sai_r = sum(efetivo(c) for c in pagos if c["tipo"] == "pagar")
        ent_p = sum(float(c["valor"]) for c in abertas if c["tipo"] == "receber")
        sai_p = sum(float(c["valor"]) for c in abertas if c["tipo"] == "pagar")
        saldo = round(saldo + ent_r - sai_r + ent_p - sai_p, 2)
        linhas.append({"inicio": i, "fim": f, "rotulo": rotulo, "atual": ini <= hoje <= fim, "passado": fim < hoje,
                       "entradas_realizadas": round(ent_r, 2), "saidas_realizadas": round(sai_r, 2),
                       "entradas_previstas": round(ent_p, 2), "saidas_previstas": round(sai_p, 2), "saldo": saldo})
    return {"periodo": periodo, "saldo_hoje": saldo_realizado(ativas, cfg, hoje.isoformat()),
            "saldo_30_dias": saldo_projetado(ativas, cfg, 30, hoje), "linhas": linhas}


def saldo_projetado(contas: list[dict], cfg: dict, dias: int = 30, hoje: date | None = None) -> float:
    hoje = hoje or date.today()  # noqa: DTZ011  (idem)
    lim = (hoje + timedelta(days=dias)).isoformat()
    abertas = sum(_sinal(c) * float(c["valor"]) for c in _ativas(contas) if c.get("situacao") == "aberta" and c["vencimento"] <= lim)
    return round(saldo_realizado(contas, cfg, hoje.isoformat()) + abertas, 2)


def _grupo(c: dict) -> str:
    g = c.get("grupo_dre")
    if g in GRUPOS and c["tipo"] in GRUPOS[g][2]:
        return g
    return "receita_bruta" if c["tipo"] == "receber" else "despesas"


def dre(contas: list[dict], mes: str) -> dict:
    """DRE gerencial por competência (o mês do vencimento): quitadas pelo valor pago, abertas pelo valor previsto."""
    do_mes = [c for c in _ativas(contas) if mes_de(c["vencimento"]) == mes]
    grupos: dict[str, dict[str, float]] = {g: {} for g in GRUPOS}
    for c in do_mes:
        g = _grupo(c)
        nome = c.get("categoria") or "Sem categoria"
        v = efetivo(c) * (_sinal(c) if g == "financeiras" else 1)
        grupos[g][nome] = grupos[g].get(nome, 0.0) + v
    tot = {g: round(sum(v.values()), 2) for g, v in grupos.items()}
    liquida = round(tot["receita_bruta"] - tot["impostos"], 2)
    bruto = round(liquida - tot["custos"], 2)
    operacional = round(bruto - tot["despesas"], 2)
    resultado = round(operacional + tot["financeiras"], 2)
    linhas = [{"grupo": g, "nome": GRUPOS[g][0], "total": tot[g],
               "categorias": [{"nome": n, "total": round(v, 2)} for n, v in sorted(grupos[g].items(), key=lambda x: -abs(x[1]))]} for g in GRUPOS]
    return {"mes": mes, "grupos": linhas, "receita_liquida": liquida, "lucro_bruto": bruto, "resultado_operacional": operacional,
            "resultado": resultado, "margem": round(resultado / tot["receita_bruta"], 4) if tot["receita_bruta"] else None}


def pendencias(contas: list[dict], mes: str) -> list[dict]:
    """O que impede um fechamento limpo: contas do mês (ou de antes) ainda em aberto, e contas do mês sem categoria."""
    fim = mes + "-31"
    out = []
    for c in _ativas(contas):
        motivos = []
        if c.get("situacao") == "aberta" and c["vencimento"] <= fim:
            motivos.append("em aberto" if mes_de(c["vencimento"]) == mes else "em aberto desde " + c["vencimento"][8:10] + "/" + c["vencimento"][5:7])
        if mes_de(c["vencimento"]) == mes and not c.get("categoria"):
            motivos.append("sem categoria")
        if motivos:
            out.append({"id": c.get("id"), "tipo": c["tipo"], "descricao": c.get("descricao"), "vencimento": c["vencimento"],
                        "valor": float(c["valor"]), "motivos": motivos})
    return out


def caixa_do_mes(contas: list[dict], cfg: dict, mes: str) -> dict:
    ini = mes + "-01"
    fim = date.fromisoformat(ini).replace(day=calendar.monthrange(int(mes[:4]), int(mes[5:]))[1]).isoformat()
    ativas = _ativas(contas)
    antes = saldo_realizado(ativas, cfg, (date.fromisoformat(ini) - timedelta(days=1)).isoformat())
    pagos = [c for c in ativas if c.get("situacao") == "quitada" and c.get("pago_em") and ini <= c["pago_em"] <= fim
             and c["pago_em"] >= (cfg.get("saldo_data") or "0000-01-01")]
    ent = round(sum(efetivo(c) for c in pagos if c["tipo"] == "receber"), 2)
    sai = round(sum(efetivo(c) for c in pagos if c["tipo"] == "pagar"), 2)
    return {"saldo_inicio": antes, "entradas": ent, "saidas": sai, "saldo_fim": round(antes + ent - sai, 2)}


def retrato(contas: list[dict], cfg: dict, mes: str) -> dict:
    return {"mes": mes, "dre": dre(contas, mes), "caixa": caixa_do_mes(contas, cfg, mes), "pendencias": len(pendencias(contas, mes)),
            "em": time.time()}


def comparar(atual: dict, anterior: dict | None) -> list[dict]:
    """Linhas do fechamento contra o mês anterior: receita, despesas, resultado e caixa."""
    def linhas(r: dict) -> dict[str, float]:
        g = {x["grupo"]: x["total"] for x in r["dre"]["grupos"]}
        return {"Receita bruta": g["receita_bruta"], "Custos e despesas": round(g["impostos"] + g["custos"] + g["despesas"], 2),
                "Resultado do mês": r["dre"]["resultado"], "Saldo do caixa no fim": r["caixa"]["saldo_fim"]}

    a, b = linhas(atual), (linhas(anterior) if anterior else {})
    out = []
    for nome, v in a.items():
        ant = b.get(nome)
        out.append({"nome": nome, "atual": v, "anterior": ant, "variacao": round((v - ant) / abs(ant), 4) if ant else None})
    return out


# ---- modo ERP (só leitura, ADR 0002) --------------------------------------------------------------------

PAPEIS_ERP = {  # papel → pistas de nome de coluna (normalizadas), na ordem de preferência
    "id": ("codigo lancamento omie", "titulo id", "id", "codigo"),
    "tipo": ("tipo",),
    "vencimento": ("data vencimento", "vencimento", "dt vencimento"),
    "valor": ("valor documento", "valor", "total", "valor original"),
    "situacao": ("status titulo", "situacao", "status"),
    "pago_em": ("data pagamento", "data baixa", "data recebimento", "pago em", "data liquidacao"),
    "valor_pago": ("valor pago", "valor recebido", "pago"),
    "parceiro": ("parceiro", "cliente", "fornecedor", "contato nome", "nome cliente", "codigo cliente fornecedor", "contato id"),
    "categoria": ("categoria", "categoria nome", "codigo categoria", "categoria descricao"),
    "descricao": ("descricao", "historico", "observacao", "numero documento"),
}
OBRIGATORIOS_ERP = ("vencimento", "valor")
_QUITADA = re.compile(r"receb|pago|^pag|liquid|quit|baix")
_CANCELADA = re.compile(r"cancel|devolv|estorn")


def propor_mapa_erp(colunas: list[str]) -> dict[str, str]:
    """Papel → coluna da fonte, pelas pistas; cada coluna uma vez."""
    mapa: dict[str, str] = {}
    usadas: set[str] = set()
    for papel, pistas in PAPEIS_ERP.items():
        for pista in pistas:
            col = next((c for c in colunas if c not in usadas and _norm(c) == pista), None)
            if col:
                mapa[papel], _ = col, usadas.add(col)
                break
    return mapa


def propor_situacoes(valores: list[str]) -> dict[str, list[str]]:
    """Quais valores da coluna de situação são quitada e cancelada (o admin confirma; o resto fica em aberto)."""
    q = [v for v in valores if _QUITADA.search(_norm(v)) and "parcial" not in _norm(v)]
    c = [v for v in valores if _CANCELADA.search(_norm(v))]
    return {"quitada": q, "cancelada": c}


def contas_do_erp(linhas: list[dict], tipo_fixo: str, mapa: dict[str, str], situacoes: dict[str, list[str]],
                  categorias: list[dict] | None = None) -> tuple[list[dict], int]:
    """Linhas cruas da fonte → contas no formato dos cálculos. Devolve (contas, linhas ignoradas por dado inválido).
    Quitada sem data de baixa (o Omie não lista a data) usa o vencimento: o caixa fica aproximado no dia."""
    por_nome = {_norm(c["nome"]): c for c in categorias or []}
    quit, canc = {str(v) for v in situacoes.get("quitada", [])}, {str(v) for v in situacoes.get("cancelada", [])}
    out, ruins = [], 0
    vistos: set[str] = set()

    def col(linha: dict, papel: str) -> Any:
        c = mapa.get(papel)
        return linha.get(c) if c else None

    for i, ln in enumerate(linhas):
        try:
            tipo = tipo_fixo
            if tipo_fixo == "coluna":
                t = _norm(str(col(ln, "tipo") or ""))
                tipo = "receber" if t.startswith("receb") or t in ("r", "entrada", "credito") else "pagar" if t.startswith("pag") or t in ("p", "saida", "debito") else ""
                if not tipo:
                    raise FinanceiroInvalido("tipo desconhecido")
            ident = str(col(ln, "id") or f"linha-{i}")
            if ident in vistos:  # reenvio: fica a última versão
                out = [o for o in out if not (o["id_erp"] == ident and o["tipo"] == tipo)]
            vistos.add(ident)
            venc = data_iso(col(ln, "vencimento"), "o vencimento")
            v = valor(col(ln, "valor"))
            st = str(col(ln, "situacao") if col(ln, "situacao") is not None else "")
            pago = data_iso(col(ln, "pago_em"), "a data do pagamento", obrigatorio=False)
            situacao = "cancelada" if st in canc else "quitada" if (st in quit or (pago and not mapa.get("situacao"))) else "aberta"
            vp = None
            if situacao == "quitada":
                pago = pago or venc
                bruto = col(ln, "valor_pago")
                try:
                    vp = valor(bruto) if bruto not in (None, "") else v
                except FinanceiroInvalido:
                    vp = v
            cat_bruta = col(ln, "categoria")
            cat = por_nome.get(_norm(str(cat_bruta))) if cat_bruta not in (None, "") else None
            out.append({"id": None, "id_erp": ident, "tipo": tipo, "descricao": _texto(col(ln, "descricao"), "a descrição") or f"Título {ident}",
                        "parceiro": _texto(col(ln, "parceiro"), "o parceiro", maximo=500), "categoria": cat["nome"] if cat else (str(cat_bruta) if cat_bruta not in (None, "") else None),
                        "grupo_dre": cat["grupo_dre"] if cat else None, "vencimento": venc, "valor": v, "situacao": situacao,
                        "pago_em": pago if situacao == "quitada" else None, "valor_pago": vp, "parcela": None, "grupo": None})
        except FinanceiroInvalido:
            ruins += 1
    return out, ruins


def ler_fonte(fonte: dict, pasta: Any, limite: int = 50000) -> tuple[list[str], list[dict]]:
    """Abre a fonte do conector num sandbox só leitura e devolve colunas e linhas como texto."""
    from .conectores import Fonte, Sandbox

    sb = Sandbox(pasta, gravavel=pasta)
    try:
        view = sb.anexar(Fonte(fonte["nome"], fonte["tipo"], fonte["caminho"]))
        cur = sb.con.execute(f"SELECT * FROM {view} LIMIT {int(limite)}")
        cols = [d[0] for d in cur.description]
        linhas = [dict(zip(cols, (None if v is None else str(v) for v in r), strict=True)) for r in cur.fetchall()]
    finally:
        sb.fechar()
    return cols, linhas


# ---- importação de planilha -----------------------------------------------------------------------------

ALVOS_PLANILHA = {"tipo": "tipo (pagar ou receber)", "descricao": "descrição", "parceiro": "cliente ou fornecedor", "categoria": "categoria",
                  "vencimento": "vencimento", "valor": "valor", "pago_em": "data do pagamento", "valor_pago": "valor pago"}
_PISTAS_PLANILHA = {
    "tipo": ("tipo", "natureza"), "descricao": ("descricao", "historico", "descrição"), "parceiro": ("cliente", "fornecedor", "parceiro", "favorecido"),
    "categoria": ("categoria", "plano de contas"), "vencimento": ("vencimento", "data vencimento", "data de vencimento"),
    "valor": ("valor", "valor previsto", "valor original"), "pago_em": ("pagamento", "data pagamento", "data de pagamento", "pago em", "baixa"),
    "valor_pago": ("valor pago", "valor recebido"),
}
MAX_LINHAS_IMPORTACAO = 2000


def propor_mapa_planilha(colunas: list[str]) -> dict[str, str]:
    """Coluna da planilha → alvo; cada alvo uma vez."""
    mapa: dict[str, str] = {}
    usados: set[str] = set()
    for c in colunas:
        n = _norm(c)
        alvo = next((a for a, ps in _PISTAS_PLANILHA.items() if a not in usados and any(n == _norm(p) for p in ps)), None)
        if alvo:
            mapa[c], _ = alvo, usados.add(alvo)
    return mapa


def _tipo_planilha(v: object) -> str:
    t = _norm(str(v or ""))
    if t.startswith("receb") or t in ("r", "entrada", "receita", "credito"):
        return "receber"
    if t.startswith("pag") or t in ("p", "saida", "despesa", "debito"):
        return "pagar"
    raise FinanceiroInvalido("tipo: use pagar ou receber")


def previa_planilha(repo: FinanceiroRepo, linhas: list[dict], mapa: dict[str, str], amostra: int = 5) -> dict:
    """O que a importação faria, sem gravar: válidas, com erro e quantas cabem na cota do mês."""
    alvos = set(mapa.values())
    for o in ("tipo", "descricao", "vencimento", "valor"):
        if o not in alvos:
            raise FinanceiroInvalido(f"escolha a coluna de {ALVOS_PLANILHA[o]}")
    if len(linhas) > MAX_LINHAS_IMPORTACAO:
        raise FinanceiroInvalido(f"a planilha passa de {MAX_LINHAS_IMPORTACAO} linhas; divida em partes")
    cats = {_norm(c["nome"]): c for c in repo.categorias(todas=True)}
    fechados = repo.meses_fechados()
    validos, erros = [], []
    for i, ln in enumerate(linhas, start=2):
        d = {alvo: ln.get(col) for col, alvo in mapa.items()}
        try:
            tipo = _tipo_planilha(d.get("tipo"))
            cat = cats.get(_norm(str(d.get("categoria") or ""))) if d.get("categoria") else None
            if d.get("categoria") and not cat:
                raise FinanceiroInvalido(f"categoria desconhecida: {d['categoria']}")
            conta = repo._dados({"tipo": tipo, "descricao": d.get("descricao"), "parceiro": d.get("parceiro"),
                                 "categoria_id": cat["id"] if cat else None, "vencimento": d.get("vencimento"), "valor": d.get("valor")})
            pago = data_iso(d.get("pago_em"), "a data do pagamento", obrigatorio=False)
            vp = valor(d.get("valor_pago")) if pago and d.get("valor_pago") not in (None, "", "nan") else (conta["valor"] if pago else None)
            if mes_de(conta["vencimento"]) in fechados or (pago and mes_de(pago) in fechados):
                raise FinanceiroInvalido("cai num mês fechado")
            validos.append(conta | {"parcela": None, "pago_em": pago, "valor_pago": vp})
        except FinanceiroInvalido as e:
            erros.append({"linha": i, "erro": str(e)})
    cabem = max(0, min(len(validos), COTA_MES - repo.uso()))
    return {"linhas": len(linhas), "validos": len(validos), "cabem": cabem, "n_erros": len(erros), "erros": erros[:20],
            "amostra": validos[:amostra], "_validos": validos}


def importar_planilha(repo: FinanceiroRepo, linhas: list[dict], mapa: dict[str, str]) -> dict:
    prev = previa_planilha(repo, linhas, mapa)
    criadas = 0
    for d in prev["_validos"][:prev["cabem"]]:
        repo._inserir(d, None, "quitada" if d["pago_em"] else "aberta", d["pago_em"], d["valor_pago"])
        criadas += 1
    return {"criadas": criadas, "fora_da_cota": prev["validos"] - prev["cabem"], "n_erros": prev["n_erros"], "erros": prev["erros"]}
