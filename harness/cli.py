"""Linha de comando do harness: `python -m harness [--raiz <repo>] <subcomando> LST-n`. É a costura de teste única."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .card import CardNaoEncontrado, abrir
from .laco import LacoRecusado, laco
from .planejar import PlanoRecusado, planejar
from .portao import SemPlano, portao
from .rotear import rotear


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="harness", description="Harness de desenvolvimento do Lastro (LST-70)")
    p.add_argument("--raiz", default=".", help="raiz do repositório (padrão: pasta atual)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rotear", help="passo 0: escolhe agente, skills, notas e verificações do card e grava rota.json")
    r.add_argument("card")
    pl = sub.add_parser("planejar", help="critérios de aceite do card viram criterios.json, cada um com a prova")
    pl.add_argument("card")
    po = sub.add_parser("portao", help="roda checagens e provas, escreve PASS|FAIL e atualiza criterios.json (sai 0 só com tudo PASS)")
    po.add_argument("card")
    la = sub.add_parser("laco", help="voltas de construtor + portão na branch LST-n até tudo PASS ou bloqueado (sai 0 em-qa-pronto, 1 bloqueado)")
    la.add_argument("card")
    a = p.parse_args(argv)
    raiz = Path(a.raiz).resolve()
    try:
        if a.cmd == "rotear":
            print(rotear(raiz, a.card).resumo())
        elif a.cmd == "planejar":
            print(planejar(abrir(raiz, a.card)).resumo())
        elif a.cmd == "portao":
            res = portao(raiz, abrir(raiz, a.card))
            print("\n".join(res.linhas))
            return 0 if res.ok else 1
        elif a.cmd == "laco":
            fim = laco(raiz, a.card)
            print(fim.resumo())
            return 0 if fim.situacao == "em-qa-pronto" else 1
    except (CardNaoEncontrado, PlanoRecusado, SemPlano, LacoRecusado) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2
    return 0
