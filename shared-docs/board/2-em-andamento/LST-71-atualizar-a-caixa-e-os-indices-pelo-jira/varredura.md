# Varredura LST-6 a LST-69 (LST-71, 03/12)

Fontes: card.md, spec, issues do board e comentários do Jira de cada card. Feita por três agentes de leitura em paralelo; cada fato conferido no card e no código antes de virar nota.

## LST-06 a LST-26

| card | lições | já registrada em | sem registro |
|---|---|---|---|
| LST-6 | backend como `authenticated` no Postgres; RLS testada com dois JWTs (`auth_simulado.sql` no Postgres puro); testes de isolamento nos dois bancos | ADR 0008; `supabase/teste/auth_simulado.sql` se explica no cabeçalho; `docs/memory/postgres-on-conflict-where-silencioso.md` | — (o teste de mutação "desligar a RLS derruba 3 testes" é boa prática, mas não vale nota sozinho) |
| LST-7 | marca d'água = início da última carga boa, 1 h de sobreposição, deduplicação pela chave; falha não anda a marca | CONTEXT.md (Marca d'água) | — |
| LST-8 | RD CRM v2 pagina por `page[number]/page[size]`; app a cadastrar antes do piloto | `docs/memory/oauth-refresh-rotativo-e-relogio-zero.md` (v1 × v2); card ainda no backlog | — |
| LST-9 | refresh rotativo gravado na hora; relógio 0.0; RD v1 tem token fixo | `docs/memory/oauth-refresh-rotativo-e-relogio-zero.md` | — |
| LST-10 | doc "baixada" era só a casca HTML; limitador com 1% de folga; Newman espera o intervalo; Bling incremental só em algumas rotas; TOTVS bloqueia acesso automatizado | `docs/memory/portal-de-api-com-javascript.md`; `caixa/global/fontes/fonte-bling.md` (Armadilhas) | — (TOTVS seguiu para o LST-29) |
| LST-11 | Sheets omite as células vazias no fim da linha; `UNFORMATTED_VALUE` | `caixa/global/fontes/fonte-google-sheets.md` | — |
| LST-12 | — (decisão de nome) | ADR 0005 | — |
| LST-13 | — (decisão de logo) | ADR 0005 | — |
| LST-14 | página sem `<meta charset>` quebrou os acentos fora da prévia (Firebase, arquivo local) | — (o `site/index.html` já foi corrigido, mas a regra não está escrita) | **sim** → proposta 2 |
| LST-15 | tradução de SQL por dialeto validada por ida e volta no DuckDB com `EXCEPT ALL` nos dois sentidos; armadilhas por dialeto (QUALIFY, USING, SELECT INTO, CTAS); "faturamento" confundia a busca da Caixa | armadilhas por dialeto: playbooks `google-bigquery-looker.md` e `microsoft-azure-sql-power-bi.md`; os playbooks só dizem "conferido por ida e volta", sem explicar o método | **sim**: o método de ida e volta (proposta 3) e o termo ambíguo na Caixa (proposta 4) |
| LST-16 | — (gerador de notas) | código `lastro/saas/notas.py` | — |
| LST-17 | trava de SQL por lista de funções não basta; variável de host validada e a de caminho codificada | ADR 0007 (segunda trava); testes do motor | — |
| LST-19 | faturamento do Google recusado com `OR_BACR2_59`; o teste gratuito apaga tudo; o orçamento só avisa | ADR 0009; `docs/infra/conta-google-cloud.md` | — |
| LST-20 | build atrás de proxy; tamanho real da imagem | `docs/memory/docker-build-atras-de-proxy.md` | — |
| LST-21 | sandbox DuckDB travado (`enable_external_access=false`, `lock_configuration`); bucket montado | ADR 0007 | — |
| LST-22 | GitHub Actions agendado nunca rodou (HTTP 500) → `pg_cron` + `pg_net`; o Render dorme cerca de 1 min; nome do serviço ganhou sufixo | ADR 0009 (adendo); `docs/infra/render-passo-a-passo.md` | — |
| LST-23 | — (backlog) | — | — |
| LST-24 | — (Apps Script; aguarda o Tiago) | `docs/infra/funil-atendimento.md` | — |
| LST-25 | — (backlog) | — | — |
| LST-26 | Vault guardava o texto de exemplo; conferir o formato sem ler o valor; texto do eixo dentro do SVG escalava com a largura | `docs/memory/vault-conferir-formato-sem-ler.md`; `docs/infra/monitoramento.md` | **sim**: SVG com `preserveAspectRatio="none"` (proposta 1); o padrão segue em `lastro/painel.py`, `paineis.py` e `painel_html.py` |


