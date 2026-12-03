---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

# Passo 0 (regras máximas 7 a 10 do AGENTS.md, antes de qualquer ação)

1. **Conta:** confira em qual conta, site ou projeto cada ferramenta age (`atlassianUserInfo`, `project_id` do Supabase, `git remote -v`).
2. **Índice e Caixa:** leia as linhas de `docs/memory/README.md` que tocam o card e rode `uv run lastro buscar "<assunto do card>"`; abra só as notas que servem.
3. **Skills e agentes:** veja o inventário em `docs/agents/inventario.md` e delegue leitura ampla a um agente de contexto isolado.
4. **Apagar:** fora do Lastro, nunca; no Lastro, só com confirmação do Tiago antes.


Use /tdd where possible, at pre-agreed seams.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, use /code-review to review the work.

Commit your work to the current branch.
