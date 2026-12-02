---
chave: LST-69
jira: https://adelecrm.atlassian.net/browse/LST-69
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Financeiro: contas a pagar e receber, fluxo de caixa, categorias e fechamento do mês

**Por quê:** grill de 01/12: quarto módulo. Cerca de 65% das PMEs controlam o financeiro em planilha (pesquisa, fonte secundária). **Plano:** `docs/planos/plataforma-modular.md` (fase 5). **Depende de:** LST-61, LST-62 e LST-64.

## Critérios de aceite

- [ ] Contas a pagar e a receber (vencimento, valor, categoria, cliente ou fornecedor, situação), com importação de planilha.
- [ ] Fluxo de caixa previsto e realizado por semana e por mês, com saldo projetado.
- [ ] Categorias configuráveis e DRE gerencial simples; fechamento do mês com comparação com o anterior e lista de pendências.
- [ ] Quem já tem ERP (Omie, Conta Azul, Bling) vê os mesmos números lidos do ERP, sem digitar de novo (só leitura, ADR 0002).
- [ ] Papéis (financeiro vê, operador não), cota grátis, isolamento entre empresas e QA em 375 e 1440 px.

## Grill (02/12, respondido pelo Tiago)

| Pergunta | Decisão |
|---|---|
| Quem usa | Admin e gestor veem e lançam. Só o admin fecha o mês e mexe nas categorias. Os outros papéis não veem o módulo, e não há papel novo. |
| Cota grátis (no servidor) | 300 lançamentos por mês (contas a pagar e a receber criadas no mês, à mão ou por importação). Zera todo mês. O que vem do ERP não conta. |
| Baixa | Total, com data e valor efetivo; a diferença é juro ou desconto. As situações são em aberto, paga ou recebida, e cancelada; "vencida" sai do vencimento. Não há pagamento parcial. |
| Saldo | Um caixa só, com saldo inicial informado pela empresa e ajustável. O fluxo soma o realizado e projeta o previsto. Não há conciliação bancária. |
| ERP | Modo ERP, só leitura: a empresa escolhe a origem, lançamento no Lastro ou ERP. No modo ERP, as contas vêm da última carga do conector, sem digitar nem dar baixa. Fluxo, DRE e fechamento usam os mesmos números. Entram Bling, Conta Azul e Omie; as contas a pagar e a receber do Omie entram no conector pela documentação oficial, com validação contra a API real no primeiro cliente. |
| Categorias e DRE | Há modelos de plano de categorias e há o modo de lista em branco. A empresa decide: explicamos como o modelo funciona e perguntamos se ela quer usar. Cada categoria tem um grupo da DRE (receita bruta, impostos, custos, despesas, financeiras). |
| Fechamento do mês | O admin fecha: o Lastro guarda o retrato (DRE e caixa), compara com o mês anterior e lista as pendências. Lançamento e baixa daquele mês ficam travados; o admin pode reabrir, e isso fica no rastro. |
| Repetição | Conta mensal gera os 12 meses seguintes, editáveis. Parcelado em N gera N contas ("1/N", "2/N"…). |
| Indicadores | Quatro prontos, ativados com um clique: saldo projetado em 30 dias, a receber vencido, resultado do mês (DRE) e despesas do mês contra o anterior. Contam na cota de 10. O Financeiro também vira fonte em Análises. |

**Adendo do Tiago (02/12):** os conectores do Lastro (Omie, IApp, IMUV e os demais) ficam; o Lastro sabe conectar neles, e isso não é vínculo com a GIMI. Sai do Lastro todo vínculo direto com a GIMI, menos o id interno `gimi-teste` (card próprio). Os outros projetos do Tiago servem só para ler e aprender; nada neles é alterado.
