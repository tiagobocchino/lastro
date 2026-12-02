"""O CRM como fonte (card LST-67): instantâneo para Análises e os 4 indicadores prontos do grill de 02/12.

A cada mudança no CRM, o Lastro grava duas tabelas planas da empresa inteira (`crm_oportunidades` e `crm_clientes`,
em Parquet na pasta da empresa) e as cadastra como fontes. Elas não gastam a cota de fontes (`FONTES_CRM`). Os
indicadores prontos (origem `crm`) calculam direto sobre o instantâneo, como a configuração livre do LST-65, mas com
SQL do Lastro, não do usuário; por isso o gestor também ativa.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

COLUNAS = {
    "crm_oportunidades": {"oportunidade_id": "Int64", "titulo": "string", "cliente": "string", "cliente_id": "Int64", "valor": "float64",
                          "etapa": "string", "status": "string", "responsavel": "string", "previsao": "string", "criada_em": "string",
                          "fechada_em": "string", "motivo_perda": "string"},
    "crm_clientes": {"cliente_id": "Int64", "nome": "string", "responsavel": "string", "criado_em": "string", "oportunidades_abertas": "Int64"},
}


@dataclass(frozen=True)
class Pronto:
    chave: str
    nome: str
    fonte: str
    base: str
    expr: str
    periodo: str
    formato: str
    descricao: str


PRONTOS = (
    Pronto("ganho_mes", "Valor ganho no mês", "crm_oportunidades",
           "SELECT *, TRY_CAST(fechada_em AS DATE) AS _data FROM {fonte} WHERE status = 'ganha'", "coalesce(sum(valor), 0)", "mes", "moeda",
           "Soma das oportunidades ganhas, pela data em que foram ganhas, contra o mês anterior até o mesmo dia."),
    Pronto("aberto_funil", "Valor em aberto no funil", "crm_oportunidades",
           "SELECT * FROM {fonte} WHERE status = 'aberta'", "coalesce(sum(valor), 0)", "total", "moeda",
           "Soma das oportunidades ainda abertas, em qualquer etapa."),
    Pronto("conversao", "Taxa de conversão", "crm_oportunidades",
           "SELECT *, TRY_CAST(fechada_em AS DATE) AS _data FROM {fonte} WHERE status IN ('ganha', 'perdida')",
           "sum(CASE WHEN status = 'ganha' THEN 1 ELSE 0 END)::DOUBLE / nullif(count(*), 0)", "mes", "pct",
           "Ganhas ÷ fechadas (ganhas e perdidas) no mês, pela data de fechamento."),
    Pronto("novos_clientes", "Novos clientes no mês", "crm_clientes",
           "SELECT *, TRY_CAST(criado_em AS DATE) AS _data FROM {fonte}", "count(*)", "mes", "numero",
           "Clientes cadastrados no CRM no mês, contra o mês anterior até o mesmo dia."),
)
POR_CHAVE = {p.chave: p for p in PRONTOS}


def _plataforma(banco: Any, cfg: Any, tenant: str) -> Any:
    from .servico import Plataforma

    return Plataforma(cfg, banco.repo(tenant, "sistema@lastro", "admin"))


def gravar(banco: Any, cfg: Any, tenant: str) -> dict[str, int]:
    """Grava o instantâneo e garante as duas fontes. Devolve nome da tabela → id da fonte."""
    import pandas as pd

    tabelas = banco.crm(tenant, "sistema@lastro", "admin").exportar()
    plat = _plataforma(banco, cfg, tenant)
    pasta = Path(plat.pasta) / "crm" / "fonte"
    pasta.mkdir(parents=True, exist_ok=True)
    existentes = {f["nome"]: f for f in plat.repo.fontes()}
    ids = {}
    for nome, linhas in tabelas.items():
        df = pd.DataFrame(linhas)
        for col, tipo in COLUNAS[nome].items():
            df[col] = df.get(col)
            df[col] = df[col].astype(tipo)
        extras = [c for c in df.columns if c not in COLUNAS[nome]]  # campos personalizados: texto, o usuário decide
        for c in extras:
            df[c] = df[c].astype("string")
        arq = pasta / f"{nome}.parquet"
        tmp = arq.with_suffix(".tmp")
        df[list(COLUNAS[nome]) + extras].to_parquet(tmp, index=False)
        tmp.replace(arq)
        f = existentes.get(nome)
        ids[nome] = f["id"] if f and f["caminho"] == str(arq) else plat.repo.adicionar_fonte(nome, "arquivo", str(arq))
    return ids


def publicar(banco: Any, cfg: Any, tenant: str) -> None:
    """Depois de uma mudança no CRM: instantâneo novo e recálculo dos indicadores que usam o CRM."""
    from . import indicadores

    ids = gravar(banco, cfg, tenant)
    plat = _plataforma(banco, cfg, tenant)
    for ind in plat.repo.indicadores():
        if ind.get("origem") == "crm" and ind.get("fonte_id") in ids.values():
            indicadores.atualizar(plat, ind)


def prontos(repo: Any) -> list[dict]:
    """Os 4 indicadores prontos e se já estão ativos na empresa."""
    ativos = {(i.get("medida") or {}).get("pronto") for i in repo.indicadores() if i.get("origem") == "crm"}
    return [{"chave": p.chave, "nome": p.nome, "descricao": p.descricao, "periodo": p.periodo, "ativo": p.chave in ativos} for p in PRONTOS]


def ativar(banco: Any, cfg: Any, tenant: str, repo: Any, chave: str, autor: str) -> int:
    """Cria o indicador pronto (o `repo` é o de quem pediu: a RLS e o rastro são dele) e calcula o primeiro valor."""
    from . import indicadores, modulos

    p = POR_CHAVE.get(chave)
    if not p:
        raise ValueError("indicador pronto desconhecido")
    if any((i.get("medida") or {}).get("pronto") == chave for i in repo.indicadores() if i.get("origem") == "crm"):
        raise ValueError("este indicador já está ativo")
    modulos.conferir_cota("indicadores", "indicadores", repo.uso_cota().get("indicadores", 0))
    ids = gravar(banco, cfg, tenant)
    medida = {"tipo": "crm", "pronto": p.chave, "nome": p.nome, "base": p.base, "expr": p.expr, "formato": p.formato}
    iid = repo.criar_indicador(p.nome, None, medida, p.periodo, None, "maior", autor, origem="crm", fonte_id=ids[p.fonte])
    from .servico import Plataforma

    indicadores.atualizar(Plataforma(cfg, repo), repo.indicador(iid))
    return iid
