---
type: armadilha
description: "na Caixa, faturamento = receita do cliente; custo de nuvem se escreve cobrança, senão a busca mistura as notas"
---

# "Faturamento" na Caixa é receita, não conta da nuvem

**Regra:** nas notas da Caixa (`caixa/global/`), "faturamento" só aparece no sentido de receita da empresa cliente. Custo, plano gratuito e conta de nuvem (BigQuery, Azure, Google Cloud) se escrevem "cobrança" ou "custo".

**Why:** no LST-15, os playbooks novos falavam de "faturamento" da nuvem. A busca da Caixa passou a trazer o playbook de BigQuery para perguntas sobre a receita do cliente, que é a pergunta mais comum dos agentes. O termo foi trocado por "cobrança".

**How to apply:** ao escrever ou revisar uma nota da Caixa, procure `faturamento` e confira o sentido. Depois de criar uma nota, rode a busca da Caixa com uma pergunta de receita ("faturamento por mês") e confira que a nota nova não aparece entre as primeiras.
