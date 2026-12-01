# Mercado de software de gestão para PMEs no Brasil: o que faria do Lastro um app de uso diário

**Data:** 01/12/2026 · **Pedido por:** Tiago · **Estado:** pesquisa (insumo para grill, não é decisão)

> **Como ler os números.** Neste ambiente a leitura direta das páginas (WebFetch) foi bloqueada pela rede para `agenciasebrae.com.br`, `cetic.br`, `contaazul.com` e outros. Todos os dados vieram de buscas restritas ao domínio oficial de cada fornecedor ou instituição, com o trecho da página devolvido pela busca. Cada número tem a URL da página de origem. Quando a busca devolveu valores divergentes, os dois aparecem. Quando só achei fonte secundária (imprensa, blog), está marcado **(secundária)**. Quando não achei nada, está escrito **não confirmado**. Antes de citar um preço em material comercial, abra a página e confira.

## Resumo executivo

1. A PME brasileira ainda gere o negócio em planilha e WhatsApp: ~80% dos donos têm o WhatsApp como principal canal de comunicação e venda [5], e 65% usam planilha como principal controle financeiro (secundária) [9].
2. Sistemas de gestão crescem, mas são minoria nas pequenas: ERP em 32% e CRM em 29% das empresas de 10 a 49 pessoas (TIC Empresas 2025) [1][2].
3. Quem tem sistema tem vários (CRM + ERP + planilha + WhatsApp) e eles não conversam. É exatamente o que o Lastro já lê: 13 SaaS + Google Sheets/Drive.
4. O núcleo comum de todo software de gestão é: cadastro de registros, pipeline/kanban, tarefas e lembretes, painel de indicadores, automações e alertas. As ferramentas "para qualquer empresa" (Airtable, Notion, monday, Odoo, Pipefy) vendem esse núcleo com campos e visões configuráveis.
5. O espaço livre está **entre** os sistemas: indicadores que cruzam fontes, metas e alertas, conciliação entre sistemas e um resumo que chega sozinho. Nenhum ERP ou CRM faz isso com os dados dos outros.
6. O Lastro já tem quase tudo para isso: conectores com carga diária, grill de regras, gold auditado, painéis e Pergunte. O que falta é a **tela inicial** (o diagnóstico de 01/12 aponta que ela não existe) e a **recorrência**.
7. **P1:** cockpit do dono, indicadores com metas e alertas, resumo automático por e-mail, conciliação entre sistemas. Os quatro respeitam a regra de somente leitura e não precisam de conta paga.
8. **P2:** lista de ações, Pergunte geral e no WhatsApp (o WhatsApp exige conta paga da Meta, do cliente), fechamento do mês. **P3:** cadastros leves e compartilhamento externo.
9. Cadastros próprios (CRM simples, OS, pedidos) brigam com o posicionamento e com concorrentes gratuitos (HubSpot, Agendor, RD, Pipefy). Só entram se o Tiago decidir que o Lastro passa a ser sistema de registro.

---

## 1. Categorias de software que as PMEs usam

### 1.1 Dados de adoção

| Indicador | Valor | Fonte |
|---|---|---|
| Empresas (10+ pessoas) que usam **ERP**, 2025 | 36% no total; 32% nas de 10–49; 58% nas de 50–249; 76% nas de 250+ | TIC Empresas 2025, Cetic.br [1][2] |
| Empresas que usam **CRM**, 2025 | 31% no total (25% em 2024); pequenas de 23% para 29%; médias de 38% para 41%; grandes de 50% para 56% | TIC Empresas 2025 [1] |
| Pequenos negócios que usam **aplicativos que integram áreas da empresa** | "quase metade"; a Agência Sebrae cita 47% em 2025 (27% em 2018) | Sebrae, Transformação Digital 2025 [3][4]. O 47% veio do resumo da busca; conferir no relatório |
| Pequenos negócios com internet / computador no dia a dia | 98% / 76% | Sebrae PR, TIC 2025 [4] |
| **WhatsApp** como principal canal de comunicação e venda | 80% a 82% dos donos de pequenos negócios (Pulso, 12ª ed., fev.–mar./2026) | Agência Sebrae [5] |
| Pequenos negócios que vendem com ferramenta online | 73%, estável desde 2021 | Agência Sebrae [5] |
| Negócios de serviço que falam com o cliente por WhatsApp | mais de 80% | Agência Sebrae [6] |
| Ponto eletrônico / sistema de RH em PMEs | **não confirmado** (não achei pesquisa primária com o percentual) | — |
| Ferramentas de tarefas/projetos e no-code em PMEs | **não confirmado** | — |

**Leitura:** a TIC Empresas cobre só empresas com 10 ou mais pessoas ocupadas [1], então não inclui MEI nem a maioria das microempresas. Abaixo disso, a ferramenta dominante é o WhatsApp mais a planilha.

### 1.2 Principais fornecedores no Brasil por categoria

