# Regras de negócio

Regras numeradas (R-xx), tiradas da experiência do especialista. Cada regra vira uma
validação no servidor ou um teste. A IA não precisa lembrar delas: o servidor recusa o que
as viola e explica o motivo em português.

Origem: respostas de 21/12/2026 às perguntas da proposta (seção 14 da v3).

## Prazos

**R-01 · Ciclo do prazo.** Todo prazo passa por estas situações:

```text
cadastrado ─> conferido ─> em_elaboracao ─> minuta_em_revisao ─> cumprido
     │            │               │                  │
     └────────────┴───────────────┴──────────────────┴─> dispensado | perdido (com justificativa)
```

**R-02 · Duas datas.** Todo prazo tem **data fatal** e **data interna**. A data interna é
preenchida pelo sistema quando não é informada: 2 dias úteis antes da fatal, sem cair no passado, em dia sem expediente nem no
recesso. Perto da volta do recesso pode não haver dois: fica o primeiro dia útil, ou a própria fatal. Pode ser ajustada, mas nunca fica depois da fatal. Feriados entram com a contagem (R-07).

**R-03 · Dupla conferência.** Um prazo só passa de `cadastrado` para `conferido` quando uma
**segunda pessoa**, diferente de quem cadastrou, confere a data fatal. Valem a controladoria,
o advogado responsável ou um sócio. Isso vale também quando quem cadastrou foi a IA de alguém, menos no prazo que veio de publicação: ver R-461.
Se a data fatal mudar depois, o prazo volta a `cadastrado`, e quem mudou não pode conferir. Quem vê
erro na data escreve qual é, e quem cadastrou é avisado.

**R-04 · Revisão da minuta.** Quem fez não confere. O sistema escolhe quem confere: em prazo, o
responsável pelo prazo ou pelo caso; em tarefa, quem pediu; em peça feita por IA, o responsável
pelo caso. Quem entrega pode indicar outra pessoa. Se o próprio responsável fez a peça e não indicou
ninguém, ela fica guardada sem revisão. Aprovar a minuta não encerra o prazo.

**R-05 · Fechamento com evidência.** A partir da 2.71.0, uma frase de uma pessoa autorizada,
registrada como cumprimento, basta como evidência interna. Também valem o link do recibo
ou o comprovante enviado por uma extensão na porta `executor_tribunal`. A mensagem registra
quem declarou e quando, sem atestar a aceitação pelo tribunal. A justificativa para `dispensado` e `perdido` é opcional. `perdido`
avisa os sócios na hora. Comprovante recusado reabre o prazo como estava. O sistema avisa se o
comprovante citar outro processo, se o protocolo for depois da data fatal ou se a data nunca foi
conferida; avisa, mas não impede.

**R-06 · Responsável obrigatório.** Prazo sem responsável não pode ser conferido. O sistema
nunca deixa um prazo "do escritório": sempre tem um nome.

**R-07 · O sistema conta e mostra a conta.** Quem cadastra informa os dias; o servidor calcula a
data e guarda a explicação na nota. Quem confere vê a conta e a publicação, não só o resultado.
- Exclui o dia do começo e inclui o do vencimento. Disponibilizada no diário, a publicação vale no
  dia útil seguinte, e a conta começa no próximo dia útil (CPC, art. 224).
- Dias úteis por padrão. Dias corridos, prazo em dobro e prazo que não para no recesso são opções.
- De 20/12 a 20/01 a contagem para (CPC, art. 220).
- **Na dúvida, a data sai antes, nunca depois.** Só pulam a contagem os feriados nacionais, a
  Sexta-feira Santa e os que o escritório registrou como `feriado` (para todos, por tribunal ou por
  comarca). Carnaval, Corpus Christi e outros sem registro contam como dia útil, com aviso.
- O sistema não sabe qual prazo a lei dá para cada ato, nem se o prazo é em dobro: isso é da pessoa.

## Publicações

**R-10 · Destino obrigatório.** Toda publicação sai de `nova` com um destino:

| Destino | Exige |
|---|---|
| `virou_prazo` | o prazo criado (vínculo) |
| `virou_tarefa_ou_compromisso` | a tarefa ou o compromisso criado (vínculo) |
| `ciencia_sem_providencia` | motivo |
| `descartada` | motivo: duplicada ou processo que não é do escritório |

Uma publicação pode gerar mais de um item. "Só ciência" ainda pode virar prazo; o que já virou
trabalho não se descarta. Avulso (WhatsApp, e-mail, papel) segue a mesma ideia: vai para um caso,
vira trabalho ou é descartado com motivo.

**R-11 · Nada fica sem leitura.** Publicação ainda `nova` aparece para o controlador do
caso, ou para a controladoria se não houver caso. De um dia para o outro, passa a aparecer também
para o responsável e para os sócios, com o atraso escrito. Sem controladoria no escritório, vai
direto para o responsável ou para os sócios.

**R-12 · Quem triou.** Toda triagem registra quem fez e por onde (tela, IA, integração).

## Casos e processos

**R-20 · Um caso, vários processos.** O cliente enxerga **casos**. Dentro de um caso, os
processos se ligam por pai e filho, com o tipo do desdobramento: recurso, cumprimento de
sentença, incidente, cautelar, execução ou administrativo.

**R-21 · Caso sempre tem responsável e controlador.** Os dois são obrigatórios. Se quem cadastra é advogado
ou sócio e não disse, o responsável é ele; o controlador é a única pessoa da controladoria ou, sem ela, o
responsável. O sistema diz como ficou, para a pessoa confirmar. Prazos novos
do caso vão para o responsável, salvo indicação em contrário.

## Agenda e controladoria

**R-30 · Agenda tem dono.** Cada compromisso e cada prazo pertence à agenda de um advogado.

**R-31 · A controladoria manda na agenda de prazos.** Prazos e compromissos cadastrados pela
controladoria entram direto na agenda do advogado, sem aceite e sem aviso ativo (nenhuma
notificação é disparada). Ficam registrados na auditoria, com "adicionado por", e aparecem de
forma passiva na caixa de entrada e no "Hoje" do advogado.

**R-32 · Secretaria adiciona compromissos.** Reuniões e atendimentos cadastrados pela
secretaria também entram direto e registram "adicionado por".

## Visibilidade

**R-40 · Cada um vê os casos em que está.** Advogado e secretaria veem os casos de que respondem,
que controlam ou em que foram incluídos, e os clientes deles. O sócio vê tudo. A controladoria vê
todos, menos os sigilosos, porque cuida dos prazos. O estagiário vê só os casos em que foi
incluído. Caso marcado como `sigiloso` fica com o responsável, as pessoas incluídas e os sócios.
Detalhes em R-190 a R-194. (Até o PR 17, todo advogado via todos os casos não sigilosos.)

**R-41 · A IA vê o que a pessoa vê.** As regras R-40 valem igualmente para a IA de cada
pessoa, inclusive nos resultados de busca e nas exportações.

## Quem procura o escritório

**R-50 · Quem procura o escritório vira tarefa.** “Retornar para Sérgio Tavares, (84) 98888-1111”, com dono e data. Fechou, a IA cadastra cliente e caso com o que está na tarefa. O funil saiu na 2.17.0 (D-289).

**R-51 · Funil mínimo.** *Saiu na 2.17.0:* ver R-50.

## Integrações (dia 1)

**R-60 · Google e Microsoft.** A agenda de cada advogado sai como feed `.ics`, compatível com
Google Calendar e Outlook. Anexos são referências a arquivos do Drive ou do OneDrive.

**R-61 · Convivência com outros softwares jurídicos.** Há importação da carteira (clientes,
casos, processos, prazos, tarefas e compromissos) por Excel ou CSV, com as regras R-114 a R-119. O Prumo
reconhece as colunas pelo nome, e a pessoa ou a IA dela corrige; não depende de formato de um
sistema específico. Exportação completa a qualquer momento é parte do piloto: o escritório nunca
fica preso.

## Extensões e evolução pela IA

Hoje existem campo próprio da casa, fluxos, consultas no painel e as portas para sistemas de fora. O porquê e as ideias
guardadas estão em [principios.md](principios.md). R-71, R-72, R-77 e R-79 eram do desenho original e **não valem hoje**: ninguém pediu
quadro nem versão de teste por pessoa. Os números ficam reservados.

**R-70 · Extensão é declarativa.** Campos, tipos, workflows, quadros, relatórios, automações,
rotinas e views são definições validadas por schema. Código não roda no servidor do Prumo: roda por
fora, com quem o escreveu, ou, no futuro, em sandbox (rotina de nível 3).

**R-73 · Núcleo protegido.** Nenhuma extensão remove ou afrouxa as regras R-03, R-05, R-06,
R-10, R-11, R-40 e R-41.

**R-74 · Sem escalada.** A extensão roda com as permissões de quem a ativou.

**R-75 · Freios.** Automações em cadeia têm no máximo 3 níveis e um limite de execuções por
hora. Ação em lote acima de 20 itens exige confirmação humana.

**R-76 · Rede controlada.** Rotinas só acessam hosts da lista permitida. Dados
externos são marcados como não confiáveis.

**R-78 · Andon.** Rotina que falha, SLA de estado vencido ou sinal manual bloqueia o caso no
painel do sócio até alguém tratar. Nada falha em silêncio.

## Carga, revisões, valores e portal

**R-80 · Sobrecarga é alerta, não bloqueio.** O sistema calcula a carga de cada pessoa por
semana (prazos fatais, datas internas, compromissos, WIP). Quem cadastra ou redistribui algo
que leva alguém acima do limite do escritório, ou empilha datas internas irreais (por
exemplo, várias peças para o mesmo dia), recebe um alerta com os números. A ação não é
impedida. O sócio vê os alertas no painel.

**R-81 · Portal só mostra o que foi liberado.** Por padrão, nada do caso aparece ao cliente.
Atualizações para o portal são rascunhadas (pela IA ou pela pessoa) e só aparecem depois da
aprovação de um advogado (R-171). Casos sigilosos nunca aparecem (R-172).

**R-82 · Documento do cliente gera conferência.** O que o cliente avisa que mandou vira um
`documento` em "recebido", com o link de onde está, e uma tarefa de conferência para o
responsável do caso. O documento sai de "recebido" como "conferido" ou "recusado" (com motivo,
que o cliente vê).

**R-83 · Valores são sugeridos, não lançados.** *Saiu na 2.17.0:* dinheiro é de outro sistema; a cobrança que alguém precisa fazer é tarefa com data (D-289).

**R-84 · Citação em diário vira publicação.** Toda ocorrência de termo monitorado encontrada
por rotina vira `publicacao` com trecho e link e segue R-10 e R-11. Homônimo é descartado
com motivo, e o termo guarda a exceção.

**R-85 · Todo processo ativo tem revisão.** Processo ativo sem `proxima_revisao` não pode
ser salvo como ativo. Revisão vencida aparece em "Hoje" do responsável e conta como
pendência no painel do sócio.

**R-86 · Com quem está.** Todo processo ativo indica com quem está a vez: juízo, parte
contrária, escritório, cliente ou terceiro. "Escritório" sem tarefa ou prazo aberto gera alerta.

## Conexão entre advogados

**R-87 · Pedido tem resposta.** Um pedido entre colegas tem o quê, para quem, até quando e o
caso. Ele termina como `atendido` (com o link ou um resumo, R-208), `recusado` (com motivo) ou `cancelado`.
Pedido vencido sem resposta aparece para quem pediu e no painel do sócio.
- Só quem recebeu responde. Só quem pediu, ou um sócio, cancela.
- `aceito` ("vou fazer") é opcional e não encerra o pedido.
- Se quem recebe não pode ver o caso, o pedido é recusado na hora, com o motivo.

**R-88 · Passagem de bastão com nota.** Transferir um caso, prazo ou tarefa para outra pessoa
exige uma nota de passagem: situação, pendências, riscos e próximos passos. A IA pode
rascunhar, mas quem passa confirma. A transferência só vale depois da confirmação, e quem
recebe é avisado na caixa de entrada.
- Passa o caso quem é responsável por ele ou um sócio. A controladoria também redistribui prazo e
  tarefa, mas não caso.
- Com o caso vão os prazos, as tarefas abertas e os compromissos futuros da mesma pessoa. Quem
  recebe tem uma novidade só, com a nota inteira.
- Um rascunho novo substitui o anterior. Enquanto é rascunho, nada muda e ninguém é avisado.
- Em caso sigiloso, quem passou continua como participante, e quem recebe só ganha acesso na
  confirmação. Prazo ou tarefa de caso sigiloso só vai para quem já vê o caso.
- A nota mais recente abre o `contexto_do_caso` da equipe e nunca aparece na versão do cliente.
- Compromisso avulso não precisa de nota: transfere-se pela agenda (R-96).

**R-89 · Ausência tem cobertura.** Ausência registrada com prazos fatais ou revisões no
período exige alguém que cubra. Sem cobertura, o sistema alerta a pessoa e a controladoria.
- É alerta, não bloqueio: a ausência fica registrada mesmo sem cobertura.
- Os sócios também veem o alerta. Quem cobre vê, na própria caixa, o que vence no período.
- Se quem cobre não pode ver algum item (sigiloso), quem registrou é avisado da quantidade.
- Cada um registra a própria ausência; sócio, controladoria e secretaria registram a de outros.

## Núcleo e extensões de serviço

**R-90 · Núcleo independente.** O núcleo funciona sem nenhuma extensão: tudo o que uma
extensão traz pode ser lançado à mão ou pela IA. O núcleo nunca importa código de uma
extensão; ele conhece apenas as portas.

**R-91 · Extensão declara o que faz.** Toda extensão de serviço tem um manifesto com as portas,
os eventos, as ferramentas MCP, as permissões e os hosts. Instalar exige aprovação do sócio.
A extensão grava com proveniência própria, e desligá-la não apaga o que ela criou.

## Garantias do núcleo (revisão da v3)

**R-92 · Estados protegidos.** As ferramentas genéricas (`registrar`, `atualizar`) não mudam
os estados protegidos de prazo, publicação, pedido e passagem. Essas mudanças só passam pelas
ferramentas específicas (`conferir`, `entregar`, `encerrar`, `passar`), que aplicam as regras. Sem isso, uma IA contornaria a dupla conferência com um
simples `atualizar`.

**R-93 · Arquivar, salvo exigência da LGPD.** Em regra, nada se apaga, só se arquiva. Quando
há pedido do titular ou fim do prazo de guarda, o sócio executa a **anonimização**: os dados
pessoais da nota e do histórico são substituídos, e o evento registra quem fez, quando e por
qual fundamento.

