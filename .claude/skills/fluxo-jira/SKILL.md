---
name: fluxo-jira
description: "Regras do fluxo de cards do projeto no Jira (Atlassian): estados, modelo de card, rótulos por seção e espelho local. Use antes de criar, mover ou comentar qualquer card, e quando PO, QA ou gerente de seção forem acionados."
---

# Onde está o fluxo

- Jira: site `adelecrm.atlassian.net` (cloudId `4e6687a8-3f5c-45fc-afeb-f40ff38b3244`), projeto `LST` (Scrum gerenciado pela equipe). Épicos de seção: NUC `LST-1`, INT `LST-2`, MKT `LST-3`, CON `LST-4`, OPS `LST-18`. Card novo sempre com `parent` = épico da seção. Ferramentas: MCP `Atlassian_MCP` (`createJiraIssue`, `searchJiraIssuesUsingJql`, `transitionJiraIssue`, `addOrEditJiraIssueComment`, `editJiraIssue`).
- Seções em `docs/agents/secoes.yaml`. Cada seção é um épico com rótulo `secao-<CHAVE>` (NUC, INT, MKT, CON).
- Sem acesso ao Jira (projeto ainda não criado, sessão sem o conector): use o espelho `shared-docs/board/<coluna>/LST-n-slug/card.md`, com o mesmo modelo. Ao voltar o acesso, o gerente sobe os cards e anota a chave do Jira no `card.md`.

# Regra que não se esquece: Jira e board andam juntos

Card criado ou movido no Jira só conta quando o espelho em `shared-docs/board/` foi criado ou movido, commitado e enviado ao GitHub no mesmo passo. Antes de relatar qualquer trabalho com cards, rode a JQL `project = LST AND issuetype != Epic ORDER BY key` e `python scripts/conferir_board.py <chaves>`; ele precisa sair 0. Origem: `docs/memory/card-no-jira-e-no-board.md`.

# Estados (nenhum card pula estado)

O projeto tem 3 status (A fazer, Fazendo, Feito; transições 11, 21, 31). Os 5 estados do método são status + rótulo:

| Estado do método | No Jira |
| --- | --- |
| Backlog | A fazer, fora da sprint |
| Pronto | A fazer + rótulo `pronto` |
| Em execução | Fazendo |
| Em QA | Fazendo + rótulo `em-qa` |
| Feito | Feito (só o QA move) |

| Estado | Quem move para cá | Condição |
| --- | --- | --- |
| Backlog | PO | Card escrito no modelo |
| Pronto | PO | Critérios de aceite verificáveis, grill respondido, seção e especialista indicados |
| Em execução | Gerente | Especialista alocado; no máximo 2 cards em execução por seção |
| Em QA | Gerente | Especialista entregou com evidência (comando rodado, saída) |
| Feito | QA | Cada critério conferido com evidência própria do QA |

QA reprovou: volta para Em execução com comentário "reprovado: <critério> · <evidência>". Bloqueio: rótulo `bloqueado` + comentário com o que falta e de quem.

# Modelo de card

```
Título: <verbo no infinitivo> <resultado>   (ex.: Medir o contrato real da API do Sienge)
Seção: NUC | INT | MKT | CON
Por quê: uma frase do valor para o usuário
Critérios de aceite:
- [ ] verificável por comando, tela ou número · prova: `<comando que sai 0 quando o critério vale>` · depende: C01
Especialista: <nome em .claude/agents/>
Verificação: comandos da seção (secoes.yaml) + os do card
```

Cada critério leva `· prova:` com um comando (pytest com `-k`, script, `python -c`) que sai 0 só quando o critério vale; `· depende:` é opcional. Sem prova, o harness recusa o card (`python -m harness planejar`). O que só a tela mostra fica para o avaliador, mas o critério ainda precisa de uma prova executável (ex.: `uv run python scripts/prova_qa.py LST-n 375 1440`).

# Regras

- Um card cabe numa sessão. Maior que isso, o PO quebra.
- Comentário de trabalho sempre com evidência: comando, saída resumida, caminho do arquivo, print.
- Ninguém escreve token, senha ou chave em card, comentário ou anexo.

# Scrum

Papéis, cadência, estimativa, Definition of Done e releases em `docs/agents/scrum.md`. Card só entra em sprint com estimativa (Fibonacci, máx. 8), versão (fix version) e data de início/vencimento, para aparecer no Cronograma e no Calendário.
