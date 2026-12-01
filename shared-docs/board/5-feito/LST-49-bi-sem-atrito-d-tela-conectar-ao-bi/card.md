---
chave: LST-49
jira: https://adelecrm.atlassian.net/browse/LST-49
secao: INT
status: feito
especialista: engenheiro-frontend
---

# BI sem atrito D · tela "Conectar ao BI" por ferramenta, com conferência

**Plano:** `docs/planos/bi-sem-atrito.md`. **Depende de:** LST-47 e LST-48.

## Critérios de aceite

- [x] Escolha da ferramenta (Power BI, Data Studio, Postgres), cada uma com os seus passos e arquivos
- [x] Total de controle por tabela para conferência
- [x] Tabela de erros conhecidos com a correção

## Entrega (30/11)

- **Escolha da ferramenta:** a tela "Conectar ao BI" (aba Conta do admin) tem abas Power BI, Data Studio e Outro (Postgres), e cada uma mostra só os seus passos, arquivos e botões.
  - A ferramenta escolhida fica lembrada no navegador.
  - Chave recém-gerada abre a aba do Power BI.
- **Total de controle:** `AcessoBI.totais` soma as colunas de valor de cada tabela publicada (fora id, ano, mês, documento e código) e conta as linhas. Sai em `GET /api/bi/conferencia`, só para admin.
  - O teste confere contra SQL direto no BI: soma de `valor_vendido` e linhas = `registros`.
- **Erros conhecidos:** `lastro/bi_erros.py`, com 10 erros reais (5 do Power BI, 3 do Data Studio, 2 do Postgres): mensagem, causa e correção, cada um com a nota de origem.
  - A tela mostra os erros da ferramenta escolhida.
  - "Cole a mensagem que apareceu" procura o erro pelo texto (`GET /api/bi/erros`).
- **QA com Playwright:** 375 px e 1440 px nas três abas, sem rolagem horizontal, sem erro de console; busca e memória da aba conferidas. Capturas em `docs/ux/capturas/conectar-bi/`.
- **Testes:**
  - `tests/test_bi_erros.py`;
  - `test_conectar_ao_bi_conferencia_por_tabela_e_erros_conhecidos` no Postgres;
  - suíte completa com Postgres local: 378 passando.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
