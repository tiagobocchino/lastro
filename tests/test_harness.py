"""LST-70: harness de desenvolvimento. A costura de teste é a linha de comando (`python -m harness ...`),
rodada num repositório temporário com card, memória, agentes, skills e Caixa falsos."""

from __future__ import annotations

import json
import os
import re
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


def test_portao_criterio_dependente_aguarda_sem_contar_tentativa(repo_portao: Path):
    card = repo_portao / "shared-docs/board/2-em-andamento/LST-97-soma/card.md"
    card.write_text(card.read_text(encoding="utf-8").replace("- [ ] sempre passa", "- [ ] sempre passa · depende: C01")
                    .replace("print('beleza')\"`", "print('beleza')\"` · depende: C01"), encoding="utf-8")
    assert harness(repo_portao, "planejar", "LST-97").returncode == 0
    r = harness(repo_portao, "portao", "LST-97")
    assert "FAIL C02: aguarda C01" in r.stdout
    assert (_plano(repo_portao)[1]["passa"], _plano(repo_portao)[1]["tentativas"]) == (False, 0)


# ---- T04: laço (construtor de contexto novo + portão, branch LST-n, paradas) ---------------------------------------

CONSTRUTOR_FALSO = r'''
import json, os, pathlib, sys
modo, crit = sys.argv[1], os.environ["HARNESS_CRITERIO"]
sys.stdin.read()
if modo == "acerta" or (modo == "depois" and pathlib.Path(sys.argv[2]).exists()):
    pathlib.Path(crit.lower() + ".txt").write_text("ok", encoding="utf-8")
elif modo == "falha":
    with open("rascunho.txt", "a", encoding="utf-8") as f:
        f.write("tentei " + crit + "\n")
elif modo == "dorme":
    import time
    with open(sys.argv[2], "a", encoding="utf-8") as f:
        f.write(f"{crit} inicio {time.time()}\n")
    time.sleep(1.5)
    pathlib.Path(crit.lower() + ".txt").write_text("ok", encoding="utf-8")
    with open(sys.argv[2], "a", encoding="utf-8") as f:
        f.write(f"{crit} fim {time.time()}\n")
elif modo == "so-c01":
    nome = "c01.txt" if crit == "C01" else "lixo-" + crit.lower() + ".txt"
    pathlib.Path(nome).write_text("x", encoding="utf-8")
elif modo == "drop":
    pathlib.Path(crit.lower() + ".txt").write_text("ok", encoding="utf-8")
    pathlib.Path("migracoes").mkdir(exist_ok=True)
    pathlib.Path("migracoes/" + crit.lower() + ".sql").write_text("drop table clientes;\n", encoding="utf-8")
elif modo == "apaga-e-deploy":
    pathlib.Path(crit.lower() + ".txt").write_text("ok", encoding="utf-8")
    alvo = pathlib.Path("docs/memory/oauth-refresh.md")
    if alvo.exists():
        alvo.unlink()
    pathlib.Path("Dockerfile").write_text("FROM python:3.13\n", encoding="utf-8")
elif modo == "mexe-teste":
    pathlib.Path("tests/test_existente.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
print(json.dumps({"usage": {"input_tokens": 100, "output_tokens": 20}}))
'''
AVALIADOR_FALSO = r'''
import json, os, pathlib, sys
modo, registro = sys.argv[1], pathlib.Path(sys.argv[2])
prompt = sys.stdin.read()
with registro.open("a", encoding="utf-8") as f:
    f.write(prompt + "\n=====\n")
vez = registro.read_text(encoding="utf-8").count("=====")
card = os.environ["HARNESS_CARD"]
if modo == "mexe-codigo":
    pathlib.Path("codigo.py").write_text("x = 1\n", encoding="utf-8")
falhou = modo == "reprova-uma-vez" and vez == 1 or modo == "reprova-sempre"
import base64
pasta = pathlib.Path("docs/testes") / card
(pasta / "capturas").mkdir(parents=True, exist_ok=True)
png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
for nome in ("A-01-375.png", "A-02-1440.png"):
    (pasta / "capturas" / nome).write_bytes(png)
casos = [{"id": "A-01", "cenario": "tela em 375 px", "situacao": "falhou" if falhou else "passou",
          "resultado": "rolagem horizontal na tela" if falhou else "sem rolagem", "evidencia": ["capturas/A-01-375.png"], "vinculo": "C-02"},
         {"id": "A-02", "cenario": "tela em 1440 px", "situacao": "passou", "resultado": "ok", "evidencia": ["capturas/A-02-1440.png"], "vinculo": "C01"}]
(pasta / "relatorio.json").write_text(json.dumps({"titulo": "QA " + card, "subtitulo": "avaliador", "autoria": "harness",
    "data": "02/12/2026", "resumo": ["ok"], "limites": "-", "fontes": [], "escopo": "-", "testes": casos, "nao_aprovacao": [],
    "sugestoes": [], "mais_testes": [], "decisoes": [], "encaminhamento": "-"}, ensure_ascii=False), encoding="utf-8")
'''
JIRA_FALSO = r'''
import os, sys
with open(sys.argv[1], "a", encoding="utf-8") as f:
    f.write(os.environ["HARNESS_CARD"] + " " + os.environ["HARNESS_ACAO"] + " " + os.environ.get("HARNESS_ANEXO", "") + " " + sys.stdin.read() + "\n")
'''


