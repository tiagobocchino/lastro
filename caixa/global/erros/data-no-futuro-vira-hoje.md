---
name: data-no-futuro-vira-hoje
description: '"Mês até hoje" ancorado no último dia com dado salta para um mês futuro quando há data no futuro; mês curto e calendário com buracos também erram a comparação'
type: erro-conhecido
tags: [mês até hoje, mtd, hoje, último dia com dado, data no futuro, período anterior, parcial, dax, dateadd, edate, calendário]
---

# O problema

- O cliente pediu: "hoje" = o último dia com dado na base, e não a data do servidor. A carga pode atrasar.
- A planilha tinha um orçamento de 01/03/2027 (a data errada que o auditor acusa). O `max(data)` virou o "hoje", e o cartão comparou março de 2027 com fevereiro.
- O mês anterior mais curto (31/03 contra fevereiro) não tem o mesmo dia.
- No Power BI, `DATEADD` falha em silêncio quando o `dim_data` do gold não é contínuo (só tem os dias com fato).

# O que o agente faz

- "Último dia com dado" = `max(data)` **só entre as datas <= hoje**. A data no futuro continua na base e no aviso do auditor, mas não vira âncora. No DAX: `fato[data] <= TODAY()`.
- Mês até hoje: do dia 1 ao último dia com dado, contra o mês anterior até o mesmo dia, **limitado ao fim do mês** (31/03 → 01 a 28/02), como o `DATESMTD`/`PARALLELPERIOD`. No DAX, monte o intervalo com `EDATE`, sem `DATEADD`.
- Na série mês a mês, o mês do último dia com dado, se não terminou, sai marcado como "parcial". A comparação justa dele é o mês até hoje.
- O rótulo do cartão mostra o intervalo comparado ("01 a 31/mar vs 01 a 28/fev").
- A regra "hoje = último dia com dado" é do cliente (ADR 0011): pergunte no grill, não deduza.

# Exemplo

Na demo de 01/12/2026, com o orçamento de 01/03/2027 na planilha, o cartão "mês até hoje" comparava 01 a 01/mar/2027 com 01/fev. Com o filtro `<= hoje`, ele voltou a comparar 01 a 30/nov com 01 a 30/out. Teste: `tests/test_medidas_calculadas.py`.
