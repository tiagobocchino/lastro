# Harness de agentes: estudo e proposta para o Lastro

Estudo pedido pelo Tiago em 02/12/2026: entender os modelos de harness (o "cinto" que roda o agente em laço, com estado, verificação e parada) para montar **um único** harness do Lastro e rodar cards com mais autonomia.

## Fontes lidas

| Fonte | O que tirei |
| --- | --- |
| blakecrosley.com, *Loop engineering* | laço = regra de re-disparo + regra de parada; escada de verificação (prompt → `/goal` → hook Stop → revisão independente); escada de autonomia; "quem faz não corrige"; teto de iteração e de custo |
| claudecowork.im, plugin *ralph-loop* (oficial) | `--max-iterations` e `--completion-promise`: o laço só termina com a frase de conclusão ou no teto |
| ghuntley.com/ralph e o *ralph-playbook* | `while :; do cat PROMPT.md \| claude; done`; contexto novo a cada volta; estado em disco (PROMPT.md, AGENTS.md, IMPLEMENTATION_PLAN.md, specs/); modo plano e modo construção; contrapressão de teste e lint |
| Anthropic, *Effective harnesses for long-running agents* | agente inicializador escreve `init.sh`, `progress` e lista de funcionalidades em JSON com `passes:false`; agente de código faz uma funcionalidade por sessão, lê progresso e git log antes, testa no navegador de ponta a ponta e não pode editar testes |
| Anthropic, *Harness design* (três agentes) | planejador, gerador e avaliador (Playwright); contrato de sprint negociado antes do código, com limiar por critério; comunicação por arquivos; reinício de contexto em vez de compactação |
| openrouter.ai, *What is an agent harness* | o harness é dono do laço, da validação de ferramentas, das permissões, do corte de contexto, das condições de parada (conclusão, turnos, custo, tempo, repetição improdutiva) e da retomada; ferramenta não usada encarece |
| aimultiple.com, *Agent harness* | 17 harnesses no mesmo modelo: a diferença de resultado vem do harness, não só do modelo |
| Busca complementar | LongHorizon-Harness, AgentLoop (oráculo de verificação + checkpoint git), OpenHands, Deep Agents, claude-flow |
| Não lidas | DataCamp (403) e o post do r/LocalLLaMA (bloqueado). Se o Tiago colar o texto, entra aqui |

## O que todos têm em comum

1. **Estado fora da conversa.** O agente esquece; o disco não. Plano, progresso e lista de critérios ficam em arquivo e são relidos a cada volta.
2. **Uma unidade por volta.** Um critério ou um ticket por sessão, com contexto limpo.
3. **Parada determinística.** O laço para por um sinal verificável (testes verdes, critério `passa: true`), por teto de voltas ou de custo, ou por repetição sem progresso. Sem regra de parada, a maior parte do gasto não melhora nada.
4. **Quem faz não julga.** O avaliador é outro agente, de contexto novo, e de preferência um comando determinístico (pytest, ruff, Playwright) antes de qualquer juiz LLM.
5. **O teste é intocável.** Se uma mudança pode alterar a checagem que a julga, a checagem está quebrada.
6. **Raio de explosão pequeno.** Permissões por nível (observar → agir), branch ou checkpoint por unidade, escalada para humano depois de 3 rodadas falhas.
7. **Relato fixo.** `PASS|FAIL <checagem>: <motivo>`, legível por máquina e por gente.

## O que o Lastro já tem

| Peça do harness | Já existe | Falta |
| --- | --- | --- |
| Fila de trabalho | Jira `LST` + espelho `shared-docs/board/` | estado "pronto para o laço" |
| Especificação | `/to-spec`, `/to-tickets`, critérios no card | critérios em formato verificável por máquina |
| Estado por card | `card.md` | `progresso.md` e `criterios.json` (`passa`) |
| Gerador | `/implement`, especialistas em `.claude/agents/` | — |
| Avaliador | `qa-secao`, Playwright, `scripts/relatorio_qa.py` | rodar como agente separado, de contexto novo |
| Contrapressão | `pytest`, `ruff`, `conferir_board.py` | um único `portao` que rode tudo e devolva `PASS/FAIL` |
| Conhecimento | Caixa (`caixa/global/`, `uv run lastro buscar`), `docs/memory/` | conferência obrigatória antes de agir (passo 0) |
| Parada e custo | — | teto de voltas, escalada após 3 falhas, detecção de repetição |

## Proposta: o harness do Lastro

Um laço só, em quatro papéis, todos lendo e escrevendo arquivos do card:

```
passo 0  conferir     Caixa + índice de memória + board (o que já sabemos?)
passo 1  planejar     card → criterios.json (cada critério com comando que prova)
passo 2  construir    1 critério por volta, contexto novo, commit pequeno
passo 3  portão       pytest + ruff + Playwright + checagem do critério  → PASS/FAIL
passo 4  avaliar      qa-secao (contexto novo) confere evidência, gera relatório
parada               todos os critérios PASS e relatório anexado  → em-qa no Jira
                     ou 3 FAIL seguidos no mesmo critério / teto de voltas → bloqueado + comentário
```

Arquivos por card (`shared-docs/board/<coluna>/LST-n-slug/`):

- `criterios.json`: `[{id, texto, prova: "<comando>", passa: false, tentativas: 0}]`. Só o portão muda `passa`; o construtor não edita.
- `progresso.md`: uma linha por volta (data, critério, resultado, próximo passo). Lido no começo de cada volta.
- `docs/testes/LST-n/relatorio.json` → `.docx` anexado ao Jira (já é regra).

Modos de rodar, do mais vigiado ao mais solto:

1. Sessão interativa com `/goal` (condição: `scripts/portao.py LST-n` sai 0).
2. Laço local headless: `scripts/laco.sh LST-n` chama `claude -p` com contexto novo até o portão passar ou o teto.
3. Tarefa agendada na nuvem para cards marcados `laco` no Jira.

## Decisões para o grill

1. Commit direto na `main` (hoje) ou branch `LST-n` por card no laço, com merge só depois do avaliador? O laço autônomo pede branch.
2. Teto padrão: quantas voltas e quanto tempo por card?
3. Quem pode marcar um card para rodar sozinho: só o Tiago, ou o PO da seção?
4. Quais ações nunca entram no laço (deploy, variável no Render, migração em produção, e-mail para cliente)?
5. O avaliador pode devolver o card sozinho ou só comenta?
