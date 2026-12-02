---
chave: LST-53
jira: https://adelecrm.atlassian.net/browse/LST-53
secao: INT
status: em-andamento
especialista: engenheiro-frontend
---

# Relatórios Looker Studio por modelo + link (Linking API)

**Plano:** `docs/planos/relatorios-empresa-exemplo.md`. **Depende de:** LST-51.

## Critérios de aceite

- [x] Roteiro do relatório-modelo, página a página, sobre as abas painel_*
- [x] Link da Linking API gerado pelo Lastro e botão no portal
- [ ] O link cria o relatório da gimi-teste e os totais batem

## Andamento (30/11)

- **Roteiro:** `docs/looker/roteiro-modelos.md`, gerado de `lastro/looker.py` (um teste garante que o documento acompanha o código). São quatro modelos sobre as colunas reais da base simulada:
  - Vendas por vendedor;
  - Funil de orçamentos;
  - Vendas por produto;
  - Quadro de funcionários.
- **Link:** `POST /api/demandas/{id}/relatorio/looker?modelo=<chave>` monta a URL da Linking API. Ela copia o modelo e troca a fonte `ds0` pela aba da demanda na planilha do cliente (LST-48), com a aba lida da própria planilha.
  - O link é recusado com motivo quando: a demanda não está aprovada; o BI está desligado; o modelo usa colunas que a tabela não tem; o modelo não está cadastrado; a planilha não está conectada; ou a aba sumiu.
  - O `GET` da mesma rota lista os modelos que servem e o que falta nos outros.
- **Portal:** botão "relatório no Looker Studio" no dashboard da demanda. QA com Playwright em 375 px e 1440 px, sem rolagem horizontal e sem erro de console. Capturas em `docs/ux/capturas/looker/`.
  - O nome longo da aba estourava a largura em 375 px; corrigido com quebra de linha.
- **Testes:**
  - `tests/test_looker.py` (9 testes);
  - `test_looker_por_modelo_pelo_portal` no Postgres;
  - suíte completa com Postgres local: 374 passando.
- **Configuração:** `LASTRO_LOOKER_VENDAS`, `_FUNIL`, `_PRODUTOS` e `_RH` (o link do modelo, que não é segredo). Estão no `.env.example`, e o passo a passo está em `docs/infra/bi.md`.

## Falta (etapa do Tiago)

- Montar os 4 modelos no Looker Studio pelo roteiro, compartilhar como "qualquer pessoa com o link pode ver" e cadastrar os links no Render.
- Conectar a conta Google na gimi-teste e enviar a planilha.
- Abrir o link de cada modelo e conferir os totais: vendido 211.290.267,16 · orçado 532.781.125,76 · 239 funcionários.
