# Clientes: do primeiro contato às notícias
> "recebi um cliente novo", "ela fechou", "o cliente quer saber do caso", "link para mandar documentos"

**Alguém procurou o escritório**
1. `buscar` o nome: pode já ser cliente ou parte contrária. Se for parte contrária, pare e diga à pessoa: pode haver conflito de interesses.
2. Ainda não fechou: `registrar` tipo lead (`nome`, `contato`, `canal`, `etapa`, `responsavel`).
3. Precisa de documento: `link_para_cliente` serve também para lead.

**Fechou**
1. `registrar` cliente com `lead_origem`; depois o caso, também com `lead_origem`. O histórico vem junto.
2. Contrato de honorários assinado: no Drive, e aqui `registrar` tipo contrato com `link` e `casos` ou `abrange`. Valor fixo por mês: também em `mensal`.
3. Diga o que falta: procuração, documentos, quem controla os prazos.

**Falta documento**
1. `link_para_cliente` com o caso (ou o prazo que depende dele) e, em `pedido`, os documentos separados por ponto e vírgula. Cada um entra na lista do que falta, com quem pediu e quando.
2. A pessoa mandou o link: repita com `canal` (WhatsApp, e-mail, telefone). É a prova de que se cobrou.
3. Cobrar de novo: `link_para_cliente` sem `pedido`. O `contexto_do_caso` conta quantas vezes já se pediu.
4. Chegou por fora da página: `conferir` o documento, ou certo=false com o motivo se não serve, e ele continua na lista. Não crie outro. Não precisa mais: `encerrar` como dispensado.

**Chegou documento do cliente**
O arquivo vai na `pasta` do caso; `registrar` tipo chegada com `arquivos` [{nome, link}]. Por e-mail: página `email`.

**O cliente quer saber do caso**
`contexto_do_caso` com para="cliente". Linguagem leiga, sem promessa de resultado nem data que dependa do juiz. A pessoa lê e envia.

**Notícias de tempos em tempos**
No cliente, `noticias` mensal ou quinzenal. Quando vencer, aparece em `onde_estamos`: `registrar` tipo noticia a partir do contexto para o cliente. Um advogado lê e aprova com `conferir`; volta o recado com o link. Mandou: preencha `enviada_em`.

Se a pessoa não disser: o mínimo é o nome e um contato. O resto fica para depois; não trave a conversa pedindo CPF.

Não faça sozinha: aceitar causa, falar de honorários com o cliente ou enviar qualquer mensagem a ele.
