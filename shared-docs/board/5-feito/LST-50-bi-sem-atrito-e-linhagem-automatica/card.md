---
chave: LST-50
jira: https://adelecrm.atlassian.net/browse/LST-50
secao: NUC
status: feito
especialista: engenheiro-de-dados
---

# BI sem atrito E · linhagem automática por painel

**Plano:** `docs/planos/bi-sem-atrito.md`, brinde.

## Critérios de aceite

- [x] Mermaid de linhagem: fonte → tratamento (com as regras respondidas no grill) → tabela → visual
- [x] Notebook de conferência com o cálculo de cada indicador

## Entrega (30/11)

- **Linhagem:** `lastro/linhagem.py` monta um Mermaid por painel. Sai como Markdown (abre no Obsidian e no GitHub), pelo botão "linhagem (Mermaid)" do painel (`GET /api/demandas/{id}/painel/linhagem`).
  - O caminho desenhado: fonte → bronze → silver (com cada regra respondida no grill: recorte, chave, data, medida) → fato e dimensões → tabela pronta `painel_<n>` (quando o BI está ligado) → cada visual com a fórmula, por exemplo `soma(valor_vendido) por vendedor`.
  - O Markdown traz também as regras e a tabela dos visuais com o valor no painel (formato brasileiro).
  - Validado com o parser oficial do Mermaid 10.9.1: renderiza sem erro (`docs/ux/capturas/linhagem/mermaid-demanda.png`).
- **Notebook de conferência:** botão "notebook de conferência" (`GET /api/demandas/{id}/painel/notebook`). Cada visual é recalculado com pandas direto do gold e comparado com o número do painel (`assert`), com tolerância de R$ 0,01.
  - O notebook baixado do servidor de QA rodou sobre o gold real: "14030477.92 · 7 grupos · 19 grupos · 7 grupos batem".
- **Testes:** `tests/test_linhagem.py` (5 testes).
  - O notebook é executado de verdade com soma, média, contagem e máximo, por dimensão e por mês.
  - Outro teste mostra que o notebook acusa erro quando o painel não bate.
  - A rota é conferida pelo portal, com 404 para outra empresa.
  - Suíte completa com Postgres local verde.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
