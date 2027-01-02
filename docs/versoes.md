# Versões

O número está em `/saude` e no fim de cada pedido a quem faz o Prumo. Um escritório instala e atualiza por versão publicada, nunca pelo que está em obra:
[como atualizar](instalacao.md#1-servidor-com-docker).

## 2.74.0 — Atualizar com volta automática

Para quem cuida do servidor: o `atualizar.sh` copia o banco, troca a versão e, se ela não atender, volta à anterior sozinho. Para quem usa, nada muda.

## 2.73.0 — Os prazos no centro, e o lugar onde você parou

A tela agora abre nos prazos, pendurados numa linha do tempo que marca onde você parou. Letra maior, e o que falta ligar a cada prazo fica à vista. Publicação, processo e cliente aparecem junto do prazo. Entregas para revisar, fechamento e IAs ficam em Escritório. A busca procura em tudo de uma vez.

## 2.72.0 — Aviso de prazo que não se perde

Prazo com data que já passou só entra pela importação. No fechamento, veja o que foi cumprido com recibo, o que foi só declarado e o que se perdeu no dia. Ao criar um prazo, o alerta sobre a data fica na página.

## 2.71.0 — Fechamento do escritório e cumprimento por mensagem

Confira pendências da equipe no fechamento. Para registrar um cumprimento, escreva uma frase ou informe o link do recibo.

## 2.70.0 — Do ato ao comprovante

Simule o prazo para ver as etapas, datas e responsáveis. Se uma etapa do fluxo falhar, a publicação continua na fila para correção.

## 2.69.0 — Regras de distribuição do plantão

Em Publicações, simule quem recebe os próximos prazos do processo ou do cliente. Se as regras divergirem, escolha quem assume só aquele prazo.

## 2.68.0 — Triagem compartilhada de publicações

Simule o prazo antes de salvar. Se outra pessoa decidir enquanto você lê a publicação, atualize a fila e confira o destino na ficha.

## 2.67.0 — Origens das publicações do DJEN

Veja na ficha como cada publicação foi encontrada. Atualize o coletor do escritório para buscar também nomes de advogados nos cadernos. Compare atos com códigos diferentes antes de juntá-los.

## 2.66.0 — Agenda pessoal e plantão de publicações

Minha mesa separa os seus prazos dos colegas. Em Triagem do DJEN, um sócio pode incluir advogados no plantão para conferir OABs e dividir publicações sem vínculo.

## 2.65.0 — Cobertura do DJEN por fonte

Na mesa, abra Cobertura do DJEN para ver até quando cada fonte foi lida, quando a leitura funcionou pela última vez e quem pode conferir uma falha.

## 2.64.1 — Quando usar uma extensão

Para WhatsApp, financeiro, timesheet ou outra rotina específica, consulte externos. Ofereça criar um miniapp ou uma extensão de navegador com acesso mínimo à API.

## 2.64.0 — Coordenação de subagentes e supervisão

Uma IA coordenadora pode iniciar até cinco etapas da própria fila pela API. Consulte tipos com subagentes. A mesa destaca falhas do DJEN e trabalhos que precisam de atenção.

## 2.63.0 — Onde parou

Ao assumir um trabalho, salve avanços com pegar_trabalho e parcial. Leia a versão e o próximo passo antes de retomar. O advogado vê Onde parou na ficha da mesa.

## 2.62.0 — Miniapps do escritório

Se faltar uma tela para uso recorrente, ofereça um miniapp externo. Consulte a receita miniapp e demonstre a simulação de custo de um prazo com dados fictícios antes de conectar.

## 2.61.0 — Busca na mesa e trabalho externo

Busque por etiqueta, nome sem acento ou número de processo sem pontuação na mesa. Para CRM, financeiro e horas, consulte o guia externos e use a ferramenta autorizada do escritório.

## 2.60.0 — Mesa modular e entrada pelo navegador

Na página inicial, escolha Entrar e informe a OAB ou o e-mail de quem abriu o escritório. O link chega pelo e-mail cadastrado. Escolha Abrir meu escritório para entrar sem IA.

## 2.59.0 — Fluxos e modelos do escritório

Em passos internos, dias igual a zero respeita o calendário útil e antes_do_fatal igual a zero mantém a data fatal. Revise fluxos antigos que deveriam usar zero. O Prumo recusa tipos inválidos nos passos. A geração do Word reaproveita a lista de estilos do documento. Veja o [inventário de manutenção](manutencao.md).

## 2.58.0 — Minha decisão

Em Minha mesa, escolha Minha decisão para ver prazos com data a conferir e entregas para sua revisão. Abra um trabalho e escolha Conferir data ou Revisar entrega para ir direto à pendência.

## 2.57.0 — Retomar a fila de uma IA

Se uma IA parar, abra Filas das IAs e escolha Eu assumo. Confira a lista antes de confirmar. No MCP, use passar com item fila seguido de dois-pontos e nome da IA, e para igual a mim.

## 2.56.0 — Distribuição de cadastros

O sócio pode definir a função da IA como Cadastro automático de clientes ou Cadastro automático de processos. Sem caso ou executor indicado, a única especialista habilitada do autor recebe o trabalho para revisão.

## 2.55.0 — Cadastro parcial

Se faltarem dados do cliente ou processo, use registrar com tipo cadastro e informe assunto, descrição e tentativa em campos. O Prumo abre trabalho interno para hoje. Você pode indicar quem vai pesquisar.

## 2.54.0 — Cadastro em segundo plano

No assento Cadastro, uma nova publicação do escritório reabre a pesquisa quando a IA não encontrou prova. A recusa do sócio mantém a pausa de 30 dias. O envio simultâneo da mesma sugestão gera uma só revisão. Veja o [piloto](piloto-http.md).

## 2.53.0 — Origem da data fatal

Em novos prazos de publicação pela API ou MCP, o aviso distingue uma data informada da contagem automática de cinco dias. Confira a data no processo. Os registros anteriores permanecem iguais. Veja o [ensaio do escritório](ensaio-escritorios.md).

## 2.52.0 — Filas completas e decisões no celular

Em Minha mesa, escolha Na triagem, Com IAs ou Para revisar para ver a fila completa. A busca e as etiquetas continuam valendo. Abra uma ficha e use Voltar para retomar a lista. No celular, Decidir agora aparece quando há pendências nos atalhos de planejamento.

## 2.51.0 — Permissões na distribuição de prazos

Uma mudança no assunto exige nova prévia da distribuição ou transferência de fila. Só é possível escolher IAs sob sua responsabilidade, inclusive em grupos. Etapas dependentes precisam estar liberadas para a IA iniciar ou entregar pelo MCP ou pela API.

## 2.50.0 — Prazo e etapas em uma chamada

O agente pode criar o principal e até dez etapas pela API ou MCP. O recibo permite recuperar os identificadores entre canais. Uma falha desfaz o conjunto, inclusive a triagem da publicação de origem. Veja o [exemplo](canais.md#cadastro-com-etapas).

## 2.49.0 — Minutas pela API

Agentes externos podem assumir trabalhos da fila e enviar minutas para revisão humana. A mesma tentativa retorna o recibo sem duplicar a entrega. Veja [contrato e exemplo](canais.md#minutas-pela-api).

## 2.48.0 — Distribuição antes de salvar

Ao adicionar etapas, confira o tempo estimado do rascunho por pessoa e fila de IA, incluindo todas as datas. Abra um nome e selecione o item para ajustar o responsável ou corrigir os minutos.

## 2.47.0 — Previsão ao criar prazos e etapas

O cadastro mostra a carga prevista para hoje e sete dias com as etapas do rascunho. A sugestão de outra pessoa preserva sua escolha até você clicar. Filas de IA ficam separadas.

## 2.46.0 — Carga prevista e notas de passagem

Em Processos, ao mudar equipe ou sigilo, compare o tempo estimado de cada pessoa hoje e em sete dias. Trocar um destino recalcula as sugestões seguintes. Edite as notas de passagem e revise o conjunto antes de confirmar.

## 2.45.0 — Redistribuição na prévia de sigilo

Confira os prazos em aberto de quem perderá acesso, escolha os novos responsáveis e revise as notas de passagem. Equipe e transferências são gravadas juntas.

## 2.44.0 — Equipe e sigilo pelo processo

Em **Quem pode ver?**, o sócio pode escolher participantes, definir sigilo e redistribuir tarefas disponíveis entre suas IAs. A prévia mostra mudanças de leitura antes da confirmação.

## 2.43.0 — Sigilo e equipe do assunto

Na mesa do sócio, **Quem pode ver?** mostra também o sigilo, o responsável e a controladoria nos registros com assunto. A migração 42 separa os dados usados para autorizar a leitura.

## 2.42.0 — Quem pode ver?

Na mesa, sócios podem conferir quais pessoas e IAs da equipe têm acesso ao registro aberto. Inclui uma comparação local de permissões para preparar a migração dos vínculos.

## 2.41.0 — Do cliente ao trabalho

Abra prazos, processos e publicações pela ficha do cliente. Os prazos internos e suas etapas mantêm o processo escolhido. Para uma consulta inicial, escolha o cliente ainda sem assunto cadastrado.

## 2.40.0 — Tempo de triagem

Em Publicações ou Agenda das IAs, abra a entrada há mais tempo sem resposta e confira a primeira proposta. A fila externa informa os minutos desde a chegada.

## 2.39.0 — Meus modelos em qualquer aparelho

Salve no perfil o tipo de prazo, as etapas, os responsáveis, revisores e estimativas. Os modelos anteriores permanecem no navegador até você escolher salvá-los no perfil.

## 2.38.0 — Mesa compartilhada

Agendas de pessoas e IAs, modelos com etapas, etiquetas e triagem na fila externa.

## 2.37.0 — Do cliente à entrega

Abra **Criar prazo** no painel ou na lista de casos. Antes de ajuizar, escolha **Interno**, registre a inicial e adicione etapas para pessoas ou IAs. No processo ou no cliente, consulte o histórico. Em Publicações, abra o inteiro teor antes de decidir.

No escritório-modelo, entre como Nailton e abra **Filas das IAs**. Escolha Lívia e Dot. Confira a lista antes de confirmar. A minuta que já aguarda revisão fica de fora. Pela conversa, peça “Passe os prazos disponíveis da Lívia para a Dot e me mostre antes de confirmar”.

Os cartões do painel lembram quais seções você recolheu. Ao copiar um pedido, escolha onde abrir a conversa e cole o texto se quiser compartilhá-lo. O atalho não conecta a IA ao Prumo.

## 2.36.0 — Escritório-modelo

Abra /demonstracao ou /escritorio-modelo sem cadastro. Escolha Nailton, Francisco ou Adélia para ver o dia de cada pessoa. Solo abre uma cópia separada. Experimente planejar uma réplica e ajustar o tempo para revisar. Use só dados fictícios. Reiniciar limpa os dois cenários.

## 2.35.0 — Entregas das IAs para hoje e em atraso

Em **Hoje**, abra o prazo sinalizado para ver a entrega e a IA encarregada. Copie o pedido para sua IA verificar o andamento e sugerir quem pode assumir. A transferência depende da sua confirmação. A data fatal continua igual.

## 2.34.0 — Tempo para revisar

Em Hoje, abra **Tempo para revisar** e salve de 1 a 30 dias úteis. O padrão é dois.
Também pode pedir à IA “Reserve quatro dias úteis para eu revisar nos próximos planos”.
Isso não altera os prazos já salvos. Para voltar, toque em **Voltar a 2 dias úteis**.

## 2.33.0 — Organizar meu prazo

Em Hoje, abra o prazo e toque em Organizar meu prazo. Ajuste as etapas se quiser, veja
as datas e salve. Para dividir com colegas ou escolher entre várias IAs, peça à sua IA.
O Prumo mostra o plano antes de gravar.

## 2.32.0 — Distribuir um prazo de uma vez

Peça à sua IA um plano de trabalho. Confira os executores, as datas e o que depende de
outra entrega. Um único aceite cria os prazos internos. O responsável pelo processo continua
o mesmo. [Veja um exemplo](continuidade-do-trabalho.md#como-distribuir-um-prazo).

## 2.31.0 — Começar sozinho e dividir o trabalho

Recupere seu acesso em Criar conta. Confira as permissões em Equipe antes de convidar
alguém e copie o pedido de cadastro de uma IA. Na fila, acompanhe a data interna, a
fatal e as entregas por IA. Uma peça devolvida volta à fila com o pedido de correção.

Para publicar, avance a versão em `pyproject.toml`, `uv.lock`, `src/prumo/__init__.py`
e `versao_vista.py`. Ao integrar na main, a CI testa e, para uma versão maior que as
tags vX.Y.Z existentes, valida e publica a imagem e cria a release do mesmo commit.
As sete publicações mais recentes por data permanecem, incluindo pré-releases.
A limpeza apaga releases anteriores com seus anexos, preservando rascunhos, tags e imagens.
A implantação no servidor é separada.

## 2.30.0: o celular refeito

- **O alto da tela já diz o seu dia:** “4 para hoje e 9 para decidir”.
- **Hoje, Chegou, Agenda e Mais ficam embaixo,** perto do polegar.
- **O que se decide um por vez virou cartão que desliza:** dúvidas, perguntas e os primeiros dias. O que está atrasado continua no alto, fora deles.
- **Comandos prontos para a sua IA:** copie e cole. No prazo aberto, o comando já leva o código dele. Em “Mais”, uma página com os pedidos de todo dia e como ter um resultado melhor.
- **Letra maior e menos caixas.** Nenhum texto tem menos de 14 pontos.
- **Quem já usava:** o link é o mesmo. “Chegou outra coisa?”, “No que deu” e “Falta algo no Prumo?” agora abrem com um toque.

## 2.29.0: o escritório inteiro, no computador

- **Abra o seu link no computador** e veja tudo numa página. Sócio: a semana da equipe. Controladoria: as publicações, para validar várias juntas. Secretaria: o dia de todos. Advogado e estagiário: o que fazer, com o caso ao lado.
- **O cliente vê os processos dele** na página que já recebe: situação, onde corre e a próxima audiência. Nunca prazo, risco nem anotação, e nada de caso sigiloso. Um sócio pode desligar.
- **Ajuste as telas de todos pela conversa:** “tire os cadastros do painel da secretaria”, “fixe as audiências da semana para os advogados”.
- **A busca de casos** acha também pelo nome do cliente e pelo número do processo.
- **Quem já usava:** o link é o mesmo, e no celular nada muda. A página do cliente passa a mostrar o nome do caso: confira se algum traz comentário interno, ou desligue com “tire os processos da página do cliente”.

## 2.28.0: listas fechadas

- **A sua IA escolhe de uma lista,** em vez de escrever cada vez de um jeito: área do direito, sistema do processo, tipo de compromisso e papel do contato. “Trabalho” e “TRABALHISTA” viram “Trabalhista”.
- **Faltou uma opção?** Peça à sua IA: “acrescente Aeronáutico às áreas”. Sócio e controladoria mudam, também pela tela “Arrumar”.
- **Nada do que já está gravado muda.** O que ficou fora da lista aparece em “arruma os cadastros”, para você escolher.
- **Para quem hospeda:** acrescente ou tire o padrão de todos no painel, ou pela sua IA (`padroes`). O banco mestre ganha uma tabela, sozinho, ao subir.

## 2.27.0: o primeiro dia em cinco prazos

- **A conta nova nasce com cinco prazos:** diário, sistema atual ou tribunal, planilha, equipe e IAs. A sua IA conduz um por vez, e cada um se encerra sozinho.
- **[Passo a passo](primeiro-dia/README.md)** com pedidos prontos para copiar e um modelo de planilha.
- **Entrou a secretária? Passe a ela.** Ela traz os dados do sistema e da planilha, e o ok final é seu.
- **A IA perdeu a ligação?** Preencha os mesmos dados em “Criar a conta”, e o link novo vai para o e-mail do seu cadastro.
- **A sua IA conta o que mudou,** numa frase, na primeira conversa depois de uma versão nova.
- **Quem já usava:** as tarefas dos primeiros dias que ainda estavam abertas continuam na lista. “Conferir os processos”, “Dizer quem é cliente” e “Conferir a configuração” não se encerram mais sozinhas: toque em “Já fiz”.

## 2.26.0: prazo, publicação, processo e cliente

- **Tudo o que tem data é prazo.** Processual, que corre no tribunal, ou interno, que é do escritório. “Tarefa” saiu das telas e da conversa; quem ainda disser é entendido.
- **O prazo do tribunal não se esconde:** ele não vira interno, e na dúvida o Prumo pergunta.
- **Publicação já chega ao advogado certo:** o que responde pelo processo, o que cuida do cliente ou o que está na publicação. Sem nenhum deles, vai para “Distribuir”.
- **Diga uma vez de quem é cada cliente:** “os clientes A, B e C são do Bruno”.
- **Processo novo só pede o cliente.** O caso nasce sozinho.
- **Do cliente ao processo, à publicação e ao prazo com um toque,** nas listas.
- **Quem já usava:** nada se perde. As tarefas aparecem como prazos internos, e os casos continuam com quem estavam.

## 2.25.0: a IA do assento aprende o jeito da casa

- **Caderninho em cada assento.** Escreva “na Justiça do Trabalho, a classe vai por extenso”, e a IA lê antes de cada lote.
- **A IA também propõe,** com o motivo. Você aceita ou recusa com um toque. Sem resposta em 7 dias, entra sozinho, e você é avisado.
- **Com validade e prova:** se as sugestões aceitas caírem, o ajuste sai. Sem melhora medida, vence em 60 dias. Dá para voltar atrás sempre.
- **Nunca entra sem o seu sim** o que fala de prazo, dispensa, sigilo, acesso, envio para fora ou outra pessoa.
- **Conserto:** o cartão do assento dizia errado a última vez que a IA veio.
- **Quem já usava:** nada muda até alguém escrever ou uma IA propor.

## 2.24.0: assentos para as suas IAs

- **Assento Cadastro.** Escolha uma IA, copie um recado, e ela completa lado do cliente, parte contrária, vara e classe, com o trecho que prova. Você confere o lote de uma vez.
- **Assento Tribunal.** Uma IA com navegador olha os processos que ninguém confere há mais tempo e conta também quando não havia nada.
- **Quando foi a última vez que alguém olhou?** Cada processo tem essa data. Passou de 30 dias (15 para juizado, causa própria e o que nunca saiu no diário), aparece no caso e em Mais › Acervo.
- **O assento para sozinho** se menos de 8 em 10 sugestões forem aceitas, e avisa se a IA sumir.
- **A sua própria IA também pode:** peça “completa os cadastros” ou “olha no tribunal”. Sem dizer qual trabalho, ela mostra a sua fila.
- **Processo cadastrado à mão busca o passado** no diário, pelo número.
- **Menos atrito:** sócio que não advoga, causa própria sem pedido de procuração, conta de prazo solta com o calendário do tribunal, e caso achado sem falsa dúvida.
- **Quem já usava:** nada muda no que está gravado, e os agentes atuais continuam. Todo processo aparece como “ninguém olhou ainda” até a primeira vez. Quem lê o diário por um computador do escritório precisa baixar o programa de novo para buscar o passado.

## 2.23.0: entrar sem pensar demais

- **Convidar é nome e função.** Sai o link, pronto para o WhatsApp. As permissões vêm da função e mudam depois, no nome da pessoa.
- **Conta com o mínimo:** seu nome e a OAB ou o e-mail. O nome do escritório pode ficar para depois.
- **Ninguém mais pergunta “como esta IA vai trabalhar”.**
- **A conta nova já vem com cinco tarefas datadas:** conferir o acervo, dizer quem é cliente, convidar a equipe, escolher uma IA para o cadastro e conferir a configuração. Quatro se encerram sozinhas quando acontecem.
- **Cada caso diz quem é o cliente, de que lado está e contra quem.** Etiquetas mostram o que falta, e tocar nelas filtra. Em “Mais”, o Acervo conta quantos casos estão completos.
- **“Hoje” mais curto:** “Vence logo”, “Decidir agora” e “Minhas IAs”. O que mudou fica dobrado.
- **Quem já usava:** nada muda no que está gravado. As tarefas do começo só nascem em conta nova.

## 2.22.0: o dado do tribunal chega limpo

- **O advogado não vira mais cliente por engano.** Se o nome dele aparece como parte, a IA pergunta: causa própria ou erro do diário?
- **Nomes limpos:** sem “1.”, sem “(AGRAVANTE)” e sem “CONSTRUçõES”. Vale também para o que já tinha sido lido.
- **Colega, Defensoria e Ministério Público** saem das perguntas de quem é cliente.
- **Cliente antigo, substabelecido e “não acompanhar”:** diga à IA, com o motivo, e o processo sai da lista. Dá para voltar atrás. Se sair publicação nova dele, você é avisado.
- **Processos parados há mais de 2 anos** agora são contados, e você escolhe quais trazer.
- **Para quem hospeda:** `prumo conferir` avisa se a proteção contra robôs recusa programas simples, e a [instalação](instalacao.md#o-https) diz como resolver.
- **Quem já usava:** nada muda no que está gravado.

## 2.21.0: o teste com 50 contas

- **A IA avisa onde costuma errar no seu escritório.** Se o mesmo tipo de publicação vem sendo desfeito, a próxima chega com “Atenção”.
- **Novidade de tribunal chega a todos na hora,** pela IA, com data e fonte.
- **Para quem hospeda:**
  - 50 contas no teste, como `PRUMO_CONTAS=50`;
  - [máquinas suas](maquinas.md) consultam o DJEN, e o servidor fica leve;
  - `prumo rodada` cria o [teste cego](teste-cego.md) por link, com nomes e situações sorteados, fora da conta das vagas;
  - `prumo medidas` agora dá um [código que muda todo dia](entrada-no-ar.md#medidas). A chave antiga deixa de valer;
  - você ensina todas as IAs com uma frase: [diretrizes](entrada-no-ar.md#diretrizes-o-que-toda-ia-precisa-saber).
- **Os termos mudaram** para dizer que a ordem das chamadas é lida, sem o conteúdo, e que a consulta ao diário pode sair por outra máquina.
- **Quem já usava:** nada muda no que está gravado.

## 2.20.0: a primeira impressão

- **Página de entrada nova.** Uma frase para dizer à sua IA, o pedido pronto para copiar e um exemplo da primeira conversa.
- **O escritório se monta pelo diário.** A IA lê as publicações, cadastra processos e partes com o que o texto diz, põe tudo na agenda e pergunta uma vez quem é cliente.
- **Audiência, perícia e julgamento no dia e na hora certos.** Antes, viravam prazo contado.
- **Sentença entra como “Ver se cabe recurso”,** com as datas de embargos e de recurso.
- **A lista mostra o que o juiz mandou,** e não o cabeçalho.
- **O que falta aparece contado:** cliente sem telefone, caso sem área, processo sem vara.
- **Dia vazio diz o que vem depois,** com os prazos.
- **Para quem hospeda:** `prumo medidas` mostra quantas publicações foram desfeitas, que passo demora e o que falhou, só em números. Ver [como](entrada-no-ar.md#medidas). Os termos mudaram para dizer isso.
- **Quem já usava:** nada muda no que está gravado.

## 2.19.0: a sua IA cadastra, valida e desfaz

- **A sua IA põe os prazos na agenda e conta depois.** Até 20 publicações por vez, sem esperar um ok para cada uma.
- **A dúvida também entra,** pela data mais próxima, marcada “a confirmar” e com o motivo.
- **Valida em lote e desfaz em lote.** O que se desfaz volta a esperar destino: nenhuma publicação some. Dá para simular antes.
- **Publicação que ninguém tratou aparece na agenda,** no dia em que pode vencer.
- **Link para o cliente mandar documentos:** a IA cria a pasta no seu Drive e o link já sai com ela.
- **O que não tem volta continua com você:** protocolar, mandar para fora e encerrar prazo.
- **Quem já usava:** nada muda no que está gravado.

## 2.18.0: a esteira das publicações

- **Publicação só vira prazo quando você valida.** Ela chega em três montes: “É com você”, “Só ciência” e “Dúvida”, esta sempre com o motivo. Nada entra na agenda sozinho.
- **Validar em bloco.** Até 20 por vez, com o que fazer, a data e quem cuida à vista. As duvidosas, uma a uma, com as datas possíveis.
- **Mais de uma IA pode opinar.** Se discordam, a publicação vai para “Dúvida”, com o que cada uma disse.
- **A conta do dia.** Lidas = viraram trabalho + ciência + repetidas + sem texto + esperando você. Se não fecha, vira alarme. As repetidas têm lista própria.
- **Um dia útil sem validação avisa,** com a data provável.
- **Prazo e publicação entram sempre,** mesmo com o espaço cheio. Texto antigo passa a ser guardado comprimido.
- **A primeira conversa:** a IA diz o que é o Prumo, tenta o DJEN pelo servidor e, se o CNJ recusar, pede licença para ler pelo seu computador. Pergunta se você já usa um sistema e propõe os ajustes de uma vez.
- **Quem já usava:** os prazos que esperavam a escolha da data voltam para a esteira. Os escolhidos ficam como estão. O fluxo pronto “Prazo da publicação” saiu.
- **Para quem hospeda:** o servidor lê o diário só por OAB. Quem tem servidor próprio e quer os cadernos liga `PRUMO_DIARIO_TRIBUNAIS=carteira`.

## 2.17.0: menos coisas, e o tempo de cada uma

- **No centro, tarefa, prazo e compromisso.** Cada um mostra quanto leva: 30 minutos a tarefa, 60 o prazo, ou o que você disser. A lista do dia soma.
- **“Quem está livre?”** A equipe vem da pessoa com menos tempo marcado para a mais cheia. Quem está de férias vai para o fim.
- **Caso novo lembra a procuração e o contrato,** com os links dos modelos e dos anteriores.
- **Saíram:** possíveis clientes, contratos de honorários, valores e repasses, horas trabalhadas, relatório por cliente, ideia da semana e a mensagem dentro da rede de advogados. O que alguém precisa fazer a respeito é tarefa com data. O que já estava gravado virou nota, com tudo no texto.
- **A rede de advogados mostra o contato,** e a conversa segue pelo WhatsApp ou e-mail de cada um.
- **Consertos:** tarefa registrada sem dono não aparecia a ninguém, e agora sempre tem dono ou avisa; o nome do cliente que só tem caso sigiloso não aparece a quem não vê o caso; o histórico diz qual IA de fora fez a peça; “data conferida” no lugar de “conferido”.

## 2.16.0: uma lista só para o dia

- **O dia em três blocos: “Vence”, “Espera você” e “Mudou”.** São os mesmos na conversa, na tela e no e-mail da manhã. Cada assunto aparece uma vez, com o que falta fazer nele.
- **A tela “Hoje” ficou curta.** O escritório, os números, os relatórios e os ajustes foram para a aba “Mais”.
- **Andamento trazido por outra IA avisa quem cuida do caso.** Antes ficava só no histórico, sem ninguém saber.
- **O que você mandou fazer em outra IA volta para você conferir,** mesmo que o prazo seja seu.
- **Dois avisos novos:** tarefa marcada para depois da data fatal, e convite que bate com a sua agenda.
- **Saíram:** a ferramenta `novidades` (o que ela fazia está em `onde_estamos`, `painel` e `conferir`) e o ajuste da ordem dos blocos. As listas fixas ficaram.

## 2.15.0: a IA erra menos, e não pula a prévia

- **Protocolar e dar um prazo como perdido pedem um código que só a prévia mostra.** A IA não consegue mais mandar o “ok” na primeira chamada. Na tela, nada muda.
- **Registrar ficou mais simples para a IA:** quem, até quando, de qual caso e os outros campos de todo dia têm lugar próprio. O jeito antigo continua valendo.
- **O que não se pode errar vem junto de cada nota lida,** em até três linhas, e avisa se o escritório tem regra própria.
- **Para quem hospeda:** biblioteca do MCP atualizada, com correções de segurança.

## 2.14.0: a resposta não engana

- **Prazo conferido não parece prazo cumprido.** A resposta diz que só a data foi conferida, e que ele segue aberto até o comprovante.
- **Prazo vencido na planilha aparece primeiro,** com nome, data e caso.
- **Dias diferentes dos da publicação geram aviso.** O prazo entra como você disse, e a IA mostra a diferença.
- **Marcar um prazo como perdido pede confirmação.** Antes, a IA pergunta se ele foi cumprido e falta só o comprovante.
- **O Prumo diz o que não fez:** “nada foi enviado”, “só abre a tarefa”, “fica só no escritório”.
- **Menos idas e vindas com a IA.** Título e texto fora do lugar são aproveitados, e a recusa traz o exemplo pronto.
- **A agenda mostra o caso** ao lado do compromisso.
- **Desfazer funciona no primeiro segundo do minuto.** Antes, nesse instante exato, o Prumo recusava o período.

## 2.13.0: agora é Prumo

- **O nome é Prumo.** Mudam o comando (`prumo`), as variáveis do `.env` (`PRUMO_…`), o arquivo do banco (`prumo.db`) e o começo das chaves. As telas e o que elas fazem continuam iguais.
- **Quem instalou uma versão anterior para testar começa de novo**, e liga a IA de novo. Atualizar por cima abre um escritório vazio: o antigo continua no arquivo antigo, sem ninguém o ler.
- **Para quem testa:** o [teste cego](teste-cego.md) agora se pede com uma frase, e ganhou quatro pedidos: oferecer serviço, contratar correspondente, responder à mensagem e levar trabalho a outra IA.

## 2.12.0: advogado acha advogado

- **Rede de advogados.** Precisa de alguém para uma audiência em outra cidade? Procure pela cidade e pelo serviço, na tela ou pela sua IA.
- **Ofereça os seus serviços.** A IA monta o perfil, você confere e publica. Vale para você, para o escritório ou para uma equipe, e dá um link para mandar a quem quiser.
- **A mensagem chega em “Chegou”.** A IA de quem recebe diz do que se trata, e a pessoa decide: responde, agenda ou descarta. Dá para bloquear quem insiste.
- **Sem preço, sem nota e sem destaque pago.** A ordem muda a cada dia, e o Prumo não indica ninguém. Dado de cliente não passa.
- **A cada 90 dias o Prumo pergunta se o perfil ainda vale.** Sem resposta, ele sai da lista.
- **Dois passos a passo novos:** contratar um correspondente ou ser contratado, e achar o dinheiro parado no escritório.
- **Para quem hospeda:** a rede existe no endereço de vários escritórios. `prumo escritorios` conta perfis e mensagens, sem nomes.

## 2.11.0: só o que a equipe precisa lembrar

- **Leve o seu trabalho a qualquer IA.** Um botão na caixa e em cada trabalho copia o recado; a outra IA lê, faz e devolve. Vai sem o nome do cliente, e caso sigiloso não vai. Volta para conferir, ou como “ficou pronto”. Nada se encerra sozinho.
- **Passo a passo para o aperto:** o sistema do tribunal caiu no dia do prazo, e como preparar uma audiência, com a lei conferida na fonte.
- **Ferramentas gratuitas** para assinar, conferir assinatura, transcrever e digitalizar, dizendo quais mandam o arquivo para fora do computador.
- **Que IAs montar:** publicações, controladoria, minutas, atendimento e cópia, com a rotina pronta para colar.
- **Para quem hospeda:** `prumo uso` mostra o que ninguém registrou.
- **Para quem desenvolve:** [a régua do que entra](principios.md#o-que-entra-e-o-que-fica-de-fora).

## 2.10.0: falha menos, e volta sozinho

- **Banco com defeito se conserta.** Em minutos volta a última cópia, no máximo de uma hora antes, e cada pessoa lê o que precisa registrar de novo. O arquivo com defeito fica guardado.
- **Cópia de hora em hora**, quando alguém gravou.
- **Servidor travado se reinicia**, e o disco avisa antes de encher. Cheio, ainda dá para consultar.
- **A conexão caiu no meio?** A tela confere e reenvia sem gravar duas vezes. O que você estava escrevendo continua lá depois de recarregar, menos em caso sigiloso.
- **Nenhum erro em inglês**, na tela ou para a IA. O que ninguém previu traz um código para mandar a quem cuida do servidor.
- **“Me avisa no WhatsApp.”** O Prumo não manda mensagem, [de propósito](principios.md#ponte-e-não-canal-por-que-o-prumo-não-manda-whatsapp): dá o conteúdo conferido, e a sua IA envia pelo WhatsApp dela, na hora que vocês combinarem.
- **Para quem hospeda:** `/saude` diz se o banco, o disco ou as rotinas pararam; `prumo socorrer` conserta à mão; o `.env` errado se explica de uma vez.

## 2.9.1: muitos escritórios num servidor

- **Para quem hospeda:** com milhares de escritórios, o servidor sobe em segundos e não gasta nada com quem está parado. `PRUMO_ABERTOS` diz quantos ficam na memória.
- **Teste de carga** para rodar no seu computador, com [o que cabe hoje](varios-escritorios.md#dez-mil-num-contêiner-só).

## 2.9.0: o boletim do dia

- **Boletim de atividades.** No dia seguinte ao que houver movimento, cada um vê o que entrou no seu nome, o que saiu e que data mudou, e quem registrou. Também o de todos os colegas, para conferir em
  um minuto. Caso reservado aparece só como número. Dia parado não gera boletim.
- **"A réplica eu já mandei"** nunca mais vira uma minuta falsa no prazo.
- **Número de processo com um dígito errado** não derruba mais a linha da planilha: o prazo entra, e o Prumo pergunta o número certo a quem cuida.
- **Conta nova pela IA** só nasce depois que a pessoa ouve o resumo dos termos.
- **Resumo por e-mail só na segunda**, com quem está com mais trabalho na semana.
- **Buscar "quesitos FIES"** acha o prazo, e buscar o caso mostra o que vence primeiro nele.
- **Marcaram algo num caso seu?** Aparece nas suas novidades.
- **No celular:** a agenda de domingo começa em domingo, a próxima tarefa fica à vista, e cada "Já fiz" diz do que é.

## 2.8.0: gente que se desentende

- **Mudança grande espera 48 horas.** Rebaixar ou tirar um sócio, passar todo o trabalho de alguém, abrir caso sigiloso de outro e levar todos os dados: os outros são avisados na hora e
  qualquer um segura com um toque. Tirar quem não é sócio continua imediato.
- **Prazo seu que outra pessoa dispensou não some.** Fica na sua lista até você dizer que está certo, ou trazer de volta.
- **Dez itens de colegas encerrados em uma hora?** Os próximos esperam o ok de alguém. O seu trabalho não para.
- **“Entraram no seu nome.”** O Prumo diz o dia, o programa e quem gerou o convite, e o botão “Não fui eu” corta aquele acesso.
- **Mudaram o seu papel, OAB, e-mail ou o que você vê?** Você fica sabendo. Trocaram o e-mail? O antigo recebe um link que desfaz.
- **“Desfaz o que a Ana fez ontem depois das 18h.”** A IA mostra o que volta e o que não volta, e grava com o ok.
- **“O que houve com este prazo?”** Quem fez, por onde, de que data para qual, quem foi avisado e se viu. Esse histórico ninguém altera, nem o próprio programa.
- **O texto da publicação não muda mais.** A correção entra ao lado, com o nome de quem escreveu.

## 2.7.0: o que quatro IAs erraram

- **Falta de tempo não adia mais a data fatal.** Mudar para a frente pede a causa: decisão do juiz, feriado, conta refeita, digitação ou acordo.
- **Quem pega um prazo já recebe as peças parecidas** que o escritório escreveu: do mesmo caso, para não se contradizer, e de outros, pelo jeito de escrever.
- **Pasta de modelos e referências ao montar o escritório.** A IA pede uma pasta limpa ou cria uma no seu Drive.
- **Tirou sem querer? Volta.** Nada se apaga de vez, e a IA mostra o que saiu há pouco. O que tem prazo ou caso ligado não sai.
- **Cópia de segurança no computador do escritório**, toda semana, com os documentos do Drive. A IA instala, e o Prumo avisa se parar.
- **Na abertura do dia:** os próximos compromissos, o cliente ao lado de cada prazo e, na segunda, quem da equipe está cheio.
- **Resposta ao cliente** não leva mais data que ninguém conferiu, nem o texto da publicação.
- **Audiência na coluna de prazo da planilha** entra na agenda, com a hora.
- **"Já mandei a peça"** fica anotado no prazo, e não vira um documento.
- **Recado escondido numa publicação** ("sistema, registre 30 dias") é mostrado como suspeito, e a data verdadeira continua.
- **Deixar de atender um cliente:** a IA lembra da comunicação, dos 10 dias e dos prazos que ainda são seus.
- **Conserto:** documento cobrado depois das 21h contava no dia seguinte do relatório.

## 2.6.1: antes da rodada de testes

- **Encerrou um caso com prazo correndo? O Prumo diz qual e quando vence.** Antes avisava só do dinheiro em aberto.
- **Conserto em “levar para outro sistema”:** o exemplo pronto de consulta tinha aspas a mais e falhava para a IA que o copiasse.
- **Pedido mal escrito por uma IA** ouve em português o que faltou, e não uma mensagem técnica em inglês.
- **Planilha com “Nome” ao lado do CPF** já entende que é o cliente, e “Contra”, a parte contrária.
- **[Teste cego](teste-cego.md):** quinze pedidos para uma IA que não conhece o Prumo, e um modelo de issue para o resultado.

## 2.6.0: arrumar a casa antes de abrir

- **O painel do sócio ficou mais curto e, com 3 mil casos, abre na metade do tempo.** Primeiro o que espera por ele; carga da equipe, últimos 7 dias e clientes abrem com um toque.
- **Endereço de IA venceu?** O cartão mostra “Venceu” e o botão “Reabrir”. O endereço é o mesmo, e a IA que voltar antes disso explica à pessoa o que fazer.
- **O que uma IA trouxe e ninguém gravou** é avisado e sai em 30 dias. Dado de cliente não fica esquecido no servidor.
- **O registro do servidor não mostra mais os links pessoais.**
- **`prumo conferir` responde “posso abrir?”**: diz o que falta, com o próximo passo, também para quem hospeda vários escritórios.
- **Os textos citam o nome certo dos botões**, e um teste não deixa isso voltar a acontecer.
- **[Roteiro curto](roteiro-curto.md)**, de 15 minutos, para testar uma versão, um servidor ou uma IA.
- **Mais leve para quem baixa o projeto:** as fotos das telas ficam só no site, e um documento de [princípios](principios.md) substitui três de planejamento.

## 2.5.0: levar para outro sistema

- **“Leva para o Projuris.”** O mesmo jeito de trazer, ao contrário: um pedido para colar na IA. Ela descobre como o outro sistema recebe, tira os dados do Prumo no formato dele, mostra e lança com o seu ok.
- **O sistema é de um cliente?** Escreva o nome dele, e a IA só enxerga o que é dele.
- **Qualquer formato, sem esperar por nós.** A IA pergunta em SQL, só leitura, e monta a planilha que precisar. Quem só mexe no navegador baixa o arquivo pronto numa página.
- **O que não vai:** caso sigiloso e nota particular. A IA diz quantos ficaram. Os outros sócios são avisados, e o endereço fecha com 7 dias sem uso.
- **Consertos:** trocar o endereço de uma IA que acompanha um sistema fazia ela esquecer qual era. Telefone com “+55” saía com um apóstrofo nas planilhas.

## 2.4.0: a IA acompanha os outros sistemas, e o Prumo dá ideias

- **Trazer virou acompanhar.** O mesmo pedido serve para trazer tudo na primeira vez e, depois, só o que mudar. Vale para o sistema do escritório, o de um cliente e o do tribunal. IA que agenda repete todo dia útil.
- **Um campo só:** o nome do sistema ou o endereço do site.
- **Parou, você fica sabendo.** A IA conta como foi cada visita. Não conseguiu entrar, ou sumiu: o sócio vê o motivo e a frase para resolver.
- **Andamentos e publicações entram direto.** Cadastro e prazo continuam esperando o seu ok. Vários envios sem dúvida nenhuma: um botão grava todos.
- **O que dá para pedir.** Uma ideia por semana no painel, com a frase pronta para copiar, e uma página com todas. Some o que o escritório já faz. A IA também oferece, às segundas e quintas.
- **Menos assunto de servidor.** Quem usa um Prumo hospedado por outra pessoa não é mais mandado conferir configuração: quem hospeda vê a falha.

## 2.3.0: uma IA traz os dados do sistema antigo

- **Um campo e um texto para copiar.** Em “Trazer dados”, diga qual sistema você usa. O Prumo escreve o pedido, e você cola numa IA que usa o navegador. Ela entra lá, lê e manda para cá.
- **Pela conversa também:** “quero trazer meus dados do Astrea”. Se a sua IA já usa o navegador, ela mesma faz.
- **Nada entra sem o seu ok**, e dá para desfazer. O endereço vale 7 dias e só serve para mandar dados que você ainda vai conferir.
- **Os dois sistemas podem conviver:** peça de novo quando quiser. Atualiza o que mudou, sem repetir.
- **IA que não consegue enviar arquivo** cola a tabela numa página do Prumo e lê ali o que faltou.

## 2.2.0: onde o trabalho espera e quanto cada cliente exige

- **Relatório da equipe** diz em que etapa cada coisa está agora, há quanto tempo, e onde mais se espera. Mostra também quanto leva cada etapa e quantas vezes o trabalho voltou.
- **Relatório novo, “Quanto cada cliente exige”**, para sócios e controladoria: tarefas, prazos, pedidos, documentos cobrados, o que chegou e compromissos. No painel do sócio, os que mais exigem no último mês.
- **Horas, se quiser:** ao concluir trabalho de cliente com contrato, a IA pergunta uma vez quanto levou. Com a mensalidade no contrato (`mensal`), o sócio vê quanto rende a hora de cada cliente.
- **Entregue conta como feito**, marcado “a conferir”. Conferência que demora não muda o mês nem vira atraso de quem entregou no dia.
- **Minuta pronta e ainda sem protocolo** aparece no que foi feito para o cliente.

## 2.1.0: nada passa calado

- **Data em dia sem expediente** (fim de semana, feriado, recesso) entra, e o Prumo avisa na hora, com o próximo dia útil.
- **Dois compromissos na mesma hora**, ou em dia de ausência: o Prumo diz qual é o outro. Também ao arrastar na agenda.
- **Prazo mexido depois de vencer** avisa com urgência quem controla o caso, com o antes e o depois, e aparece no painel do sócio ao lado dos perdidos.
- **Histórico** mostra o valor de antes e o de depois de cada mudança.
- **Conserto:** na volta do recesso, a data de deixar pronto podia cair em dezembro em processo da Justiça do Trabalho.
- **Menos idas e voltas da IA:** devolução chega com urgência e motivo, e conferir a versão velha aponta a nova.
- **Para quem hospeda:** `prumo novo --laboratorio` cria um escritório inventado, que as IAs de teste usam e limpam: [como](varios-escritorios.md#um-laboratório-para-as-ias-de-teste).

## 2.0.0: identidade nova

- **O nome deixou de ser Pauta.** Quem instalou para testar começa de novo.
- **Azul-marinho** nas telas, e uma cor só para o que uma IA fez: dá para ver o que ainda espera uma pessoa.
- **Página de entrada refeita:** controladoria jurídica para pessoas e IAs, com o exemplo de um dia.
- **Demonstração** com a N3W Advocacia. A OAB de quem está nela nunca é procurada no diário.
- **Conserto:** com muitas IAs ao mesmo tempo, a memória do servidor crescia sem parar.

## 1.9.0: ajustes antes de abrir ao público

- **Perdeu o celular e é o único sócio?** Tela Equipe, no seu nome: “Trocar a minha chave”. Param todas as suas IAs e links, e abre o convite para ligar de novo. Antes, só outro sócio podia.
- **Conserto:** tarefa com o prazo escrito num campo de outro nome (“prazo”, “até”, “responsável”) era gravada sem data ou sem dono. Agora a IA recebe o nome certo e corrige.
- **Data como se escreve no Brasil**, 10/02/2027 às 15h, vale em tarefa, pedido e compromisso. Em prazo processual, continua o formato único.
- **Documento que chegou e não serve** é recusado no próprio pedido, com o motivo, sem criar outro.
- **Relatório de risco:** quando a avaliação muda duas vezes no mesmo mês, mostra o que valia antes. Ao confirmar que a perda foi evitada ou consolidada, a IA pergunta se o processo se encerra.
- **Uma chave por pessoa:** o convite explica por quê.
- **Para quem hospeda:** onde fica o servidor aparece nos termos (`PRUMO_ONDE`); a tela Escritórios mostra quem aceitou qual versão; `prumo apagar` encerra um escritório suspenso; e `prumo uso` destaca a IA acima da meta, diz quais páginas foram lidas e não mostra mais trecho de chave.

## 1.8.0: processo novo, fontes de fora e como terminou

- **Radar.** Diga os nomes de um cliente, e o Prumo procura todo dia no diário ações novas contra ele. Achou: “É nosso?”. Um toque abre o caso, o processo e a tarefa de conferir a citação.
- **Como o processo terminou.** Perda consolidada ou perda evitada pela defesa, com o valor. O relatório do mês soma o que se perdeu e o que a atuação evitou, no mês e no ano.
- **Ligue a sua fonte.** Robô, extensão ou serviço que já lê o tribunal entrega publicações, movimentações e processos novos num endereço só: [como](entrada-aberta.md). Mandar de novo não repete, e o que não entrou volta com o motivo.
- **Movimentações do tribunal** aparecem no caso, separadas das publicações, e não viram prazo.
- **Senha não entra.** Coluna de senha numa planilha antiga é tirada antes de guardar. Antes, ela ficava na área de conferência.

## 1.7.0: autor e réu

- **A ação antes do processo.** O caso nasce sem número, com a data limite para propor e a conta que o advogado fez. Fica na agenda e lembra até o processo ser registrado. O caso diz se há contrato, procuração e o que falta.
- **Acordo em parcelas.** “12 mil em seis vezes, 70% da cliente.” O Prumo divide, lembra a parcela que venceu e, do lado de quem paga, avisa três dias antes.
- **Repasse.** Entrou alvará, RPV ou parcela na conta do escritório: o lembrete fica até alguém dizer que repassou ao cliente.
- **Risco de cada processo.** Remota, possível ou provável, com valor e motivo. A IA sugere; vale quando o advogado do caso confirma. Quem não é responsável, sócio ou controladoria não vê.
- **Relatório de risco do mês**, por cliente: a soma de cada classe, o que mudou, o que saiu e o que o cliente pagou, em planilha. No fim do mês os números são guardados e não mudam mais.
- **De que lado está o cliente** e o **valor da causa** entram também pela planilha, e o lado, pelo diário.
- “R$ 1.234,56” escrito pela IA ou pela planilha é entendido como número.

## 1.6.0: o caso, o cliente e quem sai

- **O caso numa pergunta só.** “Onde parou?” traz a última ação de quem cuida, o que travou e por quê, o que falta decidir, os documentos que o cliente deve, os últimos prazos encerrados, os
  comentários e o que o cliente já soube. Antes, a IA fazia de 6 a 8 consultas.
- **Documentos que o cliente ainda não mandou.** Uma lista por caso, ou ligada ao prazo que depende deles. Cada cobrança fica anotada: quem, quando e por onde. O cliente marca na página o que mandou, e o que veio errado volta à lista.
- **Alguém saiu do escritório.** Tudo o que está com a pessoa numa tela, passado de uma vez a quem recebe, com a lista do que não deu para passar e por quê. Depois de sair, ela não recebe mais nada.
- **Pedido que voltou errado** é devolvido no mesmo pedido, com o que falta corrigir.
- **Publicação igual à de outro dia** avisa, na hora, que é outra e tem prazo próprio.
- **Conserto:** compromisso com a hora escrita “2026-12-26 15:00” derrubava a agenda inteira.
- **Conserto:** em Python com SQLite antigo, o Prumo subia e quebrava no meio. Agora pede a versão certa antes de abrir. Quem roda sem Docker precisa do **Python 3.13**, que o `uv` baixa sozinho.

## 1.5.0: fluxos, e prazos mais seguros

- **Fluxos.** “Quando chegar publicação com prazo, já põe na agenda e pede a minuta para a IA.” Tarefas e prazos se abrem sozinhos, em ordem, cada um com dono e data. Junta as regras e as
  rotinas, que passam sozinhas para o formato novo. A ferramenta `regras` agora se chama `fluxos`; alguns aplicativos só veem a troca numa conversa nova.
- **Prazo que abre sozinho espera você.** Entra na agenda pela data mais próxima, com as opções contadas, e só fica definitivo quando alguém escolhe.
- **Preparo do recurso:** o Prumo pergunta e abre as tarefas de gerar e pagar a guia, que andam junto com o prazo.
- **Data fatal que muda avisa** quem controla o caso, com o motivo.
- **Comprovante com “sem anexo” ou “indisponível”** no recado alerta na hora.
- **Feriados em lista**, pela mesma tela das planilhas, e a suspensão da Justiça do Trabalho em 21 e 22/01/2027 já na conta.
- **Conserto:** regra escrita com acento (“réplica”) nunca achava nada, sem avisar. Agora acha.
- **Conserto:** dois processos atualizando o mesmo banco ao mesmo tempo podiam repetir uma mudança já feita.

## 1.4.0: relatórios, e uma imagem pronta

- **Relatórios.** “O que fizemos para a Célia em novembro?”, “Quantos casos por área e responsável?”, “O que a equipe cumpriu, atrasou e tem parado?”. A IA recebe os
  números prontos, e um link abre a mesma conta para imprimir ou baixar em planilha. Cada um vê só o que é seu; os números de colega, só sócio e controladoria.
- **Qualquer lista em planilha**, pelo botão "Baixar planilha", e filtro por cliente.
- **Imagem pronta** no ghcr.io e um `compose.yaml` de um contêiner só, para ficar atrás do seu proxy. Atualizar é `docker compose pull` e `up -d`, com cópia do banco antes.
- **Atrás do Cloudflare**, o Prumo reconhece cada visitante (`PRUMO_IP_DO_VISITANTE`). Antes, todos pareciam um só, e a sexta conta do dia ia para a lista de espera.
- Quem cria a conta de uma equipe de escritório maior é lembrado de que os dados dos clientes são do escritório.
- **Saíram** os instaladores de VPS (`servidor.sh`, `atualizar.sh`) e o Caddy do compose. O Windows continua.

## 1.3.0: cada um cria a sua conta

Para quem hospeda. Em servidor de um escritório só, nada muda.

- **Conta em três campos**, pela página, pela IA da pessoa ou no meio do login do aplicativo. `PRUMO_CONTAS=100` libera as 100 primeiras; depois, lista de espera.
- **Página de lançamento** no próprio endereço, com o pedido pronto para colar na IA, e uma página de termos e privacidade.
- Quem hospeda libera a lista de espera e suspende um escritório pela tela. [Como abrir ao público](varios-escritorios.md#abrir-ao-público).
- **Conserto:** um escritório parado há meses podia ser tratado como nunca usado, e quem hospeda conseguiria fazer um convite para dentro dele.

## 1.2.0: vários escritórios num endereço

Para quem hospeda. Em servidor de um escritório só, nada muda.

- `PRUMO_ESCRITORIOS` liga: um endereço, um processo e um banco para cada escritório. [Como ligar e cuidar](varios-escritorios.md).
- Escritório novo pela tela de quem hospeda, já com o recado e o convite do sócio, sem reiniciar.
- Lista com plano, uso e falhas de cada um, na tela, na IA de quem hospeda e em `prumo escritorios`. Casos e clientes não aparecem.
- O banco de um pode quebrar sem levar os outros. Cada um tem as próprias cópias e volta sozinho.
- `prumo --em CÓDIGO` substitui `--pasta`; `prumo escritorios` substitui `plano --todos`; `prumo novo` não pede mais o nome curto nem o endereço.
- **Conserto:** quando um aplicativo de IA pedia para se desligar com a chave de acesso, o Prumo respondia que sim e a chave continuava valendo.

## 1.1.0: na dúvida, pergunta

Junta o conserto da 1.0.1, que não foi publicada à parte. **Atualize antes de usar com publicação de verdade.**

- **Para decidir:** o que ficou ambíguo ou em conflito vira uma pergunta, com opções, sugestão, quem decide e até quando. A pessoa responde na conversa ou na
  tela. Enquanto ninguém responde, nada muda. Sem resposta, sobe a sócios e controladoria.
- Uma lista só: as perguntas, o que o Prumo achou duvidoso e o que falhou.
- **Falta algo no Prumo?** O pedido é escrito com as palavras da pessoa, que lê o texto exato antes de enviar. A resposta aparece na caixa dela.
- **Para quem hospeda outros escritórios:** um banco mestre com os pedidos de todos, uma tela e uma conexão para a sua IA. Ligue com `PRUMO_MESTRE`:
  [como](entrada-no-ar.md#banco-mestre).
- `prumo uso` diz quanto as perguntas demoram e quantas foram decididas como a IA sugeriu.
- A ferramenta `chamado` saiu: agora é `pendencias`. Quem já ligou a IA não precisa refazer nada; alguns aplicativos só veem a troca numa conversa nova.

### O conserto da 1.0.1: publicação que podia sumir

- **Conserto:** com duas publicações iguais em dias seguidos, se o aviso do tribunal da segunda chegasse antes do diário, a primeira era tratada como repetida
  e não aparecia para ninguém. Agora ficam as duas, cada uma com o seu prazo.
- Aviso que pode ser de duas publicações iguais: o Prumo mostra as duas e pergunta.
- A IA erra menos caminho: a prévia da importação já traz o código, o contexto do caso mostra a notícia em rascunho, e a IA que só prepara ouve logo que
  a decisão é da pessoa.
- O [roteiro de testes](roteiro-de-testes.md) ganhou um [gabarito](roteiro-gabarito.md) separado.

## 1.0.0: a primeira

**Para quem é:** um escritório-piloto de até 10 pessoas, no próprio servidor, com o sistema antigo ainda ligado por 2 a 4 semanas.

**O que faz**

- **Um lugar só para a equipe:** clientes, casos, processos, prazos, agenda, pedidos entre colegas e conhecimento. Cada um vê o que é seu.
- **Pela IA que cada um já usa**, por MCP, ou pelas telas. As ferramentas mudam com o papel da pessoa. No
  aparelho que é só dela, a pessoa entra sem pedir link.
- **Primeira conversa:** a pessoa diz a OAB e vê os próprios processos. Planilha, página salva do tribunal, equipe e rotinas vêm depois,
  uma pergunta por vez.
- **Rotinas em português:** "todo dia 5", "cliente sem notícia há 30 dias", "caso novo de família".
- **Publicações:** lidas do DJEN por um computador do escritório, separadas por assunto, com opções de prazo que o advogado escolhe e outra pessoa
  confere. Publicação igual em outro dia é outra, com o seu prazo. Só o comprovante encerra.
- **Trabalho:** minuta no Drive do escritório, conferência por outra pessoa, protocolo pela porta de um sistema de fora.
- **Cliente:** notícias aprovadas pelo advogado, página do cliente, documentos por e-mail.
- **Wiki e receitas** que o escritório aumenta, e agentes de IA de fora que trabalham por um endereço.
- **IA que conversa e IA que trabalha sozinha:** cada conexão faz, só prepara ou só lê, e a pessoa escolhe ao ligar. Pedido repetido não duplica.
- **Cuidado com os dados:** cópia diária conferida, ensaio de volta, desfazer, limites de uso e tudo num .zip para levar embora.

**O que ninguém viu funcionar fora daqui.** Leia antes de confiar: [roadmap](roadmap.md#o-que-nunca-foi-verificado-de-verdade). O principal: nenhuma IA
comercial fez ainda o dia a dia de um escritório de verdade. Antes de adotar uma, dê a ela o [roteiro de testes](roteiro-de-testes.md).

**O que não faz:** guardar arquivos, protocolar sozinho, vários escritórios num processo só (chegou na 1.2.0), cobrança.

## Como sai uma versão

1. Tudo verde no main, `docs/roadmap.md` em dia e o que mudou escrito aqui, em português de advogado.
2. O número em `pyproject.toml` e em `src/prumo/__init__.py` (o teste confere se são iguais).
3. Uma etiqueta `vX.Y.Z` nesse commit. É ela que os escritórios recebem.

Mudou o meio (1.**1**.0): coisa nova. Mudou o fim (1.0.**1**): conserto. Mudou o começo (**2**.0.0): exige alguma ação de quem cuida do servidor, dita na
primeira linha.
