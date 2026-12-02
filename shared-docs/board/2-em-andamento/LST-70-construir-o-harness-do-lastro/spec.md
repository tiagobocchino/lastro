# LST-70 · Spec: harness do Lastro

Base: `docs/pesquisa/harness-de-agentes.md` e o grill em `questions.md` (02/12/2026). Triagem: `ready-for-agent`.

## Problem Statement

Hoje cada card anda porque o Tiago ou uma sessão longa empurra cada passo. A sessão carrega o acervo inteiro no contexto, escolhe agentes e skills de cabeça, julga o próprio trabalho e às vezes declara "passou" sem prova (no LST-57 a tela dizia Gemini e o rastro dizia palavras-chave). O resultado é gasto de tokens, contexto contaminado, alucinação e o Tiago virando o portão de qualidade. A Caixa de Ferramentas e o índice de memória existem, mas ninguém é obrigado a consultá-los antes de agir.

## Solution

Um único harness para o Lastro, mesclado ao método (Jira + board, grill, spec, tickets, QA com relatório). Para cada card, o harness:

1. **Roteia** (passo 0): lê o card e busca no índice de memória, na Caixa, no inventário de agentes e de skills e nas verificações da seção; decide quais agentes e skills atuam e quais notas entram no contexto. Só isso vai para o agente, nunca o acervo inteiro.
2. **Planeja**: transforma os critérios de aceite em `criterios.json`, cada critério com a prova (comando) que o confirma.
3. **Constrói em laço**: uma unidade por volta, contexto novo a cada volta, na branch `LST-n` do card. Critérios ou tickets sem dependência entre si rodam **em paralelo**, cada agente no seu worktree isolado.
4. **Passa pelo portão**: pytest, ruff, Playwright e as provas do card, com relato `PASS|FAIL <checagem>: <motivo>`. Só o portão muda `passa`.
5. **Avalia**: um avaliador de contexto novo (qa-secao) refaz o QA em tela, gera o relatório padrão e anexa ao Jira. Se reprovar, devolve sozinho ao construtor.
6. **Para**: todos os critérios PASS e relatório anexado → em-qa; ou 8 voltas, ou 3 FAIL seguidos no mesmo critério → bloqueado, com comentário no Jira.
7. **Libera**: merge na `main` (deploy) só com Playwright ≥ 99% dos casos reais passando e evidências; mudança destrutiva no banco, segredo, variável ou remoção pede o aval do Tiago.

## User Stories

