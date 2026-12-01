# Diagnóstico do portal (01/12/2026)

Capturas em 375 e 1440 px: `docs/ux/capturas/portal-antes/`. Empresa de QA local, uma demanda aprovada.

## O que o dono da empresa vê hoje

| # | Problema | Onde | Por que importa |
|---|---|---|---|
| 1 | **Não existe tela inicial.** Depois do login cai direto num formulário "O que você quer saber?". | `2-inicio` | O dono não vê a empresa dele: nenhum número, alerta ou pendência. O app só "serve" quando há uma pergunta nova. |
| 2 | **A navegação esconde o que importa.** São três abas (demandas, conectores, conta), e o BI, as chaves e a planilha ficam dentro de "conta", junto com a troca de senha. | menu lateral | O que é uso diário (números, BI) se mistura com configuração. |
| 3 | **A página da demanda tem ~4.000 px e 9 blocos em sequência.** Dashboard, Pergunte, Resposta, Conversa, auditoria, camada 2, "como chegamos", rastro e 8 botões de mesmo peso. | `3-demanda` | Tudo tem a mesma importância. Arquivos técnicos (`pipeline.py`, SQL para Athena) aparecem no mesmo nível do painel. |
| 4 | **A marca quase não aparece.** As ações principais são pretas, o ouro (acento da marca) só está nos gráficos, não há ícones, e o envio de arquivo usa o botão nativo em inglês ("Choose File"). | todas | Parece ferramenta interna, não produto. |
| 5 | **Sem estados vazios nem primeiros passos.** Empresa nova vê um formulário vazio e uma caixa de arquivo. | `2-inicio` | Ninguém sabe o que fazer primeiro: conectar sistema? subir planilha? |
| 6 | **Jargão de analista:** "demanda", "grill", "camada 1", "gold", "eixo". | todas | Quem compra é o dono, não o analista. |
| 7 | **No celular** o cabeçalho espreme o nome e o menu vira um bloco acima do conteúdo. | `*-375` | O dono olha o número no celular. |

## O que funciona e fica

- A tela de login é limpa e o painel da demanda (cartões, gráfico, ranking, conferência) é bom.
- A prova (auditoria, rastro) é o diferencial: ela deve ficar **recolhida e acessível**, não sumir.
- Os tokens da marca (`lastro/web/marca.css`) e as fontes já estão no portal.
