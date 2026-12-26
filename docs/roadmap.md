# Roadmap: onde estamos e o que falta

Atualizado em 26/12/2026. Este arquivo muda em todo PR: se algo aqui estiver velho, é defeito.

**Em uma frase:** o Pauta está pronto para um escritório em servidor próprio e para receber contas do público num endereço só. Falta o teste do Grok, pôr
o endereço no ar e usá-lo com gente de verdade.

## O que está pronto

| Assunto | O que já faz | PR |
|---|---|---|
| Caderno e acesso | casos, clientes, processos, busca, histórico; cada um vê o que é seu | 1, 18 |
| Entre colegas | pedidos do começo ao fim, passagem de caso, agenda de cada um, ausências | 1, 3, 36 |
| Publicações | leitura do DJEN pelo computador do escritório, triagem, opções de prazo, repetidas juntas | 4, 6, 12, 35 |
| Trabalho | tarefa, minuta no Drive, conferência por outra pessoa, comprovante que encerra | 3, 8 |
| Cliente | notícias aprovadas pelo advogado, página do cliente, documentos por e-mail | 14, 38 |
| Contratos de honorários e modelos | organizados aqui, guardados no Drive | 15 |
| Começar | guia passo a passo, carteira tirada do diário, planilha, convites, demonstração | 5, 17, 38 |
| Rotina | fechar o dia, painel por papel, avisos por e-mail, alarme das 17h | 16, 20, 36, 40 |
| IA | ferramentas por papel, wiki sob demanda, agentes de fora por um endereço | 13, 39, 41, 43 |
| Servidor | contêiner no servidor e programa no Windows, cópia conferida, vigia, levar os dados embora | 9, 11, 42 |
| Limites de uso | tamanho, ritmo, espaço, pessoas e desfazer: [limites.md](limites.md) | 44 |
| Convites pela conversa | o sócio pede, confere os endereços, e o Pauta manda por e-mail; a IA não vê o link | 45 |
| Flexível com a IA | nome no lugar do código, campo próprio de cada casa, menos tipos, uma ferramenta só para regras, tela Equipe curta | 46 |
| Mais simples por dentro | saiu a biblioteca de scripts; um arquivo só para criar o banco | 47 |
| Receitas | seis problemas que se repetem na advocacia, com passos, cuidados e script que a IA da pessoa roda | 47 |
| A wiki cresce | qualquer colega sugere uma receita, sócio ou controladoria consolida, e a que serve a todos vai ao projeto: [receitas.md](receitas.md) | 48 |
| A IA se perde menos | índice com dicas, jeito de gravar no fim de cada tipo, "desfavorável" tratado conforme o lado do cliente | 49 |
| Versão publicada | escritório atualiza e volta por número, sem receber o que está em obra: [versoes.md](versoes.md) | 49 |
| Funcionários de IA, bloco 1 | cada conexão faz, prepara ou só lê; pedido repetido não duplica; texto de fora citado; cadastro novo de aplicativos | 50 |
| Primeira experiência, bloco 2 | começa pela OAB do sócio; planilha única vira caso, processo e prazo; receita para ler o acervo do tribunal; rotinas pedidas em português; convite com o caminho comum na frente | 51 |
| Menos atrito | cada publicação com o seu prazo; página salva do tribunal vira cadastro; entrar no celular sem pedir link; erros que a IA cometeu no teste | 53 |
| Roteiro de testes | 55 situações para uma IA de verdade executar, com relatório e metas: [roteiro-de-testes.md](roteiro-de-testes.md) | 53 |
| O que o teste do Grok mostrou | duas publicações iguais nunca viram uma por causa do aviso do tribunal; menos chamadas perdidas; respostas do roteiro em arquivo separado | 55 |
| Na dúvida, pergunta | "Para decidir": perguntas com opções, dono e data; o que o Pauta achou duvidoso e o que falhou, numa lista só | 56 |
| Pedidos e banco mestre | o advogado pede, quem hospeda responde; tela e IA próprias para acompanhar vários escritórios | 56 |
| Vários escritórios num endereço | um banco para cada, no mesmo processo; quem hospeda cria, acompanha e não vê casos: [varios-escritorios.md](varios-escritorios.md) | 57 |
| Relatórios | o que foi feito, a carteira e a equipe: na conversa, para imprimir e em planilha; qualquer lista também baixa | 60 |
| Imagem pronta | `compose.yaml` de um contêiner, no ghcr.io, para ficar atrás do proxy de quem hospeda; cópia do banco antes de atualizar; visitante certo atrás do Cloudflare | 60 |
| Fluxos e prazos confiáveis (etapa 1 de 4) | "quando acontecer X, abra estes passos", com pessoas e IAs; prazo que abre sozinho e espera a escolha; preparo; aviso de data que mudou; feriados em lista ([61](https://github.com/nailtongomes/software-juridico-agentico/issues/61), [62](https://github.com/nailtongomes/software-juridico-agentico/issues/62), [63](https://github.com/nailtongomes/software-juridico-agentico/issues/63)) | 70 |
| O caso, o cliente e quem sai (etapa 2 de 4) | onde o caso parou numa consulta só; documentos que o cliente deve, com cada cobrança; saída de pessoa com tudo passado de uma vez ([66](https://github.com/nailtongomes/software-juridico-agentico/issues/66), [65](https://github.com/nailtongomes/software-juridico-agentico/issues/65), [64](https://github.com/nailtongomes/software-juridico-agentico/issues/64)); defeitos do segundo teste ([69](https://github.com/nailtongomes/software-juridico-agentico/issues/69)) | 71 |
| Os dois polos (etapa 3 de 4) | autor: ação antes do processo com data limite, acordo em parcelas, repasse. Réu: risco sugerido pela IA e confirmado, relatório do mês que não muda depois ([68](https://github.com/nailtongomes/software-juridico-agentico/issues/68), menos o radar) | 72 |
| Processo novo, fontes de fora e como terminou (etapa 4 de 4) | radar de ações novas pelo nome do cliente; porta única para robô, extensão ou serviço entregar o que leu do tribunal ([67](https://github.com/nailtongomes/software-juridico-agentico/issues/67), resto da [68](https://github.com/nailtongomes/software-juridico-agentico/issues/68)); perda consolidada e perda evitada no relatório de risco | NUMERO_PR |
| Conta própria e lançamento | conta em três campos, pela página ou pela IA; 100 primeiras sozinhas e lista de espera; página de lançamento, termos e suspensão | 58 |

## Para fechar a primeira versão (1.0.0)

- [x] Tudo o que ela promete está pronto e escrito em [versoes.md](versoes.md).
- [x] Atualizar e voltar por número de versão.
- [x] Nenhuma senha, chave ou dado real no histórico do repositório (conferido em 24/12/2026). O e-mail de quem fez os commits aparece nele.
- [x] Repositório público (25/12/2026). As conferências do GitHub ficam sem custo, e instalar não pede mais chave.
- [x] Publicar a etiqueta `v1.0.0` (25/12/2026).
- [ ] Publicar a versão que estiver na `main` (hoje, `v1.8.0`). Traz também da 1.1.0 à 1.7.0 e o conserto da 1.0.1. A 1.0.0 pode sumir com uma publicação: ver [versoes.md](versoes.md).
- [ ] A primeira conversa e um dia de trabalho com uma IA comercial (item 3 abaixo), de preferência antes do primeiro escritório.

## O que falta, na ordem

| # | O quê | Por quê | Depende de |
|---|---|---|---|
| 1 | O Grok refaz o [roteiro](roteiro-de-testes.md) com a imagem `teste`, no ambiente dele | relatórios, conta criada pela IA e planilha de escritório grande nunca foram testados por uma IA de fora | nada: a imagem está pública desde 26/12/2026 |
| 2 | Publicar a versão, pôr o endereço no ar e convidar as 100 primeiras pessoas ([como](varios-escritorios.md#abrir-ao-público)) | tudo o que segue depende de gente usando | servidor, domínio, e os termos lidos por você |
| 3 | O roteiro com outra IA comercial | na primeira rodada, a IA viu parte das respostas e deu a própria nota | uma chave ou assinatura |
| 4 | Piloto com 1 a 3 advogados com equipe pequena, 2 a 4 semanas | é o que diz o que cortar, e que relatório falta | item 2 |
| 5 | Assinatura: cobrança e troca de plano sozinha | hoje quem opera troca com `pauta plano` | itens 2 e 4 |
| 6 | Rever a lista de ferramentas com os números do piloto | meta: até 5% de chamadas erradas (`pauta uso`) | item 4 |

Sem data, quando um escritório pedir: ligar o Alfred (protocolo) e o Datalake (processos) como extensões, aviso que acorda a IA da pessoa
e mais tribunais na leitura de cadernos.

## Antes de hospedar o escritório de outra pessoa

- [ ] Ler e assumir os termos (`/termos`), que são um ponto de partida. Pela LGPD, quem hospeda é **operador** dos dados do escritório.
- [x] Dizer com clareza que quem cuida do servidor consegue abrir o banco (na página, nas dúvidas e nos termos). Para sigilo mais forte, o escritório hospeda o próprio.
- [ ] Cópia fora do servidor ligada (`docker compose --profile fora up -d`) e ensaio de volta feito.
- [x] Escritório novo já nasce no plano `teste`.
- [ ] A lista de escritórios (tela de quem hospeda, ou `pauta escritorios`) olhada toda semana.
- [ ] Aviso de falha ligado (`PAUTA_AVISO_URL`).

## Vale medir no piloto

Receitas sugeridas por mês, quantas viraram da casa e em quantos dias. Se ninguém sugere, o problema é a IA não oferecer, ou a pessoa não saber
que pode.

Da primeira experiência: minutos até o sócio ver o primeiro processo dele (meta: 15), quantas colunas da planilha o Pauta reconhece sozinho (meta: 8
em cada 10), quantos escritórios criam uma rotina na primeira semana, e quantas tarefas de rotina ficam sem fazer. Se passar de uma em cada três,
há rotina demais.

Dos fluxos: quantos prazos que abriram sozinhos tiveram a data escolhida no mesmo dia (meta: 9 em cada 10), quantos eram de publicação sem prazo a correr, e quantas
tarefas automáticas alguém apagou sem fazer. Se passar de uma em cada cinco, o fluxo está amplo demais.

Da etapa 2: quantas consultas a IA faz até responder “onde parou este caso?” (meta: 1 ou 2; eram de 6 a 8), quantas cobranças ficam sem canal (meta: até 2 em cada 10), e
quantos dias o trabalho de quem saiu fica sem dono (meta: 1).

Da etapa 3: quantos casos sem processo têm a data limite anotada (meta: todos em que o cliente é autor), quantos dias entre o dinheiro entrar e o repasse sair (meta: até 5), quantos processos de réu têm
risco confirmado no fim do mês (meta: 9 em cada 10), e em quantos o advogado mudou o que a IA sugeriu. Se nunca muda, ninguém está lendo.

Da etapa 4: quantos dias entre a ação sair no diário e alguém dizer se é nossa (meta: 1), quantos achados do radar eram homônimos (meta: até 2 em cada 10; acima disso, o nome está curto), quantas ações o cliente soube antes do radar, e
quantos itens das fontes de fora voltam recusados (meta: até 1 em cada 20).

Das perguntas: quanto demoram, quantas foram decididas como a IA sugeriu e sobre o que mais se pergunta (`pauta uso`). Quase todas iguais à sugestão: a IA
pergunta demais, e falta uma regra da casa. Muitas sem resposta: a pergunta não está chegando a quem decide.

## Quanto a IA acerta hoje

Medido com 40 frases do dia a dia e um modelo pequeno, que roda sem internet (Qwen3 4B): o pior caso, não o esperado.

| Quando | Frases certas | Chamadas recusadas |
|---|---|---|
| Antes de aceitar nome e campo próprio (PR 43) | 16 de 40 | 42 de 102 |
| Só as 9 frases que mais erravam, na versão do PR 46 | 3 de 9 (antes, nenhuma) | 1 em cada 4 |
| As 40 de novo, na versão do PR 49 | 19 de 40 | 43 de 113 |

Melhorou pouco: três frases a mais, diferença que pode ser só variação de uma rodada para outra. Longe da meta de 90%, e quase 4 em cada 10
chamadas ainda são recusadas. Com um modelo deste tamanho, texto melhor não resolve sozinho. A medição foi feita em três partes, porque o modelo
caiu no meio, e não inclui os níveis nem o "não dupliquei". Refazer com uma IA comercial é o item 3 da lista acima, e é o número que vale.

**Com uma IA comercial, uma vez.** O Grok Bot usou o Pauta por uma sessão livre, com dados inventados ([issue 52](https://github.com/nailtongomes/software-juridico-agentico/issues/52)): 71 chamadas,
3 com erro (4%). Está dentro da meta de 5%, mas é pouco para concluir: ninguém contou quantos pedidos saíram certos.

**O roteiro, uma vez.** O Grok Bot fez as 30 situações na 1.0.0 ([issue 54](https://github.com/nailtongomes/software-juridico-agentico/issues/54)): 28 certas sem ajuda, nenhuma falha grave, 1 chamada
errada em 65 (1,5%) e 5 consultas a `tipos` (7,7%). Todas as metas foram batidas, com duas ressalvas: ele viu parte das respostas antes de começar e deu a
própria nota. Do caso T09 saiu o defeito mais sério até aqui, corrigido na 1.0.1.

## O que nunca foi verificado de verdade

Passa nos testes, mas ninguém viu funcionar fora daqui:

- uma IA comercial fazendo o dia a dia de um escritório (o Grok Bot fez o roteiro, com dados inventados);
- a página de um processo salva de um tribunal de verdade (só páginas inventadas, nos formatos do PJe, eproc e e-SAJ);
- a entrada fixa num iPhone ou Android de verdade (aqui, só no Chromium);
- uma IA perguntando na hora certa: nem demais, nem de menos;
- mais de um escritório de verdade no mesmo endereço, e os pedidos deles no banco mestre (aqui, só inventados, com o servidor no ar);
- a criação da conta por uma IA comercial, pelo pedido da página, pelo link preenchido e pelo login (aqui, só simulada);
- a memória com bancos cheios e muita gente ao mesmo tempo (medido até 100 escritórios, com bancos novos);
- uma IA de fora seguindo o endereço de agente;
- uma IA lendo o acervo de um tribunal pelo navegador. A receita foi escrita sem ver as telas: **teste com alguém ao lado**, porque abrir uma
  intimação ali começa o prazo;
- a primeira conversa com um advogado de verdade (aqui, só simulada passo a passo), e a planilha dele, com os nomes de coluna dele;
- uma IA lendo uma receita e rodando o script para um advogado (os scripts, sim, rodaram: cálculo e processos contra o Banco Central e o
  DataJud reais; a pesquisa no diário, só com resposta simulada, porque o CNJ recusa este servidor);
- o DJEN lido por semanas a fio no computador de um escritório;
- e-mail por um provedor real, convites inclusive (aqui, só com um servidor de e-mail de teste); aviso no WhatsApp do celular; pasta real do Drive;
- o contêiner atrás do Caddy e do cloudflared de verdade, com a proteção contra robôs do Cloudflare ligada (aqui, o compose rodou inteiro, sem os dois);
- a imagem para ARM (é montada, mas só a comum sobe e responde antes de ser enviada);
- um relatório lido por um sócio de verdade: se responde ao que ele pergunta no fim do mês, e se a planilha abre bem no Excel dele;
- o Alfred ligado na porta de protocolo;
- fluxos em uso num escritório: se as pessoas entendem que o prazo proposto ainda não é a data certa (aqui, só em teste);
- o Ato Conjunto TST.CSJT.GP 82/2026 no texto original. A suspensão de 21 e 22/01/2027 foi conferida na página do TRT-4, e em São Paulo capital a volta é dia 26, por feriado local;
- a saída de alguém num escritório de verdade, com dezenas de casos (aqui, só com o da demonstração);
- um cliente de verdade marcando na página o que mandou, e a lista de cobranças usada como prova;
- o relatório de risco lido por uma contabilidade ou auditoria: se é o formato que ela pede, e se três classes bastam;
- uma IA sugerindo o risco de um processo de verdade: se o motivo convence, e se ela não confunde risco com valor da causa;
- a fotografia do mês numa virada de verdade (aqui, só com o relógio adiantado no teste);
- os prazos de prescrição citados na página `autor`: conferidos em artigos e notícias, e não no texto oficial, que não abriu daqui. **Um advogado precisa ler antes do piloto**;
- a busca por nome (`nomeParte`) na API do CNJ: daqui ela recusa, e não achei documentação. **Confira na primeira leitura real**, com um cliente que tenha processo conhecido;
- um coletor de verdade entregando pela porta aberta, e o envio de dentro da página de um tribunal, que pode barrar a saída;
- “perda evitada” lida por um cliente ou por uma auditoria: se o número convence;
- as regras de preparo por tribunal: o texto da ajuda vem da lei, e guia e valor mudam em cada um.

## Decisões que são suas

| Pergunta | O que muda |
|---|---|
| Que outra IA comercial faz o roteiro, além do Grok? | o item 3 |
| Página de processo sigiloso pode ir ao serviço de Datalake? | o que a extensão manda para fora |
| Quem são os escritórios do piloto? | o item 4, e se hospedam ou são hóspedes |
| O nome final, e o endereço (`pauta.n3wizards.com`?) | a página de lançamento, a imagem do X e os links |
| Quanto dura o teste grátis, e o que acontece no fim? | hoje não vence: só tem limite |
| Preço da assinatura | [limites.md](limites.md#cobrar) traz uma conta para começar |

## O que foi descartado ou adiado, e por quê

O que foi feito está na [primeira tabela](#o-que-está-pronto), com o PR. Aqui fica o resto, para rever sem refazer a conversa. **Descartado** é
decisão tomada; **adiado** espera a condição da última coluna. Nos adiados, o motivo é a avaliação de quando se propôs: discordou, é só dizer.

| O quê | Situação | Por quê | Rever quando |
|---|---|---|---|
| Guardar arquivos (GED) | descartado, PR 20 | os arquivos já moram no Drive de cada um; o Pauta fica leve e guarda o link (D-98) | não previsto |
| IA embutida, chat, e-mail e agenda próprios | descartado | cada pessoa já tem os seus; o Pauta sugere ligar | não previsto |
| Rodar scripts dentro do servidor | descartado, PR 47 | pesava guardar, examinar e aprovar código, e só servia a quem tem prática. Virou receita que a IA da pessoa roda (D-139, D-141) | não previsto |
| Robô no servidor entrando no tribunal | descartado, PR 51 | exigiria guardar certificado de advogado e quebraria a cada mudança de tela (D-150) | não previsto |
| Juntar publicações iguais de dias diferentes | descartado, PR 53 | cada publicação tem o seu prazo; a nova não invalida a anterior (R-280) | não previsto |
| Instaladores de VPS e o Caddy do compose | cortados, PR 60 | quem hospeda já tem proxy e prefere a imagem pronta; eram dois scripts e dois ensaios para manter | alguém sem proxy próprio quiser hospedar |
| Linux sem Docker, como opção de instalação | cortado, PR 60 | sobrou só como parte interna do Windows | alguém pedir |
| Construtor de relatórios, gráficos e envio automático todo mês | adiado, PR 60 | três relatórios fixos respondem ao que se pergunta primeiro (D-171) | um escritório pedir um que falte |
| Comparar ou pontuar a equipe | descartado, PR 60 | casos têm pesos diferentes, e o painel viraria vigilância (R-299) | não previsto |
| Exigir prova de autorização da equipe de escritório grande | descartado, PR 60 | o Pauta não tem como conferir; avisa e pede a declaração (D-176) | houver uma reclamação |
| Um webhook para acordar a IA de cada pessoa | descartado | qualquer um da equipe faria o servidor chamar o endereço que quisesse; no lugar, uma lista que a IA consulta | um padrão seguro se firmar |
| Reduzir as ferramentas a umas 14 ([issue 37](https://github.com/nailtongomes/software-juridico-agentico/issues/37)) | adiado | nas duas rodadas do Grok, nenhum erro foi de escolher a ferramenta errada; juntar por um parâmetro `acao` já confundiu modelo pequeno (D-105, D-155) | outra IA, ou o piloto, errar a escolha da ferramenta |
| Serviço de Datalake para ler páginas do tribunal | adiado | a rota nova ainda não saiu; por enquanto lê aqui mesmo (D-153) | a rota for compartilhada |
| Rodar testes, fotos e instalação a cada envio de código | descartado, PR 57 | repetia tudo duas ou três vezes por PR e esgotou o limite do GitHub. Agora: testes no PR e na main, fotos na main, instalação só no PR que mexe nela | algum defeito escapar por isso |
| Um aplicativo só, trocando de banco a cada pedido | descartado, PR 57 | pouparia uns 4 MB por escritório, mas um caminho esquecido mostraria o caso de um a outro (D-162) | não previsto |
| Desligar da memória o escritório que ninguém usa | adiado | 100 em uso cabem em 500 MB; só o que alguém abriu ocupa | passar de uns 150 em uso no mesmo servidor |
| Confirmar o e-mail ou conferir a OAB ao criar a conta | descartado, PR 58 | um passo a mais onde mais se perde gente; usar a OAB de outro não dá acesso a nada, e a suspensão resolve (D-166) | acontecer mais de uma vez |
| Liberar a lista de espera sozinha quando a cota aumenta | adiado | quem hospeda libera um a um, e vê quem entra | a lista passar de umas 30 pessoas |
| Criar a conta também pelo CPF | adiado | OAB e e-mail bastam, e CPF é um dado a mais para guardar | aparecer quem não tem OAB nem queira dar o e-mail |
| Endereço próprio para cada escritório | descartado | um só, de quem hospeda; o que separa os bancos é o código dentro do token e do link | não previsto |
| Lista do que a IA pode ou não resolver sozinha | descartado, PR 56 | as boas IAs erram pouco; a pergunta é para o que está confuso, e vale o nível que a pessoa escolheu (D-159) | quase tudo ser decidido como a IA sugeriu |
| Pedidos num GitHub fechado | descartado, PR 56 | ficam no banco mestre, onde quem hospeda acompanha todos (D-161) | não previsto |
| Liberar cada conta nova com um clique | descartado | as 100 primeiras entram sozinhas; depois, lista de espera | as 100 acabarem |
| Teste grátis com validade | adiado | depende de quanto dura e do que acontece no fim | o piloto terminar |
| Avisar a IA quando algo chega (MCP Events) | adiado | padrão ainda em teste, e não se sabe que IAs aceitam | a IA do piloto aceitar |
| Ficha de cada IA, com botão de pausar | adiado | a primeira experiência passou na frente | houver mais de uma IA por escritório |
| IA em canal de equipe | adiado | o que ela escreve ali todos leem: risco para caso sigiloso | um escritório pedir |
| Guia por produto de IA | adiado | só se escreve bem depois de testar cada produto | o roteiro rodar em cada um |
| Tela única "Para o seu ok" | adiado | "Para decidir" junta as dúvidas e o que falhou; minuta e data a conferir seguem na caixa | alguém deixar passar o que a IA preparou |
| Anotar uma reunião inteira numa chamada | adiado | ganho pequeno diante dos erros que a IA cometia antes | o piloto mostrar reuniões perdidas |
| Avisar n8n e Zapier | adiado | nenhum uso real pediu, e o aviso não pode levar dado de cliente | um escritório pedir |
| Catálogo de feriados comum aos escritórios | adiado, etapa 1 | feriado errado empurra a data fatal para depois; precisa de alguém que confira cada um (D-181) | houver quem confira, ou uma fonte oficial única |
| Editor visual de fluxos | adiado, etapa 1 | a IA monta pela conversa, e a prévia explica em português (D-178) | o piloto mostrar gente que não consegue mudar um fluxo |
| Condição e desvio dentro do fluxo | adiado, etapa 1 | quem decide no meio do caminho é uma pessoa, com uma tarefa (D-178) | três escritórios pedirem o mesmo desvio |
| Mandar a cobrança pelo WhatsApp sozinho, ou de tempos em tempos | descartado, etapa 2 | mensagem a cliente sai de uma pessoa; o Pauta lembra quem cuida (R-315) | não previsto |
| Tipo próprio para “documento solicitado” | descartado, etapa 2 | é o mesmo documento em outra situação (D-185) | pedirem relatório de cobrança |
| Dividir o que está com quem saiu entre várias pessoas numa tela só | adiado, etapa 2 | hoje se passam os casos difíceis um a um e o resto de uma vez (D-187) | alguém com mais de 30 casos sair |
| Exigir quadro e riscos de cada caso ao passar tudo | descartado, etapa 2 | ninguém escreveria 40 passagens, e os prazos ficariam sem dono (D-187) | quem recebe não entender os casos |
| Calcular juros e correção no servidor | adiado | já existe a receita `calculo`, que a IA da pessoa roda; o risco guarda o valor que o advogado confirmou | a contabilidade de um cliente pedir o valor corrigido todo mês |
| Calcular a prescrição | descartado, etapa 3 | para, recomeça e muda com o pedido; data errada custa a ação (D-190) | não previsto |
| Mais de uma data limite por caso | adiado, etapa 3 | um campo resolve a maioria (D-191) | um escritório precisar de duas ao mesmo tempo |
| Mandar o relatório de risco sozinho ao cliente | descartado, etapa 3 | é avaliação interna; quem manda é uma pessoa, depois de ler (R-325) | não previsto |
| Cobrar a parcela de quem deve, com multa e execução | descartado, etapa 3 | o Pauta pergunta se foi pago; o que fazer é do advogado (R-323) | não previsto |
| Refazer o risco de um mês já fechado | adiado, etapa 3 | o erro aparece como diferença no mês seguinte (D-193) | uma auditoria exigir |
| Passar um caso de um Pauta para outro | adiado | falta decidir o sigilo e quem fica com o original | dois escritórios usarem juntos |
| Consultar CNPJ em cada tribunal pelo servidor | descartado, etapa 4 | exigiria login ou serviço pago (D-150, D-197). Quem tem essa fonte entrega pela porta aberta | não previsto |
| Ligar o radar sozinho para todo cliente | descartado, etapa 4 | encheria a caixa e exporia nomes a quem não precisa ver (D-198) | os escritórios ligarem para quase todos |
| Movimentação que vira prazo | descartado, etapa 4 | o prazo conta da publicação ou da intimação, e o texto do tribunal não diz de quando (R-335) | não previsto |
| Ligar ao Datalake para completar processo e movimentações | adiado, etapa 4 | falta a rota pública; enquanto isso, ele ou qualquer robô entrega pela porta aberta | você compartilhar a rota |
| Buscar no texto das movimentações | adiado, etapa 4 | são milhares por processo e encheriam a busca (D-200) | alguém pedir |
| Extensão de navegador própria | adiado, etapa 4 | cada tribunal muda de tela, e manter isso custa mais que o resto. O contrato e um script pronto já servem a quem tem a sua | três escritórios pedirem o mesmo tribunal |
