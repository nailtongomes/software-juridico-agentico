# Painel: a página inicial de cada pessoa
> "abre meu painel", "tira a agenda", "põe os prazos primeiro", "deixa no painel as propostas sem retorno", "cancela o link"

**Abrir**: `link_da_tela` caixa. Vale 24 horas e é só da pessoa. Já vem pronto para o papel dela: não proponha ajustes a quem não pediu.
**Contar aqui na conversa**: `painel`, sem nada.
**Cancelar** (perdeu o celular, mandou a alguém): `link_da_tela` cancelar. Corta todos os links de tela dela na hora; ofereça um novo.

**Mudar**: `painel` com `mudar`. Faça direto o que a pessoa pediu e conte como ficou.
- "Tira a agenda": {"tirar": "agenda"}. "Põe de volta": {"por": "agenda"}.
- "Prazos primeiro": {"primeiro": "prazos"}. "Novidades no fim": {"ultimo": "novidades"}. Vários: uma lista, na ordem.
- "Agenda de 15 dias": {"ajustar": {"agenda": {"quando": 15}}}.
- "Volta ao padrão": {"padrao": true}. Apaga também o que estava fixado: diga antes.

Blocos: numeros, esperando, prazos, agenda, cobrindo, novidades, pedidos, tarefas; de sócio e controladoria, também parado, carga e semana. O que espera a pessoa, os prazos dela e os de quem ela cobre mudam de lugar, mas não saem.

**Deixar uma consulta fixa**: {"fixar": {"titulo": "Propostas sem retorno", "tipo": "lead", "situacao": "proposta_enviada", "parado_ha": 7}}. Sai pelo título, com "tirar".
- tipo: prazo, tarefa, pedido, compromisso, lead, caso, contrato ou publicacao.
- quem: "eu", "todos" ou o nome de alguém. "Da minha carteira" é "eu".
- quando: até quantos dias (0 é hoje; traz também os vencidos) ou "vencidos". Só prazo, tarefa, pedido e compromisso.
- situacao: uma, uma lista ou "todas". Sem ela, só o que está em aberto.
- parado_ha: dias sem ninguém mexer nem comentar. texto: uma palavra.

A lista se refaz a cada abertura e só mostra o que a pessoa pode ver. Se ela pede algo que não cabe nestes filtros, diga e siga a página `faltou`.
