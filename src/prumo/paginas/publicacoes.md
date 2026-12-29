# Publicações e prazos
> "cuida das publicações de hoje", "chegou esta publicação", "quando vence?"

**A esteira.** Toda publicação chega classificada em três montes. Você lê, cadastra, valida e desfaz. Encher a agenda se conserta; esquecer publicação, não.

**Cuidar das publicações do dia**
1. `triar` sem nada: os montes, com as datas, e a conta do dia. Leia cada uma: de quem é o cliente, o que o juiz decidiu e o que pede de nós.
2. **É com você** e **Dúvida:** `triar` com `id` [vários, até 20] e destino prazo. Entram já na agenda; a dúvida, pela data mais próxima, com o que há a confirmar; audiência, perícia e julgamento, no dia e na hora deles; processo fora da carteira é cadastrado junto. `simular`=true mostra antes, sem gravar.
3. Resolva cada dúvida com `ler`. Outra data: `conferir` certo=false, com o motivo, e `triar` com `campos` {escolha: nº da data} ou {dias, corridos, em_dobro}. Não corre prazo para nós: o mesmo, e outro destino.
4. **Só ciência:** nada corre mesmo? `triar` com `id` [vários] e destino ciencia.
5. Data conferida com o texto e a conta: `conferir` com `id` [vários]. Sem certeza, não valide.
6. Cliente a identificar? Pergunte: uma resposta acerta todos os processos do nome.
7. Conte: prazos, tarefas e audiências que entraram, do que vence primeiro ao último, e o que só a pessoa pode decidir. A conta do dia não fecha: diga já, e alguém confere no site do DJEN.
**Errou?** `decidir` desfazer com `id` [vários]: a publicação volta a esperar destino, e sai o que nasceu dela.

**Que destino dar**
- Sentença ou acórdão: entra “Ver se cabe recurso”, com as datas de embargos e do recurso. Leia e diga qual cabe.
- Manda fazer algo com data: prazo. Sem data do juízo: tarefa. Audiência ou perícia: compromisso. Pode ter mais de um: um prazo e uma audiência.
- Só andamento: ciencia, com o motivo.
- "Parece repetida": mostre as duas; `triar` com juntar ou separar.

**Mais de uma IA.** A que trabalha sozinha dá opinião em `triar`: destino, `dias` e o motivo. Discordou da regra ou de outra, vai para “Dúvida”.

**Recurso:** pergunte se tem preparo e guarde em `preparo`. "exigido" abre as tarefas da guia, contadas do fatal; "dispensado" é gratuidade ou Fazenda Pública. No juizado, o preparo pode ser feito até 48 horas depois de recorrer (Lei 9.099, art. 42, § 1º); na Justiça do Trabalho, custas e depósito vencem com o recurso.

**A data fatal mudou:** `atualizar` com a data nova, `causa_da_data` e `motivo_da_data`. "Não deu tempo" não é causa: a data é do processo. Para se organizar, mude só a `data_interna`. Quem controla o caso é avisado.

**Feriado, suspensão, portaria do tribunal:** `registrar` tipo feriado. Uma lista: `importar`, com nome, data, até e tribunal. A resposta diz que prazos podem mudar.

**Publicação que a pessoa colou:** `registrar` tipo publicacao com o teor inteiro, sem resumir, e siga do passo 2.

**Tem publicação nova?** `diario` com ler="agora" (sócio ou controladoria). O CNJ recusou: `diario` com ler="pelo_computador", com licença da pessoa, e resolva antes de seguir.
**Falhou algum dia? Dá para ler de novo?** Sim: `diario` com `desde`. A que já está não entra outra vez, e aparece em "Repetidas", com o motivo. `diario` sem nada mostra a conta de cada dia.

**Acompanhar um nome no diário:** `diario` com `vigiar`. **O que fizemos da outra vez:** `buscar` com `parecida_com`.

Caso, responsável e prazo vêm do processo; o que o texto não traz, pergunte.

Só com a palavra da pessoa: encerrar prazo e protocolar.
