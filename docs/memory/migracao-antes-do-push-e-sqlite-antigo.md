---
type: armadilha
description: "Migração do Supabase vai para produção antes do push na main (o Render publica sozinho); SQLite criado por card anterior fica com schema velho e recusa o dado novo"
---

# Migração antes do push; SQLite antigo

**Regra:**
1. Uma migração nova (`supabase/migrations/00NN_*.sql`) é aplicada no Supabase de produção **antes** do push na `main`. O Render publica a `main` sozinho, e o código novo que lê tabela, coluna ou política inexistente quebra a API no ar.
2. Escreva a migração para que a ausência de linha valha como o padrão de antes (ex.: sem linha em `tenant_modulos`, valem os módulos padrão). Assim ninguém perde acesso entre o deploy e o primeiro uso.
3. Quem muda uma tabela que o SQLite já criou num card anterior refaz a tabela na abertura, sem perder linhas. `CREATE TABLE IF NOT EXISTS` não altera a tabela velha.

**Why:**
- Do LST-61 ao LST-69, cada card de módulo registrou "migração aplicada em produção antes do deploy/push", e a ordem nunca falhou. A regra só vivia nos cards.
- No LST-65, o SQLite criado no LST-64 recusou o indicador livre (`origem` e `fonte_id` novos, análise opcional). Só o QA no navegador achou, porque a suíte cria um banco novo a cada teste.

**How to apply:**
- Antes do push: aplique pelo Supabase (com revisão, `docs/agents/mcp.md`) e confira com `list_migrations`.
- Para cada mudança de tabela, crie um teste que abre um SQLite no schema do card anterior e grava o dado novo.
- Teste de RLS da tabela nova na fixture `banco` dos dois bancos (`tests/test_postgres.py`).
