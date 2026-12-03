---
chave: LST-83
jira: https://adelecrm.atlassian.net/browse/LST-83
secao: MKT
status: em-revisao
especialista: engenheiro-frontend
---

# Refazer a landing page apresentando os módulos novos do Lastro

**Origem:** pedido do Tiago (03/12/2026): refazer a landing page com criatividade, apresentar as ferramentas adicionadas ao app e buscar referências na internet.

**Por quê:** o site ainda vende só o dashboard conferido; o app hoje tem Início do dono, Indicadores com metas e alertas, Pergunte, CRM, Tarefas, Financeiro, conectores e BI sem atrito.

## Critérios de aceite

- [x] Nova `site/index.html` com seção de módulos (cada afirmação com prova no produto: captura real das telas com dados da demo) · prova: `uv run pytest -q tests/test_demo.py tests/test_infra.py`
- [x] Demonstração "teste com a sua planilha" continua funcionando (ids do demo.js preservados) · prova: `QA_URL=http://127.0.0.1:8000 node docs/testes/LST-83/qa.cjs`
- [x] Sem rolagem horizontal de 320 a 1440 px, axe sem violações, sem erro de console; relatório de QA anexado · prova: `QA_URL=http://127.0.0.1:8000 node docs/testes/LST-83/qa.cjs`
- [x] Referências estudadas em `docs/ux/referencias-landing-dez.md`

**Especialista:** engenheiro-frontend com redator-de-copy e designer-de-marca

**Deploy:** trabalho na branch `LST-83`; merge na main (deploy no Render) só com o aval do Tiago.

## Andamento

- 03/12: Landing refeita na branch `LST-83` (commits 0abcf6d e o do relatório). QA Playwright 23/23 de 320 a 1440 px, axe limpo, demo de ponta a ponta; 43 testes do site passaram. Relatório anexado no Jira (`LST-83-relatorio-QA-2026-12-03.docx`). Problemas do portal vistos nas capturas viraram o LST-84. Aguardando o aval do Tiago para o merge na main (deploy).
