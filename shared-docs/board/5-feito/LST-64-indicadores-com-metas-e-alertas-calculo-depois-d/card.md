---
chave: LST-64
jira: https://adelecrm.atlassian.net/browse/LST-64
secao: NUC
status: feito
especialista: engenheiro-de-dados
---

# Indicadores com metas e alertas: cálculo depois de cada carga, histórico e tela

**Por quê:** é o que faz o dono abrir o app todo dia (pesquisa, P1). **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-61.

## Critérios de aceite

- [x] Indicador = medida aprovada (de uma análise ou de um modelo) + período + meta opcional, guardado por empresa com RLS.
- [x] O valor é recalculado depois de cada carga agendada e guardado em histórico (não recalcula o passado).
- [x] Alerta quando o indicador sai da faixa (abaixo da meta, queda contra o período anterior); o alerta aparece na tela inicial.
- [x] Tela de indicadores: cartão com valor, meta, variação e minigráfico; clique abre a prova (de onde vem o número).
- [x] Testes do cálculo contra SQL direto e do isolamento entre empresas.

## Entrega (01/12)

- **Indicador** (`lastro/indicadores.py`): uma medida de uma análise **aprovada** (o cartão principal do painel, razões incluídas, ou a soma da medida do grill), um período, uma meta opcional e um sentido (maior ou menor é melhor). A medida de um modelo de setor entra no LST-65.
- **Períodos:**
  - `mes`: do dia 1 até o último dia com dado, contra o mês anterior até o mesmo dia (regras do LST-58);
  - `total`: tudo o que a análise cobre.
- **Recálculo:**
  - reaplica o pipeline aprovado (`etapas_pipeline`, extraído do Engenheiro) aos dados atuais da fonte num sandbox temporário, sem agente, sem tocar no gold aprovado e sem escrever na fonte;
  - roda depois de cada carga com sucesso (`lastro/cargas.py`), só para os indicadores que usam a fonte carregada;
  - cada cálculo vira uma linha de histórico, e o passado não muda;
  - quando o cálculo falha (por exemplo, a fonte sumiu), a falha vira um aviso no histórico e na tela inicial.
- **Alertas:**
  - abaixo da meta (ou acima, quando menor é melhor);
  - piora de 10% ou mais contra o mês anterior até o mesmo dia;
  - aparecem em "precisa da sua atenção" na tela inicial e levam ao indicador.
- **Módulo Indicadores:**
  - ligado por padrão, com cota grátis de 10 indicadores ativos, conferida no servidor (429);
  - todos os papéis veem; admin, gestor e analista criam, recalculam e removem;
  - remover desativa, e o histórico fica guardado.
- **API:** `GET` e `POST /api/indicadores`, `POST /api/indicadores/{id}/recalcular` e `DELETE /api/indicadores/{id}`.
- **Banco:**
  - tabelas `indicadores` e `indicador_valores` no SQLite e no Postgres;
  - migração `0015_indicadores.sql`, já aplicada no Supabase, com RLS: só o próprio tenant vê, só admin, gestor e analista criam e mudam, e ninguém apaga histórico.
- **Tela Indicadores:**
  - cartões com valor, período, variação, meta, selo "na meta" ou "abaixo da meta", minigráfico do histórico e alertas;
  - "ver de onde vem" abre a análise (a prova);
  - "novo indicador" com a cota de uso;
  - "remover" pede confirmação;
  - estado vazio com a primeira ação.
- **Testes:**
  - `tests/test_indicadores.py` (7 testes): cálculo de mês e total contra SQL, alertas nos dois sentidos, recálculo depois de uma carga nova (o gold aprovado não muda), período `mes` igual ao SQL do mês até hoje, erro virando aviso, e a API por papel e entre empresas;
  - `tests/test_postgres.py`: mesma interface nos dois bancos e RLS de indicadores por papel e empresa;
  - suíte completa com Postgres: 420 passando, 4 pulados.
- **QA:**
  - Playwright em 375 e 1440 px, como admin e como leitor: criar, recalcular, remover e "ver de onde vem" funcionando;
  - leitor sem botões de gestão; sem rolagem lateral e sem erro de console;
  - axe-core sem violações WCAG A e AA, depois de corrigir o contraste do selo;
  - capturas em `docs/ux/capturas/indicadores-lst64/`.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