| Categoria | Fornecedores citados | Lastro já lê? (catálogo `lastro/saas/catalogo.yaml`) |
|---|---|---|
| CRM / vendas | RD Station CRM (RD Vendas), Ploomes, Pipedrive, HubSpot, Agendor, Kommo; CV CRM e IApp em nichos | **Sim**: RD Station CRM, Ploomes, Pipedrive, HubSpot, Agendor, Kommo, CV CRM, IApp |
| ERP / financeiro | Omie, Conta Azul, Bling, Olist Tiny, TOTVS; Sienge em construção | **Sim**: Omie, Conta Azul, Bling, Sienge. **Não**: Tiny, TOTVS |
| Operação / estoque / e-commerce | Bling, Olist Tiny (estoque, pedidos, NF-e, marketplaces) | Bling sim; Tiny não |
| RH / DP / ponto | Sólides (Tangerino passou a se chamar Sólides Ponto (secundária) [38]), Gupy, Pontomais, TOTVS Linha RM | **Não** |
| Atendimento / WhatsApp | Blip, Zenvia, Kommo (CRM de mensageiro), RD Conversas | Kommo sim; Blip e Zenvia não |
| Tarefas / projetos / processos | monday.com, Notion, Pipefy, Trello, ClickUp | **Não** (IMUV e IApp expõem `/task`) |
| No-code interno | Airtable, Glide, Retool, Odoo Studio, Google Sheets | Google Sheets e Drive sim |

---

## 2. Núcleo comum por categoria e preço de entrada

O "núcleo comum" abaixo é uma síntese minha a partir das páginas de produto citadas: o que aparece em quase todos os fornecedores da categoria. Preços acessados em 01/12/2026, por mês.

### 2.1 CRM

**Núcleo comum:** (1) cadastro de contatos e empresas com campos personalizados; (2) funil de negócios em kanban com etapas configuráveis; (3) tarefas, atividades e lembretes de follow-up; (4) relatórios de funil e metas por vendedor; (5) integração com WhatsApp e e-mail (cada vez mais no plano de entrada) [12][13][16][17].

| Fornecedor | Entrada | Observação | Fonte |
|---|---|---|---|
| RD Station CRM | Free (até 4 usuários); Basic R$ 73/usuário (R$ 65,70 no anual) | Pro R$ 131/usuário, mínimo 4 | [12] |
| Agendor | Gratuito (até 3 usuários); Pro R$ 59/usuário | WhatsApp Sync R$ 49/número | [16] |
| Ploomes | Básico R$ 79/usuário (R$ 71,10 no anual) | Sem plano grátis; teste de 14 dias | [13] |
| HubSpot | CRM grátis (até 2 usuários); Sales Hub Starter a partir de US$ 20/assento (página mostra promoção) | Sem preço em R$ encontrado | [15] |
| Pipedrive | Essential US$ 14,90/usuário (anual) | Sem preço oficial em R$ encontrado | [14] |
| Kommo | Base US$ 25/usuário; +US$ 10 para novos clientes desde 01/09/2026; mínimo 6 meses | Cobrado em US$ | [17] |

### 2.2 ERP / financeiro

**Núcleo comum:** (1) contas a pagar e a receber com categorias; (2) fluxo de caixa e conciliação bancária (importação de extrato e cruzamento automático); (3) emissão de NF-e, NFS-e e NFC-e; (4) cobrança por boleto e Pix; (5) DRE gerencial e relatórios. Muitos trazem conta PJ própria [19][20][18].

| Fornecedor | Entrada | Observação | Fonte |
|---|---|---|---|
| Conta Azul | Essencial a partir de R$ 179,90 (anual) / R$ 269,90 (trimestral), MEI, 1 usuário | Preço sobe com o faturamento: Controle R$ 349,90; Avançado R$ 439,90 | [19] |
| Omie | ERP a partir de R$ 309 a R$ 339 (páginas divergem), usuários ilimitados | Preço por faixa de receita bruta mensal | [18] |
| Bling | Cobalto R$ 60 (5 usuários) | Titânio R$ 120; Diamante R$ 650 | [20] |
| Olist Tiny | Avance R$ 66 | Construa R$ 177; tabela vigente desde 01/06/2026 | [21] |
| TOTVS | sob consulta (licenciamento) | Linha RM posicionada para pequenas e médias | [22] |

### 2.3 Operação / estoque / logística

**Núcleo comum:** (1) cadastro de produtos e estoque com vários depósitos e reserva automática; (2) pedidos de venda (manuais ou importados de marketplaces); (3) expedição: separação, conferência, etiqueta; (4) emissão de nota a partir do pedido; (5) ordem de produção em planos maiores [20]. Fornecedores e preços: os mesmos de Bling e Tiny (2.2). Para o segmento de pequenas empresas, estoque e pedido vêm dentro do ERP, não em produto separado.

### 2.4 RH / DP / ponto

**Núcleo comum:** (1) registro de ponto por app, com geolocalização ou reconhecimento facial; (2) banco de horas e espelho de ponto; (3) admissão digital; (4) folha de pagamento integrada ao eSocial; (5) avaliação de desempenho, metas e PDI; (6) recrutamento [23].

| Fornecedor | Entrada | Fonte |
|---|---|---|
| Sólides | Controle de Ponto grátis e vitalício até 10 colaboradores e 1 filial; plano pago de ponto "a partir de R$ 99,90" (blog, 2026) | [23] |
| Gupy | Sob consulta (preço pelo número de colaboradores; planos Essential, Scale e Enterprise) | [24] |
| Pontomais | **não confirmado** (sem preço público encontrado) | — |
| Tangerino / Sólides Ponto | **não confirmado** (só comparadores de terceiros, com valores conflitantes) | [38] |

### 2.5 Atendimento / WhatsApp

