# 04: Laço: uma volta por critério, contexto novo, branch LST-n e paradas

**What to build:** `laco LST-n` cria ou retoma a branch `LST-n`, escolhe o próximo critério sem PASS, chama o construtor (padrão `claude -p` com prompt montado da rota, do critério e do progresso; injetável nos testes), roda o portão, grava uma linha em `progresso.md` (hora, critério, agente, resultado, tokens, duração) e repete. Para em em-qa-pronto (tudo PASS), em 8 voltas, em 3 FAIL seguidos no mesmo critério ou em volta sem progresso; bloqueado move Jira (rótulo + comentário) e board juntos.

**Blocked by:** 01, 03

**Status:** ready-for-agent

- [ ] Construtor falso que acerta leva o card a tudo PASS
- [ ] Construtor que falha sempre para em 3 FAIL com bloqueado no Jira falso e no board
- [ ] Teto de 8 voltas respeitado; volta sem progresso para antes
- [ ] Retomar depois de parar continua do progresso em disco
- [ ] Nada é commitado na main pelo laço
