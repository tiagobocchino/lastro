# Conectar as bases do Lastro a um BI (card LST-33)

Cada empresa liga o próprio acesso de BI no portal, em **conta → Conectar ao BI**. Só o admin faz isso.

## O que o BI enxerga

Um schema só, com o mesmo nome do usuário (`bi_<10 letras e números>`). O nome não revela a empresa. Dentro dele:

| Tabela | De onde vem |
| --- | --- |
| `fonte_<nome>` | cada fonte de arquivo da empresa. Numa fonte SQLite, uma tabela por tabela |
| `d<id>_fato`, `d<id>_dim_*` | o gold de cada demanda **aprovada**, em esquema estrela: a fato liga nas dimensões pelas colunas `*_id` |
| `d<id>_silver` | a tabela limpa da demanda, antes do modelo dimensional |
| `painel_<id>_<pergunta>` | **tabela pronta** (LST-46): a fato já ligada às dimensões, com `data`, `ano`, `mes`, `ano_mes`, as medidas e `registros` (= 1, some para contar). Escolha esta no Data Studio ou no Power BI: sem consulta personalizada e sem relações |

O Lastro atualiza essas tabelas:
- quando o admin clica em **publicar agora**;
- depois de cada carga agendada boa (LST-7);
- depois de cada demanda aprovada.

A troca acontece numa transação só: o BI vê a versão antiga inteira ou a nova inteira. Cada tabela tem limite de 1 milhão de linhas (o banco gratuito tem 500 MB); se passar disso, a tabela é cortada e o portal avisa.

## O que o usuário do BI não consegue fazer

As travas valem no próprio Postgres e são testadas em `tests/test_postgres.py`:
- ler o schema de outra empresa, as tabelas do Lastro (`usuarios`, `demandas`…), o `interno` ou o Vault;
- gravar, apagar ou criar tabela, mesmo desligando o modo só leitura da sessão (falta o privilégio);
- ficar numa consulta por mais de 120 segundos, ou abrir mais de 5 conexões.

A senha aparece **uma única vez**, ao ligar o BI ou ao trocar a senha. No banco fica só o hash do Postgres. Na hora, o Lastro entra com a credencial nova pelo mesmo caminho do BI e mostra o resultado na tela.

## Dados de conexão

O portal mostra cada um com botão de copiar:

| Campo | Valor em produção |
| --- | --- |
| Servidor | host do Session pooler do Supabase (`aws-…-sa-east-1.pooler.supabase.com`) |
| Porta | `5432`, o modo sessão, que aceita os BIs |
| Banco | `postgres` |
| Usuário | `bi_xxxxxxxxxx.<ref do projeto>` |
| SSL | obrigatório |

## Power BI pela internet, sem certificado e sem gateway (recomendado, LST-47)

O certificado do banco vem de uma autoridade própria do Supabase. O Power BI Desktop recusa esse certificado até ele ser importado, e o Power BI Service não aceita importar. Por isso o caminho recomendado é por HTTPS:

1. No portal, em **conta → Conectar ao BI → gerar a chave de leitura**. A chave (`lst_…`) aparece uma vez; guarde como senha. Só o hash fica no banco.
2. No painel da demanda, **baixar projeto do Power BI**. Ele já vem com os parâmetros `Api` (endereço do Lastro) e `ChaveLastro`.
3. No Desktop, vá em **Transformar dados → Gerenciar parâmetros** e cole a chave em `ChaveLastro`. Se ele pedir credencial para o endereço, escolha **Anônimo** (quem autentica é a chave). Depois clique em **Atualizar**.
4. No Service, depois de publicar, vá em **Configurações do modelo semântico → Credenciais da fonte de dados** e escolha **Anônimo**. Se aparecer, marque "Ignorar conexão de teste". Não precisa de gateway.

Por trás:
- `GET /bi/v1/<tabela>.parquet` com o cabeçalho `X-Lastro-Chave` lê a tabela **já publicada** no BI (do Postgres, não do disco; sobrevive a deploy).
- Só as tabelas do schema da própria empresa são servidas; nome fora da lista dá 404.
- `GET /bi/v1/` responde sem chave e sem dado, para o teste de conexão do Service.
- Trocar ou revogar a chave, ou desligar o BI, corta o acesso na hora.
- **Limite:** cada atualização baixa as tabelas inteiras pelo Render; o plano gratuito tem cota de tráfego mensal. Para volumes grandes, prefira atualização diária, não de hora em hora.