1. Como Tiago, quero mandar um card para o harness com um comando, para que ele ande sem eu empurrar cada passo.
2. Como Tiago, quero que o harness consulte índice, Caixa, agentes e skills antes de qualquer ação, para cumprir a regra máxima 10 sem depender de lembrança.
3. Como agente construtor, quero receber só as notas, o agente e a skill relevantes ao card, para trabalhar com contexto pequeno e sem acervo inútil.
4. Como Tiago, quero ver no card qual agente, quais skills e quais notas o roteador escolheu e por quê (pontuação da busca), para auditar a escolha.
5. Como roteador, quero ranquear agentes e skills pela descrição do frontmatter com a mesma busca da Caixa (FTS5 + RRF), para escolher de forma determinística e reprodutível, sem chamar LLM.
6. Como roteador, quero somar a seção do card (`secoes.yaml`) para trazer especialistas e verificações da seção.
7. Como Tiago, quero que o roteador avise quando nenhuma nota da Caixa ou da memória casar com o card, para saber que ali falta conhecimento (insumo do LST-71).
8. Como planejador, quero gerar `criterios.json` a partir dos critérios de aceite do card, com prova, `passa: false` e `tentativas: 0`, para o laço ter um alvo verificável.
9. Como Tiago, quero que um critério sem prova executável seja recusado no plano, para não existir critério que só um LLM julga.
10. Como construtor, quero ler `progresso.md` e o `git log` da branch no começo de cada volta, para continuar de onde a volta anterior parou sem herdar contexto.
11. Como construtor, quero trabalhar um critério por volta, para manter o commit pequeno e a causa de uma falha óbvia.
12. Como harness, quero rodar em paralelo os critérios ou tickets sem dependência, cada um num worktree isolado, para encurtar o tempo e isolar contextos.
13. Como harness, quero juntar na branch do card só o que passou no portão, para um agente paralelo não quebrar o trabalho do outro.
14. Como portão, quero rodar pytest, ruff, Playwright e as provas do card e escrever `PASS|FAIL <checagem>: <motivo>`, para o resultado ser legível por gente e por máquina.
15. Como portão, quero ser o único a mudar `passa` e `tentativas` em `criterios.json`, para o construtor não se autoaprovar.
16. Como Tiago, quero que uma mudança que altere os testes ou o próprio portão seja acusada, para nenhuma checagem ser enfraquecida pela mudança que ela julga.
17. Como harness, quero parar o card em 8 voltas, para limitar gasto quando ele não converge.
18. Como harness, quero marcar bloqueado e comentar no Jira depois de 3 FAIL seguidos no mesmo critério, com o último motivo, para o Tiago entrar só quando precisa.
19. Como harness, quero detectar volta sem progresso (mesmo diff ou mesma falha repetida), para parar antes do teto.
20. Como Tiago, quero ver em `progresso.md` uma linha por volta (hora, critério, agente, resultado, tokens, duração), para saber quanto cada card custou.
21. Como avaliador, quero começar com contexto novo e só o card, o relatório anterior e o acesso à aplicação, para julgar sem o viés de quem construiu.
22. Como avaliador, quero rodar o Playwright em 375 e 1440 px, console, axe e rastro, e gerar o relatório padrão (`relatorio.json` → `.docx`), para cumprir a regra de QA antes de entregar.
23. Como avaliador, quero devolver o card ao construtor com o motivo quando reprovar, contando como falha no teto, para o ciclo seguir sem o Tiago.
24. Como avaliador, quero anexar o relatório ao Jira e pôr o rótulo em-qa quando aprovar, para o Tiago revisar com evidência.
25. Como Tiago, quero que o merge na `main` aconteça sozinho só com Playwright ≥ 99% dos casos reais passando e evidências anexadas, para o deploy automático ser seguro.
26. Como Tiago, quero que migração destrutiva (DROP, DELETE em massa, remoção de coluna ou de RLS), mudança de segredo ou variável e qualquer remoção parem o laço pedindo meu aval, para nada que comprometa o sistema ir ao ar sem mim.
27. Como harness, quero conferir a conta ativa de cada ferramenta (Jira, Supabase, GitHub) no início, para cumprir a regra máxima 7.
28. Como Tiago, quero que o harness atualize Jira, board e `card.md` a cada mudança de estado, para Jira e board andarem juntos.
29. Como Tiago, quero rodar o harness em três modos (uma volta interativa, laço local headless, tarefa agendada na nuvem), para escolher o grau de autonomia.
30. Como Tiago, quero retomar um card parado de onde parou, porque o estado está todo em disco.
31. Como Tiago, quero um modo "só roteia" que mostra o plano sem executar nada, para conferir a escolha antes de gastar tokens.
32. Como desenvolvedor do harness, quero trocar construtor e avaliador por comandos falsos nos testes, para testar o laço inteiro sem chamar LLM.
33. Como Tiago, quero que nenhum token, chave ou senha apareça em `progresso.md`, relatório ou comentário, para cumprir a regra de segredos.
34. Como Tiago, quero um card piloto rodado do começo ao em-qa pelo harness, para confiar no harness antes de usá-lo em tudo.

## Implementation Decisions

