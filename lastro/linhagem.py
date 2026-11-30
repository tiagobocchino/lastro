"""Linhagem automática por painel (LST-50): de onde vem cada número do painel, sem trabalho manual.

- `mermaid`: fonte → bronze → silver (com as regras respondidas no grill) → fato e dimensões → tabela pronta → visual.
- `notebook`: um caderno de conferência que recalcula cada visual com pandas direto do gold e compara com o valor que o
  painel mostra. É o que o Tiago fazia à mão por relatório (plano `docs/planos/bi-sem-atrito.md`, brinde).

Só descreve o que a demanda já tem (modelo, respostas do grill e especificação do painel): nenhuma regra é deduzida.
"""

from __future__ import annotations

import re
from typing import Any

from .paineis import AGREGACOES, TEMPO

PANDAS = {"soma": "sum", "media": "mean", "contagem": "count", "distintos": "nunique", "minimo": "min", "maximo": "max"}
REGRAS = {"medida": "valor somado", "data": "período pela data", "chave": "sem repetir por", "filtro": "recorte"}
TIPO_VISUAL = {"kpi": "número", "barras": "barras", "linha": "linha", "tabela": "tabela"}


def _rot(texto: Any) -> str:
    """Texto seguro dentro de um rótulo Mermaid entre aspas."""
    t = re.sub(r"\s+", " ", str(texto)).strip().replace('"', "'")
    return t.replace("<", "‹").replace(">", "›")[:120]


def _no(nome: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", nome)


def regras(demanda: dict) -> list[tuple[str, str]]:
    """Regras do grill que mudam o dado (fonte:tipo → valor), legíveis. O revisor e o que ficou vazio ficam de fora."""
    out = []
    for chave, valor in (demanda.get("respostas") or {}).items():
        if chave.startswith("geral:") or valor in (None, "", []):
            continue
        tipo = chave.split(":", 1)[-1]
        out.append((REGRAS.get(tipo, tipo.replace("_", " ")), str(valor)))
    return out


def _br(v: Any) -> str:
    """Número no formato brasileiro (1.234.567,89), como no painel."""
    if v is None:
        return "—"
    return f"{float(v):,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")


def formula(m: dict) -> str:
    return f"{AGREGACOES[m['agregacao']][2].lower()}({m['coluna']})"


def mermaid(demanda: dict, spec: dict, tabela_painel: str | None = None) -> str:
    modelo = (demanda.get("resultado") or {}).get("modelo") or {}
    med = {m["id"]: m for m in spec["medidas"]}
    eixos = sorted({v["eixo"] for v in spec["visuais"] if v.get("eixo") and v["eixo"] not in TEMPO})
    usa_tempo = any(v.get("eixo") in TEMPO for v in spec["visuais"])
    linhas = ["flowchart LR",
              f'  fonte["fonte: {_rot(modelo.get("fonte", "fonte da demanda"))}"] --> bronze["bronze: cópia fiel"]']
    rs = regras(demanda)
    rotulo_silver = "silver: " + ("<br>".join(f"{_rot(k)}: {_rot(v)}" for k, v in rs) if rs else "limpeza sem regra do cliente")
    linhas += [f'  bronze --> silver["{rotulo_silver}"]', '  silver --> fato["fato"]']
    for e in eixos:
        linhas.append(f'  silver --> dim_{_no(e)}["dim_{_rot(e)}"]')
    if usa_tempo:
        linhas.append('  silver --> dim_data["dim_data"]')
    alvo = "fato"
    if tabela_painel:
        linhas.append(f'  fato --> pronta["tabela pronta: {_rot(tabela_painel)}"]')
        for e in eixos:
            linhas.append(f"  dim_{_no(e)} --> pronta")
        if usa_tempo:
            linhas.append("  dim_data --> pronta")
        alvo = "pronta"
    for v in spec["visuais"]:
        m = med[v["medida"]]
        por = f" por {v['eixo']}" if v.get("eixo") else ""
        rotulo = f'{v["id"]} · {TIPO_VISUAL.get(v["tipo"], v["tipo"])}: {formula(m)}{por}'
        linhas.append(f'  {alvo} --> {_no(v["id"])}(["{_rot(rotulo)}"])')
        if not tabela_painel and v.get("eixo"):
            origem = "dim_data" if v["eixo"] in TEMPO else f"dim_{_no(v['eixo'])}"
            linhas.append(f"  {origem} --> {_no(v['id'])}")
    return "\n".join(linhas) + "\n"


