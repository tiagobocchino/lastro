# LST-74 · grill (perguntas de 07/12/2026, aguardando o Tiago)

Base: o método de `docs/pesquisa/harness-de-agentes.md` e o formato do atlas "Jornadas do Adele", usado só como modelo de formato.

Responda no número. Onde houver **proposta**, basta "ok" para aceitar.

## Portão e escopo

1. **Portão de início.** O card diz que o estudo só começa quando ele for o único aberto no LST. Hoje há mais 14 abertos:
   - **Frentes:** LST-34, LST-36, LST-53, LST-54, LST-70, LST-72 e LST-85 (novo, do harness).
   - **Dependem de terceiros ou de cliente:** LST-8, LST-19, LST-23, LST-24, LST-25, LST-29 e LST-56.

   **Proposta:** começar agora o grill e o mapa do código, que só leem. Os cards de terceiros ficam fora do portão. A proposta final, com os novos cards, espera as frentes fecharem para não mapear o que ainda vai mudar. Ok, ou espero o portão inteiro?
2. **Profundidade.** Uma área completa (jornada, diagramas, prints, Desejado × Hoje e comparação externa) custa por volta de meio dia de agentes. **Proposta:** as 13 áreas no mapa do código e na tabela Desejado × Hoje; diagramas e prints só nas áreas 01 a 06 e 11, que o cliente vê primeiro. Ok?
3. **Áreas.** O rascunho tem 01 Acesso · 02 Início · 03 Análises · 04 Fontes e conectores · 05 BI · 06 Indicadores · 07 CRM · 08 Tarefas e e-mails · 09 Financeiro · 10 Configurações · 11 Site e demonstração · 12 Bastidores · Modelo de dados. Junta, separa ou falta alguma? Por exemplo: o "Pergunte" e o dashboard merecem área própria, fora de Análises?
4. **Onde publicar o atlas.** **Proposta:** uma página do Claude (artefato privado, que você compartilha se quiser), com `docs/jornadas/` versionado no repo e o `.docx` anexado no Jira. Ok?

## Para quem é o Lastro

5. **Cliente-alvo.** Quem é o dono típico em quem o atlas deve pensar: setor, número de funcionários, faturamento, quem opera o Lastro no dia a dia (o dono, um gerente ou um analista)?
6. **Promessa em uma frase.** Como você diria hoje o que o Lastro entrega? O desejado de cada área será medido contra essa frase.
7. **O que já não muda.** Quais decisões de produto valem como dadas e não entram na comparação? Por exemplo: o revisor humano antes da entrega, o Gemini gratuito como padrão, o Supabase com RLS por empresa, o Render.

## Jornada desejada por área (uma linha cada basta)

8. **01 Acesso.** Como a empresa entra no Lastro: você cria a conta e convida, ou o cliente se cadastra sozinho? Quem convida a equipe, e como os papéis aparecem para quem não é técnico?
9. **02 Início.** Que três coisas o dono precisa ver ao abrir o Lastro numa segunda de manhã?
10. **03 Análises.** O caminho demanda → grill → agentes → auditor → revisor → entrega é o desejado para todo pedido? Ou um pedido simples ("vendas do mês") deveria pular etapas e responder na hora pelo Pergunte?
11. **04 Fontes.** Qual é a primeira fonte que um cliente real conecta: planilha, ERP (Omie, Conta Azul, TOTVS) ou CRM? E quem faz a conexão: o cliente sozinho ou você, no onboarding?
12. **05 e 06, BI e indicadores.** O cliente final usa o painel dentro do Lastro, ou o Lastro alimenta o Power BI / Looker que ele já tem? Qual dos dois é o caminho principal?
13. **07 a 09, CRM, tarefas e financeiro.** Esses módulos competem com o sistema que o cliente já usa, ou existem para quem não tem nenhum? Isso muda a comparação externa.
14. **11 Site.** O visitante deve sair do site com o quê: uma conversa no WhatsApp, uma conta de teste ou um agendamento?

## Comparação externa

15. **Concorrentes e referências.** Tem nomes que você quer ver comparados (BI para PME, agentes de dados, ETL)? Sem nomes, o pesquisador escolhe 5 a 8 por relevância para PME brasileira e cita as fontes.
