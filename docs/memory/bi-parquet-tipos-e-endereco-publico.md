---
type: armadilha
description: "Parquet do BI por HTTPS: id com vazio sai DOUBLE e coluna toda vazia sai NULL, então o tipo vem da coluna no Postgres; .pbids não leva o cabeçalho da chave; o endereço público vem do pedido, não de LASTRO_URL_PUBLICA"
---

# BI por HTTPS: tipos do Parquet, .pbids e endereço público

**Regra:**
- O tipo de cada coluna do `/bi/v1/<tabela>.parquet` vem da coluna no Postgres, não da inferência sobre os valores.
- Não gere `.pbids` para o BI por HTTPS: só o PBIP com `Web.Contents` e os parâmetros `Api` e `ChaveLastro`.
- O endereço que vai no PBIP e no retorno do OAuth vem do próprio pedido (`x-forwarded-host`/`host`). `LASTRO_URL_PUBLICA` só entra quando o pedido não traz host.

**Why:** na validação do LST-47 (25/11):
- um id com vazio saiu DOUBLE e uma coluna toda vazia saiu NULL; no Power BI isso quebra relações e tipos;
- o `.pbids` abre a conexão sem o cabeçalho `X-Lastro-Chave` e cai em 401;
- `LASTRO_URL_PUBLICA` no Render apontava para um host que não existe, e o mesmo valor era usado no retorno do OAuth.

**How to apply:**
- Mudou a exportação Parquet? Rode `test_bi_parquet_mantem_os_tipos_do_postgres_com_vazios` e confira que os ids continuam BIGINT.
- Não confie em variável de ambiente para o endereço público: confira o valor no painel do Render antes de culpar o código.
- Erro de autenticação no Power BI: ver `power-bi-chave-de-leitura.md`.
