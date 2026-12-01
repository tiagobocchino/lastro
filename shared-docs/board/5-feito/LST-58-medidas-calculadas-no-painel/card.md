---
chave: LST-58
jira: https://adelecrm.atlassian.net/browse/LST-58
secao: NUC
status: feito
especialista: engenheiro-de-dados
---

# Medidas calculadas no painel: conversão (vendido ÷ orçado), variação mês a mês e mês até hoje

**Origem:** pedidos reais de um testador na demanda 19 da demo (26/11, entre 13h28 e 13h38). O designer recusou todos, porque o painel só sabe medidas de uma coluna (soma, média, contagem, distintos, mínimo e máximo).

## O que foi pedido

1. **Taxa de conversão:** valor vendido ÷ valor orçado, no total, por vendedor e mês a mês.
2. **Variação mês a mês:** a evolução mensal com o % contra o mês anterior.
3. **Mês até hoje:** o mês atual até a data de hoje contra o mês anterior até o mesmo dia (ex.: 01 a 26/11 contra 01 a 26/10).

Por enquanto, o designer responde com uma mensagem específica e sugere pôr as duas medidas lado a lado (commit 423790f).

## Grill (regra de negócio vem do cliente, ADR 0011)

- **Conversão:**
  - É valor (vendido ÷ orçado) ou quantidade (contratos fechados ÷ orçamentos)?
  - Qual data vale, a do orçamento ou a do fechamento?
  - Um orçamento de um mês fechado no mês seguinte entra em qual mês?
- **Mês até hoje:**
  - "Hoje" é a data do servidor ou o último dia com dado?
  - O que fazer quando o mês anterior é mais curto (31/03 contra 28/02)?
- **Onde vale:** as medidas calculadas entram também no Power BI (DAX) e no Looker, ou só no painel do Lastro?

## Grill respondido pelo Tiago (01/12)

- **Conversão:** as duas. A principal é por valor (R$ vendido ÷ R$ orçado); ao lado, por quantidade (contratos fechados ÷ orçamentos).
- **Data da conversão:** a do orçamento (coorte). O fechamento conta no mês em que o orçamento nasceu, então a taxa de um mês nunca passa de 100%, mas a dos meses recentes ainda sobe.
- **"Hoje" no mês até hoje:** o último dia com dado na base, não a data do servidor.
- **Mês anterior mais curto:** limitar ao fim do mês (31/03 compara com 01 a 28/02), como o `DATESMTD`/`PARALLELPERIOD` do Power BI.
- **Onde vale:** painel do Lastro e Power BI (mesma regra em DAX). O Looker entra quando os modelos do LST-53 existirem.
- **Mês corrente na variação mês a mês:** aparece, marcado como "parcial"; a comparação justa dele é o mês até hoje.

## Critérios de aceite

- [x] Medida de razão entre duas medidas do painel, com proteção para divisão por zero.
- [x] Variação contra o período anterior (mês a mês), no gráfico e na tabela de conferência.
- [x] Comparação do mês até o mesmo dia, com a regra respondida no grill.
- [x] O que o painel HTML calcula bate com o projeto do Power BI (mesma regra em DAX).
- [x] As frases do testador viram testes (`tests/test_medidas_calculadas.py`).

## Entrega (01/12)

- **Razão** (`agregacao: razao`, numerador ÷ denominador, duas medidas do painel):
  - divisão por zero fica vazia (`NULLIF` no SQL, `DIVIDE` no DAX);
  - aparece em %, sem "% do total";
  - a medida não pode ser removida enquanto faz parte de uma razão.
- **Conversão:**
  - por valor (principal): soma vendido ÷ soma orçado;
  - por quantidade: "registros com valor vendido > 0 ÷ registros com valor orçado". Na planilha, perdido e em aberto vêm com vendido 0, por isso a regra está escrita no nome da medida.
  - Coorte: o mês é o da data da demanda (a do orçamento).
- **Variação mês a mês** (`comparar: mes_anterior`, linha ou tabela por mês):
  - coluna "vs mês anterior";
  - mês sem o anterior na série fica sem variação;
  - o mês do último dia com dado é marcado como "parcial" quando o mês não terminou.
- **Mês até hoje** (`periodo: mes_ate_hoje`, cartão):
  - do dia 1 ao último dia com dado, contra o mês anterior até o mesmo dia, limitado ao fim do mês (31/03 → 28/02);
  - rótulo "01 a 31/mar vs 01 a 28/fev";
  - no painel interativo, o cubo ganha a marca "até o dia" só quando há esse cartão.
- **Power BI:** `DIVIDE`, `CALCULATE(COUNTROWS(...), col > 0)`, variação com intervalo explícito (sem `DATEADD`, porque o `dim_data` do gold não é contínuo) e mês até hoje com `EDATE` (o mesmo limite de fim de mês).
- **Designer:** as 4 frases do testador (26/11), com os erros de digitação, viram operações. "Conversão" sem colunas usa as colunas de vendido e orçado pelo nome. O que ainda não entende responde com exemplos.
- **Linhagem (LST-50):** a fórmula da razão aparece no Mermaid ("soma(valor_vendido) ÷ soma(valor_orcado)"). O notebook de conferência recalcula razão, variação e mês até hoje.
- **Achado no caminho:** tabela por mês quebrava o painel interativo (esperava ranking). Corrigido.
- **Testes:**
  - `tests/test_medidas_calculadas.py` (9 testes), com SQL direto como referência;
  - suíte completa com Postgres local: 392 passando.
- **QA no navegador:**
  - com o filtro empresa = beta, os 130 valores de 10 visuais calculados pelo script do painel batem com o Python;
  - sem erro de console;
  - sem rolagem horizontal em 375 e 1440 px;
  - capturas em `docs/ux/capturas/medidas-calculadas/`.

## QA

- 01/12: testado pelo Tiago em produção (demanda 26) e aprovado; card movido para Feito, no Jira e no board.

## Ajuste (01/12, depois do QA)

- **"Hoje" do mês até hoje** = o último dia com dado **sem contar datas no futuro**.
- **Por quê:** a planilha de exemplo tem, de propósito, um orçamento de 01/03/2027 (`exemplos/gerar_orcamentos.py`), que o auditor acusa como "datas no futuro". Ele virava o "hoje" da demo, e o cartão comparava março de 2027 com fevereiro.
- A regra do grill continua: se a carga atrasa, vale o último dia que chegou. A data no futuro continua na planilha, para a demo do auditor.
- **Onde mudou:** `ULTIMO_DIA_SQL` (painel fixo e interativo), DAX com `fato[data] <= TODAY()` e o notebook de conferência. O teste confere que a data no futuro não vira "hoje". Suíte completa: 396 passando.
