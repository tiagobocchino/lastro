"""Comando `jira.cmd` real do harness (T08): fala com o Jira Cloud pela API REST.

Uso no harness.yaml:  jira: {cmd: "uv run python -m harness.jira_rest"}
O harness chama com HARNESS_CARD, HARNESS_ACAO (bloqueado | em-qa | aval | liberado), HARNESS_MOTIVO e, em em-qa,
HARNESS_ANEXO (o .docx); o texto do comentário vem pela entrada padrão.

Credenciais só por variável de ambiente ou pelo `.env` da raiz (fora do git): JIRA_EMAIL e JIRA_API_TOKEN.
O site vem de JIRA_SITE ou, sem ela, da skill fluxo-jira. Nunca escreva o token em arquivo versionado.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import urllib.request
import uuid
from pathlib import Path

ROTULOS = {"bloqueado": ("bloqueado", "em-qa"), "em-qa": ("em-qa", "bloqueado")}  # ação: (põe, tira)


def _dotenv(raiz: Path) -> dict[str, str]:
    arq = raiz / ".env"
    if not arq.exists():
        return {}
    saida = {}
    for linha in arq.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(JIRA_[A-Z_]+)\s*=\s*(.*)\s*$", linha)
        if m:
            saida[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return saida


def _site(raiz: Path, env: dict[str, str]) -> str:
    if env.get("JIRA_SITE"):
        return env["JIRA_SITE"].rstrip("/")
    skill = raiz / ".claude" / "skills" / "fluxo-jira" / "SKILL.md"
    m = re.search(r"site `([^`]+)`", skill.read_text(encoding="utf-8")) if skill.exists() else None
    if not m:
        raise SystemExit("jira_rest: defina JIRA_SITE (ex.: https://exemplo.atlassian.net)")
    return f"https://{m.group(1)}"


class Jira:
    def __init__(self, site: str, email: str, token: str):
        self.site = site
        self.auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()

    def _pedir(self, metodo: str, caminho: str, corpo: bytes | None = None, tipo: str = "application/json") -> bytes:
        req = urllib.request.Request(f"{self.site}{caminho}", data=corpo, method=metodo,
                                     headers={"Authorization": self.auth, "Accept": "application/json", "Content-Type": tipo,
                                              "X-Atlassian-Token": "no-check"})
        with urllib.request.urlopen(req, timeout=60) as r:  # site https do Jira ou servidor de teste
            return r.read()

    def comentar(self, chave: str, texto: str) -> None:
        paragrafos = [{"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in texto.split("\n") if p.strip()]
        corpo = {"body": {"type": "doc", "version": 1, "content": paragrafos or [{"type": "paragraph", "content": []}]}}
        self._pedir("POST", f"/rest/api/3/issue/{chave}/comment", json.dumps(corpo).encode())

    def rotulos(self, chave: str, poe: str, tira: str) -> None:
        corpo = {"update": {"labels": [{"add": poe}, {"remove": tira}]}}
        self._pedir("PUT", f"/rest/api/3/issue/{chave}", json.dumps(corpo).encode())

    def anexar(self, chave: str, arquivo: Path) -> None:
        fronteira = uuid.uuid4().hex
        corpo = (f"--{fronteira}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{arquivo.name}\"\r\n"
                 "Content-Type: application/octet-stream\r\n\r\n").encode() + arquivo.read_bytes() + f"\r\n--{fronteira}--\r\n".encode()
        self._pedir("POST", f"/rest/api/3/issue/{chave}/attachments", corpo, f"multipart/form-data; boundary={fronteira}")


def main() -> int:
    raiz = Path.cwd()
    env = {**_dotenv(raiz), **{k: v for k, v in os.environ.items() if k.startswith("JIRA_")}}
    if not env.get("JIRA_EMAIL") or not env.get("JIRA_API_TOKEN"):
        print("jira_rest: faltam JIRA_EMAIL e JIRA_API_TOKEN (variável de ambiente ou .env da raiz)", file=sys.stderr)
        return 2
    chave, acao = os.environ["HARNESS_CARD"], os.environ["HARNESS_ACAO"]
    texto = sys.stdin.read().strip() or os.environ.get("HARNESS_MOTIVO", "")
    jira = Jira(_site(raiz, env), env["JIRA_EMAIL"], env["JIRA_API_TOKEN"])
    try:
        if acao == "em-qa" and os.environ.get("HARNESS_ANEXO"):
            jira.anexar(chave, Path(os.environ["HARNESS_ANEXO"]))
        if acao in ROTULOS:
            jira.rotulos(chave, *ROTULOS[acao])
        jira.comentar(chave, f"[harness] {texto}")
    except OSError as e:  # urllib.error.URLError e HTTPError herdam de OSError
        print(f"jira_rest: {acao} falhou em {chave}: {e}", file=sys.stderr)
        return 1
    print(f"jira_rest: {acao} em {chave}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
