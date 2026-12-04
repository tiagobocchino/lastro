---
chave: LST-78
jira: https://adelecrm.atlassian.net/browse/LST-78
secao: OPS
status: em-andamento
especialista: engenheiro-backend
---

# Diagnosticar e reduzir a lentidão das telas em produção

**Origem:** VOL-07 do QA do LST-73 (`docs/testes/LST-73/volume/relatorio.docx`). Produção acordada, 5 pedidos em sequência: /api/inicio 12,0 s; /api/indicadores 9,6 s; /api/demandas 5,6 s; /api/tarefas 3,1 s; /api/me 1,35 s. No local as mesmas rotas levam ~0,1 s. Tela Início no Playwright: 25 s.

**Hipótese (não provada):** Render em `virginia` (`render.yaml:8`) e Supabase em `sa-east-1`; cada consulta paga ~120 ms de ida e volta, dezenas de vezes por tela.

## Critérios de aceite

- [ ] Contagem de consultas por pedido em Início, Indicadores e Análises registrada no card, com a causa provada · prova: `uv run pytest -q tests/test_inicio.py -k consultas_por_pedido`
- [ ] /api/inicio abaixo de 2 s em produção (média de 5 pedidos acordado) · prova: `uv run python docs/testes/LST-73/roteiros/tempos_producao.py --max-inicio 2`
- [ ] Decisão do Tiago sobre mudar a região do Render ou do banco registrada no card

**Especialista:** engenheiro-backend

**Gravidade:** alta. Mudança de região ou de banco precisa do aval do Tiago.
