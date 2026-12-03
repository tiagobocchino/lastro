---
name: dado-pessoal-pelo-valor
description: Reconhecer CPF, CNPJ, e-mail e telefone pelo valor e não pelo nome da coluna, sem confundir com código de produto ou com CPF que perdeu o zero à esquerda
type: metodo
tags: [lgpd, dado pessoal, cpf, cnpj, e-mail, telefone, dígito verificador, zero à esquerda, falso positivo, amostra]
---

# O problema

- A coluna com CPF raramente se chama "cpf": no teste era `cliente_doc`; o e-mail estava em `contato`.
- Código de produto de 11 ou 14 dígitos tem a cara de CPF ou CNPJ.
- Planilha que leu CPF como número perdeu o zero à esquerda: `1234567890` em vez de `01234567890`.
- Antes do LST-41, a nota da empresa na Caixa guardava 3 valores reais de cada coluna, inclusive CPF.

# O que o agente faz

- Olha uma amostra de até 500 valores distintos e julga pelo valor:
  - CPF e CNPJ só contam com dígitos verificadores válidos; coluna numérica é completada com zeros (11 ou 14) antes da conta;
  - telefone exige DDD válido e formato de celular (9 na frente) ou de fixo;
  - e-mail pelo formato.
- Marca a coluna só com 80% ou mais dos valores batendo e pelo menos 2 valores. Coluna metade CPF e metade código não é marcada.
- Na nota da Caixa e no rastro vai só o tipo ("dado pessoal: CPF"), nunca o valor.
- Mostrar a coluna no painel é decisão do cliente (`regras-com-dados-do-cliente`).

# Exemplo

- `cliente_doc` com CPFs válidos (formatados, só dígitos e sem o zero): marcada como CPF, fora do painel da demonstração, com aviso.
- `codigo_produto` com 11 dígitos sem dígito verificador válido: não marcada.
- CEP, id sequencial, valores e datas: não marcados (LST-41, `tests/test_pessoal.py`).