def _prova_arquivo(nome: str) -> str:
    return f"`python -c \"import pathlib,sys; sys.exit(0 if pathlib.Path('{nome}').exists() else 1)\"`"


@pytest.fixture
def repo_laco(repo: Path, tmp_path: Path):
    """Main commitada com um teste existente e o card LST-96 (C02 depende de C01). Devolve (repo, configurar)."""
    falsos = tmp_path / "falsos"
    _escrever(falsos, "construtor.py", CONSTRUTOR_FALSO)
    _escrever(falsos, "jira.py", JIRA_FALSO)
    _escrever(falsos, "avaliador.py", AVALIADOR_FALSO)
    _escrever(repo, "tests/test_existente.py", "def test_a():\n    assert True\n")
    criterios = "\n".join(f"- [ ] arquivo c0{i} existe · prova: {_prova_arquivo(f'c0{i}.txt')}" + (" · depende: C01" if i == 2 else "")
                          for i in (1, 2))
    _escrever(repo, "shared-docs/board/2-em-andamento/LST-96-arquivos/card.md",
              f"---\nchave: LST-96\nsecao: NUC\nespecialista: engenheiro-backend\n---\n\n# Criar arquivos\n\n## Critérios de aceite\n\n{criterios}\n")

    def configurar(modo: str, extra: str = "", com_jira: bool = True, avaliador: str = "aprova") -> None:
        py = f'"{sys.executable}"'
        cmd = f'{py} "{falsos / "construtor.py"}" {modo}'
        jira = f'jira:\n  cmd: \'{py} "{falsos / "jira.py"}" "{tmp_path / "jira.log"}"\'\n' if com_jira else ""
        aval = f'avaliador:\n  cmd: \'{py} "{falsos / "avaliador.py"}" {avaliador} "{tmp_path / "prompts.log"}"\'\n'
        rel = f'relatorio:\n  cmd: \'{py} "{RAIZ_PROJETO / "scripts" / "relatorio_qa.py"}" {{json}}\'\n'
        _escrever(repo, "harness.yaml", "base: main\nportao:\n  checagens:\n    - nome: unitarios\n      cmd: python -c \"print('ok')\"\n"
                  f"construtor:\n  cmd: '{cmd}'\n{jira}{aval}{rel}"
                  "aplicacao:\n  url: http://127.0.0.1:8771\n" + extra)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")

    _git(repo, "checkout", "-q", "-b", "main")
    return repo, configurar


def _cabeca(repo: Path, ref: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "rev-parse", ref], capture_output=True, text=True, check=True).stdout.strip()


