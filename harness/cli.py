"""Linha de comando do harness: `python -m harness [--raiz <repo>] <subcomando> LST-n`. É a costura de teste única."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .card import CardNaoEncontrado
from .rotear import rotear


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="harness", description="Harness de desenvolvimento do Lastro (LST-70)")
    p.add_argument("--raiz", default=".", help="raiz do repositório (padrão: pasta atual)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rotear", help="passo 0: escolhe agente, skills, notas e verificações do card e grava rota.json")
    r.add_argument("card")
    a = p.parse_args(argv)
    raiz = Path(a.raiz).resolve()
    try:
        if a.cmd == "rotear":
            print(rotear(raiz, a.card).resumo())
    except CardNaoEncontrado as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2
    return 0
