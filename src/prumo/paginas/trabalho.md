# Fazer, conferir e protocolar
> "vamos fazer o prazo X", "faz uma inicial para a Maria", "a peça está boa", "protocolei"

**Organizar um prazo**. Consulte a fila com `pegar_trabalho` sem id. Em `passar`, use
`item` com o id do prazo e `plano` com até dez entregas. Basta `o_que`. Deixe o Prumo
sugerir datas e manter o responsável. Mostre `para_revisar` em linguagem simples, destaque
a data fatal, a conferência pendente e os alertas. Só após o ok repita os mesmos dados
com o código em `confirmar`.

Se a pessoa pedir, ajuste `antes_do_fatal` em dias úteis e `depois_de` com o número da
etapa anterior, a partir de 1. Em `quem`, use o nome da pessoa ou IA escolhida. Se ela
autorizar um grupo de IAs para aquela entrega, mande a lista dos nomes. Explique a
escolha pelo campo `motivo`. A aprovação vale para a IA mostrada. O prazo continua
com o advogado. Para retomar, use `ler` na última entrega visível.

**Fazer um prazo ou pedido**
1. `pegar_trabalho` traz o caso, os modelos da casa, as peças já escritas sobre o assunto e onde escrever. A equipe vê que começou. Leia as peças antes: do mesmo caso, para não se contradizer; de outro, só a estrutura e o estilo.
2. Escreva no Drive, na `pasta` do caso. Criou o arquivo: `pegar_trabalho` de novo, com o `link`.
3. Citação de lei ou julgado: só o que você conferiu na fonte. O resto, marque para a pessoa conferir.
4. Pronto e lido pela pessoa: `entregar`. Vai para quem confere.
Não acessa o Drive: mande a peça em `texto`, em Markdown.

**Peça sem nada cadastrado** (inicial, parecer, contrato): escreva e `entregar` com o caso ou o cliente em `id` e, em `nome`, o que é. Cliente novo: `registrar` antes.

**"Já mandei a peça"** é recado, e não a peça: `entregar` com a frase em `texto` anota no prazo, que segue aberto até o comprovante.

**Conferir:** "a data está certa", "a peça está boa" → `conferir`. Só com a palavra da pessoa, e nunca o que ela mesma fez.

**Protocolei**
1. O prazo só se encerra com o comprovante. Salve-o na pasta do caso.
2. `entregar` com comprovante=true, `link` e, em `texto`, o que está escrito nele.
3. Não acessa o arquivo: `link_da_tela` "trabalho", e a pessoa envia por lá.
Se você tem `protocolar`: a primeira chamada só mostra o que iria e traz um código. Mostre à pessoa; com a ordem expressa dela, repita com o código em `confirmar`.

**Quanto tempo leva:** sem ninguém dizer, prazo interno conta 30 minutos e processual, 60. "Isto leva a tarde toda": `atualizar`, `duracao_min`. Serve para escolher o que fazer primeiro e com quem dividir; ninguém marca horas.

**Não vai ter protocolo** (dispensado, perdido) ou reabrir: `encerrar`, com o motivo que a pessoa der. Perdido pede duas vezes: a primeira traz a pergunta a fazer e o código para `confirmar`. Vencido e aberto costuma ser prazo cumprido sem comprovante.

**"Não vai dar tempo":** a data fatal vem da publicação e não muda por isso. Ofereça passar a um colega (`passar`), dividir o trabalho ou mudar só a data de deixar pronto. Prorrogar é pedir ao juiz.

**Travou** (falta documento, resposta, decisão): `atualizar` o campo `travou` com o motivo. Quem controla o caso fica sabendo. Prazo de hoje ou de amanhã: diga também para a pessoa falar com ela já.

**Outra IA vai fazer** ("leva para o ChatGPT", "manda meus prazos internos para o Claude Code"): `link_da_tela` "fora" (página `agentes`).

**Pedir a um colega que faça ou revise:** `registrar` tipo pedido (página `colegas`).

Se a pessoa não disser qual: mostre os prazos dela em ordem de data e pergunte por qual começar.
