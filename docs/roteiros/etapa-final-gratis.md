# Etapa final do Tiago: o que dá para fazer de graça

**Estado em 01/12/2026.** Estes são os passos que só o Tiago pode dar, porque usam as contas e a máquina dele. Tudo aqui é gratuito. O que precisa de conta paga está no fim, em "Para o futuro".

**Regra de ouro:** nenhuma chave, senha ou token vai para o chat, card ou arquivo. Chave só entra no campo certo de cada sistema: Render, Streamlit ou Power BI.

**Ordem sugerida** (cada passo usa o anterior):

| # | Card | O que é | Tempo |
|---|---|---|---|
| 0 | — | Gerar a chave de leitura do BI e a chave do Gemini | 5 min |
| 1 | LST-57 | Pôr a chave do Gemini no Render | 5 min |
| 2 | LST-54 | Publicar o Streamlit | 15 min |
| 3 | LST-34 | Abrir o projeto no Power BI Desktop | 20 min |
| 4 | LST-53 | Montar os modelos do Looker Studio | 1 a 2 h (um modelo por vez) |
| 5 | LST-36 | Fecha sozinho com os passos 3 e 4, mais uma conversa no "Pergunte" | 10 min |
| 6 | LST-56 | Remover as contas de teste | no fim da fase de testes |

Depois de cada passo, mande ao Claude o print ou o link pedido. Ele confere e fecha o card.

---

## 0. Entrar na empresa de exemplo e separar as duas chaves (antes de tudo)

**A empresa de teste** se chama **"Empresa Exemplo (dados simulados)"**. Todos os dados dela são sintéticos: nenhum dado ou conta de cliente.
- Entre no portal com o e-mail **`robo@exemplo.lastro`**, com a mesma senha de antes. O e-mail mudou em 01/12; a senha, não.
- Se você não tiver essa senha, peça ao Claude um acesso seu nessa empresa: ele cria um usuário com senha provisória, trocada no primeiro login.


