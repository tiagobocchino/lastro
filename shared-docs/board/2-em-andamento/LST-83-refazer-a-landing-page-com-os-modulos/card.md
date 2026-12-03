---
chave: LST-83
jira: https://adelecrm.atlassian.net/browse/LST-83
secao: MKT
status: em-andamento
especialista: engenheiro-frontend
---

# Refazer a landing page apresentando os módulos novos do Lastro

**Origem:** pedido do Tiago (03/12/2026): refazer a landing page com criatividade, apresentar as ferramentas adicionadas ao app e buscar referências na internet.

**Por quê:** o site ainda vende só o dashboard conferido; o app hoje tem Início do dono, Indicadores com metas e alertas, Pergunte, CRM, Tarefas, Financeiro, conectores e BI sem atrito.

## Critérios de aceite

- [ ] Nova `site/index.html` com seção de módulos (cada afirmação com prova no produto: captura real das telas com dados da demo) · prova: `uv run pytest -q tests/test_demo.py tests/test_infra.py`
- [ ] Demonstração "teste com a sua planilha" continua funcionando (ids do demo.js preservados) · prova: `QA_URL=http://127.0.0.1:8000 node docs/testes/LST-83/qa.cjs`
- [ ] Sem rolagem horizontal de 320 a 1440 px, axe sem violações, sem erro de console; relatório de QA anexado · prova: `QA_URL=http://127.0.0.1:8000 node docs/testes/LST-83/qa.cjs`
- [ ] Referências estudadas em `docs/ux/referencias-landing-dez.md`

**Especialista:** engenheiro-frontend com redator-de-copy e designer-de-marca

**Deploy:** trabalho na branch `LST-83`; merge na main (deploy no Render) só com o aval do Tiago.
