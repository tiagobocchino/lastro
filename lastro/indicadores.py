"""Indicadores com metas e alertas (LST-64, plano `docs/planos/plataforma-modular.md`, fase 2).

Um indicador é uma medida de uma análise **aprovada**, com período, meta opcional e sentido (maior é melhor ou
menor é melhor). Para recalcular, o Lastro reaplica o pipeline aprovado (as mesmas regras do grill, ADR 0011) aos
dados atuais da fonte num sandbox temporário: nada de agente, nada de tocar no gold aprovado, nada escrito na fonte
(ADR 0002). Cada cálculo vira uma linha de histórico; o passado não é recalculado.

Períodos:
- `mes`: do dia 1 até o último dia com dado (sem datas no futuro), contra o mês anterior até o mesmo dia, limitado
  ao fim do mês (as regras do LST-58);
- `total`: tudo o que a análise cobre.

Alertas: abaixo da meta (ou acima, quando menor é melhor) e piora de 10% ou mais contra o período anterior.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import duckdb

from . import paineis
from .agents.construtores import etapas_pipeline, ident
from .conectores import Fonte, Sandbox
from .painel_html import ULTIMO_DIA_SQL, rotulo_mtd
from .rotulos import eh_moeda, legivel

PERIODOS = {"mes": "mês até o último dia com dado", "total": "tudo o que a análise cobre"}
SENTIDOS = {"maior": "maior é melhor", "menor": "menor é melhor"}
PIORA = 0.10  # alerta quando piora 10% ou mais contra o período anterior


class IndicadorInvalido(ValueError):
    pass


def medida_da_analise(demanda: dict, spec: dict | None) -> dict:
    """A medida do número principal: a do primeiro cartão do painel, se houver; senão a soma da medida do grill."""
    if spec:
        kpi = next((v for v in spec["visuais"] if v["tipo"] == "kpi" and not v.get("periodo")), None)
        if kpi:
            m = next(x for x in spec["medidas"] if x["id"] == kpi["medida"])
            if m["agregacao"] == "razao":
                partes = {x["id"]: x for x in spec["medidas"]}
                return {"agregacao": "razao", "nome": m["nome"], "numerador": partes[m["numerador"]], "denominador": partes[m["denominador"]]}
            return {"coluna": m["coluna"], "agregacao": m["agregacao"], "nome": m["nome"]}
    modelo = (demanda.get("resultado") or {}).get("modelo") or {}
    if not modelo.get("medida"):
        raise IndicadorInvalido("esta análise não tem medida numérica para virar indicador")
    col = ident(modelo["medida"])
    med = {"coluna": col, "agregacao": "soma", "nome": legivel(col.lower(), inicial=True)}
    return med | ({"formato": "moeda"} if eh_moeda(med) else {})


def _agg(medida: dict) -> str:
    if medida["agregacao"] == "razao":
        n, d = medida["numerador"], medida["denominador"]
        return paineis._agg_sql({"agregacao": "razao", "numerador": "n", "denominador": "d"}, {"n": n, "d": d})
    return paineis._agg_sql(medida)


def calcular(con: Any, medida: dict, periodo: str, fonte_view: str | None = None) -> dict:
    """Valor do indicador. Medida da análise: sobre a `fato` (gold recém-recalculado). Medida de modelo ou livre (LST-65):
    sobre a base própria (`base`, com a coluna `_data`), montada em cima da silver ou da fonte crua."""
    tabela, data = "fato", "data"
    if medida.get("expr"):
        base = medida["base"].replace("{fonte}", fonte_view or "")
        con.execute(f"CREATE OR REPLACE TEMP VIEW base_ind AS {base}")
        agg, tabela, data = medida["expr"], "base_ind", medida.get("data", "_data")
    else:
        agg = _agg(medida)
    if periodo == "total":
        v = con.execute(f"SELECT {agg} FROM {tabela}").fetchone()[0]
        return {"valor": None if v is None else float(v), "anterior": None, "variacao": None, "ate": None, "rotulo": "total"}
    if periodo != "mes":
        raise IndicadorInvalido(f"período desconhecido: {periodo}")
    try:
        sql_ultimo = ULTIMO_DIA_SQL if tabela == "fato" else f"SELECT max({data}) FROM base_ind WHERE {data} <= current_date"
        ultimo = con.execute(sql_ultimo).fetchone()[0]
    except Exception as e:  # sem coluna de data
        raise IndicadorInvalido("esta análise não tem data: use o período total") from e
    if not ultimo:
        return {"valor": None, "anterior": None, "variacao": None, "ate": None, "rotulo": "sem dados"}
    r = paineis.mes_ate_hoje(con, agg, ultimo.isoformat(), tabela=tabela, data=data)
    return {"valor": None if r["atual"] is None else float(r["atual"]), "anterior": None if r["anterior"] is None else float(r["anterior"]),
            "variacao": r["variacao"], "ate": r["ate"], "rotulo": rotulo_mtd(r["ate"])}


def alertas(ind: dict, calc: dict) -> list[dict]:
    """Abaixo da meta (ou acima, quando menor é melhor) e piora contra o período anterior."""
    out = []
    v, meta, maior = calc["valor"], ind.get("meta"), ind.get("sentido", "maior") == "maior"
    if v is not None and meta is not None and (v < meta if maior else v > meta):
        out.append({"tipo": "meta", "texto": f"{ind['nome']}: {'abaixo' if maior else 'acima'} da meta"})
    var = calc.get("variacao")
    if var is not None and (var <= -PIORA if maior else var >= PIORA):
        out.append({"tipo": "piora", "texto": f"{ind['nome']}: {'caiu' if maior else 'subiu'} {abs(var) * 100:.0f}% contra o mês anterior até o mesmo dia"})
    return out


def recalcular(demanda: dict, fontes: list[dict], pasta_demanda: Path, ind: dict) -> dict:
    """Reaplica o pipeline aprovado aos dados atuais das fontes e calcula o indicador. Devolve o snapshot do histórico."""
    if demanda["status"] != "aprovada":
        raise IndicadorInvalido("o indicador nasce de análise aprovada")
    r = demanda.get("resultado") or {}
    modelo, perfis = r.get("modelo"), r.get("perfis") or {}
    if not modelo or modelo.get("view") not in perfis:
        raise IndicadorInvalido("a análise não guardou o modelo aprovado; rode-a de novo")
    sb = Sandbox(pasta_demanda / "indicadores", gravavel=pasta_demanda / "indicadores")
    try:
        for f in fontes:
            sb.anexar(Fonte(f["nome"], f["tipo"], f["caminho"]))
        for _, sql in etapas_pipeline(modelo, perfis[modelo["view"]]):
            sb.executar_pipeline(sql)
        calc = calcular(sb.con, ind["medida"], ind["periodo"])
    finally:
        sb.fechar()
    return calc | {"alertas": alertas(ind, calc), "em": time.time()}


def recalcular_livre(fonte: dict, pasta: Path, ind: dict) -> dict:
    """Configuração livre (LST-65): calcula direto sobre a fonte crua, sem as regras de uma análise aprovada."""
    sb = Sandbox(pasta, gravavel=pasta)
    try:
        view = sb.anexar(Fonte(fonte["nome"], fonte["tipo"], fonte["caminho"]))
        calc = calcular(sb.con, ind["medida"], ind["periodo"], fonte_view=view)
    finally:
        sb.fechar()
    return calc | {"alertas": alertas(ind, calc), "em": time.time()}


def atualizar(plat: Any, ind: dict) -> dict:
    """Recalcula um indicador e grava o snapshot no histórico. Erro de cálculo também vira linha (com o aviso)."""
    try:
        if ind.get("origem") in ("livre", "crm", "financeiro"):  # direto sobre a fonte (livre: LST-65; prontos do CRM e do Financeiro: LST-67 e 69)
            fontes = plat.repo.fontes([ind["fonte_id"]])
            if not fontes:
                raise IndicadorInvalido("a fonte deste indicador não existe mais")
            snap = recalcular_livre(fontes[0], plat.pasta / "indicadores" / str(ind["id"]), ind)
        else:
            d = plat.repo.demanda(ind["demanda_id"])
            if not d:
                raise IndicadorInvalido("a análise deste indicador não existe mais")
            snap = recalcular(d, plat.repo.fontes(d["fontes"]), plat.pasta_demanda(d["id"]), ind)
    except (IndicadorInvalido, OSError, ValueError, duckdb.Error) as e:  # fonte sumiu, coluna mudou: vira aviso
        snap = {"valor": None, "anterior": None, "variacao": None, "ate": None, "rotulo": f"não calculou: {e}",
                "alertas": [{"tipo": "erro", "texto": f"{ind['nome']}: não calculou ({e})"}], "em": time.time()}
    plat.repo.gravar_valor_indicador(ind["id"], snap)
    return snap


def atualizar_empresa(plat: Any, fonte_id: int | None = None) -> int:
    """Depois de uma carga: recalcula os indicadores da empresa que usam a fonte carregada (ou todos)."""
    feitos = 0
    for ind in plat.repo.indicadores():
        if ind.get("origem") in ("livre", "crm", "financeiro"):
            usa = fonte_id is None or ind.get("fonte_id") == fonte_id
        else:
            d = plat.repo.demanda(ind["demanda_id"])
            usa = bool(d) and (fonte_id is None or fonte_id in (d.get("fontes") or []))
        if usa:
            atualizar(plat, ind)
            feitos += 1
    return feitos
