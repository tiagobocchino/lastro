"""Relatórios Looker Studio por modelo (LST-53): o Tiago monta cada modelo uma vez, seguindo o roteiro deste módulo,
e o Lastro gera um link da Linking API que copia o modelo já ligado à aba da demanda na planilha do cliente (LST-48).

- O modelo lê uma fonte só, de alias `ds0`, do conector Planilhas Google. O link troca essa fonte pela aba `painel_<n>_…`
  da demanda (`ds.ds0.connector=googleSheets`), com os campos relidos da aba.
- Um modelo só vale para a tabela que tem as colunas que ele usa. O Lastro confere isso antes de gerar o link: um relatório
  com campo faltando abre com gráfico quebrado, e o cliente não sabe por quê.
- Nenhuma regra de negócio é deduzida (ADR 0011): os KPIs são somas, contagens e a média; a comparação é com o mesmo
  período do ano anterior, como no Power BI de entrega (LST-52). Campo calculado fica no gráfico, nunca na fonte: trocar
  a fonte pela Linking API apaga o que foi criado nela.
- O ID de cada modelo vem do ambiente (`LASTRO_LOOKER_<CHAVE>`), porque o relatório é do Google Drive do Tiago.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlencode

BASE = "https://lookerstudio.google.com/reporting/create"
ALIAS = "ds0"
_ID = re.compile(r"^[A-Za-z0-9_-]{8,80}$")  # ID do relatório no Looker Studio (o trecho entre reporting/ e /page)
_URL_ID = re.compile(r"/reporting/([A-Za-z0-9_-]{8,80})")


class ErroLooker(ValueError):
    pass


@dataclass(frozen=True)
class Pagina:
    titulo: str
    visuais: tuple[str, ...]


@dataclass(frozen=True)
class Modelo:
    chave: str
    titulo: str
    para_que: str
    colunas: frozenset[str]  # o que o modelo usa; sem elas o relatório abre quebrado
    paginas: tuple[Pagina, ...]
    filtros: tuple[str, ...] = field(default=("company", "data"))

    @property
    def variavel(self) -> str:
        return f"LASTRO_LOOKER_{self.chave.upper()}"

    def report_id(self) -> str | None:
        return id_do_relatorio(os.environ.get(self.variavel, ""))

    def faltam(self, colunas: set[str] | frozenset[str]) -> list[str]:
        return sorted(self.colunas - set(colunas))


_COMPARA = "comparação com o mesmo período do ano anterior"

MODELOS: dict[str, Modelo] = {m.chave: m for m in (
    Modelo(
        "vendas", "Vendas por vendedor",
        "quanto cada vendedor vendeu, onde e quando (contratos aprovados)",
        frozenset({"company", "data", "ano_mes", "vendedor_nome", "cliente_nome", "projeto_estado", "projeto_regiao",
                   "valores_produtos", "valores_desconto", "registros"}),
        (
            Pagina("Visão geral", (
                f"Cartão: soma de valores_produtos, {_COMPARA}",
                f"Cartão: soma de registros (contratos), {_COMPARA}",
                "Cartão: valores_produtos ÷ registros (ticket médio), campo calculado no gráfico",
                f"Cartão: soma de valores_desconto, {_COMPARA}",
                "Série temporal: soma de valores_produtos por ano_mes",
                "Barras: top 10 vendedor_nome por soma de valores_produtos, com % do total")),
            Pagina("Vendas por vendedor", (
                "Tabela: vendedor_nome, soma de valores_produtos, soma de registros, ticket médio, % do total, com barras na coluna de valor",
                "Barras empilhadas: valores_produtos por ano_mes e vendedor_nome (top 5, demais em \"outros\")")),
            Pagina("Geografia", (
                "Mapa geográfico: projeto_estado (tipo de campo Subdivisão de país, nível 1) por soma de valores_produtos",
                "Barras: projeto_regiao por soma de valores_produtos")),
            Pagina("Detalhe", (
                "Tabela: data, cliente_nome, vendedor_nome, projeto_estado, valores_produtos, valores_desconto, paginada, ordenada por data",)),
        ),
    ),
    Modelo(
        "funil", "Funil de orçamentos",
        "orçado, aprovado e perdido por status, vendedor e motivo da perda",
        frozenset({"company", "data", "ano_mes", "status_nome", "motivo_perda", "vendedor_nome", "projeto_regiao",
                   "valores_produtos", "registros"}),
        (
            Pagina("Visão geral", (
                f"Cartão: soma de valores_produtos (orçado), {_COMPARA}",
                f"Cartão: soma de registros (orçamentos), {_COMPARA}",
                "Funil (gráfico de funil): status_nome por soma de registros, na ordem do status",
                "Série temporal: soma de valores_produtos por ano_mes, uma linha por status_nome")),
            Pagina("Por vendedor", (
                "Tabela dinâmica: vendedor_nome nas linhas, status_nome nas colunas, soma de valores_produtos",
                "Barras: top 10 vendedor_nome por soma de registros")),
            Pagina("Perdas", (
                "Barras: motivo_perda por soma de valores_produtos (só linhas com motivo preenchido, filtro no gráfico)",
                "Barras horizontais: motivo_perda por soma de registros")),
            Pagina("Geografia", ("Barras: projeto_regiao por soma de valores_produtos, cor por status_nome",)),
        ),
    ),
    Modelo(
        "produtos", "Vendas por produto",
        "o que se vendeu, para quem e onde (itens dos contratos aprovados)",
        frozenset({"company", "data", "ano_mes", "produto_descricao", "cliente_nome", "projeto_estado", "projeto_regiao",
                   "quantidade", "valores_total", "registros"}),
        (
            Pagina("Visão geral", (
                f"Cartão: soma de valores_total, {_COMPARA}",
                f"Cartão: soma de quantidade, {_COMPARA}",
                "Cartão: contagem distinta de produto_descricao",
                "Série temporal: soma de valores_total por ano_mes")),
            Pagina("Por produto", (
                "Tabela: produto_descricao, soma de quantidade, soma de valores_total, % do total, top 10 + outros",
                "Árvore (treemap): produto_descricao por soma de valores_total")),
            Pagina("Geografia", (
                "Mapa geográfico: projeto_estado (Subdivisão de país, nível 1) por soma de valores_total",
                "Barras: projeto_regiao por soma de valores_total")),
            Pagina("Detalhe", ("Tabela: data, cliente_nome, produto_descricao, quantidade, valores_total, paginada",)),
        ),
    ),
    Modelo(
        "rh", "Quadro de funcionários",
        "quantos funcionários há por setor e cargo, e a evolução mês a mês",
        frozenset({"company", "data", "ano_mes", "setor_nome", "cargo_nome", "registros"}),
        (
            Pagina("Visão geral", (
                "Cartão: soma de registros (funcionários)",
                "Cartão: contagem distinta de setor_nome",
                "Cartão: contagem distinta de cargo_nome",
                "Barras: setor_nome por soma de registros")),
            Pagina("Setor e cargo", (
                "Tabela dinâmica: setor_nome nas linhas, cargo_nome nas colunas, soma de registros",
                "Série temporal: soma de registros por ano_mes")),
        ),
    ),
)}


def id_do_relatorio(valor: str) -> str | None:
    """Aceita o ID ou o link do relatório colado do navegador (…/reporting/<ID>/page/…)."""
    v = (valor or "").strip()
    m = _URL_ID.search(v)
    if m:
        return m.group(1)
    return v if _ID.fullmatch(v) else None


def compativeis(colunas: set[str] | frozenset[str]) -> list[dict]:
    """Modelos que servem para a tabela, com o que falta nos que não servem (para o portal explicar)."""
    out = []
    for m in MODELOS.values():
        faltam = m.faltam(colunas)
        out.append({"chave": m.chave, "titulo": m.titulo, "serve": not faltam, "faltam": faltam,
                    "cadastrado": m.report_id() is not None})
    return out


def link(modelo: Modelo, report_id: str, planilha_id: str, aba_id: int, nome: str) -> str:
    """URL da Linking API: copia o modelo e troca a fonte `ds0` pela aba da demanda (o cliente abre já em edição)."""
    if not _ID.fullmatch(report_id):
        raise ErroLooker("ID do modelo inválido")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", planilha_id or ""):
        raise ErroLooker("planilha inválida")
    if not isinstance(aba_id, int) or isinstance(aba_id, bool) or aba_id < 0:
        raise ErroLooker("aba inválida")
    params = {
        "c.reportId": report_id,
        "c.mode": "edit",
        "r.reportName": nome[:100],
        f"ds.{ALIAS}.connector": "googleSheets",
        f"ds.{ALIAS}.spreadsheetId": planilha_id,
        f"ds.{ALIAS}.worksheetId": str(aba_id),
        f"ds.{ALIAS}.hasHeader": "true",
        f"ds.{ALIAS}.refreshFields": "true",
        f"ds.{ALIAS}.datasourceName": nome[:100],
    }
    return f"{BASE}?{urlencode(params)}"


def roteiro_md() -> str:
    """Roteiro para o Tiago montar cada modelo (docs/looker/roteiro-modelos.md é gerado daqui; um teste confere)."""
    partes = [
        "# Looker Studio · roteiro dos modelos (LST-53)",
        "",
        "Gerado por `lastro/looker.py` (`uv run python -m lastro.looker > docs/looker/roteiro-modelos.md`). Não edite à mão.",
        "",
        "## Como montar um modelo",
        "",
        "1. Envie as tabelas da empresa de exemplo para a planilha (portal → BI → Data Studio pela planilha → enviar agora).",
        "2. No Looker Studio: Criar → Relatório → Planilhas Google → a planilha do Lastro → a aba `painel_*` da demanda do modelo.",
        "   Marque \"Usar a primeira linha como cabeçalho\".",
        "3. Em Recurso → Gerenciar fontes de dados adicionadas, confira que o **alias** da fonte é `ds0`. O link do Lastro troca essa fonte.",
        "4. Monte as páginas abaixo. Filtros no topo de todas as páginas: controle de lista para `company` e período para `data`.",
        "   Para `projeto_estado` no mapa, mude o tipo do campo para Geográfico → Subdivisão de país (nível 1).",
        "5. **Campo calculado fica no gráfico, nunca na fonte.** O link troca a fonte inteira; o que foi criado nela some.",
        "6. Tema: cores da marca (`BRAND.md`): ouro `#B58324`, azul `#2F5D7C`, cobre `#A4602F`, cinza `#56606B`; fundo `#EEF1F3`.",
        "7. Compartilhe o modelo como \"qualquer pessoa com o link pode ver\": quem abre o link do Lastro precisa ver o modelo.",
        "8. Copie o link do relatório e cadastre no Render, na variável do modelo (o Lastro aceita o link inteiro ou só o ID).",
        "",
        "Total de controle (empresa de exemplo, BI publicado): vendido 211.290.267,16 · orçado 532.781.125,76 · 239 funcionários.",
        "",
    ]
    for m in MODELOS.values():
        partes += [f"## {m.titulo} · `{m.variavel}`", "", f"Para: {m.para_que}.", "",
                   "Colunas que a aba precisa ter: " + ", ".join(f"`{c}`" for c in sorted(m.colunas)) + ".", ""]
        for i, p in enumerate(m.paginas, 1):
            partes.append(f"### Página {i} · {p.titulo}")
            partes.append("")
            partes += [f"- {v}" for v in p.visuais]
            partes.append("")
    return "\n".join(partes).rstrip() + "\n"


if __name__ == "__main__":
    print(roteiro_md(), end="")
