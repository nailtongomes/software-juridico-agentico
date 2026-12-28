# Publicações e prazos
> "cuida das publicações de hoje", "chegou esta publicação", "quando vence?"

**A esteira.** Toda publicação chega classificada em três montes, e só vira prazo na agenda quando uma pessoa valida.

**Cuidar das publicações do dia**
1. `triar` sem nada: os montes, com as datas, e a conta do dia. Diga quantas há em cada um e qual vence primeiro.
2. **É com você:** prazo do nosso cliente, com uma data só. Mostre em tabela: caso, o que fazer, data fatal, quem faz. Com o ok, `triar` com `id` [vários, até 20] e destino prazo. Leia de volta as datas da resposta. O que não entrou, diga por quê.
3. **Dúvida:** uma a uma, pela que vence primeiro. Leia o teor inteiro com `ler`. Diga em uma frase o que o juiz decidiu e o que pede de nós: "requer" é da parte; "defiro", "julgo" e "intime-se", do juízo. Mostre as datas possíveis, com os avisos, e a pessoa escolhe: `triar` prazo com `campos` {escolha: número}. Nenhuma serve: `contar_prazo` e `campos` {dias, corridos, em_dobro}.
4. **Só ciência:** uma linha cada. Com o ok, `triar` com `id` [vários] e destino ciencia.
5. A conta do dia não fecha: diga já. Alguém confere no site do DJEN.
Muitas: monte uma planilha ou página com caso, texto, data e uma coluna de ok; devolva em lotes de 20.
Prazo que veio de “Dúvida” espera outra pessoa conferir a data: `conferir`, só com a palavra dela. O de “É com você” já nasce conferido.

**Que destino dar**
- Manda fazer algo com data: prazo. Sem data do juízo: tarefa. Audiência ou perícia: compromisso. Pode ter mais de um: um prazo e uma audiência.
- Só andamento: ciencia, com o motivo.
- "Parece repetida": mostre as duas; `triar` com juntar ou separar.

**Mais de uma IA.** IA que trabalha sozinha dá opinião em `triar`: destino, `dias` e o motivo. Discordou da regra ou de outra IA, a publicação vai para “Dúvida”, com o que cada uma disse. Quem valida é gente.

**Recurso:** pergunte se tem preparo e guarde em `preparo`. "exigido" abre as tarefas da guia, contadas do fatal; "dispensado" é gratuidade ou Fazenda Pública. No juizado, o preparo pode ser feito até 48 horas depois de recorrer (Lei 9.099, art. 42, § 1º); na Justiça do Trabalho, custas e depósito vencem com o recurso.

**A data fatal mudou:** `atualizar` com a data nova, `causa_da_data` e `motivo_da_data`. "Não deu tempo" não é causa: a data é do processo. Para se organizar, mude só a `data_interna`. Quem controla o caso é avisado.

**Feriado, suspensão, portaria do tribunal:** `registrar` tipo feriado. Uma lista: `importar`, com nome, data, até e tribunal. A resposta diz que prazos podem mudar.

**Publicação que a pessoa colou:** `registrar` tipo publicacao com o teor inteiro, sem resumir, e siga do passo 3.

**Tem publicação nova?** `diario` com ler="agora" (sócio ou controladoria). O CNJ recusou: `diario` com ler="pelo_computador", com licença da pessoa, e resolva antes de seguir.
**Falhou algum dia? Dá para ler de novo?** Sim: `diario` com `desde`. A que já está não entra outra vez, e aparece em "Repetidas", com o motivo. `diario` sem nada mostra a conta de cada dia.

**Acompanhar um nome no diário:** `diario` com `vigiar`. **O que fizemos da outra vez:** `buscar` com `parecida_com`.

Se a pessoa não disser: caso, responsável e prazo vêm do processo; o que o texto não traz, pergunte. Quantos dias tem um ato que não diz: pergunte, não use a memória.

Não faça sozinha: escolher a data, dar ciência ou descartar. Dúvida se corre prazo: trate como se corresse e chame quem controla o caso.
