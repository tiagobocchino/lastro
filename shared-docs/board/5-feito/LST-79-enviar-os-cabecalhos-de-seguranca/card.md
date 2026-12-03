---
chave: LST-79
jira: https://adelecrm.atlassian.net/browse/LST-79
secao: NUC
status: feito
especialista: engenheiro-backend
---

# Enviar os cabeçalhos de segurança no portal, no site e na API

**Origem:** SEG-04 e SEG-05 do QA do LST-73 (`docs/testes/LST-73/seguranca/relatorio.docx`). Nenhuma resposta (local e produção) traz Content-Security-Policy, X-Frame-Options, Strict-Transport-Security, X-Content-Type-Options ou Referrer-Policy.

**Por quê:** sem CSP, um XSS que escape do `esc()` leva o token do sessionStorage; sem X-Frame-Options o portal pode ser emoldurado por outro site.

## Critérios de aceite

- [x] `/`, `/site/`, `/web/` e `/api/me` trazem os 5 cabeçalhos; a moldura do dashboard (srcdoc, sandbox) continua funcionando · prova: `uv run pytest -q tests/test_seguranca.py -k cabecalhos`
- [x] CSP sem `unsafe-inline` em script, ou com hash; portal e site sem erro de console em 375 e 1440 px · prova: `QA_URL=http://127.0.0.1:8000 node docs/testes/LST-73/roteiros/telas.cjs` (console vazio no resultado.json)

**Especialista:** engenheiro-backend com engenheiro-frontend

**Gravidade:** média. Correção só depois do ok do Tiago.

## Entrega

Branch `LST-79` (0de5c73). Relatório em `docs/testes/LST-79/relatorio.docx`, também anexado ao Jira. QA: 22/22.

- Middleware `cabecalhos_seguranca` (`lastro/api.py`): os 5 cabeçalhos em toda resposta. `/docs` e `/redoc` ficam sem CSP, porque usam script de CDN.
- CSP: `script-src 'self'` mais o sha256 do script do painel, calculado na subida. Estilo inline liberado. Fontes do painel vêm do Google Fonts. `frame-ancestors 'none'`.
- Script inline da landing movido para `site/pagina.js`.
- Roteiros de QA injetam o axe por `page.evaluate`, porque a CSP barra o script inline injetado.
- Regressão:
  - telas: 100 medições sem nenhum erro de CSP. Só o passo `admin-looker-1` do roteiro falha, como já registrado no LST-81.
  - F6 14/14, landing 23/23, portal 14/14.

## Produção (03/12/2026, merge 9e082ae)

No ar cerca de 60 s depois do push. Evidência em `docs/testes/LST-79/producao/`.
- Os 5 cabeçalhos aparecem em `/`, `/site/`, `/web/` e `/api/me` atrás da Cloudflare, com o mesmo hash do painel. `/docs` tem 4 cabeçalhos e fica sem CSP.
- QA Playwright 10/10:
  - cabeçalhos;
  - landing e demo (painel no iframe com filtro) em 375 e 1440 px;
  - tela de login do portal.
- Nenhuma violação de CSP e console limpo.
