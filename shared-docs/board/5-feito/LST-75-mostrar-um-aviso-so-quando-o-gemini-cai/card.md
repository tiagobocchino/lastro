---
chave: LST-75
jira: https://adelecrm.atlassian.net/browse/LST-75
secao: NUC
status: feito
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

## Entrega (04/12/2026)

- **Mudança:** `lastro/pergunte.py` (+3): na queda do Gemini, tira de `avisos` a frase do núcleo que começa com "O Gemini não respondeu agora" e deixa só o `aviso_modelo`. Teste novo `test_pergunte_aviso_unico_na_queda` em `tests/test_paineis.py` (+22, liberado pelo Tiago).
- **Portão:** C01 e C02 em PASS; pytest e ruff verdes. Conferido fora do harness: C01 1/1, C02 8/8 (`-k "pergunte or gemini"`).
- **Avaliador** (`docs/testes/LST-75/relatorio.docx`, Playwright em 375 e 1440 px): 5 passou, 1 inconclusivo, 1 não executado. Inconclusivo: o outro aviso do núcleo ("esta tabela não tem valor numérico…") não aparece com os dados da demo; pelo código ele fica, porque o filtro só tira a frase da queda. Não executado: o pytest das provas, que o avaliador não tem permissão para rodar e que foi rodado acima, verde.
- **Achado do piloto:** o harness aprovou contando só os casos que "falharam"; inconclusivo e não executado passaram como aprovação. Vale um card para o harness exigir 100% "passou".

## Produção (04/12/2026)

Merge na main (8522955) com aval do Tiago; suíte 536 passou, Postgres 57/57. Em produção (`docs/testes/LST-75/producao/`): "Pergunte" na análise 26 da demo com o Gemini no ar responde 200, `origem: lastro`, `avisos` vazio e um único `aviso_modelo`; `/api/inicio` em 1,64 s; verificação do LST-80 3/3. A queda do Gemini não é forçada em produção; ela foi provada no local pelo avaliador e pelo teste novo.
