"""Passo 0 do harness (regras máximas 7 e 10): antes de agir, o card consulta índice de memória, Caixa, agentes e skills.

Determinístico, sem LLM: a mesma busca da Caixa (FTS5/BM25, ADR 0001) sobre três coleções a mais. O agente construtor
recebe só o que a rota aponta, nunca o acervo inteiro.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from lastro.caixa import Caixa, _consulta_fts, ler_nota

from .card import Card, abrir

MAX_NOTAS = 5
MAX_SKILLS = 3
MAX_ALTERNATIVOS = 3
# Skills do método valem em todo card (grill → spec → tickets → implement → QA); só as de domínio são ranqueadas.
FLUXO = ("fluxo-jira", "po-secao", "gerente-secao", "qa-secao", "grill-with-docs", "grilling", "to-spec", "to-tickets",
         "implement", "tdd", "code-review", "handoff")


@dataclass
class Doc:
    id: str
    nome: str
    descricao: str
    corpo: str


def _ranquear(docs: list[Doc], pergunta: str, k: int) -> list[dict]:
    """BM25 do FTS5 sobre nome, descrição e corpo; empate desfeito pelo id (mesma entrada, mesma saída)."""
    consulta = _consulta_fts(pergunta)
    if not consulta or not docs:
        return []
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE d USING fts5(id UNINDEXED, nome, descricao, corpo, tokenize='unicode61 remove_diacritics 2')")
    db.executemany("INSERT INTO d VALUES (?,?,?,?)", [(x.id, x.nome, x.descricao, x.corpo) for x in docs])
    linhas = db.execute("SELECT id, bm25(d, 0, 2.0, 3.0, 1.0) FROM d WHERE d MATCH ?", (consulta,)).fetchall()
    ordem = sorted(((round(-s, 4), i) for i, s in linhas), key=lambda t: (-t[0], t[1]))
    return [{"id": i, "pontuacao": s} for s, i in ordem[:k]]


def _docs_markdown(arquivos: list[Path], nome_de) -> list[Doc]:
    docs = []
    for arq in arquivos:
        n = ler_nota(arq, "global")
        docs.append(Doc(nome_de(arq), n.nome, n.descricao, " ".join(c for _, c in n.secoes)))
    return docs


def _conta(raiz: Path) -> dict:
    """Regra 7: em que conta o laço vai agir. A URL do GitHub sai sem usuário nem token."""
    try:
        url = subprocess.run(["git", "-C", str(raiz), "remote", "get-url", "origin"], capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        url = ""
    url = re.sub(r"//[^/@]+@", "//", url) or None
    skill = raiz / ".claude" / "skills" / "fluxo-jira" / "SKILL.md"
    m = re.search(r"site `([^`]+)`", skill.read_text(encoding="utf-8")) if skill.exists() else None
    return {"github": url, "jira": m.group(1) if m else None}


@dataclass
class Rota:
    card: Card
    dados: dict

    def resumo(self) -> str:
        d = self.dados
        linhas = [f"{d['card']} · seção {d['secao']} · agente {d['agente']['nome'] if d['agente'] else '(nenhum)'}",
                  f"skills de domínio: {', '.join(s['nome'] for s in d['skills']) or '(nenhuma)'} · fluxo: {', '.join(d['fluxo'])}",
                  f"memória: {', '.join(n['nota'] for n in d['memoria']) or '(nada)'}",
                  f"caixa: {', '.join(n['nota'] for n in d['caixa']) or '(nada)'}"]
        if d["lacunas"]:
            linhas.append(f"LACUNA de conhecimento em: {', '.join(d['lacunas'])} (insumo para a Caixa, LST-71)")
        return "\n".join(linhas)


def rotear(raiz: Path, chave: str) -> Rota:
    card = abrir(raiz, chave)
    pergunta = card.texto_de_busca()

    memoria = sorted(p for p in (raiz / "docs" / "memory").glob("*.md") if p.name.upper() != "README.MD")
    notas_mem = _ranquear(_docs_markdown(memoria, lambda p: p.name), pergunta, MAX_NOTAS)

    caixa = Caixa({"global": raiz / "caixa" / "global"})
    vistos: dict[str, float] = {}
    for t in caixa.buscar(pergunta, k=MAX_NOTAS * 3):  # a busca devolve trechos; a rota quer notas
        nota = t.caminho.split(":", 1)[1]
        vistos.setdefault(nota, round(t.pontuacao, 4))
    notas_caixa = [{"nota": n, "pontuacao": s} for n, s in sorted(vistos.items(), key=lambda t: (-t[1], t[0]))[:MAX_NOTAS]]

    agentes = _docs_markdown(sorted((raiz / ".claude" / "agents").glob("*.md")), lambda p: p.stem)
    ranque_ag = {r["id"]: r["pontuacao"] for r in _ranquear(agentes, pergunta, len(agentes) or 1)}
    secoes = yaml.safe_load((raiz / "docs" / "agents" / "secoes.yaml").read_text(encoding="utf-8")) or {}
    secao = secoes.get(card.secao or "", {}) or {}
    da_secao = [a for a in secao.get("especialistas", []) if any(x.id == a for x in agentes)]
    nomes = [x.id for x in agentes]
    if card.especialista in nomes:  # o card já diz quem faz: vale mais que a busca
        principal = card.especialista
        motivo = "especialista do card"
    elif da_secao:
        principal = max(da_secao, key=lambda a: (ranque_ag.get(a, 0.0), -da_secao.index(a)))
        motivo = "especialista da seção com maior pontuação"
    elif ranque_ag:
        principal = max(ranque_ag, key=lambda a: (ranque_ag[a], a))
        motivo = "maior pontuação na busca"
    else:
        principal, motivo = None, "nenhum agente casou"
    alternativos = [a for a in da_secao if a != principal]
    alternativos += [a for a in sorted(ranque_ag, key=lambda a: (-ranque_ag[a], a)) if a != principal and a not in alternativos]

    todas = _docs_markdown(sorted((raiz / ".claude" / "skills").glob("*/SKILL.md")), lambda p: p.parent.name)
    fluxo = [x.id for x in todas if x.id in FLUXO]
    skills = [x for x in todas if x.id not in FLUXO]
    dados = {
        "card": card.chave,
        "titulo": card.titulo,
        "secao": card.secao,
        "conta": _conta(raiz),
        "agente": {"nome": principal, "motivo": motivo, "pontuacao": ranque_ag.get(principal, 0.0)} if principal else None,
        "agentes_alternativos": [{"nome": a, "pontuacao": ranque_ag.get(a, 0.0)} for a in alternativos[:MAX_ALTERNATIVOS]],
        "fluxo": sorted(fluxo, key=FLUXO.index),
        "skills": [{"nome": r["id"], "pontuacao": r["pontuacao"]} for r in _ranquear(skills, pergunta, MAX_SKILLS)],
        "memoria": [{"nota": r["id"], "pontuacao": r["pontuacao"]} for r in notas_mem],
        "caixa": notas_caixa,
        "verificacoes": list(secao.get("verificacao", [])),
        "lacunas": [nome for nome, achado in (("memoria", notas_mem), ("caixa", notas_caixa)) if not achado],
    }
    (card.pasta / "rota.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return Rota(card, dados)