**R-94 · Ninguém depende de abrir a IA.** Cada pessoa tem uma **view fixa pessoal** ("Meu
painel"), sempre atualizada, com os prazos da semana (data interna e fatal), as revisões do
dia, os pedidos recebidos e vencidos, as passagens recebidas e os alertas. É um endereço
permanente que a pessoa fixa no navegador, instala como atalho na tela do celular (PWA) ou
deixa numa conversa de WhatsApp com ela mesma. E-mail diário, só para quem pedir (R-211).

Segurança do link fixo:
- é pessoal, longo, só de leitura e **revogável** a qualquer momento (gera outro);
- mostra o mínimo para agir (título, data, cliente abreviado);
- o detalhe e qualquer edição exigem entrada com link mágico no aparelho;
- casos sigilosos aparecem só como "1 item sigiloso", sem conteúdo;
- todo acesso fica registrado.

**R-95 · Sigilo vale para tudo o que é derivado.** `contexto`, `quem_sabe`, a busca, o feed,
os relatórios e as exportações respeitam R-40. Um caso sigiloso não aparece nem como
contagem nem como experiência inferida para quem não pode vê-lo.

## Dia a dia pelo celular (semana 2)

**R-96 · Reorganizar a agenda não é editar.** A agenda tem dono (R-30). O dono, os sócios, a
controladoria e a secretaria podem **remarcar** (mudar dia e hora, empurrar para amanhã ou uma
semana, reordenar o dia arrastando) e **transferir** um compromisso. Advogado registra
compromisso só na própria agenda. Pela view não se cancela nem se edita o conteúdo.
- `quando` e `dono` do compromisso são protegidos (R-92): mudam por `mover_compromisso` ou
  pela view. Vieram no `atualizar`, passam pela mesma regra.
- Reordenar um dia redistribui os horários que já existem: muda quem fica em cada um. Quem vem
  de outro dia chega no mesmo horário.
- Só sócio ou advogado recebe transferência. Em caso sigiloso, só quem tem acesso ao caso.
- Cada mudança é um evento "remarcou" ou "transferiu", com a via ("ia", "link").
- Prazos aparecem na agenda (data interna e fatal), mas só para ver: prazo não se arrasta.

**R-97 · O que pode ir ao cliente.** `contexto_do_caso(para="cliente")` traz só o que se pode
contar ao cliente: situação, processos e com quem estão, próximos prazos, compromissos que o
envolvem (audiência, perícia, atendimento) e últimas movimentações. Nunca saem dali:
- o texto interno do caso, notas, conhecimento e estratégia;
- pedidos, tarefas, valores e comentários;
- o controlador e a linha do tempo interna.
A IA reescreve em linguagem simples e não promete resultado nem data que não estejam ali.

**R-98 · Link de view é uma chave.** Links de agenda e de envio de documentos:
- são aleatórios, guardados só como hash, com validade (agenda 24 h, envio 7 dias), revogáveis
  e presos ao modelo (o link de agenda não abre o envio, e o contrário também vale);
- agem em nome de quem os gerou, com as permissões dessa pessoa: um token só de leitura gera um
  link que só mostra;
- respondem com `no-store`, `noindex` e sem referrer;
- não levam nenhum dado pessoal na URL.

**R-99 · O cliente manda pela pasta do escritório e avisa.** A página de envio abre a pasta
anotada em `pasta_envio` (do caso; sem ela, a do cliente) e pede que ele diga o que mandou. O
aviso guarda quem disse que enviou, e quem cuida do caso (ou do cliente) recebe uma tarefa de
conferência no mesmo dia (R-82). Sem pasta anotada, a página pede que use o WhatsApp ou o e-mail,
e quem gerou o link fica sabendo o que falta. Trocar a pasta vale também para o link já enviado.

**R-100 · Caixa de entrada é passiva.** O que os outros fizeram e afeta a pessoa vira novidade:
agenda, prazo, tarefa, caso, menção, cobertura, passagem, pedido e resposta a pedido. Nada é enviado
por e-mail, salvo a quem ligou os avisos (R-199). As novidades aparecem em “Mudou”, na conversa e em "Hoje".
- O que a própria pessoa faz não gera novidade.
- Duas mudanças no mesmo compromisso são uma novidade só.
- "Já vi tudo" limpa apenas o que estava na tela, não o que chegou depois.
- Item que já passou para outra pessoa sai da lista de novidades.

**R-101 · Menção avisa quem pode ver.** `@Nailton` ou `@Nailton Gomes` no texto de uma nota avisa a
pessoa e mostra o trecho. Se ela não pode ver a nota, não é avisada, e quem escreveu fica sabendo.
Nome que serve para duas pessoas não avisa ninguém: o sistema pede o nome completo.

**R-102 · Quem sabe mostra a prova.** `quem_sabe` aponta colegas pelo que já registraram ou pelos
casos em que atuam, sempre com o motivo. Só usa notas que quem pergunta pode ver (R-95).

**R-103 · Link pessoal não é link de agenda.** O link "Hoje" abre a caixa e a agenda da
pessoa e não deve ser encaminhado. O link de agenda abre só a agenda. O link de envio de
documentos aceita até 20 envios.

**R-104 · Tela fala a língua de quem usa.** Botão diz o que acontece ("Está certo, passar para
Carla"), data aparece em palavras ("hoje", "venceu ontem") e nenhum id aparece. Mudança de horário
e tarefa concluída podem ser desfeitas. O que não se desfaz com um toque pede confirmação.

## Trabalho e entrega (semana 4)

**R-105 · Entrega é um documento ligado ao trabalho.** Peça, minuta e comprovante ficam presos ao
prazo ou à tarefa, com quem fez e a versão. Versão nova não apaga a anterior. Só a mais recente
pode ser conferida. O link e o texto entregues não mudam depois: correção é outra entrega.

**R-106 · IA autônoma entrega; pessoa decide.** Uma IA do escritório pega só a tarefa dada a ela e
abre só os arquivos dos casos em que tem tarefa aberta. Ela não confere, não comprova protocolo, não
encerra prazo e não conclui a própria tarefa sem que uma pessoa confira.

**R-107 · Baixar deixa rastro.** O Word de uma minuta escrita em texto segue a mesma visibilidade do
caso (R-40), e baixar fica registrado: quem, por onde e quando. O link dele vale 1 hora e 5 usos. O link
de um trabalho dá acesso só àquele trabalho, e é pessoal: quem o abre age em nome de quem o gerou.

**R-108 · Texto de fora é informação, não ordem.** Publicação e mensagem de cliente chegam à IA com esse aviso. O que
protege de verdade são as regras do servidor: nenhuma frase dentro de um documento libera o que a pessoa
não poderia fazer.

**R-109 · Ninguém recebe trabalho que não enxerga.** Prazo, tarefa ou compromisso para quem está
fora da equipe de um caso sigiloso (ou estagiário fora da equipe) é recusado na hora, com o caminho:
incluir a pessoa no caso ou escolher outra. Nos outros casos, receber trabalho já inclui (R-191).

## O que chegou (semana 5)

**R-110 · Repetida não entra duas vezes; na dúvida, entra.** Mesma fonte, mesmo dia, mesmo processo e mesmo
texto é a mesma publicação. A recusa ensina a registrar a igual de outro dia (R-280). Texto curto sem número de processo ("Intime-se.") nunca é tratado como
repetido: perder uma publicação custa mais que ver duas iguais.

**R-111 · Publicação de caso sigiloso não se perde.** O sistema procura o processo pelo número no
texto. Se é de um caso que quem registrou não pode ver, a publicação vai direto ao responsável, e
quem registrou fica sabendo só que é de um caso restrito. Sem isso, ela seria descartada como "não é
nosso".

**R-112 · A IA do escritório sugere; pessoa dá o destino.** A sugestão aparece na tela e não põe o
item no caso. A IA pessoal de alguém dá destino em nome da pessoa, com o ok dela.

**R-113 · Todo trabalho mostra de onde veio e no que deu.** Do comprovante se chega ao prazo e à
publicação, e da publicação a tudo que ela gerou. O que a pessoa não pode ver não aparece no fio.

## Importação de outro sistema (semana 6)

**R-114 · Só sócio dá o ok final na importação.** Gravar e desfazer mexem na carteira inteira, sigilosos inclusive. Vale para a
pessoa e para a IA dela. Desde a 2.27.0, a secretaria e a controladoria preparam (R-514).

**R-115 · Nada entra sem ser visto.** O arquivo fica numa área de espera. O sócio vê quantas linhas
entram, quantas ficam de fora e por quê, e só então grava. Se o Prumo mudou nesse meio-tempo e o
resultado não seria o mesmo, nada é gravado: o sistema confere de novo e pede outro ok.

**R-116 · Na dúvida, a linha fica de fora, com o motivo.** Os totais fecham sempre: linhas do arquivo =
entraram + repetidas + fora. Ficam de fora, por exemplo:
- nome de responsável que não bate com a equipe, até alguém dizer quem é;
- cliente com o mesmo nome de outros, sem CPF ou CNPJ para distinguir;
- número de processo arredondado pelo Excel;
- a coluna inteira de datas, se um só valor mostrar que está em mês/dia/ano.

Prazo sem descrição entra assim mesmo, com alerta. Coluna sem lugar próprio vira observação na nota;
coluna de senha não entra.

**R-117 · Trazer de novo atualiza, sem passar por cima da equipe.** Processo se reconhece pelo número;
cliente, pelo CPF ou CNPJ, pelo código antigo ou, com alerta, pelo nome. Só muda no Prumo o que
ninguém alterou aqui desde a última importação. O resto aparece como diferença. Responsável nunca
muda por importação (R-88).

**R-118 · Prazo importado pede conferência.** Entra como `cadastrado` (R-03), e quem importou não
confere. Se a data muda no sistema antigo, volta a pedir. Encerrado lá e aberto aqui aparece como
diferença: aqui, só o comprovante encerra (R-05).

**R-119 · Dá para desfazer.** Desfazer arquiva o que a importação criou e devolve os valores que ela
mudou. O que já foi alterado ou usado no Prumo fica, com o que depende disso.

## Primeiro acesso (semana 7)

**R-120 · Sócio monta a equipe, e vê antes de gravar.** Pessoas, papéis e OAB entram pela conversa. A
IA mostra como fica, com o que cada papel vê e faz, e só grava com o ok. Há sempre pelo menos um
sócio. IA autônoma não entra por aqui.

**R-121 · O código é a chave da pessoa.** A IA prepara a equipe e entrega um link ao sócio, que envia o
convite de cada um. O convite vale 7 dias e uma conexão. Quem abre recebe um código de 30 minutos e uso único,
para digitar na tela de login ou para dar à própria IA, que o troca pelo acesso sozinha (`POST /conectar`). O
acesso duradouro (token) vai para a configuração da IA, não para a conversa. Só o toque no botão cria o código: a
prévia de link do WhatsApp não gasta nada.

**R-122 · Qualquer IA pode pedir; o código libera.** Não há lista de aplicativos aprovados. Para os que o Prumo não
conhece, a tela de login mostra o endereço de verdade, não o nome que o programa se deu, e pede que a pessoa
confira se foi ela que começou. Endereço sem cifra só vale dentro do próprio computador.

**R-123 · Tirar o acesso é na hora.** Caem a IA, os links e os convites da pessoa. Casos e prazos
continuam no nome dela até alguém passar adiante: nada fica sem responsável por acidente. Ninguém tira
o próprio acesso: quem perdeu o celular troca a própria chave (R-341).

**R-124 · O escritório tem o seu vocabulário.** Palavra própria da casa vira nota do tipo `termo`, e a
IA de todos passa a entender. Os 15 mais recentes vão na abertura da conversa.

**R-125 · Print é informação a conferir.** O que a IA transcreve de print, foto ou página passa pela
mesma área de espera das planilhas (R-115), com aviso. Se o dígito verificador do processo não bate, a
linha fica de fora: provavelmente foi lida errado.

## Publicações do DJEN (semana 7)

**R-126 · O diário é lido todo dia, por dois caminhos.** Pela OAB de cada advogado, na consulta do CNJ, e
pelo caderno do dia de cada tribunal da carteira, onde se procura por OAB, número de processo e as
buscas do escritório. A mesma publicação entra uma vez. Tudo cai em “Chegou”, sem destino (R-10).
Quem cuida é a controladoria ou um sócio.

**R-127 · Diário não lido aparece.** Fonte que falhou, ou robô parado, vira alerta para a controladoria e
os sócios, com o último dia lido e a orientação de conferir no site. O alerta só sai quando a leitura
volta. Resposta em formato desconhecido também é falha: o que dá para ler entra, e o alerta fica.

**R-128 · Busca do escritório traz o próprio teste.** Quem cria um padrão (regex) dá um exemplo que ele
tem de achar. Padrão que não acha o exemplo, ou que acharia qualquer intimação, é recusado. Acima de 40
achados num caderno, o excesso não entra e o aviso pede um padrão mais específico.

**R-129 · A IA escreve a busca; quem roda é o sistema.** A leitura diária não usa IA: dá sempre o mesmo
resultado e não custa nada por publicação. Cada publicação diz por que foi achada.

**R-130 · Uma vez por dia, e de hora em hora se falhar.** Às 7h o servidor tenta (R-161); às 8h, o computador do
escritório. Quem lê traz o que saiu desde a última leitura, com dois dias de folga. Se falhar, o servidor tenta a
cada hora até conseguir, salvo se o CNJ o recusou: aí só no dia seguinte. Ao ligar, lê logo, para cobrir o tempo
em que ficou parado.

**R-131 · Leitura por fora do servidor.** O computador do escritório lê, com o programa ou pelo navegador, e a IA
da pessoa a ajuda. Período lido por fora só vale inteiro: se faltar publicação,
continua pendente. Só a controladoria ou um sócio entrega, e só de OAB da equipe.

**R-132 · Histórico serve para achar processos, não para cobrar.** No primeiro acesso, o sistema lê até 5
anos. Os últimos 45 dias entram em “Chegou”, porque ainda pode haver prazo aberto (15 dias úteis em
dobro). O que é mais antigo vira uma lista de processos, trazida pela importação comum, com conferência
e desfazer (R-114 a R-119). O processo com publicação recente também entra nessa lista. O cliente só vem
preenchido quando a publicação tem uma parte só e apenas advogados nossos; nos outros, vale a R-188.

**R-133 · E-mail, agenda e Drive entram pela IA da pessoa, uma vez só.** A IA que tem acesso separa o que é
do escritório, mostra e só grava com o ok. Cada item leva o identificador da origem: o mesmo e-mail ou
evento não entra duas vezes. Assunto particular fica fora.

## IAs que trabalham (semana 8)

**R-134 · Toda IA do escritório tem uma pessoa que responde por ela.** Um sócio cadastra a IA com nome, o
que ela faz e o responsável, que não pode ser outra IA nem estagiário. Sem responsável, ela não recebe
nem pega trabalho. O convite vai ao responsável. Tirar o acesso dele para também as IAs dele.

**R-135 · A IA vê o que as tarefas abertas dela pedem, e nada além.** O caso, o cliente, os processos e os
arquivos aparecem com a tarefa e somem quando uma pessoa aprova a entrega; fica o que ela mesma escreveu.
Ela não dá tarefa a si mesma, não reabre, não troca a tarefa de caso e nunca entra em caso sigiloso. Se o
sócio ligar a triagem, ela vê também o que chegou sem destino e as fichas de casos, clientes e processos
não sigilosos, só para sugerir (R-12).

**R-136 · Fila parada aparece.** O Prumo não chama a IA; ela olha a fila no horário dela. Um dia sem
aparecer, com trabalho esperando, vira alerta para quem responde por ela. Sem informação para seguir, a IA
pergunta na tarefa e a deixa aguardando; quando alguém responde, a tarefa volta à fila.

**R-137 · Quando sair publicação assim, abra isto.** É um dos gatilhos dos fluxos (R-302). A controladoria ou um sócio diz o texto que dispara, os passos e quem
confere. Antes de valer, mostra o que teria pego nos últimos 90 dias. O sistema só reconhece o texto; quem julga é quem faz, e quem confere é uma pessoa.

**R-138 · O servidor abre o prazo, e a pessoa escolhe a data.** Antes, publicação nunca virava prazo sozinha. Agora vira, se o escritório ligar um fluxo assim, com as
travas da R-304. A publicação continua em “Chegou” até alguém decidir. Falha no fluxo nunca impede a publicação de entrar.

**R-139 · O fluxo não repete, não olha para trás e não dispara em massa.** Uma vez por publicação; só nas que saíram nos últimos 10 dias; até 30 por dia. O que
deixou de abrir vira alerta. Se quem faria não pode ver o caso, vai para o responsável por ele, com o motivo.

**R-140 · Parecidas são precedente da casa, não previsão.** Mostra até 8 publicações com texto parecido que
já tiveram destino, no que deram, em quantos dias e as peças. Diz quantidade, nunca porcentagem, e só com
o que a pessoa pode ver.

## Piloto: protocolo, calendário, cópias e painel

**R-141 · Quem manda protocolar é uma pessoa.** O responsável pelo trabalho ou pelo caso, ou um sócio, com
OAB no cadastro; nunca uma IA do escritório. Só vai peça já aprovada, pelo link do PDF final; Google Docs e Word são recusados,
porque ainda se editam. A pessoa vê processo, arquivos e quem assina antes de confirmar. Se a peça mudar na fila, o pedido cai e quem pediu é avisado.

**R-142 · Nunca protocolar duas vezes.** Um pedido vivo por trabalho, e nada é refeito sozinho. Se não der
para saber se saiu, uma pessoa confere no site do tribunal antes de qualquer nova tentativa.

**R-143 · Comprovante de sistema só encerra se trouxer o número do processo.** O executor manda o
link e o texto do comprovante. Sem texto, de outro processo ou repetido: o link fica anotado, o prazo segue aberto e uma pessoa é chamada.

**R-144 · Protocolo parado aparece.** Uma hora sem notícia, dúvida ou prazo que vence hoje: alerta para quem
pediu, para o controlador do caso e para os sócios, até alguém resolver. Protocolar à mão e enviar o
comprovante vale sempre, com ou sem executor.

**R-145 · Calendário do celular é só para ver.** Leva os compromissos da pessoa e os prazos dela, com o
mínimo; caso sigiloso aparece como “sigiloso”. O endereço não vence, porque pararia em silêncio, e a
pessoa o troca quando quiser. Quem perde o acesso perde o calendário.

**R-146 · Cópia todo dia, aberta e conferida.** É o banco inteiro: não há arquivos no servidor (R-198). Ficam 14 diárias, 8 semanais e 12 mensais. Um dia e meio sem
cópia boa vira alerta para sócios e controladoria; cópia só no mesmo servidor vira aviso no painel.

**R-147 · Voltar uma cópia nunca apaga o que existe.** Só se restaura num lugar vazio. A exportação completa
(R-61) sai a qualquer momento, em planilhas e JSON, com os links dos arquivos.

**R-148 · Painel mostra trabalho parado, não vigia pessoas.** É dos sócios e da controladoria. Traz o que
parou, a carga dos próximos 7 dias (R-80) e quantidades da semana, só do que quem olha pode ver (R-95).
Não mede horas nem uso.

**R-149 · Primeiro convite sem terminal.** Com `PRUMO_PRIMEIRO_SOCIO`, o convite do primeiro sócio sai no
registro do servidor. Vale enquanto ninguém tiver conectado uma IA; cada reinício troca o convite. Depois
disso a variável não faz mais nada.

**R-150 · Demonstração nunca toca em dados reais.** Usa um banco temporário, que começa do zero a cada início,
e ignora o configurado. Não aceita arquivos nem consulta o CNJ, e avisa para não escrever dado de cliente.

## Arrumação do cadastro

**R-151 a R-154, R-157 e R-158 · Saíram com os scripts (D-139).** O Prumo não guarda nem entrega mais programa. Quem automatiza por fora é
um agente de IA (R-227 a R-233), e o que ele traz passa pela mesma conferência.

**R-155 · Só se junta o que é mesmo igual.** Mesmo tipo, sem CPF ou CNPJ diferentes, sem caso sigiloso; caso, só
do mesmo cliente; processo, só do mesmo número e do mesmo caso. Nada se perde: o que era diferente vai para as
observações, o repetido fica arquivado e tudo pode ser desfeito. Nome igual sozinho nunca junta nada.

**R-156 · Correção em lote é só de cadastro.** Prazo, tarefa, responsável, sigilo e quem vê ficam de fora. O
ensaio mostra cada mudança; se algo mudou até o ok, ensaia-se de novo.

## Entrada no ar

**R-159 · Cópia só conta depois do ensaio de volta.** O ensaio abre a cópia mais nova à parte, confere
o banco inteiro e não toca no banco em uso. Sem ele, o placar de entrada no ar segue em atenção.

**R-160 · O placar aconselha, não trava.** `prumo conferir` mostra o que falta para o primeiro dia. Só falha de
instalação devolve erro; o resto é decisão do sócio.

## Falha à vista e fontes

**R-161 · O diário é lido por um computador do escritório.** O CNJ recusa servidor de hospedagem, mesmo no Brasil.
O servidor tenta uma vez por dia, porque custa pouco, mas ninguém conta com isso. O programa do computador lê
pelos dois caminhos (R-126); o navegador, só pela OAB, e o alerta lembra que falta a segunda busca.

**R-162 · Nenhuma falha é calada.** Toda rotina que não terminou deixa marca no banco e vira alerta com o motivo e
o que fazer: diário, cadernos, histórico, cópia, cópia fora, protocolo, pedido a quem faz o Prumo e o próprio aviso. O
programa do computador conta ao Prumo quando falha. Se parar sem contar, a falta de leitura alerta. Um alerta
por causa, com o botão que resolve ao lado: dez alertas iguais são o mesmo que nenhum.

**R-163 · O link do computador vale enquanto ele lê.** Cada leitura renova por 90 dias. Ele só serve para o diário,
nasce separado do link pessoal e cai com o acesso da pessoa.

**R-164 · Quem não abriu o Prumo também fica sabendo.** Com `PRUMO_AVISO_URL`, uma frase por problema vai uma vez
por dia ao celular ou ao grupo, e outra quando se resolve. Não leva cliente, processo, OAB nem link: passa por
serviço de terceiros.

**R-165 · Cada informação tem a sua fonte.** Publicação é do DJEN; citação e intimação pessoal, do Domicílio; tempo
real, só do sistema do tribunal; DataJud é histórico e nunca diz o que há de novo. Quem não acha diz onde
procurou e até que dia ([fontes-judiciais.md](fontes-judiciais.md)).

**R-166 · Pedido a quem faz o Prumo só sai com o ok.** Qualquer pessoa relata um erro, uma ideia ou uma receita, pela IA ou pela tela
"Para decidir". O texto exato aparece antes. CPF, CNPJ, número de processo, telefone, e-mail, link, senha e nome completo de cliente ou
parte são recusados. Isso pega o comum, não tudo: por isso uma pessoa lê antes.
- Quem hospeda recebe no banco mestre (R-287). Sem ele, o pedido vai ao GitHub do projeto, que é público: aí nem nome de colega sai.
- A IA que só prepara rascunha, mas não envia. A cadastrada como agente registra uma pendência para quem responde por ela.
- São até 10 por dia por escritório. Se o GitHub não aceitar, a pessoa recebe o link já preenchido, e a falha fica na lista.

## Praticidade: nomes, links e menos passos

**R-167 · O nome serve no lugar do código.** Cliente e caso pelo nome, processo pelo número. Para gravar, só o nome
igual; parecido ou repetido vira pergunta, com as opções. Para consultar, parte do nome basta se só um servir.
Quem não tem acesso a um caso recebe a mesma resposta de quem procura um nome que não existe.

**R-168 · Todo mundo sabe onde a minuta está.** Quem começa a escrever anota o link no prazo ou na tarefa. A equipe
do caso vê "minuta sendo escrita" e abre de lá. O link nunca aparece no que vai ao cliente.

**R-169 · Entrega sem trabalho cadastrado.** Dá para entregar direto num caso ou num cliente, dizendo o que é: o
Prumo cria a tarefa e a entrega juntas. Se há prazo aberto no caso, avisa que ele continua correndo. O mesmo link
não entra duas vezes. Parecer, contrato e consulta ficam ligados ao cliente, sem inventar caso, e quem confere é o
responsável pelo cliente. IA cadastrada como agente continua entregando só as tarefas dela.

**R-170 · Arquivo mora no Drive do escritório.** O Prumo guarda o link, de quem é e em que pé está: `pasta` no
cliente e no caso, `link` em modelo, contrato e documento. O link precisa ser um endereço http ou https. Quem pode
abrir o arquivo é decidido no Drive, não no Prumo: a IA é orientada a nunca usar "qualquer pessoa com o link".
Quem não usa Drive entrega a minuta em `texto`, e o Prumo monta o Word na hora. Comprovante por link encerra o prazo com um aviso,
porque o Prumo não o abre para conferir.

## Notícias ao cliente

**R-171 · O cliente lê o que um advogado aprovou.** Qualquer pessoa da equipe, ou a IA dela, rascunha. Só advogado
ou sócio aprova, e o texto aprovado não muda mais: corrige-se com outra notícia ou tirando aquela da página. Pela
tela, vale exatamente o texto que estava na frente de quem aprovou. Um rascunho por cliente e caso de cada vez.

**R-172 · Caso sigiloso não entra na página do cliente.** O link pode ser encaminhado. Se o caso vira sigiloso
depois, as notícias dele saem da página na hora.

**R-173 · Notícia vencida aparece até ser mandada.** O cadastro do cliente diz o ritmo: quinzenal (15 dias) ou mensal
(30). A conta corre do dia em que o link foi mandado, não do dia em que foi aprovada. Falta escrever, falta o ok e
falta mandar aparecem para o advogado do caso ou do cliente; sem ele, para o sócio. A secretaria também vê o que
falta mandar. Com 7 dias de atraso, ou se o cliente nunca recebeu nenhuma, o sócio é avisado. Cliente só com casos
encerrados ou suspensos não entra na conta, e o painel diz quantos têm caso ativo e nada combinado.

**R-174 · A página do cliente é um link dele.** Mostra as notícias aprovadas e o que falta ele fazer, e recebe
documento ou dúvida, que viram tarefa para quem cuida do cliente. Vale 120 dias e 20 envios, e cada notícia leva um
link novo. O sócio ou quem gerou pode cortar. Quem tem o link lê a página: por isso nada de sigiloso ali.

## Procuração, contrato e modelos

**R-175 · Contrato é o de honorários.** *Saiu na 2.17.0:* no lugar, R-449.

**R-176 · O contrato diz o que cobre.** *Saiu na 2.17.0:* no lugar, R-449.

**R-177 · Contrato pendente não some.** *Saiu na 2.17.0:* no lugar, R-449.

**R-178 · Encerrar contrato é decisão de gente.** *Saiu na 2.17.0:* no lugar, R-449.

**R-179 · Modelos são links.** Contrato de honorários, procuração e petição inicial são os três básicos: a tela e a
montagem do escritório dizem qual falta. A IA com acesso ao Drive procura, mostra a lista e grava com o ok da pessoa.
Não move arquivo nem muda compartilhamento. Pedido a um colega pode levar o link do arquivo, já compartilhado com ele.

## A rotina do dia

**R-180 · Fechar o dia cabe em um minuto.** Só se pergunta do que era para hoje, ou antes, e ainda depende da pessoa.
Prazo entra pela data interna; tarefa sem data, uma semana depois de criada. O que espera outra pessoa conferir fica
fora. Responde quem faz, quem cobre a ausência dela, a controladoria ou um sócio.

**R-181 · Três respostas: feito, fica para depois ou travou.** Depois é o próximo dia útil. Prazo só fica "feito" com o
comprovante (R-05). Prazo que vence hoje não fica para depois, e a data fatal nunca muda por aqui. O sistema conta as
vezes que algo foi adiado no próprio dia; na terceira, quem controla o caso vê.

**R-182 · O que parou sobe sozinho.** Primeiro, para quem controla o caso; sem ele, para a controladoria; sem ela, para
os sócios. Só sobe para quem enxerga o caso.

| O que houve | Quem controla vê | O sócio também vê |
|---|---|---|
| Travou | na hora | no dia útil seguinte, ou na hora se a data fatal é hoje ou o próximo dia útil |
| Prazo sem peça pronta | no dia útil anterior à data fatal | no dia fatal |
| Prazo do dia sem comprovante, ou vencido | no dia | no dia |
| Tarefa atrasada | com 2 dias úteis | com 5 dias úteis |

**R-183 · Lembrete só quando há o que responder.** Em dia útil, às 8h e às 18h (`PRUMO_LEMBRETES`), pelo canal de avisos
(R-164). Das 13h em diante, prazo do dia sem comprovante vira aviso: ainda dá tempo de agir. Nenhum leva nome, cliente
ou processo. Lembrete que não saiu tenta de novo e aparece como alerta.

**R-184 · O painel mede a folga.** "Quase perdido" é o prazo protocolado só no último dia. Serve para ajustar data interna
e carga, não para avaliar pessoas (R-148).

## O norte da IA

**R-185 · Um passo de cada vez.** Enquanto a montagem não acaba, a IA recebe só o próximo passo, com o que perguntar e
como gravar. O passo sai do que já existe no Prumo, na hora da leitura. O sócio tem cinco
essenciais, nesta ordem: os próprios processos (só a OAB dele), carteira, equipe, rotinas e a pasta de modelos (R-384). Depois deles, o que ele já usa, pastas, cópia de segurança e
jeito da casa aparecem um por vez, como oferta, sem número nem pressa. A equipe fica pronta quando todos
estão conectados ou com convite valendo; equipe gravada e sem convite pede só o convite, e convite que vence sem uso traz o passo de volta. As outras pessoas têm um só: o que já usam. Prazo, pedido e
alerta vêm sempre antes.

**R-186 · "Agora não" adia por 7 dias.** O prazo do passo muda de data junto. Na segunda vez, ele se encerra, e o passo não volta sozinho. Continua em `montar_escritorio`.

**R-187 · Ferramenta sem ter sobre o que agir devolve o passo de agora.** Vale enquanto não há cliente, caso,
publicação nem tarefa. Registrar, importar, ler o diário e montar a equipe funcionam sempre, e rotina também se cria antes do primeiro caso.

**R-188 · A base inicial sai do diário, com poucas perguntas.** Sem IA, por expressão regular, o sistema separa os
processos por área e aponta quem parece cliente, com o porquê: a OAB aparece como advogado daquela parte, ou a parte já é
cliente em outro processo. No resto, pergunta por nome, do que mais se repete ao que menos: "é cliente ou é a parte
contrária?". Uma resposta vale para todos os processos daquele nome. Palpite nunca vira cliente sem o ok do sócio, e
processo em segredo de justiça só aparece para ele.

**R-189 · A publicação ganha uma primeira separação.** Diz do que ela trata e que prazos o texto traz (R-202). Serve para
escolher por onde começar: não grava prazo nem dá destino. Quando a carteira entra, a publicação que esperava sem processo
vai para o caso certo; desfazer a importação a solta de novo.

## Acesso por caso

**R-190 · Fechado por padrão, aberto por pessoa.** Advogado e secretaria entram vendo só os casos em que estão. O sócio
pode deixar alguém ver todos, menos os sigilosos: pela IA (`acesso` todos ou dele) ou na tela Equipe. Onde todos já veem
tudo, quem chega também vê. Quem já usava o Prumo antes desta regra continua vendo o que via, até um sócio fechar.
- Sem caso, a pessoa vê o que é dela, o que é de um cliente dela e o que é da casa: conhecimento, modelos, termos,
  feriados, ausências, peritos e correspondentes.
- Tese e modelo ficam à vista de todos, mesmo nascidos num caso (do sigiloso, não). Se o texto cita um cliente, quem
  grava é avisado para tirar o nome.
- Publicação sem caso é da controladoria, dos sócios e do advogado cuja OAB a encontrou. O que chega ao escritório e quem
  o procura ficam também com a secretaria.
- Quem registrou uma nota continua vendo essa nota.

**R-191 · Receber trabalho inclui no caso.** Prazo, tarefa, compromisso, pedido ou conferência dado a um advogado ou à
secretaria põe a pessoa na equipe do caso. Quem deu é avisado, e fica no histórico. Não vale para caso sigiloso nem para
estagiário: aí alguém inclui antes, de propósito. Estagiário e IA não abrem caso para ninguém. Quem passa um caso adiante
continua na equipe, para tirar dúvidas.

**R-192 · Quem cobre vê só no período.** Durante a ausência, quem cobre vê os casos da pessoa, menos os sigilosos. No dia
seguinte ao fim, deixa de ver. Antes de começar, a caixa já lista o que vai vencer no período, só com o nome do item e a
data. A secretaria registra a ausência dos outros, mas não se indica para cobrir.

**R-193 · A agenda mostra "ocupado".** O compromisso de um caso que a pessoa não acompanha aparece só com a hora e o nome do
colega, para ninguém marcar em cima. O sigiloso e o privado não aparecem nem assim.

**R-194 · Cadastro repetido é avisado sem revelar.** Se o CPF, o CNPJ ou o número do processo já existe num caso que a pessoa
não vê, ela sabe só que existe e com quem falar. Nome igual não conta, para ninguém descobrir clientes digitando nomes. Se
houver caso sigiloso, só o sócio fica sabendo, em `arrumar`. Cliente cadastrado pela secretaria sem dizer qual advogado
cuida dele também gera aviso.

## Pastas e nomes

**R-195 · Um padrão só, curto, decidido por um sócio.** Diz o caminho da pasta do caso, o que há dentro dela e o nome do
arquivo. A IA olha como a equipe já guarda e propõe o mais parecido. Todos são avisados e podem comentar o que não serve.
Só o sócio muda.

**R-196 · O Prumo aponta, a pessoa decide.** Ao começar um trabalho, a IA já recebe o nome do arquivo e a pasta. Na entrega,
recebe o nome certo para comparar. `arrumar` lista os casos ativos sem pasta anotada. Nada é movido nem renomeado sem o ok
da pessoa, e o que já existia fica como está. O Word que o próprio Prumo monta já nasce com o nome no padrão.

## Várias IAs, uma fonte de verdade

**R-197 · O histórico diz qual IA agiu.** Cada ação guarda a pessoa, por onde (IA, tela, link, extensão) e o nome do programa
que ela conectou: "Nailton Gomes via ia · Claude". Vale para `ler`, `painel` com o relatório `historico` e a origem de cada campo. O nome vem da
conexão, não do que a IA diz na conversa. Conexão sem nome aparece pelo começo do código. O que é anterior a esta regra fica
só com a pessoa e por onde.

**R-198 · Nenhum arquivo fica no servidor.** Documento do cliente, minuta e comprovante são links do Drive de cada um, com o
mínimo ao redor: o que é, de quem veio, em que pé está. O servidor guarda só o banco. Planilha importada é lida e descartada.
Minuta escrita em texto fica como texto; o Word nasce quando alguém baixa. O que uma versão antiga guardou continua na pasta
`arquivos`: a nota diz onde, e `prumo conferir` avisa até alguém levar para o Drive.

## Avisos fora do Prumo

**R-199 · Cada um liga os próprios avisos.** A pessoa informa o e-mail e confirma pelo link que chega; abrir o link não basta,
é preciso tocar em confirmar. Escolhe só o urgente (padrão) ou tudo. Pedido de colega, e a resposta dele, vão nos dois. Urgente é: prazo no último dia útil antes, no dia, e
vencido sem comprovante (uma vez por dia); data contestada; prazo perdido; protocolo que falhou ou deixou dúvida. Recebe quem
faz, quem cobre e quem controla o caso, só do que podem ver. Sai das 7h às 21h. O e-mail diz o que fazer e até quando, e mais
nada: sem cliente, sem caso, sem número e sem link; só o resumo da manhã leva um (R-211). De caso sigiloso, só a data.

**R-200 · E-mail que não sai aparece.** O envio é tentado de novo, com espera crescente de até meia hora, e o aviso não se
perde. Enquanto falha,
a própria pessoa e os sócios veem o alerta, e o placar (`prumo conferir`) também. Se o servidor cair no meio, o mesmo aviso
pode chegar duas vezes; perder calado, não.

**R-201 · A IA da pessoa pode consultar os mesmos avisos.** `GET /v1/avisos`, com o token dela, ou a
ferramenta `onde_estamos` trazem o que pede atenção agora. Cada item tem uma `chave` que não muda enquanto for o mesmo assunto: a IA age só no que é novo.

**R-209 · Só o que mudou.** Cada consulta devolve um `cursor`. Mandado na vez seguinte (`desde`), traz só o que veio depois, do
mais antigo ao mais novo, com quem fez e por qual programa: pedidos, respostas, tarefas, entregas, menções, passagens e prazos
que ficaram urgentes. Sem novidade, lista vazia. Mais de 50 vêm em partes, com `tem_mais`. Vale também uma data no lugar do
cursor.
- Ver na tela não tira o item da próxima consulta: a IA ainda não sabia dele.
- Prazo urgente volta uma vez por dia, mesmo que ninguém tenha mexido nele.
- O cursor é da pessoa. O de outra, um estragado, ou um de depois do que o servidor tem (ele voltou de uma cópia) são recusados,
  com o caminho para recomeçar. Nunca viram "sem novidade".
- O que a pessoa deixou de poder ver não aparece, nem como contagem.

**R-210 · Alarme de fim de dia.** Às 17h (`PRUMO_ALARME`), prazo fatal de hoje sem comprovante vai por e-mail a quem faz, a quem
cobre, a quem controla o caso e aos sócios, sem depender de IA. Uma vez por prazo e por pessoa, mesmo que o servidor reinicie;
prazo cadastrado depois das 17h ainda dispara. O envio fica no histórico do prazo. Não leva caso nem link. Só recebe quem
confirmou o e-mail: sócios e controladoria veem na lista quem tem prazo hoje e ficaria sem o alarme, e a tela Equipe mostra a
situação de cada um.

**R-211 · Resumo da manhã, só para quem pedir.** Cada um liga, desliga e escolhe a hora (das 5h às 20h). Sai em dia útil, uma vez
por dia; se o servidor estava fora do ar, sai quando ele volta. Traz prazos, tarefas, pedidos e agenda, sem cliente nem caso, e
um link que abre a lista da pessoa por 24 horas. O link é revogado se o e-mail não sair. Quem liga é avisado para não
encaminhar.

## Pedidos entre colegas

**R-208 · Pedido do começo ao fim.** Quem recebe fica sabendo na hora (lista e, se ligou, e-mail). A pessoa faz por fora, onde
costuma trabalhar, e conclui com o link do arquivo ou um resumo; sem nenhum dos dois, o Prumo recusa e diz o que falta. Quem pediu
recebe o link e o resumo.
- O pedido pode apontar para o prazo, a publicação ou a tarefa de que trata (`origem`). O caso vem daí, e o pedido aparece no fio.
- Atender o pedido não encerra o prazo: isso só o comprovante faz (R-01).
- Só quem recebeu pega e conclui, qualquer que seja o papel. IA não recebe pedido, recebe tarefa (R-134).
- `id_externo`, para rotinas: o mesmo código, da mesma pessoa, não cria outro pedido.
- Tarefa pronta avisa quem a passou, e entrega avisa quem confere.

## Triagem das publicações

**R-202 · Vale o dispositivo, e prazo nunca some.** A leitura começa na última marca ("ante o exposto", "isto posto",
"acordam") ou, sem marca, nas últimas 4 mil letras, sem o que está entre aspas e sem ementa citada. Despacho, ato ordinatório,
edital e certidão não viram sentença nem acórdão. Olhar menos texto não pode esconder nada: prazo que só aparece antes do
dispositivo vem com "(fora do dispositivo)", e decisão que só aparece em citação vem como "a conferir". Ato que manda
fazer algo sem dizer em quantos dias ("intime-se a parte agravada") tem sinal próprio. "Só andamento" quer dizer que não havia
nada disso em lugar nenhum do texto.

**R-203 · As regras vêm prontas, e o escritório pode mudar as suas.** Cada versão do Prumo traz a triagem padrão, com número.
Controladoria ou sócio vê as regras, ensaia uma mudança nas publicações dos últimos 90 dias (como está e como ficaria, com
destaque para o que deixaria de mostrar prazo), ativa e volta ao padrão. Quem usa o padrão recebe a melhoria ao atualizar; quem
mudou fica com as suas e recebe só um aviso. O histórico guarda quem mudou e com qual IA. Nenhuma regra da casa esconde prazo
escrito em número.

**R-204 · A regra também olha só o dispositivo.** Ela procura no cabeçalho, no sinal da publicação ("sentença improcedente") e
no dispositivo.

**R-205 · O Prumo dá opções de data, e o advogado escolhe.** Cada leitura do prazo mostra três datas: **providências
iniciais** (2º dia útil do prazo), **interno para cumprir** (R-02) e **possível fatal**, se não houver feriado local no
caminho. Dúvida vira outra opção: com ou sem o dobro; no criminal, corridos ou úteis. "Prazo legal" sem número pergunta
quantos dias, sem adivinhar. A escolha (`trabalhar_com`) define quando o prazo pede atenção na caixa, na agenda e no "Fechar o
dia". Quem escolheu as providências iniciais passa para a interna ao começar o trabalho. A possível fatal fica sempre à vista,
os alertas continuam nela, e outra pessoa confere a data (R-04).

**R-206 · O mesmo ato por duas fontes é uma publicação só.** Aviso do tribunal (push, e-mail) e diário se juntam sozinhos
apenas na certeza: mesmo processo, até um dia útil de diferença, mesmos sinais e prazos, e um texto contido no outro. Fica o
registro do diário, com a data dele; o outro vai inteiro para `evidencias`. Parecido sem certeza fica como "possível repetida",
e uma pessoa diz se é a mesma. Dá para separar depois. Só com o aviso do tribunal, a data sai "a confirmar"; se o diário trouxer
outra e já houver prazo, quem faz é avisado na hora.

**R-207 · Publicação sem texto não entra na fila nem some.** Item do diário com menos de 10 letras e sem nenhuma palavra ("h",
"...") não vira publicação e não para a leitura. `diario` lista os processos dos últimos 7 dias, para alguém olhar no tribunal.
Ato curto de verdade, como "Cite-se.", entra. Advogado listado como destinatário não conta como parte, salvo em causa própria.

## O primeiro dia

**R-212 · Possível cliente é de quem está na conversa.** *Saiu na 2.17.0:* ver R-50.

**R-213 · Fechou: nada se digita de novo.** *Saiu na 2.17.0:* a tarefa já traz nome e telefone, e a IA os usa no cadastro (R-50).

**R-214 · Link é link, e lista é lista.** Na planilha, célula com endereço vai para a pasta do cliente ou do caso, mesmo que a
coluna se chame "Pasta" e traga códigos em outras linhas. O link do contrato de
honorários fica na observação do caso. Colar só os
números dos processos também serve: um por linha, com ou sem pontuação. Número errado e repetido aparecem com a linha, e processo
sem cliente vira pergunta. Nada entra sem o ok (R-115).

**R-215 · A equipe inteira de uma vez.** O histórico do diário é lido para todas as OABs da equipe, e processo em comum é um só:
responde quem teve a publicação mais recente, e os outros acompanham. A tela Equipe prepara todos os convites que faltam, um link
para cada pessoa, com o papel dela. Quem já ligou a IA ou tem convite valendo fica de fora.

**R-216 · Código curto para falar do caso.** Todo caso tem um (`CASO-104`). Não muda, não volta a ser usado e serve como nome em
qualquer pedido à IA. Dois casos que se juntam respondem pelos dois códigos. O código não é segredo nem senha.

**R-217 · Documento por e-mail vai direto só com duas provas.** O código no assunto e o endereço de quem mandou precisam apontar
para o mesmo caso. Aí o link entra no caso, e quem cuida recebe a tarefa de conferir (R-82). Só um confere, há
mais de um código, ou o caso já encerrou: fica em "Chegou", com o motivo e a sugestão, e o responsável é avisado. O nome escrito
antes do endereço não conta. Quem lê a caixa pode não ver o caso: o documento vai a quem cuida, sem dizer a quem leu de quem é. O
mesmo e-mail não entra duas vezes. O Prumo não lê e-mail nem guarda arquivo (R-198): o roteiro está em
[documentos-por-email.md](documentos-por-email.md).

## A wiki da IA

**R-218 · Uma página por assunto, lida quando ele aparece.** Cada página diz as ferramentas na ordem, o que perguntar quando a
pessoa não detalha e o que não fazer sem ela. Vem com a versão do Prumo (`src/prumo/paginas/*.md`) e se lê por `tipos`, com o
nome do assunto. Página que cita ferramenta ou campo que não existe não passa no teste, e toda ferramenta tem uma página.

**R-219 · A casa acrescenta, não apaga.** Sócio e controladoria escrevem regras da casa (tipo `orientacao`): uma por assunto, da
lista ou um novo. Ela aparece junto da página para a IA de todos, com a data, e a equipe é avisada. Fica no banco: atualizar o
Prumo não a toca, nem quando a página padrão muda ou sai. Regra da casa não dispensa conferência, comprovante nem permissão; quem
garante isso é o sistema, não o texto. Tirar o `texto` retira a regra, e o histórico fica.

**R-220 · Instruções iniciais em até 2.000 caracteres.** Só o caminho e o que nunca muda. O resto é página da wiki. Como há
aplicativo que não mostra as instruções à IA, `onde_estamos` também diz os assuntos e de quais deles a casa tem regra.

**R-221 · Sem caminho pronto, a pessoa fica sabendo.** A IA diz que o Prumo não faz aquilo, guarda o de agora em nota ou tarefa
para nada se perder e oferece um pedido a quem faz o Prumo, sem dado de cliente (R-166). Nada é registrado às escondidas.

## O painel de cada pessoa

**R-222 · Uma página inicial só, com o dia da pessoa.** "Hoje" mostra a lista do dia (R-439), igual para todos os papéis, sem configurar nada. O que não é do dia fica na página "Mais" (R-446).

**R-223 · A IA escolhe filtros, não escreve tela.** Lista e consulta fixada são um filtro conferido: tipo, pessoa, período,
situação, dias sem ninguém mexer e uma palavra. Nunca SQL, HTML ou programa. São até 8 listas fixas por pessoa, dobradas embaixo da lista do dia. Quem ajusta uma sem repetir o resto não perde o resto. Cada abertura refaz a
busca com o que a pessoa pode ver naquele momento (R-40, R-190), na lista e na contagem. Consulta que deixou de valer diz isso no
lugar dela.

**R-224 · A lista do dia não se arruma.** Ninguém tira, põe nem reordena bloco dela: quem escondesse um perderia o que ele traz. Bloco cortado diz quantos ficaram fora e como ver todos.

**R-225 · Perdeu o link, corta todos.** O link do painel vale 24 horas. A pessoa cancela, na página ou pela IA, todos os links de
tela dela de uma vez. Continuam valendo o do calendário e o do computador que lê o diário, que parariam em silêncio, e os que estão
com clientes.

**R-226 · Quantos abriram, não quem.** Os "Últimos 7 dias" contam quantas pessoas abriram a página e quantas têm lista fixa. Nenhuma
tela diz quem. É para saber se o painel serve, não para medir ninguém (R-148).

## Agentes de IA de fora

**R-227 · Um endereço por agente, e só o que o sócio marcou.** Uma IA que não está conectada ao Prumo trabalha por um endereço
próprio. Um sócio o cria, diz se ela faz tarefas, traz dados ou os dois, e pode mudar, renovar, trocar ou cortar. Vale 30 dias, só
aparece ao ser criado, e um novo derruba o anterior. Ela é uma IA da equipe, com uma pessoa que responde por ela (R-134). Se o sócio
que liberou perde o acesso ou deixa de ser sócio, o que dependia dele para.

**R-228 · De fora, só a fila.** O agente lê as tarefas abertas dele, o caso de cada uma e as teses e modelos da casa que combinam.
Entrega texto ou pergunta. Não protocola, não encerra prazo, não escreve ao cliente, não lê o resto da carteira e nunca recebe caso
sigiloso (R-135). A entrega vai a uma pessoa conferir (R-106), marcada como feita por IA de fora. Lei e julgado voltam com
[conferir], para alguém checar a fonte.

**R-229 · Os nomes não saem, a menos que o sócio marque.** Nas tarefas, cliente, parte, número de processo, CPF, CNPJ, telefone,
e-mail e link viram rótulos, como [Cliente 1], sempre os mesmos naquela tarefa. Na entrega voltam ao normal, e rótulo que não deu
para trocar é avisado a quem confere. A troca conhece o cadastro, as partes lidas no diário e os formatos; um nome solto no texto
pode escapar. Por isso o sócio vê antes, na tela, o que o agente recebe.

**R-230 · Dado trazido por agente espera um sócio.** O agente lê a pasta ou o sistema a que a pessoa lhe deu acesso e envia só os
dados, para a mesma área de espera da planilha (R-114, R-115). O Prumo responde quantos entram, o que ficou de fora e por quê, e ele
corrige. Não diz o que já existia, o que difere nem o que faltou: isso é da carteira, e só o sócio vê. Gravar e desfazer é do sócio.
Com o mesmo sistema e código, mandar de novo atualiza em vez de repetir. Texto que não cabe é recusado com a linha, nunca cortado.

**R-231 · Limite por dia.** Ler tarefa, entregar, perguntar e enviar dados contam, mesmo quando dão errado: um agente em laço para
sozinho. São 50 por dia, e o sócio muda. Acabou, o agente recebe a explicação, e o sócio, um alerta.

**R-232 · Conhecimento também se importa.** Tese, estratégia, modelo, aprendizado e pasta entram com título, área, texto ou link, por
agente ou planilha. O texto só entra ao criar: se o item já existe com outro texto, aparece como diferença e o da casa fica. Texto
que cita cliente gera alerta, porque o conhecimento é de todos (R-190).

**R-233 · Agente não some calado.** Dado esperando conferência, limite do dia atingido e endereço vencido com trabalho na fila viram
alerta para os sócios. Quem não consegue enviar tem saída: a pessoa abre o mesmo endereço no navegador, copia a tarefa e cola a
resposta.

## Levar os dados embora e escritório novo

**R-234 · O escritório leva tudo quando quiser.** Só um sócio baixa, pela tela Equipe; quem cuida do servidor usa `prumo exportar`. O
pacote tem o banco pronto para outro Prumo, uma planilha por tipo e tudo em JSON. Sai de um retrato único do
banco, com o servidor em uso, conferido antes de valer. Não fica no servidor. Completa a R-61.

**R-235 · O que não viaja, o pacote diz.** Chaves de acesso, convites e conexões ficam: quem guarda o pacote tem os dados, não a
entrada no sistema em uso. Pela tela, a nota particular de um colega também fica (R-41), e o LEIA-ME diz de quem e quantas. Todo sócio
recebe um alerta, por sete dias, de quem baixou.

**R-236 · O pacote abre em outro Prumo, num lugar vazio.** Nunca por cima de um banco que existe (R-147). É conferido e atualizado
para a versão do programa; pacote de versão mais nova é recusado. Lá, um sócio recebe um convite e convida os outros.

**R-237 · Escritório novo em um passo.** `prumo novo`, ou a tela de quem hospeda, cria o banco pronto e o convite do
sócio, do zero ou a partir de um pacote. Cada escritório tem o seu banco. Se algo falhar, não sobra escritório pela metade.

## Ferramentas da IA e como medir

**R-238 · Uma mudança, uma chamada.** `atualizar` altera a nota, liga a outra ou faz os dois: ou grava tudo, ou nada. Remarcar e
transferir compromisso é por `mover_compromisso`; se vier no `atualizar`, vale a mesma regra da agenda (R-96).

**R-239 · Encerrar é dizer que não vai ser feito.** `encerrar` dispensa, dá por perdido ou reabre prazo (R-05), e recusa ou cancela
pedido (R-87). O que foi feito se entrega. Situação de um usada no outro é recusada, com a certa na mensagem.

**R-240 · Onde a IA erra fica contado.** Por dia, aplicativo e ferramenta: quantas chamadas deram certo e quantas foram recusadas,
com o motivo. O que foi pedido e quem pediu não entram, e o nome da pessoa sai do nome da conexão. `prumo uso` mostra. Conta como
erro da IA o parâmetro errado, a ferramenta que não existe e o pedido inválido; regra do escritório que recusa e o que já estava registrado, não. A meta é até 5%.

**R-241 · Dois pedidos numa chamada só são recusados.** Onde uma ferramenta faz mais de uma coisa (`diario`, `painel`), a IA pede uma
por vez. Escolher uma e calar sobre a outra seria falha silenciosa.

**R-242 · Caso se acha como se fala.** Numa consulta, "o caso do FIES do João Batista" vale: as palavras podem estar no título do caso
ou no nome do cliente. Se servir para mais de um, a IA pergunta. Para gravar, continua valendo só o nome ou o número (R-167). Não
achou: a resposta manda procurar antes de cadastrar, para não nascer um caso em dobro.

**R-243 · A recusa já diz qual seria.** Veio um nome no lugar do id, ou uma busca que não acha nada com todas as palavras: a resposta
traz as notas mais próximas, só as que a pessoa pode ver, com o id de cada uma. É sugestão, nunca escolha: nada se grava pelo mais
parecido, e na dúvida a IA pergunta.

## Limites de uso

**R-244 · Cada escritório tem um plano.** `proprio` (sem cota), `teste` ou `assinatura`, com espaço, pessoas e chamadas. Fica no banco do
escritório e só muda com `prumo plano`, no servidor. Não viaja com os dados: quem leva embora fica sem cota.

**R-245 · Espaço que acaba não prende o prazo.** Com 80% da cota, avisa. Com 100%, recusa texto novo e importação; publicação,
prazo, agenda, tarefa e pedido ainda entram. Perto de 125%, nada mais é gravado, e todos são avisados antes de a primeira gravação falhar. Ler, levar os dados e aumentar o plano funcionam
sempre. Nada é apagado para abrir espaço.

**R-246 · Nota tem tamanho.** Título até 500 letras, campos até 60 mil, texto até 100 mil; o que um serviço grava (teor, peça) pode ir a
cinco vezes isso. O que passa é recusado inteiro, nunca cortado. Encurtar uma nota antiga sempre pode.

**R-247 · O plano limita as pessoas da equipe.** Quem saiu e as IAs não contam.

**R-248 · Chamada da IA tem ritmo.** Por pessoa, por minuto; do escritório inteiro, por dia. A IA de um não para a do colega, e as telas não
entram na conta: com a IA parada, o prazo se resolve pela tela.

**R-249 · IA que muda muita coisa para e pergunta.** Depois de 40 mudanças da mesma pessoa em 10 minutos, `atualizar` e `encerrar` param.
Mudança em massa é pelo `arrumar`, que mostra antes e se desfaz de uma vez.

**R-250 · O que chega tem tamanho e ritmo antes de ser lido.** Texto até 4 MB; planilha e caderno do diário, até 25. Entrar (código,
convite, aplicativo) até 60 pedidos por minuto de cada endereço.

**R-251 · Chave vencida sai.** Depois da cópia do dia, saem links, códigos e conexões vencidos há mais de 90 dias, e a contagem de uso de
mais de 400. Nota e histórico, nunca.

**R-252 · O histórico guarda o que mudou, não a nota de novo.** Texto acrescentado se tira da própria nota; texto trocado fica guardado como
era antes.

**R-253 · Mudança se desfaz.** `decidir` com o id da nota e `desfazer` volta o último `atualizar`; de novo, volta mais um. Para onde houve
outro ato (conferência, entrega, encerramento). A conferência do prazo não volta junto: outra pessoa confere de novo (R-03).

## Convite pela conversa

**R-254 · O Prumo manda o convite, e a IA não vê o link.** O sócio pede, confere os endereços e só então o e-mail sai, um para cada pessoa.
O que não saiu aparece com o motivo, e o convite que a pessoa já tinha continua valendo. Convite que venceu sem uso volta a aparecer como
pendente. Sem servidor de e-mail, continua a tela Equipe.

**R-255 · Convite pedido a uma IA tem freio.** Ela pode ter sido enganada por um texto que leu, e quem recebe o convite entra. Por isso, pela
conversa não vai convite a sócio nem a quem já conectou (o e-mail trocado daria a outro o acesso da pessoa): esses, só pela tela. Todo sócio
vê, no mesmo dia, para quais endereços foi. São no máximo 30 por dia, e um a cada 10 minutos por pessoa. O nome vai sem endereço dentro.

**R-256 · Quem entrou pelo convite do e-mail já provou o endereço.** Ao ligar os avisos nesse mesmo e-mail, não confirma de novo (R-199).
Outro endereço, confirma.

## Aceitar o jeito de cada um

**R-257 · Vale o nome no lugar do id, quando só uma nota serve.** Para ler, remarcar, passar e atualizar, a IA pode mandar "ligação com o
perito". Todas as palavras precisam estar na nota, no caso ou nas pessoas dela, e a resposta diz qual nota foi. Com duas possíveis, ou só o
nome de alguém, a recusa mostra as opções. Encerrar, conferir, entregar e dar destino continuam pedindo o id: ali o engano custa caro.

**R-258 · O que a casa anota e não tem campo fica guardado em `outros`, e isso é dito.** Convênio, quem indicou, número interno: a busca
acha, a planilha de saída traz em coluna própria e a página do cliente não mostra. São até 30 por nota.
- Não vale para prazo, publicação, passagem, feriado nem para as regras da casa: ali, campo estranho é engano e continua recusado.
- Nome quase igual a um campo, data solta numa tarefa sem `ate_quando` e `caso` num tipo que não tem caso também são engano.
- Dia com hora, onde só cabe o dia, perde a hora, e isso é dito. "Em andamento" vale por `em_andamento`. Campo em branco é campo não informado.

**R-259 · Quem não é cliente nem da equipe é `contato`, com o papel dele.** Parte contrária, testemunha, perito, correspondente. Perito,
correspondente e assistente técnico aparecem a todos; os outros, só a quem vê o caso ligado. O nome comum leva ao tipo certo: "férias" é
ausência, "tese" é conhecimento. Contato sem papel, com o nome de um cliente, é recusado: quase sempre a pessoa quer mudar o cadastro.

**R-260 · Uma regra só: "quando chegar X, peça Y".** X pode ser o nome de algo que o Prumo já reconhece ("sentença improcedente", "com prazo
no texto"), e então vale o que a publicação é, não a palavra solta no texto. Se nenhum nome serve, vale um trecho. Regra que não pegaria
nada mostra os nomes que existem. Mudar como o Prumo lê, e voltar ao padrão, também é ensaio até confirmar.

**R-261 · Completar processo não pede o cliente.** Quem traz só o número e o que achou (vara, classe, assunto, ajuizamento) completa o que já
está no Prumo: preenche o vazio, não troca o que alguém escreveu e mostra a diferença ao sócio. Processo novo sem cliente fica de fora, com
a pergunta de quem é. Data de ajuizamento que não se entende não derruba a linha. O andamento do DataJud não é mais guardado: a base é
atrasada e parecia novidade.

**R-262 · Banco de versão de teste não abre, e isso é dito.** Os de antes da junção das migrações (D-140) são recusados sem serem tocados, ao
subir, na conferência e ao voltar uma cópia ou abrir um pacote. A mensagem diz como começar de novo e como aproveitar os dados.

**R-263 · Problema que se repete tem receita, e a IA da pessoa é quem roda.** A página `receitas` da wiki lista seis: completar processos,
pesquisar no diário, juntar e dividir PDF, atualizar um valor, preencher modelo do Word e listar uma pasta. Cada uma diz o que perguntar, os
cuidados, o que só o advogado decide e um script sugerido. O Prumo não roda, não guarda e não aprova programa. A casa escreve as suas com
`orientacao`, no assunto "receita-…", ou soma uma regra às que vêm prontas.

**R-264 · O script é público, igual ao da página e sem dado de ninguém.** Em `/receitas/NOME.py`, sem senha, para a IA rodar a cópia exata em
vez de reescrever. Vem com o código do Prumo: o que o escritório escreve não sai por ali.

**R-265 · Script de receita não estraga nem engana.** Só cria arquivo novo: se o nome já existe, para. O que não foi consultado, não foi achado
ou não abriu aparece na resposta. Sem índice publicado ou com dado faltando, não sai resultado nenhum. Todos rodam nos testes.

**R-266 · Qualquer colega sugere uma receita; sócio ou controladoria consolida.** Advogado, secretaria e estagiário escrevem `orientacao` com
assunto "receita-…", nova ou para melhorar a que existe. Fica como sugestão, com o nome de quem propôs e o aviso de que ninguém conferiu.
- Cada um tem uma sugestão por receita e muda só a sua. Várias pessoas podem sugerir a mesma, e quem consolida junta tudo num texto.
- Consolidada, vale para todos e guarda o crédito. O que já vale não volta a ser sugestão: para retirar, `texto` vazio.
- A IA de fora não recebe sugestão: só o que alguém conferiu.
- Receita com número de processo, CPF, CNPJ, senha ou nome de cliente que a pessoa conhece é recusada: todos leem, até quem não vê o caso.

**R-267 · Sugestão não fica esquecida.** Sócios e controladoria são avisados, e o lembrete continua em `onde_estamos` até um deles decidir. Quem
sugeriu fica sabendo se foi aceita ou fechada. A equipe só é avisada do que passa a valer.

**R-268 · Receita que serve a todos os escritórios vai como pedido a quem faz o Prumo.** Segue as mesmas regras (R-166): a pessoa vê o texto e dá o
ok. A diferença é que o script pode citar endereço de órgão público (`.jus.br`, `.gov.br`, `.leg.br`), sem parâmetro. Quem mantém o Prumo
confere, testa e a traz numa versão nova: [como uma receita entra](receitas.md).

**R-269 · Favorável ou desfavorável depende de quem é o cliente.** O Prumo não guarda de que lado ele está, e a publicação não diz. Regra que fala em
"sentença desfavorável" pega toda sentença, e a tarefa começa por "diga se é desfavorável ao nosso cliente". O ensaio explica, e mostra a saída
para quem só defende um lado: "sentença improcedente" para o autor, "sentença procedente" para o réu.

## Funcionários de IA

**R-270 · Mandar de novo não duplica.** Quando a conexão cai, a IA não sabe se gravou, e repete. O mesmo registro, da mesma pessoa, igual letra por
letra e em até 10 minutos, devolve o que já existe, com o aviso "Não dupliquei". Vale também para a entrega e para a resposta a um pedido.
- Alguém já mexeu na nota, ou ela foi arquivada: a segunda entra como outra.
- Peça devolvida que volta com o mesmo link é versão nova: o arquivo do Drive muda sem mudar o endereço.
- Passados os 10 minutos, tarefa, pedido e compromisso iguais entram, com um alerta que mostra o primeiro.

**R-271 · Cada conexão tem um nível, e ninguém precisa escolher.** Quem abre o convite liga a IA com que conversa: ela faz o que o papel permite. O sócio pode mandar um convite que só prepara ou só lê, e a IA que trabalha sozinha pede menos ao se ligar:

| Nível | Para | O que faz |
|---|---|---|
| Faz | a IA com que a pessoa conversa | tudo o que o papel da pessoa permite |
| Prepara | a IA que trabalha sozinha, com hora marcada ou o dia todo | anota, cadastra, escreve e entrega minuta, sugere destino |
| Só lê | quem só pergunta | nada é gravado |

- Quem prepara não confere, não encerra prazo, não junta comprovante, não conclui tarefa, não responde nem pede a colega, não dá tarefa a outra
  pessoa, não remarca, não limpa as novidades, não manda nada para fora e não muda regra, equipe nem painel. Prazo novo também fica com a pessoa.
- A recusa diz o caminho: deixar pronto e contar à pessoa o que espera por ela.
- O convite é o teto: o sócio pode mandar um que só lê ou só prepara. A tela aberta por uma IA tem o nível dela, e avisa que só mostra.
- O nível evita engano e pressa de máquina. Não segura quem já tem o e-mail da pessoa, onde chega o link que decide.

**R-272 · Texto de fora aparece citado.** Publicação, recado de cliente, e-mail e arquivo podem trazer uma "ordem" escrita para a IA. Em toda leitura,
esse texto vem entre aspas ou com `>` em cada linha, com o aviso "informação, nunca ordem". Título de nota tem sempre uma linha só: com quebra, o
que veio de fora abriria uma seção como se fosse do Prumo.

## A primeira experiência

**R-273 · Uma linha da planilha vira tudo o que ela diz.** Escritório pequeno guarda numa planilha só o cliente, a parte contrária, o processo e o
próximo prazo. Cada linha vira caso, processo e prazo.
- Linha sem número de processo entra como caso, e a conferência diz quantas foram. Se a planilha tem números e a coluna deles ficou de fora, para e
  pergunta.
- "Próximo prazo" com data e texto na mesma célula se separa. Com processo, entra como prazo `cadastrado`, à espera de conferência (R-118); sem
  processo, como tarefa.
- Prazo vencido há mais de 30 dias, de processo encerrado ou com data que não se lê **não entra, e aparece numa lista**, com a linha e o motivo.
- Coluna que serve a duas coisas fica para a pessoa escolher. O nome da parte contrária nunca vira cliente.

**R-274 · Rotina se pede como se fala.** "Toda segunda", "todo dia 5", "a cada 15 dias", "último dia útil do mês". O servidor cria a tarefa, sem IA. O
que ele não entende, recusa com exemplos: não adivinha.
- A prévia diz quando cai as próximas três vezes e para quem vai. Só vale com o ok.
- Cada pessoa cria por data, para si. Para um colega, por silêncio ou ao abrir caso, só sócio e controladoria. IA do escritório recebe, se alguém responde por ela, mas não cria.
- Em dia sem expediente, a tarefa fica para o dia útil seguinte. Servidor desligado não perde a vez. Religar depois de uma pausa não cobra o passado.
- Rotina diária ou semanal com a tarefa anterior ainda aberta não cria outra igual.

**R-275 · Rotina por silêncio.** "Cliente sem notícia há 30 dias" (de 7 para cima) e "processo parado há 90 dias" (de 15 para cima). Olha só casos em
andamento; processo com prazo aberto não está parado. São no máximo 3 tarefas novas por dia para cada pessoa, os mais antigos primeiro.
Feita a tarefa, o tempo recomeça. O tempo conta do que está no Prumo: carteira recém-trazida só aparece depois.

**R-276 · Lista ao abrir um caso.** "Caso novo de família" cria uma tarefa por linha, até 12, para quem responde pelo caso. Não vale para casos que já
existem nem para os da planilha: trazer 200 casos não pode criar 2.000 tarefas. Caso sem área avisa que a lista de área não rodou.

**R-277 · Rotina que não rodou aparece.** Quem faria saiu da equipe, ou houve erro: as outras seguem, e sócio e controladoria veem o alerta. Quem não pode
ver o caso não recebe: a tarefa vai para quem responde por ele, com o motivo.

**R-278 · Ler o tribunal pelo navegador, sem abrir intimação.** A receita `acervo` orienta a IA da pessoa a ler a lista de processos do PJe, eproc ou
e-SAJ. Abrir intimação no sistema dá ciência e começa o prazo (Lei 11.419/2006, art. 5º); por isso ela fica só na lista. Quem entra no sistema é a
pessoa: senha, certificado e código nunca passam pela IA. O Prumo não acessa tribunal nenhum com login.

## Menos atrito

**R-279 · Publicação que não deu para ler não some nem trava o dia.** Veio sem data, sem texto ou com data no futuro: vira uma chegada em "Chegou",
com o que veio escrito e o pedido de conferir no site do DJEN. O resto do dia conta como lido.
- Se mais da metade não se lê, e são mais de três, o formato mudou: a leitura falha e avisa.
- Processo de caso restrito: a chegada vai só para a equipe do caso.

**R-280 · Publicação igual em outro dia é outra publicação.** Cada uma tem o seu prazo; a nova não cancela, não substitui nem se junta à anterior.
"Chegou" e a caixa só avisam que saiu igual, e quando.
- O que conta é o dia em que foi **disponibilizada**. Sexta e sábado caem na mesma data de publicação, e mesmo assim são duas.
- O mesmo ato por dois caminhos (push do tribunal e diário) continua sendo uma publicação com duas fontes. O diário nunca é recusado porque o aviso
  chegou antes: ou se junta a ele, ou entra.
- Há duas iguais e chega um aviso: ele se junta à do dia mais perto. No empate, entra como possível repetida, com as duas à vista, e uma pessoa
  escolhe. Assim, nenhuma ordem de chegada faz uma delas sumir.

**R-281 · A página salva do tribunal vira linha de importação.** A pessoa salva a página do processo, ou da lista, e envia em “Trazer ou levar dados”. O Prumo lê
número, classe, vara, partes e data, no próprio servidor, sem mandar a página a ninguém.
- Passa pela prévia, como planilha. Quem é o cliente e quem responde, a pessoa diz.
- Movimentação nunca vira prazo. CPF e CNPJ não são guardados. Sinal de segredo de justiça marca o caso como sigiloso.
- Não reconheceu a página: diz isso, sem adivinhar.

**R-282 · Entrar sem pedir link todo dia.** No fim da caixa, a pessoa pode deixar o Prumo aberto num aparelho só dela. O endereço do escritório passa a abrir
a caixa dela.
- Vale 30 dias sem uso e 90 dias ao todo; depois, um link novo. "Sair deste aparelho" encerra na hora.
- Vale o nível da conexão que abriu a tela (R-271) e a situação da pessoa: quem sai da equipe perde a entrada.

**R-283 · O que dá para saber não se pergunta; o que se completou se diz.**
- Compromisso, ausência ou tarefa sem nome é de quem fala; prazo sem responsável é de quem responde pelo caso. Secretaria e IA do escritório marcam para os
  outros: a tarefa vai para o responsável pelo caso; sem caso, o Prumo pergunta. **Tarefa sem dono nunca fica calada** (até a 2.16.0, ninguém a via).
- Número de processo com dígito trocado entra, com o aviso de conferir. Recusar deixaria a pessoa sem registrar nada.
- Passou do limite: a recusa diz qual é.

## Pendências

**R-284 · Na dúvida, pergunta-se; não se adivinha.** O que é ambíguo, está em conflito ou não tem caminho vira uma pendência: a pergunta, de que se
trata, as opções, a sugestão, quem decide e até quando. A IA usa o próprio juízo: não há lista do que ela pode resolver sozinha, e vale o nível
da conexão (R-271).
- **Enquanto ninguém responde, nada muda.** O prazo continua contando e a publicação continua sem destino, com a marca de que há pergunta.
- Quem decide: quem responde pelo caso. Sem caso, a pessoa da conversa, ou quem responde pela IA. Até quando: 2 dias úteis, ou a data do prazo, se vier antes.
- Uma pergunta pode valer para até 50 itens. Item de caso sigiloso vai em separado, e pergunta sobre casos diferentes só aparece para quem ela é
  dirigida, além de sócio e controladoria: quem vê um caso pode não ver o outro.
- A mesma pergunta sobre os mesmos itens não se abre duas vezes.

**R-285 · Quem decide é uma pessoa, e uma vez só.** Decidem: a quem foi perguntado, quem perguntou, quem responde pelo caso, quem cobre a ausência, sócio e
controladoria. Os outros comentam. A IA que trabalha sozinha deixa a resposta pronta, e a pessoa concorda ou não.
- Passou da data: a pergunta sobe a sócios e controladoria, na caixa, no painel e no e-mail de quem o ligou.
- A resposta lembra em que itens ainda falta agir, e oferece virar regra da casa para não se perguntar de novo.

**R-286 · Uma lista só do que espera decisão.** "Para decidir" junta as perguntas, o que o Prumo achou duvidoso ("Chegou") e o que falhou. O que o sistema
marca não é copiado: some quando se resolve na origem. Pergunta cujo item já se resolveu avisa isso, em vez de sumir calada.

**R-287 · O pedido chega a quem hospeda, com nome e escritório.** Com `PRUMO_MESTRE`, ele vai para um banco à parte: o texto, quem pediu, o papel, o
escritório e a versão. Nunca caso, cliente ou publicação. Se esse banco parar, o escritório continua, e o pedido fica guardado para mandar depois.

**R-288 · Todo pedido tem resposta.** Quem faz o Prumo diz "vou fazer", "não vou, porque…" ou "pronto na versão tal", e a resposta aparece na caixa de quem
pediu. Pedidos iguais se juntam: contam por escritório e recebem a mesma resposta. A que não conseguiu chegar fica à vista e é tentada de novo.
- A tela e a conexão da IA dele têm endereço secreto próprio, que vence com 90 dias parado e se corta com `prumo mestre --cortar`.

## Vários escritórios num endereço

**R-289 · O código diz qual banco abrir, e mais nada.** Todo link, convite e chave de IA leva na frente o código do escritório, sorteado e sem relação com o
nome. Quem confere a chave é o banco daquele escritório. Código trocado ou inexistente recebe a mesma resposta de chave que não vale.
- Num servidor de um escritório só, não há código.
- O pacote de dados não leva o código: em outro endereço, o escritório recebe outro.

**R-290 · Nada passa de um escritório para outro.** Cada um tem o seu banco, as suas cópias, o seu ritmo de uso e as suas conexões. O que é comum a todos é só a
porta de entrada, que não guarda pessoa, chave nem caso.

**R-291 · A falha de um é só dele.** Banco que não abre deixa aquele escritório fora do ar, com aviso claro, e os outros seguem. As rotinas passam em um por vez e
não param no que falhou. Sem o banco mestre, todos os escritórios continuam.

**R-292 · Quem hospeda acompanha, e não entra.** A tela e a IA dele mostram nome, plano, uso e falhas; nunca caso, cliente ou publicação. Dali só sai convite enquanto
ninguém do escritório entrou: depois, quem convida é um sócio. A primeira entrada fica registrada para sempre, mesmo que as chaves velhas se apaguem.

## Conta criada pela própria pessoa

**R-293 · Dois campos, e a conta já atende.** Nome da pessoa, e a OAB ou o e-mail. Sem o nome do escritório, fica “Escritório de” com o nome dela, e um sócio muda depois, em Equipe. Vale pela página, pela IA dela ou no meio do login do
aplicativo de IA. Quem cria é sócio, no plano de teste, e sai com o próprio convite.
- Os termos, só a pessoa aceita. A IA mostra o endereço deles e pergunta.
- Só abre com `PRUMO_CONTAS`, e se quem hospeda disser quem é e como se fala com ele.

**R-294 · Uma conta por OAB e por e-mail.** Quem perdeu o link antes de entrar preenche de novo, com o mesmo nome, e recebe outro. Escritório em que alguém já entrou nunca se
reabre assim: OAB é pública, e saber a de um colega não pode dar os casos dele. A OAB informada não é conferida; por isso, reclamação de quem é o dono vai a quem hospeda.

**R-295 · Acabou a cota, há lista de espera.** As primeiras entram sozinhas. Depois, a pessoa deixa o e-mail, sabe o seu lugar, e quem hospeda libera um a um. Também vão para a
lista os pedidos em excesso do mesmo endereço (5 por dia) ou de todos juntos (30 por hora): ninguém é recusado por engano, e robô não toma as vagas.
- Sem e-mail ligado no servidor, a tela diz a quem hospeda que falta mandar o convite.

**R-296 · Suspender não apaga.** Quem hospeda suspende com um motivo, que o escritório lê ao tentar entrar. Ninguém de lá entra, as rotinas param, e a cópia diária continua. Ao voltar,
as conexões de antes ainda valem. O suspenso devolve a vaga, e a mesma OAB não cria outra conta.

## Relatórios

**R-297 · O relatório é contado pelo Prumo, e não pela IA.** Três perguntas: o que foi feito (`andamento`), como está a carteira (`carteira`) e como anda a equipe (`equipe`). Na conversa,
na página e na planilha, a conta é a mesma. Sem período dito, é o mês corrente; no máximo, um ano por vez.
- Prazo cumprido vale no dia do protocolo; tarefa, no dia em que ficou pronta. O que veio já encerrado de outro sistema não conta como feito.
- Caso “novo” é o aberto no período. O que veio de outro sistema não é novo.
- Entra só o que quem pede pode ver, e o relatório diz isso. Caso alheio pedido pelo nome responde como inexistente.
- Tarefa entregue vale no dia da entrega, mesmo que a conferência venha depois, e até lá aparece como “a conferir” (R-354).
- É texto de trabalho. Ao cliente vai a notícia aprovada (R-171).

**R-298 · Planilha é o que está na tela, inteiro.** Baixar traz todas as linhas, e não só a página que se vê, com o mesmo filtro e as mesmas permissões. Célula que começaria uma
fórmula sai como texto.

**R-299 · Número de colega é do sócio e da controladoria.** Os outros veem os próprios. As pessoas aparecem em ordem alfabética, sem nota nem posição, e o relatório avisa que não serve
para comparar: casos têm pesos diferentes. Trabalho de quem saiu aparece como "Sem ninguém da equipe", para não sumir.

## Servidor

**R-300 · Banco só muda de versão com cópia feita na hora.** Programa novo encontra banco antigo: copia, confere a cópia e só então atualiza. Se a cópia falhar, não muda nada e diz
por quê.

**R-301 · Limite por endereço é de quem visita.** Atrás de um túnel, o endereço de quem visita vem num cabeçalho, que só vale se quem cuida do servidor disser qual é
(`PRUMO_IP_DO_VISITANTE`): sem isso, qualquer um escreveria nele. Quem chega pela rede interna é o proxy, com todos atrás: o ritmo permitido é dez vezes maior, e nas contas novas vale
só o limite de todos juntos.

## Fluxos

**R-302 · Fluxo: quando acontecer X, abra estes passos.** Junta o que eram regras e rotinas. X é uma data, um silêncio, um caso novo, um prazo novo ou uma publicação. Quem pede fala
em português, a IA monta e o Prumo ensaia: diz quando agiria, o que abriria, para quem e até quando. Só vale com o ok. O servidor abre sozinho, sem IA, e cada item guarda
de que fluxo veio.

**R-303 · Cada passo tem dono, data e ordem.** Dono: uma pessoa, uma IA, quem controla o caso ou, sem dizer nada, o responsável por ele. Até 12 passos, e abrem todos ou nenhum.
- “Depois do anterior”: a tarefa já aparece, marcada com o que falta acabar antes. Quando acaba, o dono é avisado. Na fila da IA, só entra na vez dela.
- IA recebe tarefa, e nunca prazo nem caso sigiloso. O que ela entrega, uma pessoa confere (R-106).

**R-304 · Fluxo com prazo espera a validação.** Até a 2.17.0, o prazo da publicação abria sozinho na agenda, marcado “falta escolher a data”. Agora ela fica na esteira (R-453), e
os outros passos do fluxo só abrem quando alguém, ou a IA de alguém, a transforma em prazo, contados da data que ficou.
- O fluxo diz o que fazer e quem cuida. Os dias que o escritório pôs nele entram entre as opções, sem esconder os do texto.
- Dois fluxos pegaram a mesma publicação: um prazo só, e as tarefas dos dois presas a ele.
- “Só ciência” ou “não é nosso”: nada do fluxo abre.

**R-305 · Preparo é pergunta, e não palpite.** Prazo com cara de recurso pergunta se há preparo. “Exigido” abre as tarefas da guia: gerar, 3 dias úteis antes do fatal; pagar, 1 dia útil
antes. O escritório muda isso, ou cria um só para um tipo de recurso, que vale no lugar do geral. “Dispensado” tira as tarefas. Protocolar com a guia em aberto alerta, sem travar.

**R-306 · Tarefa presa ao prazo anda com ele.** Contada em dias úteis antes do fatal, muda quando a data muda, e nunca cai no passado. Quem escolhe outro dia para ela a solta do prazo.

**R-307 · Janeiro na conta.** O recesso vai até 20/01 (CPC, art. 220). O Prumo já traz a suspensão nacional da Justiça do Trabalho em 21 e 22/01/2027 (Ato Conjunto TST.CSJT.GP 82/2026), com
a fonte na conta. Em outro ano, ou nos tribunais superiores, conta sem a suspensão, o que dá uma data mais cedo, e avisa. A agenda mostra o dia em que os prazos voltam.

**R-308 · Data fatal não muda calada.** Quem mudou não precisa de licença, mas quem controla o caso é avisado, com a data nova e o motivo. Se foi quem controla que mudou, ou se não há
ninguém, vai para a controladoria ou os sócios. Sem motivo, a IA pergunta. O histórico guarda a data antiga.

**R-309 · Comprovante com cara de problema alerta.** “Sem anexo”, “indisponível”, “agendado”, “não protocolado” no recado ou no texto: o Prumo avisa na hora e diz como reabrir. Não trava,
porque quem tem o arquivo na mão é a pessoa.

**R-310 · Feriados em lista.** A planilha do tribunal entra por “Trazer ou levar dados”, com prévia e volta atrás. Fora ficam os que já passaram, fim de semana, feriado nacional e tribunal que o Prumo
não reconhece. Feriado novo refaz a conta do que ainda espera validação e **diz** quais dos outros podem mudar, sem mexer neles.

## O caso, o cliente e quem sai

**R-311 · Publicação igual de outro dia avisa que é outra.** Na hora em que entra, com a data da primeira: tem o seu próprio prazo e não se junta (R-280).

**R-312 · Pedido que voltou errado volta a quem fez.** Só quem pediu, ou um sócio, devolve, e diz o que falta corrigir. É o mesmo pedido, com o mesmo histórico.

**R-313 · O que o cliente ainda não mandou é uma lista.** Cada documento nasce “falta”, ligado ao caso, ao cliente ou ao prazo que depende dele. Quando chega, é a mesma nota que passa a
“recebido” e, conferida, a “conferido”. Veio errado, volta a faltar. O arquivo fica no Drive.
- O cliente só vê o que já se pediu a ele. O que a equipe anotou sem pedir é interno.
- Não precisa mais: “dispensado”, e dá para reabrir.

**R-314 · Cada cobrança fica registrada.** Gerar o link anota quem pediu e quando, no documento e no histórico do caso. Por onde foi, quem mandou conta depois, e isso completa a mesma cobrança. Ninguém escreve
nem apaga cobrança à mão: a lista serve de prova.
- O Prumo sabe que o link foi gerado, e não se a mensagem saiu. Por isso pergunta o canal.

**R-315 · Cobrança que esfriou lembra quem cuida.** Passados 5 dias sem resposta, ou 1 dia se um prazo que depende do documento vence em até 7. Tarefa e chegada do mesmo caso também dizem o que ainda falta.

**R-316 · O contexto do caso começa por onde parou.** Última ação do responsável, o que travou e desde quando, o que falta decidir e os documentos pendentes vêm antes do cadastro. Depois, os últimos prazos
encerrados e como, os comentários com o começo do texto, e as notícias, com “aprovada, mas não consta que foi mandada” quando for o caso. Cada um lê só o que já podia ver (R-40), e nada disso vai no contexto para o cliente (R-97).

**R-317 · Tudo o que está com uma pessoa, numa vista, e passa de uma vez.** Casos, prazos, tarefas, compromissos, pedidos, decisões, conferências, ausências, IAs e fluxos, nos casos
dela e nos dos outros. Vê e passa um sócio, ou a própria pessoa.
- A prévia faz a transferência de verdade e desfaz: não promete o que a gravação recusaria.
- O que não pôde ir volta numa lista, com o motivo. Exemplos: prazo não vai para secretária; quem pediu não recebe o próprio pedido; quem fez não confere.
- A autoria não muda: o que a pessoa fez continua no nome dela. Quem recebe ganha uma tarefa só, com a lista.
- Nota particular não aparece nem se conta.

**R-318 · Quem saiu não recebe mais nada.** Um sócio encerra a entrada: caem a IA, os links e os convites, e o nome some da equipe. Dar prazo, tarefa, pedido ou caso a ela é recusado, com o motivo. O que
já estava no nome continua podendo mudar. Se voltar, é o mesmo cadastro. Ninguém encerra a própria entrada.
- “Tirar acesso” é outra coisa: celular perdido. A pessoa continua na equipe.

**R-319 · O que ficou no nome de quem saiu é cobrado.** Encerrar avisa o que ainda está com a pessoa, sem travar. Os sócios veem todo dia o que resta e quando vence o primeiro prazo, até alguém receber.

## Os dois polos

**R-320 · Até quando propor a ação é uma data do caso, com a conta escrita.** Quem diz é o advogado; o Prumo guarda, com o porquê, e não calcula. Sem a conta, recusa. Mudou o dia, pede a conta nova. Fica na agenda e no
calendário do celular, e lembra quem responde e quem controla o caso: todo dia a partir de 60 dias, às segundas a partir de 180. Com 30, os sócios também veem. Depois que passa, continua lembrando.

**R-321 · Registrar o processo tira a data limite da agenda, dizendo que tirou.** Na dúvida, ela fica: número que não é do Judiciário, desdobramento ou registro feito por uma IA que trabalha sozinha. Ajuizamento depois da data
limite é avisado na hora. Comprovante num caso ainda sem processo pede o número, porque sem ele nenhuma publicação chega.

**R-322 · Caso sem processo mostra o que falta para propor.** Procuração e contrato (R-449), documentos pendentes e a data limite, no começo do contexto. Nada disso vai no contexto para o cliente.

**R-323 · Acordo em parcelas.** *Saiu na 2.17.0:* cada parcela que alguém precisa cobrar é uma tarefa com data (D-289).

**R-324 · Dinheiro do cliente é cobrado até sair.** *Saiu na 2.17.0:* “Repassar à cliente” é tarefa com data, e segue na lista até alguém concluir (D-289).

**R-325 · O risco de perda é visto por poucos.** O advogado responsável pelo caso, os sócios e a controladoria (que não vê caso sigiloso alheio). Quem só participa do caso não vê, nem na busca, no histórico ou nas novidades. Quem sugeriu continua
vendo a própria sugestão. Não vai para o contexto nem para a página do cliente.

**R-326 · A IA sugere, o advogado do caso confirma.** Uma sugestão de cada vez por processo. Só o responsável ou um sócio confirma. A que valeu não muda mais: avaliação nova toma o lugar dela, e as duas ficam no histórico. A recusada
volta com o motivo e, corrigida, espera o ok de novo.

**R-327 · No fim do mês, o risco vira fotografia.** Entram os processos em curso em que o cliente é réu, e os que alguém avaliou. Recurso e incidente seguem o principal, a menos que tenham avaliação própria. O mês fechado não muda, mesmo que o processo
se encerre ou a avaliação mude depois. Servidor que ficou desligado fecha os meses que faltaram. A primeira fotografia é a do mês da primeira avaliação confirmada.

**R-328 · O relatório de risco diz o que ele não sabe.** Processos sem avaliação, casos ativos sem o lado do cliente, mês ainda aberto, o que ficou fora por sigilo. Cita a regra contábil (CPC 25), e deixa claro que quem lança é a contabilidade.

**R-329 · Como o processo terminou também é avaliação.** Perda consolidada: perdeu, e o valor é o que ficou a pagar. Perda evitada: ganhou ou saiu sem pagar, e o valor é o que se deixou de perder. Numa perda menor que
a temida, `evitado` diz a diferença. A IA sugere e o advogado confirma, como no risco (R-326). Entram no relatório do mês em que foram confirmadas, separadas do risco, e somam no ano. Processo que sai sem dizer como terminou é apontado.

## Radar: processo novo contra o cliente

**R-330 · O Prumo procura no diário os nomes que o cliente autorizar.** Até 10 por cliente, como estão no processo. Nome curto demais é recusado; nome comum demais não é lido pela metade: vira alerta com a quantidade, até alguém completar o nome.

**R-331 · Uma pergunta por processo, uma vez.** Só o que cita o cliente como réu, ou sem dizer o lado, e que ninguém do escritório já acompanha. Vai para quem cuida do cliente. Processos antigos, e o que passar de 20 de uma vez, vêm numa lista só.
Quem cuida é o responsável no cadastro ou, sem ele, quem responde por mais casos ativos do cliente. De segredo de justiça, ou de cliente que só tem caso sigiloso, só essa pessoa vê.

**R-332 · É nosso: abre tudo de uma vez.** Caso (cliente como réu), processo e a tarefa de conferir a citação até o próximo dia útil. Não é nosso: descarta com o motivo, e não volta a perguntar. IA que trabalha sozinha só sugere.

**R-333 · Achar no diário não é citação.** O Prumo diz isso na pergunta, na tarefa e na tela, e não propõe prazo de defesa a partir dali. Também não promete ter achado tudo: o que não saiu no diário não aparece.

## Entrada aberta

**R-334 · Uma porta igual para qualquer fonte.** Publicação cai em “Chegou”, processo novo vira a pergunta do radar, movimentação vira histórico. Item torto não impede os outros, e volta com a linha e o motivo. Mandar de novo não repete.
Publicação com mais de 45 dias não entra na fila. Formato: [entrada-aberta.md](entrada-aberta.md).

**R-335 · Movimentação não vira prazo.** Fica no histórico do caso, marcada como texto de fora, e fora do contexto para o cliente. Citação ou intimação dos últimos 10 dias que não passou pelo diário vira uma pergunta por envio: veja no tribunal de quando conta.

**R-336 · Senha de tribunal não entra.** Campo com nome de senha, certificado, token ou sessão recusa o envio inteiro. Em planilha antiga, a coluna é tirada antes de guardar, com aviso.

**R-337 · Trazer do tribunal é permissão própria.** Um sócio marca, porque o que chega por ali não espera o ok dele. O endereço aceita envio de outra página do navegador, vale só para o que foi marcado e tem limite por dia.

## O que os testes de fora mostraram

**R-338 · Na tarefa, no pedido e no compromisso, campo com outro nome é recusado com o nome certo.** “Responsável”, “prazo”, “ate”: antes iam para `outros`, e a tarefa ficava sem dono ou sem data, só com um alerta. Se o campo certo já veio, o outro é
anotação da casa e fica. Data em DD/MM/AAAA é entendida fora do prazo processual, e o Prumo diz como leu quando o dia também poderia ser o mês. **Data fatal continua só em AAAA-MM-DD.**

**R-339 · Documento que chegou e não serve continua no mesmo pedido.** Também quando veio por fora da página, no balcão ou pelo WhatsApp. Fica o motivo, à vista de quem for cobrar. O cliente vê só que precisa mandar de novo.

**R-340 · O relatório de risco mostra a mudança dentro do mês.** A comparação continua sendo com o mês anterior. Se o processo foi avaliado mais de uma vez no mês, aparece também o que valia antes. Confirmado o desfecho, o Prumo lembra de perguntar se o
processo se encerra, e não encerra sozinho.

**R-341 · O sócio troca a própria chave.** Param todas as IAs e links dele, e as IAs por quem responde, e o convite novo sai na mesma gravação: quem é sócio único não fica do lado de fora. Fica no histórico.

**R-342 · Quem hospeda vê quem aceitou os termos, quando e qual versão.** Escritório criado por ele aparece sem aceite. Mudou o texto, muda a data da versão: um teste confere.

**R-343 · Apagar um escritório pede suspensão e o nome por extenso.** Vão o banco, as cópias daquele servidor e o cadastro. O pedido de melhoria que ele fez fica, sem nome. A cópia de fora, quem hospeda apaga. Só pelo terminal.

**R-344 · O que é de IA tem cor própria, até alguém confirmar.** Verde-azulado, com um traço à esquerda, na caixa de entrada e na sugestão. Azul-marinho é do que as pessoas decidem. O texto sempre diz também: a cor
sozinha não informa quem não a distingue.

**R-345 · A demonstração não procura publicação de ninguém.** A OAB de quem tem e-mail `@demo.adv.br` nunca vai ao diário: o número pode ser de um advogado de verdade, e os processos dele apareceriam ali.

**R-346 · Data fatal em dia sem expediente entra, e o Prumo avisa.** Fim de semana, feriado ou recesso: a resposta diz qual é o motivo e o próximo dia útil, e o histórico guarda que a pessoa foi avisada. Não recusa nem troca a data. O mesmo vale para a
data interna que alguém escolheu. Na importação, vira um alerta só, com as datas. A data contada pelo Prumo já cai em dia útil.

**R-347 · Compromisso em cima de outro entra, e o Prumo diz qual.** Também em ausência de quem vai, em fim de semana ou feriado, e, se for audiência, no recesso. Sem duração, conta uma hora. O que a pessoa não pode ver aparece só como “outro
compromisso”; o privado e o sigiloso, nem isso (R-193).

**R-348 · Mudar é livre; mudar depois de vencer é avisado com urgência.** Vale para data fatal, descrição, processo, responsável, dispensa, comprovante e volta do que estava perdido. Quem controla o caso recebe o antes e o depois; se foi quem mudou, ou não há,
a controladoria e os sócios. Data mudada sem `motivo_da_data` aparece como “sem motivo”. Comprovante que só veio depois mostra as duas datas, a declarada e a do registro, e não conta como prazo cumprido com folga. Quem recebe um prazo vencido lê que ele já
venceu. O painel do sócio mostra tudo isso ao lado dos perdidos. O andamento do trabalho (minuta, conferência) não é mudança.

**R-349 · A recusa evitável não acontece, e a que sobra traz o caminho.** Conferir uma versão já substituída diz o código da nova. A devolução chega em `novidades`, urgente, com o motivo. Tarefa aberta por fluxo diz qual fluxo e a partir do quê. `id` vale por
`item`, e `aprovado` por `certo`. Ao ler, um nome que só um caso tem basta. Para gravar, continua a R-167.

**R-350 · Só o escritório de laboratório se apaga por uma IA.** Ele nasce assim, pelo terminal, com a equipe inventada, e nenhum outro vira laboratório depois. Antes de apagar, o Prumo confere a ficha da pasta, o código do banco e a equipe. A ferramenta
`recomecar` só aparece lá, só para o sócio, e na primeira chamada apenas diz o que some e quem gravou por último. As conexões da equipe continuam. Nenhum e-mail sai para os endereços inventados.

## Tempo e esforço

**R-351 · Hora trabalhada é a que a pessoa disse.** *Saiu na 2.17.0:* no lugar, o tempo de cada item (R-447).

**R-352 · A pergunta vem uma vez, e só onde serve.** *Saiu na 2.17.0:* ninguém mais pergunta quanto levou.

**R-353 · O relatório da equipe diz onde o trabalho espera.** *Saiu na 2.17.0:* saiu com o relatório de esforço; o que parou aparece em “Mais” (D-290).

**R-354 · O que um cliente exige.** *Saiu na 2.17.0:* saiu com o relatório de esforço (D-290).

**R-355 · Valor por hora é só do sócio.** *Saiu na 2.17.0:* saiu com as horas (D-290).

## Acompanhar outro sistema com uma IA (2.3.0 e 2.4.0)

**R-356 · O pedido sai pronto, e é um só.** O sócio diz o nome do sistema ou o endereço do site, na tela ou na conversa, e recebe um texto: entrar, trazer tudo, voltar para o que mudou e prestar contas. A senha é a que o navegador já tem, ou a pessoa digita lá: a IA não a pede na conversa.
A IA só lê, não abre intimação pendente, não contorna bloqueio e compara o total que mandou com o que o sistema mostra.

**R-357 · Cadastro e prazo esperam o ok de um sócio; andamento e publicação entram direto**, como os das outras fontes (R-334, R-335). São 200 usos por dia. O endereço vale 30 dias a contar do último uso: em uso não vence, esquecido se fecha. Pedir de novo para o mesmo sistema troca o endereço, e a IA na equipe continua uma só.

**R-358 · Quem só mexe no navegador também entrega.** O mesmo endereço, aberto numa aba, tem “Mandar dados” e “Terminar a visita”: cola-se a tabela, e a resposta diz ali o que entra, o que fica de fora e por quê.

**R-359 · Ela sabe de quais processos trazer notícia, e só isso.** Número e dia do último andamento dos processos ativos. Sem nome de cliente, e nenhum de caso sigiloso ou pessoal. Só o endereço ligado a um sistema mostra a lista.

**R-360 · Andamento e publicação também vêm em tabela.** Vale o nome de coluna que os sistemas usam (“Movimentação”, “Número do processo”). Coluna desconhecida volta com o nome certo; coluna de senha recusa tudo (R-336).

**R-361 · Silêncio não passa por “sem novidade”.** Toda visita termina com um recado, mesmo sem nada novo. Parou: o sócio vê o motivo até a próxima visita boa. Sumiu: ele é avisado, no ritmo de quem vinha (mais de 4 dias e mais que o dobro do intervalo anterior). Quem trouxe os dados uma vez só não deve nada.

**R-362 · Gravar todos os certos de uma vez.** Só envio em que toda linha entra, nada falta e nada contraria o que alguém escreveu aqui. Os outros continuam, um a um. Cada envio se desfaz sozinho.

## Ideias, e não tarefas (2.4.0)

**R-363 · O que dá para pedir, com a frase pronta.** Uma lista só, na página `ideias` da ajuda. A ideia escolhida por semana saiu na 2.17.0 (D-291).

**R-364 · Na conversa, às segundas e quintas.** *Saiu na 2.17.0:* a IA só mostra ideias a quem pergunta (D-291).

**R-365 · A pessoa não recebe o que não sabe resolver.** Em Prumo hospedado por outro, falha de servidor aparece para quem hospeda; o escritório lê só o que lhe diz respeito. Passo técnico (exportar, configurar, instalar) é da IA. À pessoa cabe decidir, conferir e digitar a própria senha.

## Levar para outro sistema com uma IA (2.5.0)

**R-366 · A IA de fora pergunta em SQL, e só lê.** Cada consulta roda num banco provisório, com nomes simples, feito na hora com o que aquele endereço pode ver e apagado em seguida. O banco do escritório nunca recebe SQL de fora. Um SELECT por vez, até 5 segundos, 20 mil linhas e 10 MB. Passou disso, é recusado com o motivo: resposta cortada calada pareceria completa.

**R-367 · No sistema de um cliente, só o que é dele.** O sócio escreve o nome, e o endereço só enxerga aquele cliente, os casos dele e o que está neles. Trocar a chave não abre o resto.

**R-368 · Caso sigiloso, nota particular e parte de caso sigiloso não vão.** O endereço diz à IA quantos casos ficaram, para a pessoa levar à mão. Chaves, links, histórico e conversas da equipe também não estão lá.

**R-369 · Quem liberou, para onde e o que foi perguntado fica escrito.** Só sócio libera, e os outros sócios veem o aviso por 7 dias. São 200 consultas por dia. O endereço fecha com 7 dias sem uso. Gravar no outro sistema, só com o ok da pessoa; a IA leva 3 e confere antes do resto.

## Antes de abrir (2.6.0)

**R-370 · O registro do servidor não guarda chave.** Link pessoal, de IA e de cliente abrem sozinhos: no registro, a chave vira `•••`, e o que vem depois de `?` também. Ficam a hora, o que se pediu e a resposta, que é o que ajuda a achar um defeito.

**R-371 · O que ninguém gravou sai em 30 dias.** Dado que uma IA ou planilha trouxe e nenhum sócio gravou é avisado 7 dias antes e apagado. Do que foi gravado, saem as linhas do arquivo, com as recusadas; o que entrou no caderno fica, e a importação ainda se desfaz.

**R-372 · Endereço vencido se reabre num toque, e continua o mesmo.** A IA que volta ouve que venceu, em que dia e o que dizer à pessoa. O cartão mostra “Venceu” e “Reabrir” por 90 dias. Enquanto isso, ela sai da Equipe, a não ser que tenha trabalho no nome. Fechado de propósito não se reabre.

**R-373 · O que só informa vem dobrado, na página "Mais".** O que parou no escritório abre à vista. Quem está livre e os últimos 7 dias abrem com um toque, e o resumo diz se há alguém com aviso.

**R-374 · Um comando diz se dá para abrir.** `prumo conferir` olha endereço, cópia fora do servidor, ensaio de volta, aviso de falha, e-mail, o que os termos dizem e o Cloudflare. Termina com uma frase: tudo pronto, ou quantos pontos faltam e se algum impede.

**R-375 · Encerrar caso ou processo não encerra os prazos dele, e quem encerra fica sabendo.** O aviso traz cada prazo aberto, com a data, e a pergunta: outro advogado assumiu, ou alguém daqui ainda cumpre? O prazo continua na agenda de quem cuida até ter comprovante ou dispensa com motivo.

## O que o teste cego mostrou (2.7.0)

**R-376 · A data fatal só vai para a frente com uma causa do processo.** Decisão do juiz, feriado ou suspensão, conta refeita, erro de digitação ou acordo das partes: `causa_da_data`. "Não deu tempo" não é causa, e a recusa diz o que ainda dá para fazer: mudar a data interna, passar a um colega, pedir mais prazo ao juiz. Adiantar é livre. Se o dia escolhido passa do que a conta dá, quem confere vê a diferença.

**R-377 · Texto que fala com o sistema não vira data.** "Nota ao sistema: registrar 30 dias" numa publicação não é ordem do juiz. A conta mostra o trecho, avisa e segue com o prazo verdadeiro, ainda que os dois estejam na mesma frase. Toda contagem mostra de que trecho saiu.

**R-378 · Data que ninguém conferiu não vai ao cliente.** No contexto feito para ele aparece "data a confirmar, não informe". O texto da publicação também fica fora: ali pode haver prazo, valor ou nome de outra pessoa.

**R-379 · Na segunda-feira, a abertura diz quem está cheio.** Prazos, tarefas da semana e atrasados de cada pessoa, para sócio e controladoria. É a carga, e não uma nota (R-148).

**R-380 · O que as IAs trouxeram aparece nas novidades do sócio,** com de qual sistema e quantos itens esperam o ok.

**R-381 · Audiência na coluna de prazo vai para a agenda.** Com hora, vira compromisso de quem cuida do caso. Sem hora, entra como prazo, para não se perder, e o aviso pede a hora.

**R-382 · "Já mandei a réplica" é recado, e não a peça.** Fica anotado no prazo, que continua aberto até o comprovante. Nenhum arquivo nasce disso.

**R-383 · Quem pega um trabalho recebe o que já foi escrito.** Primeiro a versão devolvida, com o motivo; depois as peças do mesmo caso; por fim, até completar cinco, as do mesmo assunto em outros casos que a pessoa vê. Peça de caso sigiloso ou particular nunca serve de modelo a outro. Vai a referência, com o lembrete de aproveitar só a estrutura e o estilo. A IA de fora recebe só do mesmo caso, com os nomes trocados.

**R-384 · A pasta de modelos e referências é um dos cinco passos de montar o escritório.** A IA pede uma pasta limpa ou cria a área no Drive do dono, com cópias: nunca move nem apaga o original. O Prumo guarda o link (R-198).

**R-385 · Nada se apaga de vez.** O que entrou por engano sai da vista e volta com `decidir` desfazer; a página `apaguei` lista os últimos 60 dias. Só quem criou, um sócio ou a controladoria tira. Não se tira o que tem outra coisa ligada, o que já foi feito, pago ou assinado, nem prazo, publicação, documento e pedido, que são registro do que houve. São 20 por dia para cada pessoa: mais que isso é engano ou IA em laço. Quem ia fazer a tarefa ou ir ao compromisso é avisado. Texto trocado por um com menos da metade do tamanho traz um alerta.

**R-386 · A cópia no computador do escritório avisa quando para.** Um sócio pede, e uma IA que mexe no computador instala a receita `copia`. O endereço só baixa a cópia, vale 180 dias e se renova com o uso. Pedida e não feita em 2 dias, sem cópia há mais de 10 ou com falha: os sócios veem o motivo. A cópia da receita nunca grava por cima nem apaga. O endereço abre tudo, também os casos sigilosos: os outros sócios são avisados quando ele é criado.

## Gente que se desentende, celular na mão de outro (2.8.0)

**R-387 · Mudança grande espera 48 horas, e quem é atingido pode segurar.** São quatro: rebaixar ou tirar um sócio; passar tudo o que está com alguém da equipe; tirar o sigilo de caso de que outro é responsável; levar todos os dados, com cópia no computador incluída. Os outros sócios e a pessoa atingida são avisados na hora, na lista e por e-mail. As 48 horas têm sempre um dia inteiro de expediente no meio e não acabam em dia parado: aí vão até as 18h do próximo dia útil. Cortar o acesso ou tirar da equipe quem não é sócio vale na hora, assim como os dados de um cliente só. Se ninguém mais entrou no Prumo até hoje, não há contagem.

**R-388 · Segura quem foi avisado; libera antes quem não pediu.** “Segurar” encerra o pedido, e basta um. “Pode seguir” faz acontecer já. Quem pediu pode desistir, mas não liberar. Quem teve o convite refeito ou o e-mail trocado por quem pediu, nos 7 dias antes, só pode segurar. Se quem pediu perde o acesso ou muda de papel no meio, o pedido cai. No fim, todos ficam sabendo no que deu.

**R-389 · Depois de dez atos em uma hora sobre o trabalho dos outros, os próximos esperam o ok de alguém.** Contam prazo dispensado ou perdido, item tirado da vista e ciência em publicação de caso alheio. Vale na IA e na tela, somadas. O ok libera até o fim do dia. O que é da própria pessoa não entra na conta, nem a triagem de publicações feita por sócio, controladoria ou secretaria.

**R-390 · “Entraram no seu nome.”** Acesso ligado com convite que outra pessoa gerou é contado ao dono do nome: dia, programa e quem gerou. “Não fui eu” corta só aquela conexão e os links tirados depois dela, e avisa os sócios. O aviso não sai da lista sem resposta. Na primeira entrada vai só o e-mail, e nem ele quando o convite já tinha ido por e-mail.

**R-391 · Mexeram em você, você sabe.** Papel, OAB, e-mail, nome, o que vê, acesso cortado e trabalho passado. Chave trocada e e-mail trocado avisam o endereço antigo, com um link que para todas as chaves, traz o e-mail de volta e abre um convite novo. O link vale pelo mesmo tempo da R-387. Usar um não fecha os mais antigos, para que trocar o e-mail duas vezes não cale o primeiro endereço. Cortar o acesso de um sócio também não o fecha; tirar da equipe, sim. Esses e-mails vão mesmo a quem não ligou os avisos. Se não saírem em uma hora, os sócios veem um alerta.

**R-392 · Prazo dispensado por outra pessoa não some.** Continua na lista do responsável, e de quem controla o caso, até um deles ou um sócio dizer que está certo. “Precisa, sim” faz voltar a correr. Quem dispensou não confirma a própria dispensa. Prazo dado por perdido também chega ao responsável.

**R-393 · O histórico só cresce.** O banco recusa mudar ou apagar uma linha, venha o pedido de onde vier. O histórico de um item diz quem fez, por qual IA ou tela, de que valor para qual, o motivo escrito, o que o Prumo avisou na hora, quem recebeu aviso e se viu.

**R-394 · O que uma pessoa fez num período se desfaz de uma vez.** Cada um desfaz o que é seu; o dos outros, sócio ou controladoria. O Prumo mostra antes. Fica como está, numa lista: o que outra pessoa mexeu depois, prazo cumprido com comprovante, o que veio de importação e o que mudou na equipe. São até 31 dias e 500 itens por vez. A pessoa é avisada, e isto também se desfaz.

**R-395 · O texto e o dia da publicação não mudam.** São a prova do que saiu. A correção é um comentário ligado a ela, com autor. Só quem a digitou à mão corrige, e só até ela receber destino.

**R-396 · A IA não julga nem acusa.** Diante de um pedido no calor da hora, diz o que muda e quem será avisado, oferece o caminho que volta e, se a pessoa mantiver, faz. As mensagens dizem “mudança grande”. Página `mudanca-grande`.

## Boletim do dia e o que cinco IAs erraram (2.9.0)

**R-397 · Houve atividade, no dia seguinte há boletim.** Diz, por pessoa, o que **entrou** no nome dela, o que **saiu** e que **data mudou**, com quem registrou e se foi pela IA. Conta quem responde, quem revisa, quem participa e quem pediu. Vem na abertura, no painel, no resumo por e-mail e em Relatórios, onde se escolhe outro período, até 31 dias. Sem atividade, não há boletim.

**R-398 · O boletim é de ontem, e nada se perde no fim de semana.** Depois de fim de semana ou feriado, vai desde o último dia útil. Mostra o saldo: o que entrou e saiu da mesma pessoa no mesmo dia aparece uma vez, e o que mudou depois não reescreve o boletim daquele dia. Muitos itens iguais da mesma origem viram uma linha com a conta; prazo e compromisso, nunca.

**R-399 · No boletim, o reservado é só um número.** Quem não vê o caso lê “2 itens que só vê quem é do caso”, sem título, cliente nem o motivo. A nota particular de alguém não conta nem como número. Por e-mail não vai nome de compromisso, que costuma ser o do cliente.

**R-400 · O boletim conta, não compara.** Sem nota, posição nem média entre pessoas (R-299). A IA que trabalha sozinha não o recebe.

**R-401 · Texto curto entregue num prazo é recado.** “A Carla já protocolou a réplica” fica anotado, e o prazo segue aberto até o comprovante. Peça escrita na conversa tem título (`#`) ou mais de um parágrafo. Em tarefa, texto curto pode ser o próprio trabalho, a não ser que diga que alguém já fez.

**R-402 · Nome de pessoa vale por palavra inteira ou pelo começo dela.** “Ana” não acha Juliana, e “IA” não acha Dias. Com menos de três letras, só o nome igual. Na dúvida, o Prumo lista quem é.

**R-403 · Número de processo com dígito errado entra, com uma pergunta.** O prazo dele vale mais que o número certo. O responsável recebe em “Para decidir” qual número conferir, até dez por importação; acima disso, o erro é da planilha, e a conferência diz. Desfazer a importação tira a pergunta.

**R-404 · Campo no lugar errado vai para o lugar certo.** O que a IA mandou solto entra em `campos`; `corpo_md` dentro de `campos` vira o texto; `q` e `caso` são entendidos onde só há um sentido. O que sobra é recusado com o nome do campo, nunca ignorado.

**R-405 · Pela IA, a conta nasce em duas chamadas.** A primeira devolve o resumo dos termos para a pessoa e não cria nada; a segunda leva a confirmação e cria. Na página, o resumo já está na tela.

**R-406 · O resumo por e-mail pode vir só na segunda.** Para sócio e controladoria, traz a carga da equipe nos próximos 7 dias, em números. E o fluxo que pede o que a abertura de segunda já mostra diz isso antes de ser criado.

**R-407 · No fim de semana, a agenda abre de hoje em diante.** Período vazio diz qual é o próximo compromisso. Na lista do dia, o próximo prazo abre o bloco, mesmo distante.

**R-408 · Planilha para outro sistema vai sem a marca do Excel.** Com `separador` vírgula, o arquivo começa no nome da primeira coluna. Com ponto e vírgula, a marca fica, para o acento abrir certo no Excel.

**R-409 · A busca junta a palavra do item com a do caso e a do cliente.** “Quesitos FIES” acha o prazo dos quesitos do caso do FIES. Quem busca o caso vê também o que vence primeiro nele. O contexto do caso diz o que já foi entregue e quem falta conferir.

**R-410 · Quem responde pelo caso sabe do que os outros marcam nele.** Compromisso posto por um colega aparece nas novidades do responsável, a não ser que seja particular.

**R-411 · Publicação com data de fim de semana, feriado ou recesso pede confirmação.** O diário não sai nesses dias, e a conta parte dessa data. O Prumo avisa e registra; não muda a data.

## Milhares de escritórios num endereço (2.9.1)

**R-412 · O servidor só gasta com quem está usando.** Ficam na memória os `PRUMO_ABERTOS` escritórios usados por último (padrão 150). Sai o que está parado há mais tempo, nunca o que está sendo atendido, e ele volta sozinho na visita seguinte, com a mesma chave. A rotina que não tem o que fazer num escritório dorme até alguém gravar nele. Banco que não abre é dito no registro ao subir.

## Falhar menos e voltar sozinho (2.10.0)

**R-413 · Banco com defeito fecha a porta e se conserta.** Ao primeiro sinal, ninguém mais grava nele: o que se gravasse seria confirmado e sumiria na volta. O Prumo examina. Era engano, reabre. Só um índice estragou, refaz sem perder nada. O arquivo estragou, volta a cópia mais nova que abrir. O arquivo com defeito fica guardado, com o nome `prumo-com-defeito-…`. Ele espera uma pessoa quando a cópia tem mais de 24 horas, quando não há cópia, ou quando já voltou duas vezes no mesmo dia. Aí vale `prumo socorrer`.

**R-414 · Quem só lê não para.** Com o disco cheio, consulta funciona e gravação é recusada com o motivo. Com outra pessoa gravando, a leitura não entra na fila. Anotação interna, como a hora do último uso, desiste em 0,3 segundo.

**R-415 · Cópia de hora em hora, se alguém gravou.** São 24 nomes que se repetem, na mesma pasta da diária. O defeito custa no máximo cerca de uma hora de trabalho.

**R-416 · `/saude` olha o que importa.** Banco, disco e rotinas. `parado` responde 503 e diz a parte; `atencao` responde 200. Não traz nome, código nem número. Com `PRUMO_REINICIAR`, que a imagem já liga, o servidor mudo por dois minutos ou com rotina parada há três horas se encerra, e o Docker o liga de novo.

**R-417 · Nenhum erro sai em inglês nem sem próximo passo.** Vale para a tela, a IA e os sistemas ligados. O defeito que ninguém previu recebe um código curto, o mesmo no registro do servidor. O detalhe técnico fica só no registro.

**R-418 · A tela só diz o que sabe.** Se a conexão cai no meio, ela repete o envio com o mesmo número, e o servidor devolve a resposta da primeira vez em vez de gravar outra. Não conseguiu saber? Pede para recarregar e conferir. “Nada foi enviado” só quando o aparelho está sem internet.

**R-419 · O texto digitado sobrevive a recarregar a página.** Fica só naquela aba do aparelho. Some ao enviar, ao fechar a aba ou em um dia. Em item de caso sigiloso não se guarda.

**R-420 · Todos sabem o que voltou.** Depois de uma volta de cópia, cada pessoa vê por três dias a hora da cópia e a do defeito, e que o registrado entre as duas precisa entrar de novo. Protocolo que estava a caminho vira “conferir no tribunal”, para não ir duas vezes. A contagem de 48 horas recomeça inteira. Se o banco com defeito ainda se lê, quem tinha saído da equipe continua fora.

**R-421 · O Prumo não manda nem lê mensagem.** WhatsApp, Telegram e SMS são da IA da pessoa. O Prumo dá o conteúdo, conferido e no limite do que ela pode ver. A cliente, só notícia aprovada. O e-mail do Prumo é para a equipe.

## Só o que a equipe precisa lembrar, e o trabalho que vai e volta (2.11.0)

**R-422 · Só entra o que precisa ser lembrado e compartilhado.** Ou o que garante uma regra que ninguém pula. O resto é da IA de fora, ou vira receita. A [régua](principios.md#o-que-entra-e-o-que-fica-de-fora) tem seis perguntas, e um teste conta ferramentas, tipos e dependências. `prumo uso` mostra, em quantidades, o que ninguém usa.

**R-423 · A pessoa leva o trabalho dela a qualquer IA, sem criar agente.** Um link, com um trabalho ou os dez mais urgentes que esperam por ela. Vale 7 dias, só abre o que foi levado e se cancela com os outros links dela. Só sai o que está com ela. O nível “só lê” não leva, e agente também não.

**R-424 · Sai sem nome e sem sigilo.** Cliente, parte contrária e números viram rótulos, que na volta viram nomes de novo. Caso sigiloso, comentário privado e conhecimento reservado não saem. O Prumo diz o que ficou.

**R-425 · “Ficou pronto” não encerra.** Uma frase no lugar da peça conta como “ficou pronto”. A peça que volta segue para conferência, como se tivesse sido entregue aqui. Sem arquivo, o trabalho aparece para a pessoa como “voltou pronto”, com a frase de quem fez, e só ela conclui. Prazo continua fechando só com comprovante. Quem pega o trabalho de volta, ou o passa a outro, apaga a marca.

**R-426 · O que saiu e não voltou aparece.** Aberto o trabalho lá fora, a equipe vê que está sendo feito fora e desde quando. Passados 7 dias sem volta, a pessoa é lembrada.

**R-427 · Receita pode ser só passo a passo.** Quatro não têm script: sistema do tribunal fora do ar, audiência, ferramentas gratuitas e que IAs montar. Regra de direito vem com a fonte e o dia em que foi conferida. Ferramenta de fora diz se o arquivo sai do computador, e ninguém paga para estar na lista.

## Advogado acha advogado (2.12.0)

**R-428 · O perfil é escolha da pessoa.** Advogado, sócio e controladoria publicam o próprio; o do escritório ou da equipe, só sócio, e há um por casa. A IA mostra como fica, e só publica com o ok. A conexão que só prepara não publica. Sem o banco de quem hospeda não há rede, e o Prumo diz isso e o que fazer no lugar.

**R-429 · O Prumo não indica, não cobra e não põe preço.** A ordem é sorteada a cada dia, igual para todos. Não há nota, destaque pago, comissão nem pagamento. Valor de honorário no perfil é recusado. A inscrição na OAB não é conferida, e isso está escrito onde se escolhe.

**R-430 · Dado de cliente não passa pela rede.** Número de processo, CPF, senha e nome que está no cadastro do escritório são recusados no perfil. O caso se combina direto, depois de conferir conflito.

**R-431 · O contato é direto.** O perfil traz telefone, e-mail ou link, e quem achou escreve por fora, do jeito que já usa. O Prumo não leva mensagem; oferece criar a tarefa de voltar a falar, com a data. Até a 2.16.0 havia mensagem dentro do Prumo (D-292).

**R-432 · Ninguém enche a caixa de ninguém.** *Saiu na 2.17.0:* não há mais caixa na rede (D-292).

**R-433 · Perfil velho sai da lista.** Vale 90 dias. Uma semana antes, o Prumo pergunta se continua. Sai também quando a pessoa deixa o escritório ou quando ele é suspenso ou apagado. Escritório de laboratório só vê, e só é visto por, outro igual.

## O que uma IA simples errou, e era do Prumo (2.14.0)

**R-434 · O que se lê não engana.** A resposta diz o que está valendo e o que não aconteceu:

- prazo com a data conferida aparece como “só a data foi conferida; segue aberto até o comprovante”;
- link e recado prontos começam por “Nada foi enviado”; o fluxo diz que só abre trabalho; a pergunta à equipe diz que não saiu do escritório;
- planilha com prazo vencido e em aberto traz isso antes de tudo, com nome, data e caso;
- prazo contado com dias que não estão na publicação entra, com alerta que mostra os dois números;
- marcar prazo como perdido pede duas chamadas: a primeira não grava e traz a pergunta a fazer (R-437). Vencido e aberto costuma ser prazo cumprido sem comprovante.

**R-435 · O que a IA já disse não se pede de novo.** Título e texto mandados fora de `campos` preenchem o campo que os pede, se ele estiver vazio e couber; opção de lista fechada nunca se adivinha. O `acesso` que repete o que o papel já dá é ignorado, com alerta; o que pede o contrário (o estagiário vendo tudo) continua recusado. O pedido da pessoa vem antes do “Passo de agora”. A página inicial, pedida só em texto, devolve o guia da IA.

**R-436 · A recusa mostra como fazer.** Falta campo: a resposta traz o que falta pronto para preencher, no lugar e no formato certos.

## Menos erro de chamada, e a prévia que não se pula (2.15.0)

**R-437 · O ok da IA é o código que só a prévia mostra.** Vale para mandar protocolar e para dar um prazo como perdido. O código é da pessoa e do que foi mostrado: mudou a peça, o anexo ou o prazo, ele não serve mais, e a prévia volta. Na tela, o botão continua sendo o ok de quem leu. O código garante que a prévia existiu; não garante que a pessoa a leu.

**R-438 · O essencial do assunto vem com a nota.** `ler`, e `buscar` quando o que veio é de um assunto só, terminam com até três linhas do que não se pode errar e a página onde está o resto. Se a casa tem regra daquele assunto, isso é dito ali. Assuntos misturados: nada, para não virar ruído.

## Uma lista só para o dia (2.16.0)

**R-439 · O dia vem em três blocos, os mesmos em todo lugar.** **Vence logo:** prazos, tarefas e compromissos, por data, com o próximo prazo em primeiro. **Decidir agora:** tudo o que pede um sim, um não ou uma correção. **Mudou:** andamento novo, o que um colega fez e o boletim. A conversa, a tela e o e-mail da manhã saem da mesma conta (`dia.py`). Cada bloco diz quantos itens ficaram fora.

**R-440 · Cada assunto aparece uma vez.** O prazo que falta conferir, o comentário feito nele e a peça que voltou ficam na linha dele, com o que falta fazer. O que pede ação nunca fica só no “mais adiante”.

**R-441 · Nada entra sem cair num bloco e no nome de alguém.** Vale para o que vem do tribunal, de outra IA, do cliente e do colega; um teste confere cada porta. O andamento dos últimos 10 dias vai para “Mudou” de quem responde pelo caso; sem responsável, para a controladoria; sem ela, para os sócios. O mais antigo fica só no histórico. Quem mandou ouve onde caiu.

**R-442 · O que volta de outra IA é conferido por quem levou.** Se não há outro revisor, a própria pessoa lê e diz se está certo. É exceção à R-04: quem escreveu foi a máquina. O que a pessoa entrega por conta própria continua pedindo outra pessoa.

**R-443 · Convite que cita um dia mostra a agenda da pessoa naquele dia.** No próprio cartão de “Chegou”, antes de aceitar.

**R-444 · Tarefa que passa da data fatal avisa.** Ao criar ou adiar uma tarefa para depois do prazo a que ela serve, a resposta diz qual é o prazo e o dia dele. Não impede.

**R-445 · Nome trocado que não deixa dúvida é aceito.** `agenda` entende `de` e `ate`; `buscar` leva campo solto para os filtros. Servidor sem e-mail não é erro de quem pediu: a resposta diz que não ligou e para não tentar de novo.

**R-446 · O que não é do dia fica em "Mais".** Números, o que parou, carga da equipe, semana, pedidos que a pessoa fez, relatórios e ajustes. Na conversa, `painel` traz o mesmo quando a pessoa pergunta.

## Tarefa, prazo e compromisso no centro (2.17.0)

**R-447 · Todo item tem um tempo.** Tarefa, 30 minutos; prazo, 60; compromisso, a duração dele, ou 60. Quem sabe melhor diz, em `duracao_min`. O tempo aparece na linha do item, e o do dia, somado, no alto da lista: conta o prazo que precisa ficar pronto hoje, mesmo que vença depois. É estimativa para organizar o dia: ninguém informa quanto levou.

**R-448 · Quem está livre vem primeiro.** `equipe` mostra o tempo marcado de cada pessoa, hoje e nos próximos 7 dias, com o atrasado contado hoje. Quem está de ausência vai para o fim, com as datas. Do caso que quem pergunta não acompanha entra só o tempo, como o “ocupado” da agenda (R-193); do sigiloso e do particular, nem isso. É carga, e não nota (R-148).

**R-449 · Caso novo lembra procuração e contrato.** Falta um deles entre os documentos do caso ou do cliente: a resposta sugere a tarefa “Enviar procuração e contrato”, com os links dos modelos da casa e dos anteriores do cliente. Não cria sozinho nem trava.

**R-450 · O nome do cliente só de caso sigiloso também é sigiloso.** Se todos os casos dele são sigilosos, só os sócios, quem o cadastrou e quem está num deles o acham, na busca ou em lista. Com um caso aberto, ele aparece a todos, sem menção ao sigiloso.

**R-451 · O histórico diz que IA de fora fez a peça.** Ela diz o nome ao devolver, e ele fica no histórico e no recado de quem confere. Não disse, fica “IA de fora”. É o que ela declara: serve para achar, não é prova.

**R-452 · “Data conferida”, e não “conferido”.** Nas listas, o prazo aberto diz “aberto, data a conferir” ou “aberto, data conferida”.

## A esteira e a conta do dia (2.18.0)

**R-453 · Publicação chega classificada.** Ela entra num de três montes, e o servidor não cria prazo sozinho: quem cria é a pessoa ou a IA dela (R-461).
- **É com você:** a intimação é para o lado do cliente, ou para as partes, e o texto só permite uma data. Vem com o que fazer, a data e quem cuida.
- **Só ciência:** andamento, sem ordem nem prazo.
- **Dúvida:** todo o resto, sempre com o motivo: mais de uma data, prazo da outra parte, do perito ou de quem recorre, sentença, audiência, horas, “prazo legal”, data que já passou, processo fora da carteira, caso sem `polo`.

Na incerteza, o monte é Dúvida: errar para lá custa um minuto; errar para os outros custa um prazo.

**R-454 · A IA opina, e a pessoa decide.** Cada IA da triagem vê uma vez cada publicação e deixa a sugestão com o motivo. Se duas discordam, ou se uma discorda da regra, a publicação vai para Dúvida com o que cada uma disse. Os dias que a IA disser entram como opção, com o nome dela. IA de fora, ligada sem pessoa por trás, não valida, nem uma a uma nem em bloco. A IA com que a pessoa conversa, sim (R-461).

**R-455 · Validar em bloco, com as datas à vista.** Até 20 por vez. Na tela, só de “É com você” e de “Só ciência”; pela IA, prazo também de “Dúvida” (R-461). Cada uma é gravada separada: se a data mudou desde que foi mostrada, se ela mudou de monte ou se alguém passou na frente, só ela fica, com o motivo. O prazo guarda quem validou. Na tela, o que sai de “É com você” com a data contada nasce **conferido**: a máquina contou e a pessoa conferiu, são dois olhares. Data escolhida na tela a partir da Dúvida, ou diferente da contada, ainda pede outra pessoa (R-03).

**R-456 · Um dia útil sem validação vira alarme.** Aparece para quem controla, para os sócios e para o responsável pelo caso, com a data provável mais próxima. Vale também para o prazo que a IA cadastrou e ninguém validou. Vai também no alto do e-mail da manhã, sem dizer o caso. A que entrou na sexta vira alarme na segunda.

**R-457 · A conta do dia fecha, ou vira alarme.** Lidas no diário = viraram trabalho + só ciência + repetidas + sem texto + esperando você. Aparece em “Chegou”, em `triar` sem id e em `diario`, por 7 dias. As repetidas ficam numa lista, com a que ficou no lugar. Se sobra alguma, o Prumo diz o dia, quantas são e manda conferir em comunica.pje.jus.br. Depois de ler o DJEN, ele confere se tudo o que o CNJ mandou está gravado; se não está, a leitura falha e é refeita.

**R-458 · Prazo e publicação nunca são recusados por falta de espaço.** Nem com o plano cheio. Os outros registros param antes, e o aviso diz isso.

**R-459 · Texto antigo é guardado comprimido.** Publicação tratada há mais de 180 dias fica com o começo à vista e o resto comprimido. Quem a abre, busca, pergunta por SQL ou leva os dados embora vê o texto inteiro, sem perceber.

**R-460 · O servidor lê o diário só por OAB.** Uma pergunta por advogado, uma por vez entre todos os escritórios. Cadernos inteiros e os cinco anos de histórico são lidos pelo computador do escritório, ou por captura contratada. Quem tem servidor próprio liga em `PRUMO_DIARIO_TRIBUNAIS` e `PRUMO_DIARIO_HISTORICO`.

## A IA da pessoa cadastra, valida e desfaz (2.19.0)

**R-461 · Pela IA, a publicação entra já na agenda, e a dúvida também.** A IA com que a pessoa conversa cadastra até 20 por vez. A dúvida entra pela data mais próxima que ainda não passou, marcada com o que há a confirmar. Se o texto não diz quantos dias são, valem os 5 que a lei dá quando ninguém fixou (CPC, art. 218, § 3º). A marca aparece na lista do dia, na agenda e no calendário (“data a conferir”) até alguém validar.
- Quem cadastrou pela IA também valida, uma ou várias, mesmo que o prazo seja de um colega, porque a máquina contou e a conta está à vista. Fica gravado quem foi, e que foi pela IA.
- A data que entrou na dúvida muda sem pedir causa (R-376), e continua a validar.
- `simular` faz tudo, mostra e volta atrás.
- Protocolar, mandar para fora e encerrar prazo continuam só com a palavra da pessoa: não têm volta, ou custam caro.

**R-462 · Desfazer em lote devolve a publicação à esteira.** Até 50 por vez: o destino da publicação, o prazo que entrou, a validação ou a última mudança. Sai junto o que nasceu dela e o que os fluxos abriram por aquele prazo, se ninguém fez. Ela volta para “Dúvida”, com o motivo: nunca some, e nunca volta como “Só ciência”. Quem tinha o prazo é avisado. Cada um desfaz o que é seu; o dos outros, sócio ou controladoria. Não volta o prazo encerrado, nem o que já tem trabalho ligado.

**R-463 · Publicação sem destino aparece na agenda.** No dia em que o prazo dela pode vencer, com o nome de quem responde pelo caso, mesmo que nenhuma IA tenha passado por ela. “Só ciência” não aparece.

**R-464 · O link para o cliente leva a pasta.** A IA cria a pasta no Drive da pessoa e a manda em `pasta`: fica anotada no caso ou no cliente, e a página já abre com ela.

## A primeira impressão, e o que dá para medir (2.20.0)

**R-465 · A lista mostra a frase que importa.** De cada publicação, a ordem do juiz ou a decisão, e não o cabeçalho. O texto inteiro continua a um passo.

**R-466 · Audiência, perícia e julgamento entram no dia e na hora deles.** Viram compromisso, e não prazo contado. Se o texto também manda fazer algo, entram os dois. Sem hora no texto, o compromisso entra às 8h, a confirmar. O que já está na agenda não entra de novo; se a data mudou, o Prumo pergunta se foi remarcada. “24 horas antes” e “às 14 horas” não são prazo, e número de processo não é data.

**R-467 · Sentença e acórdão entram como “Ver se cabe recurso”.** Com a data dos embargos e a do recurso, conforme o rito: 5 e 15 dias úteis no cível, 5 e 8 no trabalho, 5 e 10 no juizado, 2 e 5 corridos no crime. Entra pela mais próxima, a confirmar. O Prumo não diz qual cabe.

**R-468 · Publicação de processo fora da carteira cadastra o mínimo.** Processo, partes, caso e quem responde. Se a parte representada não está clara, o cliente fica como “Cliente a identificar”, e a publicação entra na agenda do mesmo jeito. Processo em segredo, só o sócio cadastra.

**R-469 · Uma resposta acerta todos os processos do nome.** “É a outra parte” ou “é meu cliente” vale para todos os casos em que o nome aparece, inclusive os já cadastrados com o cliente errado. Só o sócio responde.

**R-470 · O que falta é dito, com quantidade.** Cliente a identificar, sem telefone ou e-mail, sem CPF; caso sem lado ou sem área; processo sem a vara: depois de cadastrar e em `arrumar`, com o motivo por que faz falta. A IA procura onde tem acesso, e só então pergunta.

**R-471 · As medidas são só números.** Vezes, soma e o maior, por dia. O nome de cada medida vem de uma lista fechada no código: nada digitado por alguém entra. Lê-las pede chave própria, que não abre nenhum caso nem a tela de quem hospeda. Saem depois de 400 dias.

**R-472 · Defeito guarda onde, que tipo, que versão e quantas vezes.** Nunca a mensagem, que pode trazer dado de cliente.

**R-473 · Escritório é número, e servidor próprio não envia nada.** As medidas são lidas de quem hospeda, por quem hospeda. Não existe envio automático.

## O teste com 50 contas (2.21.0)

**R-474 · Quem hospeda pode pôr outras máquinas para consultar o DJEN.** Elas se revezam. A que falha descansa, a seguinte atende, e por último o servidor tenta sozinho. Se nada serviu, o aviso é o mesmo de sempre. Só a consulta sai do servidor: classificar e guardar continua nele.

**R-475 · A máquina só faz a consulta do diário.** Com a chave, dois caminhos do CNJ e uma lista fechada de campos; o resto é recusado. Não guarda nada e não registra a OAB. Fora da rede de quem hospeda, só por HTTPS: sem isso o Prumo não sobe.

**R-476 · O código do dia só lê, e vence sozinho.** Muda à meia-noite, e o da véspera vale até as 6h. Abre as medidas e os testes cegos, e nada mais. Quem hospeda troca o de hoje quando quiser.

**R-477 · De escritório de verdade sai a ordem das chamadas, e não o conteúdo.** Ferramenta, nome dos campos, se deu certo, quanto levou, e um código que separa as pessoas sem dizer quem são. Campo ou ferramenta que a IA inventou aparece como “(outro)”. Fica num arquivo pequeno, fora do banco e das cópias. No escritório do teste cego, que é inventado, fica tudo.

**R-478 · O teste cego é sorteado.** Nomes, números, datas, valores e situações mudam a cada link; os temas são os mesmos, para comparar. As respostas esperadas não ficam no projeto. A OAB sorteada é de uma faixa que não existe, e a busca no diário devolve publicações inventadas, sem consultar o CNJ.

**R-479 · Teste não ocupa vaga de gente.** As contas do teste cego não contam nas liberadas, não aparecem para escritório de verdade e não veem os outros testes. Só cria conta assim quem usa a OAB sorteada, enquanto o link vale.

**R-480 · Limpar apaga só o que é inventado.** O escritório precisa ter a marca daquele teste, com o código dele. Primeiro mostra; apagar pede confirmação. O relatório fica.

**R-481 · O Prumo diz onde erra.** Prazo que entrou pela IA e foi desfeito, ou teve a data trocada, conta contra o motivo que o pôs na agenda. Com 3 casos e 3 em 10 errados naquele escritório, o próximo igual vem com “Atenção”. Ele não muda a regra nem a data sozinho. Quem hospeda recebe a lista do que melhorar primeiro, feita sempre com a mesma conta.

**R-482 · Diretriz é informação datada, e não ordem.** Só quem hospeda escreve. Tem assunto ou tribunal, data, e pode ter fonte e fim. Não dispensa conferência, ok nem comprovante, e isso vai escrito junto. Vencida, some da leitura.

## Dado de tribunal é palpite até alguém confirmar (2.22.0)

**R-483 · Nome de parte entra limpo.** Sai a numeração, o papel grudado (“(AGRAVANTE)”) e o acento em minúscula no meio da maiúscula. O texto da publicação fica como veio. O que já estava guardado sujo também aparece limpo.

**R-484 · Quem trabalha no processo não é cliente por palpite.** O nome de alguém da equipe como parte vira uma pergunta: causa própria, parte de verdade ou erro do diário. Advogado do processo, Defensoria, procuradoria e Ministério Público não entram nas perguntas de cliente. “A sua OAB aparece como advogado desta parte” só quando o texto liga a OAB àquela parte pelo nome.

**R-485 · Cliente antigo, substabelecido e “não acompanhar”.** Vale para um nome ou para um processo só, com o motivo no histórico, e dá para desfazer. Sai das perguntas e da carteira. Se um cliente de hoje está no mesmo processo, ele continua. Publicação nova de processo deixado de lado chega como as outras, com o aviso: nada some.

**R-486 · O que ficou de fora é dito.** Processo sem publicação há mais de 2 anos não entra sozinho, mas a resposta diz quantos são, lista e traz os que a pessoa escolher.

**R-487 · Contagem concorda.** “1 processo”, “2 processos”, por `plural.conta`.

## Entrada simples (2.23.0)

**R-488 · Convidar é nome e função.** Sai o link na hora, por WhatsApp ou cópia. O que a pessoa vê e faz vem da função, e o sócio ajusta depois, no nome dela. Quem já está na equipe não entra de novo com outro papel por aqui.

**R-489 · O caso diz quem é quem.** Cliente, de que lado está e contra quem, numa linha. Etiquetas dizem o lado, de onde veio o cadastro (se não foi da equipe) e o que falta. Tocar filtra, e a IA filtra igual (`polo`, `falta`, `origem`). Caso sem processo não tem lado nem parte contrária, e isso não é falta.

**R-490 · A conta nova já tem o que fazer** (trocada pela R-512 na 2.27.0)**.** Quando o primeiro sócio entra, nascem cinco tarefas com data: conferir o acervo, dizer quem é cliente, convidar a equipe, escolher uma IA para o cadastro e conferir a configuração. As quatro primeiras se encerram sozinhas quando o que pedem acontece. Nascem uma vez só.

## Assentos, conferência no tribunal e o passado (2.24.0)

**R-491 · Cada processo tem o dia em que alguém olhou no tribunal.** O DJEN não traz tudo: há tribunal fora, ato sem publicação e erro de nome. Quem olha, pessoa ou IA, grava `conferido_em`, com ou sem novidade. Passou de 30 dias, aparece como atrasado. São 15 para juizado, causa própria e processo que nunca saiu no diário. Data futura não entra. Recém-cadastrado vai para a lista de quem olha, mas ainda não é aviso.

**R-492 · Assento é um trabalho pronto, e não uma lista de permissões.** O sócio escolhe o trabalho e diz qual IA o faz. O Prumo separa até 10 processos por vez e já diz o que falta. **Cadastro** devolve o campo e o trecho que prova: sem trecho, não entra; campo já preenchido não se troca. **Tribunal** traz andamentos e diz o que olhou. O que vem do Cadastro espera o ok de um sócio, num lote, com desfazer. A chave do assento não abre outra coisa, vale 30 dias e tem um responsável. Caso sigiloso não sai.

**R-493 · O assento para sozinho quando erra.** Com 10 respostas ou mais, menos de 8 em 10 aceitas fecham a porta e avisam o sócio. Renovar ou trocar a IA zera a conta. O que ela não achou descansa até 30 dias, salvo nova publicação elegível (R-560). Recusas humanas descansam 30 dias. Sumiu por mais de 10 dias com trabalho esperando, o Prumo avisa.

**R-494 · A IA da própria pessoa pode assumir o trabalho por um momento.** `pegar_trabalho` “cadastro” ou “tribunal” traz o lote do que aquela pessoa vê. Ela confirma na conversa, a IA grava no nome dela e larga o papel.

**R-495 · Processo cadastrado à mão busca o próprio passado.** Uma vez, pelo número, até 5 anos no diário. O que for antigo vira histórico do caso, sem encher “Chegou”. Vara, classe, lado e parte contrária só entram onde estava vazio. Não achou nada: também fica anotado.

**R-496 · Caso e processo dele são a mesma resposta.** Procurar por um nome que está no caso e no processo do mesmo caso não é dúvida. Dois casos diferentes continuam sendo.

**R-497 · Causa própria não pede procuração nem contrato.** Quando o cliente é alguém da equipe, o Prumo não sugere nenhum dos dois.

**R-498 · Sócio pode não advogar.** “Não advoga”, no lugar da OAB, se diz uma vez. A OAB dele não é mais cobrada em lugar nenhum. Se um dia ele der a OAB, ela vale.

**R-499 · Sem dizer qual, a IA recebe a fila.** `pegar_trabalho` sem `id` traz os trabalhos da pessoa em ordem de data, e os assentos que ela pode assumir.

## O caderninho dos assentos (2.25.0)

**R-500 · A IA de um assento propõe ajustes ao próprio trabalho.** Uma orientação curta (10 a 300 letras), com o motivo e o processo que mostrou o problema. Sem número de processo nem documento no texto. Até 10 por assento e 3 à espera de resposta. O que saiu não volta igual por 60 dias, a não ser que uma pessoa queira.

**R-501 · O caderninho é da pessoa.** Um sócio aceita, recusa, muda, tira, renova ou volta atrás, pela tela Agentes de IA, por “Para decidir” ou pela conversa. Também escreve os seus, que valem já e não vencem. Ajuste não muda as regras fixas do assento nem a entrega.

**R-502 · Sem resposta em 7 dias, entra sozinho, um por vez.** O sócio vê na lista do dia antes de entrar, e por 3 dias depois. Outro só entra quando o anterior já se mediu, ou em 14 dias. Assento vazio, vencido ou parado não recebe nada.

**R-503 · O que piora sai, e o que não prova que ajudou vence em 60 dias.** Compara-se a parte das sugestões aceitas antes e depois, com 20 respostas ou mais de cada lado. Caiu mais de 5 pontos em 100: sai, com os números escritos. Subiu mais de 5: renova-se sozinho ao vencer. O assento Tribunal não tem essa medida, e ali tudo vence.

**R-504 · O que mexe com risco só entra com um sim.** Prazo, dispensa, sigilo, acesso, envio para fora, a própria conferência ou o nome de alguém da equipe. Sem resposta em 30 dias, a proposta some. O que entrou sozinho fica só com a IA do assento: a IA da pessoa, que alcança mais, recebe apenas o que alguém leu e aceitou.

## O núcleo: prazo, publicação, processo e cliente (2.26.0)

Daqui em diante, “tarefa” se diz **prazo interno**. Nas regras de cima, onde se lê tarefa, é ele.

**R-505 · Tudo o que tem data para cumprir é prazo, de dois subtipos.** **Processual** corre no tribunal: tem processo, advogado e data fatal, e só termina com o comprovante ou com a dispensa justificada. **Interno** é do escritório: tem o que fazer, quem e até quando, e termina com “já fiz”. Quem registra diz qual. Sem dizer: com data fatal, dias ou publicação, é processual; com processo, ou com nome de peça (contestação, recurso, embargos…), o Prumo pergunta; o resto entra como interno, e a resposta avisa.

**R-506 · Um subtipo não vira o outro.** Processual não se encerra com “já fiz”. Interno que se descobriu processual se registra de novo, com a data contada, e o antigo se conclui. Interno com nome de peça e processo entra, com o aviso de que não controla a data do tribunal. Na lista do dia, o próximo processual abre, e no mesmo dia ele vem antes do interno.

**R-507 · De quem é o processo novo.** Publicação de processo da carteira vai para quem responde por ele. Processo novo: quem cuida do cliente; depois, o advogado da casa que está na publicação, se é um só; depois, o único advogado do escritório. Sem nenhum, vai para a fila **Distribuir**, com um responsável provisório: prazo nenhum fica sem dono. Outros advogados da publicação entram como participantes.

**R-508 · Nome parecido não atribui.** Se o nome serve a dois clientes, o Prumo pergunta, e nada da lista se grava. “Cliente a identificar” não tem dono: cada processo dele se distribui sozinho.

**R-509 · Distribui o sócio ou a controladoria, uma vez por cliente.** Em “Para decidir”, ou dizendo à IA “os clientes A, B e C são do Bruno” (`passar`). O que estava na fila muda de mãos com os prazos abertos, e o próximo processo do cliente já nasce certo. Caso que alguém já tinha escolhido fica onde está, e a resposta diz quantos são.

**R-510 · O caso nasce do processo.** Registrar um processo com o cliente cria o caso que junta os dois. O caso só se cria à mão para trabalho sem processo, ou para juntar mais de um. O mesmo número não entra duas vezes.

**R-511 · De qualquer um se chega aos outros.** Em cada lista, o cliente e o processo do item são um toque, e trocar de lista não perde o filtro. A IA filtra igual (`cliente`, `processo`).

## O primeiro dia em cinco prazos (2.27.0)

**R-512 · Cinco prazos internos nascem com a conta, em ordem.** Diário (hoje), sistema atual ou tribunal (2 dias), planilha (3), equipe (4) e IAs (7), só em dia útil. A IA conduz o próximo e não precisa saber a ordem. Cada um se encerra sozinho quando acontece: nenhuma publicação sem destino, importação gravada, alguém entrou, assento ocupado. Quem não precisa encerra com “Já fiz”. Nascem uma vez só.

**R-513 · Um passo só passa a quem já entrou.** Cadastrado que nunca abriu o Prumo não recebe: o prazo sumiria na lista dele. Quando entra alguém da secretaria ou da controladoria, o sócio é avisado de que pode passar os de sistema e planilha. Passa na hora, sem a nota de passagem, e vira o passo de quem recebeu.

**R-514 · A secretaria e a controladoria preparam a importação; o sócio dá o ok.** Elas trazem, corrigem colunas e descartam o que elas mesmas trouxeram. Gravar e desfazer são do sócio, que é avisado. Se uma linha bate com caso sigiloso, quem prepara não vê o nome: só que há algo para o sócio conferir. A chave que deixa uma IA de fora enviar direto continua sendo dada só pelo sócio.

**R-515 · Quem perdeu a ligação recebe o link no e-mail do cadastro.** Vale para quem abriu a conta, pela página ou pela IA (`POST /contas/voltar`). O link e o endereço nunca aparecem na resposta: saber a OAB de alguém não abre nada. Um pedido a cada 10 minutos. A pessoa fica sabendo que pediram. Sem e-mail no cadastro, ou se ele não sair, o Prumo diz isso e o que fazer.

**R-516 · Cada IA ouve uma vez o que mudou.** Na primeira conversa depois de uma versão nova, uma frase. Quem acabou de se ligar não ouve.

## Listas fechadas (2.28.0)

**R-517 · Onde há lista, escolhe-se dela.** Área do direito (caso e conhecimento), sistema do processo, tipo de compromisso e papel do contato. O valor se grava como está na lista, e outro nome conhecido vira a opção certa. Fora dela, o Prumo recusa, mostra as opções e diz quem acrescenta. Área e sistema podem ficar em branco. Prazo e publicação não têm campo de lista: nunca se recusam por isso.

**R-518 · O padrão é de quem hospeda.** Acrescenta ou tira, para todos, no banco mestre. As opções de que o código depende (audiência, perícia, perito, parte contrária…) não saem. Tirar não muda o que já foi gravado.

**R-519 · Cada escritório acrescenta as suas.** Sócio ou controladoria, com um `termo` que diz a `lista`. Não tira o padrão. Não repete opção. Com `no_prumo`, é só outro nome de uma que já há.

**R-520 · Carga de dados não perde nada.** Na importação, área ou sistema fora da lista entra como veio e aparece em `arrumar`, com as opções. Reimportar “Família” não acusa diferença de “Família e sucessões”.

**R-521 · A lista se lê quando precisa.** Em `tipos`, junto dos campos, e na recusa. Não pesa na abertura da conversa.

## O painel do computador e os ajustes para todos (2.29.0)

**R-522 · No computador, cada papel abre o seu painel.** Sócio: a semana da equipe. Controladoria: as publicações. Secretaria: o dia de todos. Advogado e estagiário: o próprio trabalho. O link é o mesmo do celular. Sócio e controladoria abrem os quatro; o advogado, também as publicações; a secretaria, também o próprio trabalho. O painel mostra só o que a pessoa já podia ver.

**R-523 · O painel não esconde prazo.** Na semana, o fatal aparece no dia dele, e o que venceu e segue aberto aparece em hoje, em vermelho. O que não cabe no quadro fica em “mais N”, ali mesmo. Trabalho de quem saiu da equipe continua à vista. No sábado e no domingo, a semana mostrada é a seguinte. Com o diário nunca lido, ou parado, uma faixa diz que pode haver publicação que ninguém viu.

**R-524 · O item abre ao lado, com o que resolve.** Cliente, caso, datas, conta, texto da publicação e os últimos fatos do caso. O botão de conferir a data só aparece a quem pode conferir (R-03). A busca acha o caso pelo nome dele, pelo cliente ou pelo número do processo.

**R-525 · Validar várias publicações no painel segue a esteira.** Até 20 por vez, só as de data clara e as de ciência; a dúvida se resolve uma a uma, com a data escolhida (R-453 a R-457). Trocar o advogado ali vale só para aquele prazo. Em processo sem advogado, distribui (R-509).

**R-526 · Um sócio ajusta as telas de todos.** Pela IA, por perfil: põe, tira ou reordena blocos, fixa uma lista igual para o perfil e escolhe o que o cliente vê. Cabem cinco blocos em volta da parte principal. “Espera você” e “Datas sem conferência” não saem. Cada lista se calcula com o acesso de quem abre: ajuste nenhum mostra o que a pessoa não podia ver. Fica no histórico.

**R-527 · A lista do escritório vale no celular também.** Aparece embaixo da lista do dia, antes das listas da pessoa, e só um sócio tira.

**R-528 · O cliente vê os processos dele.** Na página que ele já recebe: caso, número, onde corre, parte contrária, assunto, situação e a próxima audiência, perícia ou julgamento, com dia, hora e lugar. Nunca prazo, risco, valor, anotação, nome interno do compromisso, caso sigiloso ou o que é pessoal de alguém. O sócio pode desligar os processos ou só as audiências.

## O celular (2.30.0)

**R-529 · O alto da tela diz o dia numa frase.** “2 atrasados, 4 para hoje e 9 para decidir”. Conta só o que a lista mostra embaixo, e o atrasado vem primeiro. Sem nada para hoje, diz quando é o próximo.

**R-530 · Os primeiros dias viram cartões, e o que atrasou não.** Cada passo ainda aberto é um cartão, com o que dizer à IA. Passo atrasado, ou que espera resposta da pessoa, continua na lista do dia, à vista.

**R-531 · O que se resolve um por vez desliza; o que se valida junto, não.** Dúvidas, perguntas e “Distribuir” são cartões, até 8, e o resto abre em “Ver as outras”. As publicações sem dúvida continuam numa lista vertical, com um ok só. Atraso aparece no alto, fora dos cartões.

**R-532 · Onde a tela pede algo, há um comando para copiar.** Nas publicações, em “Distribuir”, nos primeiros dias e no acervo, o texto fica à vista com “Copiar”. No item aberto, um toque copia o pedido com o nome e o código dele, e o aviso mostra o que foi copiado. O comando nunca manda gravar em lote sem mostrar antes.

**R-533 · “Comandos prontos” é uma página, por assunto e por papel.** Cada pessoa vê o que serve ao trabalho dela, com um guia curto para um resultado melhor. Ler o e-mail ou o Drive é da IA da pessoa, com o conector dela: o Prumo só recebe o que ela cadastra.

**R-534 · Um prazo, várias IAs.** O prazo permanece com a pessoa. Cada IA recebe tarefas próprias com o prazo em `origem`. A fila do responsável e a tela Hoje agrupam as tarefas visíveis por IA. A consulta separa data interna e fatal e não inicia o trabalho. A entrega da tarefa não cumpre o prazo. Enquanto aguarda revisão, ela sai da fila de execução da IA e volta em caso de recusa.

**R-535 · Uma confirmação para dividir o prazo.** O advogado responsável, o sócio ou a controladoria com acesso total pode distribuir de uma a dez entregas de um prazo aberto com caso. Cada etapa tem um executor e pode depender de uma anterior. Confirme a prévia com datas e executores. Mudança no prazo, no plano ou nas etapas vinculadas visíveis exige nova prévia. Descrições repetidas entre as etapas visíveis da mesma origem impedem o lote inteiro.

**R-536 · Planejar com poucas escolhas.** Na conversa, sem executor mantém-se o responsável. Sem antecedência, sugerem-se dois dias úteis antes da fatal e mais um por etapa anterior dependente, até 30. Vale a conta de R-306. Se faltar margem ou duas etapas dependentes coincidirem, a prévia avisa. Na tela Hoje as etapas são pessoais. O usuário revê as sugestões antes de gravar.

**R-537 · Um grupo indicado para uma entrega.** Entre duas a dez IAs distintas indicadas, sugerir a que tem menos prazos internos abertos visíveis, incluindo os já ensaiados. Empate segue a ordem do pedido. Só a escolhida recebe a atribuição. Mudou a escolha, outra prévia é necessária.

**R-538 · Tempo para revisar.** Advogado, sócio ou controladoria com acesso total pode escolher a própria antecedência de 1 a 30 dias úteis. Substitui os dois dias da R-536 nos novos planos que a pessoa prepara. Uma escolha explícita na etapa prevalece. Não altera a data fatal nem os trabalhos salvos.

**R-539 · Entrega interna da IA.** No prazo visível, destacar cada etapa visível de IA com data interna de hoje ou anterior que ainda esteja na fila dela. Aguardar dependência ou conferência suspende o destaque. O alerta não transfere trabalho nem altera datas.

**R-540 · Escritório-modelo.** /demonstracao e /escritorio-modelo mostram a mesma tela pública. Cada visitante recebe cópias temporárias distintas para equipe e solo. Trocar entre Nailton, Francisco e Adélia conserva o trabalho da equipe e aplica as permissões da pessoa escolhida. Reiniciar descarta ambas. Não há integração externa, credencial ou cadastro real.

**R-541 · Prazos no painel.** Sócio, advogado e controladoria com acesso total podem cadastrar prazos. O judicial exige processo e advogado, segue a triagem se houver publicação e continua sujeito à conferência. O interno pode anteceder o processo. Cada etapa é um prazo interno com origem no principal, herda o caso e não pode nascer com data posterior ao limite do principal. A escolha da IA mantém a responsabilidade humana.

**R-542 · Trocar a fila de IA.** A pessoa pode mover entre duas IAs ativas sob sua responsabilidade os prazos internos visíveis e disponíveis na fila da primeira. Mostre a lista, o destino e o efeito no acesso aos casos antes do aceite. Mudança de item, versão ou destino invalida a prévia. A mudança em bloco é registrada por etapa. A passagem entre pessoas continua seguindo R-88.

**R-543 · Mesa.** Preferências e modelos ficam no navegador por perfil. Adiar trabalho interno e encerrar prazo dispensam justificativa. A autoria e a alteração continuam no histórico.

**R-544 · Entrada.** Cada IA habilitada para triagem recebe na fila as publicações novas visíveis, com data interna de chegada. Sua proposta ou a decisão humana retira o item dessa fila. O prazo judicial exige conferência.

**R-545 · Meus modelos.** Cada pessoa pode salvar até 50 modelos no perfil do escritório. Em Novo prazo, escolher o modelo, conferir os nomes e preencher as datas. Em Etapas e modelos, apagar o modelo escolhido. Os textos devem ser genéricos. A autorização para delegar é conferida ao salvar o modelo e ao criar cada prazo.

**R-546 · Tempo de triagem.** Contar minutos corridos desde a entrada no Prumo até a primeira sugestão de um agente registrado. A mediana usa as publicações visíveis com resposta, inclusive tratadas, conforme a busca e a etiqueta. Contar na espera apenas entradas novas sem resposta com IA na fila. Mostrar os tempos da última atualização da mesa. A data judicial permanece independente.

**R-547 · Vínculo na mesa.** Prazo interno pode nascer sem vínculo, diretamente no cliente sem assunto cadastrado, em assunto específico ou no processo. Escolher processo mantém o assunto de acesso. Etapas seguem o principal. Impedir divergências e exibir alertas de acesso também para as etapas. Etiquetas nunca concedem permissão.

**R-548 · Quem pode ver.** Sócio com acesso total pode consultar os perfis ativos que podem ler o registro pela regra vigente. Separar pessoas de IAs cadastradas como membros da equipe. A leitura é pontual e não concede permissão. Credenciais vinculadas a uma pessoa estão sujeitas ao escopo concedido. A comparação local não altera o banco original.

**R-549 · Política do assunto.** A autorização de leitura consulta sigilo, responsável e controlador na política do assunto e os demais membros na lista de participantes. A migração e as mudanças do cadastro mantêm esses dados na mesma transação. O sigilo do assunto e a visibilidade privada de cada registro continuam independentes.

**R-550 · Administração pelo processo.** Sócio com acesso total altera participantes adicionais e sigilo do assunto inteiro. A prévia compara as leituras dos perfis ativos, inclusive reflexos em outros registros. Confirmação desatualizada não vale. Preservar a espera para abrir sigilo de terceiro. IAs entram por tarefas disponíveis sob responsabilidade do sócio. A triagem permanece independente.

**R-551 · Redistribuição na prévia.** Se a alteração de equipe ou sigilo retirar o acesso do executor a um prazo aberto, sugerir o responsável do assunto ou o sócio que está alterando. O destino deve ser uma pessoa ativa com acesso após a alteração e, para prazo judicial, advogado ou sócio. Exibir a nota de passagem. A troca de destino exige nova prévia. Confirmar em conjunto, preservando as datas.

**R-552 · Carga na passagem.** Atualiza a sugestão de R-551. Entre destinos permitidos, preferir quem não tem ausência no período e tem menor carga prevista em sete dias, priorizando a carga de hoje para trabalho de hoje ou atrasado. Desempatar pelo responsável do assunto e depois pelo sócio que altera. A pessoa decide e pode editar as quatro partes da nota.

**R-553 · Carga no cadastro.** Somar o prazo e as etapas às agendas humanas dentro dos sete dias. Para hoje ou atraso, comparar primeiro a carga de hoje. Sugerir apenas pessoas habilitadas, sem ausência no período e diferentes do revisor. Preservar modelos, decisões manuais e filas de IA até escolha explícita.

**R-554 · Distribuição do rascunho.** Com etapas, somar o principal e cada etapa uma vez, em todas as datas. Separar pessoas, filas de IA e itens sem responsável. Se a duração for inválida, sinalizar o ajuste em vez de exibir uma soma parcial.

**R-555 · Entrega de minuta pela API.** Exigir executor, versão e revisor humano distinto. A mesma chave da pessoa recupera apenas o recibo da mesma tentativa autorizada. Recusar nova entrega na mesma versão. Preservar a decisão humana.

**R-556 · Cadastro conjunto.** Sócio, advogado ou controladoria com escopo total podem criar principal e uma a dez etapas pela API e MCP. Aplicar as regras do painel. Reenvio da mesma tentativa e dados recupera os identificadores após conferir acesso. Rejeitar chave reutilizada com outros dados.

**R-557 · Distribuição e fila.** Para distribuir um prazo judicial existente, inclusive ao acrescentar uma etapa, exigir o advogado responsável, um sócio ou a controladoria com acesso total. Preservar o cadastro conjunto inicial. Na distribuição, limitar todas as IAs do grupo às de quem distribui. Revalidar a versão dos assuntos na confirmação do plano e da transferência de fila. Para iniciar ou entregar como IA, exigir etapa disponível.

**R-558 · Filas da mesa.** Cada contador mostra os itens da fila com a busca e a etiqueta atuais. A troca de fila preserva o rascunho. A lateral mostra até quatro revisões das seções visíveis. No celular, o atalho de decisão aponta para a seção existente.

**R-559 · Conferência da data fatal.** Na triagem pela API ou MCP, identificar a data fatal fornecida diretamente no cadastro e preservar a conferência humana. Só anunciar a contagem padrão quando usada.

**R-560 · Pendências do Cadastro.** Após uma busca sem prova, uma publicação nova, visível e compartilhada com o escritório, sem sigilo e vinculada ao processo, permite buscar de novo. Manter a pausa da recusa humana. Evitar duas sugestões pendentes para o mesmo processo.

**R-561 · Cadastro parcial.** Guardar o relato incompleto como trabalho administrativo. Respeitar autorização, vínculo e revisão. Separar a identificação da criação da ficha definitiva.

**R-562 · Especialista de cadastro.** Atribuir automaticamente apenas relatos sem caso e sem executor, com uma única especialista ativa do autor e credencial total válida. Preservar a revisão humana e as atribuições anteriores.

**R-563 · Retomar a própria fila.** O responsável pode assumir os trabalhos disponíveis de sua IA com prévia e confirmação. Preservar datas, entregas em revisão e etapas ainda bloqueadas.

**R-564 · Para eu decidir.** Mostrar trabalhos com data a conferir ou entrega para revisão da pessoa, sob as mesmas regras da caixa. Aplicar busca e etiquetas antes da contagem.

**R-565 · Passos configuráveis.** Nos passos internos, preservar zero em dias e antecedência. Validar textos, números e opções booleanas antes de gravar. Manter os fluxos já salvos até revisão pelo escritório.

**R-566 · Acesso pessoal.** Entregar a recuperação somente ao e-mail cadastrado. Abrir a página do convite preserva o link. A confirmação pelo navegador consome um convite pessoal de escopo total e abre a caixa por 24 horas, respeitando o papel da pessoa. Preservar conexões já estabelecidas.

**R-567 · Trabalho externo.** Quando o pedido puder ser resolvido na ferramenta autorizada do escritório, orientar a IA a explicar o motivo, propor uma entrega concreta e preservar o sigilo. Separar tempo estimado de horas faturáveis. Sem acesso, oferecer um rascunho e indicar o que falta.

**R-568 · Miniapps.** Oferecer uma extensão para um pedido recorrente sem função nativa. Demonstrar com dados fictícios e obter autorização antes de conectar. Manter a credencial fora da interface e do código. Respeitar os limites da API e interromper o acesso quando revogado.

**R-569 · Progresso.** Só o executor autorizado de prazo ou tarefa em andamento salva um resumo com a versão atual. Preservar prazos, autoria e revisão. Após transferência, revalidar a fila. A entrega encerra a exibição do progresso parcial.

**R-570 · Coordenação externa.** Só uma IA da equipe com responsável ativo inicia o lote de etapas próprias e liberadas. Exigir versões atuais e autorização de escrita. Um erro desfaz o lote inteiro. A coordenadora responde pelos resultados e mantém a credencial fora dos subagentes.

**R-571 · Supervisão.** Restringir alertas do DJEN aos papéis responsáveis e avisos de contato ao titular da IA. Destacar as etapas visíveis em atraso ou em execução sem atualização há pelo menos 24 horas. Inatividade é um sinal para conferir, sem transferência automática.

**R-572 · Cobertura do DJEN.** Sócios e controladoria consultam cada fonte configurada, inclusive sem registro. Distinguir a data coberta da última leitura bem-sucedida. Usar o último dia útil como referência, sem a tolerância do alerta geral. Uma OAB sem cobertura impede afirmar uma data comum. Sugerir o titular da OAB ou, na falta dele, uma pessoa da controladoria ou da sociedade. A sugestão não atribui trabalho.

**R-573 · Plantão de publicações.** Sócio com poder de decisão inclui ou retira advogado ativo. A escala começa vazia. A troca de papel ou desativação cancela a designação. O plantão compartilha entradas novas do escritório sem vínculo e a cobertura de OABs. Preservar o controlador definido, o acesso anterior e o sigilo dos casos. Nunca estender coleta, radar de clientes ou gestão da equipe por essa autorização.

**R-574 · Origens do DJEN.** Para cada código, registrar a primeira ocorrência por caminho, sem duplicar a publicação ao reler. Códigos oficiais distintos prevalecem sobre a coincidência de texto da R-110. Sinalizar a dúvida e aguardar comparação. Em mudança de conteúdo pelo mesmo código na coleta nativa, preservar o original e gerar uma conferência por versão divergente. Consultar as evidências somente com acesso à publicação.

**R-575 · Nome e cobertura.** Nos cadernos configurados, conferir nomes completos de sócios e advogados ativos com OAB, excluindo contas da demonstração. O nome sugere uma publicação para triagem. A distribuição continua sujeita a conferência. O radar de partes também recupera publicações da carteira ou com OAB da equipe. Para processos desconhecidos, preservar a verificação de homônimos da R-331.

**R-576 · Triagem compartilhada.** Conferir acesso e versão informada dentro da transação de decisão. Na fila de publicações da API, exigir versão e ato novo. Simular por padrão. Em lote, preservar os demais itens válidos se um mudou.

**R-577 · Distribuição do plantão.** Regras de processo e cliente com pessoas distintas exigem decisão pontual. Histórico só por adesão, na ausência de regra do cliente. Conferir papel, atividade, ausência do dia e acesso ao processo. Guardar revisões, autor e fundamento da distribuição. Uma resposta pontual não altera o cadastro.

**R-578 · Etapas da triagem.** A confirmação, o prazo e as etapas dos fluxos de prazo aplicáveis formam uma gravação por publicação. Se um passo falhar, o ato permanece pendente. Usar o responsável do prazo nos passos sem executor explícito. Manter o vínculo com o principal inclusive nas metas imediatas. O comprovante continua sendo registrado no prazo judicial.

**R-579 · Balanço diário.** Sócios e controladoria consultam o estoque visível, inclusive de dias anteriores, com até dez exemplos por grupo. Recusa não vale como evidência. Ausência de pendências não substitui conferência oficial.

**R-580 · Prazo antigo só por importação.** Data fatal ou data interna anterior a hoje não se digita: a tela, o MCP e a API recusam e pedem para conferir o dia e o ano. A importação aceita e lista os vencidos pelo nome (R-434). Duas exceções gravam com alerta, porque recusar esconderia o problema: o prazo que nasce de uma publicação lida tarde e a correção da data de um prazo que já existe.

**R-581 · O alerta da data fica à vista.** O alerta devolvido ao gravar aparece na página seguinte e permanece até a pessoa sair, em todas as telas que criam ou mudam prazo.

**R-582 · Como o dia fechou.** O balanço (R-579) separa os cumpridos hoje com recibo, os cumpridos hoje só com declaração e os perdidos hoje. A declaração continua bastando para encerrar (R-05). “Foram avisados” só se diz quando havia a quem avisar.

**R-583 · Os prazos numa linha do tempo.** A tela do computador abre nos prazos da pessoa: atrasados, hoje, amanhã, esta semana, semana que vem, depois e sem data. A posição vem da data fatal. O dia de começar só antecipa o item para hoje e nunca troca a data mostrada. Compromissos entram na mesma linha. Nenhum prazo aberto fica sem grupo.

**R-584 · Você parou aqui.** O último item aberto fica marcado no aparelho, só pelo código. Ao voltar, a tela reabre nele se ainda estiver visível para a pessoa e em aberto. O rascunho de prazo sobrevive a recarregar a página e some ao fechar a aba. Os avisos ficam até a pessoa fechar ou fazer outra coisa.

**R-585 · Problema do escritório aparece nos prazos.** Leitura do Diário a conferir, IA sem contato e trabalho de IA parado viram uma linha nos prazos, que leva a Escritório. O detalhe, o fechamento e as entregas para revisar ficam lá.
