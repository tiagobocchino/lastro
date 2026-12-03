# LST-73 · Roteiro de cobertura

Fonte: mapa de funcionalidades levantado do código em 03/12 (o manual de testes do LST-72 ainda não existe). 133 rotas em `lastro/api.py`, 10 telas do portal com 26 subtelas, o site com a demo, 7 papéis e 9 módulos.

Decisões do Tiago em `shared-docs/board/2-em-andamento/LST-73-*/questions.md`: produção com leitura e fluxo leve, login de QA temporário, volume pesado só no local.

## R1 · Telas (Playwright, 375 e 1440 px, local e produção)

Em cada tela: sem rolagem horizontal, console sem erro, axe WCAG A/AA, captura, e o elemento principal visível.

| Grupo | Telas | Papéis |
| --- | --- | --- |
| Entrada | login, troca obrigatória de senha, casca e menu do usuário | todos |
| Início | `#inicio` | admin, demandante, leitor |
| Análises | lista, nova análise, grill, execução, auditoria, revisão, painel, Pergunte, dashboard, conversa, Looker | demandante, revisor, admin |
| Conectores e BI | `#conectores`, `#bi` | admin |
| Indicadores | `#indicadores` (lista, modelos, configuração livre) | admin, analista |
| CRM | funil, clientes, atividades, importar, ajustes, indicadores | gestor, operador |
| Tarefas | minhas, equipe, atrasadas, concluídas | gestor, operador |
| Financeiro | resumo, contas, DRE, fechamento, importar, ajustes | admin, gestor |
| Configurações e conta | `#configuracoes`, `#conta` | admin, demandante |
| Site | todas as seções, demo com o exemplo, contato, `/descadastrar` | visitante |

Fluxos de ponta a ponta (só local): análise completa (criar → grill → executar → auditoria → revisão → painel → Pergunte); CRM (cliente → oportunidade → mover no funil → atividade); tarefa a partir de um alerta; financeiro (lançar → baixar → estornar → fechar o mês); importação de planilha no CRM e no financeiro; demo do site com o exemplo.

## R2 · Segurança (API, local; conferência leve em produção)

| Item | O que se prova |
| --- | --- |
| S1 Matriz papel × rota | cada papel (admin, gestor, analista, revisor, demandante, operador, leitor) em cada rota de escrita e de leitura sensível; esperado 403 onde o papel não tem a ação |
| S2 Módulo desligado | com Análises, BI, CRM, Tarefas e Financeiro desligados, as rotas respondem 403 |
| S3 Isolamento de tenant | segunda empresa: ids da primeira dão 404 em demandas, fontes, arquivos, painéis, CRM, tarefas e financeiro |
| S4 Autenticação | token adulterado, vencido ou de senha provisória; tentativas de login repetidas (força bruta) |
| S5 Cabeçalhos | CSP, X-Frame-Options, HSTS, nosniff, Referrer-Policy; CORS |
| S6 Entradas | XSS gravado (nome de cliente, pergunta, parecer) renderizado no portal; upload com tipo e tamanho errados; caminho com `..`; corpo JSON grande |
| S7 Segredos | nenhuma chave em resposta, rastro, HTML ou JS servido; `/api/config` em produção |
| S8 BI e demo | `/bi/v1` com chave inválida ou ausente; limites da demo (tamanho, fila, por IP) |

## R3 · Volume (local; em produção só tempos com poucas requisições)

| Item | Medida |
| --- | --- |
| V1 Base grande | fonte de 100 mil e de 500 mil linhas: envio, grill, execução e painel, com tempo de cada etapa e memória |
| V2 Carga nos endpoints principais | `/api/inicio`, `/api/demandas`, `/api/crm/clientes`, `/api/tarefas`, `/api/financeiro/contas`, Pergunte: 10 e 50 clientes simultâneos, p50/p95/erros |
| V3 Listas cheias | CRM, tarefas e financeiro perto da cota (200 clientes, 300 tarefas, 300 lançamentos): tempo de tela |
| V4 Produção leve | 5 pedidos por rota de leitura, com o servidor acordado: p50 e p95 |

## Saídas

- `docs/testes/LST-73/telas/relatorio.json` (bugs e melhorias), `seguranca/relatorio.json` e `volume/relatorio.json`, cada um com o `.docx` de `scripts/relatorio_qa.py`, anexados ao Jira.
- Cada bug confirmado vira card no tema certo.
