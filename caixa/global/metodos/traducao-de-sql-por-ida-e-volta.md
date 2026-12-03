---
name: traducao-de-sql-por-ida-e-volta
description: Provar que o pipeline traduzido para BigQuery, Azure SQL ou Athena dá o mesmo resultado sem ter a nuvem, por ida e volta ao DuckDB com EXCEPT ALL nos dois sentidos
type: metodo
tags: [sql, tradução, dialeto, bigquery, azure sql, t-sql, fabric, athena, sqlglot, duckdb, migração, conferência, except all, mesmo resultado]
---

# O problema

O cliente vai rodar o pipeline numa nuvem que o Lastro não alcança (BigQuery, Azure SQL/Fabric, Athena). Um tradutor de dialeto (sqlglot) produz SQL que passa no parser e ainda assim pode mudar o número: deduplicação com `QUALIFY` reescrita errado, `JOIN ... USING` trocando a coluna de saída, tipo diferente no `CAST`. "O parser aceitou" não prova nada sobre o total.

# O que o agente faz

1. Escreve o pipeline de origem portável: `JOIN ... ON` (sem `USING`), apelido em toda subconsulta, deduplicação com `ROW_NUMBER` em subconsulta em vez de `QUALIFY`.
2. Traduz para o dialeto da nuvem e confere que o parser do dialeto aceita o script inteiro.
3. Traduz o script da nuvem de volta para DuckDB e roda nos mesmos dados do sandbox.
4. Compara cada tabela (silver, cada dimensão, fato) com a do pipeline original usando `EXCEPT ALL` nos dois sentidos: as duas diferenças precisam dar 0 linhas. `EXCEPT` sem `ALL` esconde linha duplicada.
5. Confere o total de negócio nas versões (no LST-15: 14.030.477,92 nas três nuvens).
6. Diz no relatório o limite da prova: valida a tradução, não a execução na nuvem real. A primeira execução real vai para o playbook da trilha.

# Exemplo

LST-15: `lastro/trilhas.py` gera `pipeline_bigquery.sql`, `pipeline_azure_sql.sql` e `pipeline_athena.sql`; `tests/test_trilhas.py` faz a ida e volta. O teste derrubou `QUALIFY` (o BigQuery exige `WHERE` junto, o T-SQL não tem) e `USING` (o T-SQL não aceita) antes de qualquer cliente ver o script. Armadilhas de cada nuvem: `global:playbooks/google-bigquery-looker.md` e `global:playbooks/microsoft-azure-sql-power-bi.md`.
