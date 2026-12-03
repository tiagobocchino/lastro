# LST-73 · decisões (Tiago, 03/12)

1. **Até onde ir em produção:** leitura + fluxo leve. Todas as telas em 375 e 1440 px com axe; poucos dados criados, marcados "QA LST-73", numa empresa de teste. Nada é apagado: o que for criado fica listado no relatório para o Tiago decidir.
2. **Login em produção:** usuário de QA novo e temporário numa empresa de teste, criado pelo Supabase com o aval do Tiago na hora; senha só no ambiente da sessão; trancado no fim, como no LST-57.
3. **Volume:** carga pesada e bases grandes só no ambiente local; em produção só tempos de resposta com poucas requisições, sem derrubar o Render grátis nem acionar o anti-abuso.
4. **Manual de testes:** ainda não existe (seria saída do LST-72). O roteiro de cobertura sai do mapa de funcionalidades levantado do código neste card.