def markdown(demanda: dict, spec: dict, valores: dict[str, Any], tabela_painel: str | None, gerado_em: str) -> str:
    med = {m["id"]: m for m in spec["medidas"]}
    revisor = (demanda.get("respostas") or {}).get("geral:revisor")
    partes = [f"# Linhagem · demanda {demanda['id']} · painel v{spec['versao']}", "",
              f"**Pergunta:** {demanda['pergunta']}", "",
              f"Gerado pelo Lastro em {gerado_em}. Revisor de negócio: {revisor or 'não informado'}.", "",
              "```mermaid", mermaid(demanda, spec, tabela_painel).rstrip(), "```", "",
              "## Regras aplicadas (respondidas no grill)", ""]
    rs = regras(demanda)
    partes += [f"- **{k}:** `{v}`" for k, v in rs] or ["- Nenhuma regra do cliente: a silver só limpa tipos e nomes."]
    partes += ["", "## Visuais", "", "| visual | tipo | fórmula | eixo | valor no painel |", "| --- | --- | --- | --- | --- |"]
    for v in spec["visuais"]:
        val = valores.get(v["id"])
        resumo = _br(val) if v["tipo"] == "kpi" else f"{len(val or [])} grupos"
        partes.append(f"| {v['id']} · {v['titulo']} | {TIPO_VISUAL.get(v['tipo'], v['tipo'])} | `{formula(med[v['medida']])}` "
                      f"| {v.get('eixo') or '—'} | {resumo} |")
    partes += ["", "Confira cada número com o notebook de conferência desta demanda."]
    return "\n".join(partes) + "\n"


def _celula(tipo: str, texto: str) -> dict:
    c: dict[str, Any] = {"cell_type": tipo, "metadata": {}, "source": texto.splitlines(keepends=True)}
    if tipo == "code":
        c.update(outputs=[], execution_count=None)
    return c


def _esperado(v: Any) -> Any:
    if isinstance(v, list):
        return [(None if k is None else str(k), None if x is None else float(x)) for k, x in v]
    return None if v is None else float(v)


def notebook(demanda: dict, spec: dict, valores: dict[str, Any]) -> dict:
    """Caderno de conferência: cada visual recalculado com pandas a partir do gold e comparado com o painel."""
    med = {m["id"]: m for m in spec["medidas"]}
    arquivos = sorted({"fato.parquet", *[f"dim_{v['eixo']}.parquet" for v in spec["visuais"] if v.get("eixo") and v["eixo"] not in TEMPO],
                       *(["dim_data.parquet"] if any(v.get("eixo") in TEMPO for v in spec["visuais"]) else [])})
    cel = [
        _celula("markdown", f"# Conferência do painel · demanda {demanda['id']} · versão {spec['versao']}\n\n"
                            f"**Pergunta:** {demanda['pergunta']}\n\n"
                            "Cada célula refaz um visual do painel com pandas, direto do gold aprovado, e compara com o número "
                            "que o painel mostra. Se uma célula falhar, o painel e o gold não batem: anote e avise o Lastro.\n\n"
                            f"Arquivos da pasta `gold/` da demanda: {', '.join(f'`{a}`' for a in arquivos)}."),
        _celula("code", "import pandas as pd\n"
                        "try:\n"
                        "    from google.colab import files\n"
                        f"    files.upload()  # {', '.join(arquivos)}\n"
                        "except ImportError:\n"
                        "    pass  # local: deixe os parquet na mesma pasta do notebook\n\n"
                        "fato = pd.read_parquet('fato.parquet')\n\n\n"
                        "def confere(esperado, obtido, tolerancia=0.01):\n"
                        "    \"\"\"Compara o número do painel com o recalculado; grupos comparados pelo rótulo.\"\"\"\n"
                        "    if isinstance(esperado, list):\n"
                        "        obtido = {None if pd.isna(k) else str(k): v for k, v in obtido}\n"
                        "        for rotulo, valor in esperado:\n"
                        "            assert rotulo in obtido, f'grupo {rotulo!r} do painel não aparece no gold'\n"
                        "            assert abs((valor or 0) - (obtido[rotulo] or 0)) <= tolerancia, (rotulo, valor, obtido[rotulo])\n"
                        "        print('ok:', len(esperado), 'grupos batem')\n"
                        "    else:\n"
                        "        assert abs((esperado or 0) - (obtido or 0)) <= tolerancia, (esperado, obtido)\n"
                        "        print('ok:', obtido)\n"),
    ]
    for v in spec["visuais"]:
        m = med[v["medida"]]
        col, f = m["coluna"], PANDAS[m["agregacao"]]
        esperado = repr(_esperado(valores.get(v["id"])))
        cel.append(_celula("markdown", f"## {v['id']} · {v['titulo']}\n\n`{formula(m)}`"
                                       + (f" por `{v['eixo']}`" if v.get("eixo") else "")))
        if v["tipo"] == "kpi":
            codigo = f"obtido = fato[{col!r}].{f}()\n"
        else:
            e = v["eixo"]
            if e in TEMPO:
                junta = f"fato.merge(pd.read_parquet('dim_data.parquet')[['data', {e!r}]], on='data', how='left')"
            else:
                junta = f"fato.merge(pd.read_parquet('dim_{e}.parquet'), on='{e}_id', how='left')"
            codigo = (f"base = {junta}\n"
                      f"obtido = list(base.groupby({e!r}, dropna=False)[{col!r}].{f}().items())\n")
        cel.append(_celula("code", codigo + f"painel = {esperado}\nconfere(painel, obtido)\n"))
    return {"cells": cel, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"},
                                       "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
