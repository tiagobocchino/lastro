# Plataforma modular: do "analisar bases" ao app que toda empresa usa

**Estado:** aprovado pelo Tiago no grill de 01/12/2026 · **Decisão:** ADR 0012 · **Base:** `docs/pesquisa/mercado-saas-pme.md` e `docs/ux/diagnostico-portal-dez.md`

## O que o Tiago decidiu (grill de 01/12)

| Pergunta | Decisão |
|---|---|
| Só leitura ou dados próprios? | O mais completo possível: módulos de gestão até um ERP/CRM completo. A fonte do cliente segue só em leitura; os módulos gravam no banco do Lastro. |
| Para quem? | Para todos. Quem quer pouco contrata pouco e paga menos; quem quer o sistema completo (analistas, administradores, operadores) contrata mais. |
| De onde vêm os indicadores? | Modelos prontos por setor. Quem preferir configura sozinho, com aviso de que é por conta e risco dele e pode comprometer integrações. |
| Custo | Cota grátis só onde não há custo para o Lastro. Ferramenta paga (WhatsApp, LLM pago, e-mail acima da cota) só com a conta do próprio cliente. Vale para os módulos também. |
| Ordem dos módulos | Indicadores, metas e alertas → CRM e vendas → Tarefas e ações → Financeiro. |
| Primeiro setor | Comércio e serviços genérico. |
| E-mail | Brevo, plano gratuito (300/dia); acima da cota o envio para, nunca cobra. |

## Como fica para o cliente

- **Entrar** leva à **tela inicial** com os números do negócio, "o que precisa da sua atenção hoje" e, para empresa nova, os primeiros passos.
- O **menu** mostra só os módulos que a empresa tem: Início, Indicadores, CRM, Tarefas, Financeiro, Análises (as demandas de hoje), Conectores e Configurações.
- Cada usuário tem um **papel** (admin, gestor, operador, analista, revisor), e cada módulo diz o que cada papel vê e faz.
- **Configurações** concentra o que hoje está em "conta": módulos e cota, equipe e papéis, BI, chaves e conexões com contas do cliente.

## Fases e cards

| Fase | Card | Entrega | Seção |
|---|---|---|---|
| 1 · Base | LST-61 | Módulos por empresa, papéis por módulo e cota grátis (modelo, API, política, RLS) | NUC |
| 1 · Base | LST-62 | Casca nova do portal: menu por módulo, visual da marca, Configurações separadas, celular | MKT |
| 1 · Base | LST-63 | Tela inicial (cockpit) com primeiros passos e estados vazios | MKT |
| 2 · Indicadores | LST-64 | Indicadores com metas e alertas: cálculo depois de cada carga, histórico e tela | NUC |
| 2 · Indicadores | LST-65 | Modelos do setor comércio e serviços e tela de configuração livre com aviso de risco | NUC |
| 2 · Indicadores | LST-66 | Resumo e alertas por e-mail (Brevo, cota grátis, preferências por usuário) | OPS |
| 3 · CRM | LST-67 | CRM e vendas: clientes, contatos, funil em kanban, oportunidades e atividades | NUC |
| 4 · Tarefas | LST-68 | Tarefas e ações: responsável, prazo, origem (manual ou alerta) e lembretes | NUC |
| 5 · Financeiro | LST-69 | Financeiro: contas a pagar e receber, fluxo de caixa, categorias e fechamento do mês | NUC |

Depois (cards a abrir quando chegar a hora): estoque e pedidos, pessoas, atendimento, compartilhamento externo, conectores novos (Tiny, Sólides, Blip/Zenvia, monday/Pipefy) e WhatsApp com a conta do cliente.

## Regras que valem para todos os módulos

1. Toda tabela nova tem `tenant_id` e RLS, com teste de isolamento entre empresas (ADR 0004).
2. O limite da cota grátis é conferido no servidor, não só na tela.
3. Nada escreve nos sistemas do cliente (ADR 0002); o que nasce no módulo fica no banco do Lastro.
4. Regra de negócio vem do cliente (ADR 0011): os modelos de setor sugerem, o cliente confirma.
5. Cada tela passa no QA em 375 e 1440 px, com marca, sem rolagem lateral e sem erro de console.
6. Linguagem de empresário na frente; a prova técnica (auditoria, rastro) fica recolhida e a um clique.
