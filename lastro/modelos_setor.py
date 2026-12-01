"""Modelos prontos do setor comércio e serviços (LST-65, ADR 0012 item 6, grill de 01/12).

Um modelo sugere, o cliente confirma (ADR 0011):
1. `propor(colunas)` olha as colunas de uma fonte e diz quais modelos cabem, com a coluna sugerida para cada papel
   (valor, data, status, cliente...) e os indicadores que sairão dela;
2. `usar` abre uma análise com a pergunta do modelo e as sugestões gravadas em `respostas["modelo:*"]`; o grill
   pergunta as regras que só o cliente sabe (qual status é venda fechada, qual tipo é a receber);
3. ao aprovar a análise, `criar_indicadores` cria os indicadores do modelo com as respostas do grill.

Os indicadores calculam sobre a `silver` da análise (a fonte com as regras aprovadas: filtro, chave, grafias), porque
precisam de colunas que a fato não guarda (status, cliente, vencimento). As definições são as do grill de 01/12:
- faturamento = soma do valor das vendas fechadas, no mês da data da venda;
- ticket médio = faturamento ÷ nº de vendas fechadas;
- novos clientes = clientes com a 1ª venda fechada no período;
- conversão = vendido ÷ orçado (valor) e fechadas ÷ orçadas (quantidade), como no LST-58;
- inadimplência = valor a receber vencido e não pago ÷ valor a receber vencido;
- contas a pagar da semana = valor a pagar em aberto com vencimento de hoje até hoje + 6 dias.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .agents.construtores import ident, q

SETOR = "Comércio e serviços"


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class Papel:
    id: str
    texto: str
    tipo: str  # numero, data ou texto
    nomes: tuple[str, ...]  # padrões do nome da coluna, do mais forte para o mais fraco
    obrigatorio: bool = True


@dataclass(frozen=True)
class IndicadorModelo:
    id: str
    nome: str
    expr: str  # agregação sobre a base normalizada do modelo (colunas _valor, _fechado, _data...)
    periodo: str
    sentido: str
    formato: str = "numero"  # numero, moeda ou pct
    precisa: tuple[str, ...] = ()  # papéis opcionais sem os quais o indicador não sai
    explica: str = ""
    data: str = "_data"  # coluna de data do período: _data (venda) ou _data_orc (orçamento, a coorte da conversão)


@dataclass(frozen=True)
class Modelo:
    id: str
    nome: str
    descricao: str
    pergunta: str
    papeis: tuple[Papel, ...]
    indicadores: tuple[IndicadorModelo, ...]
    regras: tuple[str, ...] = field(default=())  # papéis de texto cujo valor o cliente escolhe no grill


FECHADA = r"fechad|aprovad|ganh|vendid|conclu|faturad|pago|efetivad"
MODELOS: dict[str, Modelo] = {m.id: m for m in (
    Modelo(
        "vendas", "Vendas", "Faturamento, ticket médio, novos clientes e conversão a partir das vendas ou orçamentos.",
        "Quanto vendemos, com que ticket médio, para quantos clientes novos e com que conversão?",
        papeis=(
            Papel("valor", "valor da venda", "numero", (r"vendid", r"fatur", r"valor_?venda", r"valor_?total", r"valores?_produtos", r"^total", r"valor")),
            Papel("orcado", "valor orçado", "numero", (r"or[cç]ad", r"or[cç]amento", r"proposta"), obrigatorio=False),
            Papel("data", "data do orçamento ou do pedido", "data", (r"or[cç]amento", r"pedido", r"venda", r"emiss", r"cria", r"data")),
            Papel("fechamento", "data do fechamento", "data", (r"fechament", r"aprova", r"ganh", r"conclu", r"faturament"), obrigatorio=False),
            Papel("status", "situação da venda", "texto", (r"status", r"situa", r"etapa", r"fase")),
            Papel("cliente", "cliente", "texto", (r"cliente_?nome", r"^cliente$", r"^cliente", r"cliente", r"comprador", r"razao_social"), obrigatorio=False),
        ),
        indicadores=(
            IndicadorModelo("faturamento", "Faturamento", "sum(_valor) FILTER (WHERE _fechado)", "mes", "maior", "moeda",
                            explica="soma do valor das vendas fechadas"),
            IndicadorModelo("ticket_medio", "Ticket médio", "sum(_valor) FILTER (WHERE _fechado) / NULLIF(count(*) FILTER (WHERE _fechado), 0)",
                            "mes", "maior", "moeda", explica="faturamento ÷ nº de vendas fechadas"),
            IndicadorModelo("novos_clientes", "Novos clientes", "count(DISTINCT _cliente) FILTER (WHERE _fechado AND _data = _primeira)",
                            "mes", "maior", precisa=("cliente",), explica="clientes com a 1ª venda fechada no período"),
            IndicadorModelo("conversao_valor", "Conversão (valor)",
                            "CAST(sum(_valor) FILTER (WHERE _fechado) AS DOUBLE) / NULLIF(CAST(sum(_orcado) AS DOUBLE), 0)",
                            "mes", "maior", "pct", explica="vendido ÷ orçado, no mês do orçamento", data="_data_orc"),
            IndicadorModelo("conversao_qtd", "Conversão (quantidade)",
                            "CAST(count(*) FILTER (WHERE _fechado) AS DOUBLE) / NULLIF(count(*), 0)",
                            "mes", "maior", "pct", explica="vendas fechadas ÷ orçamentos, no mês do orçamento", data="_data_orc"),
        ),
        regras=("status",),
    ),
    Modelo(
        "titulos", "Contas a receber e a pagar", "Inadimplência e contas a pagar da semana a partir dos títulos do financeiro.",
        "Quanto está vencido sem pagar e quanto vamos pagar nesta semana?",
        papeis=(
            Papel("valor", "valor do título", "numero", (r"valor", r"total", r"saldo")),
            Papel("vencimento", "vencimento", "data", (r"venc",)),
            Papel("pagamento", "data do pagamento", "data", (r"pagamento", r"pago", r"baixa", r"liquida", r"quita")),
            Papel("tipo", "tipo (receber ou pagar)", "texto", (r"^tipo", r"natureza", r"receber_pagar", r"operacao"), obrigatorio=False),
        ),
        indicadores=(
            IndicadorModelo("inadimplencia", "Inadimplência",
                            "CAST(sum(_valor) FILTER (WHERE _receber AND _venc < current_date AND _pag IS NULL) AS DOUBLE) "
                            "/ NULLIF(CAST(sum(_valor) FILTER (WHERE _receber AND _venc < current_date) AS DOUBLE), 0)",
                            "total", "menor", "pct", explica="a receber vencido e não pago ÷ a receber vencido"),
            IndicadorModelo("contas_pagar_semana", "Contas a pagar da semana",
                            "sum(_valor) FILTER (WHERE _pagar AND _pag IS NULL AND _venc >= current_date AND _venc < current_date + 7)",
                            "total", "menor", "moeda", explica="a pagar em aberto com vencimento de hoje até 6 dias à frente"),
        ),
        regras=("tipo",),
    ),
)}


# ---- Proposta: quais modelos cabem numa fonte -----------------------------------------------------------

def _achar(papel: Papel, colunas: list[dict], usadas: set[str]) -> str | None:
    livres = [c for c in colunas if c["papel"] == papel.tipo and c["nome"] not in usadas]
    for padrao in papel.nomes:
        for c in livres:
            if re.search(padrao, _sem_acento(c["nome"])):
                return c["nome"]
    return None


def mapear(modelo: Modelo, colunas: list[dict]) -> dict[str, str]:
    """Coluna sugerida para cada papel, pelo nome e pelo tipo. Os obrigatórios vêm primeiro (valor antes de orçado)."""
    mapa: dict[str, str] = {}
    for p in sorted(modelo.papeis, key=lambda p: not p.obrigatorio):
        col = _achar(p, colunas, set(mapa.values()))
        if col:
            mapa[p.id] = col
    return mapa


def sugerir_valor(padrao: str, valores: list[str]) -> str:
    return next((v for v in valores if re.search(padrao, _sem_acento(v))), valores[0] if valores else "")


def propor(colunas: list[dict]) -> list[dict]:
    """Os modelos que cabem nesta fonte (todos os papéis obrigatórios achados), com o que falta para os opcionais."""
    out = []
    for m in MODELOS.values():
        mapa = mapear(m, colunas)
        faltam = [p.texto for p in m.papeis if p.obrigatorio and p.id not in mapa]
        if faltam:
            continue
        inds = [i for i in m.indicadores if all(x in mapa for x in i.precisa)]
        sem = [p.texto for p in m.papeis if not p.obrigatorio and p.id not in mapa]
        out.append({"id": m.id, "setor": SETOR, "nome": m.nome, "descricao": m.descricao, "pergunta": m.pergunta,
                    "colunas": {p.texto: mapa[p.id] for p in m.papeis if p.id in mapa}, "sem": sem,
                    "indicadores": [{"nome": i.nome, "explica": i.explica} for i in inds]})
    return out


def colunas_da_fonte(con: Any, view: str) -> list[dict]:
    """Perfil leve (nome, papel e valores das colunas de poucas categorias) para propor modelos sem abrir análise."""
    from .agents.explorador import DATAS, NUMERICOS, _eh_data_por_nome

    out = []
    for nome, tipo, *_ in con.execute(f"DESCRIBE {view}").fetchall():
        t = tipo.upper()
        papel = "numero" if t.startswith(NUMERICOS) else "texto"
        if t.startswith(DATAS) or (_eh_data_por_nome(nome) and t.startswith(("VARCHAR", "DATE", "TIMESTAMP"))):
            papel = "data"
        c = {"nome": nome, "papel": papel}
        if papel == "texto":
            vals = [r[0] for r in con.execute(f"SELECT DISTINCT CAST({q(nome)} AS VARCHAR) FROM {view} WHERE {q(nome)} IS NOT NULL LIMIT 31").fetchall()]
            if len(vals) <= 30:
                c["valores"] = sorted(vals)
        out.append(c)
    return out


# ---- Grill: as regras que só o cliente sabe --------------------------------------------------------------

def sementes(modelo_id: str, colunas: list[dict]) -> dict[str, str]:
    """O que vai em `respostas` ao abrir a análise pelo modelo: qual modelo e as colunas sugeridas."""
    m = MODELOS[modelo_id]
    return {"modelo:id": m.id, "modelo:mapa": json.dumps(mapear(m, colunas), ensure_ascii=False)}


def perguntas_grill(respostas: dict[str, str], perfis: dict[str, dict]) -> list[dict]:
    m = MODELOS.get(respostas.get("modelo:id", ""))
    if not m:
        return []
    mapa = json.loads(respostas.get("modelo:mapa") or "{}")
    perfil = next(iter(perfis.values()))
    cols = {c["nome"]: c for c in perfil["colunas"]}
    out = []
    if m.id == "vendas" and mapa.get("status") in cols:
        st = mapa["status"]
        vals = cols[st].get("valores") or []
        out.append({"id": "modelo:fechado", "fonte": "modelo", "persistir": False, "opcoes": vals,
                    "sugestao": sugerir_valor(FECHADA, vals),
                    "pergunta": f"Modelo {m.nome}: qual valor de '{st}' quer dizer venda fechada? Só essas entram no faturamento, "
                                "no ticket médio e na conversão."})
    if m.id == "titulos":
        if mapa.get("tipo") in cols:
            tp = mapa["tipo"]
            vals = cols[tp].get("valores") or []
            out.append({"id": "modelo:receber", "fonte": "modelo", "persistir": False, "opcoes": vals, "sugestao": sugerir_valor(r"receb|entrada|credito|cliente", vals),
                        "pergunta": f"Modelo {m.nome}: qual valor de '{tp}' é conta a receber? Entra na inadimplência."})
            out.append({"id": "modelo:pagar", "fonte": "modelo", "persistir": False, "opcoes": vals, "sugestao": sugerir_valor(r"pag|saida|debito|fornec", vals),
                        "pergunta": f"Modelo {m.nome}: qual valor de '{tp}' é conta a pagar? Entra nas contas a pagar da semana."})
        else:
            out.append({"id": "modelo:titulos", "fonte": "modelo", "persistir": False, "opcoes": ["receber", "pagar"], "sugestao": "receber",
                        "pergunta": f"Modelo {m.nome}: os títulos desta fonte são a receber ou a pagar?"})
    return out


def sugestoes_do_mapa(respostas: dict[str, str], fonte: str) -> dict[str, str]:
    """Sugestões das perguntas que o grill já faz (medida e data) trocadas pelas colunas do modelo."""
    m = MODELOS.get(respostas.get("modelo:id", ""))
    if not m:
        return {}
    mapa = json.loads(respostas.get("modelo:mapa") or "{}")
    data = mapa.get("data") or mapa.get("vencimento")
    # O modelo precisa da fonte inteira (vendas fechadas e em aberto, a receber e a pagar): o recorte sugerido é nenhum,
    # mesmo que a pergunta do modelo cite um valor ("pagar" na pergunta não é filtro). O cliente ainda pode recortar.
    return {k: v for k, v in {f"{fonte}:medida": mapa.get("valor"), f"{fonte}:data": data, f"{fonte}:filtro": "nenhum"}.items() if v}


# ---- Indicadores do modelo -------------------------------------------------------------------------------

def _lit(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def base_sql(m: Modelo, mapa: dict[str, str], respostas: dict[str, str]) -> str:
    """A base normalizada do modelo sobre a silver da análise. Colunas pelo nome da silver (ident), valores escapados."""
    c = {k: q(ident(v)) for k, v in mapa.items()}
    if m.id == "vendas":
        cliente = f"trim(CAST({c['cliente']} AS VARCHAR))" if "cliente" in c else "NULL"
        fechado = f"(CAST({c['status']} AS VARCHAR) = {_lit(respostas.get('modelo:fechado', ''))})"
        venda = f"coalesce(CAST({c['fechamento']} AS DATE), CAST({c['data']} AS DATE))" if "fechamento" in c else f"CAST({c['data']} AS DATE)"
        dentro = (f"SELECT *, {venda} AS _data, CAST({c['data']} AS DATE) AS _data_orc, {c['valor']} AS _valor, {c.get('orcado', c['valor'])} AS _orcado, "
                  f"coalesce({fechado}, false) AS _fechado, {cliente} AS _cliente FROM silver")
        return f"SELECT *, min(_data) FILTER (WHERE _fechado) OVER (PARTITION BY _cliente) AS _primeira FROM ({dentro}) AS b"
    if "tipo" in c:
        receber = f"coalesce(CAST({c['tipo']} AS VARCHAR) = {_lit(respostas.get('modelo:receber', ''))}, false)"
        pagar = f"coalesce(CAST({c['tipo']} AS VARCHAR) = {_lit(respostas.get('modelo:pagar', ''))}, false)"
    else:
        so = respostas.get("modelo:titulos", "receber")
        receber, pagar = ("true", "false") if so == "receber" else ("false", "true")
    return (f"SELECT *, CAST({c['vencimento']} AS DATE) AS _data, CAST({c['vencimento']} AS DATE) AS _venc, "
            f"CAST({c['pagamento']} AS DATE) AS _pag, {c['valor']} AS _valor, {receber} AS _receber, {pagar} AS _pagar FROM silver")


def medidas(demanda: dict) -> list[tuple[IndicadorModelo, dict]]:
    """Os indicadores do modelo desta análise, prontos para gravar (com as respostas do grill)."""
    resp = demanda.get("respostas") or {}
    m = MODELOS.get(resp.get("modelo:id", ""))
    if not m:
        return []
    mapa = json.loads(resp.get("modelo:mapa") or "{}")
    fonte = next(iter(((demanda.get("resultado") or {}).get("perfis") or {}).values()), {}).get("fonte", "")
    for papel, chave in (("valor", "medida"), ("data", "data"), ("vencimento", "data")):  # o grill pode ter trocado a coluna
        if papel in mapa and resp.get(f"{fonte}:{chave}"):
            mapa[papel] = resp[f"{fonte}:{chave}"]
    base = base_sql(m, mapa, resp)
    return [(i, {"tipo": "modelo", "modelo": m.id, "indicador": i.id, "nome": i.nome, "base": base, "expr": i.expr, "formato": i.formato,
                 "data": i.data})
            for i in m.indicadores if all(x in mapa for x in i.precisa)]


def criar_indicadores(plat: Any, demanda: dict, autor: str) -> list[int]:
    """Ao aprovar uma análise aberta por modelo: cria os indicadores do modelo (até a cota) e calcula cada um."""
    from . import indicadores, modulos

    if not modulos.ligados(plat.repo.modulos()).get("indicadores"):
        return []
    feitos = []
    for ind, medida in medidas(demanda):
        try:
            modulos.conferir_cota("indicadores", "indicadores", plat.repo.uso_cota().get("indicadores", 0))
        except modulos.CotaEsgotada as e:
            plat.repo.registrar(autor, "cota_indicadores", {"modelo": medida["modelo"], "faltou": ind.nome, "motivo": str(e)}, demanda["id"])
            break
        iid = plat.repo.criar_indicador(ind.nome, demanda["id"], medida, ind.periodo, None, ind.sentido, autor, origem="modelo")
        indicadores.atualizar(plat, plat.repo.indicador(iid))
        feitos.append(iid)
    if feitos:
        plat.repo.registrar(autor, "criou_indicadores_do_modelo", {"modelo": (demanda.get("respostas") or {}).get("modelo:id"), "indicadores": feitos}, demanda["id"])
    return feitos


def colunas_de(fonte: dict, pasta: Any) -> list[dict]:
    """Perfil leve de uma fonte cadastrada (abre a fonte num sandbox temporário, só leitura, ADR 0002)."""
    from .conectores import Fonte, Sandbox

    sb = Sandbox(pasta, gravavel=pasta)
    try:
        view = sb.anexar(Fonte(fonte["nome"], fonte["tipo"], fonte["caminho"]))
        return colunas_da_fonte(sb.con, view)
    finally:
        sb.fechar()


# ---- Configuração livre (só admin, com aviso de risco) ----------------------------------------------------

AVISO_LIVRE = ("Você vai montar este indicador sozinho, direto sobre a fonte, sem as regras confirmadas no grill e sem a revisão de "
               "uma análise. Fica por sua conta e risco: uma coluna ou um filtro errado mostra um número errado para a equipe e pode "
               "comprometer integrações que usam este indicador (alertas, e-mails, BI). O seu aceite fica registrado no rastro.")
AGREGACOES_LIVRES = {"soma": "sum({c})", "contagem": "count({c})", "media": "avg({c})", "maximo": "max({c})", "minimo": "min({c})"}


def medida_livre(colunas: list[dict], coluna: str, agregacao: str, data: str | None, filtro_coluna: str | None, filtro_valor: str | None,
                 periodo: str, nome: str) -> dict:
    """A medida de um indicador livre. Tudo que vem do formulário é conferido contra as colunas da fonte e escapado."""
    por_nome = {c["nome"]: c for c in colunas}
    if agregacao not in AGREGACOES_LIVRES:
        raise ValueError(f"agregação desconhecida: {agregacao}")
    if coluna not in por_nome:
        raise ValueError(f"a fonte não tem a coluna '{coluna}'")
    if agregacao != "contagem" and por_nome[coluna]["papel"] != "numero":
        raise ValueError(f"'{coluna}' não é numérica: use contagem")
    if data and (data not in por_nome or por_nome[data]["papel"] != "data"):
        raise ValueError(f"'{data}' não é uma coluna de data da fonte")
    if periodo == "mes" and not data:
        raise ValueError("o período do mês precisa de uma coluna de data")
    onde = ""
    if filtro_coluna:
        if filtro_coluna not in por_nome:
            raise ValueError(f"a fonte não tem a coluna '{filtro_coluna}'")
        onde = f" WHERE CAST({q(filtro_coluna)} AS VARCHAR) = {_lit(filtro_valor or '')}"
    dt = f", CAST({q(data)} AS DATE) AS _data" if data else ""
    return {"tipo": "livre", "nome": nome, "base": f"SELECT *{dt} FROM {{fonte}}{onde}", "expr": AGREGACOES_LIVRES[agregacao].format(c=q(coluna)),
            "formato": "numero", "config": {"coluna": coluna, "agregacao": agregacao, "data": data, "filtro_coluna": filtro_coluna,
                                             "filtro_valor": filtro_valor}}