## LST-27 a LST-47

| card | lições | já registrada em | sem registro |
|---|---|---|---|
| LST-27 | pergunta que cita um valor de categoria ("contratos fechados") pede filtro; aceitar "nenhum" somou todos os status | só no código (`filtro_citado`) | **sim** → P5 (`filtro-que-a-pergunta-cita`) |
| LST-28 | "bug" era o roteiro Playwright preenchendo o parecer antes da 2ª renderização; backend gravava certo | — | **sim** → P4 (`playwright-falso-bug-de-renderizacao`) |
| LST-29 | TOTVS é família de produtos, API no servidor do cliente; api.totvs.com.br deu 503 e a TDN bloqueia acesso automatizado; não mapear de memória | no próprio card (backlog), que é quem vai usar | não (fica no card até ele andar) |
| LST-30 | chave `sb_secret_` só no `apikey`; erro de rede cru derrubava o laço das cargas | `docs/memory/supabase-chave-secreta-no-apikey.md`; restauração parcial em `disco-efemero-no-render.md` | — |
| LST-31 | configuração antiga do Claude Code na máquina do Tiago apontava para um intermediário local | `docs/agents/mcp.md` (setup); o resto é caso único de máquina | — |
| LST-32 | upsert com WHERE de tenant não falha no Postgres | `docs/memory/postgres-on-conflict-where-silencioso.md` | — |
| LST-33 | erro no meio do `COPY` aborta a transação inteira (savepoint por tabela); DuckDB sem `fetchmany`/`fetchone` em relações; nome de schema/papel opaco porque `pg_namespace`/`pg_roles` são legíveis; container não alcança o pooler | `docs/infra/bi.md` (só o desenho e o pooler); o card diz "achados no próprio card" | **sim** → P1 (`postgres-copy-aborta-a-transacao`) |
| LST-34 | `baixar()` duplicada no app.js; TMDL só o Desktop confirma | `docs/memory/portal-app-js-nome-repetido.md`, `powerbi-medida-com-nome-de-coluna.md` | — |
| LST-35 | — | — | — |
| LST-36 | planilha real (aspas, `R$`, nº de processo somado); nomes trocados direto no banco; NAO DEFINIDO some do agrupamento; contagem como medida | `docs/memory/planilha-do-mundo-real.md`, `empresa-exemplo-nomes-no-banco.md` (o card cita o nome antigo `gimi-teste-nomes-no-banco.md`), `caixa/global/metodos/conferencia-card-x-tabela.md`, `unidade-de-contagem.md`, ADR 0011 | — |
| LST-37 | — (planejamento) | `docs/planos/painel-gratis-no-site.md` | — |
| LST-38 | cache de vetores (`LASTRO_HOME/vetores.db`) guardaria texto do visitante fora da sessão | ADR 0010 | — |
| LST-39 | — (feature) | — | — |
| LST-40 | — (feature) | — | — |
| LST-41 | detectar dado pessoal pelo valor: dígito verificador, CPF numérico sem zero à esquerda, código de produto de 11/14 dígitos é falso positivo, limiar de 80%; amostra de valores reais ia para a nota da Caixa | docstring de `lastro/pessoal.py`; `caixa/global/metodos/regras-com-dados-do-cliente.md` só diz "dado pessoal não aparece no painel" | **sim** → P6 (`dado-pessoal-pelo-valor`) |
| LST-42 | prazo numa thread não para a thread: a vaga da fila só volta quando a análise termina de verdade; IP do visitante no 1º `X-Forwarded-For` (Render) | só na docstring de `lastro/demo.py` | **sim** → P3 (`prazo-em-thread-nao-para-a-analise`) |
| LST-43 | `site/` no `.dockerignore` quebrou o deploy | `docs/memory/dockerignore-e-copy.md` | — |
| LST-44 | — (evento de teste em produção apagado para não sujar o funil) | — | — |
| LST-45 | regra de negócio vem do cliente; 10 notas de BI | ADR 0011; notas em `caixa/global/metodos` e `erros` | — |
| LST-46 | publicar sem os arquivos apagaria o BI; supor o disco zerado duplicou fontes e demandas | `docs/memory/disco-efemero-no-render.md` | — |
| LST-47 | chave sem `lst_` (1 h perdida); Parquet: id com vazio sai DOUBLE e coluna toda vazia sai NULL; `.pbids` não leva o cabeçalho da chave; `LASTRO_URL_PUBLICA` apontava para host inexistente (afetava o OAuth) | `docs/memory/power-bi-chave-de-leitura.md` (só a chave); o resto só em comentário de `lastro/api.py` e no card | **sim** → P2 (`bi-parquet-tipos-e-endereco-publico`) |


