---
chave: LST-77
jira: https://adelecrm.atlassian.net/browse/LST-77
secao: NUC
status: feito
especialista: engenheiro-de-dados
---

# Fazer os dashboards e a base local aguentarem acessos simultâneos

**Origem:** VOL-04 a VOL-06 do QA do LST-73 (`docs/testes/LST-73/volume/relatorio.docx`). Com 10 clientes simultâneos no local, 34 de 40 pedidos ao Início falharam; com 50, 134 de 200. Causas no log:

- DuckDB `connection is busy with another call`: `duckdb.sql(...)` na conexão global em `lastro/paineis.py:73` e `:672` (vale para produção);
- SQLite `bad parameter or other API misuse`: conexão única com `check_same_thread=False` em `lastro/banco.py:156` (só modo local).

**Por quê:** vários usuários da mesma empresa abrindo o Início ao mesmo tempo podem receber erro 500 no dashboard.

## Critérios de aceite

- [x] 8 threads com barreira abrindo o dashboard da mesma demanda: todas 200 · prova: `uv run pytest -q tests/test_paineis.py -k dashboard_simultaneo`
- [x] 8 threads com barreira em /api/inicio e /api/demandas no modo SQLite: todas 200 · prova: `uv run pytest -q tests/test_reenvio.py -k simultaneo` · depende: C01
- [x] Roteiro de volume V2 com 50 clientes no local sai com 0 erros · prova: `QA_URL=http://127.0.0.1:8001 uv run python docs/testes/LST-73/roteiros/volume.py --linhas 100000` (erros = 0 no resultado.json)

**Especialista:** engenheiro-de-dados (DuckDB) com engenheiro-backend (SQLite)

**Gravidade:** alta. Correção só depois do ok do Tiago.

## Entrega (03/12/2026)

Branch `LST-77`. DuckDB com conexão própria por chamada no catálogo do painel e no Power BI; SQLite local atrás de `ConexaoSerializada`. Testes de 8 threads (dashboard; Início + demandas) verdes; suíte 512 ok; volume V2 com 0 erros em 1.120 pedidos (10 e 50 clientes); portal 14/14. Relatório `docs/testes/LST-77/relatorio.docx` (31/31) anexo no Jira. Dashboard com 50 clientes ainda ~4 s (LST-78). Aguarda aval para o merge na main.

No ar em 03/12/2026 (main 80fdfde), com aval do Tiago. Produção: /saude ok e QA da landing 23/23 (demonstração de ponta a ponta). O status do deploy no Render não foi lido (sessão sem chave do Render).
