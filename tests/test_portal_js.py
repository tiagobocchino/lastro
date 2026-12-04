"""O portal é um único app.js sem módulos: duas funções com o mesmo nome fazem a segunda apagar a primeira
em silêncio (aconteceu no LST-33: a exportação de fontes derrubou o download de arquivos da demanda)."""

import re
from collections import Counter
from pathlib import Path

APP = Path(__file__).parent.parent / "lastro" / "web" / "app.js"


def test_app_js_sem_nomes_repetidos_no_topo():
    texto = APP.read_text(encoding="utf-8")
    nomes = re.findall(r"^(?:async\s+)?function\s+(\w+)\s*\(", texto, re.MULTILINE)
    nomes += re.findall(r"^(?:const|let|var)\s+(\w+)\s*=", texto, re.MULTILINE)
    repetidos = [n for n, c in Counter(nomes).items() if c > 1]
    assert not repetidos, f"nomes declarados mais de uma vez no app.js: {repetidos}"


def test_estilo_do_alerta_nao_pega_o_botao_criar_acao():
    """LST-84 item 1: `.atencao button{width:100%}` também pegava o "criar ação" (.acao-ini) e espremia o alerta."""
    css = (APP.parent / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"\.atencao button\s*[{:]", css), "o estilo do alerta tem de mirar só o primeiro botão do item"


def test_hidden_global_vence_display_dos_componentes():
    """LST-81 (TEL-05 do LST-73): `label { display: grid }` vencia o [hidden] e o campo Parcelas aparecia sempre."""
    css = (APP.parent / "index.html").read_text(encoding="utf-8")
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important", css), "falta a regra global [hidden] { display: none !important }"


def test_tabelas_rolaveis_recebem_foco_pelo_teclado():
    """LST-81 (TEL-13): toda div .tabela pode rolar na horizontal; sem tabindex o teclado não chega à rolagem (axe)."""
    texto = APP.read_text(encoding="utf-8")
    divs = re.findall(r'<div class="[^"]*\btabela\b[^"]*"[^>]*>', texto)
    sem_foco = [d for d in divs if 'tabindex="0"' not in d]
    assert divs and not sem_foco, f"tabelas sem tabindex: {sem_foco}"


def test_lista_de_analises_so_busca_cargas_de_quem_ve_conectores():
    """LST-80: /api/cargas é só de Conectores; para os outros papéis o portal nem pede (sem 403 no console)."""
    js = (Path(__file__).parent.parent / "lastro" / "web" / "app.js").read_text(encoding="utf-8")
    assert 'if (pode("conectores", "ver")) try { problemas = (await (await api("/api/cargas"))' in js
