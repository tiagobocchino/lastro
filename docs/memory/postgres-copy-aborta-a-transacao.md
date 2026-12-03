---
type: armadilha
description: "Erro no meio de um COPY aborta a transação inteira do Postgres: um savepoint por tabela; DuckDB novo não tem fetchmany em relações; nome de schema e papel de BI opaco porque pg_namespace e pg_roles são legíveis"
---

# Publicação no BI: COPY, DuckDB e nomes visíveis no catálogo

**Regra:**
- Na publicação atômica do BI (`AcessoBI.publicar`), cada tabela vai dentro do seu próprio savepoint (`with con.transaction():`). Uma fonte quebrada vira aviso e as outras são publicadas.
- Leitura do DuckDB para o Postgres por cursor, em lotes (`cur.fetchmany(LOTE)` no cursor), nunca `fetchmany`/`fetchone` na relação.
- Schema e papel de cada empresa têm o mesmo nome opaco `bi_<10 hex>`, nunca o nome da empresa.

**Why:** no LST-33 (25/11):
- um erro no meio de um `COPY` deixou a transação do Postgres abortada, e todas as tabelas seguintes falharam ("current transaction is aborted"); sem savepoint, uma fonte ruim derruba a publicação inteira;
- a versão do DuckDB em uso tirou `fetchmany` e `fetchone` das relações; o código antigo quebrou;
- `pg_namespace` e `pg_roles` são legíveis por qualquer papel: um nome com a empresa entregaria a lista de clientes a qualquer BI conectado.

**How to apply:**
- Qualquer laço que grave várias tabelas numa transação: savepoint por item e teste com uma fonte quebrada no meio (`tests/test_postgres.py`).
- Ao subir a versão do DuckDB, rode a suíte com Postgres antes de publicar.
- Nunca ponha nome de empresa, e-mail ou dado do cliente em nome de schema, papel ou objeto do Postgres.
- Este container não alcança o pooler do Supabase: para testar a conexão de BI, use o botão do portal, que entra pelo mesmo caminho do BI.
