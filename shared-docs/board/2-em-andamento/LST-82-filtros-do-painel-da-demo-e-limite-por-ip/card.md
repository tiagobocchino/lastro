---
chave: LST-82
jira: https://adelecrm.atlassian.net/browse/LST-82
secao: MKT
status: em-andamento
especialista: engenheiro-frontend
---

# Fazer os filtros do painel da demonstração funcionarem e travar o limite por IP

**Origem:** TEL-09 e TEL-15 do QA do LST-73 (`docs/testes/LST-73/telas/relatorio.docx`).

- Os filtros do painel da demo no site não respondem: o iframe usa `sandbox` sem `allow-scripts` (`site/demo.js:132`) e o painel traz 2 `<script>`; console: "Blocked script execution in 'about:srcdoc'". Menor: título "Valor orcado" sem cedilha.
- O limite da demo por IP usa o primeiro valor do X-Forwarded-For (`lastro/api.py:1932`), que o visitante controla; pode ser contornado atrás do proxy.

## Critérios de aceite

- [ ] Painel da demo com `sandbox="allow-scripts"` (sem allow-same-origin); escolher um vendedor no filtro muda os números, com captura em 375 e 1440 px · prova: `QA_ACRESCENTAR=1 node docs/testes/LST-73/roteiros/fluxos.cjs F6` (0 falhou no resultado.json)
- [ ] `_ip` usa o IP real atrás do proxy; X-Forwarded-For forjado não escapa do limite · prova: `uv run pytest -q tests/test_demo.py -k ip_forjado`
- [ ] Títulos do painel com acento ("Valor orçado") · prova: `uv run pytest -q tests/test_demo.py -k titulo_acentuado`

**Especialista:** engenheiro-frontend com engenheiro-backend

**Gravidade:** média. Correção só depois do ok do Tiago.
