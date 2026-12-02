"""Relatório de QA em Word, no padrão "evidências e cobertura" pedido pelo Tiago (02/12): vale para todo card antes da entrega.

Uso:
    uv run --with python-docx python scripts/relatorio_qa.py docs/testes/LST-57/relatorio.json

O JSON descreve o relatório; as capturas (Playwright) são caminhos relativos ao próprio JSON. Sai um .docx ao lado dele.
Estrutura (a mesma do modelo): título, autoria, resumo, navegação, leitura e limites, situação, fontes, escopo;
1 Testes feitos; 2 Sugestões apontadas; 3 Mais testes possíveis e decisões; texto de encaminhamento.

Campos do JSON: titulo, subtitulo, autoria, data, resumo (lista), limites, fontes ([[material, uso]]), escopo,
testes ([{id, cenario, situacao, resultado, evidencia: [png], vinculo}]), nao_aprovacao (lista),
sugestoes ([{id, titulo, texto, evidencia: [png]}]), mais_testes ([{id, titulo, texto}]),
decisoes ([[quem, o que]]), encaminhamento. `situacao` ∈ passou, falhou, inconclusivo, bloqueado, não executado.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SITUACOES = ("passou", "falhou", "inconclusivo", "bloqueado", "não executado")
COR = {"passou": "1E7B45", "falhou": "B42318", "inconclusivo": "9A6700", "bloqueado": "6B4FBB", "não executado": "6B7280"}


def _fundo(celula, cor: str) -> None:
    sombra = OxmlElement("w:shd")
    sombra.set(qn("w:val"), "clear")
    sombra.set(qn("w:fill"), cor)
    celula._tc.get_or_add_tcPr().append(sombra)


def _tabela(doc, cabecalho: list[str], linhas: list[list[str]], larguras: list[float] | None = None):
    t = doc.add_table(rows=1, cols=len(cabecalho))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, texto in zip(t.rows[0].cells, cabecalho, strict=True):
        c.text = ""
        r = c.paragraphs[0].add_run(texto)
        r.bold = True
        _fundo(c, "E8EEF4")
    for linha in linhas:
        cels = t.add_row().cells
        for c, texto in zip(cels, linha, strict=True):
            c.text = str(texto)
    if larguras:
        for row in t.rows:
            for c, w in zip(row.cells, larguras, strict=True):
                c.width = Cm(w)
    return t


def _imagens(doc, base: Path, caminhos: list[str], largura_cm: float = 15.0) -> None:
    for cam in caminhos or []:
        arq = (base / cam).resolve()
        if not arq.exists():
            doc.add_paragraph(f"[captura não encontrada: {cam}]")
            continue
        doc.add_picture(str(arq), width=Cm(largura_cm if "1440" in arq.name or "desktop" in arq.name else min(largura_cm, 6.5)))
        legenda = doc.add_paragraph(f"Evidência: {arq.stem}")
        legenda.style = "Caption"


def gerar(spec_arq: Path) -> Path:
    spec = json.loads(spec_arq.read_text(encoding="utf-8"))
    base = spec_arq.parent
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    doc.add_heading(spec["titulo"], level=0)
    sub = doc.add_paragraph(spec.get("subtitulo", "Testes feitos, sugestões apontadas e mais testes possíveis"))
    sub.runs[0].italic = True
    doc.add_paragraph(f'{spec["autoria"]} · {spec["data"]}').runs[0].font.color.rgb = RGBColor(0x55, 0x5F, 0x6D)
    for p in spec.get("resumo", []):
        doc.add_paragraph(p)
    doc.add_paragraph("Navegação: 1 Testes feitos   2 Sugestões apontadas   3 Mais testes possíveis")

    doc.add_heading("Leitura e limites", level=2)
    doc.add_paragraph(spec.get("limites", "“Passou” vale somente para o alcance descrito."))
    testes = spec.get("testes", [])
    conta = {s: sum(1 for t in testes if t["situacao"] == s) for s in SITUACOES}
    conta["não executado"] += len(spec.get("mais_testes", []))
    t = _tabela(doc, ["Situação", "Quantidade"], [[s, str(conta[s])] for s in SITUACOES], [6, 3])
    for row, s in zip(t.rows[1:], SITUACOES, strict=True):
        row.cells[0].paragraphs[0].runs[0].font.color.rgb = RGBColor.from_string(COR[s])

    doc.add_heading("Fontes e materiais conferidos", level=1)
    _tabela(doc, ["Material", "Uso na entrega"], spec.get("fontes", []), [5.5, 11])
    if spec.get("escopo"):
        doc.add_paragraph()
        doc.add_paragraph(f'Escopo avaliado: {spec["escopo"]}')

    doc.add_heading("1 Testes feitos", level=1)
    _tabela(doc, ["Caso e situação", "Resultado observado", "Vínculo"],
            [[f'{x["id"]} · {x["situacao"]}\n{x["cenario"]}', x["resultado"] + ("\nEvidência: " + "; ".join(Path(e).stem for e in x.get("evidencia", [])) if x.get("evidencia") else ""),
              x.get("vinculo", "")] for x in testes], [5, 9, 2.5])
    for x in testes:
        if x.get("evidencia"):
            doc.add_heading(f'{x["id"]} {x["cenario"]}', level=2)
            _imagens(doc, base, x["evidencia"])
    if spec.get("nao_aprovacao"):
        doc.add_heading("1.1 Pontos que não devem ser lidos como aprovação", level=2)
        for p in spec["nao_aprovacao"]:
            doc.add_paragraph(p, style="List Bullet")

    doc.add_heading("2 Sugestões apontadas", level=1)
    if not spec.get("sugestoes"):
        doc.add_paragraph("Nenhuma sugestão aberta nesta rodada.")
    for s in spec.get("sugestoes", []):
        doc.add_heading(f'{s["id"]} {s["titulo"]}', level=2)
        doc.add_paragraph(s["texto"])
        _imagens(doc, base, s.get("evidencia", []))

    doc.add_heading("3 Mais testes possíveis", level=1)
    for m in spec.get("mais_testes", []):
        doc.add_heading(f'{m["id"]} {m["titulo"]}', level=2)
        doc.add_paragraph(m["texto"])
    if spec.get("decisoes"):
        doc.add_heading("3.1 Decisões para o encerramento", level=2)
        _tabela(doc, ["Quem", "Decisão"], spec["decisoes"], [4, 12.5])
    if spec.get("encaminhamento"):
        doc.add_heading("Texto de encaminhamento para revisão", level=2)
        doc.add_paragraph(spec["encaminhamento"])

    saida = spec_arq.with_suffix(".docx")
    doc.save(saida)
    return saida


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(gerar(Path(sys.argv[1])))
