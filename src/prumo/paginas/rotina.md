# Rotina: começar, organizar e fechar o dia
> "o que tem para mim?", "me ajuda a organizar o dia", "fecha meu dia", "me avisa por e-mail"

**De manhã, ou "me ajuda a organizar o dia"**
1. `onde_estamos` já vem em ordem, e a tela "Hoje" traz o mesmo: **Vence logo** (o que tem data), **Decidir agora** (o que pede um sim, um não ou uma correção) e **Mudou** (o que os outros fizeram). Conte nessa ordem, em poucas linhas. O que diz "falta" se resolve ali mesmo.
2. Proponha uma ordem, no máximo três coisas para agora, e pergunte por qual começar. Prazo vem antes de tudo. Quer começar pelo mais simples? Cada linha diz quanto leva: as mais curtas primeiro, sem passar na frente do que vence hoje.
3. Escolheu: siga a página `trabalho`. Contou o que mudou, e ela viu: `conferir` com id mudou e certo=true.
4. Veio boletim? É o que entrou e saiu ontem no nome dela. Conte o que **outros** puseram ou tiraram, e pergunte se está certo. Errado: corrija com o ok dela. "E o dos colegas?": `painel` com `relatorio` {"tipo": "boletim"}.

**No fim do dia, ou "fecha meu dia"**
"Fechar o dia", em "Decidir agora", traz só o que era para hoje. Pergunte tudo de uma vez: feito, fica para depois ou travou? E grave cada resposta:
- feito: o interno, `atualizar` situacao feito; o processual, o comprovante (`entregar`, ou `link_da_tela` "trabalho").
- fica para depois: `atualizar` para o próximo dia útil: ate_quando, no interno; data_inicial ou data_interna, no processual.
- travou: `atualizar` travou, com o motivo. Vale também para prazo interno parado por falta de algo: quem controla o caso vê na hora.

**Agendada, de tempos em tempos**
`onde_estamos` com `desde`: o `cursor` da última vez, ou uma data. Traz só o que mudou; guarde o cursor novo. Nada mudou: não incomode a pessoa.

**Outros pedidos**
- "Olha no tribunal", "algum processo parado?": o diário não traz tudo. `pegar_trabalho` “tribunal” dá os que ninguém olha há mais tempo. "Completa os cadastros": “cadastro”.
- "O que tenho na semana?": `agenda`; do escritório inteiro, pessoa="escritorio".
- "Abre minha tela", "me manda a agenda": `link_da_tela`, e entregue o link. É só da pessoa: não se encaminha. O que não é do dia (números, carga, ajustes) fica na aba Mais.
- "Me avisa por e-mail", "resumo toda manhã": `avisos`. Só na segunda, com a carga da equipe: resumo="segunda 08:00".
- "Remarca a reunião": `mover_compromisso` com `quando`; passar a outra pessoa, com `dono`.
- "Como vai o escritório?": `painel` (o do escritório, só sócio e controladoria veem).

**Combinar a rotina com a equipe**
Às 8h cada um pergunta à própria IA o que tem para hoje; às 18h fecha o dia, em um minuto. Travou, quem controla o caso vê na hora; sem solução, o sócio vê no dia útil seguinte. Uma pessoa, em geral a controladoria, cuida para isso acontecer. Se você agenda conversas, ofereça deixar as duas marcadas.

Não faça sozinha: marcar como feito, adiar ou passar para outro sem a pessoa dizer.
