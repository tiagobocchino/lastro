"""Liberação do card (T07): merge da branch `LST-n` na base (deploy) só quando é seguro.

Condições, todas obrigatórias:
1. todos os critérios em PASS e o portão verde de novo, na hora;
2. relatório do avaliador com ≥ 99% dos casos executados em "passou" com evidência que existe no disco;
3. relatório anexado ao Jira (marca `relatorio_anexado:` que o avaliador grava só com o Jira confirmando);
4. guarda de risco limpa no diff base...branch, ou aval do Tiago para este diff exato (`aval: <impressão>` no card).

A guarda acusa: SQL destrutivo (DROP, DELETE FROM, TRUNCATE, ALTER ... DROP, RLS desligada), mudança de deploy ou
de variáveis (Dockerfile, render.yaml, workflows, .env*), arquivo versionado apagado e segredo no diff.
Acusou: não faz merge e pede o aval no Jira com a impressão do diff. Só o Tiago escreve `aval:` no card; se o código
mudar depois, a impressão muda e o aval deixa de valer.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .avaliar import pasta_testes
from .card import Card, abrir
from .planejar import ARQUIVO
from .portao import _git, config, mascarar, portao

MINIMO = 0.99
LIBERACAO_PADRAO = {"push": True}
SQL_DESTRUTIVO = re.compile(
    r"\bDROP\s+(?:TABLE|SCHEMA|COLUMN|POLICY|VIEW|MATERIALIZED\s+VIEW|FUNCTION|TRIGGER|DATABASE|INDEX|TYPE)\b"
    r"|\bDELETE\s+FROM\b|\bTRUNCATE\b|\bALTER\s+TABLE\b[^;\n]*\bDROP\b|\bDISABLE\s+ROW\s+LEVEL\s+SECURITY\b"
    r"|\bNO\s+FORCE\s+ROW\s+LEVEL\s+SECURITY\b",
    re.IGNORECASE,
)
# Só formatos de chave inconfundíveis: o padrão genérico do portão (senha=…) acusaria todo `senha: str` de modelo.
CHAVE = re.compile(r"AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[0-9A-Za-z]{30,}|sk-[0-9A-Za-z_-]{20,}|sb_secret_[0-9A-Za-z_-]{10,}"
                   r"|eyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]{10,}")
SEM_SQL = ("tests/*", "docs/*", "*.md", "shared-docs/*")  # texto e testes citam SQL sem executar em produção
DEPLOY = ("Dockerfile", "*/Dockerfile", ".dockerignore", "render.yaml", ".github/workflows/*", ".env*", "*/.env*")


class LiberacaoRecusada(RuntimeError):
    pass


@dataclass
class Liberacao:
    liberado: bool
    motivo: str
    acusacoes: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def cobertura(relatorio: dict, pasta: Path) -> tuple[float, int, int]:
    """(fração, aprovados com evidência, executados). "não executado" fica de fora do denominador."""
    executados = [t for t in relatorio.get("testes", []) if t.get("situacao") != "não executado"]
    bons = [t for t in executados if t.get("situacao") == "passou" and t.get("evidencia")
            and all((pasta / e).exists() for e in t["evidencia"])]
    return (len(bons) / len(executados) if executados else 0.0), len(bons), len(executados)


def guarda(raiz: Path, base: str, ref: str) -> list[str]:
    """O que no diff base...ref pede o aval do Tiago. Lista vazia: nada acusado."""
    acusa: list[str] = []
    for linha in _git(raiz, "diff", "--name-status", "-M", f"{base}...{ref}").splitlines():
        partes = linha.split("\t")
        if partes[0] == "D":
            acusa.append(f"arquivo versionado apagado: {partes[1]}")
        caminho = partes[-1]
        if any(fnmatch.fnmatch(caminho, g) for g in DEPLOY):
            acusa.append(f"deploy ou variáveis mudou: {caminho}")
    arquivo = None
    for linha in _git(raiz, "diff", "-U0", f"{base}...{ref}").splitlines():
        if linha.startswith("+++ "):
            arquivo = linha[6:] if linha.startswith("+++ b/") else None
            continue
        if not linha.startswith("+") or arquivo is None:
            continue
        texto = linha[1:]
        if not any(fnmatch.fnmatch(arquivo, g) for g in SEM_SQL):
            m = SQL_DESTRUTIVO.search(texto)
            if m:
                acusa.append(f"SQL destrutivo em {arquivo}: {m.group(0).upper()}")
        if CHAVE.search(texto):
            acusa.append(f"possível segredo em {arquivo}")
    return list(dict.fromkeys(acusa))


def impressao(raiz: Path, base: str, ref: str) -> str:
    """Hash do diff de código (sem o board): o aval vale para este diff exato; mudar o card não o invalida."""
    import hashlib

    diff = _git(raiz, "diff", f"{base}...{ref}", "--", ".", ":(exclude)shared-docs")
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()[:12]


def _avisar_jira(raiz: Path, cfg: dict, card: Card, acao: str, texto: str) -> str:
    cmd = (cfg.get("jira") or {}).get("cmd")
    if not cmd:
        return "Jira: pendente (sem `jira.cmd` no harness.yaml)"
    p = subprocess.run(cmd, shell=True, cwd=raiz, capture_output=True, text=True, check=False, timeout=120, input=mascarar(texto),
                       env={**os.environ, "HARNESS_CARD": card.chave, "HARNESS_ACAO": acao, "HARNESS_MOTIVO": mascarar(texto)})
    return f"Jira: {acao}" if p.returncode == 0 else f"Jira FALHOU: {mascarar(p.stderr.strip()[-200:])}"


def liberar(raiz: Path, chave: str) -> Liberacao:
    cfg = config(raiz)
    base = cfg["base"]
    regras = {**LIBERACAO_PADRAO, **(cfg.get("liberacao") or {})}
    if _git(raiz, "rev-parse", "--abbrev-ref", "HEAD").strip() != chave:
        raise LiberacaoRecusada(f"rode na branch {chave} (git checkout {chave})")
    from .laco import _sujos  # import tardio: laco importa avaliar

    if _sujos(raiz):
        raise LiberacaoRecusada(f"há alterações não commitadas: {', '.join(_sujos(raiz)[:5])}")
    card = abrir(raiz, chave)

    criterios = json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8")) if (card.pasta / ARQUIVO).exists() else []
    if not criterios or not all(c["passa"] for c in criterios):
        return Liberacao(False, "critérios sem PASS: rode o laço até em-qa")
    pasta = pasta_testes(raiz, chave)
    rel = pasta / "relatorio.json"
    if not rel.exists():
        return Liberacao(False, f"sem docs/testes/{chave}/relatorio.json do avaliador")
    fracao, bons, executados = cobertura(json.loads(rel.read_text(encoding="utf-8")), pasta)
    if fracao < MINIMO:
        return Liberacao(False, f"relatório com {fracao:.1%} ({bons} de {executados} casos executados passaram com evidência); "
                                f"o mínimo é {MINIMO:.0%}")
    if not card.meta.get("relatorio_anexado"):
        return Liberacao(False, "relatório não anexado ao Jira (sem `relatorio_anexado:` no card); rode o avaliador com o Jira ligado")

    res = portao(raiz, card)  # o estado do disco pode ter mudado desde a última volta: confere de novo, na hora
    if not res.ok:
        return Liberacao(False, "portão vermelho agora: " + "; ".join(l for l in res.linhas if l.startswith("FAIL"))[:300])

    acusacoes = guarda(raiz, base, chave)
    marca = impressao(raiz, base, chave)
    if acusacoes and str(card.meta.get("aval", "")) != marca:
        aviso = _avisar_jira(raiz, cfg, card, "aval", f"{chave} pede o aval do Tiago (impressão {marca}): " + "; ".join(acusacoes))
        return Liberacao(False, f"guarda de risco acusou; aguarda o aval do Tiago: `aval: {marca}` no card", acusacoes, [aviso])

    _git(raiz, "checkout", "-q", base)
    m = subprocess.run(["git", "-C", str(raiz), "-c", "user.name=harness", "-c", "user.email=harness@lastro.local", "merge",
                        "--no-ff", "-q", "-m", f"{chave}: liberado pelo harness ({fracao:.1%} no QA)", chave],
                       capture_output=True, text=True, check=False)
    if m.returncode != 0:
        subprocess.run(["git", "-C", str(raiz), "merge", "--abort"], capture_output=True, check=False)
        _git(raiz, "checkout", "-q", chave)
        return Liberacao(False, f"conflito no merge com {base}: {(m.stdout + m.stderr).strip()[-200:]}", acusacoes)
    avisos = []
    if regras["push"]:
        p = subprocess.run(["git", "-C", str(raiz), "push", "-q", "origin", base], capture_output=True, text=True, check=False)
        avisos.append(f"push de {base}: {'feito (deploy disparado)' if p.returncode == 0 else 'FALHOU: ' + mascarar(p.stderr.strip()[-200:])}")
    else:
        avisos.append(f"push desligado (liberacao.push: false): merge só local em {base}")
    avisos.append(_avisar_jira(raiz, cfg, card, "liberado", f"{chave} liberado: merge em {base} com {fracao:.1%} no QA"
                               + (f"; aval do Tiago ({marca}) para: {'; '.join(acusacoes)}" if acusacoes else "")))
    return Liberacao(True, f"merge de {chave} em {base} ({fracao:.1%} no QA)", acusacoes, avisos)
