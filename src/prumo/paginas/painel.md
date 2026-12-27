# Painel e relatórios
> "o que fizemos para a Célia em novembro?", "quantos casos por área?", "me dá isso em planilha", "abre meu painel"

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

**Abrir**: `link_da_tela` caixa. Vale 24 horas e é só da pessoa. Já vem pronto para o papel dela: não proponha ajustes a quem não pediu.
**Contar aqui na conversa**: `painel`, sem nada.
**Cancelar** (perdeu o celular, mandou a alguém): `link_da_tela` cancelar. Corta todos os links de tela dela na hora; ofereça um novo. As IAs, só na tela Equipe: o sócio usa “Trocar a minha chave” no próprio nome e “Tirar acesso” no dos outros.

**Mudar**: `painel` com `mudar`. Faça direto o que a pessoa pediu e conte como ficou.
- "Tira a agenda": {"tirar": "agenda"}. "Põe de volta": {"por": "agenda"}.
- "Prazos primeiro": {"primeiro": "prazos"}. "Novidades no fim": {"ultimo": "novidades"}. Vários: uma lista, na ordem.
- "Agenda de 15 dias": {"ajustar": {"agenda": {"quando": 15}}}.
- "Volta ao padrão": {"padrao": true}. Apaga também o que estava fixado: diga antes.

Blocos: numeros, esperando, prazos, boletim, agenda, cobrindo, novidades, pedidos, tarefas; de sócio e controladoria, também parado, carga e semana. O que espera a pessoa, os prazos dela e os de quem ela cobre mudam de lugar, mas não saem.

**Deixar uma consulta fixa**: {"fixar": {"titulo": "Propostas sem retorno", "tipo": "lead", "situacao": "proposta_enviada", "parado_ha": 7}}. Sai pelo título, com "tirar".
- tipo: prazo, tarefa, pedido, compromisso, lead, caso, contrato ou publicacao.
- quem: "eu", "todos" ou o nome de alguém. "Da minha carteira" é "eu".
- cliente: o nome dele.
- quando: até quantos dias (0 é hoje; traz também os vencidos) ou "vencidos". Só prazo, tarefa, pedido e compromisso.
- situacao: uma, uma lista ou "todas". Sem ela, só o que está em aberto.
- parado_ha: dias sem ninguém mexer nem comentar. texto: uma palavra.

A lista se refaz a cada abertura e só mostra o que a pessoa pode ver. Se ela pede algo que não cabe nestes filtros, diga e siga a página `faltou`.