**Núcleo comum:** (1) caixa de entrada compartilhada de WhatsApp (e Instagram) para vários atendentes; (2) chatbot ou agente de IA; (3) disparo de mensagens em massa (templates pagos); (4) kanban/CRM de conversas; (5) relatórios de atendimento [25][26][17].

| Fornecedor | Entrada | Fonte |
|---|---|---|
| Blip Go | R$ 299/mês (plano único Essencial, com conversas ilimitadas pelo WhatsApp Business App, agente de IA e CRM kanban) | [25] |
| Zenvia | Pacote de canais a partir de R$ 100/mês; ativação do WhatsApp R$ 649 (página promocional); software Specialist R$ 600/mês | [26] |
| Kommo | ver 2.1 | [17] |
| Custo da Meta (API oficial) | por mensagem. Brasil, utilidade e autenticação: 0,68 centavo de US$ (em 01/07/2026). Desde 01/10/2026, respostas de utilidade dentro da janela de 24 h passam a ser cobradas; cada número tem 1.000 mensagens de serviço grátis por mês | [27] |

### 2.6 Tarefas / projetos / processos

**Núcleo comum:** (1) quadros ou listas com colunas/campos configuráveis; (2) várias visões do mesmo dado (tabela, kanban, calendário, linha do tempo); (3) responsáveis, prazos e notificações; (4) automações "quando X, faça Y"; (5) painéis com widgets [28][29][34].

| Fornecedor | Entrada | Fonte |
|---|---|---|
| monday.com | Grátis até 2 assentos; Basic US$ 9/assento (anual), mínimo de 3 assentos | [28] |
| Notion | Plus US$ 10/assento | [29] |
| Pipefy (origem brasileira) | Starter grátis: até 5 processos, 10 usuários, 15 execuções de automação por mês | [34] |

### 2.7 Ferramentas no-code internas

**Núcleo comum:** (1) base de dados própria ou ligada a planilha; (2) construtor de telas e formulários; (3) permissões por papel; (4) automações; (5) portal para usuários externos (quase sempre pago à parte) [30][31][32][33].

| Fornecedor | Entrada | Fonte |
|---|---|---|
| Airtable | Team US$ 20/assento (anual); leitores não pagam; Portals a partir de US$ 120/mês | [30] |
| Glide | Plano de empresa (Team) inclui 20 usuários; usuário extra US$ 4 (valores da comunidade, 2024–2025; conferir) | [31] |
| Retool | Grátis até 5 usuários; Team US$ 10 por criador e US$ 5 por usuário interno (anual) | [32] |
| Odoo | One App Free (um app, usuários ilimitados); Standard cerca de US$ 24,90–31,10/usuário (páginas divergem) | [33] |

---

## 3. Funcionalidades "adaptáveis a qualquer empresa"

### 3.1 Os blocos que se repetem

| Bloco | O que é | Quem faz bem |
|---|---|---|
| Registro configurável | Tabela com campos que o usuário cria (texto, número, data, status, pessoa, relação) | Notion (propriedades) [29], monday (tipos de coluna) [28], Airtable [30], Odoo Studio (arrastar campo; campo obrigatório ou oculto por condição) [33] |
| Várias visões do mesmo dado | Tabela, kanban, calendário, linha do tempo, galeria, gráfico, cada visão com filtro próprio | Notion [29], monday [28] |
| Modelos (templates) | Estrutura pronta por caso de uso, que a empresa ajusta | Notion (modelos por base) [29], Pipefy (modelos de processo) [34] |
| Formulário de entrada | Quem não usa o sistema preenche um formulário e vira registro | Airtable (envio de formulário não paga assento) [30], Pipefy [34] |
| Automação / regra | "Quando um campo muda, ou depois de N dias, faça X" | Odoo (gatilhos por valor, e-mail, tempo) [33], monday [28], Airtable (25 mil execuções/mês no Team) [30] |
| Painel com widgets | Indicadores puxados de várias bases | monday (limite de quadros por painel varia por plano) [28], Stripe [37] |
| Portal externo | Cliente, contador ou parceiro vê só o que é dele | Airtable Portals (pago à parte) [30], Retool Business [32] |
| WhatsApp / e-mail | Notificar ou conversar no canal que o dono já usa | Agendor, Kommo, Blip, RD [16][17][25] |

### 3.2 Como cada um resolve "serve para qualquer empresa"

- **Airtable:** banco de dados com cara de planilha mais "Interfaces" separadas para quem só consome. Cobra só quem edita; leitor e formulário não pagam [30]. Padrão: **separar quem monta de quem usa**.
- **Notion:** uma base, várias visões e modelos por base [29]. Padrão: **um dado, muitas telas**.
- **monday.com:** quadros com colunas tipadas, automações e painéis que somam vários quadros [28]. Padrão: **o painel é o produto que o gestor vê**.
- **Glide:** gera um app a partir de uma planilha Google existente [31]. Padrão: **começar do que o cliente já tem**. É o mais próximo do Lastro.
- **Retool:** telas internas sobre bancos e APIs já existentes, cobrando menos por usuário interno [32]. Padrão: **ferramenta interna sobre dados de outros sistemas**.
- **Odoo:** ERP modular, um app grátis, Studio para campos e regras sem código [33]. Padrão: **porta de entrada grátis num módulo, cresce por módulo**.
- **Pipefy:** processos com fases, formulários e automações, grátis até 5 processos [34]. Padrão: **processo pronto por modelo**.
- **Brasileiros de nicho (Conta Azul, Omie, Bling):** não são genéricos. São verticais por tarefa (financeiro, estoque) e resolvem a adaptação com preço por faixa de faturamento e marketplace de apps (Omie Store) [18][19].

