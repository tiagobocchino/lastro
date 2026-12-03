---
chave: LST-76
jira: https://adelecrm.atlassian.net/browse/LST-76
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Limitar as tentativas de login

**Origem:** SEG-03 do QA do LST-73 (`docs/testes/LST-73/seguranca/relatorio.docx`). 30 senhas erradas seguidas no admin devolveram 401, sem 429 nem bloqueio; o login certo entrou logo depois. `/api/login` (`lastro/api.py:169`) não tem limitador.

**Por quê:** sem limite, uma senha pode ser descoberta por tentativa.

## Critérios de aceite

- [ ] Depois de 5 senhas erradas em 15 min para o mesmo e-mail, o login responde 429 com espera crescente, mesmo com a senha certa · prova: `uv run pytest -q tests/test_seguranca.py -k login_limite`
- [ ] Limite também por IP; tentativa barrada fica no rastro; os testes de login seguem verdes · prova: `uv run pytest -q tests/test_seguranca.py tests/test_contas.py` · depende: C01

**Especialista:** engenheiro-backend

**Verificação:** pytest + ruff; depois da entrega, conferir o 429 em produção com poucas tentativas (SEG-MT3).

**Gravidade:** alta. Correção só depois do ok do Tiago.
