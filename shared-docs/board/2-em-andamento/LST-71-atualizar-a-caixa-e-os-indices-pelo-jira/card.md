---
chave: LST-71
jira: https://adelecrm.atlassian.net/browse/LST-71
secao: CON
status: em-andamento
especialista: pesquisador-de-apis
---

# Atualizar a Caixa de Ferramentas e os índices a partir do Jira, com conferência obrigatória antes de agir

**Por quê:** a Caixa parou em 25/11; o que aprendemos nos cards precisa estar nela e ser consultado antes de cada tarefa (regra máxima pedida pelo Tiago em 02/12).

## Critérios de aceite

- [ ] Varredura dos cards LST-6 a LST-69 com lista do que virou nota e do que não
- [ ] Notas novas em `caixa/global/<tipo>/` e em `docs/memory/`, com frontmatter válido
- [ ] Índices atualizados; `uv run lastro buscar` acha cada nota nova entre as 3 primeiras
- [ ] Regra máxima no AGENTS.md, nas skills de fluxo e no passo 0 do harness
- [ ] Inventário de skills e agentes com uma linha cada