**Lição para o Lastro:** o "adaptável" do Lastro não precisa ser um construtor de tabelas. Já existe nele: o **grill** pergunta a regra do negócio e grava como Decisão (ADR 0011). O que é configurável, no caso do Lastro, é a **definição do indicador**, não o formulário.

---

## 4. Dores mais citadas pelas PMEs

| Dor | Evidência | Fonte |
|---|---|---|
| Controle financeiro em planilha e caderno | 39% das MPMEs controlam entradas e saídas com planilha e caderno; 65% dos empresários de menor porte usam planilha como principal ferramenta financeira (Panorama da Gestão de Despesas Corporativas, Conta Simples e Visa, 1.500+ entrevistados) | (secundária) [9] |
| Tempo gasto com rotina financeira | 21 horas por semana na gestão de despesas, cerca de 2,5 dias de um funcionário (Conta Simples, fev./2025) | (secundária) [9] |
| Mistura de conta pessoal e da empresa | "Três a cada cinco empresários já pagaram despesas da empresa com a conta pessoa física" | Agência Sebrae [7] |
| Falta de previsão de caixa | 68% (mais de 2/3) não têm previsão do saldo de caixa | DataSebrae [8]; percentual lido no resumo da busca, conferir no PDF |
| Fechamento de empresas por falta de planejamento e controle | Falta de planejamento, deficiência de gestão, fluxo de caixa e custos aparecem entre as causas de mortalidade | Sebrae-SP, "Causa Mortis" [11] |
| Muitos sem sistema nenhum | 76% das MPEs sem sistema de gestão; 61% das "informatizadas" usam planilha | (secundária, sem data clara) [10]. **Não confirmado** na fonte primária |
| Aplicações de gestão com baixa adoção | A digitalização se concentra em comunicação, redes sociais e serviços financeiros; aplicações estratégicas de gestão ainda são pouco usadas | Sebrae, Transformação Digital 2025 [4] |
| Sistemas que não conversam | Inferência: adoção parcial de ERP (32%) e de CRM (29%) nas pequenas, mais 80% no WhatsApp e planilha como controle principal, resulta em dados espalhados | [1][5][9]. **Não achei pesquisa primária que meça "sistemas não integrados" diretamente** |
| Falta de indicadores e controle de equipe | **não confirmado** em fonte primária com percentual | — |

---

## 5. Oportunidades para o Lastro

O que o Lastro já tem e serve de base: conectores somente leitura (13 SaaS + Google Sheets/Drive), carga agendada diária com marca d'água (`lastro/cargas.py`), grill que grava a regra do cliente como Decisão, pipeline bronze/silver/gold, auditoria em duas camadas, painéis HTML, PBIP, Looker Studio, Streamlit e Pergunte (`lastro/pergunte.py`, escopo da demanda). O diagnóstico de 01/12 (`docs/ux/diagnostico-portal-dez.md`) aponta que **não existe tela inicial** e que o app "só serve quando há uma pergunta nova".

Escala: Alto / Médio / Baixo. "Encaixe" = respeita "fonte do cliente só em leitura" e "grátis por padrão".

