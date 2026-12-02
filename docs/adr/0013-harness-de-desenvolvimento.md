# ADR 0013: Harness de desenvolvimento com roteamento pela Caixa, branch por card e portão determinístico

**Status:** aceito · 2026-12-02 · decidido pelo Tiago no grill do LST-70 (`shared-docs/board/2-em-andamento/LST-70-construir-o-harness-do-lastro/questions.md`)

## Decisão

1. **Um harness só para o time**, fora do produto (pacote `harness/`, linha de comando `python -m harness`). Ele roteia, planeja, constrói em laço, passa no portão, avalia e libera cada card.
2. **Passo 0 é o roteamento.** Antes de agir, o card consulta o índice de memória, a Caixa (ADR 0001), as descrições dos agentes e as skills, e grava `rota.json`. A escolha é determinística (FTS5/BM25), sem LLM. O agente recebe só o que a rota aponta, nunca o acervo inteiro (regras máximas 7 e 10).
3. **Branch `LST-n` por card no laço.** O laço nunca commita na `main`; a `main` só recebe a branch depois do portão PASS e do avaliador.
4. **Portão determinístico.** pytest, ruff, Playwright e as provas do card decidem `PASS|FAIL`. Só o portão marca critério como passado; mudança que enfraquece teste ou o próprio harness é FAIL.
5. **Tetos.** 8 voltas por card; 3 FAIL seguidos no mesmo critério → bloqueado, com comentário no Jira.
6. **Avaliador separado**, de contexto novo, que devolve sozinho ao construtor.
7. **Liberação.** Merge na `main` (deploy pelo Render) automático só com Playwright ≥ 99% dos casos reais passando e evidências anexadas. Exclusão de tabela, mudança de segredo ou variável e qualquer remoção pedem o aval do Tiago.

## Por quê

- Sessões longas carregavam o acervo inteiro, escolhiam agente e skill de cabeça e julgavam o próprio trabalho. No LST-57 a tela dizia "Gemini" e o rastro dizia palavras-chave. Contexto pequeno, escolha auditável e um juiz que não é o autor reduzem alucinação e gasto de tokens.
- Os harnesses estudados (Ralph, os harnesses longos da Anthropic, *loop engineering*) concordam em estado em disco, contexto novo por volta, parada determinística e "quem faz não julga" (`docs/pesquisa/harness-de-agentes.md`).

## Consequências

- O hábito de commit direto na `main` continua para trabalho interativo; o laço autônomo usa branch.
- A qualidade do roteamento depende da Caixa e do índice estarem em dia (LST-71); a rota aponta lacunas.
- Cada card ganha `rota.json`, `criterios.json` e `progresso.md` no espelho do board.
