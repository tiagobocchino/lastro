# Looker Studio · roteiro dos modelos (LST-53)

Gerado por `lastro/looker.py` (`uv run python -m lastro.looker > docs/looker/roteiro-modelos.md`). Não edite à mão.

## Como montar um modelo

1. Envie as tabelas da empresa de exemplo para a planilha (portal → BI → Data Studio pela planilha → enviar agora).
2. No Looker Studio: Criar → Relatório → Planilhas Google → a planilha do Lastro → a aba `painel_*` da demanda do modelo.
   Marque "Usar a primeira linha como cabeçalho".
3. Em Recurso → Gerenciar fontes de dados adicionadas, confira que o **alias** da fonte é `ds0`. O link do Lastro troca essa fonte.
4. Monte as páginas abaixo. Filtros no topo de todas as páginas: controle de lista para `company` e período para `data`.
   Para `projeto_estado` no mapa, mude o tipo do campo para Geográfico → Subdivisão de país (nível 1).
5. **Campo calculado fica no gráfico, nunca na fonte.** O link troca a fonte inteira; o que foi criado nela some.
6. Tema: cores da marca (`BRAND.md`): ouro `#B58324`, azul `#2F5D7C`, cobre `#A4602F`, cinza `#56606B`; fundo `#EEF1F3`.
7. Compartilhe o modelo como "qualquer pessoa com o link pode ver": quem abre o link do Lastro precisa ver o modelo.
8. Copie o link do relatório e cadastre no Render, na variável do modelo (o Lastro aceita o link inteiro ou só o ID).

Total de controle (empresa de exemplo, BI publicado): vendido 211.290.267,16 · orçado 532.781.125,76 · 239 funcionários.

## Vendas por vendedor · `LASTRO_LOOKER_VENDAS`

Para: quanto cada vendedor vendeu, onde e quando (contratos aprovados).

Colunas que a aba precisa ter: `ano_mes`, `cliente_nome`, `company`, `data`, `projeto_estado`, `projeto_regiao`, `registros`, `valores_desconto`, `valores_produtos`, `vendedor_nome`.

### Página 1 · Visão geral

- Cartão: soma de valores_produtos, comparação com o mesmo período do ano anterior
- Cartão: soma de registros (contratos), comparação com o mesmo período do ano anterior
- Cartão: valores_produtos ÷ registros (ticket médio), campo calculado no gráfico
- Cartão: soma de valores_desconto, comparação com o mesmo período do ano anterior
- Série temporal: soma de valores_produtos por ano_mes
- Barras: top 10 vendedor_nome por soma de valores_produtos, com % do total

### Página 2 · Vendas por vendedor

- Tabela: vendedor_nome, soma de valores_produtos, soma de registros, ticket médio, % do total, com barras na coluna de valor
- Barras empilhadas: valores_produtos por ano_mes e vendedor_nome (top 5, demais em "outros")

### Página 3 · Geografia

- Mapa geográfico: projeto_estado (tipo de campo Subdivisão de país, nível 1) por soma de valores_produtos
- Barras: projeto_regiao por soma de valores_produtos

### Página 4 · Detalhe

- Tabela: data, cliente_nome, vendedor_nome, projeto_estado, valores_produtos, valores_desconto, paginada, ordenada por data

## Funil de orçamentos · `LASTRO_LOOKER_FUNIL`

Para: orçado, aprovado e perdido por status, vendedor e motivo da perda.

Colunas que a aba precisa ter: `ano_mes`, `company`, `data`, `motivo_perda`, `projeto_regiao`, `registros`, `status_nome`, `valores_produtos`, `vendedor_nome`.

### Página 1 · Visão geral

- Cartão: soma de valores_produtos (orçado), comparação com o mesmo período do ano anterior
- Cartão: soma de registros (orçamentos), comparação com o mesmo período do ano anterior
- Funil (gráfico de funil): status_nome por soma de registros, na ordem do status
- Série temporal: soma de valores_produtos por ano_mes, uma linha por status_nome

### Página 2 · Por vendedor

- Tabela dinâmica: vendedor_nome nas linhas, status_nome nas colunas, soma de valores_produtos
- Barras: top 10 vendedor_nome por soma de registros

### Página 3 · Perdas

- Barras: motivo_perda por soma de valores_produtos (só linhas com motivo preenchido, filtro no gráfico)
- Barras horizontais: motivo_perda por soma de registros

### Página 4 · Geografia

- Barras: projeto_regiao por soma de valores_produtos, cor por status_nome

## Vendas por produto · `LASTRO_LOOKER_PRODUTOS`

Para: o que se vendeu, para quem e onde (itens dos contratos aprovados).

Colunas que a aba precisa ter: `ano_mes`, `cliente_nome`, `company`, `data`, `produto_descricao`, `projeto_estado`, `projeto_regiao`, `quantidade`, `registros`, `valores_total`.

### Página 1 · Visão geral

- Cartão: soma de valores_total, comparação com o mesmo período do ano anterior
- Cartão: soma de quantidade, comparação com o mesmo período do ano anterior
- Cartão: contagem distinta de produto_descricao
- Série temporal: soma de valores_total por ano_mes

### Página 2 · Por produto

- Tabela: produto_descricao, soma de quantidade, soma de valores_total, % do total, top 10 + outros
- Árvore (treemap): produto_descricao por soma de valores_total

### Página 3 · Geografia

- Mapa geográfico: projeto_estado (Subdivisão de país, nível 1) por soma de valores_total
- Barras: projeto_regiao por soma de valores_total

### Página 4 · Detalhe

- Tabela: data, cliente_nome, produto_descricao, quantidade, valores_total, paginada

## Quadro de funcionários · `LASTRO_LOOKER_RH`

Para: quantos funcionários há por setor e cargo, e a evolução mês a mês.

Colunas que a aba precisa ter: `ano_mes`, `cargo_nome`, `company`, `data`, `registros`, `setor_nome`.

### Página 1 · Visão geral

- Cartão: soma de registros (funcionários)
- Cartão: contagem distinta de setor_nome
- Cartão: contagem distinta de cargo_nome
- Barras: setor_nome por soma de registros

### Página 2 · Setor e cargo

- Tabela dinâmica: setor_nome nas linhas, cargo_nome nas colunas, soma de registros
- Série temporal: soma de registros por ano_mes
