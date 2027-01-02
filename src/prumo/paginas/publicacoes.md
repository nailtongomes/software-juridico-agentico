# Publicações e prazos
> "cuida das publicações de hoje", "chegou esta publicação", "quando vence?"

**Plantão.** Use `triar` e `ler`. Envie versao (v da fila) ou versoes por id no lote. Simule com simular=true. Se mudou ou a conexão caiu, releia o destino e os vínculos antes de repetir. Sem regra ou em conflito, pergunte ao plantão. campos.responsavel vale só uma vez. A IA autônoma só sugere.

**Cuidar das publicações do dia**
1. `triar` sem nada: os montes, com as datas, e a conta do dia. Leia cada uma: de quem é o cliente, o que o juiz decidiu e o que pede de nós.
2. **É com você** e **Dúvida:** `triar` com `id` [vários, até 20] e destino prazo. Entram já na agenda; a dúvida, pela data mais próxima, com o que há a confirmar; audiência, perícia e julgamento, no dia e na hora deles; processo fora da carteira é cadastrado junto. `simular`=true mostra antes, sem gravar.
3. Resolva cada dúvida com `ler`. Outra data: `conferir` certo=false, com o motivo, e `triar` com `campos` {escolha: nº da data} ou {dias, corridos, em_dobro}. Não corre prazo para nós: o mesmo, e outro destino.
4. **Só ciência:** nada corre mesmo? `triar` com `id` [vários] e destino ciencia.
5. Data conferida com o texto e a conta: `conferir` com `id` [vários]. Sem certeza, não valide.
6. Cliente a identificar? Pergunte: uma resposta acerta todos os processos do nome.
   De que advogado é? `passar` com `item` igual aos nomes dos clientes, separados por vírgula, e `para`.
7. Conte: prazos e audiências que entraram, do primeiro a vencer ao último, e o que só a pessoa pode decidir. A conta do dia não fecha: diga já, e alguém confere no site do DJEN.
**Errou?** `decidir` desfazer com `id` [vários]: a publicação volta a esperar destino, e sai o que nasceu dela.

**Que destino dar**
- Sentença ou acórdão: entra “Ver se cabe recurso”, com as datas de embargos e do recurso. Leia e diga qual cabe.
- Manda fazer algo com data: prazo. Sem data do juízo: interno. Audiência ou perícia: compromisso. Pode ter mais de um: um prazo e uma audiência.
- Só andamento: ciencia, com o motivo.
- "Parece repetida": mostre as duas; `triar` com juntar ou separar.

**Mais de uma IA.** A que trabalha sozinha dá opinião em `triar`: destino, `dias` e o motivo. Discordou da regra ou de outra, vai para “Dúvida”.

**Recurso:** pergunte se tem preparo e guarde em `preparo`. "exigido" abre os prazos internos da guia, contados do fatal; "dispensado" é gratuidade ou Fazenda Pública. No juizado, até 48 horas depois de recorrer (Lei 9.099, art. 42, § 1º); na Justiça do Trabalho, custas e depósito vencem com o recurso.

**A data fatal mudou:** `atualizar` com a data nova, `causa_da_data` e `motivo_da_data`. "Não deu tempo" não é causa. Para se organizar, `data_interna` (deixar pronto até).

**Feriado, suspensão, portaria do tribunal:** `registrar` tipo feriado. Uma lista: `importar`, com nome, data, até e tribunal. A resposta diz que prazos podem mudar.

**Publicação que a pessoa colou:** `registrar` tipo publicacao com o teor inteiro, sem resumir, e siga do passo 2.

**Tem publicação nova?** `diario` com ler="agora". O CNJ recusou: `diario` com ler="pelo_computador", com licença da pessoa, e resolva antes de seguir.
**Falha na leitura?** Use `diario` com `desde` e confira a conta de cada dia com `diario` sem argumentos.

**Acompanhar um nome no diário:** `diario` com `vigiar`. **O que fizemos da outra vez:** `buscar` com `parecida_com`.

Só com a palavra da pessoa: encerrar prazo e protocolar.
