# 06: Avaliador de contexto novo: relatório, devolução ou em-qa

**What to build:** Com tudo PASS, `avaliar LST-n` chama um avaliador de contexto novo (qa-secao + Playwright; injetável nos testes) que gera o relatório padrão (`relatorio.json` → `.docx`). Reprovou: devolve o critério ao laço com o motivo, contando tentativa. Aprovou: anexa o relatório ao Jira, põe em-qa e move o board.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Avaliador falso que reprova devolve o critério e o laço retoma
- [ ] Avaliador que aprova gera o .docx, anexa (Jira falso) e põe em-qa
- [ ] Avaliador recebe só card, relatório anterior e acesso à aplicação (prompt conferido)
