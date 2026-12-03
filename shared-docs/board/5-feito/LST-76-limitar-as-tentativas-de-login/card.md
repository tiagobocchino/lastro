---
chave: LST-76
jira: https://adelecrm.atlassian.net/browse/LST-76
secao: NUC
status: feito
especialista: engenheiro-backend
---

# Limitar as tentativas de login

**Origem:** SEG-03 do QA do LST-73 (`docs/testes/LST-73/seguranca/relatorio.docx`). 30 senhas erradas seguidas no admin devolveram 401, sem 429 nem bloqueio; o login certo entrou logo depois. `/api/login` (`lastro/api.py:169`) não tem limitador.

**Por quê:** sem limite, uma senha pode ser descoberta por tentativa.

## Critérios de aceite

- [x] Depois de 5 senhas erradas em 15 min para o mesmo e-mail, o login responde 429 com espera crescente, mesmo com a senha certa · prova: `uv run pytest -q tests/test_seguranca.py -k login_limite`
- [x] Limite também por IP; tentativa barrada fica no rastro; os testes de login seguem verdes · prova: `uv run pytest -q tests/test_seguranca.py tests/test_contas.py` · depende: C01

**Especialista:** engenheiro-backend

**Verificação:** pytest + ruff; depois da entrega, conferir o 429 em produção com poucas tentativas (SEG-MT3).

**Gravidade:** alta. Correção só depois do ok do Tiago.

## Entrega (03/12/2026)

Branch `LST-76`. 5 erros por e-mail ou 20 por IP em 15 min → 429 com Retry-After (60 s dobrando até 15 min), mesmo com a senha certa; acerto zera o e-mail; `login_barrado` no rastro; tela avisa a espera. Suíte 510 ok; QA Playwright 5/5; relatório `docs/testes/LST-76/relatorio.docx` (8/8) anexo no Jira. Contador em memória (uma instância). Aguarda aval para o merge na main.

No ar em 03/12/2026 (main e6f640b), com aval do Tiago; conferido em produção.
