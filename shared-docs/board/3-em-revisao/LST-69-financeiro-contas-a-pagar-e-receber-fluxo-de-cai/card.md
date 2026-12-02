---
chave: LST-69
jira: https://adelecrm.atlassian.net/browse/LST-69
secao: NUC
status: em-revisao
especialista: engenheiro-backend
---

# Financeiro: contas a pagar e receber, fluxo de caixa, categorias e fechamento do mês

**Por quê:** grill de 01/12: quarto módulo. Cerca de 65% das PMEs controlam o financeiro em planilha (pesquisa, fonte secundária). **Plano:** `docs/planos/plataforma-modular.md` (fase 5). **Depende de:** LST-61, LST-62 e LST-64.

## Critérios de aceite

- [x] Contas a pagar e a receber (vencimento, valor, categoria, cliente ou fornecedor, situação), com importação de planilha.
- [x] Fluxo de caixa previsto e realizado por semana e por mês, com saldo projetado.
- [x] Categorias configuráveis e DRE gerencial simples; fechamento do mês com comparação com o anterior e lista de pendências.
- [x] Quem já tem ERP (Omie, Conta Azul, Bling) vê os mesmos números lidos do ERP, sem digitar de novo (só leitura, ADR 0002).
- [x] Papéis (financeiro vê, operador não), cota grátis, isolamento entre empresas e QA em 375 e 1440 px.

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

## Entrega (02/12)

- **Dados:** `lastro/financeiro.py` (`FinanceiroRepo`, o mesmo código no SQLite e no Postgres) e a migração `0020_financeiro.sql`, já aplicada em produção. Pela RLS, admin e gestor leem e lançam; configuração, categorias e fechamento são só do admin. Os outros papéis não leem nada. Ninguém apaga conta (cancelar fica no histórico), e `fin_uso()` conta a cota da empresa inteira.
- **Regras do grill no servidor:**
  - Cota de 300 lançamentos criados no mês, no horário de Brasília. O que vem do ERP não conta.
  - Baixa total, com data e valor efetivo, e estorno.
  - Conta mensal gera 12 contas ("1/12"). Parcelado em N gera N contas; os centavos que sobram vão para a última.
  - Mês fechado trava lançamento, edição, baixa e estorno daquele mês (409). Só o admin reabre, com motivo, e a reabertura fica no rastro.
- **Telas** (Financeiro no menu; atalho "Finanças" no celular):
  - **Resumo:** saldo de hoje, saldo projetado em 30 dias, a receber vencido e a pagar em 7 dias, mais o fluxo de caixa por mês (3 meses atrás e 6 à frente) ou por semana (13 semanas). O fluxo mostra o realizado e o previsto. O que venceu e segue em aberto entra no período de hoje.
  - **Contas:** filtros e busca; baixa e edição em diálogo; cancelar uma conta ou a série inteira.
  - **DRE** por mês, pela competência (o mês do vencimento).
  - **Fechamento:** retrato, comparação com o mês anterior, pendências, fechar com dois cliques e reabrir.
  - **Importar:** planilha com prévia e mapa de colunas proposto.
  - **Ajustes**, só do admin: indicadores prontos, saldo inicial, origem (Lastro ou ERP) e categorias (modelos de serviços ou comércio, ou lista em branco).
- **Modo ERP (só leitura, ADR 0002):**
  - O admin escolhe as fontes do conector. O Lastro propõe o mapa das colunas e das situações (por exemplo, RECEBIDO vira quitada e CANCELADO vira cancelada).
  - Nesse modo, o formulário de lançamento e os botões de baixa somem, e o servidor recusa lançamentos (409).
  - Cada carga do conector usado atualiza o Financeiro e os indicadores.
  - No catálogo do Omie entraram `contas_receber` e `contas_pagar` (ListarContasReceber e ListarContasPagar), pela documentação oficial. As armadilhas estão registradas: datas em dd/mm/aaaa, a listagem sem data de baixa e o rateio sem categoria.
- **Fonte e indicadores:** o instantâneo `fin_contas` vira fonte em Análises, fora da cota de fontes. Os 4 indicadores prontos se ativam com um clique (origem `financeiro`) e contam na cota de 10: saldo projetado em 30 dias, a receber vencido, resultado do mês e despesas do mês.
- **Testes:**
  - `tests/test_financeiro.py` (18) e `tests/test_financeiro_api.py` (6).
  - 2 testes em `tests/test_postgres.py`: interface igual nos dois bancos; RLS por papel, sem DELETE e sem ver outra empresa.
  - Simulador das contas do Omie em `tests/test_saas.py`.
  - A suíte toda passa: 509 testes, 4 pulados.
- **QA** em 375 e 1440 px, com admin, chefe e gestora:
  - Sem rolagem horizontal, axe WCAG A/AA sem violações e console sem erros.
  - Fluxos conferidos: parcelas, baixa com valor diferente, cancelar a série, selo de mês fechado, DRE, fechar e reabrir, importar (2 de 3 linhas válidas), ativar indicadores, mapa do ERP e modo só leitura.
  - A gestora não vê Ajustes nem o botão de fechar; o operador não vê o módulo.
  - Capturas em `docs/ux/capturas/financeiro-lst69/`.
- **Limites conhecidos:**
  - A listagem de contas do Omie não traz a data da baixa, então uma conta quitada entra no caixa na data do vencimento. A validação contra a API real fica para o primeiro cliente com Omie.
  - Uma categoria do ERP com nome diferente das do Lastro cai no grupo padrão da DRE pelo tipo (receber vira receita bruta, pagar vira despesas).
- **Para o Tiago testar:** ligue "Financeiro" em Configurações → Módulos; ele começa desligado.