def _progresso(repo: Path, chave: str = "LST-96") -> list[str]:
    arq = next((repo / "shared-docs/board").glob(f"*/{chave}-*")) / "progresso.md"
    return [l for l in arq.read_text(encoding="utf-8").splitlines() if l.startswith("| 20")]


def test_laco_construtor_que_acerta_leva_a_tudo_pass_na_branch(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    configurar("acerta")
    main_antes = _cabeca(repo, "main")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "EM-QA" in r.stdout
    assert _cabeca(repo, "main") == main_antes  # nada na main
    assert subprocess.run(["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=True).stdout.strip() == "LST-96"
    linhas = _progresso(repo)
    assert [l.split("|")[3].strip() for l in linhas] == ["C01", "C02"]  # um critério por volta, dependência primeiro
    assert all("PASS" in l and "engenheiro-backend" in l and "120" in l for l in linhas)  # agente da rota e tokens
    log = subprocess.run(["git", "-C", str(repo), "log", "--format=%s", "main..LST-96"], capture_output=True, text=True, check=True).stdout
    assert "LST-96 volta 1 C01: PASS" in log and "LST-96 volta 2 C02: PASS" in log
    assert "LST-96 em-qa" in (tmp_path / "jira.log").read_text(encoding="utf-8")


def test_laco_falha_sempre_para_em_3_e_bloqueia_jira_e_board(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    configurar("falha")
    main_antes = _cabeca(repo, "main")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "BLOQUEADO" in r.stdout and "C01 falhou 3 vezes" in r.stdout
    assert len(_progresso(repo)) == 3
    card = (repo / "shared-docs/board/4-bloqueado/LST-96-arquivos/card.md").read_text(encoding="utf-8")
    assert "bloqueado:" in card and "## Bloqueado pelo harness" in card and "status: bloqueado" in card
    assert not (repo / "shared-docs/board/2-em-andamento/LST-96-arquivos").exists()
    assert "LST-96 bloqueado" in (tmp_path / "jira.log").read_text(encoding="utf-8")
    assert _cabeca(repo, "main") == main_antes
    r = harness(repo, "laco", "LST-96")  # bloqueado não roda de novo sozinho
    assert r.returncode == 2 and "bloqueado" in r.stderr


def test_laco_sem_jira_configurado_avisa_e_marca_o_board(repo_laco):
    repo, configurar = repo_laco
    configurar("falha", com_jira=False)
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "Jira: pendente" in r.stdout


def test_laco_volta_sem_progresso_para_antes_do_limite(repo_laco):
    repo, configurar = repo_laco
    configurar("parado")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "sem progresso em C01" in r.stdout
    assert len(_progresso(repo)) == 2  # a 1ª falha não tem com o que comparar; a 2ª repete sem diff


def test_laco_respeita_o_teto_de_voltas(repo_laco):
    repo, configurar = repo_laco
    criterios = "\n".join(f"- [ ] arquivo c{i:02d} · prova: {_prova_arquivo(f'c{i:02d}.txt')}" for i in range(1, 10))
    _escrever(repo, "shared-docs/board/2-em-andamento/LST-96-arquivos/card.md",
              f"---\nchave: LST-96\nsecao: NUC\n---\n\n# Nove arquivos\n\n## Critérios de aceite\n\n{criterios}\n")
    configurar("acerta")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "teto de 8 voltas" in r.stdout and "C09" in r.stdout
    assert len(_progresso(repo)) == 8


def test_laco_retoma_do_progresso_em_disco(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    liberado = tmp_path / "liberado"
    configurar(f'depois "{liberado}"')
    (repo / "c01.txt").write_text("ok", encoding="utf-8")  # C01 já resolvido na main
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c01")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "sem progresso em C02" in r.stdout
    assert [l.split("|")[3].strip() for l in _progresso(repo)] == ["C01", "C02"]  # o portão da volta 1 já avaliou C02
    liberado.write_text("1", encoding="utf-8")
    card = repo / "shared-docs/board/4-bloqueado/LST-96-arquivos/card.md"
    card.write_text(card.read_text(encoding="utf-8").replace("bloqueado:", "desbloqueado_em:"), encoding="utf-8")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    linhas = _progresso(repo)
    assert [l.split("|")[2].strip() for l in linhas] == ["1", "2", "3"]  # continua a contagem
    assert linhas[-1].split("|")[3].strip() == "C02" and "PASS" in linhas[-1]  # C01 não volta


def test_laco_construtor_que_mexe_em_teste_e_bloqueado(repo_laco):
    repo, configurar = repo_laco
    configurar("mexe-teste")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "mexeu no que julga" in r.stdout and "tests/test_existente.py" in r.stdout


def test_laco_recusa_trocar_de_branch_com_alteracao_pendente(repo_laco):
    repo, configurar = repo_laco
    configurar("acerta")
    (repo / "solto.txt").write_text("x", encoding="utf-8")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 2 and "não commitadas" in r.stderr


# ---- T05: paralelismo em worktrees soltos ---------------------------------------------------------------------------

def _card_independente(repo: Path, deps: dict[int, str] | None = None, n: int = 2) -> None:
    deps = deps or {}
    criterios = "\n".join(f"- [ ] arquivo c0{i} · prova: {_prova_arquivo(f'c0{i}.txt')}" + (f" · depende: {deps[i]}" if i in deps else "")
                          for i in range(1, n + 1))
    _escrever(repo, "shared-docs/board/2-em-andamento/LST-96-arquivos/card.md",
              f"---\nchave: LST-96\nsecao: NUC\n---\n\n# Arquivos independentes\n\n## Critérios de aceite\n\n{criterios}\n")


def _intervalos(log: Path) -> dict[str, tuple[float, float]]:
    marcas: dict[str, dict[str, float]] = {}
    for linha in log.read_text(encoding="utf-8").splitlines():
        crit, quando, t = linha.split()
        marcas.setdefault(crit, {})[quando] = float(t)
    return {c: (m["inicio"], m["fim"]) for c, m in marcas.items()}


def _sem_sobras(repo: Path) -> None:
    lista = subprocess.run(["git", "-C", str(repo), "worktree", "list"], capture_output=True, text=True, check=True).stdout
    assert len(lista.strip().splitlines()) == 1, lista
    branches = subprocess.run(["git", "-C", str(repo), "branch", "--format=%(refname:short)"], capture_output=True, text=True, check=True).stdout
    assert sorted(branches.split()) == ["LST-96", "main"]  # nenhuma branch temporária criada


def test_paralelo_dois_criterios_independentes_rodam_juntos_e_entram(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    _card_independente(repo)
    configurar(f'dorme "{tmp_path / "tempos.log"}"')
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    t = _intervalos(tmp_path / "tempos.log")
    assert t["C01"][0] < t["C02"][1] and t["C02"][0] < t["C01"][1]  # os intervalos se cruzam: rodaram ao mesmo tempo
    arquivos = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", "LST-96"], capture_output=True, text=True, check=True).stdout
    assert "c01.txt" in arquivos and "c02.txt" in arquivos
    assert len(_progresso(repo)) == 2 and all("PASS" in l for l in _progresso(repo))
    _sem_sobras(repo)


def test_paralelo_criterio_que_falha_no_worktree_nao_entra(repo_laco):
    repo, configurar = repo_laco
    _card_independente(repo)
    configurar("so-c01")
    harness(repo, "laco", "LST-96")
    linhas = _progresso(repo)
    assert [l.split("|")[3].strip() for l in linhas[:2]] == ["C01", "C02"]
    assert "PASS" in linhas[0] and "FAIL" in linhas[1]
    rodada = subprocess.run(["git", "-C", str(repo), "log", "--format=%H %s", "main..LST-96"], capture_output=True, text=True, check=True).stdout
    commit = next(l.split()[0] for l in rodada.splitlines() if "C01, C02" in l)
    arquivos = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit], capture_output=True, text=True, check=True).stdout
    assert "c01.txt" in arquivos and "lixo-c02.txt" not in arquivos  # só o que passou no portão do worktree entrou
    assert "junta C01" in rodada and "junta C02" not in rodada
    _sem_sobras(repo)


def test_paralelo_criterio_com_dependencia_espera(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    _card_independente(repo, deps={3: "C01"}, n=3)
    configurar(f'dorme "{tmp_path / "tempos.log"}"')
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    t = _intervalos(tmp_path / "tempos.log")
    assert t["C03"][0] >= t["C01"][1]  # C03 só começa depois de C01 terminar
    assert t["C01"][0] < t["C02"][1] and t["C02"][0] < t["C01"][1]
    _sem_sobras(repo)


# ---- T06: avaliador de contexto novo --------------------------------------------------------------------------------

def test_avaliador_que_reprova_devolve_o_criterio_e_o_laco_retoma(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    configurar("acerta", avaliador="reprova-uma-vez")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "EM-QA" in r.stdout
    assert [l.split("|")[3].strip() for l in _progresso(repo)] == ["C01", "C02", "C02"]  # C02 voltou ao construtor
    c = _plano(repo, "LST-96")
    assert c[1]["devolucoes"] == 1 and c[0].get("devolucoes", 0) == 0
    log = subprocess.run(["git", "-C", str(repo), "log", "--format=%s", "main..LST-96"], capture_output=True, text=True, check=True).stdout
    assert "avaliador reprovado em A-01; devolvidos C02" in log
    assert (tmp_path / "prompts.log").read_text(encoding="utf-8").count("=====") == 2


def test_avaliador_que_aprova_gera_docx_anexa_e_poe_em_qa(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    configurar("acerta")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    docx = repo / "docs/testes/LST-96/relatorio.docx"
    assert docx.exists() and "relatorio.docx" in r.stdout
    assert f"LST-96 em-qa {docx}" in (tmp_path / "jira.log").read_text(encoding="utf-8")  # o anexo vai ao Jira
    card = repo / "shared-docs/board/3-em-revisao/LST-96-arquivos/card.md"
    assert card.exists() and "status: em-revisao" in card.read_text(encoding="utf-8")
    arquivos = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", "LST-96"], capture_output=True, text=True, check=True).stdout
    assert "docs/testes/LST-96/relatorio.docx" in arquivos and "shared-docs/board/3-em-revisao/LST-96-arquivos/card.md" in arquivos


def test_avaliador_recebe_so_card_relatorio_anterior_e_aplicacao(repo_laco, tmp_path: Path):
    repo, configurar = repo_laco
    configurar("acerta", avaliador="reprova-uma-vez")
    harness(repo, "laco", "LST-96")
    primeiro, segundo = (tmp_path / "prompts.log").read_text(encoding="utf-8").split("=====")[:2]
    for p in (primeiro, segundo):
        assert "LST-96" in p and "C01: arquivo c01 existe" in p and "C02: arquivo c02 existe" in p
        assert "http://127.0.0.1:8771" in p and "375 px" in p and "1440 px" in p
        assert "engenheiro-backend" not in p and "progresso" not in p and "git log" not in p  # nada do construtor
    assert "Relatório anterior" not in primeiro
    assert "Relatório anterior" in segundo and "A-01 falhou" in segundo


def test_avaliador_que_mexe_em_codigo_bloqueia(repo_laco):
    repo, configurar = repo_laco
    configurar("acerta", avaliador="mexe-codigo")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "avaliador alterou fora do relatório: codigo.py" in r.stdout


def test_avaliador_que_reprova_sempre_bloqueia_em_3_devolucoes(repo_laco):
    repo, configurar = repo_laco
    configurar("acerta", avaliador="reprova-sempre")
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 1 and "C02 devolvido 3 vezes pelo avaliador" in r.stdout


def test_avaliar_sozinho_recusa_card_sem_tudo_pass(repo_laco):
    repo, configurar = repo_laco
    configurar("acerta")
    assert harness(repo, "planejar", "LST-96").returncode == 0
    r = harness(repo, "avaliar", "LST-96")
    assert r.returncode == 2 and "tudo PASS" in r.stderr


# ---- T07: liberação (≥ 99% no QA, anexo no Jira, guarda de risco ou aval do Tiago) ----------------------------------

SEM_PUSH = "liberacao:\n  push: false\n"


def _em_qa(repo_laco, modo: str = "acerta", **kw) -> Path:
    repo, configurar = repo_laco
    configurar(modo, extra=SEM_PUSH, **kw)
    r = harness(repo, "laco", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    return repo


def _arquivos(repo: Path, ref: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", ref], capture_output=True, text=True, check=True).stdout


def test_liberar_caso_limpo_com_100_faz_merge(repo_laco, tmp_path: Path):
    repo = _em_qa(repo_laco)
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "LIBERADO" in r.stdout and "100.0%" in r.stdout and "push desligado" in r.stdout
    assert "c01.txt" in _arquivos(repo, "main") and "c02.txt" in _arquivos(repo, "main")
    assert "LST-96 liberado" in (tmp_path / "jira.log").read_text(encoding="utf-8")


def test_liberar_com_98_por_cento_nao_libera(repo_laco):
    repo = _em_qa(repo_laco)
    main_antes = _cabeca(repo, "main")
    rel = repo / "docs/testes/LST-96/relatorio.json"
    dados = json.loads(rel.read_text(encoding="utf-8"))
    dados["testes"] = [{"id": f"A-{i:02d}", "situacao": "passou", "resultado": "ok", "evidencia": ["capturas/A-01-375.png"]}
                       for i in range(49)] + [{"id": "A-49", "situacao": "inconclusivo", "resultado": "?", "evidencia": []},
                                              {"id": "A-50", "situacao": "não executado", "resultado": "-", "evidencia": []}]
    rel.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "relatorio com 98%")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1 and "NÃO LIBERADO" in r.stdout and "98.0%" in r.stdout and "49 de 50" in r.stdout
    assert _cabeca(repo, "main") == main_antes


def test_liberar_caso_sem_evidencia_nao_conta(repo_laco):
    repo = _em_qa(repo_laco)
    rel = repo / "docs/testes/LST-96/relatorio.json"
    dados = json.loads(rel.read_text(encoding="utf-8"))
    dados["testes"][0]["evidencia"] = ["capturas/nao-existe.png"]
    rel.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "evidencia sumiu")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1 and "50.0%" in r.stdout


def test_liberar_diff_com_drop_table_pede_aval_e_so_libera_com_ele(repo_laco, tmp_path: Path):
    repo = _em_qa(repo_laco, "drop")
    main_antes = _cabeca(repo, "main")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1 and "aguarda o aval do Tiago" in r.stdout
    assert "SQL destrutivo em migracoes/c01.sql: DROP TABLE" in r.stdout
    assert _cabeca(repo, "main") == main_antes  # nada entrou
    assert "LST-96 aval" in (tmp_path / "jira.log").read_text(encoding="utf-8")
    marca = re.search(r"`aval: ([0-9a-f]{12})`", r.stdout).group(1)
    card = next((repo / "shared-docs/board").glob("*/LST-96-*")) / "card.md"
    card.write_text(card.read_text(encoding="utf-8").replace("---\n\n#", f"aval: {marca}\n---\n\n#", 1), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "aval do Tiago")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 0, r.stdout
    assert "migracoes/c01.sql" in _arquivos(repo, "main")
    assert "aval do Tiago" in (tmp_path / "jira.log").read_text(encoding="utf-8")


def test_liberar_aval_vencido_quando_o_codigo_muda(repo_laco):
    repo = _em_qa(repo_laco, "drop")
    marca = re.search(r"`aval: ([0-9a-f]{12})`", harness(repo, "liberar", "LST-96").stdout).group(1)
    card = next((repo / "shared-docs/board").glob("*/LST-96-*")) / "card.md"
    card.write_text(card.read_text(encoding="utf-8").replace("---\n\n#", f"aval: {marca}\n---\n\n#", 1), encoding="utf-8")
    (repo / "migracoes/c02.sql").write_text("drop table pedidos;\n", encoding="utf-8")  # mudou depois do aval
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mais um drop")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1 and "aguarda o aval" in r.stdout


def test_liberar_acusa_arquivo_apagado_e_mudanca_de_deploy(repo_laco):
    repo = _em_qa(repo_laco, "apaga-e-deploy")
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1
    assert "arquivo versionado apagado: docs/memory/oauth-refresh.md" in r.stdout and "deploy ou variáveis mudou: Dockerfile" in r.stdout


def test_liberar_sem_anexo_no_jira_nao_libera(repo_laco):
    repo = _em_qa(repo_laco, com_jira=False)
    r = harness(repo, "liberar", "LST-96")
    assert r.returncode == 1 and "não anexado ao Jira" in r.stdout


def test_guarda_acusa_chave_mas_nao_campo_de_senha(repo: Path):
    from harness.liberar import guarda

    _escrever(repo, "app.py", "x = 1\n")
    _git(repo, "checkout", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "LST-95")
    _escrever(repo, "app.py", "class Login:\n    senha: str\n    token: str | None = None\n")
    _git(repo, "commit", "-qam", "modelo")
    assert guarda(repo, "main", "LST-95") == []
    _escrever(repo, "app.py", "CHAVE = 'AIzaSyA0123456789abcdefghijklmnopqrstuv'\n")
    _git(repo, "commit", "-qam", "chave")
    assert guarda(repo, "main", "LST-95") == ["possível segredo em app.py"]


# ---- T08: Jira real por REST (testado contra um servidor local que imita o Jira) -------------------------------------

def test_jira_rest_anexa_rotula_e_comenta_sem_vazar_o_token(tmp_path: Path):
    import http.server
    import threading

    pedidos: list[tuple[str, str, dict, bytes]] = []

    class Falso(http.server.BaseHTTPRequestHandler):
        def _registrar(self):
            corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            pedidos.append((self.command, self.path, dict(self.headers), corpo))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        do_POST = do_PUT = _registrar

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    docx = tmp_path / "relatorio.docx"
    docx.write_bytes(b"conteudo do docx")
    (tmp_path / ".env").write_text("JIRA_EMAIL=quem@exemplo.com\nJIRA_API_TOKEN=tok-secreto-123\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(RAIZ_PROJETO), "JIRA_SITE": f"http://127.0.0.1:{srv.server_port}",
           "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "HARNESS_CARD": "LST-96", "HARNESS_ACAO": "em-qa",
           "HARNESS_ANEXO": str(docx)}
    env.pop("JIRA_EMAIL", None)
    env.pop("JIRA_API_TOKEN", None)
    r = subprocess.run([sys.executable, "-m", "harness.jira_rest"], input="LST-96 aprovado pelo avaliador", capture_output=True,
                       text=True, env=env, cwd=tmp_path, check=False)
    srv.shutdown()
    assert r.returncode == 0, r.stderr
    assert [(m, p) for m, p, _, _ in pedidos] == [("POST", "/rest/api/3/issue/LST-96/attachments"), ("PUT", "/rest/api/3/issue/LST-96"),
                                                  ("POST", "/rest/api/3/issue/LST-96/comment")]
    assert b"conteudo do docx" in pedidos[0][3] and pedidos[0][2]["X-Atlassian-Token"] == "no-check"
    assert json.loads(pedidos[1][3]) == {"update": {"labels": [{"add": "em-qa"}, {"remove": "bloqueado"}]}}
    assert "aprovado pelo avaliador" in pedidos[2][3].decode()
    assert pedidos[2][2]["Authorization"].startswith("Basic ")
    assert "tok-secreto" not in r.stdout + r.stderr


def test_jira_rest_sem_credencial_falha_claro(tmp_path: Path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("JIRA_")}
    env.update(PYTHONPATH=str(RAIZ_PROJETO), HARNESS_CARD="LST-96", HARNESS_ACAO="aval")
    r = subprocess.run([sys.executable, "-m", "harness.jira_rest"], input="x", capture_output=True, text=True, env=env, cwd=tmp_path, check=False)
    assert r.returncode == 2 and "JIRA_API_TOKEN" in r.stderr
