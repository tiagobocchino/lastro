---
chave: LST-57
jira: https://adelecrm.atlassian.net/browse/LST-57
secao: NUC
status: feito
especialista: engenheiro-frontend
---

# Dashboard e "Pergunte" dentro de cada demanda do portal (padrão Streamlit, para clientes pagantes)

**Pedido do Tiago (26/11):** levar para dentro do portal os dashboards com a qualidade do Streamlit, para os usuários pagantes.

## Grill (respondido pelo Tiago em 26/11)

- **Arquitetura: nativo no portal.**
  - O dashboard nasce do resultado da própria demanda (fontes e modelo do agente). Cada demanda tem o seu escopo, e outra base gera outro dashboard.
  - Não há serviço externo; o Streamlit Cloud segue como demonstração.
- **Lugar:** dentro de cada demanda.
- **Aprovação:** enquanto a demanda aguarda revisão, revisor e admin veem uma prévia marcada como "prévia, aguardando revisão". Os outros usuários só veem depois da aprovação (regra 2).
- **"Pergunte":**
  - Usa a chave do Lastro (Gemini grátis), e o portal avisa o cliente dos limites.
  - O cliente pode cadastrar as chaves dos modelos ou LLMs dele.
  - O padrão dos dashboards só é garantido com os modelos do Lastro, ou nos pacotes que incluem implementação nos modelos do cliente. Fora disso o padrão pode mudar, e o portal avisa.

## Tickets

1. **Dashboard na demanda.** Filtros, 4 cartões com o mesmo período do ano anterior, evolução, ranking top 10 + outros e conferência. Aparece sozinho, sem "montar painel", e vira prévia para o revisor em "aguardando revisor".
2. **"Pergunte" na demanda.** Um pedido em português vira gráfico sobre os dados da demanda.
   - A LLM usa a chave do Lastro (`GOOGLE_API_KEY` no Render). Se falhar, a interpretação cai para palavras-chave.
   - Só a pergunta e os nomes das colunas vão ao provedor.
3. **Chave própria do cliente** (conta → modelos de IA). Fica guardada no cofre, com o aviso de que o padrão não é garantido fora dos modelos do Lastro.

## Critérios de aceite

- [x] Cada usuário vê só as demandas da própria empresa (tenant), inclusive no dashboard e no "Pergunte". · prova: `uv run pytest -q tests/test_paineis.py -k "dashboard_na_demanda or pergunte_na_demanda"`
- [x] Demanda em revisão: revisor e admin veem a prévia marcada; o demandante não vê o dashboard antes da aprovação. · prova: `uv run pytest -q tests/test_paineis.py -k dashboard_na_demanda`
- [x] Os números do dashboard conferem com a resposta auditada da demanda. · prova: `uv run pytest -q tests/test_paineis.py -k "dashboard_na_demanda or cartoes_e_filtros"`
- [x] O "Pergunte" nunca manda linhas de dados ao provedor de LLM; o SQL é montado e validado pelo Lastro. · prova: `uv run pytest -q tests/test_paineis.py tests/test_rapido.py -k "pergunte_na_demanda or agente_langchain"`
- [x] O portal mostra o aviso de limites (chave do Lastro) e o aviso de padrão não garantido (chave do cliente). · prova: `uv run pytest -q tests/test_paineis.py -k pergunte_na_demanda`
- [x] QA em 375 px e 1440 px, sem rolagem horizontal. · prova: `uv run python scripts/prova_qa.py LST-57 375 1440` · depende: C01, C02, C03, C04, C05

## Andamento (26/11)

- **Ticket 1 (commit b4f0162).** `GET /api/demandas/{id}/dashboard` monta o dashboard na hora a partir do gold da demanda.
  - Aparece sem "montar painel"; "personalizar o painel" cria a versão editável.
  - Na demanda em revisão, só revisor e admin veem a prévia.
  - A moldura é isolada (`sandbox`) e cresce com o conteúdo.
- **Ticket 2.** `POST /api/demandas/{id}/pergunte` (`lastro/pergunte.py`) usa o núcleo do Streamlit sobre a tabela da demanda.
  - A interpretação por palavras-chave reconhece qualquer dimensão do modelo.
  - Cada pedido entra no rastro como `pergunte`.
  - A imagem do Render ganhou o extra `llm` (LangChain e Gemini, sem Streamlit).
- **Ticket 3.** `GET`, `PUT` e `DELETE /api/conta/llm`: só o admin cadastra; a chave fica no cofre e nunca volta para a tela. Na aba conta, a seção "Modelo de IA do Pergunte" mostra o aviso de padrão não garantido.
- **Testes:** `test_dashboard_na_demanda_previa_so_para_o_revisor` e `test_pergunte_na_demanda_com_a_chave_do_lastro_ou_do_cliente`, com a LLM espiã. A suíte tem 364 testes passando.
- **Teste em produção (26/11), demanda 24 da demo, todos os passos ok:** abrir, perguntas, rodar (9 s, 14.030.477,92, auditoria aprovada), prévia bloqueada para quem demandou e liberada para o revisor, aprovar, dashboard com filtros e "Pergunte" (2 s).
- **Uso real por 2 testadores:**
  - O designer do painel recusava pedidos simples, e um clique duplo criava visuais repetidos.
  - Corrigido em 423790f: medida sem agregação, gráfico sem tipo, remover pelo nome, recusa de visual repetido e botões travados durante o pedido.
  - As medidas calculadas que eles pediram foram para o LST-58.
- **Erros dos testadores:** ficam registrados em `interno.erros_api` (8e49fd1). Depois de 13h38 de 26/11, nenhum erro novo.
- **Falta (Tiago):** pôr `GOOGLE_API_KEY` no Render (hoje o "Pergunte" do portal interpreta só por palavras-chave) e validar no ar.

## QA rodada 2 (02/12)

Relatório `docs/testes/LST-57/relatorio.docx`, anexado ao Jira. Gemini validado em produção (rastro `interpretado_por = lastro`); a queda era 429/503 do modelo principal, agora com modelo reserva (de3f778). Corrigidos com teste os achados do Playwright em produção (4407043): top N e ordem, gráfico por mês com dimensão, Início sem erro ao sair cedo, "quanto" × "quantos". Usuário temporário qa@lastro.dev trancado (senha descartada, login 401), a pedido do Tiago, para o LST-73. Pendente: aprovação do Tiago.

## Fechamento (02/12)

- Aprovado pelo Tiago em 02/12/2026; Jira em Feito, rótulo NUC.
- Critérios com prova executável; `uv run python -m harness portao LST-57` deu PASS em C01 a C06.
