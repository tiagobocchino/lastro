---
chave: LST-61
jira: https://adelecrm.atlassian.net/browse/LST-61
secao: NUC
status: a-fazer
especialista: engenheiro-backend
---

# Módulos por empresa, papéis por módulo e cota grátis (base da plataforma modular)

**Por quê:** ADR 0012. O cliente contrata os módulos que quer; cada usuário tem um papel; toda cota grátis é limitada no servidor, sem custo para o Lastro. **Plano:** `docs/planos/plataforma-modular.md` (fase 1).

## Critérios de aceite

- [ ] Catálogo de módulos no código (id, nome, descrição, papéis e ações, cota grátis), com os módulos de hoje (análises, conectores, BI) e os planejados.
- [ ] Módulos ligados por empresa e papéis novos (gestor, operador, analista) no banco, com migração no Supabase, `tenant_id` e RLS; teste de isolamento.
- [ ] A API recusa (403) ação de módulo desligado ou de papel sem permissão, e responde a cota usada e o limite.
- [ ] `GET /api/me` devolve empresa, papel, módulos ligados e permissões, para o portal montar o menu.
- [ ] Os planos atuais viram combinações de módulos, sem quebrar quem já usa.
