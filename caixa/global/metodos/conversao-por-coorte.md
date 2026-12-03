---
name: conversao-por-coorte
description: Taxa de conversão (vendido ÷ orçado) tem 3 escolhas do cliente (valor ou quantidade, data da coorte, o que é fechado); divisão por zero fica vazia
type: metodo
tags: [conversão, razão, taxa, coorte, orçado, vendido, ticket médio, divisão por zero, nullif, divide, funil]
---

# O problema

"Conversão" parece uma medida só, mas um testador pediu "vendido ÷ orçado, por vendedor e mês a mês" e havia 3 decisões escondidas. Cada uma muda o número:
- valor (R$ vendido ÷ R$ orçado) ou quantidade (fechados ÷ orçamentos);
- a data que põe o registro no mês: a do orçamento (coorte) ou a do fechamento;
- o que é "fechado". Na planilha, perdido e em aberto vinham com vendido = 0, e não com uma situação própria.

# O que o agente faz

- Pergunta as 3 no grill (ADR 0011) e escreve a regra no nome da medida, por exemplo "registros com valor vendido > 0 ÷ registros com valor orçado".
- Por coorte (data do orçamento), a taxa de um mês nunca passa de 100%, mas **a dos meses recentes ainda sobe**: avise no painel que esses meses não estão maduros.
- Pela data do fechamento, a taxa pode passar de 100% num mês. Se o cliente escolher essa data, avise.
- Razão = soma ÷ soma, nunca a média das taxas por linha. A divisão por zero fica vazia (`NULLIF` no SQL, `DIVIDE` no DAX), e não 0.
- Mostre a taxa em %, sem "% do total". A medida do numerador e a do denominador não podem ser removidas enquanto a razão existir.

# Exemplo

Demanda 19 da demo (26/11): o designer recusou "conversão por vendedor". Grill de 01/12: principal por valor, quantidade ao lado, coorte pela data do orçamento. O ticket médio do LST-65 (faturamento ÷ nº de vendas fechadas) e a conversão do CRM no LST-67 (ganhas ÷ fechadas) seguem o mesmo método.
