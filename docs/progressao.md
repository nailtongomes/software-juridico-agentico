# Progressão: como o Prumo mudou, e por quê

O [roadmap](roadmap.md) diz onde estamos; as [decisões](decisoes.md) explicam cada escolha. Esta página junta as duas pontas: **o que provocou cada virada**, quem opinou, o que se conferiu e o que se decidiu.

Como usar: a cada rodada de opinião, teste ou entrevista, entra uma seção no fim. Opinião de fora é guardada inteira em `docs/pareceres/DATA/`, sem retoque, e **só vira decisão com número D-xx** (D-288).

## As viradas até aqui

| Quando | O que provocou | O que mudou | Onde está |
|---|---|---|---|
| 21/12 | premissa do dono do projeto: cada advogado já tem a sua IA | caderno compartilhado, conversa em primeiro lugar, tela como plano B, nenhuma IA dentro | [princípios](principios.md) |
| 22/12 | tribunal recusa servidor de fora, e falha calada custa prazo | leitura do diário com alarme, plano B no computador do escritório | [fontes](fontes-judiciais.md) |
| 22 a 24/12 | “o que o agente já tem, não precisamos reproduzir” | arquivo fica no Drive; scripts viram receitas; IA de fora entra por endereço próprio | D-98 |
| 25/12 | primeiro teste por outra IA achou publicação igual sumindo | cada publicação tem o próprio prazo, e igual não apaga a anterior | 1.0.1 |
| 26/12 | “muito complicado ficar pedindo isso ao usuário” | sai o botão que lia a tela; entra um pedido pronto para a IA da pessoa | D-218 |
| 26 e 27/12 | testes cegos, com 4 e depois 5 IAs | data fatal só anda com causa do processo; “já mandei” nunca vira peça | R-376, 2.9.0 |
| 27/12 | “gente é a parte mais difícil” | contagem de 48 horas com aviso para o que machuca | 2.8.0 |
| 27/12 | “só entra o que precisa ser memorizado e compartilhado” | a régua, com teste que conta ferramentas, tipos e dependências | D-262 |
| 27/12 | advogado quer aumentar a receita | rede de advogados, declarada exceção à régua | D-269 |
| 28/12 | “ainda não estou convencido, quero simplificar” | dez consertos viram uma lista só: Vence, Espera você, Mudou | D-283 |
| 28/12 | entrevista e cinco pareceres | **em aberto**: [abaixo](#28122026-entrevista-e-cinco-pareceres) | a decidir |

O desenho que se repete: a cada rodada entrou função, e o que resolveu foi tirar.

## 28/12/2026: entrevista e cinco pareceres

### Entrevista, primeira rodada

O dono do projeto disse o que precisa saber todo dia. Conferido na 2.16.0, com diário simulado:

| O que ele quer saber | Hoje |
|---|---|
| Compromissos e prazos de hoje | sim |
| Reler um período sem duplicar | sim, até 90 dias |
| Houve falha na captura | sim, o alerta fica até resolver |
| Publicações ignoradas por repetição | não: só a contagem, sem dizer quais nem por quê |
| Tudo classificado e distribuído | em parte: a conta do dia não fecha |
| Validar várias de uma vez | não |
| Quem está livre | mal: quem está de férias parece livre |
| Processo parado, cliente sem informação | só se alguém criar a rotina |

A frase que guia: **“Nada pode ficar sem gravar ou informações se perderem. A confiança no sistema depende disso.”** A segunda rodada de perguntas espera resposta.

### Os cinco pareceres

Pedido do dono do projeto a cada IA: opinião honesta sobre enxugar, errar menos e entregar uma experiência que sobreviva a IAs cada vez melhores.

| Quem | Leu o código? | Em uma frase |
|---|---|---|
| [Claude Duet](pareceres/2026-12-28/claude-duet.md) | sim, na 2.15.0 | congelar funções e fechar permissão, estado e autoria antes de abrir |
| [Dot](pareceres/2026-12-28/dot.md) (ChatGPT) | não | ser o plano de controle: fila, entrega, revisão e prova separadas |
| [Dev Nael](pareceres/2026-12-28/dev-nael.md) | não diz | linha de produção puxada; correspondentes e financeiro viram extensão |
| [Hermes](pareceres/2026-12-28/hermes.md) | não | não é onde a IA trabalha, é onde o trabalho dela pode ser confiado |
| [Muse](pareceres/2026-12-28/muse.md) | não | cartório, e não escritório: o valor está nos “nãos” |

**Leia com três ressalvas.**

1. Todos falam da 2.15.0. A 2.16.0 já resolveu parte.
2. Concordar com “sem IA dentro” pesa pouco: era a tese de quem perguntou, e quem respondeu são IAs.
3. **A pergunta era enxugar, e as respostas mais somam do que tiram.** Só o Dot estima de 7 a 15 semanas de uma pessoa; o Dev Nael, de 5 a 8. E nenhum tratou do que a entrevista pôs em primeiro lugar: a conta do dia, as repetidas com o motivo, o processo parado, o cliente sem notícia.

### Onde concordam e onde divergem

| Assunto | Claude Duet | Dot | Dev Nael | Hermes | Muse |
|---|---|---|---|---|---|
| Nenhuma IA dentro | sim | sim | sim | sim | sim |
| Tirar do caminho o que não é controladoria | congelar | não ampliar | extensão | dispersa | cortar |
| Rede de advogados | congelar | manter simples | extensão | cruzar com conflito, ou sair | ampliar, com preço |
| Separar quem fez de quem responde | sim | sim | sim | sim | sim |
| Trabalho com prazo de devolução, que volta sozinho | sim | sim | sim | contrato de tarefa | sim |
| Receita com data da última conferência | sim | sim | não cita | sim | versão |
| A conferência humana vira o gargalo | sim | sim | sim | sim | em parte |
| Cobrar pela cópia de segurança | sim | só o extra | sim | nunca | sim |

### O que afirmaram, conferido na 2.16.0

Cada linha foi repetida num escritório de teste ou lida no código.

| Afirmação | De quem | O que se viu |
|---|---|---|
| Honorário de R$ 4.500 de outro cliente aparece no caso do João | Claude Duet | **Não é vazamento.** É dado inventado que se contradiz na demonstração: o valor lançado no caso não bate com o contrato. Falta corrigir a demonstração |
| Secretária vê o valor do contrato | Claude Duet | **Confirmado.** Controladoria também |
| Pela busca se acha o nome do cliente de caso sigiloso | Hermes | **Confirmado**, também para secretária e advogado que veem os casos do escritório. O estagiário não acha |
| O Prumo diz “conferido” sem ninguém conferir | Claude Duet | **Palavra ruim, dado certo.** Ali, “conferido” é a data do prazo, e não a entrega |
| Peça feita por outra IA sai no nome da pessoa e sem quem confira | Claude Duet | **Metade resolvida.** Agora alguém confere (R-442). O histórico ainda não guarda qual IA fez |
| Tarefa passa da data fatal sem aviso | Muse | **Resolvido** (R-444). Avisa, não trava |
| Pedido de audiência não cruza com a agenda | Hermes | **Resolvido** (R-443). O conflito entre partes continua com a pessoa, porque a mensagem não leva nomes |
| Sem espaço, nem prazo nem publicação são gravados | Claude Duet | **Confirmado**, a 125% do plano. Contraria a frase que guia |
| IA que some segura o trabalho | Claude Duet e outros | **Confirmado.** Há alerta em um dia (R-136), mas a tarefa não volta sozinha |
| Carnaval conta como dia útil | Dev Nael | **Confirmado, com aviso.** Foi decisão: varia por tribunal |
| Claude erra 7,9% das chamadas | Claude Duet | **Procede.** Somando os três servidores, 6,9%. O roadmap trazia 1,3%, por porcentagens postas na linha errada; corrigido |

### Proposta para cada ponto

Nada aqui está decidido. A coluna da direita recebe o D-xx, ou o motivo da recusa, depois da segunda rodada da entrevista.

| Ponto | Recomendação de quem desenvolve | Por quê | Decidido |
|---|---|---|---|
| A conta do dia fecha: lidas = com prazo ou tarefa + ciência + repetidas + por classificar | **fazer primeiro** | é o que ele pediu, e uma IA sozinha não prova o que faltou | |
| Desligar rede, risco, contratos e valores, esforço por cliente | **fazer**, guardando os dados | menos caminho para errar, e resolve o honorário à vista da secretária | |
| Plano cheio nunca recusar prazo ou publicação | **fazer** | custa pouco; perder um prazo custa muito | |
| Gravar qual IA fez a peça | **fazer** | o campo já existe no histórico, vazio neste caminho | |
| Trocar “conferido” por “data conferida” | **fazer** | uma palavra | |
| Teste que cruza cada saída com cada papel e campo restrito | **fazer**, depois do corte | o honorário à vista apareceu em duas rodadas (2.6.0 e 2.15.0), por portas diferentes | |
| Esconder o nome do cliente que só tem caso sigiloso | **fazer** | o nome já conta o segredo | |
| Data da última conferência em cada receita | **fazer** | uma linha de texto, e receita velha engana | |
| Tarefa que volta sozinha quando a IA some | adiar | só importa com duas IAs na mesma fila; hoje há o alerta | |
| Contrato em OpenAPI, com as ferramentas geradas dele | adiar | semanas de obra para quem ainda não pediu | |
| Reescrever tudo como um “item de trabalho” | adiar | muda o centro do sistema sem um escritório usando | |
| Aviso automático para acordar a IA de fora | manter fora | já descartado pelo risco; há a lista do que mudou | |
| Contar o Carnaval como feriado sozinho | manter fora | varia por tribunal; o aviso fica | |
| Rede com preço e reputação | manter fora | regras da OAB (R-429) | |
| Cobrar pela cópia de segurança | decisão do dono do projeto | sugestão: cópia básica e saída dos dados sempre inclusas | |

**Como saber se deu certo:** 30 dias de publicações reais, lado a lado com o sistema atual, e nenhuma faltando.
