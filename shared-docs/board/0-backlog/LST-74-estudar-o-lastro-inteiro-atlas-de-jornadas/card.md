---
chave: LST-74
jira: https://adelecrm.atlassian.net/browse/LST-74
secao: OPS
status: backlog
especialista: engenheiro-backend
---

# Estudar o Lastro inteiro: atlas de jornadas (desejado × hoje) e proposta de próximos passos

**Pedido do Tiago (02/12):** fazer, para o Lastro inteiro, um estudo como o do harness. O modelo de formato é o atlas "Jornadas do Adele".

**Só começa depois que tudo o que está aberto fechar.** Esse portão está abaixo.

**Por quê:** saber, área por área, o que o Lastro deveria fazer, o que o código faz hoje e onde diverge, comparando com o mercado e com as boas práticas, para decidir os próximos passos com evidência.

## Portão de início

O estudo só começa quando a JQL `project = LST AND issuetype != Epic AND statusCategory != Done` devolver apenas este card.

Em 02/12 estavam abertos:

- **Frentes ativas:** LST-70 (harness: T07 e T08), LST-71, LST-72, LST-73, LST-54, LST-36, LST-34, LST-53 e LST-56.
- **Dependem de terceiros ou de cliente:** LST-8, LST-19, LST-23, LST-24, LST-25 e LST-29. O Tiago decide se fecha, cancela ou mantém fora do portão.

## Método

É o mesmo do estudo do harness (`docs/pesquisa/harness-de-agentes.md`): fontes primárias, traços em comum, o que o Lastro já tem, proposta e grill.

A entrega segue o formato do atlas do Adele, que vale só como método: nada do Adele é alterado.

1. **Grill da jornada desejada, por área.**
   - Perguntas numeradas (Q1, Q2…) em `questions.md`.
   - Nenhum mapeamento antes das respostas.
2. **Mapa do código, por área.**
   - Uma tabela Desejado × Hoje.
   - Selo ✅ quando bate, ⚠️ quando diverge ou falta, sempre com `arquivo:linha`.
3. **Diagramas Mermaid por área.**
   - Fluxograma da jornada, sequência da ação principal e estados dos objetos.
   - Prints de tela do Playwright em 375 px e 1440 px.
4. **Comparação externa.**
   - Concorrentes e referências do setor, como plataformas de BI, agentes de dados e ETL para PME.
   - Boas práticas de segurança, multi-tenant e custo.
   - Fontes primárias citadas.
5. **Capa.**
   - O Lastro em uma página, glossário (de `CONTEXT.md`) e atores × telas.
   - Limites que não dependem do Lastro, como cotas do Gemini, APIs de SaaS e planos grátis.
   - Modelo de dados (ER).
6. **Proposta.**
   - Cada ⚠️ vira card no Jira e no board.
   - Priorização com o Tiago.

## Áreas (rascunho, confirmar no grill)

01 Acesso, conta, papéis e módulos · 02 Início do dono · 03 Análises (demanda → grill → agentes → auditor → revisor → entrega, dashboard e Pergunte) · 04 Fontes e conectores (SaaS, sandbox, importação, cargas) · 05 BI (Power BI, planilha, Looker) · 06 Indicadores · 07 CRM · 08 Tarefas e e-mails · 09 Financeiro · 10 Configurações (modelos de IA, política) · 11 Site, demonstração e visitante · 12 Bastidores (cargas agendadas, RLS, Render/Supabase, Caixa, harness) · Modelo de dados.

## Critérios de aceite

- [ ] Portão de início cumprido: só este card aberto no LST
- [ ] Grill respondido em `questions.md`, com a jornada desejada de cada área
- [ ] `docs/jornadas/` com um arquivo por área: jornada, diagramas, prints e Desejado × Hoje com `arquivo:linha`
- [ ] Comparação externa com fontes primárias em `docs/pesquisa/`
- [ ] Atlas publicado como página (capa com divergências ⚠️ por área) e anexado ao Jira
- [ ] Cada ⚠️ virou card no Jira e no board, priorizado com o Tiago

**Especialista:** engenheiro-backend (código e dados), com engenheiro-frontend (telas e prints) e pesquisador-de-apis (comparação externa).

**Verificação:** contagem de ⚠️ por área bate com os cards criados; `python scripts/conferir_board.py` sai 0.
