"""Plataforma modular (ADR 0012, card LST-61): o catálogo de módulos, os papéis e a cota grátis.

- Cada empresa tem módulos ligados; o portal só mostra o que está ligado e a API recusa o resto (403).
- Cada módulo diz o que cada papel pode fazer (`acoes`).
- Cota grátis só onde não há custo para o Lastro, conferida no servidor (`cota`). O uso é contado nas tabelas que já
  existem (análises do mês, fontes), sem tabela nova de uso.
- Sem linha em `tenant_modulos`, vale o padrão do módulo: as empresas que já usam o Lastro continuam com o que tinham.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Papéis da empresa. Os quatro primeiros já existiam; gestor, analista e operador entram com os módulos de gestão.
PAPEIS: dict[str, str] = {
    "admin": "Administrador: tudo, inclusive módulos, equipe e conexões",
    "gestor": "Gestor: vê a equipe e os números, aprova e acompanha",
    "analista": "Analista: monta análises, indicadores e painéis",
    "revisor": "Revisor de negócio: aprova ou reprova as análises",
    "demandante": "Demandante: pede análises e vê as respostas",
    "operador": "Operador: usa os módulos do dia a dia (cadastros, tarefas)",
    "leitor": "Leitor: só vê",
}
TODOS = frozenset(PAPEIS)


@dataclass(frozen=True)
class Cota:
    recurso: str
    limite: int
    periodo: str  # "mes" (zera todo mês) ou "total"
    texto: str


@dataclass(frozen=True)
class Modulo:
    id: str
    nome: str
    descricao: str
    icone: str  # nome do ícone no portal
    estado: str = "disponivel"  # "disponivel" ou "em_breve"
    padrao: bool = False  # ligado quando a empresa não escolheu
    essencial: bool = False  # sempre ligado (não dá para desligar)
    acoes: dict[str, frozenset[str]] = field(default_factory=dict)
    cotas: tuple[Cota, ...] = ()

    def pode(self, papel: str, acao: str) -> bool:
        return papel in self.acoes.get(acao, frozenset())


def _a(*papeis: str) -> frozenset[str]:
    return frozenset(papeis)


MODULOS: dict[str, Modulo] = {m.id: m for m in (
    Modulo("inicio", "Início", "A empresa num relance: números, o que precisa de atenção e os próximos passos.", "casa",
           essencial=True, padrao=True, acoes={"ver": TODOS}),
    Modulo("analises", "Análises", "Perguntas em português sobre os seus dados, com regra confirmada, auditoria e painel.",
           "lupa", padrao=True,
           acoes={"ver": TODOS, "criar": _a("admin", "gestor", "analista", "demandante"), "revisar": _a("admin", "revisor"),
                  "painel": _a("admin", "gestor", "analista", "demandante")},
           cotas=(Cota("analises_mes", 30, "mes", "análises por mês"),)),
    Modulo("conectores", "Conectores", "Seus sistemas e planilhas ligados ao Lastro, sempre só em leitura.", "tomada",
           padrao=True, acoes={"ver": _a("admin", "gestor", "analista"), "gerenciar": _a("admin")},
           cotas=(Cota("fontes", 10, "total", "fontes conectadas"),)),
    Modulo("bi", "BI", "Power BI, Data Studio e Postgres ligados aos seus números, com conferência.", "grafico",
           padrao=True, acoes={"ver": _a("admin", "analista"), "gerenciar": _a("admin")}),
    Modulo("indicadores", "Indicadores", "Indicadores com metas e alertas, recalculados a cada carga.", "alvo",
           padrao=True, acoes={"ver": TODOS, "gerenciar": _a("admin", "gestor", "analista")},
           cotas=(Cota("indicadores", 10, "total", "indicadores ativos"),)),
    Modulo("crm", "CRM e vendas", "Clientes, contatos, funil em kanban, oportunidades e atividades.", "funil",
           acoes={"ver": _a("admin", "gestor", "operador"), "gerenciar": _a("admin", "gestor", "operador"), "configurar": _a("admin", "gestor")},
           cotas=(Cota("crm_clientes", 200, "total", "clientes no CRM"), Cota("crm_oportunidades", 100, "total", "oportunidades abertas"))),
    Modulo("tarefas", "Tarefas", "Ações com responsável e prazo, criadas à mão ou a partir de um alerta.", "check",
           acoes={"ver": TODOS, "gerenciar": _a("admin", "gestor", "operador", "analista"), "equipe": _a("admin", "gestor")},
           cotas=(Cota("tarefas_abertas", 300, "total", "tarefas abertas"),)),
    Modulo("financeiro", "Financeiro", "Contas a pagar e a receber, fluxo de caixa, DRE e fechamento do mês.", "cifrao",
           acoes={"ver": _a("admin", "gestor"), "gerenciar": _a("admin", "gestor"), "configurar": _a("admin")},
           cotas=(Cota("fin_lancamentos_mes", 300, "mes", "lançamentos registrados no mês"),)),
    Modulo("configuracoes", "Configurações", "Módulos e cota, equipe e papéis, conexões e chaves.", "engrenagem",
           essencial=True, padrao=True, acoes={"ver": _a("admin"), "gerenciar": _a("admin")}),
)}


# Os planos de contrato de hoje (lastro/politica.py) como combinações de módulos (ADR 0012). Quem já usa o Lastro fica
# com o padrão do catálogo, que inclui tudo o que existia antes (análises, conectores e BI).
PLANOS_MODULOS: dict[str, frozenset[str]] = {
    "consulta": frozenset({"inicio", "analises", "conectores", "configuracoes"}),
    "pipeline": frozenset({"inicio", "analises", "conectores", "bi", "configuracoes"}),
    "operacao": frozenset({"inicio", "analises", "conectores", "bi", "configuracoes"}),  # + cargas agendadas
}


class ModuloDesligado(PermissionError):
    pass


class CotaEsgotada(PermissionError):
    pass


def ligados(escolhas: dict[str, bool]) -> dict[str, bool]:
    """Escolhas da empresa (tabela tenant_modulos) + padrão do catálogo. Essencial está sempre ligado; o que ainda
    está "em breve" nunca liga, mesmo que alguém grave a escolha."""
    out = {}
    for m in MODULOS.values():
        if m.essencial:
            out[m.id] = True
        elif m.estado != "disponivel":
            out[m.id] = False
        else:
            out[m.id] = escolhas.get(m.id, m.padrao)
    return out


def exigir(escolhas: dict[str, bool], papel: str, modulo: str, acao: str) -> None:
    m = MODULOS[modulo]
    if not ligados(escolhas)[modulo]:
        raise ModuloDesligado(f"o módulo {m.nome} não está ligado nesta empresa")
    if not m.pode(papel, acao):
        raise PermissionError(f"o papel '{papel}' não pode '{acao}' no módulo {m.nome}")


def permissoes(escolhas: dict[str, bool], papel: str) -> dict[str, list[str]]:
    """Para o portal montar o menu: módulo ligado → ações que este papel pode fazer (sem ações, o módulo some)."""
    lig = ligados(escolhas)
    out = {}
    for m in MODULOS.values():
        acoes = sorted(a for a, ps in m.acoes.items() if papel in ps)
        if lig[m.id] and acoes:
            out[m.id] = acoes
    return out


def menu(escolhas: dict[str, bool], papel: str) -> list[dict]:
    """Itens do menu do portal, na ordem do catálogo: só módulos ligados em que o papel pode fazer algo."""
    perm = permissoes(escolhas, papel)
    return [{"id": m.id, "nome": m.nome, "icone": m.icone, "descricao": m.descricao, "acoes": perm[m.id]}
            for m in MODULOS.values() if m.id in perm]


def conferir_cota(modulo: str, recurso: str, usado: int, a_mais: int = 1) -> None:
    cota = next((c for c in MODULOS[modulo].cotas if c.recurso == recurso), None)
    if cota and usado + a_mais > cota.limite:
        raise CotaEsgotada(f"a cota grátis de {cota.texto} ({cota.limite}) acabou; fale com o Lastro para ampliar")


def catalogo(escolhas: dict[str, bool], uso: dict[str, int]) -> list[dict]:
    lig = ligados(escolhas)
    return [{"id": m.id, "nome": m.nome, "descricao": m.descricao, "icone": m.icone, "estado": m.estado,
             "essencial": m.essencial, "ligado": lig[m.id],
             "cotas": [{"recurso": c.recurso, "texto": c.texto, "limite": c.limite, "periodo": c.periodo,
                        "usado": uso.get(c.recurso, 0)} for c in m.cotas]}
            for m in MODULOS.values()]
