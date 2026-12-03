---
chave: LST-81
jira: https://adelecrm.atlassian.net/browse/LST-81
secao: NUC
status: em-andamento
especialista: engenheiro-frontend
---

# Esconder o campo Parcelas e corrigir a acessibilidade do portal

**Origem:** TEL-05, TEL-12 e TEL-13 do QA do LST-73 (`docs/testes/LST-73/telas/relatorio.docx`).

- O campo Parcelas aparece com repetição "não repete" e "todo mês" (hidden=true, display grid, 75 px), no local e em produção. Causa: `label { display: grid }` em `lastro/web/index.html:34` vence o `[hidden]` do `label.so-parcelas` (`lastro/web/app.js:1603`). Ver `docs/memory/css-display-vence-hidden.md`.
- Baixa: contraste do selo `.aprovada.status` em 375 px; `.tabela.bloco` rolável sem foco por teclado.

## Critérios de aceite

- [ ] Regra global `[hidden] { display: none !important }` no portal; Parcelas só aparece com "parcelado" · prova: `uv run pytest -q tests/test_portal_js.py -k hidden_global`
- [ ] Fluxo F4 sem falhas em 375 e 1440 px · prova: `node docs/testes/LST-73/roteiros/fluxos.cjs F4` (0 falhou no resultado.json)
- [ ] axe sem color-contrast nem scrollable-region-focusable nas telas do roteiro · prova: `node docs/testes/LST-73/roteiros/telas.cjs` (axe vazio no resultado.json)

**Especialista:** engenheiro-frontend

**Gravidade:** média (Parcelas) e baixa (acessibilidade). Correção só depois do ok do Tiago.
