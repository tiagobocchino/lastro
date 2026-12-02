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


# ---- T02: plano (criterios.json com prova) ----------------------------------------------------------------------------

CARD_COM_PROVAS = """---
chave: LST-97
secao: NUC
---

# Somar duas colunas

## Critérios de aceite

- [ ] A soma aparece na tela · prova: `python -c "print(1)"`
- [x] O teste unitário passa · prova: `uv run pytest -q tests/test_soma.py`
- [ ] A tela mostra o total em 375px · prova: `node qa.js 375` · depende: C01

## Fora do escopo

- [ ] isto não é critério
"""


def _plano(repo: Path, chave: str = "LST-97") -> list[dict]:
    pasta = next((repo / "shared-docs/board").glob(f"*/{chave}-*"))
    return json.loads((pasta / "criterios.json").read_text(encoding="utf-8"))


def test_planejar_gera_criterios_com_prova(repo: Path):
    _escrever(repo, "shared-docs/board/1-a-fazer/LST-97-soma/card.md", CARD_COM_PROVAS)
    r = harness(repo, "planejar", "LST-97")
    assert r.returncode == 0, r.stderr
    c = _plano(repo)
    assert [x["id"] for x in c] == ["C01", "C02", "C03"]
    assert c[0] == {"id": "C01", "texto": "A soma aparece na tela", "prova": 'python -c "print(1)"', "passa": False,
                    "tentativas": 0, "ultimo_motivo": None, "depende_de": []}
    assert c[1]["passa"] is False  # [x] no card não vale: só o portão aprova
    assert c[2]["depende_de"] == ["C01"]
    assert "3 critérios" in r.stdout


def test_planejar_recusa_criterio_sem_prova(repo: Path):
    r = harness(repo, "planejar", "LST-99")  # o card do fixture não tem provas
    assert r.returncode != 0
    assert "C01" in r.stderr and "C02" in r.stderr and "prova" in r.stderr
    assert not (repo / "shared-docs/board/1-a-fazer/LST-99-grafico-no-portal/criterios.json").exists()


def test_planejar_recusa_dependencia_inexistente(repo: Path):
    _escrever(repo, "shared-docs/board/1-a-fazer/LST-97-soma/card.md", CARD_COM_PROVAS.replace("depende: C01", "depende: C09"))
    r = harness(repo, "planejar", "LST-97")
    assert r.returncode != 0 and "C09" in r.stderr


def test_replanejar_preserva_o_que_nao_mudou(repo: Path):
    card = repo / "shared-docs/board/1-a-fazer/LST-97-soma/card.md"
    _escrever(repo, "shared-docs/board/1-a-fazer/LST-97-soma/card.md", CARD_COM_PROVAS)
    harness(repo, "planejar", "LST-97")
    arq = card.parent / "criterios.json"
    c = json.loads(arq.read_text(encoding="utf-8"))
    c[0].update(passa=True, tentativas=1)
    c[1].update(passa=True, tentativas=2, ultimo_motivo="ok")
    arq.write_text(json.dumps(c), encoding="utf-8")
    card.write_text(CARD_COM_PROVAS.replace("tests/test_soma.py", "tests/test_soma2.py"), encoding="utf-8")  # muda a prova de C02
    assert harness(repo, "planejar", "LST-97").returncode == 0
    c = _plano(repo)
    assert (c[0]["passa"], c[0]["tentativas"]) == (True, 1)  # inalterado: mantém
    assert (c[1]["passa"], c[1]["tentativas"], c[1]["ultimo_motivo"]) == (False, 0, None)  # prova mudou: volta a zero


# ---- T03: portão (PASS|FAIL, única fonte de verdade de `passa`) ------------------------------------------------------

def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)


@pytest.fixture
def repo_portao(repo: Path) -> Path:
    """Repo com main commitada (um teste existente), card com 2 critérios e branch LST-97."""
    _escrever(repo, "harness.yaml", "base: main\nportao:\n  checagens:\n    - nome: unitarios\n      cmd: python -c \"print('ok')\"\n")
    _escrever(repo, "tests/test_existente.py", "def test_a():\n    assert True\n")
    _escrever(repo, "shared-docs/board/2-em-andamento/LST-97-soma/card.md", """---
chave: LST-97
secao: NUC
---

# Somar

## Critérios de aceite

- [ ] arquivo soma existe · prova: `python -c "import pathlib,sys; sys.exit(0 if pathlib.Path('soma.txt').exists() else 1)"`
- [ ] sempre passa · prova: `python -c "print('beleza')"`
""")
    _git(repo, "checkout", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "LST-97")
    assert harness(repo, "planejar", "LST-97").returncode == 0
    return repo


def test_portao_falha_registra_motivo_e_tentativa(repo_portao: Path):
    r = harness(repo_portao, "portao", "LST-97")
    assert r.returncode == 1
    assert "PASS unitarios" in r.stdout and "FAIL C01" in r.stdout and "PASS C02" in r.stdout
    c = _plano(repo_portao)
    assert (c[0]["passa"], c[0]["tentativas"]) == (False, 1) and c[0]["ultimo_motivo"]
    assert (c[1]["passa"], c[1]["tentativas"]) == (True, 0)
    harness(repo_portao, "portao", "LST-97")
    assert _plano(repo_portao)[0]["tentativas"] == 2  # falha seguida soma


def test_portao_verde_sai_zero_e_zera_tentativas(repo_portao: Path):
    harness(repo_portao, "portao", "LST-97")
    (repo_portao / "soma.txt").write_text("1", encoding="utf-8")
    r = harness(repo_portao, "portao", "LST-97")
    assert r.returncode == 0, r.stdout
    assert all(x["passa"] and x["tentativas"] == 0 for x in _plano(repo_portao))
    assert "FAIL" not in r.stdout


def test_portao_acusa_teste_existente_alterado(repo_portao: Path):
    (repo_portao / "soma.txt").write_text("1", encoding="utf-8")
    (repo_portao / "tests/test_existente.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    _escrever(repo_portao, "tests/test_novo.py", "def test_b():\n    assert True\n")  # teste novo pode
    r = harness(repo_portao, "portao", "LST-97")
    assert r.returncode == 1
    assert "FAIL integridade" in r.stdout and "tests/test_existente.py" in r.stdout and "test_novo" not in r.stdout
    card = repo_portao / "shared-docs/board/2-em-andamento/LST-97-soma/card.md"
    card.write_text(card.read_text(encoding="utf-8").replace("secao: NUC", "secao: NUC\npode_alterar: [tests/test_existente.py]"), encoding="utf-8")
    assert harness(repo_portao, "portao", "LST-97").returncode == 0  # o card liberou


def test_portao_mascara_segredo_na_saida(repo_portao: Path):
    _escrever(repo_portao, "harness.yaml", "base: main\nportao:\n  checagens:\n    - nome: vaza\n"
              "      cmd: python -c \"import sys; print('chave AIzaSyFALSA0123456789abcdefghij token ghp_abcdefghij1234567890'); sys.exit(1)\"\n")
    r = harness(repo_portao, "portao", "LST-97")
    texto = r.stdout + (repo_portao / "shared-docs/board/2-em-andamento/LST-97-soma/criterios.json").read_text(encoding="utf-8")
    assert "FAIL vaza" in r.stdout
    assert "AIzaSy" not in texto and "ghp_abc" not in texto and "[segredo]" in r.stdout


def test_portao_sem_plano_pede_planejar(repo: Path):
    r = harness(repo, "portao", "LST-99")
    assert r.returncode == 2 and "planejar" in r.stderr
