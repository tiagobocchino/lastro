---
chave: LST-65
jira: https://adelecrm.atlassian.net/browse/LST-65
secao: NUC
status: feito
especialista: engenheiro-de-dados
---

# Modelos do setor comércio e serviços e tela de configuração livre com aviso de risco

**Por quê:** grill de 01/12: modelos prontos por setor, começando por comércio e serviços; quem não quiser modelo configura sozinho, com aviso de risco. **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-64.

## Critérios de aceite

- [x] Biblioteca de modelos do setor comércio e serviços: indicadores (faturamento, ticket médio, novos clientes, conversão, inadimplência, contas a pagar da semana) com as colunas que cada um precisa.
- [x] Ao conectar uma fonte, o Lastro propõe os modelos que cabem; o grill só confirma as regras (ADR 0011).
- [x] Tela de configuração livre: o cliente monta o indicador sozinho, com aviso explícito de que fica por conta e risco dele e pode comprometer integrações; o aceite fica no rastro.
- [x] Testes: os modelos rodam na base simulada e na planilha de exemplo com os totais conferidos.

## Grill (01/12, respondido pelo Tiago)

| Pergunta | Decisão |
|---|---|
| Como testar inadimplência e contas a pagar, sem títulos nas bases de hoje? | Base simulada nova de contas a receber e a pagar, sem custo e com gabarito. |
| Como um modelo vira indicador? | O modelo abre uma análise com a pergunta e as regras sugeridas. O grill só confirma (ADR 0011). Ao aprovar, os indicadores do modelo nascem sozinhos. |
| Definições | Faturamento: soma do valor vendido das vendas fechadas, no mês da data da venda (a data do orçamento, quando não houver data de fechamento).<br>Ticket médio: faturamento ÷ nº de vendas fechadas.<br>Novos clientes: clientes com a 1ª venda fechada no período.<br>Conversão: vendido ÷ orçado (valor) e fechados ÷ orçados (quantidade), como no LST-58.<br>Inadimplência: valor vencido e não pago ÷ valor vencido.<br>Contas a pagar da semana: soma a pagar com vencimento nos próximos 7 dias. |
| Quem usa a configuração livre? | Só o admin. O aceite do aviso de risco fica no rastro, a cada indicador criado assim. |

## Entrega (01/12)

- **Biblioteca de modelos** (`lastro/modelos_setor.py`), setor comércio e serviços:
  - **Vendas:** faturamento, ticket médio, novos clientes e conversão por valor e por quantidade;
  - **Contas a receber e a pagar:** inadimplência e contas a pagar da semana;
  - cada modelo lista as colunas que precisa (valor, data, status, cliente, vencimento, pagamento, tipo), achadas pelo nome e pelo tipo;
  - um papel opcional que falta (por exemplo, cliente) só tira o indicador que depende dele.
- **Ao conectar uma fonte:**
  - o envio já responde com os modelos que cabem, e o portal mostra o aviso com "ver os modelos prontos";
  - em Indicadores, "modelos prontos" lista, por fonte, as colunas sugeridas e os indicadores que vão nascer.
- **O grill só confirma (ADR 0011):** "usar este modelo" abre uma análise com a pergunta do modelo e as colunas sugeridas (valor e data). O grill pergunta só o que é regra do cliente:
  - qual status quer dizer venda fechada;
  - qual tipo é conta a receber e qual é conta a pagar.
- **Ao aprovar a análise,** os indicadores do modelo nascem sozinhos, com origem "modelo" e dentro da cota; o que passa da cota fica registrado no rastro.
- **Cálculo dos modelos:**
  - calculam sobre a `silver` da análise, com as regras aprovadas, porque a fato não guarda status, cliente nem vencimento;
  - faturamento, ticket e novos clientes usam a data do fechamento quando existe;
  - a conversão usa a data do orçamento (a coorte do LST-58).
- **Configuração livre** (só o admin): indicador direto sobre a fonte crua.
  - Campos: soma, contagem, média, maior ou menor valor; coluna; data opcional; filtro "coluna = valor"; período; meta e sentido.
  - O aviso de risco é explícito, e o aceite é obrigatório: sem ele, a API responde 400 e a tela não envia.
  - O aceite fica no rastro (`aceitou_risco_config_livre`), com o texto do aviso e a configuração.
  - Tudo é conferido contra as colunas da fonte e escapado, e uma tentativa de SQL no valor vira texto.
  - O cartão mostra "configuração livre, sem revisão".
- **Base simulada de títulos** (`lastro/simulados/financeiro.py`): contas a receber e a pagar em torno de hoje, com título reenviado e gabarito.
- **Banco:**
  - indicador com `origem` (análise, modelo ou livre) e `fonte_id`; o livre não tem análise;
  - migração `0016_indicadores_modelos.sql`, já aplicada no Supabase: a política só deixa o admin criar indicador livre, e o livre sem fonte não existe;
  - o SQLite criado no LST-64 é refeito na abertura sem perder linhas.
- **Testes:**
  - `tests/test_modelos_setor.py` (9 testes): a proposta por fonte, e os modelos na base simulada de vendas, que batem com o gabarito do ETL (vendido, orçado, conversão, ticket e novos clientes); o mês também bate com o SQL à mão;
  - a planilha de exemplo bate com o pandas, e a base de títulos bate com o gabarito (inadimplência e a pagar na semana);
  - também cobrem a cota, a medida livre, a API por papel e entre empresas, e o aceite no rastro;
  - Postgres: origem e fonte nos dois bancos, e a regra do RLS de que só o admin cria livre;
  - suíte completa: 433 passando.
- **QA no navegador** (Playwright e axe, em 375 e 1440 px, como admin e gestora):
  - o fluxo completo funcionou: enviar a planilha de títulos, ver o modelo, usar, confirmar o grill, aprovar e ver os indicadores, mais o indicador livre;
  - sem rolagem lateral, sem erro de console e sem violações do axe;
  - o QA achou e eu corrigi três coisas: o grill sugeria o recorte `tipo = 'pagar'` porque a pergunta do modelo cita "pagar" (agora sugere "nenhum"); um erro de console ao vir do aviso de envio; e o SQLite antigo, que recusava o indicador livre;
  - capturas em `docs/ux/capturas/modelos-lst65/`.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