1. **Chave de leitura do BI** (`lst_…`):
   - **A empresa de exemplo já tem uma chave ativa**: a que você usou em 26/11 no Power BI. Use essa, se a tiver guardada.
   - Só se você não tiver a chave guardada: no portal (https://lastro-api-73zx.onrender.com), como admin da empresa de exemplo, abra **conta → Conectar ao BI → Power BI**, clique em **trocar a chave** e guarde a nova no gerenciador de senhas. Ela aparece uma vez só.
   - Gere **uma vez só**: cada chave nova derruba a anterior, e o Streamlit e o Power BI usam a mesma.
2. **Chave do Gemini** (grátis):
   - Abra https://aistudio.google.com e clique em **Get API key → Create API key**, no projeto `lastro-515811`.
   - A chave começa com `AIza`. Guarde-a também.

## 1. LST-57 · Gemini no "Pergunte" do portal

1. Abra https://dashboard.render.com e escolha o serviço **lastro-api**.
2. Vá em **Environment → Add Environment Variable**:
   - **Key:** `GOOGLE_API_KEY`
   - **Value:** a chave do Gemini
3. Clique em **Save Changes**. O Render publica de novo sozinho, em 3 a 5 minutos.
4. **Conferir:** abra uma demanda aprovada, faça uma pergunta no **Pergunte** e avise o Claude. Ele confere no registro da demanda se a resposta veio do Gemini.

## 2. LST-54 · Streamlit (relatórios rápidos)

O passo a passo completo está em `docs/infra/streamlit.md`. Em resumo:

1. Entre em https://share.streamlit.io com o GitHub.
2. **Create app**, preenchendo:
   - **Repository:** `tiagobocchino/lastro`
   - **Branch:** `main`
   - **Main file path:** `lastro/rapido/app.py`
   - **Python version:** 3.12
3. Em **Secrets**, cole as duas chaves do passo 0:

   ```toml
   LASTRO_API = "https://lastro-api-73zx.onrender.com"
   LASTRO_CHAVE = "lst_..."
   GOOGLE_API_KEY = "AIza..."
   ```

4. **Conferir:**
   - vendas **211.290.267,16**, funil **532.781.125,76** e RH **239**;
   - no **Pergunte**: "vendas por região da obra por mês".
5. Mande ao Claude o **link do app** e um **print do Pergunte**.

## 3. LST-34 · Power BI Desktop

O Power BI Desktop é gratuito e não exige conta: dá para fechar o pedido de login.

1. Instale o **Power BI Desktop** pela Microsoft Store (Windows).
2. No portal, abra uma demanda aprovada da empresa de exemplo (por exemplo, a de vendas) e vá ao **dashboard**.
3. Clique em **baixar projeto do Power BI**. Se quiser o relatório de várias páginas, use **relatório de entrega (Power BI)**.
4. Extraia o `.zip` e abra o arquivo `.pbip`.
5. Vá em **Transformar dados → Gerenciar parâmetros**, cole a chave de leitura em `ChaveLastro` e clique em **Fechar e aplicar**.
   - Se ele pedir credencial para o endereço, escolha **Anônimo**: quem autentica é a chave.
6. Clique em **Atualizar**.
7. **Conferir:** o cartão do total tem de bater com o portal. Se o painel tiver as medidas novas (conversão, mês até hoje), elas aparecem como medidas do modelo.
8. Mande ao Claude um **print** do relatório aberto.
   - Se der erro, cole a mensagem em **conta → Conectar ao BI → Deu erro?** no portal. Se não resolver, mande o print do erro.

## 4. LST-53 · Looker Studio por modelo

Gratuito, com a sua conta Google. É o passo mais longo: faça **um modelo por vez**, começando pelo de vendas.

1. **Planilha:**
   - A empresa de exemplo **já tem a conta Google conectada e uma planilha**.
   - No portal (admin da empresa de exemplo), abra **conta → Conectar ao BI → Data Studio** e clique em **enviar agora**, para a planilha receber as tabelas de hoje.
   - Confira pelo link **abrir a planilha**: ela tem uma aba `painel_…` por demanda.
   - Nesse envio, o título da planilha passa a ser "Lastro · BI · Empresa Exemplo (dados simulados)".
   - Se aparecer erro de autorização, clique em **conectar minha conta Google** de novo.
2. **Modelos:** siga `docs/looker/roteiro-modelos.md`, página a página. Cada modelo usa a aba da demanda correspondente:
   - Vendas por vendedor → demanda de vendas;
   - Funil → demanda de orçamentos;
   - Produtos → demanda de itens;
   - RH → demanda de funcionários.
3. **Compartilhar:** em cada modelo, **Compartilhar → qualquer pessoa com o link → Leitor**. Copie o link.
4. **Cadastrar no Render**, em **Environment**, uma variável por modelo, com o link copiado:
   - `LASTRO_LOOKER_VENDAS`
   - `LASTRO_LOOKER_FUNIL`
   - `LASTRO_LOOKER_PRODUTOS`
   - `LASTRO_LOOKER_RH`

   O link do modelo não é segredo.
5. **Conferir:**
   - No portal, abra a demanda, vá ao **dashboard**, clique em **relatório no Looker Studio**, depois em **gerar link** e abra o link.
   - O relatório copiado tem de mostrar **211.290.267,16** (vendas), **532.781.125,76** (funil) e **239** (RH).
6. Mande ao Claude o print de cada relatório copiado.

## 5. LST-36 · Fase 3 da base simulada

Não precisa de conta paga nem de passar senha. A fase 3 fecha com:

- **Power BI Desktop ligado ao BI:** é o passo 3.
- **Data Studio ligado ao BI:** são os passos 1 e 4.
- **Conversa com o Intérprete:** no portal, abra as demandas de vendas, funil e RH da empresa de exemplo e faça uma pergunta em cada **Pergunte**, por exemplo "qual região cresceu mais?". Mande os prints.

> **Atenção:** não clique em **publicar agora** no BI da empresa de exemplo. Os nomes fictícios (alfa, beta, gama, delta) foram trocados direto no banco, e publicar de novo volta os nomes antigos (`docs/memory/empresa-exemplo-nomes-no-banco.md`). Enviar a planilha (passo 4) não publica e pode ser feito à vontade.

## 6. LST-56 · Contas de teste (no fim)

Só quando você decidir que a fase de testes acabou:

1. Avise o Claude. Ele lista as contas de teste e, com o seu ok, remove-as do banco.
2. No Render, em **Environment**, apague a variável `LASTRO_CONTAS_DEMO`. Sem ela, o portal deixa de mostrar as contas de demonstração.

---

## Para o futuro (contas pagas)

| O quê | Por que é pago | Quando faz sentido |
|---|---|---|
| Publicar e agendar a atualização no **Power BI Service** e compartilhar com o cliente | Exige conta corporativa (não aceita Gmail) e licença Pro, de uns US$ 14 por usuário por mês, para compartilhar | Primeiro cliente que usa Power BI |
| **Render pago** (sem "dormir") | O plano grátis hiberna, e a primeira abertura do dia leva cerca de 30 s (foi o que travou a demanda 26 em 01/12) | Quando houver cliente usando todo dia |
| Mais de uma instância do servidor | Escala; a trava do LST-59 precisaria ir para o banco | Bem depois |
