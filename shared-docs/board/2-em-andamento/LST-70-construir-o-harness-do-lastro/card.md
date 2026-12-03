---
chave: LST-70
jira: https://adelecrm.atlassian.net/browse/LST-70
secao: OPS
status: em-andamento
especialista: engenheiro-backend
---

# Construir o harness do Lastro para rodar cards com autonomia

**Por quê:** cards rodando sozinhos em laço, com estado em disco, portão determinístico e avaliador separado. **Estudo:** `docs/pesquisa/harness-de-agentes.md`.

## Critérios de aceite

- [ ] Grill respondido sobre as 5 decisões do estudo (branch por card, teto, quem libera, ações proibidas, poder do avaliador)
- [ ] Passo 0 do laço: conferir Caixa, índice de memória e board antes de agir
- [ ] `criterios.json` e `progresso.md` por card; só o portão muda `passa`
- [ ] `scripts/portao.py LST-n` devolve `PASS|FAIL <checagem>: <motivo>` e sai 0 só com tudo PASS
- [ ] Laço headless com contexto novo por volta, teto de voltas e escalada após 3 FAIL seguidos
- [ ] Avaliador qa-secao de contexto novo gera o relatório padrão e anexa ao Jira
- [ ] Um card piloto rodado pelo laço até em-qa, com relatório

## Andamento (02/12)

- **T01 a T03 feitos:** `rotear`, `planejar` e `portao`.
  - O portão respeita `depende:`: um critério cuja dependência não passou fica "aguarda Cnn", sem contar tentativa.
- **T04 feito:** `uv run python -m harness laco LST-n`.
  - **O que faz:** cria ou retoma a branch `LST-n`. Cada volta pega um critério, chama o construtor (`claude -p`, trocável em `construtor.cmd`), roda o portão, grava `progresso.md` e commita na branch, nunca na `main`.
  - **Quando para:** com tudo PASS (sai 0, em-qa-pronto); com 8 voltas; com 3 FAIL seguidos; numa volta sem progresso; quando a integridade é violada; ou quando as checagens gerais falham com tudo em PASS.
  - **Bloqueado:** grava `bloqueado:` e uma seção no card. O Jira recebe aviso pelo `jira.cmd`; sem esse comando, aparece "Jira pendente", e a ligação real fica para o T08.
- **T05 feito:** paralelismo no laço.
  - **Como roda:** critérios sem dependência pendente rodam juntos, até 3 (`laco.paralelo` no `harness.yaml`). Cada um roda num worktree solto (`--detach`) dentro de `.git/harness-worktrees/`.
  - **O que entra na branch:** só o critério que passou no portão do worktree entra na branch do card, por merge. Um conflito não entra e conta como FAIL.
  - **Juiz final:** depois da rodada, o portão roda de novo na branch.
  - **Limpeza:** o laço não cria nenhuma branch temporária, e os worktrees são removidos ao fim da rodada, mesmo com erro.
  - **Teto:** cada critério rodado conta 1 volta.
- **T06 feito:** avaliador (`uv run python -m harness avaliar LST-n`, também chamado pelo laço quando o portão dá tudo PASS).
  - **O que ele recebe:** um `claude -p` novo (trocável em `avaliador.cmd`), com só o card, o relatório anterior e o endereço da aplicação (`aplicacao.url`). Ele escreve `docs/testes/LST-n/relatorio.json`, e o `vinculo` de cada caso aponta os critérios.
  - **Reprovou:** os critérios ligados ao caso que falhou voltam ao laço com o motivo, e a devolução é contada. Com 3 devoluções o card fica bloqueado.
  - **Aprovou:** gera o `.docx`, anexa pelo `jira.cmd` (rótulo em-qa) e move o card para `3-em-revisao`.
  - **Regra:** se o avaliador mexer fora do relatório, o card é bloqueado.
  - **Coluna de bloqueio:** bloquear agora move o card para `4-bloqueado`. Ao retomar, o laço o devolve a `2-em-andamento`.
  - **Dependência nova:** `python-docx` entrou no grupo dev.
- **T07 feito (03/12):** liberação (`uv run python -m harness liberar LST-n`, na branch do card).
  - **Quando faz merge na `main` e push (deploy):** todos os critérios em PASS; o portão verde de novo na hora; ≥ 99% dos casos executados em "passou" com evidência no disco; `relatorio_anexado:` no card, que o avaliador grava só com o Jira confirmando; e a guarda de risco limpa.
  - **O que a guarda acusa:** SQL destrutivo (DROP, DELETE FROM, TRUNCATE, ALTER … DROP, RLS desligada; fora de testes e documentos); mudança de deploy ou de variáveis (Dockerfile, render.yaml, workflows, .env); arquivo versionado apagado; chave de API no diff.
  - **Quando acusa:** não faz merge e pede o aval no Jira com a impressão do diff. O Tiago escreve `aval: <impressão>` no card. Se o código mudar depois, a impressão muda e o aval vence. Nenhum agente escreve `aval:`.
  - **Push:** fica desligado com `liberacao.push: false`, como nos testes.
- **T08 preparado (03/12), falta o piloto na máquina do Tiago:**
  - **Jira de verdade:** `harness/jira_rest.py` (API REST, com `JIRA_EMAIL` e `JIRA_API_TOKEN` no ambiente ou no `.env`, nunca no git). Em em-qa: anexo, rótulo em-qa e comentário. Em bloqueado: rótulo e comentário. Em aval e liberado: só comentário.
  - **`harness.yaml`:** construtor `claude -p --agent {agente}` (o agente vem da rota) com ferramentas limitadas a ler, editar, pytest, ruff e git de leitura; avaliador com Playwright e sem edição de código; `jira.cmd` ligado.
  - **Piloto:** LST-75 (o MEL-02 do LST-57: um aviso só quando o Gemini cai), com 2 critérios e provas.
  - **Documentação:** AGENTS.md cita o harness como caminho padrão e a regra de que só o Tiago escreve `aval:`; modelo de card da skill `fluxo-jira` com `· prova:`; skill nova `harness`.
