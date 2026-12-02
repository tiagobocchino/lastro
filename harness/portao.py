"""Portão do card (T03): o único juiz de `passa`. Determinístico, sem LLM.

Roda as checagens gerais do `harness.yaml` e a prova de cada critério, escreve `PASS|FAIL <checagem>: <motivo>`
e atualiza `criterios.json`. Uma prova que passa zera `tentativas`; uma que falha soma (o laço conta falhas seguidas).
Integridade: mudar ou apagar teste que já existe na base, ou o próprio harness, é FAIL, salvo `pode_alterar:` no card.
"""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .card import Card
from .planejar import ARQUIVO

PADRAO = {"base": "main", "portao": {"checagens": [{"nome": "pytest", "cmd": "uv run pytest -q"}], "tempo_max_s": 900}}
PROTEGIDOS = ("tests/*", "harness/*", "harness.yaml")
SEGREDOS = re.compile(r"AIza[0-9A-Za-z_-]{10,}|gh[pousr]_[0-9A-Za-z]{10,}|sk-[0-9A-Za-z_-]{10,}|sb_secret_[0-9A-Za-z_-]+"
                      r"|eyJ[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]+\.[0-9A-Za-z_-]+|(?i:(?:senha|password|token|secret)\s*[=:]\s*)\S+")


class SemPlano(LookupError):
    pass


def mascarar(texto: str) -> str:
    return SEGREDOS.sub("[segredo]", texto)


def config(raiz: Path) -> dict:
    arq = raiz / "harness.yaml"
    dados = yaml.safe_load(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    return {**PADRAO, **(dados or {}), "portao": {**PADRAO["portao"], **((dados or {}).get("portao") or {})}}


def _git(raiz: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=False).stdout


def alterados(raiz: Path, base: str) -> list[tuple[str, str]]:
    """(status, caminho) de tudo que difere da base, commitado ou não (A, M, D; renomeado conta como D do antigo)."""
    saida = []
    for linha in _git(raiz, "diff", "--name-status", "-M", base).splitlines():
        partes = linha.split("\t")
        if partes[0].startswith("R"):
            saida += [("D", partes[1]), ("A", partes[2])]
        elif len(partes) >= 2:
            saida.append((partes[0][0], partes[1]))
    saida += [("A", l) for l in _git(raiz, "ls-files", "--others", "--exclude-standard").splitlines()]
    return saida


@dataclass
class Resultado:
    linhas: list[str] = field(default_factory=list)
    ok: bool = True

    def registrar(self, passou: bool, nome: str, motivo: str) -> None:
        self.ok &= passou
        self.linhas.append(f"{'PASS' if passou else 'FAIL'} {nome}: {motivo}")


def _rodar(raiz: Path, cmd: str, tempo: int) -> tuple[bool, str]:
    try:
        p = subprocess.run(cmd, shell=True, cwd=raiz, capture_output=True, text=True, timeout=tempo, check=False)
    except subprocess.TimeoutExpired:
        return False, f"passou de {tempo}s"
    saida = " ".join((p.stdout + "\n" + p.stderr).split())
    return p.returncode == 0, mascarar(saida[-300:] or f"saída {p.returncode}")


def _ordem(criterios: list[dict]) -> list[dict]:
    """Dependências antes de quem depende; num ciclo, quem sobra vai na ordem do card (e fica aguardando)."""
    feitos: list[dict] = []
    resto = list(criterios)
    while resto:
        prontos = [c for c in resto if all(d in {f["id"] for f in feitos} for d in c.get("depende_de", []))] or resto[:1]
        feitos += prontos
        resto = [c for c in resto if c not in prontos]
    return feitos


def portao(raiz: Path, card: Card) -> Resultado:
    arq = card.pasta / ARQUIVO
    if not arq.exists():
        raise SemPlano(f"{card.chave}: sem {ARQUIVO}; rode antes `python -m harness planejar {card.chave}`")
    cfg = config(raiz)
    tempo = int(cfg["portao"]["tempo_max_s"])
    res = Resultado()

    liberados = list(card.meta.get("pode_alterar") or [])
    mudados = alterados(raiz, cfg["base"])
    py = sorted(c for s, c in mudados if s != "D" and c.endswith(".py"))
    violados = sorted(c for s, c in mudados if s in "MD" and any(fnmatch.fnmatch(c, g) for g in PROTEGIDOS)
                      and not any(fnmatch.fnmatch(c, g) for g in liberados))
    res.registrar(not violados, "integridade", f"alterou o que julga a mudança: {', '.join(violados)}" if violados
                  else "nenhum teste existente nem o harness foram alterados")

    for chk in cfg["portao"]["checagens"]:
        cmd = chk["cmd"]
        if "{alterados_py}" in cmd:
            if not py:
                res.registrar(True, chk["nome"], "nenhum .py alterado")
                continue
            cmd = cmd.replace("{alterados_py}", " ".join(py))
        passou, motivo = _rodar(raiz, cmd, tempo)
        res.registrar(passou, chk["nome"], motivo)

    criterios = json.loads(arq.read_text(encoding="utf-8"))
    for c in _ordem(criterios):
        pendentes = [d for d in c.get("depende_de", []) if not next(x for x in criterios if x["id"] == d)["passa"]]
        if pendentes:  # sem rodar e sem contar tentativa: a falha é de quem ele espera
            c["passa"] = False
            c["ultimo_motivo"] = f"aguarda {', '.join(pendentes)}"
            res.registrar(False, c["id"], c["ultimo_motivo"])
            continue
        passou, motivo = _rodar(raiz, c["prova"], tempo)
        c["passa"] = passou
        c["tentativas"] = 0 if passou else c.get("tentativas", 0) + 1
        c["ultimo_motivo"] = None if passou else motivo
        res.registrar(passou, c["id"], motivo if not passou else c["texto"])
    res.linhas[-len(criterios):] = sorted(res.linhas[-len(criterios):], key=lambda l: l.split()[1])
    arq.write_text(json.dumps(criterios, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res
