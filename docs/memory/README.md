# docs/memory

Armadilhas e fatos operacionais. Uma linha por nota.

- [card-no-jira-e-no-board](card-no-jira-e-no-board.md) — Card criado no Jira só existe quando está no board local e no GitHub; conferir com scripts/conferir_board.py.
- [yaml-dois-pontos-na-descricao](yaml-dois-pontos-na-descricao.md) — descrição de nota com dois-pontos quebra o YAML: use aspas.
- [docker-build-atras-de-proxy](docker-build-atras-de-proxy.md) — build atrás de proxy com CA própria; como medir o tamanho real da imagem
- [oauth-refresh-rotativo-e-relogio-zero](oauth-refresh-rotativo-e-relogio-zero.md) — refresh_token rotativo exige gravar no cofre na hora; `agora or time.time()` falha com relógio em 0.0; RD CRM v1 × v2.
- [portal-de-api-com-javascript](portal-de-api-com-javascript.md) — doc "baixada" pode ser só a casca HTML; especificação real via Playwright; Newman --env-var sobrepõe variável de coleção; folga no limitador.
- [supabase-chave-secreta-no-apikey](supabase-chave-secreta-no-apikey.md) — sb_secret_ só no cabeçalho apikey; conferir o espelho com scripts/conferir_espelho.py.
- [postgres-on-conflict-where-silencioso](postgres-on-conflict-where-silencioso.md) — upsert com WHERE de tenant não falha no Postgres: use RETURNING; teste isolamento nos dois bancos; pg_cron ausente no Postgres local.
- [vault-conferir-formato-sem-ler](vault-conferir-formato-sem-ler.md) — conferir segredo do Vault pelo formato, sem ler o valor; exemplo das instruções costuma ir parar no Vault; responder em português.
- [qa-playwright-e-relatorio](qa-playwright-e-relatorio.md) — toda entrega: Playwright como avaliador e relatório de evidências e cobertura (scripts/relatorio_qa.py) anexado ao card do Jira; conferir o rastro, não só a tela.
- [portal-app-js-nome-repetido](portal-app-js-nome-repetido.md) — app.js sem módulos: função de mesmo nome apaga a outra em silêncio; teste em tests/test_portal_js.py.
- [dockerignore-e-copy](dockerignore-e-copy.md) — COPY de pasta no .dockerignore quebra o deploy do Render ("failed to compute cache key"); teste em tests/test_infra.py.
- [planilha-do-mundo-real](planilha-do-mundo-real.md) — aspas no nome da coluna, moeda em texto "R$ 1.234,56" e nº de processo somado como valor; nomes do gold só por construtores.ident; testes em tests/test_nomes_de_coluna.py.
- [disco-efemero-no-render](disco-efemero-no-render.md) — arquivo pode sumir do servidor: publicar o BI só apaga o que recria; confira os avisos antes de reenviar fontes (em 25/11 os arquivos sobreviveram ao deploy).
- [power-bi-chave-de-leitura](power-bi-chave-de-leitura.md) — "Não foi possível autenticar" no Power BI = 401 do Lastro; ler interno.bi_recusas (motivo, tamanho e início) em vez de pedir a chave.
- [powerbi-medida-com-nome-de-coluna](powerbi-medida-com-nome-de-coluna.md) — medida e coluna com o mesmo nome (sem diferenciar caixa) impedem o PBIP de abrir; TMDL não tem schema, só o Desktop acusa.
- [lighthouse-nao-mede-375](lighthouse-nao-mede-375.md) — Lighthouse mobile emula 412 px e deu 100 com o site rolando para o lado em 375; medir scrollWidth no Playwright de 320 a 1440.
- [empresa-exemplo-nomes-no-banco](empresa-exemplo-nomes-no-banco.md) — alfa/beta/gama/delta trocados direto no banco do BI em 26/11; publicar de novo volta os nomes antigos até recarregar a base pelo simulador atual.