Quer o Postgres direto, por exemplo para DirectQuery? Baixe o projeto com `?via=postgres` e siga a seção abaixo.

## Power BI Desktop (gratuito)

1. **Página Inicial → Obter dados → Banco de dados PostgreSQL**.
2. Servidor: `HOST:5432`. Banco de dados: `postgres`. Modo: **Importar**, ou DirectQuery se quiser sempre o dado da hora.
3. Credenciais: aba **Banco de dados**, com o usuário e a senha do portal.
4. Marque as tabelas `d<id>_fato` e `d<id>_dim_*`. As relações saem pelas colunas `*_id`.

O Power BI Desktop pode recusar o certificado do Supabase ("a cadeia de certificados foi emitida por uma autoridade que não é confiável"). Se acontecer, há duas saídas:
- baixe o certificado em **Supabase → Database → Settings → SSL Configuration → Download certificate** e importe no Windows em **Autoridades de Certificação Raiz Confiáveis**;
- ou aceite a conexão sem criptografia quando o Power BI perguntar. Prefira a primeira.

## Data Studio pela planilha Google, sem senha nem certificado (recomendado, LST-48)

1. No portal, vá em **conta → Conectar ao BI → conectar minha conta Google**. O Google pede permissão só para "arquivos que você usar com este app" (`drive.file`). O Lastro não enxerga o resto do Drive.
2. Na volta, o Lastro cria a planilha **Lastro · BI · <empresa>** no Drive do cliente, com uma aba `painel_…` por demanda aprovada e uma aba LEIA-ME.
3. No Data Studio, use **Criar → Fonte de dados → Planilhas Google → a planilha → a aba**. Uma fonte de dados por aba. Some `registros` para contar.
4. A cada publicação (aprovação, carga agendada, "publicar agora"), as abas `painel_…` são regravadas. Abas que o cliente criar ficam intactas. O botão **enviar agora** força uma atualização.

Detalhes:
- **Sem injeção de fórmula:** os valores são gravados com `RAW`, então um texto do cliente que começa com `=` continua texto.
- **Tamanho:** cada aba tem o tamanho exato dos dados, porque célula vazia também conta no limite de 10 milhões de células do Google. Acima de ~9 milhões, a tabela fica de fora com aviso. Nesse caso, use o Power BI por HTTPS ou o Postgres.
- **Planilha apagada:** se o cliente apagar a planilha, o próximo envio cria outra.
- **Desconectar:** apaga a autorização do cofre. A planilha continua no Drive do cliente, que é dono dela.

**Configuração única no Google Cloud** (o mesmo app OAuth do conector Google Sheets, `LASTRO_OAUTH_GOOGLE_SHEETS_CLIENT_ID` e `_CLIENT_SECRET` no Render):
- Ative a **Google Sheets API** no projeto.
- Na tela de consentimento, inclua o escopo `.../auth/drive.file`. Ele é não sensível e não exige verificação do Google.
- Em "URIs de redirecionamento autorizados", cadastre `https://lastro-api-73zx.onrender.com/oauth/retorno` (ou o domínio próprio). O Lastro monta essa URL pelo endereço que recebeu o pedido.
- Enquanto o app estiver em modo "Teste" no Google, só os e-mails cadastrados como testadores conseguem autorizar.

## Looker Studio, agora chamado Data Studio (gratuito)

### Relatório pronto por modelo (LST-53)

O caminho com menos passos para o cliente: o Tiago monta um **modelo** por tipo de relatório (vendas por vendedor, funil, produtos, RH), seguindo `docs/looker/roteiro-modelos.md`, e cadastra o link de cada modelo no Render (`LASTRO_LOOKER_VENDAS`, `_FUNIL`, `_PRODUTOS`, `_RH`; vale o link inteiro ou só o ID). No portal, o botão **relatório no Looker Studio** da demanda:

