"""Prova de QA para o portão do harness: o relatório do card tem caso aprovado com captura em cada largura pedida.

Uso: uv run python scripts/prova_qa.py LST-57 375 1440
Lê docs/testes/<card>/relatorio.json (estrutura de scripts/relatorio_qa.py). Sai 0 só se, para cada largura,
existe um caso com situação "passou" e uma evidência "*-<largura>.png" que está no disco. Não roda o Playwright:
confere a evidência que o QA deixou.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("uso: prova_qa.py <card> <largura> [<largura>...]", file=sys.stderr)
        return 2
    card, larguras = argv[0], argv[1:]
    pasta = Path(__file__).resolve().parent.parent / "docs" / "testes" / card
    arq = pasta / "relatorio.json"
    if not arq.exists():
        print(f"{card}: sem {arq.relative_to(pasta.parent.parent.parent)}")
        return 1
    testes = json.loads(arq.read_text(encoding="utf-8")).get("testes", [])
    faltam = []
    for lg in larguras:
        achou = [t["id"] for t in testes if t.get("situacao") == "passou"
                 and any(e.endswith(f"-{lg}.png") and (pasta / e).exists() for e in t.get("evidencia", []))]
        print(f"{lg}px: {', '.join(achou) or 'nenhum caso aprovado com captura'}")
        if not achou:
            faltam.append(lg)
    return 1 if faltam else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
