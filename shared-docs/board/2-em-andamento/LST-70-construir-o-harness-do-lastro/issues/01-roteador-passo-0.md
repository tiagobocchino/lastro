# 01: Roteador (passo 0): o card escolhe agente, skills e notas

**What to build:** O Tiago roda o harness em modo só-roteia sobre um card e recebe um `rota.json` na pasta do card: conta ativa conferida (regra 7), notas da memória e da Caixa com pontuação, agente principal, skills e verificações da seção, mais o aviso de lacuna quando nada casa. Usa a mesma busca da Caixa (FTS5 + RRF), estendida às coleções memória, agentes e skills; nenhuma chamada a LLM. Inclui o esqueleto da linha de comando do harness e o ADR da decisão (branch por card, portão determinístico).

**Blocked by:** None (can start immediately)

**Status:** feito (02/12)

- [x] `rotear LST-n` grava `rota.json` e imprime o resumo; card de exemplo de portal escolhe engenheiro-frontend e a nota do portal
- [x] Card sem nota correspondente gera aviso de lacuna
- [x] Mesma entrada, mesma rota (determinístico); nenhum segredo no arquivo
- [x] ADR novo registrado (docs/adr/0013; não há índice de ADRs além da própria pasta)
- [x] Teste pela linha de comando num repositório temporário
