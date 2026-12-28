# Painel e relatórios
> "o que fizemos para a Célia em novembro?", "quantos casos por área?", "me dá isso em planilha", "quem mexeu nisso?"

**Relatório**: `painel` com `relatorio`. Os números já vêm somados: não calcule de cabeça. Junto vem o link da página, que imprime e baixa a planilha.
- "O que fizemos para a Célia em novembro?": {"tipo": "andamento", "cliente": "Célia", "de": "2026-11"}. Também por caso ou por quem.
- "O que entrou e saiu ontem? Me cadastraram em alguma coisa?": {"tipo": "boletim"}. Por pessoa, com quem registrou; aceita `quem`, `de` e `ate`.
- "Quantos casos por área, cliente e responsável?": {"tipo": "carteira"}.
- "O que a equipe cumpriu, onde o trabalho para, quanto demora?": {"tipo": "equipe", "de": "2026-11"}. De um colega, só sócio e controladoria. É para dividir o trabalho e ajudar quem travou: não faça ranking.
- "Que cliente dá mais trabalho? O preço dele compensa?": {"tipo": "clientes", "de": "2026-11"}, de sócio e controladoria. No painel, honorário e valor por hora só o sócio vê; o contrato aparece também a quem está no caso. Saem de `horas`, que as pessoas informam, e de `mensal` no contrato: faltou, diga o que falta; não estime.
- "Qual o risco dos processos da Célia?": {"tipo": "risco", "cliente": "Célia"}. Página `reu`.
- de e ate: AAAA-MM-DD, ou AAAA-MM para o mês todo. Sem eles, o mês corrente.
- "Todo dia 5, o relatório do cliente X": rotina, na página `automatizar`.
- Vai para o cliente ou para justificar honorários: mostre à pessoa antes. Só entra o que foi registrado; pergunte se faltou algo.

**Histórico, quem fez o quê**: {"tipo": "historico", "de": "2026-11-01"}. Aceita `caso`, `id` de uma nota, `quem` e `limite`.

**Abrir**: `link_da_tela` caixa. Vale 24 horas e é só da pessoa. A aba Hoje é a lista do dia, igual à de `onde_estamos`; a aba Mais traz os números, o que parou, a carga da equipe e os ajustes.
**Contar aqui na conversa**: `painel`, sem nada.
**Cancelar** (perdeu o celular, mandou a alguém): `link_da_tela` cancelar. Corta todos os links de tela dela na hora; ofereça um novo. As IAs, só na tela Equipe: o sócio usa “Trocar a minha chave” no próprio nome e “Tirar acesso” no dos outros.

**A lista do dia é igual para todos**: não muda de ordem e nada sai dela. Quem quer outra lista à mão deixa uma fixa, embaixo.

**Lista fixa**: `painel` com `mudar` {"fixar": {"titulo": "Propostas sem retorno", "tipo": "lead", "situacao": "proposta_enviada", "parado_ha": 7}}. Mudar: {"ajustar": {"Propostas sem retorno": {"parado_ha": 15}}}. Tirar: {"tirar": "Propostas sem retorno"}. Todas: {"padrao": true}.
- tipo: prazo, tarefa, pedido, compromisso, lead, caso, contrato ou publicacao.
- quem: "eu", "todos" ou o nome de alguém. "Da minha carteira" é "eu".
- cliente: o nome dele.
- quando: até quantos dias (0 é hoje; traz também os vencidos) ou "vencidos". Só prazo, tarefa, pedido e compromisso.
- situacao: uma, uma lista ou "todas". Sem ela, só o que está em aberto.
- parado_ha: dias sem ninguém mexer nem comentar. texto: uma palavra.

A lista se refaz a cada abertura e só mostra o que a pessoa pode ver. Se ela pede algo que não cabe nestes filtros, diga e siga a página `faltou`.
