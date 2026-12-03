# Referências para a nova landing (LST-83, 03/12/2026)

**Como foi feito:** busca na web em 03/12. A rede da sessão na nuvem não abre os sites (DNS bloqueado), então ficaram de fora as capturas e a leitura direta. O que está aqui vem dos resumos e análises publicados sobre essas páginas. Copiamos **padrões**, nunca texto, marca ou imagem de ninguém.

## 2ª versão: as referências escolhidas pelo Tiago (03/12)

Ordem de preferência dele: Webstacks, ProductLed, SaaSFrame, Ceros (uirip ficou de fora: "cara de IA"). Desta vez as páginas foram abertas e capturadas com Playwright (hosts liberados no ambiente da sessão); capturas em `docs/testes/LST-83/referencias/`.

| Referência | O que tem | Onde entrou no Lastro |
|---|---|---|
| Webstacks | fundo quase preto em toda a página, títulos grandes de peso regular em dois tons (branco e cinza), rótulos mono em caixa alta, grade de células com linha de 1 px, FAQ estreito e centralizado | página toda escura; títulos em Bricolage 600 com a segunda parte em cinza; "Vem junto em todo número" e sistemas em células; FAQ centralizado |
| ProductLed | abertura centralizada com o ponto final em amarelo, ilustração larga com balões; três cartões de dor com ×; quatro etapas numeradas com mini esquema; um "documento" mostrado por dentro; cartões "2x" com barras; três jeitos de trabalhar com um destaque; cartão final com brilho suave; rodapé com colunas e a marca grande | ponto final em ouro; tela real com balões de prova; [01] o problema; [02] como funciona com esquemas; [05] auditoria como documento e três cartões de número com barras; [09] três jeitos de começar; cartão de contato; rodapé com a marca grande |
| SaaSFrame | selo de status no topo da abertura; abas em controle segmentado | "demonstração no ar · sem cadastro"; abas dos módulos |
| Ceros | botões em pílula, faixa de nomes, título em dois tons | botões em pílula; faixa "conectores já mapeados" (só sistemas, nada de logo de cliente) |

## O que as referências mostram (1ª versão, por buscas)

| Padrão | Onde aparece | Como entra no Lastro |
|---|---|---|
| O produto é a imagem principal: tela real, título curto, fundo escuro | Linear (teardowns do uirip e do SaaSFrame); Metabase abre com captura do produto | Abertura com a tela Início real e cartões de prova sobrepostos, no desenho do símbolo Cotejo (duas camadas e a interseção em ouro) |
| Texto e tela alternando, um parágrafo curto por recurso | Linear | Mantido nas seções de pergunta e resposta |
| Tour do produto por abas ou rolagem fixa: a tela troca enquanto o texto explica | componentes "sticky feature tabs" e "scroll sync" (Framer); modelos B2B da Ceros com abas | Seção de módulos com abas acessíveis (setas do teclado), uma captura real por módulo |
| Grade bento: muitos recursos sem leitura linear, cartões de tamanhos diferentes | Tailgrids, Lapa Ninja, Shadcn Landing 18, Gumroad | Grade "o que vem junto": auditoria, revisor, só leitura, rastro, BI, e-mail, modelos do setor |
| Demonstração sem cadastro na própria página | Linear (citado pelo Department of Product) | Mantida: "teste com a sua planilha" |
| Página intencional, pouca carga cognitiva: dizer uma coisa, provar na hora, próximo passo óbvio | guias da Vezadigital e da Webstacks | Um CTA principal por tela; cada afirmação com número ou captura da demonstração |
| BI vende com visual de dado em alto contraste e "dashboard executivo" | lista de BI do SaaSFrame (Narrative BI, Baremetrics) | Números grandes em mono e ouro nos cartões de prova |

## O que não copiamos

- Brilho, gradientes e partículas (tendência de 2026 em muitos modelos): a marca do Lastro é sóbria, com um único acento (ouro).
- Logos de clientes e depoimentos: ainda não temos; nada inventado.
- Preço público: depende de decisão do Tiago.

## Fontes

- [15 Best Business Intelligence SaaS Landing Page Examples in 2026 (SaaSFrame)](https://www.saasframe.io/landing-page-examples/business-intelligence)
- [Linear landing page teardown (uirip)](https://uirip.pages.dev/blog/teardowns/linear)
- [Linear features hero section (SaaSFrame)](https://www.saasframe.io/sections/linear-features-hero-section)
- [Deep homepage UX explored (Department of Product)](https://departmentofproduct.substack.com/p/deep-homepage-ux-explored)
- [Metabase home](https://www.metabase.com/home)
- [Best SaaS Homepage Design Examples 2026 (Vezadigital)](https://vezadigital.com/post/best-saas-homepage-design-examples)
- [10 Best SaaS Homepage Examples (Webstacks)](https://www.webstacks.com/blog/saas-home-page)
- [Sticky Feature Tabs (Framer)](https://www.framer.com/marketplace/components/sticky-feature-tabs/)
- [Saas ScrollSync Show (Framer)](https://www.framer.com/marketplace/components/saas-scrollsync-show/)
- [B2B SaaS landing page template (Ceros)](https://www.ceros.com/templates/b2b-saas-landing-page/)
- [Bento Grids (Tailgrids)](https://tailgrids.com/blocks/bento-grids)
- [Bento grid landing pages (Lapa Ninja)](https://www.lapa.ninja/category/bento-grid/page/2)
- [Best bento grid examples (Wannathis)](https://wannathis.one/blog/best-bento-grid-examples)
- [Landing Page 18 (Shadcnblocks)](https://www.shadcnblocks.com/page/landing-page18)
- [How to Create a SaaS Product Tour That Converts (ProductLed)](https://productled.com/blog/how-to-create-a-saas-product-tour)
- [25 exemplos de landing pages SaaS (Landingi, PT-BR)](https://landingi.com/pt-br/blog/landing-pages-saas/)
