# LST-70 · grill (respondido pelo Tiago em 02/12/2026)

Base: `docs/pesquisa/harness-de-agentes.md`.

1. **Direção.** "Pode seguir suas premissas… criar e usá-lo para tudo que for possível, mesclando com nossas metodologias." O harness lê o índice (`docs/memory/README.md`) e a Caixa (`uv run lastro buscar`) para decidir os agentes (`.claude/agents/`) e as skills de cada tarefa; depois vem a camada de dev com o harness e agentes em paralelo, para reduzir alucinação, isolar contexto e gastar menos tokens.
2. **Onde o laço commita.** Branch `LST-n` por card; só entra na `main` depois do portão PASS e do avaliador.
3. **Teto.** 8 voltas por card; 3 FAIL seguidos no mesmo critério param o card como bloqueado, com comentário no Jira.
4. **Fora do laço (aval do Tiago).** "Pode deployar somente quando estiver com 99% de acurácia em testes reais com o Playwright e evidências coletadas; alterações na base de dados que incluam exclusão de tabelas ou quaisquer outras ações que comprometam o sistema requerem meu aval para o deploy." Leitura: merge na `main` (deploy) automático só com o portão de Playwright ≥ 99% de casos passando e relatório anexado; migração destrutiva, segredo, variável ou remoção pedem o aval dele (regra máxima 8).
5. **Avaliador.** Devolve sozinho ao construtor; a reprovação conta como falha no teto.
