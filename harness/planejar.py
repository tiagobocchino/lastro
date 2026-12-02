"""Plano do card (T02): os critérios de aceite viram `criterios.json`, cada um com a prova que o confirma.

Formato no `card.md`, seção "Critérios de aceite":
    - [ ] <texto> · prova: `<comando>` · depende: C01, C02
Os ids são C01, C02… na ordem do card. Critério sem prova é recusado: nenhum critério fica para um LLM julgar.
Só o portão muda `passa`, `tentativas` e `ultimo_motivo`; replanejar mantém esses campos de quem não mudou.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .card import Card

ARQUIVO = "criterios.json"


class PlanoRecusado(ValueError):
    pass


@dataclass
class Plano:
    card: Card
    criterios: list[dict]

    def resumo(self) -> str:
        linhas = [f"{self.card.chave}: {len(self.criterios)} critérios em {ARQUIVO}"]
        for c in self.criterios:
            dep = f" (depende de {', '.join(c['depende_de'])})" if c["depende_de"] else ""
            linhas.append(f"  {c['id']} {'PASS' if c['passa'] else '----'} {c['texto']}{dep}")
        return "\n".join(linhas)


def _secao_criterios(corpo: str) -> list[str]:
    m = re.search(r"^##\s+Crit[ée]rios de aceite\s*$(.*?)(?=^##\s|\Z)", corpo, flags=re.MULTILINE | re.DOTALL | re.IGNORECASE)
    if not m:
        return []
    return [l.strip() for l in m.group(1).splitlines() if re.match(r"\s*- \[[ xX]\]", l)]


def _ler(linha: str, n: int) -> dict:
    texto = re.sub(r"^- \[[ xX]\]\s*", "", linha)
    prova = re.search(r"·\s*prova:\s*`([^`]+)`", texto)
    dep = re.search(r"·\s*depende:\s*([C0-9,\s]+)", texto)
    texto = re.split(r"\s*·\s*(?:prova|depende):", texto)[0].strip()
    return {"id": f"C{n:02d}", "texto": texto, "prova": prova.group(1).strip() if prova else None, "passa": False,
            "tentativas": 0, "ultimo_motivo": None, "depende_de": re.findall(r"C\d+", dep.group(1)) if dep else []}


def planejar(card: Card) -> Plano:
    novos = [_ler(l, i) for i, l in enumerate(_secao_criterios(card.corpo), start=1)]
    if not novos:
        raise PlanoRecusado(f"{card.chave}: nenhum critério na seção 'Critérios de aceite' do card")
    sem_prova = [c["id"] for c in novos if not c["prova"]]
    if sem_prova:
        raise PlanoRecusado(f"{card.chave}: critério sem prova executável: {', '.join(sem_prova)}. "
                            "Escreva no card '· prova: `<comando>`' em cada critério.")
    ids = {c["id"] for c in novos}
    soltas = sorted({d for c in novos for d in c["depende_de"] if d not in ids or d == c["id"]})
    if soltas:
        raise PlanoRecusado(f"{card.chave}: dependência que não existe ou aponta para si mesma: {', '.join(soltas)}")
    arq = card.pasta / ARQUIVO
    antigos = {c["id"]: c for c in json.loads(arq.read_text(encoding="utf-8"))} if arq.exists() else {}
    for c in novos:  # mesmo texto e mesma prova: o que o portão já decidiu continua valendo
        a = antigos.get(c["id"])
        if a and a.get("texto") == c["texto"] and a.get("prova") == c["prova"]:
            c.update(passa=a.get("passa", False), tentativas=a.get("tentativas", 0), ultimo_motivo=a.get("ultimo_motivo"),
                     devolucoes=a.get("devolucoes", 0))
    arq.write_text(json.dumps(novos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return Plano(card, novos)