| # | Oportunidade | Valor para o cliente | Esforço (dado o que existe) | Risco de competir com sistemas grandes | Encaixe com as regras |
|---|---|---|---|---|---|
| 1 | **Cockpit do dono** (tela inicial com os números de todas as fontes, alertas e pendências) | Alto: responde o diagnóstico #1 e #5 | Médio: o gold e os painéis existem; falta agregação entre demandas e a tela | Baixo: ERP e CRM só mostram os próprios dados | Total |
| 2 | **Central de indicadores com metas e alertas** | Alto: transforma o projeto em rotina | Médio: definição do indicador = Decisão do grill; alerta roda depois da carga agendada | Baixo a médio: monday e Stripe têm painel, mas não cruzam ERP + CRM + planilha | Total. O alerta é dado do Lastro |
| 3 | **Resumo automático por e-mail** (diário ou semanal) | Alto: o número chega sem login | Baixo: o relatório e a carga já existem; falta envio agendado | Baixo | Total, se usar envio gratuito (cota de provedor); confirmar custo do provedor |
| 4 | **Conciliação entre sistemas** (venda ganha no CRM sem pedido ou nota no ERP; cliente duplicado; valor diferente entre planilha e ERP) | Alto: é dinheiro perdido e retrabalho | Médio: as chaves e a deduplicação já estão na silver; falta regra de cruzamento por par de sistemas | Baixo: ninguém faz isso entre fornecedores diferentes; a Conta Azul concilia só banco × ERP [19] | Total: aponta a divergência, **não corrige a fonte** |
| 5 | **Lista de ações** (alerta vira tarefa com responsável e prazo) | Médio a alto | Baixo a médio: tabela própria do Lastro | Médio: monday, Notion e Pipefy fazem tarefas melhor | Total: a tarefa vive no banco do Lastro, não na fonte. Criar tarefa **no** CRM do cliente quebraria a regra |
| 6 | **Pergunte geral** (fora de uma demanda, sobre tudo que está conectado) | Alto | Médio: hoje o escopo é a demanda; precisa de catálogo por empresa e controle de qual gold é "oficial" | Baixo | Total |
| 7 | **Pergunte e resumo no WhatsApp** | Alto: 80% dos donos vivem no WhatsApp [5] | Médio a alto: API oficial, número verificado, templates aprovados | Médio: Blip e Kommo já vendem agente de IA no WhatsApp [25][17] | **Exige conta paga**: a Meta cobra por mensagem e, desde 01/10/2026, também a resposta de utilidade na janela de 24 h [27]. Só com a conta Meta do cliente |
| 8 | **Fechamento do mês assistido** (DRE gerencial a partir do ERP, comparação com o mês anterior, checklist de pendências) | Alto para quem tem ERP | Médio: depende de plano de contas do ERP; o grill pergunta a regra | Médio: Conta Azul e Omie já têm DRE [19] | Total (só lê) |
| 9 | **Cadastros leves** (CRM simples, ordens de serviço, pedidos) para quem não tem sistema | Médio: útil para o micro sem sistema | Alto: formulários, permissões, histórico, backup, LGPD, suporte | **Alto**: concorre com grátis (HubSpot 2 usuários, Agendor 3, RD 4, Pipefy 5 processos) [12][15][16][34] | Não fere a regra literal (o dado nasce no Lastro), mas **muda o produto**: o Lastro vira sistema de registro e passa a responder pela guarda do dado |
| 10 | **Compartilhamento externo** (contador, sócio, investidor veem um painel com link) | Médio | Baixo a médio: a chave de leitura do BI já existe (`docs/planos/bi-sem-atrito.md`) | Baixo | Total; atenção a dado pessoal (o Lastro já detecta CPF, CNPJ, e-mail e telefone em `lastro/pessoal.py`) |
| 11 | **Escrever de volta na fonte** (corrigir duplicado no CRM, criar tarefa no ERP) | Médio | Alto | Alto | **Viola** a regra e a ADR 0002. Não recomendo |
| 12 | **Novos conectores**: Tiny, ponto (Sólides), atendimento (Blip, Zenvia), tarefas (monday, Pipefy) | Médio a alto: amplia o "qualquer empresa" | Médio por conector (o motor é declarativo) | Baixo | Total, se a API tiver credencial de leitura. **Não confirmei** a documentação de API de cada um nesta pesquisa |

**Honestidade sobre as tensões:**
- Alerta, ação, meta e resumo são dados **do Lastro**, gravados no banco dele. Isso não fere "fonte do cliente só em leitura", mas exige que o Tiago aceite que o Lastro guarde estado de operação, não só de projeto.
- WhatsApp não é grátis em nenhum desenho com a API oficial [27]. O Blip Go usa o app WhatsApp Business [25], mas reproduzir isso exigiria avaliar os termos da Meta (**não confirmado** se é permitido para um terceiro).
- A auditoria em duas camadas (revisor humano) não escala para alerta diário. É preciso decidir se o indicador recorrente herda a aprovação da demanda que o criou.

---

## 6. Referências de UX para o portal do dono de PME

Só padrões, sem marca.

| Referência | O que copiar | Fonte |
|---|---|---|
| **Stripe Dashboard (home)** | Home com indicadores de desempenho e, junto, **alertas que pedem ação** (disputa aberta, verificação pendente). Widgets que o usuário adiciona, remove e reordena. Seletor de período **com comparação** ao período anterior. Aviso de que o gráfico é estimativa e link para o relatório exato | [37] |
| **Shopify App Home (setup guide)** | Checklist de primeiros passos na home: cada passo com título, descrição, ilustração e botão; contador "N de M concluídos"; passos recolhíveis; onboarding curto, fácil de achar e **removível** quando termina | [36] |
| **Shopify (empty state)** | Estado vazio centrado com ação principal e secundária. Em lista filtrada sem resultado, explicar **por que** está vazia e dar a ação de recuperação. Testar vazio, carregando e erro em tela estreita e larga | [36] |
| **NN/g, estados vazios em aplicações complexas** | Três regras: dizer o estado do sistema (vazio ≠ carregando ≠ erro), ensinar o que aparecerá ali e dar o caminho direto para preencher. Dica no contexto funciona melhor que tutorial forçado | [35] |
| **Notion e Airtable (um dado, várias telas)** | A mesma base aparece como tabela, kanban, calendário ou gráfico, e cada visão guarda o próprio filtro. Quem só consome vê uma "interface" simplificada, separada de quem monta | [29][30] |
| **monday.com (painel de vários quadros)** | Painel que soma várias fontes em widgets; é o lugar que o gestor abre todo dia | [28] |

**Aplicação direta ao Lastro** (cruzando com `docs/ux/diagnostico-portal-dez.md`):
1. A home vira o cockpit: 3 a 6 indicadores com comparação de período, uma faixa "precisa da sua atenção" (alertas, carga que falhou, revisão pendente) e o checklist de primeiros passos enquanto a empresa é nova (conectar sistema, subir planilha, responder o grill, aprovar o primeiro painel).
2. A navegação separa **uso diário** (Início, Indicadores, Perguntar, Ações) de **configuração** (Fontes, Conta).
3. A prova (auditoria, rastro) fica recolhida em "como chegamos neste número", a um clique de cada indicador.
4. Estado vazio de cada tela com a ação que a preenche ("Conecte seu CRM para ver o funil aqui").

