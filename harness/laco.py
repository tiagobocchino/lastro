"""Laço do card (T04 e T05): uma volta por critério, construtor de contexto novo, portão como juiz, branch `LST-n`.

Critérios independentes (dependências já em PASS) rodam juntos, até `laco.paralelo` (padrão 3), cada um num
worktree solto em `.git/harness-worktrees/`; só o que passou no portão de lá entra na branch do card (merge).

Cada volta escolhe o primeiro critério sem PASS cujas dependências já passaram, monta o prompt a partir de
`rota.json`, do critério e do fim de `progresso.md`, chama o construtor (padrão `claude -p`, trocável no
`harness.yaml`), roda o portão, grava uma linha em `progresso.md` e commita na branch do card, nunca na base.

Para em: tudo PASS e avaliador aprovou (em-qa, sai 0; reprovou devolve critérios e o laço segue); ou bloqueado (sai 1) por teto de voltas, falhas seguidas no mesmo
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
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .avaliar import avaliar, em_qa, pasta_testes
from .card import Card, abrir, definir_status
from .planejar import ARQUIVO, planejar
from .portao import _git, config, mascarar, portao
from .rotear import rotear

PROGRESSO = "progresso.md"
ESTADO = ("rota.json", ARQUIVO, PROGRESSO)  # escritos pelo próprio harness: não contam como diff do construtor
LACO_PADRAO = {"voltas_max": 8, "falhas_max": 3, "paralelo": 3}
CONSTRUTOR_PADRAO = "claude -p --output-format json --permission-mode acceptEdits"
CABECALHO = "| hora | volta | critério | agente | resultado | tokens | duração |\n|---|---|---|---|---|---|---|\n"
COLUNA_BLOQUEADO = "4-bloqueado"
COLUNA_ANDAMENTO = "2-em-andamento"
LINHA = re.compile(r"^\| \d{4}-\d\d-\d\d")


class LacoRecusado(RuntimeError):
    pass


@dataclass
class Fim:
    situacao: str  # "em-qa" | "bloqueado"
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


def _prontos(criterios: list[dict]) -> list[dict]:
    """Critérios sem PASS cujas dependências já passaram, na ordem do card: podem rodar juntos."""
    passados = {c["id"] for c in criterios if c["passa"]}
    return [c for c in criterios if not c["passa"] and set(c.get("depende_de", [])) <= passados]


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
    cmd = cmd.replace("{agente}", env.get("HARNESS_AGENTE") or "general-purpose")  # `claude --agent {agente}`
    try:
        p = subprocess.run(cmd, shell=True, cwd=raiz, input=prompt, capture_output=True, text=True, timeout=tempo,
                           env={**os.environ, **env}, check=False)
    except subprocess.TimeoutExpired:
        return ""
    return p.stdout


def _env(card: Card, crit: dict, volta: int, rota: dict | None = None) -> dict:
    agente = ((rota or {}).get("agente") or {}).get("nome") or ""
    return {"HARNESS_CARD": card.chave, "HARNESS_CRITERIO": crit["id"], "HARNESS_VOLTA": str(volta), "HARNESS_AGENTE": agente}


def _volta_local(raiz: Path, card: Card, rota: dict, crit: dict, progresso: Path, construtor: str, tempo: int) -> dict:
    """Um critério só: o construtor trabalha direto no checkout da branch do card."""
    inicio = time.monotonic()
    saida = _construir(raiz, construtor, _prompt(card, rota, crit, progresso), _env(card, crit, _voltas(progresso) + 1, rota), tempo)
    mudou = bool(_sujos(raiz))
    res = portao(raiz, card)
    return {"crit": crit, "res": res, "mudou": mudou, "tokens": _tokens(saida), "duracao": f"{time.monotonic() - inicio:.0f}s"}


def _no_worktree(raiz: Path, pasta: Path, card: Card, rota: dict, crit: dict, progresso: Path, construtor: str,
                 tempo: int, volta: int) -> dict:
    """Constrói e julga um critério num worktree solto (sem branch). Devolve o commit só se passou no portão de lá."""
    inicio = time.monotonic()
    sub = subprocess.run(["git", "-C", str(raiz), "worktree", "add", "-q", "--detach", str(pasta), "HEAD"],
                         capture_output=True, text=True, check=False)
    if sub.returncode != 0:
        return {"crit": crit, "mudou": False, "tokens": "-", "duracao": "0s", "entrou": False,
                "motivo": f"worktree não abriu: {sub.stderr.strip()[-160:]}"}
    rel = card.pasta.relative_to(raiz)
    for nome in ("rota.json", ARQUIVO):  # estado do harness não é versionado: o worktree recebe uma cópia
        if (card.pasta / nome).exists():
            (pasta / rel / nome).write_text((card.pasta / nome).read_text(encoding="utf-8"), encoding="utf-8")
    saida = _construir(pasta, construtor, _prompt(card, rota, crit, progresso), _env(card, crit, volta, rota), tempo)
    mudou = bool(_sujos(pasta))
    res = portao(pasta, abrir(pasta, card.chave))
    meu = next(c for c in json.loads((pasta / rel / ARQUIVO).read_text(encoding="utf-8")) if c["id"] == crit["id"])
    gerais = [l for l in res.linhas if not re.match(r"^(PASS|FAIL) C\d+:", l)]
    volta_dict = {"crit": crit, "mudou": mudou, "tokens": _tokens(saida), "duracao": f"{time.monotonic() - inicio:.0f}s",
                  "violada": next((l for l in gerais if l.startswith("FAIL integridade")), None)}
    if not (meu["passa"] and all(l.startswith("PASS") for l in gerais)):
        return {**volta_dict, "entrou": False, "motivo": next((l for l in res.linhas if l.startswith("FAIL")), "")}
    subprocess.run(["git", "-C", str(pasta), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(pasta), "reset", "-q", "--", *[str(rel / n) for n in ESTADO]], check=False, capture_output=True)
    subprocess.run(["git", "-C", str(pasta), "-c", "user.name=harness", "-c", "user.email=harness@lastro.local",
                    "commit", "-q", "-m", f"{card.chave} {crit['id']} (worktree)"], check=False, capture_output=True)
    return {**volta_dict, "commit": _git(pasta, "rev-parse", "HEAD").strip()}


def _rodada_paralela(raiz: Path, card: Card, rota: dict, lote: list[dict], progresso: Path, construtor: str, tempo: int) -> list[dict]:
    """Até `paralelo` critérios ao mesmo tempo, cada um no seu worktree; só o que passou lá entra na branch do card."""
    casa = Path(_git(raiz, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / "harness-worktrees"
    pastas = {c["id"]: casa / f"{card.chave}-{c['id']}" for c in lote}
    for pasta in pastas.values():  # sobra de uma rodada interrompida
        _remover_worktree(raiz, pasta)
    primeira = _voltas(progresso) + 1
    try:
        with ThreadPoolExecutor(max_workers=len(lote)) as ex:
            futuros = [ex.submit(_no_worktree, raiz, pastas[c["id"]], card, rota, c, progresso, construtor, tempo, primeira + i)
                       for i, c in enumerate(lote)]
            voltas = [f.result() for f in futuros]
    finally:
        for pasta in pastas.values():
            _remover_worktree(raiz, pasta)
    for v in voltas:  # um por vez, na ordem do card; conflito não entra
        if not v.get("commit"):
            v.setdefault("entrou", False)
            continue
        m = subprocess.run(["git", "-C", str(raiz), "-c", "user.name=harness", "-c", "user.email=harness@lastro.local",
                            "merge", "-q", "--no-ff", "-m", f"{card.chave}: junta {v['crit']['id']} do worktree", v["commit"]],
                           capture_output=True, text=True, check=False)
        v["entrou"] = m.returncode == 0
        if not v["entrou"]:
            subprocess.run(["git", "-C", str(raiz), "merge", "--abort"], capture_output=True, check=False)
            v["motivo"] = f"conflito ao juntar na branch do card: {(m.stdout + m.stderr).strip()[-160:]}"
    return voltas


def _remover_worktree(raiz: Path, pasta: Path) -> None:
    """Só a pasta temporária que o próprio laço criou dentro de .git/; nenhuma branch é criada nem apagada."""
    if pasta.exists():
        subprocess.run(["git", "-C", str(raiz), "worktree", "remove", "--force", str(pasta)], capture_output=True, check=False)
    subprocess.run(["git", "-C", str(raiz), "worktree", "prune"], capture_output=True, check=False)


def _mover(raiz: Path, card: Card, coluna: str) -> Path:
    destino = raiz / "shared-docs" / "board" / coluna / card.pasta.name
    if card.pasta != destino:
        destino.parent.mkdir(parents=True, exist_ok=True)
        card.pasta.rename(destino)
    return destino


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
    arq.write_text(definir_status(texto, "bloqueado"), encoding="utf-8")
    _mover(raiz, card, COLUNA_BLOQUEADO)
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
    if card.pasta.parent.name in (COLUNA_BLOQUEADO, "0-backlog", "1-a-fazer"):  # desbloqueado ou começando: volta ao andamento
        destino = _mover(raiz, card, COLUNA_ANDAMENTO)
        (destino / "card.md").write_text(definir_status((destino / "card.md").read_text(encoding="utf-8"), "em-andamento"), encoding="utf-8")
        card = abrir(raiz, chave)
    rota = json.loads((card.pasta / "rota.json").read_text(encoding="utf-8")) if (card.pasta / "rota.json").exists() else rotear(raiz, chave).dados
    if not (card.pasta / ARQUIVO).exists():
        planejar(card)
    progresso = card.pasta / PROGRESSO
    agente = (rota.get("agente") or {}).get("nome") or "-"

    def parar(motivo: str) -> Fim:
        voltas = _voltas(progresso)
        avisos = _bloquear(raiz, card, motivo, jira_cmd)
        _commitar(raiz, chave, base, f"{chave}: bloqueado pelo harness")
        return Fim("bloqueado", mascarar(motivo), voltas, avisos)

    while True:
        criterios = json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8"))
        prontos = _prontos(criterios)
        if not prontos:
            if all(c["passa"] for c in criterios):  # portão verde: o avaliador de contexto novo decide
                aval = avaliar(raiz, card)
                if aval.erro:
                    return parar(aval.erro)
                if not aval.aprovado:
                    _commitar(raiz, chave, base, f"{chave}: avaliador {aval.motivo}; devolvidos {', '.join(aval.devolvidos)}")
                    criterios = json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8"))
                    cheio = next((c for c in criterios if c.get("devolucoes", 0) >= regras["falhas_max"]), None)
                    if cheio:
                        return parar(f"{cheio['id']} devolvido {cheio['devolucoes']} vezes pelo avaliador: {cheio['ultimo_motivo']}")
                    continue
                voltas = _voltas(progresso)
                card, avisos = em_qa(raiz, card, pasta_testes(raiz, chave) / "relatorio.docx", jira_cmd)
                _commitar(raiz, chave, base, f"{chave}: aprovado pelo avaliador, em-qa")
                return Fim("em-qa", aval.motivo, voltas, aval.avisos + avisos)
            return parar("nenhum critério pode andar: as dependências que faltam não passam (ciclo ou critério travado)")
        sobra = regras["voltas_max"] - _voltas(progresso)
        if sobra <= 0:
            return parar(f"teto de {regras['voltas_max']} voltas atingido; falta {prontos[0]['id']}: {prontos[0]['texto']}")
        lote = prontos[:min(int(regras["paralelo"]), sobra)]
        antes = {c["id"]: c.get("ultimo_motivo") for c in lote}
        if len(lote) == 1:
            voltas = [_volta_local(raiz, card, rota, lote[0], progresso, construtor, tempo)]
        else:
            voltas = _rodada_paralela(raiz, card, rota, lote, progresso, construtor, tempo)
        res = portao(raiz, card) if len(lote) > 1 else voltas[0]["res"]  # na branch do card, o portão é o juiz final
        criterios = json.loads((card.pasta / ARQUIVO).read_text(encoding="utf-8"))
        gerais = [l for l in res.linhas if not re.match(r"^(PASS|FAIL) C\d+:", l)]
        gerais_ok = all(l.startswith("PASS") for l in gerais)
        for v in voltas:
            depois = next(c for c in criterios if c["id"] == v["crit"]["id"])
            v["passou"] = depois["passa"] and gerais_ok and v.get("entrou", True)
            motivo = v.get("motivo") or next((l for l in res.linhas if l.startswith("FAIL")), "")
            _registrar(progresso, card, hora=f"{datetime.now():%Y-%m-%d %H:%M:%S}", volta=str(_voltas(progresso) + 1),
                       criterio=v["crit"]["id"], agente=agente, resultado="PASS" if v["passou"] else f"FAIL: {motivo[:160]}",
                       tokens=v["tokens"], duracao=v["duracao"])
        ids = ", ".join(v["crit"]["id"] for v in voltas)
        _commitar(raiz, chave, base, f"{chave} volta {_voltas(progresso)} {ids}: {'PASS' if all(v['passou'] for v in voltas) else 'FAIL'}")

        violada = next((l for l in gerais if l.startswith("FAIL integridade")), None) or next(
            (v["violada"] for v in voltas if v.get("violada")), None)
        if violada:
            return parar(f"construtor mexeu no que julga a mudança ({violada.split(': ', 1)[1]})")
        estourou = next((c for c in criterios if c["id"] in antes and c["tentativas"] >= regras["falhas_max"]), None)
        if estourou:
            return parar(f"{estourou['id']} falhou {estourou['tentativas']} vezes seguidas: {estourou['ultimo_motivo']}")
        parados = [c for c in criterios if c["id"] in antes and not c["passa"] and antes[c["id"]] is not None
                   and c["ultimo_motivo"] == antes[c["id"]] and not next(v for v in voltas if v["crit"]["id"] == c["id"])["mudou"]]
        if parados and len(parados) == len(voltas):
            return parar(f"volta sem progresso em {', '.join(c['id'] for c in parados)}: nada mudou e a falha é a mesma ({parados[0]['ultimo_motivo']})")
        if not gerais_ok and all(c["passa"] for c in criterios):
            return parar(f"todos os critérios passam, mas as checagens gerais falham: {'; '.join(l for l in gerais if l.startswith('FAIL'))}")
