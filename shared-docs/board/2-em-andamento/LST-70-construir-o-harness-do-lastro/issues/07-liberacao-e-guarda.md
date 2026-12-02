# 07: Liberação: merge automático com ≥ 99% e guarda de risco

**What to build:** `liberar LST-n` só faz merge da branch na main se o relatório tiver ≥ 99% dos casos executados em passou com evidência anexada e se a guarda de risco não acusar nada. A guarda varre o diff atrás de DROP, DELETE ou TRUNCATE, remoção de coluna, tabela ou RLS, mudança de deploy ou variáveis e apagamento de arquivo versionado. Acusou: para e pede o aval do Tiago no Jira.

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] Relatório com 98% não libera
- [ ] Diff com DROP TABLE pede aval e não faz merge
- [ ] Caso limpo com 100% faz merge (repositório temporário)
