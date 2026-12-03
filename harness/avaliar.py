"""Avaliador do card (T06): QA de contexto novo depois que o portão deu tudo PASS.

O avaliador (padrão `claude -p` com a skill qa-secao e o Playwright; trocável em `avaliador.cmd`) recebe só o card,
o relatório anterior e o acesso à aplicação, nunca o progresso nem o que o construtor fez. Ele escreve
`docs/testes/<card>/relatorio.json` no padrão de `scripts/relatorio_qa.py`, com `vinculo` ligando cada caso aos critérios.

Reprovou (algum caso "falhou"): os critérios ligados ao caso voltam para o laço, sem PASS, com o motivo e uma
devolução a mais (3 devoluções do mesmo critério bloqueiam). Aprovou: gera o .docx, anexa ao Jira e põe o card em-qa
(rótulo no Jira, pasta `3-em-revisao` no board).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .card import Card, definir_meta, definir_status
from .planejar import ARQUIVO
from .portao import config, mascarar

AVALIADOR_PADRAO = "claude -p --output-format json --permission-mode acceptEdits"
RELATORIO_PADRAO = "uv run --with python-docx python scripts/relatorio_qa.py {json}"
APLICACAO_PADRAO = {"url": "http://127.0.0.1:8000", "subir": "uv run lastro serve"}
COLUNA_QA = "3-em-revisao"


class AvaliacaoRecusada(RuntimeError):
    pass


@dataclass
class Avaliacao:
    aprovado: bool
    motivo: str
    devolvidos: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    erro: str | None = None  # o avaliador quebrou a regra (mexeu em código, não gerou relatório): o laço bloqueia


def pasta_testes(raiz: Path, chave: str) -> Path:
    return raiz / "docs" / "testes" / chave


def prompt(card: Card, criterios: list[dict], anterior: dict | None, app: dict) -> str:
    """Só card, relatório anterior e acesso à aplicação: o avaliador não vê progresso, rota nem git log."""
    linhas = [
        f"Você é o avaliador de QA do card {card.chave}: {card.titulo}. Use a skill qa-secao e o Playwright.",
        "Contexto novo: julgue a aplicação como ela está, sem supor nada sobre como foi construída.",
        "",
        "Critérios de aceite:",
        *[f"- {c['id']}: {c['texto']}" for c in criterios],
        "",
        f"Aplicação: {app['url']} (se não estiver no ar, suba com `{app['subir']}`).",
        "Teste em 375 px e 1440 px: rolagem horizontal, console, acessibilidade (axe) e o rastro da ação.",
        f"Escreva docs/testes/{card.chave}/relatorio.json no padrão de scripts/relatorio_qa.py, capturas em",
        f"docs/testes/{card.chave}/capturas/. Em cada caso, `vinculo` diz os critérios que ele confere (ex.: \"C01, C03\").",
        "Não altere código, testes nem o card: só o relatório e as capturas. Não escreva token, senha ou chave.",
    ]
    if anterior:
        casos = "; ".join(f"{t.get('id')} {t.get('situacao')}" for t in anterior.get("testes", []))
        linhas += ["", f"Relatório anterior (refaça o que falhou e confira se não regrediu): {casos}"]
    return "\n".join(linhas)


def _criterios_do_caso(caso: dict, ids: list[str]) -> list[str]:
    achados = [f"C{int(n):02d}" for n in re.findall(r"C-?(\d+)", str(caso.get("vinculo") or ""))]
    validos = [i for i in achados if i in ids]
    return validos or ids  # caso reprovado sem vínculo: devolve o card inteiro


def _fora_do_relatorio(raiz: Path, chave: str) -> list[str]:
    from .laco import _sujos  # import tardio: laco importa este módulo

    return [c for c in _sujos(raiz) if not c.startswith(f"docs/testes/{chave}/")]


def avaliar(raiz: Path, card: Card) -> Avaliacao:
    cfg = config(raiz)
    arq = card.pasta / ARQUIVO
    if not arq.exists():
        raise AvaliacaoRecusada(f"{card.chave}: sem {ARQUIVO}; rode o laço antes")
    criterios = json.loads(arq.read_text(encoding="utf-8"))
    faltam = [c["id"] for c in criterios if not c["passa"]]
    if faltam:
        raise AvaliacaoRecusada(f"{card.chave}: o avaliador só entra com tudo PASS no portão; faltam {', '.join(faltam)}")

    pasta = pasta_testes(raiz, card.chave)
    rel = pasta / "relatorio.json"
    anterior = json.loads(rel.read_text(encoding="utf-8")) if rel.exists() else None
    app = {**APLICACAO_PADRAO, **(cfg.get("aplicacao") or {})}
    cmd = (cfg.get("avaliador") or {}).get("cmd") or AVALIADOR_PADRAO
    tempo = int(cfg["portao"]["tempo_max_s"])
    antes = rel.stat().st_mtime_ns if rel.exists() else 0
    time.sleep(0.01)  # mtime distinto mesmo em sistemas de arquivos de baixa resolução
    try:
        subprocess.run(cmd, shell=True, cwd=raiz, input=prompt(card, criterios, anterior, app), capture_output=True, text=True,
                       timeout=tempo, env={**os.environ, "HARNESS_CARD": card.chave}, check=False)
    except subprocess.TimeoutExpired:
        return Avaliacao(False, "", erro=f"avaliador passou de {tempo}s")

    mexidos = _fora_do_relatorio(raiz, card.chave)
    if mexidos:
        return Avaliacao(False, "", erro=f"avaliador alterou fora do relatório: {', '.join(mexidos)}")
    if not rel.exists() or rel.stat().st_mtime_ns <= antes:
        return Avaliacao(False, "", erro=f"avaliador não gerou docs/testes/{card.chave}/relatorio.json")
    relatorio = json.loads(rel.read_text(encoding="utf-8"))
    testes = relatorio.get("testes") or []
    if not testes:
        return Avaliacao(False, "", erro="relatório do avaliador sem casos de teste")

    reprovados = [t for t in testes if t.get("situacao") == "falhou"]
    if reprovados:
        ids = [c["id"] for c in criterios]
        devolvidos: dict[str, str] = {}
        for t in reprovados:
            for i in _criterios_do_caso(t, ids):
                devolvidos.setdefault(i, mascarar(f"avaliador reprovou {t.get('id')}: {t.get('resultado', '')}")[:300])
        for c in criterios:
            if c["id"] in devolvidos:  # devolução não é o portão julgando a prova: conta à parte e tira o PASS
                c.update(passa=False, ultimo_motivo=devolvidos[c["id"]], devolucoes=c.get("devolucoes", 0) + 1)
        arq.write_text(json.dumps(criterios, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return Avaliacao(False, f"reprovado em {', '.join(t.get('id', '?') for t in reprovados)}", sorted(devolvidos))

    avisos = [_docx(raiz, cfg, rel)]
    return Avaliacao(True, f"aprovado: {len(testes)} casos, nenhum falhou", avisos=avisos)


def _docx(raiz: Path, cfg: dict, rel: Path) -> str:
    cmd = ((cfg.get("relatorio") or {}).get("cmd") or RELATORIO_PADRAO).replace("{json}", f'"{rel}"')
    p = subprocess.run(cmd, shell=True, cwd=raiz, capture_output=True, text=True, check=False, timeout=300)
    docx = rel.with_suffix(".docx")
    if p.returncode != 0 or not docx.exists():
        return f"Relatório .docx: FALHOU ({mascarar((p.stdout + p.stderr).strip()[-200:])})"
    return f"Relatório .docx: {docx.relative_to(raiz)}"


def em_qa(raiz: Path, card: Card, rel_docx: Path, jira_cmd: str | None) -> tuple[Card, list[str]]:
    """Board e Jira juntos: pasta para 3-em-revisao com status em-revisao; o Jira recebe o anexo e o rótulo em-qa."""
    destino = raiz / "shared-docs" / "board" / COLUNA_QA / card.pasta.name
    if card.pasta != destino:
        destino.parent.mkdir(parents=True, exist_ok=True)
        card.pasta.rename(destino)
    arq = destino / "card.md"
    arq.write_text(definir_status(arq.read_text(encoding="utf-8"), "em-revisao"), encoding="utf-8")
    novo = Card(card.chave, destino, {**card.meta, "status": "em-revisao"}, card.titulo, card.corpo)
    if not jira_cmd:
        return novo, ["Jira: pendente (sem `jira.cmd` no harness.yaml); só o board foi movido para em-revisao"]
    p = subprocess.run(jira_cmd, shell=True, cwd=raiz, capture_output=True, text=True, check=False, timeout=300,
                       input=f"{card.chave} aprovado pelo avaliador; relatório anexado",
                       env={**os.environ, "HARNESS_CARD": card.chave, "HARNESS_ACAO": "em-qa", "HARNESS_ANEXO": str(rel_docx)})
    if p.returncode == 0:  # a liberação (T07) só confia em anexo que o Jira confirmou
        arq.write_text(definir_meta(arq.read_text(encoding="utf-8"), "relatorio_anexado", json.dumps(str(rel_docx.name))), encoding="utf-8")
    return novo, [f"Jira: {'anexo + rótulo em-qa' if p.returncode == 0 else 'FALHOU: ' + mascarar(p.stderr.strip()[-200:])}"]