---

## Proposta de módulos para o Lastro

Ordem: valor para o dono × esforço baixo × encaixe com as regras.

### P1 (fazem o Lastro ser aberto todo dia)

**1. Início (cockpit do dono)**
- **O que é:** tela inicial com os indicadores principais de todas as fontes, a faixa "precisa da sua atenção" e o checklist de primeiros passos.
- **Por que toda empresa precisa:** o dono quer ver a empresa em um minuto. Hoje o portal abre num formulário vazio (diagnóstico #1).
- **Como se apoia no que existe:** gold das demandas aprovadas, painéis HTML, avisos de carga (`cargas.py`).
- **Fica de fora:** construtor de painel livre (arrastar e soltar), gráficos editáveis pelo cliente.

**2. Indicadores com metas e alertas**
- **O que é:** cada indicador tem definição (vinda do grill), meta, faixa de alerta e histórico. Depois de cada carga, o Lastro recalcula e marca o que saiu da faixa.
- **Por que toda empresa precisa:** a falta de controle de resultado e de previsão de caixa está entre as dores documentadas [8][11].
- **Como se apoia no que existe:** Decisão do grill (a regra é do cliente, ADR 0011), carga agendada, auditoria camada 1 para checar o cálculo.
- **Fica de fora:** metas por vendedor com comissão, OKR, previsão estatística.

**3. Resumo automático por e-mail**
- **O que é:** e-mail diário ou semanal com os indicadores, os alertas e o link para o cockpit.
- **Por que toda empresa precisa:** o número chega sem o dono lembrar de abrir o app.
- **Como se apoia no que existe:** relatórios já gerados (`relatorio.py`), carga agendada, gatilho por hora.
- **Fica de fora:** WhatsApp (vai para P2, com conta do cliente) e edição do layout do e-mail.

**4. Conciliação entre sistemas**
- **O que é:** lista de divergências entre fontes: negócio ganho no CRM sem pedido ou nota no ERP, cliente em duplicidade, valor diferente entre planilha e ERP, registro parado.
- **Por que toda empresa precisa:** quem tem mais de um sistema tem divergência; isso é retrabalho e receita perdida.
- **Como se apoia no que existe:** silver com chave e deduplicação, conectores de CRM e ERP já no catálogo, grill para perguntar "qual campo liga os dois".
- **Fica de fora:** corrigir a divergência na fonte (viola ADR 0002) e a conciliação bancária (já é feita pelo ERP [19]).

### P2 (aumentam o uso e a retenção)

**5. Ações**
- **O que é:** alerta ou divergência vira ação com responsável, prazo e estado, guardada no Lastro.
- **Por que toda empresa precisa:** número sem dono não muda nada.
- **Como se apoia no que existe:** papéis do tenant (demandante, revisor, admin), banco com RLS por empresa.
- **Fica de fora:** gestão de projetos completa e criar tarefa dentro do CRM ou ERP do cliente.

**6. Pergunte geral (portal) e Pergunte no WhatsApp**
- **O que é:** perguntar em português sobre tudo que está conectado, não só sobre uma demanda. Depois, o mesmo canal pelo WhatsApp.
- **Por que toda empresa precisa:** 80% dos donos têm o WhatsApp como canal principal [5].
- **Como se apoia no que existe:** `pergunte.py` (a LLM vê só nomes de colunas, nenhuma linha vai ao provedor), trava de SQL.
- **Fica de fora:** WhatsApp no plano grátis. A API oficial cobra por mensagem [27]; só com a conta Meta do cliente.

**7. Fechamento do mês**
- **O que é:** DRE gerencial e comparação com o mês anterior a partir do ERP, com checklist do que falta (lançamento sem categoria, venda sem nota).
- **Por que toda empresa precisa:** fechar o mês é rotina de toda empresa com ERP, e a gestão de despesas toma horas por semana (secundária) [9].
- **Como se apoia no que existe:** conectores Omie, Conta Azul, Bling e Sienge; grill para o plano de contas; auditoria camada 2 para o contador revisar.
- **Fica de fora:** contabilidade fiscal, apuração de impostos e emissão de nota.

### P3 (decisão de produto antes de construir)

**8. Compartilhamento externo**
- **O que é:** link ou acesso de leitura de um painel para contador, sócio ou investidor.
- **Por que toda empresa precisa:** o contador e o sócio pedem os mesmos números todo mês.
- **Como se apoia no que existe:** chave de leitura do BI, detecção de dado pessoal (`pessoal.py`).
- **Fica de fora:** portal do cliente final (o cliente da PME).

**9. Cadastros leves**
- **O que é:** tabelas próprias configuráveis (pipeline simples, ordem de serviço, pedido) para quem não tem sistema.
- **Por que toda empresa precisa:** o micro sem sistema também quer indicador, e hoje só tem planilha.
- **Como se apoia no que existe:** upload de planilha e grill; o cadastro seria "a planilha morando no Lastro".
- **Fica de fora:** tudo que um CRM ou ERP faz de verdade (nota, estoque, cobrança). **Ressalva:** o risco competitivo é alto e muda o Lastro de "lê seus sistemas" para "é seu sistema". Alternativa barata: recomendar a planilha Google modelo e lê-la pelo conector que já existe.

**10. Novos conectores para fechar as categorias**
- **O que é:** Tiny (ERP e estoque), ponto e RH (Sólides), atendimento (Blip, Zenvia), tarefas (monday, Pipefy).
- **Por que toda empresa precisa:** sem RH e atendimento, o cockpit não cobre equipe nem cliente.
- **Como se apoia no que existe:** motor declarativo do catálogo (`lastro/saas/catalogo.yaml`).
- **Fica de fora:** qualquer conector sem credencial só de leitura. **Não confirmei** a API de cada um nesta pesquisa.

---

## Perguntas para o Tiago

1. **Cadastros próprios ou só leitura?** O Lastro passa a guardar dado operacional que nasce nele (ações, metas, cadastros leves) ou continua guardando só cópia e resultado de análise? Ações e metas parecem aceitáveis; cadastros mudam o produto.
2. **Como cobra?** Por módulo (cockpit, conciliação, fechamento), por empresa, por número de fontes ou mantém os planos `consulta`, `pipeline` e `operacao`? O cockpit e os alertas dependem da carga agendada, que hoje é do plano Operação.
3. **WhatsApp:** aceita que o canal só exista com a conta Meta do cliente e o custo por mensagem dele? Ou o Lastro absorve a cobrança e cobra à parte?
4. **Revisor humano no recorrente:** um indicador aprovado uma vez pode gerar alertas diários sem nova revisão? O que acontece quando a fonte muda de forma?
5. **Público:** o dono sem analista (que precisa de cockpit pronto) ou a empresa que já tem BI (que precisa do gold)? A home e a linguagem mudam muito entre os dois.
6. **Foco de setor:** Sienge, CV CRM e IMUV puxam construção e imobiliário. O "qualquer empresa" começa genérico ou por setor, com indicadores-modelo prontos?
7. **Indicadores-modelo:** o Lastro deve trazer uma biblioteca de indicadores prontos por categoria (funil, caixa, estoque) que o grill só confirma, ou tudo nasce de pergunta?
8. **Envio de e-mail:** qual provedor e qual cota grátis aceita? Sem isso o resumo automático não sai do papel.
9. **Conectores novos:** qual categoria entra primeiro, RH/ponto, atendimento ou tarefas?
10. **Ações:** lista própria no Lastro ou só link para a ferramenta de tarefas que o cliente já usa?

---

## Fontes

Todas acessadas em 01/12/2026, por busca restrita ao domínio (ver a nota no topo).

1. Cetic.br. TIC Empresas 2025: principais resultados (lançamento, 15/06/2026). https://cetic.br/media/analises/TIC-Empresas-2025-lancamento.pdf. Livro completo: https://www.nic.br/media/docs/publicacoes/2/pt-br/20260831091311/TIC_EMPRESAS_2025_PT_LIVRO.pdf
2. Cetic.br. TIC Empresas 2025, tabela G2 (ERP por porte). https://cetic.br/pt/tics/pesquisa/2025/empresas/G2/
3. Agência Sebrae. "Digitalização recorde: pequenos negócios no Brasil atingem nível histórico em 2025". https://agenciasebrae.com.br/inovacao-e-tecnologia/digitalizacao-recorde-pequenos-negocios-no-brasil-atingem-nivel-historico-em-2025/
4. Sebrae PR. "Pequenos negócios avançam em maturidade digital em 2025". https://sebraepr.com.br/impulsiona/pequenos-negocios-avancam-em-maturidade-digital-em-2025/. Também: Sebrae MG, Transformação Digital 2025. https://inteligencia.sebraemg.com.br/pesquisa/transformacao-digital-2025
5. Agência Sebrae. "WhatsApp se consolida nas vendas on-line enquanto Facebook e lojas próprias perdem fôlego" (Pulso dos Pequenos Negócios, 12ª ed.). https://agenciasebrae.com.br/dados/whatsapp-se-consolida-nas-vendas-on-line-enquanto-facebook-e-lojas-proprias-perdem-folego/
6. Agência Sebrae. "WhatsApp é o principal meio de comunicação para 80% dos negócios de serviço". https://agenciasebrae.com.br/cultura-empreendedora/whatsapp-e-o-principal-meio-de-comunicacao-para-80-dos-negocios-de-servico/
7. Agência Sebrae. "Três a cada cinco empresários já pagaram despesas da empresa com sua conta pessoa física". https://agenciasebrae.com.br/dados/tres-a-cada-cinco-empresarios-ja-pagaram-despesas-da-empresa-com-sua-conta-pessoa-fisica/
8. DataSebrae. Pesquisa Fluxo de Caixa. https://datasebrae.com.br/wp-content/uploads/2020/10/Pesquisa-Fluxo-de-Caixa-compactado.pdf
9. (secundária) Fast Company Brasil. "Gestão das finanças toma dois dias por semana do tempo nas PMEs" (Conta Simples e Visa). https://fastcompanybrasil.com/money/gestao-das-financas-rouba-dois-dias-por-semana-do-tempo-nas-pmes/. Também: Mercado & Consumo, 20/01/2025. https://mercadoeconsumo.com.br/20/01/2025/economia/pesquisa-mostra-que-39-das-mpmes-ainda-controlam-despesas-de-forma-manual
10. (secundária) Contábeis. "PMEs: 76% não possuem nenhum sistema para a gestão dos negócios". https://www.contabeis.com.br/noticias/65816/pmes-76-nao-possuem-nenhum-sistema-para-a-gestao-dos-negocios/
11. Sebrae-SP. Causa Mortis. https://www.sebrae.com.br/Sebrae/Portal%20Sebrae/UFs/SP/Pesquisas/CAUSA%20MORTIS_vf.pdf
12. RD Station. Planos e preços do CRM. https://www.rdstation.com/planos/crm/. Diferenças entre planos: https://ajuda.rdstation.com/s/article/Diferencas-entre-os-planos-Free-Basic-e-Pro?language=pt_BR
13. Ploomes. Preços. https://www.ploomes.com/precos
14. Pipedrive. Pricing. https://www2.pipedrive.com/en/pricing
15. HubSpot. Ferramentas gratuitas: https://br.hubspot.com/pricing/crm. Sales Hub: https://www.hubspot.com/pricing/sales?tier=starter
16. Agendor. Planos e preços do CRM. https://www.agendor.com.br/planos-precos/crm
17. Kommo. Preços: https://www.kommo.com/buy/tariff/. Atualização de 01/09: https://www.kommo.com/blog/kommo-pricing-update/
18. Omie. Preços: https://www.omie.com.br/precos/. Blog de planos: https://www.omie.com.br/blog/planos-omie-como-contratar-o-nosso-sistema-de-gestao/
19. Conta Azul. Planos: https://contaazul.com/planos/. Conciliação bancária: https://contaazul.com/funcionalidades/conciliacao-bancaria/. Gestão financeira: https://contaazul.com/funcionalidades/gestao-financeira/
20. Bling. Planos e preços: https://www.bling.com.br/planos-e-precos. Vendas: https://www.bling.com.br/funcionalidades/vendas. Marketplaces: https://www.bling.com.br/integracao-marketplace
21. Olist. Novo modelo de preços do ERP Olist (Tiny). https://ajuda.olist.com/plano-e-mensalidade/novo-modelo-de-precos-do-erp-olist
22. TOTVS. ERPs da TOTVS. https://www.totvs.com/blog/erp/erps-da-totvs/
23. Sólides. Controle de Ponto grátis: https://loja.solides.com.br/controle-de-ponto-gratis/. Plataforma: https://solides.com.br/. Blog do ponto: https://solides.com.br/blog/solides-controle-de-ponto/
24. Gupy. Planos e preços. https://www.gupy.io/en/precos
25. Blip. What is Blip GO: https://help.blip.ai/hc/en-us/articles/33302181138455-What-is-Blip-GO. Página do produto: https://www.blip.ai/en/blip-go/
26. Zenvia. Preços: https://zenvia.com/zoe/. Página promocional: https://zenvia.com/promos/dispare-mensagens-que-convertem/
27. Meta for Developers. Pricing on the WhatsApp Business Platform: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing. Mudanças de serviço e utilidade: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/non-template-messages
28. monday.com. Pricing: https://monday.com/pricing. Tipos de coluna: https://support.monday.com/hc/en-us/articles/115005310285-Available-column-types-on-monday-com. Painéis: https://support.monday.com/hc/en-us/articles/26233702292114-Configure-your-Dashboard
29. Notion. Pricing: https://www.notion.com/pricing. Bases de dados: https://www.notion.com/help/intro-to-databases. Visões: https://www.notion.com/help/views-filters-and-sorts. Modelos: https://www.notion.com/help/database-templates
30. Airtable. Pricing: https://airtable.com/pricing. Visão geral dos planos: https://support.airtable.com/articles/2277136852-airtable-plans-overview. Portals: https://support.airtable.com/articles/5415076460-using-airtable-portals-for-external-collaborators
31. Glide. Data sources: https://www.glideapps.com/docs/essentials/data-sources. Preços (comunidade): https://community.glideapps.com/t/latest-updates-to-glide-s-plans-and-pricing/71595
32. Retool. Pricing. https://retool.com/md/pricing
33. Odoo. Preços: https://www.odoo.com/pricing. Studio, automation rules: https://www.odoo.com/documentation/19.0/applications/studio/automated_actions.html
34. Pipefy. Planos e preços. https://www.pipefy.com/pricing/
35. Nielsen Norman Group. "Designing Empty States in Complex Applications: 3 Guidelines". https://www.nngroup.com/articles/empty-state-interface-design/
36. Shopify. Setup guide: https://shopify.dev/docs/api/app-home/latest/patterns/compositions/setup-guide. App home e onboarding: https://shopify.dev/docs/apps/design/user-experience/app-home-page. Empty state: https://shopify.dev/docs/api/app-home/latest/patterns/compositions/empty-state
37. Stripe. Web Dashboard: https://docs.stripe.com/dashboard/basics. Gráficos da home: https://support.stripe.com/questions/customize-your-dashboard-home-page-charts-for-better-business-insights
38. (secundária) B2B Stack. Pontomais vs. Tangerino. https://www.b2bstack.com.br/compare/pontomais-vs-tangerino

Fontes internas do repositório: `README.md`, `CONTEXT.md`, `lastro/saas/catalogo.yaml`, `docs/adr/0002-somente-leitura-na-credencial.md`, `docs/ux/diagnostico-portal-dez.md`, `docs/planos/bi-sem-atrito.md`, `lastro/pergunte.py`, `lastro/cargas.py`, `lastro/pessoal.py`.