- lista os modelos e diz quais servem para a tabela pronta, com as colunas que faltam nos que não servem;
- gera o link da [Linking API](https://developers.google.com/looker-studio/integrate/linking-api), que copia o modelo para o Looker Studio de quem clica, já ligado à aba `painel_<id>_…` da planilha Google do cliente (fonte `ds0`, conector Planilhas Google);
- exige a planilha conectada e enviada (seção acima); se a aba sumiu, pede um novo envio em vez de gerar um link quebrado.

O modelo precisa estar compartilhado como "qualquer pessoa com o link pode ver". Campo calculado fica no gráfico, nunca na fonte: o link troca a fonte inteira.


Passos conferidos na documentação oficial (`docs/infra/fontes/datastudio-connect-to-postgresql.txt`).

1. Em https://lookerstudio.google.com: **Criar → Fonte de dados → PostgreSQL**. Autorize, se ele pedir.
2. Aba **BÁSICO**: nome do host, porta `5432`, banco `postgres`, usuário e senha do portal.
3. **SSL:** marque **Ativar SSL**. O Data Studio pede o arquivo do certificado do servidor: baixe em **Supabase → Database → Settings → SSL Configuration → Download certificate** e envie esse arquivo.
4. **AUTENTICAR**: aparece a lista de tabelas do seu schema. Escolha uma e clique em **CONECTAR**.

**O caminho mais simples (LST-46):** escolha a tabela `painel_<id>_…` da demanda. Ela já traz as dimensões e a data; some `registros` para contar. Categoria vazia aparece vazia: se ela deve virar um rótulo, isso é regra do seu negócio (ADR 0011).

Cada fonte de dados do Data Studio é **uma tabela ou uma consulta personalizada**. Para usar o esquema estrela de uma demanda aprovada numa fonte só, escolha **CONSULTA PERSONALIZADA**, por exemplo:

```sql
SELECT v.vendedor, d.ano_mes, f.valor_vendido, f.valor_orcado
FROM d1_fato f
JOIN d1_dim_vendedor v USING (vendedor_id)
JOIN d1_dim_data d USING (data)
```

Troque `d1_` pelo número da demanda. O usuário do BI já procura no próprio schema, então não precisa do prefixo `bi_…`.

**Limites que a documentação traz:**
- Testado oficialmente até o PostgreSQL 14. O Supabase é mais novo; os tipos que usamos (números, texto, booleano e data) são suportados.
- Consultas acima de 3 a 5 minutos expiram.
- O Supabase não restringe IP por padrão; se um dia restringir, libere as faixas que o Data Studio publica.

**Link pronto de criação (Linking API): ainda não.** A referência oficial fica em `developers.google.com`, que esta sessão não alcança. Por fonte de terceiros, a Linking API não tem conector PostgreSQL.

## Metabase OSS (gratuito, testado)

**Admin → Bancos de dados → Adicionar → PostgreSQL**, com os mesmos dados e SSL.

Testado em 25/11 com o Metabase v0.52.4 (Docker) contra o Postgres local, usando a credencial que o portal gerou:
- o Metabase listou só o schema da empresa, com 9 tabelas;
- o total vendido saiu igual ao da auditoria, 14.030.477,92;
- ler a outra empresa, gravar e ler os usuários do Lastro deu erro de permissão.

## Sem conector de banco

Em **conta → Exportar fontes**, o admin ou o demandante baixa cada fonte em **CSV** (Excel, Google Sheets, upload no Looker Studio) ou **Parquet** (Power BI, Python). É uma cópia: a fonte original não é alterada.

## Desligar

Use **desligar** no portal: o usuário perde o login na hora. Ao ligar de novo, o usuário e o schema continuam os mesmos e a senha é nova.

## Painel pronto da demanda (LST-34)

Numa demanda **aprovada**, o bloco **Painel** monta o painel e deixa pedir mudanças em português ("adicione um gráfico de barras de valor vendido por estado"). O painel sai de dois jeitos:
- **baixar HTML:** abre em qualquer navegador, sem servidor e sem custo;
- **baixar projeto do Power BI:** um `.zip` com o projeto aberto (`.pbip`).
  - Abra o `.pbip` no Power BI Desktop gratuito, informe o usuário e a senha do BI e clique em **Atualizar**.
  - Com o BI da empresa ligado, o projeto já aponta para o servidor e o schema dela.
  - Sem o BI ligado, os parâmetros `Servidor`, `Banco` e `Esquema` vêm para preencher em **Transformar dados → Gerenciar parâmetros**.

Cada mudança vira uma nova versão e fica no rastro da demanda. O Lastro não sobrescreve o projeto que você já baixou e editou.
