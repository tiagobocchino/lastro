# 05: Paralelismo: critérios independentes em worktrees isolados

**What to build:** Critérios sem `depende_de` pendente rodam ao mesmo tempo, até 3 agentes, cada um num git worktree derivado da branch do card; só o trabalho que passou no portão do worktree entra na branch do card. Reduz tempo e isola contextos.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Dois critérios independentes rodam em paralelo (prova pelo registro de tempo) e ambos entram quando passam
- [ ] Critério que falha no worktree não entra na branch
- [ ] Critério com dependência espera a outra terminar
- [ ] Worktrees limpos ao fim
