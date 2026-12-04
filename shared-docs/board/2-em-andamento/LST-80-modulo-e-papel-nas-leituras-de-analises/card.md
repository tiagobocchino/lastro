---
chave: LST-80
jira: https://adelecrm.atlassian.net/browse/LST-80
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Respeitar módulo e papel nas leituras de análises e limitar o tamanho das perguntas

**Origem:** SEG-07, SEG-09 e SEG-11 do QA do LST-73 (`docs/testes/LST-73/seguranca/relatorio.docx`).

- Com o módulo Análises desligado, `GET /api/demandas`, `/api/demandas/1` e `/api/demandas/1/arquivo/pipeline` respondem 200 (só conferem o login).
- Baixa: revisor, operador e leitor leem `/api/fontes`; revisor, demandante, operador e leitor leem a agenda de cargas e o catálogo SaaS; quem não é admin nem analista lê `/api/bi/erros`.
- Baixa: o Pergunte aceita 2 MB de texto (200 em 0,1 s).

## Critérios de aceite

- [ ] Com Análises desligado, listar, ver, arquivo, painel, conversa, relatórios e Looker respondem 403 · prova: `uv run pytest -q tests/test_modulos.py -k analises_desligado`
- [ ] Leituras por papel seguem a regra decidida pelo Tiago (fontes, cargas, saas, bi/erros) · prova: `uv run pytest -q tests/test_seguranca.py -k leitura_por_papel`
- [ ] Pergunte e conversa recusam entrada acima de 300 caracteres (422) e o corpo JSON tem limite global · prova: `uv run pytest -q tests/test_paineis.py -k pergunte_tamanho`

**Especialista:** engenheiro-backend

**Decisão pendente do Tiago:** listas de nomes restritas por papel ou abertas a toda a empresa.

**Gravidade:** média (módulo) e baixa (papéis, tamanho). Correção só depois do ok do Tiago.
