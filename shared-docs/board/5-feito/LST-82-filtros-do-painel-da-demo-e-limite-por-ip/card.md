---
chave: LST-82
jira: https://adelecrm.atlassian.net/browse/LST-82
secao: MKT
status: feito
especialista: engenheiro-frontend
---

# Fazer os filtros do painel da demonstração funcionarem e travar o limite por IP

**Origem:** TEL-09 e TEL-15 do QA do LST-73 (`docs/testes/LST-73/telas/relatorio.docx`).

- Os filtros do painel da demo no site não respondem: o iframe usa `sandbox` sem `allow-scripts` (`site/demo.js:132`) e o painel traz 2 `<script>`; console: "Blocked script execution in 'about:srcdoc'". Menor: título "Valor orcado" sem cedilha.
- O limite da demo por IP usa o primeiro valor do X-Forwarded-For (`lastro/api.py:1932`), que o visitante controla; pode ser contornado atrás do proxy.

## Critérios de aceite

- [x] Painel da demo com `sandbox="allow-scripts"` (sem allow-same-origin); escolher um vendedor no filtro muda os números, com captura em 375 e 1440 px · prova: `QA_ACRESCENTAR=1 node docs/testes/LST-73/roteiros/fluxos.cjs F6` (0 falhou no resultado.json)
- [x] `_ip` usa o IP real atrás do proxy; X-Forwarded-For forjado não escapa do limite · prova: `uv run pytest -q tests/test_demo.py -k ip_forjado`
- [x] Títulos do painel com acento ("Valor orçado") · prova: `uv run pytest -q tests/test_demo.py -k titulo_acentuado`

**Especialista:** engenheiro-frontend com engenheiro-backend

**Gravidade:** média. Correção só depois do ok do Tiago.

## Entrega (03/12/2026)

Branch `LST-82`. Iframe da demo com `sandbox="allow-scripts"` (filtro muda os números em 375 e 1440 px); `_ip` por ordem de confiança (CF-Connecting-IP, True-Client-IP, último X-Forwarded-For, socket); teste do título "Valor orçado". Suíte 518 ok; F6 14/14; landing 23/23. Relatório `docs/testes/LST-82/relatorio.docx` (20/20) anexo no Jira. Depois do deploy: conferir em produção que cabeçalhos forjados não escapam do limite. Aguarda aval para o merge na main.

## Produção da correção do True-Client-IP (03/12/2026, merge 9e082ae)

P5 em `docs/testes/LST-82/producao/resultado.json`: 22 logins errados com o mesmo True-Client-IP forjado deram 22 × 401 e nenhum 429. O IP do visitante não vem mais desse cabeçalho.
