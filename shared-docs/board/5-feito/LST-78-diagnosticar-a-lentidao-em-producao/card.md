---
chave: LST-78
jira: https://adelecrm.atlassian.net/browse/LST-78
secao: OPS
status: feito
especialista: engenheiro-backend
---

# Diagnosticar e reduzir a lentidão das telas em produção

**Origem:** VOL-07 do QA do LST-73 (`docs/testes/LST-73/volume/relatorio.docx`). Produção acordada, 5 pedidos em sequência: /api/inicio 12,0 s; /api/indicadores 9,6 s; /api/demandas 5,6 s; /api/tarefas 3,1 s; /api/me 1,35 s. No local as mesmas rotas levam ~0,1 s. Tela Início no Playwright: 25 s.

**Hipótese (não provada):** Render em `virginia` (`render.yaml:8`) e Supabase em `sa-east-1`; cada consulta paga ~120 ms de ida e volta, dezenas de vezes por tela.

## Critérios de aceite

- [x] Contagem de consultas por pedido em Início, Indicadores e Análises registrada no card, com a causa provada · prova: `uv run pytest -q tests/test_inicio.py -k consultas_por_pedido`
- [ ] /api/inicio abaixo de 2 s em produção (média de 5 pedidos acordado) · prova: `uv run python docs/testes/LST-73/roteiros/tempos_producao.py --max-inicio 2`
- [ ] Decisão do Tiago sobre mudar a região do Render ou do banco registrada no card

**Especialista:** engenheiro-backend

**Gravidade:** alta. Mudança de região ou de banco precisa do aval do Tiago.

## Entrega

Branch `LST-78` (b03e815). Relatório em `docs/testes/LST-78/relatorio.docx`, também no Jira. QA: 17/17.

**Causa provada.** Cada comando ao Postgres é uma ida e volta inteira. O repositório abria uma transação por chamada, com 5 comandos cada.

Medido com `docs/testes/LST-78/medir_idas.py` (Postgres local com log) e `proxy_latencia.py` (120 ms de ida e volta). O `/api/me` medido assim deu 1,34 s, e em produção deu 1,35 s.

| Rota | Idas antes | Idas depois | Tempo antes (120 ms) | Tempo depois |
|---|---|---|---|---|
| /api/me | 11 | 5 | 1,34 s | 0,61 s |
| /api/inicio | 59 | 13 | 7,15 s | 1,58 s |
| /api/indicadores | 38 | 8 | 4,61 s | 0,98 s |
| /api/demandas | 13 | 4 | 1,58 s | 0,49 s |
| /api/tarefas | 26 | 7 | 3,15 s | 0,86 s |
| /api/demandas/1 | 16 | 6 | 1,94 s | 0,74 s |

- Tela Início no navegador: 14,3 → 2,5 s.
- 20 pedidos simultâneos: mediana 60 → 4,7 s.
- Em produção ainda havia o N+1 da lista de análises, uma consulta por análise. Ele também caiu.

**Correção:**
- Transação aberta numa ida só.
- `@em_lote` nas leituras de tela.
- `modulos()` em cache no lote.
- `_dono_leitura` num `pool_dono` à parte. Sem isso, o lote causava impasse sob carga; há um teste que reproduz.
- Lista de análises numa consulta.
- Métrica como BackgroundTask.

**Pendente:**
- Medida em produção depois do deploy: `tempos_producao.py --max-inicio 2`, com a conta de QA.
- Decisão do Tiago sobre região. Recomendação: manter. O Render não tem região na América do Sul, e o código já resolveu.

Conhecimento durável: `docs/memory/postgres-ida-e-volta-por-transacao.md`.

## Produção (04/12/2026)

Merge na main (7185035) junto com o LST-80; no conflito, a checagem de análises passou para dentro do lote. Medido na conta demo de produção (`docs/testes/LST-78/producao/`): `/api/inicio` em 1,77 s (média de 5; antes ~7 s), `/api/indicadores` 1,19 s, `/api/demandas` 0,62 s; tela Início em 3,2 s em 375 e 1440 px com console limpo; 20 pedidos simultâneos 20/20 ok, p50 5,2 s. Região mantida (Render na Virgínia, Supabase em São Paulo).
