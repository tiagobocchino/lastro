# 03: Portão: PASS|FAIL e única fonte de verdade de passa

**What to build:** `portao LST-n` roda pytest, ruff, Playwright (quando o card toca tela) e as provas do card, imprime uma linha `PASS|FAIL <checagem>: <motivo>` por checagem, atualiza `passa`, `tentativas` e `ultimo_motivo` e sai 0 só com tudo PASS. Acusa FAIL quando o diff da branch mexe em teste existente ou no próprio harness sem o critério pedir.

**Blocked by:** 02

**Status:** feito (02/12)

- [x] Card verde sai 0 e marca todos PASS
- [x] Prova que falha registra motivo e incrementa tentativas
- [x] Diff que altera teste existente vira FAIL de integridade
- [x] Checagem com segredo na saída sai mascarada
