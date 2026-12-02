"""Laço do card (T04): uma volta por critério, construtor de contexto novo, portão como juiz, branch `LST-n`.

Cada volta escolhe o primeiro critério sem PASS cujas dependências já passaram, monta o prompt a partir de
`rota.json`, do critério e do fim de `progresso.md`, chama o construtor (padrão `claude -p`, trocável no
`harness.yaml`), roda o portão, grava uma linha em `progresso.md` e commita na branch do card, nunca na base.

Para em: tudo PASS (em-qa-pronto, sai 0); ou bloqueado (sai 1) por teto de voltas, falhas seguidas no mesmo
critério, volta sem progresso (diff vazio e a mesma falha de antes), integridade violada ou checagens gerais
vermelhas com todos os critérios em PASS. Bloqueado marca o card (`bloqueado:` no frontmatter + seção) e avisa o Jira.
Para retomar: resolver o motivo, tirar `bloqueado:` do card e rodar de novo; o progresso continua do disco.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .card import Card, abrir
from .planejar import ARQUIVO, planejar
from .portao import _git, config, mascarar, portao
from .rotear import rotear

PROGRESSO = "progresso.md"
ESTADO = ("rota.json", ARQUIVO, PROGRESSO)  # escritos pelo próprio harness: não contam como diff do construtor
LACO_PADRAO = {"voltas_max": 8, "falhas_max": 3}
CONSTRUTOR_PADRAO = "claude -p --output-format json --permission-mode acceptEdits"
CABECALHO = "| hora | volta | critério | agente | resultado | tokens | duração |\n|---|---|---|---|---|---|---|\n"
LINHA = re.compile(r"^\| \d{4}-\d\d-\d\d")


class LacoRecusado(RuntimeError):
    pass


@dataclass
class Fim:
    situacao: str  # "em-qa-pronto" | "bloqueado"
    motivo: str
    voltas: int
    avisos: list[str]

    def resumo(self) -> str:
        return "\n".join([f"{self.situacao.upper()}: {self.motivo} ({self.voltas} voltas no total)", *self.avisos])


def _sujos(raiz: Path) -> list[str]:
    """Caminhos alterados ou novos fora do estado do harness."""
    saida = []
    for linha in _git(raiz, "status", "--porcelain", "--untracked-files=all").splitlines():
        caminho = linha[3:].split(" -> ")[-1].strip('"')
        if Path(caminho).name not in ESTADO:
            saida.append(caminho)
    return saida


def _branch(raiz: Path) -> str:
    return _git(raiz, "rev-parse", "--abbrev-ref", "HEAD").strip()


def _entrar_na_branch(raiz: Path, chave: str, base: str) -> None:
    atual = _branch(raiz)
    if atual == chave:
        return
    if _sujos(raiz):
        raise LacoRecusado(f"há alterações não commitadas em {atual}; commite ou guarde antes de o laço trocar para {chave}")
    existe = bool(_git(raiz, "rev-parse", "--verify", "--quiet", f"refs/heads/{chave}").strip())
    args = ("checkout", "-q", chave) if existe else ("checkout", "-q", "-b", chave, base)
    p = subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, check=False)
    if p.returncode != 0 or _branch(raiz) != chave:
        raise LacoRecusado(f"não consegui entrar na branch {chave}: {p.stderr.strip()}")


def _commitar(raiz: Path, chave: str, base: str, mensagem: str) -> None:
    atual = _branch(raiz)
    if atual != chave or atual == base:  # regra do card: o laço nunca escreve na base
        raise LacoRecusado(f"commit recusado: branch atual {atual}, esperada {chave}")
    subprocess.run(["git", "-C", str(raiz), "add", "-A"], check=True, capture_output=True)
    if subprocess.run(["git", "-C", str(raiz), "diff", "--cached", "--quiet"], check=False).returncode != 0:
        subprocess.run(["git", "-C", str(raiz), "-c", "user.name=harness", "-c", "user.email=harness@lastro.local",
                        "commit", "-q", "-m", mensagem], check=True, capture_output=True)


def _voltas(arq: Path) -> int:
    return sum(1 for l in arq.read_text(encoding="utf-8").splitlines() if LINHA.match(l)) if arq.exists() else 0


def _registrar(arq: Path, card: Card, **campos: str) -> None:
    if not arq.exists():
        arq.write_text(f"# Progresso do {card.chave}\n\nUma linha por volta do laço do harness.\n\n{CABECALHO}", encoding="utf-8")
    valores = [campos[k] for k in ("hora", "volta", "criterio", "agente", "resultado", "tokens", "duracao")]
    linha = "| " + " | ".join(mascarar(v).replace("|", "/").replace("\n", " ") for v in valores) + " |\n"
    with arq.open("a", encoding="utf-8") as f:
        f.write(linha)


def _proximo(criterios: list[dict]) -> dict | None:
    passados = {c["id"] for c in criterios if c["passa"]}
    return next((c for c in criterios if not c["passa"] and set(c.get("depende_de", [])) <= passados), None)


def _prompt(card: Card, rota: dict, crit: dict, progresso: Path) -> str:
    fim = progresso.read_text(encoding="utf-8").splitlines()[-6:] if progresso.exists() else []
    agente = (rota.get("agente") or {}).get("nome")
    lista = lambda xs, k: ", ".join(x[k] for x in xs) or "(nenhuma)"
    return "\n".join([
        f"Card {card.chave}: {card.titulo}",
        f"Atue como o agente `{agente}` (.claude/agents/{agente}.md)." if agente else "Nenhum agente indicado pela rota.",
        f"Skills de domínio: {lista(rota.get('skills', []), 'nome')}. Fluxo: {', '.join(rota.get('fluxo', []))}.",
        f"Leia antes, e só estas: memória {lista(rota.get('memoria', []), 'nota')}; Caixa {lista(rota.get('caixa', []), 'nota')}.",
        "",
        f"Trabalhe SÓ o critério {crit['id']}: {crit['texto']}",
        f"Ele está pronto quando este comando sair 0: {crit['prova']}",
        f"Última falha: {crit['ultimo_motivo']}" if crit.get("ultimo_motivo") else "Ainda não foi tentado.",
        "",
        "Regras: não altere testes que já existem, nem harness/ ou harness.yaml; não commite (o harness commita);",
        "não apague tabelas nem dados; não escreva token, senha ou chave em arquivo. O portão julga, não você.",
        "Leia `git log` da branch e o fim do progresso para continuar de onde a volta anterior parou:",
        *fim,
    ])


def _tokens(saida: str) -> str:
    try:
        uso = json.loads(saida).get("usage") or {}
    except (ValueError, AttributeError):
        return "-"
    total = sum(int(uso.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return str(total) if total else "-"


def _construir(raiz: Path, cmd: str, prompt: str, env: dict, tempo: int) -> str:
    try:
        p = subprocess.run(cmd, shell=True, cwd=raiz, input=prompt, capture_output=True, text=True, timeout=tempo,
                           env={**os.environ, **env}, check=False)
    except subprocess.TimeoutExpired:
        return ""
    return p.stdout


def _bloquear(raiz: Path, card: Card, motivo: str, jira_cmd: str | None) -> list[str]:
    """Board e Jira juntos: frontmatter `bloqueado:` + seção no card; o Jira recebe o rótulo pelo comando configurado."""
    motivo = mascarar(motivo)
    arq = card.pasta / "card.md"
    texto = arq.read_text(encoding="utf-8")
    valor = json.dumps(motivo, ensure_ascii=False)
    if texto.startswith("---"):
        _, fm, corpo = texto.split("---", 2)
        fm = re.sub(r"^bloqueado:.*\n", "", fm, flags=re.MULTILINE)
        texto = f"---{fm.rstrip()}\nbloqueado: {valor}\n---{corpo}"
    texto = texto.rstrip() + f"\n\n## Bloqueado pelo harness ({datetime.now():%d/%m %H:%M})\n\n{motivo}\n"
    arq.write_text(texto, encoding="utf-8")
    if not jira_cmd:
        return ["Jira: pendente (sem `jira.cmd` no harness.yaml); só o board foi marcado"]
    p = subprocess.run(jira_cmd, shell=True, cwd=raiz, capture_output=True, text=True, check=False, timeout=120,
                       input=f"{card.chave} bloqueado pelo harness: {motivo}",
                       env={**os.environ, "HARNESS_CARD": card.chave, "HARNESS_ACAO": "bloqueado", "HARNESS_MOTIVO": motivo})
    return [f"Jira: {'rótulo bloqueado + comentário' if p.returncode == 0 else 'FALHOU: ' + mascarar(p.stderr.strip()[-200:])}"]


def laco(raiz: Path, chave: str) -> Fim:
    cfg = config(raiz)
    base = cfg["base"]
    regras = {**LACO_PADRAO, **(cfg.get("laco") or {})}
    construtor = (cfg.get("construtor") or {}).get("cmd") or CONSTRUTOR_PADRAO
    jira_cmd = (cfg.get("jira") or {}).get("cmd")
    tempo = int(cfg["portao"]["tempo_max_s"])

    abrir(raiz, chave)  # card inexistente falha antes de mexer na branch
    _entrar_na_branch(raiz, chave, base)
    card = abrir(raiz, chave)
    if card.meta.get("bloqueado"):
        raise LacoRecusado(f"{chave} está bloqueado: {card.meta['bloqueado']}. Resolva e tire `bloqueado:` do card para retomar.")
    rota = json.loads((card.pasta / "rota.json").read_text(encoding="utf-8")) if (card.pasta / "rota.json").exists() else rotear(raiz, chave).dados
    if not (card.pasta / ARQUIVO).exists():
        planejar(card)
    progresso = card.pasta / PROGRESSO
    agente = (rota.get("agente") or {}).get("nome") or "-"

    def parar(motivo: str) -> Fim:
        avisos = _bloquear(raiz, card, motivo, jira_cmd)
        _commitar(raiz, chave, base, f"{chave}: bloqueado pelo harness")
        return Fim("bloqueado", mascarar(motivo), _voltas(progresso), avisos)

    while True:
        criterios = json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8"))
        crit = _proximo(criterios)
        if crit is None:
            if all(c["passa"] for c in criterios):
                return Fim("em-qa-pronto", "todos os critérios em PASS no portão", _voltas(progresso), [])
            return parar("nenhum critério pode andar: as dependências que faltam não passam (ciclo ou critério travado)")
        volta = _voltas(progresso) + 1
        if volta > regras["voltas_max"]:
            return parar(f"teto de {regras['voltas_max']} voltas atingido; falta {crit['id']}: {crit['texto']}")

        antes = crit.get("ultimo_motivo")
        inicio = time.monotonic()
        saida = _construir(raiz, construtor, _prompt(card, rota, crit, progresso),
                           {"HARNESS_CARD": chave, "HARNESS_CRITERIO": crit["id"], "HARNESS_VOLTA": str(volta)}, tempo)
        mudou = bool(_sujos(raiz))
        res = portao(raiz, card)
        depois = next(c for c in json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8")) if c["id"] == crit["id"])
        gerais = [l for l in res.linhas if not re.match(r"^(PASS|FAIL) C\d+:", l)]
        gerais_ok = all(l.startswith("PASS") for l in gerais)
        passou = depois["passa"] and gerais_ok
        _registrar(progresso, card, hora=f"{datetime.now():%Y-%m-%d %H:%M}", volta=str(volta), criterio=crit["id"], agente=agente,
                   resultado="PASS" if passou else f"FAIL: {next((l for l in res.linhas if l.startswith('FAIL')), '')[:160]}",
                   tokens=_tokens(saida), duracao=f"{time.monotonic() - inicio:.0f}s")
        _commitar(raiz, chave, base, f"{chave} volta {volta} {crit['id']}: {'PASS' if passou else 'FAIL'}")

        violada = next((l for l in gerais if l.startswith("FAIL integridade")), None)
        if violada:
            return parar(f"construtor mexeu no que julga a mudança ({violada.split(': ', 1)[1]})")
        if depois["tentativas"] >= regras["falhas_max"]:
            return parar(f"{crit['id']} falhou {depois['tentativas']} vezes seguidas: {depois['ultimo_motivo']}")
        if not depois["passa"] and not mudou and antes is not None and depois["ultimo_motivo"] == antes:
            return parar(f"volta sem progresso em {crit['id']}: nada mudou e a falha é a mesma ({antes})")
        if depois["passa"] and not gerais_ok and all(c["passa"] for c in json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8"))):
            return parar(f"todos os critérios passam, mas as checagens gerais falham: {'; '.join(l for l in gerais if l.startswith('FAIL'))}")
