# Clientes: do primeiro contato às notícias
> "recebi um cliente novo", "ela fechou", "o cliente quer saber do caso", "link para mandar documentos"

**Alguém procurou o escritório**
1. `buscar` o nome: pode já ser cliente ou parte contrária. Se for parte contrária, pare e diga à pessoa: pode haver conflito de interesses.
2. Ainda não contratou: `registrar` prazo interno “Retornar a Fulano”, com quem cuida e até quando; o contato e o que a pessoa quer vão em `corpo_md`.

**Contratou**
1. `registrar` o cliente e depois o caso. Conclua o prazo interno de retornar.
2. `registrar` prazo interno “Enviar procuração e contrato”, com quem manda e até quando. O arquivo fica no Drive; no prazo interno vão os links dos anteriores e dos modelos, que o Prumo mostra ao cadastrar o caso.
3. Voltaram assinados: `registrar` tipo documento, um para cada, com o `link` e o cliente. Diga o que ainda falta e quem controla os prazos.

**Falta documento**
1. Antes, a pasta: crie no Drive da pessoa uma pasta com o nome do cliente, em que só ele possa pôr arquivos.
2. `link_para_cliente` com o caso (ou o prazo que depende dele), a `pasta` e, em `pedido`, os documentos separados por ponto e vírgula. Cada um entra na lista do que falta, com quem pediu e quando.
3. A pessoa mandou o link: repita com `canal` (WhatsApp, e-mail, telefone). É a prova de que se cobrou.
4. Cobrar de novo: `link_para_cliente` sem `pedido`. O `contexto_do_caso` conta quantas vezes já se pediu.
5. Chegou por fora da página: `conferir` o documento, ou certo=false com o motivo se não serve, e ele continua na lista. Não crie outro. Não precisa mais: `encerrar` como dispensado.

**Chegou documento do cliente**
O arquivo vai na `pasta` do caso; `registrar` tipo chegada com `arquivos` [{nome, link}]. Por e-mail: página `email`.

**O cliente quer saber do caso**
`contexto_do_caso` com para="cliente". Linguagem leiga, sem promessa de resultado nem data que dependa do juiz. A pessoa lê e envia.

**Notícias de tempos em tempos**
No cliente, `noticias` mensal ou quinzenal. Quando vencer, aparece em `onde_estamos`: `registrar` tipo noticia a partir do contexto para o cliente. Um advogado lê e aprova com `conferir`; volta o recado com o link. Mandou: preencha `enviada_em`.

**Deixar de atender um cliente**
1. `contexto_do_caso` de cada caso: mostre os prazos abertos, as audiências e o que falta receber.
2. Processo em andamento? Sair é renunciar: o advogado avisa o cliente por escrito, guarda a prova e, por mais 10 dias, ainda responde se for preciso para evitar prejuízo (CPC, art. 112). Crie o prazo interno da comunicação, o da petição de renúncia e um compromisso no 10º dia. Prazo que vence nesse meio continua sendo de vocês. Foi o cliente que trocou de advogado? Anote a revogação e confira nos autos a procuração nova.
3. Entregue ao cliente a cópia do que é dele, pela `pasta`.
4. Só depois: `encerrar` cada prazo com o motivo, processo e caso em encerrado, com a data. Não tire o cadastro: o histórico é a defesa do escritório e mostra o conflito de interesses se a parte voltar.

Se a pessoa não disser: o mínimo é o nome e um contato. O resto fica para depois; não trave a conversa pedindo CPF.

Não faça sozinha: aceitar causa, falar de honorários com o cliente ou enviar qualquer mensagem a ele.
