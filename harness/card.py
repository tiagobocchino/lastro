"""Card do board (`shared-docs/board/<coluna>/LST-n-slug/`): pasta, frontmatter e texto."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml


class CardNaoEncontrado(LookupError):
    pass


@dataclass
class Card:
    chave: str
    pasta: Path
    meta: dict
    titulo: str
    corpo: str

    @property
    def secao(self) -> str | None:
        return self.meta.get("secao")

    @property
    def especialista(self) -> str | None:
        return self.meta.get("especialista")

    def texto_de_busca(self) -> str:
        """Título e corpo sem os rótulos fixos do modelo de card (não dizem nada sobre o assunto)."""
        texto = f"{self.titulo}\n{self.corpo}"
        for fixo in ("critérios de aceite", "critério de aceite", "por quê", "especialista", "verificação", "seção"):
            texto = re.sub(re.escape(fixo), " ", texto, flags=re.IGNORECASE)
        texto = re.sub(r"\bLST-\d+\b", " ", texto)
        texto = re.sub(r"\b(cards?|jira|board|tickets?|tiago)\b", " ", texto, flags=re.IGNORECASE)  # palavras de processo: estão em todo card
        return re.sub(r"- \[[ x]\]", " ", texto)


def definir_meta(texto: str, chave: str, valor: str) -> str:
    """Troca (ou cria) `chave: valor` no frontmatter do card.md."""
    padrao = rf"^{re.escape(chave)}:.*$"
    if re.search(padrao, texto, flags=re.MULTILINE):
        return re.sub(padrao, lambda _: f"{chave}: {valor}", texto, count=1, flags=re.MULTILINE)
    if texto.startswith("---"):
        _, fm, corpo = texto.split("---", 2)
        return f"---{fm.rstrip()}\n{chave}: {valor}\n---{corpo}"
    return texto


def definir_status(texto: str, status: str) -> str:
    """O status espelha a coluna do board."""
    return definir_meta(texto, "status", status)


def abrir(raiz: Path, chave: str) -> Card:
    achados = sorted((raiz / "shared-docs" / "board").glob(f"*/{chave}-*/card.md"))
    if not achados:
        raise CardNaoEncontrado(f"card {chave} não está no board (shared-docs/board/<coluna>/{chave}-*/card.md)")
    arq = achados[0]
    texto = arq.read_text(encoding="utf-8")
    meta: dict = {}
    corpo = texto
    if texto.startswith("---"):
        _, fm, corpo = texto.split("---", 2)
        meta = yaml.safe_load(fm) or {}
    m = re.search(r"^#\s+(.+)$", corpo, flags=re.MULTILINE)
    titulo = m.group(1).strip() if m else chave
    return Card(chave, arq.parent, meta, titulo, corpo)