- **Ferramenta de desenvolvimento, fora do produto.** O harness não é um agente do produto (`lastro/agents/`); é ferramenta do time, com subcomandos de linha de comando: `rotear`, `planejar`, `portao`, `laco`, `avaliar`, `liberar`, `status`.
- **Roteador reaproveita a Caixa.** A busca FTS5 + RRF da Caixa (ADR 0001) ganha um índice auxiliar com três coleções: notas de `docs/memory/`, descrições dos agentes e descrições das skills. A saída é um `rota.json` com notas (top k e pontuação), agente principal, skills e verificações da seção. Determinístico, sem LLM.
- **Estado por card no espelho do board**, na pasta do card: `rota.json`, `criterios.json`, `progresso.md`. O `relatorio.json` continua em `docs/testes/LST-n/`.
- **Formato de `criterios.json`:** lista de `{id, texto, prova, passa, tentativas, ultimo_motivo, depende_de}`. `depende_de` define o que pode rodar em paralelo.
- **Construtor:** `claude -p` headless com contexto novo, prompt montado a partir de `rota.json`, do critério da volta e de `progresso.md`. Agente e skills vêm do roteador. Consumo de tokens lido da saída JSON do `claude`.
- **Paralelismo:** cada critério ou ticket independente roda num git worktree próprio, derivado da branch `LST-n`. Uma volta só entra na branch do card depois de PASS no portão do worktree. Limite de agentes simultâneos configurável (padrão 3).
- **Portão:** executa as checagens e as provas, grava uma linha `PASS|FAIL` por checagem e atualiza `criterios.json`. Sai 0 só com tudo PASS. Acusa FAIL quando o diff toca testes existentes ou o próprio harness sem que o critério peça isso.
- **Parada:** teto de 8 voltas por card; 3 FAIL seguidos no mesmo critério → rótulo bloqueado + comentário; volta sem progresso (mesma falha e diff vazio) também para.
- **Avaliador:** `claude -p` de contexto novo com a skill qa-secao e o Playwright; usa o gerador de relatório já existente; reprovou → devolve o critério com motivo (conta tentativa).
- **Liberação:** merge na `main` automático só se o relatório tiver ≥ 99% dos casos executados em "passou" e evidência anexada no Jira, e se a guarda de risco não acusar nada. A guarda varre o diff atrás de DROP, DELETE ou TRUNCATE, remoção de coluna, tabela ou política RLS, mudança de configuração de deploy ou de variáveis, e apagamento de arquivo versionado. Qualquer acusação para e pede o aval do Tiago.
- **Jira e board:** as transições seguem a skill fluxo-jira (Fazendo, em-qa, bloqueado). Cada mudança de estado do harness move o espelho e commita `shared-docs/` na `main`.
- **Regras máximas viram código:** passo 0 com conta ativa (regra 7) e roteamento (regra 10); nenhuma ação de remoção no laço (regra 8).
- **ADR novo:** "harness de desenvolvimento com branch por card e portão determinístico", porque muda o hábito de commit direto na `main`.

## Testing Decisions

- **Um teste vale pelo comportamento externo:** arquivos gravados, código de saída, linhas `PASS|FAIL`, estado da branch e chamadas registradas ao Jira falso. Nunca pela estrutura interna.
- **Costura única: a linha de comando do harness.** Os testes rodam os subcomandos num repositório git temporário com um card falso e trocam construtor, avaliador e Jira por comandos falsos injetados por configuração. Exemplos: um construtor que faz o critério passar, um que falha sempre, um que mexe num teste, um que escreve DROP TABLE.
- **Cenários obrigatórios:**
  - card verde chega a em-qa;
  - 3 FAIL seguidos → bloqueado;
  - teto de 8 voltas;
  - volta sem progresso para;
  - construtor que altera teste é acusado;
  - diff destrutivo pede aval;
  - dois critérios independentes rodam em paralelo e só os que passaram entram na branch;
  - o roteador escolhe o agente e as notas esperados para um card de exemplo;
  - nenhum segredo nos arquivos gerados.
- **Antecedentes no repositório:** testes da Caixa (busca e RRF), `tests/test_portal_js.py` (checagem estática), testes de infraestrutura com arquivo temporário e o gerador de relatório de QA.
- **Card piloto:** prova de ponta a ponta com o `claude` real, fora da suíte automática.

## Out of Scope

- Agente do produto para clientes: o harness é só do time.
- Trocar o Jira ou o board.
- Escrever as notas que faltam na Caixa: isso é o LST-71. O roteador só aponta a lacuna.
- Agendamento na nuvem além de documentar como usar: fica para depois do piloto.
- Qualquer deploy, migração destrutiva ou mudança de segredo sem o aval do Tiago.

## Further Notes

- Fontes: Huntley (Ralph), Anthropic (*Effective harnesses for long-running agents* e o harness de três agentes), blakecrosley (*Loop engineering*), OpenRouter, AIMultiple.
- O LST-71 (Caixa e índices) alimenta diretamente a qualidade do roteador; o LST-73 (teste completo) é um bom segundo card para o harness depois do piloto.
- Costura proposta para confirmar com o Tiago: a linha de comando do harness, com construtor, avaliador e Jira injetáveis.
