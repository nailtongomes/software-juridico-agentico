# Progressão: como o Prumo mudou, e por quê

O [roadmap](roadmap.md) diz onde estamos; as [decisões](decisoes.md) explicam cada escolha. Esta página junta as duas pontas: **o que provocou cada virada**, o que se conferiu e o que se decidiu.

Como usar: a cada rodada de opinião, teste ou entrevista, entra uma seção no fim. Opinião de fora fica com o dono do projeto: aqui entra só o que se conferiu nela, e **nada vira decisão sem número D-xx** (D-288).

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
| 28/12 | entrevista com o dono do projeto | tarefa, prazo e compromisso no centro; publicação passa por validação; contratos e financeiro saem: [abaixo](#28122026-a-entrevista) | D-289 a D-293 |
| 28/12 | “encher a agenda, a pessoa grita e se ajeita; esquecer publicação é imperdoável” | a IA da pessoa cadastra, simula, valida e desfaz em lote; a dúvida entra a confirmar | D-301 a D-304 |

O desenho que se repete: a cada rodada entrou função, e o que resolveu foi tirar.

## 28/12/2026: a entrevista

### Primeira rodada: o que ele precisa saber todo dia

Conferido na 2.16.0, com diário simulado:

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

A frase que guia: **“Nada pode ficar sem gravar ou informações se perderem. A confiança no sistema depende disso.”**

### Segunda rodada: o que ele decidiu

| Assunto | Resposta | O que muda |
|---|---|---|
| Tamanho | até umas 500 publicações por dia; não há sistema para comparar | a conferência é contra o próprio DJEN; o espaço padrão, de 200 MB, encheria em cerca de um mês |
| Quem valida | a publicação entra classificada, e uma pessoa diz se vira prazo | prazo não entra mais sozinho na agenda |
| Como valida | em bloco, com foco no que é, sem dúvida, providência a favor do cliente | hoje é uma por vez |
| Silêncio | batimento da carteira a cada 30 dias: processos há mais de 60 dias sem movimentação, clientes há 30 sem mensagem; vários processos, um resumo com link | hoje só com rotina criada |
| Rede de advogados | mais simples: ajudar a conectar advogados | encolhe |
| Risco | é importante | fica |
| Contratos e financeiro | podem sair; viram tarefa, com a referência dos anteriores | saem |
| Esforço | um tempo padrão por tarefa, 30 ou 60 minutos | sai o relatório de horas |
| Centro do sistema | “a unidade básica e central é a tarefa, prazo, compromisso” | o resto existe para servir a ela |

### O que se conferiu, de opiniões de fora

| Ponto | O que se viu na 2.16.0 | Proposta |
|---|---|---|
| Honorário no caso errado | não é vazamento: a demonstração se contradiz | corrigir a demonstração |
| Secretária e controladoria veem o valor do contrato | confirmado | resolve-se com a saída dos contratos |
| A busca acha o nome do cliente de caso sigiloso | confirmado, menos para o estagiário | esconder |
| “Conferido” quando só a data foi conferida | a palavra engana, o dado está certo | “data conferida” |
| Peça de outra IA sai no nome da pessoa | alguém já confere (R-442), mas o histórico não guarda qual IA fez | guardar |
| Plano a 125% recusa prazo e publicação | confirmado; contraria a frase que guia | nunca recusar |
| IA que some segura a tarefa | confirmado; há alerta em um dia (R-136) | adiar: só importa com duas IAs na mesma fila |
| Interface formal para programadores (OpenAPI) | não há | adiar até alguém pedir |
| Carnaval conta como dia útil, com aviso | confirmado | manter: varia por tribunal |

### O que foi aprovado, em três entregas

| Entrega | O quê | Situação |
|---|---|---|
| 1. O corte | sai o que não serve a tarefa, prazo e compromisso; tempo de cada item; quem está livre; quatro consertos | feita na 2.17.0 |
| 2. A esteira e a conta do dia | publicação classificada, validada em bloco por uma pessoa, e só então prazo; nada recusado por falta de espaço | feita na 2.18.0 |
| 3. O batimento da carteira | a cada 30 dias, processos parados e clientes sem notícia | a seguir |

O corte tirou código, telas e regras, e achou um defeito calado: tarefa registrada sem dizer de quem era não aparecia na lista de ninguém.

### A primeira conversa

O dono descreveu como quer que comece: a pessoa diz à IA dela “coloca meu escritório no Prumo”, e a IA faz o resto. Foi nesta entrega, com três escolhas dele:

- **Captura pesada e guarda de arquivos são serviço contratado.** O servidor não foi feito para essa carga (D-298).
- **A autoria é dele, a oferta é da empresa** (D-300).
- **Uma base de diretrizes que ele alimenta pela IA dele**, para as outras IAs consultarem quando estiverem inseguras. Fica para o passo seguinte: ver o [roadmap](roadmap.md#o-que-falta-na-ordem).

## A primeira impressão (2.20.0)

Na véspera de abrir, o dono pediu um último passo, com uma frase: “a primeira experiência é a que marca”. O caminho inteiro foi ensaiado com 30 publicações inventadas e um diário de mentira, como se um escritório acabasse de nascer. O que apareceu:

| O que o ensaio mostrou | O que mudou |
|---|---|
| audiência e perícia entravam como prazo, em outro dia | compromisso no dia e na hora do texto |
| parte do número do processo lida como data | data só vale solta no texto |
| “24 horas antes da audiência” virava prazo de um dia | antecedência não é prazo |
| “nada mais sendo requerido” lido como se falasse do réu | verbo não é parte |
| sem carteira montada, publicação ficava à espera | cadastro mínimo, e uma pergunta por nome |
| a lista mostrava o cabeçalho de cada decisão | mostra a ordem |

E uma falta: nada dizia, de longe, se funcionava. Daí as medidas, só em números.

## O teste com 50 contas (2.21.0)

O dono fixou como quer abrir: 50 contas, o teste dele com um escritório de verdade, e as IAs em teste cego no endereço de produção. E pediu três coisas que faltavam:

- **Dados úteis de longe, sem entregar o escritório de ninguém.** Um código que muda todo dia lê os números e, dos testes, tudo.
- **Teste que não se decora.** Cada IA recebe nomes, datas e situações só dela.
- **Servidor leve.** As consultas ao diário saem pelas máquinas dele.

“Autoaprimoramento” ficou com um limite: o Prumo mostra onde erra e avisa quem valida, mas não muda regra sozinho. Quem corrige é uma versão, com teste.
