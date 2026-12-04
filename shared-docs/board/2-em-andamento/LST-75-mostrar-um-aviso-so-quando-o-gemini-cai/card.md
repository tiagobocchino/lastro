---
chave: LST-75
jira: https://adelecrm.atlassian.net/browse/LST-75
secao: NUC
status: em-andamento
especialista: engenheiro-backend
pode_alterar: ["tests/test_paineis.py"]
---

# Mostrar um aviso só quando o Gemini cai no "Pergunte" (piloto do harness)

**Origem:** MEL-02 do QA do LST-57. Quando o Gemini cai, a tela do "Pergunte" mostra dois avisos que dizem a mesma coisa:

- o do núcleo, em `avisos`: "O Gemini não respondeu agora; interpretei o pedido por palavras-chave.";
- o do portal, em `aviso_modelo`: `AVISO_QUEDA`.

**Por quê:** um aviso repetido parece erro e polui a tela do dono. É o card piloto do harness (LST-70 T08): ele roda do roteamento ao em-qa pelo `uv run python -m harness laco LST-75`, com `claude -p` real.

**Escopo:** só o "Pergunte" do portal (`lastro/pergunte.py`). O núcleo e o Streamlit (`lastro/rapido/`) continuam iguais.

## Critérios de aceite

- [ ] Na queda do Gemini, a resposta do "Pergunte" traz um único aviso de queda (`aviso_modelo`), e `avisos` não repete a frase do núcleo · prova: `uv run pytest -q tests/test_paineis.py -k aviso_unico_na_queda`
- [ ] Os outros avisos do núcleo continuam na resposta, e os testes do "Pergunte" e do Gemini seguem verdes · prova: `uv run pytest -q tests/test_paineis.py tests/test_rapido.py -k "pergunte or gemini"` · depende: C01

**Especialista:** engenheiro-backend

**Verificação:** portão do harness (pytest + ruff + provas). O avaliador confere na tela, em 375 px e 1440 px, que aparece um aviso só.

## Bloqueado pelo harness (04/12 13:12)

construtor mexeu no que julga a mudança (alterou o que julga a mudança: tests/test_paineis.py)

## Desbloqueio (04/12/2026, decisão do Tiago)

A volta 1 parou na guarda de integridade: o teste da prova do C01 (`-k aviso_unico_na_queda`) mora em `tests/test_paineis.py`, arquivo existente; o construtor só acrescentou o teste novo (+22, nada removido). O Tiago liberou só esse arquivo (`pode_alterar`); o resto de `tests/` e o harness continuam protegidos.
