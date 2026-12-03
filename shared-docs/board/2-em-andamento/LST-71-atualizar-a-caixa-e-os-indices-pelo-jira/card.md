---
chave: LST-71
jira: https://adelecrm.atlassian.net/browse/LST-71
secao: CON
status: em-andamento
especialista: pesquisador-de-apis
---

# Atualizar a Caixa de Ferramentas e os índices a partir do Jira, com conferência obrigatória antes de agir

**Por quê:** a Caixa parou em 25/11; o que aprendemos nos cards precisa estar nela e ser consultado antes de cada tarefa (regra máxima pedida pelo Tiago em 02/12).

## Critérios de aceite

- [x] Varredura dos cards LST-6 a LST-69 com lista do que virou nota e do que não
- [x] Notas novas em `caixa/global/<tipo>/` e em `docs/memory/`, com frontmatter válido
- [x] Índices atualizados; `uv run lastro buscar` acha cada nota nova entre as 3 primeiras
- [x] Regra máxima no AGENTS.md, nas skills de fluxo e no passo 0 do harness
- [x] Inventário de skills e agentes com uma linha cada

## Andamento (03/12)

- **Varredura:** 63 cards (LST-6 a LST-69), local e comentários do Jira, por três agentes de leitura. Tabela card a card em `varredura.md`.
- **16 notas novas**, todas com o fato conferido no card e no código:
  - Caixa: `metodos/traducao-de-sql-por-ida-e-volta`, `metodos/filtro-que-a-pergunta-cita`, `metodos/dado-pessoal-pelo-valor`, `metodos/conversao-por-coorte`, `erros/data-no-futuro-vira-hoje`.
  - `docs/memory/`: `svg-texto-escala-com-largura`, `html-gerado-com-meta-charset`, `caixa-faturamento-e-receita`, `postgres-copy-aborta-a-transacao`, `bi-parquet-tipos-e-endereco-publico`, `prazo-em-thread-nao-para-a-analise`, `playwright-falso-bug-de-renderizacao`, `reenvio-simultaneo-com-servidor-acordando`, `gemini-cai-sem-avisar`, `css-display-vence-hidden`, `migracao-antes-do-push-e-sqlite-antigo`.
- **Correções achadas no caminho:**
  - `fonte-omie` gerada de novo do catálogo (contas a pagar e a receber do LST-69);
  - `unidade-de-contagem` tinha o YAML quebrado (descrição abrindo com aspas) e a Caixa a lia sem descrição;
  - `docs/planos/bi-sem-atrito.md` ainda mandava "NAO DEFINIDO" e `.pbids` (desfeitos no LST-46 e no LST-47);
  - `docs/infra/render-passo-a-passo.md` agora diz que o endereço público vem do pedido;
  - links para a nota antiga `gimi-teste-nomes-no-banco` nos cards LST-36 e LST-54;
  - a skill `qa-secao` citava a skill `qa-playwright`, que só existe no LixumLp.
- **Busca:** cada nota nova da Caixa sai em 1º no `uv run lastro buscar`; cada nota de `docs/memory/` sai em 1º na rota do harness (`_ranquear`).
- **Regra máxima:** já estava no AGENTS.md (regras 7 a 10); entrou como "Passo 0" nas skills `implement`, `po-secao`, `gerente-secao` e `qa-secao`. O passo 0 do harness (`rotear`) já confere conta, memória e Caixa.
- **Inventário:** `docs/agents/inventario.md`, uma linha por skill e agente.
- Suíte: 554 passaram, 4 pulados.
- **Pendente:** aprovação do Tiago.
