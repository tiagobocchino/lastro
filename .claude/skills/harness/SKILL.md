---
name: harness
description: "Roda um card do Lastro pelo harness (rotear, planejar, portão, laço, avaliador, liberar). Use para executar, retomar, avaliar ou liberar um card LST-n com provas, ou para ler progresso.md, criterios.json e bloqueios."
---

# Harness do Lastro

Ferramenta do time, fora do produto (`harness/`, ADR 0013, card LST-70). Costura única: `uv run python -m harness <cmd> LST-n`.

## Comandos

| Comando | O que faz | Sai |
| --- | --- | --- |
| `rotear` | agente, skills, notas de memória e da Caixa do card → `rota.json` | 0 |
| `planejar` | critérios com `· prova:` → `criterios.json`; recusa critério sem prova | 0 / 2 |
| `portao` | checagens do `harness.yaml` + prova de cada critério → `PASS\|FAIL <nome>: <motivo>` | 0 só com tudo PASS |
| `laco` | voltas na branch `LST-n` até em-qa ou bloqueado; chama o avaliador com o portão verde | 0 em-qa / 1 bloqueado |
| `avaliar` | QA de contexto novo; aprovado anexa ao Jira e põe em-qa; reprovado devolve critérios | 0 / 1 |
| `liberar` | merge na main e push com ≥99% no QA, anexo no Jira e guarda limpa | 0 / 1 |

## Antes de rodar

- Card com `· prova:` em todo critério (modelo na skill `fluxo-jira`).
- Árvore limpa (o laço troca para a branch `LST-n`).
- Para o avaliador: aplicação no ar em `aplicacao.url` do `harness.yaml`.
- Para o Jira: `JIRA_EMAIL` e `JIRA_API_TOKEN` no ambiente ou no `.env`.

## Estado por card (na pasta do card)

- `progresso.md`: uma linha por volta (hora, critério, agente, resultado, tokens, duração). Versionado na branch.
- `criterios.json`, `rota.json`: estado local, fora do git. Só o portão muda `passa` e `tentativas`; o avaliador soma `devolucoes`.

## Quando para

- **em-qa:** tudo PASS e avaliador aprovou. O card vai para `3-em-revisao`, e o relatório fica anexado ao Jira.
- **bloqueado** (card em `4-bloqueado`, motivo no card e no Jira), em qualquer destes casos:
  - 8 voltas;
  - 3 FAIL seguidos no mesmo critério, ou 3 devoluções do avaliador;
  - volta sem progresso;
  - teste existente ou harness alterado;
  - avaliador mexeu fora do relatório.
- **Retomar:** resolva o motivo, tire `bloqueado:` do card e rode `laco` de novo. A contagem continua.

## Regras

- Nunca escreva `aval:` no card: é a decisão do Tiago quando a guarda acusa. A impressão do diff vence se o código mudar.
- Não edite `criterios.json` à mão para passar critério; quem julga é o portão.
- Construtor e avaliador reais estão no `harness.yaml`; nos testes eles são falsos (`tests/test_harness.py`).
