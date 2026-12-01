---
chave: LST-61
jira: https://adelecrm.atlassian.net/browse/LST-61
secao: NUC
status: feito
especialista: engenheiro-backend
---

# Módulos por empresa, papéis por módulo e cota grátis (base da plataforma modular)

**Por quê:** ADR 0012. O cliente contrata os módulos que quer; cada usuário tem um papel; toda cota grátis é limitada no servidor, sem custo para o Lastro. **Plano:** `docs/planos/plataforma-modular.md` (fase 1).

## Critérios de aceite

- [x] Catálogo de módulos no código (id, nome, descrição, papéis e ações, cota grátis), com os módulos de hoje (análises, conectores, BI) e os planejados.
- [x] Módulos ligados por empresa e papéis novos (gestor, operador, analista) no banco, com migração no Supabase, `tenant_id` e RLS; teste de isolamento.
- [x] A API recusa (403) ação de módulo desligado ou de papel sem permissão, e responde a cota usada e o limite.
- [x] `GET /api/me` devolve empresa, papel, módulos ligados e permissões, para o portal montar o menu.
- [x] Os planos atuais viram combinações de módulos, sem quebrar quem já usa.

## Entrega (01/12)

- **Catálogo:** `lastro/modulos.py`.
  - Ligados hoje: Início, Análises, Conectores, BI e Configurações.
  - "Em breve": Indicadores, CRM, Tarefas e Financeiro.
  - Início e Configurações são essenciais. O que está "em breve" não liga, mesmo que alguém grave a escolha.
- **Papéis:** admin, gestor, analista, revisor, demandante, operador e leitor; cada módulo diz o que cada papel faz.
- **Banco:**
  - migração `0014_modulos.sql`, **aplicada em produção antes do deploy**, com os papéis novos, as políticas das análises incluindo gestor e analista e a tabela `tenant_modulos` com RLS;
  - sem linha nessa tabela, vale o padrão, então ninguém perdeu nada.
- **API:**
  - `GET /api/me` devolve empresa, papel e o menu por módulo;
  - `GET /api/modulos` devolve o catálogo, o que está ligado e o uso da cota;
  - `PUT /api/modulos/{id}` liga e desliga (só admin; essencial e "em breve" recebem 409).
  - Módulo desligado ou papel sem permissão: 403. Cota esgotada: 429.
- **Cota grátis (proposta, a confirmar no QA):** 30 análises por mês e 10 fontes conectadas. O uso é contado nas tabelas que já existem.
- **Planos atuais:** `PLANOS_MODULOS` mostra cada plano (consulta, pipeline, operação) como combinação de módulos.
- **Testes:**
  - `tests/test_modulos.py` (7 testes);
  - `test_modulos_e_papeis_novos_no_postgres`: migração, RLS do gestor, isolamento entre empresas e gestor barrado pelo banco;
  - suíte completa: 405 passando.

## QA

- 01/12: testado pelo Tiago em produção e aprovado; card movido para Feito, no Jira e no board.
