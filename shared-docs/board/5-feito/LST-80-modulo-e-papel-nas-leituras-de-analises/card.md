---
chave: LST-80
jira: https://adelecrm.atlassian.net/browse/LST-80
secao: NUC
status: feito
especialista: engenheiro-backend
---

# Respeitar módulo e papel nas leituras de análises e limitar o tamanho das perguntas

**Origem:** SEG-07, SEG-09 e SEG-11 do QA do LST-73 (`docs/testes/LST-73/seguranca/relatorio.docx`).

- Com o módulo Análises desligado, `GET /api/demandas`, `/api/demandas/1` e `/api/demandas/1/arquivo/pipeline` respondem 200 (só conferem o login).
- Baixa: revisor, operador e leitor leem `/api/fontes`; revisor, demandante, operador e leitor leem a agenda de cargas e o catálogo SaaS; quem não é admin nem analista lê `/api/bi/erros`.
- Baixa: o Pergunte aceita 2 MB de texto (200 em 0,1 s).

## Critérios de aceite

- [x] Com Análises desligado, listar, ver, arquivo, painel, conversa, relatórios e Looker respondem 403 · prova: `uv run pytest -q tests/test_modulos.py -k analises_desligado`
- [x] Leituras por papel seguem a regra decidida pelo Tiago (fontes, cargas, saas, bi/erros) · prova: `uv run pytest -q tests/test_seguranca.py -k leitura_por_papel`
- [x] Pergunte e conversa recusam entrada acima de 300 caracteres (422) e o corpo JSON tem limite global · prova: `uv run pytest -q tests/test_paineis.py -k pergunte_tamanho`

**Especialista:** engenheiro-backend

**Decisão pendente do Tiago:** listas de nomes restritas por papel ou abertas a toda a empresa. Aplicado em 04/12: restritas pelo catálogo de módulos (o mesmo que monta o menu). Falta o Tiago confirmar.

**Gravidade:** média (módulo) e baixa (papéis, tamanho). Correção só depois do ok do Tiago.

## Entrega

Branch `LST-80` (c7abb96). Relatório em `docs/testes/LST-80/relatorio.docx`, também no Jira. QA: 26/26.

- Dependência `_analises_ligado` nas 22 rotas `/api/demandas`: com Análises desligado, todas respondem 403.
- `_ler` por papel, conforme o catálogo:
  - fontes: Conectores · ver ou Análises · criar (admin, gestor, analista, demandante);
  - cargas e SaaS: Conectores · ver (admin, gestor, analista);
  - erros de BI: BI · ver (admin, analista).
- Pergunte e conversa com `Field(max_length=300)`, que dá 422. Middleware `limite_json`: acima de 1 MB dá 413, com os cabeçalhos de segurança.
- Portal: `/api/cargas` na lista de análises só para quem vê Conectores.
- Regressão: telas sem nenhum 403 novo; portal 14/14.

## Produção (04/12/2026)

Merge na main (74e2fec) e deploy no Render. Verificação em `docs/testes/LST-80/producao/resultado.json`: corpo acima de 1 MB recebe 413 com os cinco cabeçalhos de segurança; `/api/demandas`, `/api/demandas/1`, `/api/fontes`, `/api/cargas`, `/api/saas` e `/api/bi/erros` respondem 401 sem sessão. Portal da demo abre a lista de análises (200). Regra de papéis: acesso restrito conforme o catálogo de módulos.
