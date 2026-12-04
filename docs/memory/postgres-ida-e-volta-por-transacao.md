---
type: armadilha
description: "No Render (Virgínia) com o Supabase (São Paulo), cada comando é uma ida e volta de ~120 ms: transação por chamada de repo deixava o Início em 12 s"
---

# Postgres: cada comando é uma ida e volta

**Regra:** conte comandos, não consultas. Uma transação do `RepoPostgres` custava 5 idas (`BEGIN`, `SET LOCAL ROLE`, `set_config` das claims, a consulta, `COMMIT`). Telas que chamam o repositório 10 a 13 vezes pagavam isso em cada chamada. Desde o LST-78:
- `_como` abre a transação numa ida só (`BEGIN; SELECT set_config('role', ...), set_config('request.jwt.claims', ...)`, com a conexão em autocommit e as claims como `sql.Literal`).
- `@em_lote` nas leituras de tela (`repo.lote()`) usa uma transação para o pedido inteiro, e `modulos()` fica em cache dentro dela.
- Leitura de dono de um comando só usa `_dono_leitura` (sem BEGIN/COMMIT) num **pool à parte** (`pool_dono`).
- A métrica da requisição vai como BackgroundTask, depois da resposta.

**Why:** com 120 ms por ida (a hipótese do card, confirmada: `/api/me` medido com o proxy local deu 1,34 s, produção dava 1,35 s), `/api/inicio` tinha 59 idas e ainda um N+1 na lista de análises: 12 s em produção. Depois foram 13 idas, 1,6 s no mesmo proxy, e a tela Início caiu de 14,3 s para 2,5 s.

**How to apply:**
- Antes de pôr uma consulta numa tela, meça com `docs/testes/LST-78/medir_idas.py` (Postgres local com `log_statement=all`) e `proxy_latencia.py` (atraso por sentido).
- Endpoint de leitura nova que chama o repositório várias vezes: `@em_lote`.
- Dentro de um lote, nunca pegue uma segunda conexão do mesmo `pool`: o impasse aparece só sob carga (o teste `lotes_simultaneos_sem_impasse` reproduz).
- Lista de coisas: uma consulta, nunca uma por item.