## LST-48 a LST-69

| card | lições | já registrada em | sem registro |
|---|---|---|---|
| LST-48 | Tela "Criar branding" do Google Auth Platform quebra o layout; links diretos por etapa ajudam | — (detalhe de painel externo, pouco valor) | — (não vale nota) |
| LST-49 | — (feature: 10 erros conhecidos em `lastro/bi_erros.py`, cada um com a nota de origem) | — | — |
| LST-50 | — (feature: linhagem e notebook de conferência) | `regras-com-dados-do-cliente` (linhagem) | — |
| LST-51 | Geografia sorteada com um Random próprio para não mudar os totais já conferidos | `mudar-sem-mudar-o-numero` (princípio) | — (o teste no código documenta) |
| LST-52 | Medida com o nome de uma coluna impede o PBIP de abrir; coluna de um valor só não vira página | `docs/memory/powerbi-medida-com-nome-de-coluna.md`; a 2ª está no teste | — |
| LST-53 | — (em andamento; só falta a etapa do Tiago) | `docs/infra/bi.md` | — |
| LST-54 | Conexão em cache compartilhada no Streamlit → `ResourceInUseException`; o Google desligou o `gemini-2.0-flash` | docstring em `lastro/rapido/nucleo.py`; `docs/infra/streamlit.md` (troubleshooting) | parcial: a queda do Gemini, ver proposta 4 |
| LST-55 | Lighthouse 100 com rolagem lateral em 375 px; nomes da empresa de exemplo trocados no banco | `docs/memory/lighthouse-nao-mede-375.md`, `empresa-exemplo-nomes-no-banco.md` | — |
| LST-56 | — (a fazer) | — | — |
| LST-57 | Gemini cai com 429/503 → modelo reserva; o rastro dizia "palavras-chave" e a tela dizia "Gemini"; o QA precisa de um login próprio porque as contas de teste estão trancadas | `qa-playwright-e-relatorio` (QA em geral) | **sim**: proposta 4 |
| LST-58 | Data no futuro virava o "hoje" do mês até hoje; mês anterior mais curto; `DATEADD` falha com um `dim_data` não contínuo; conversão por coorte com divisão por zero | `data-que-define-o-periodo` (só a escolha da data) | **sim**: propostas 1 e 2 |
| LST-59 | Clique duplo com o Render acordando: grill gravado 3× e execução 2×; trava por demanda, com o status relido dentro dela | — | **sim**: proposta 3 |
| LST-60 | Identificador interno `gimi-teste` amarra o Storage, o Vault e o disco (trocar = migração) | `docs/memory/empresa-exemplo-nomes-no-banco.md`; card próprio | — |
| LST-61 | Migração aplicada no Supabase **antes** do deploy; sem linha em `tenant_modulos` vale o padrão | — | **sim**: proposta 6 |
| LST-62 | O menu abria sozinho: um `display` do CSS vencia o atributo `hidden`; axe-core no lugar da nota do Lighthouse | axe em `qa-playwright-e-relatorio` | **sim**: proposta 5 |
| LST-63 | — (feature) | — | — |
| LST-64 | Recálculo num sandbox sem tocar no gold aprovado | ADR 0007 e o código | — |
| LST-65 | O grill sugeriu o recorte `tipo = 'pagar'` porque a pergunta do modelo citava "pagar"; o SQLite criado no LST-64 recusava o indicador livre | — | parcial: o SQLite vai na proposta 6; o recorte fica no código (já corrigido) |
| LST-66 | — (feature; Brevo no passo 4b de `render-passo-a-passo.md`) | `docs/infra/render-passo-a-passo.md` | — |
| LST-67 | — (feature) | — | — |
| LST-68 | — (feature; recorrência 31/01 → 28/02) | o código e os testes | — |
| LST-69 | Armadilhas das contas do Omie (datas em dd/mm/aaaa, sem data de baixa, rateio sem categoria) | `lastro/saas/catalogo.yaml` | **a nota `caixa/global/fontes/fonte-omie.md` está desatualizada**: ver "Ajuste" abaixo |

