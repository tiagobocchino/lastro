---
chave: LST-85
jira: https://adelecrm.atlassian.net/browse/LST-85
secao: NUC
status: a-fazer
especialista: engenheiro-backend
---

# Harness: o avaliador só aprova com todos os casos em "passou"

**Origem:** piloto do harness no LST-75 (04/12/2026). O avaliador entregou 5 casos "passou", 1 "inconclusivo" e 1 "não executado", e escreveu no relatório "Não aprovado para Feito até as provas do C02 rodarem verdes". O harness aprovou e pôs o card em em-qa, porque `harness/avaliar.py:116` só reprova quando algum caso está em "falhou".

**Por quê:** a regra do Tiago para deploy é 99% de acurácia em testes reais. Caso inconclusivo ou não executado não é prova.

**Escopo:** `harness/avaliar.py` (aprovação e motivo da devolução), `tests/test_harness.py`, o prompt do avaliador e `harness/liberar.py`, se usa a mesma contagem.

## Critérios de aceite

- [ ] O avaliador só aprova quando todos os casos estão em "passou"; "inconclusivo", "não executado" ou qualquer outra situação devolve os critérios ligados ao laço, com o motivo · prova: `uv run pytest -q tests/test_harness.py -k aprova_so_com_tudo_passou`
- [ ] A liberação calcula a fração de QA contando só "passou" no numerador e todos os casos no denominador · prova: `uv run pytest -q tests/test_harness.py -k fracao_conta_so_passou` · depende: C01
- [ ] O prompt do avaliador diz que caso que ele não consegue executar (ex.: pytest sem permissão) sai como "não executado", com o comando, para o laço rodar no portão · prova: `uv run pytest -q tests/test_harness.py -k prompt_do_avaliador`

**Especialista:** engenheiro-backend

**Verificação:** suíte do harness verde; reprocessar `docs/testes/LST-75/relatorio.json` dá "reprovado" com T75-06 e T75-07 no motivo.

**Atenção:** o card mexe em `harness/` e `tests/test_harness.py`, que a guarda do harness protege. Não roda pelo próprio laço; vai pelo fluxo manual (TDD, QA, aval).
