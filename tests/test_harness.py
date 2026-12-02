"""LST-70: harness de desenvolvimento. A costura de teste é a linha de comando (`python -m harness ...`),
rodada num repositório temporário com card, memória, agentes, skills e Caixa falsos."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ_PROJETO = Path(__file__).resolve().parent.parent


def _escrever(raiz: Path, caminho: str, texto: str) -> None:
    arq = raiz / caminho
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(texto, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    _escrever(r, "shared-docs/board/1-a-fazer/LST-99-grafico-no-portal/card.md", """---
chave: LST-99
jira: https://exemplo/LST-99
secao: NUC
status: a-fazer
especialista: engenheiro-frontend
---

# Mostrar o gráfico de barras na tela do portal

**Por quê:** o dono quer ver o ranking na tela da demanda. Card no Jira e no board, critério de aceite.

## Critérios de aceite

- [ ] Tela do portal mostra as barras em 375px e 1440px
- [ ] Nenhuma função repetida no app.js
""")
    _escrever(r, "docs/memory/README.md", "# docs/memory\n\n- [portal-app-js](portal-app-js.md) — app.js sem módulos\n")
    _escrever(r, "docs/memory/portal-app-js.md", """---
type: armadilha
description: "app.js do portal não tem módulos: função com o mesmo nome apaga a outra"
---

# app.js sem módulos

Duas funções com o mesmo nome no portal: a segunda apaga a primeira.
""")
    _escrever(r, "docs/memory/oauth-refresh.md", """---
type: armadilha
description: "refresh_token rotativo do OAuth precisa ir ao cofre na hora"
---

# OAuth

Gravar o refresh token no cofre.
""")
    _escrever(r, ".claude/agents/engenheiro-frontend.md", "---\nname: engenheiro-frontend\ndescription: Especialista no portal (lastro/web) e no site. Use para cards de tela, fluxo, acessibilidade e responsividade.\n---\n\nTexto.\n")
    _escrever(r, ".claude/agents/engenheiro-backend.md", "---\nname: engenheiro-backend\ndescription: Especialista em Python/FastAPI. Use para cards de API, autenticação e tenant.\n---\n\nTexto.\n")
    _escrever(r, ".claude/skills/qa-secao/SKILL.md", "---\nname: qa-secao\ndescription: \"QA de uma seção: confere cada critério de aceite com evidência própria (Playwright na tela).\"\n---\n\nTexto.\n")
    _escrever(r, ".claude/skills/prototype/SKILL.md", "---\nname: prototype\ndescription: \"Protótipo descartável para explorar como a tela deve ficar.\"\n---\n\nTexto.\n")
    _escrever(r, ".claude/skills/to-spec/SKILL.md", "---\nname: to-spec\ndescription: \"Turn the conversation into a spec.\"\n---\n\nTexto.\n")
    _escrever(r, "docs/agents/secoes.yaml", """NUC:
  epico: LST-1
  nome: Núcleo de agentes
  especialistas: [engenheiro-backend, engenheiro-frontend]
  verificacao: ["uv run pytest -q", "QA do portal em 375px e 1440px (Playwright)"]
""")
    _escrever(r, "caixa/global/metodos/conferencia-card-x-tabela.md", """---
name: conferencia-card-x-tabela
description: "Conferir o número do cartão contra a tabela antes de entregar o gráfico"
type: metodo
---

# Conferência

O gráfico de barras e o cartão precisam bater com a tabela.
""")
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    subprocess.run(["git", "-C", str(r), "remote", "add", "origin", "https://usuario:ghp_SEGREDOFALSO1234567890@github.com/exemplo/repo.git"], check=True)
    return r


def harness(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(RAIZ_PROJETO)}
    return subprocess.run([sys.executable, "-m", "harness", "--raiz", str(repo), *args], capture_output=True, text=True, env=env, cwd=repo, check=False)


def test_rotear_escolhe_agente_skills_notas_e_verificacoes(repo: Path):
    r = harness(repo, "rotear", "LST-99")
    assert r.returncode == 0, r.stderr
    rota = json.loads((repo / "shared-docs/board/1-a-fazer/LST-99-grafico-no-portal/rota.json").read_text(encoding="utf-8"))
    assert rota["card"] == "LST-99" and rota["secao"] == "NUC"
    assert rota["agente"]["nome"] == "engenheiro-frontend"
    assert "engenheiro-backend" in [a["nome"] for a in rota["agentes_alternativos"]]
    assert rota["skills"][0]["nome"] == "prototype"  # ranqueadas: só as de domínio
    assert "qa-secao" in rota["fluxo"] and "qa-secao" not in [x["nome"] for x in rota["skills"]]  # as do método valem sempre
    assert rota["memoria"][0]["nota"] == "portal-app-js.md"
    assert all(n["nota"] != "oauth-refresh.md" for n in rota["memoria"])  # não casa com o card
    assert rota["caixa"][0]["nota"].endswith("conferencia-card-x-tabela.md")
    assert rota["verificacoes"] == ["uv run pytest -q", "QA do portal em 375px e 1440px (Playwright)"]
    assert rota["lacunas"] == []
    assert "engenheiro-frontend" in r.stdout and "portal-app-js.md" in r.stdout


def test_rotear_e_deterministico_e_sem_segredo(repo: Path):
    harness(repo, "rotear", "LST-99")
    arq = repo / "shared-docs/board/1-a-fazer/LST-99-grafico-no-portal/rota.json"
    primeira = arq.read_text(encoding="utf-8")
    harness(repo, "rotear", "LST-99")
    assert arq.read_text(encoding="utf-8") == primeira
    assert "ghp_" not in primeira and "SEGREDO" not in primeira
    assert json.loads(primeira)["conta"]["github"] == "https://github.com/exemplo/repo.git"  # regra 7: conta conferida, sem credencial


def test_rotear_avisa_lacuna_quando_nada_casa(repo: Path):
    _escrever(repo, "shared-docs/board/0-backlog/LST-98-xyz/card.md",
              "---\nchave: LST-98\nsecao: NUC\n---\n\n# Zebrar quokkas\n\n## Critérios de aceite\n\n- [ ] quokka zebrada\n")
    r = harness(repo, "rotear", "LST-98")
    assert r.returncode == 0, r.stderr
    rota = json.loads((repo / "shared-docs/board/0-backlog/LST-98-xyz/rota.json").read_text(encoding="utf-8"))
    assert set(rota["lacunas"]) == {"memoria", "caixa"}
    assert "lacuna" in r.stdout.lower()


def test_rotear_card_inexistente_falha_claro(repo: Path):
    r = harness(repo, "rotear", "LST-12345")
    assert r.returncode != 0 and "LST-12345" in r.stderr


def test_palavras_de_processo_nao_puxam_notas(repo: Path):
    """'card', 'Jira', 'board' estão em todo card: não podem decidir a rota."""
    _escrever(repo, "docs/memory/card-no-jira.md", "---\ntype: processo\ndescription: \"Card no Jira só existe com espelho no board\"\n---\n\n# Card\n\nJira e board juntos.\n")
    harness(repo, "rotear", "LST-99")
    rota = json.loads((repo / "shared-docs/board/1-a-fazer/LST-99-grafico-no-portal/rota.json").read_text(encoding="utf-8"))
    assert "card-no-jira.md" not in [n["nota"] for n in rota["memoria"]]
