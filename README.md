# Prumo

**Controladoria jurídica para pessoas e IAs trabalharem juntas.** As IAs adiantam, as pessoas decidem, e fica
registrado quem fez e quem conferiu.

Publicações, prazos, processos, casos e agenda num lugar só, com as regras do ofício já dentro. Cada pessoa
trabalha pela IA que já usa, ou pelas telas. É pequeno, roda numa VPS e atende até 10 pessoas.

**Cadê o WhatsApp, o financeiro ou o timesheet?** Seu agente pode criar um miniapp ou uma extensão de navegador e conectá-los ao Prumo. Por exemplo, uma mensagem selecionada pode virar uma proposta de prazo sem copiar a conversa inteira. [Veja o que fica em cada lugar](docs/principios.md#quando-alguém-perguntar-cadê-essa-função).

**Não é uma "ferramenta de IA".** O Prumo não traz IA nenhuma: é um sistema comum, previsível, feito para ser
usado por agentes. Serve qualquer um que fale MCP, como Claude, ChatGPT, Hermes ou OpenClaw.

**Por que não deixar o agente construir tudo?** Porque ele não conhece o ofício. Aqui ele encontra pronto o que
costuma errar: que publicação não é andamento, que [DJEN, Domicílio e DataJud](docs/fontes-judiciais.md) são coisas
diferentes, que prazo se conta e outra pessoa confere, que só o comprovante encerra.
E ele não pede para mudar de lugar: **os arquivos continuam no Drive ou OneDrive do escritório**, e o Prumo guarda o
link, de quem é e em que pé está. O que não pode, o servidor
recusa e explica.

**É ponte, e não canal.** O que o agente já sabe fazer, o Prumo não refaz: ele não manda WhatsApp, não lê e-mail e não guarda arquivo. Entrega o dado
conferido, e o agente decide com a pessoa como enviar. [Por quê](docs/principios.md#ponte-e-não-canal-por-que-o-prumo-não-manda-whatsapp).

**Só entra o que a equipe precisa lembrar.** Prazos, casos e quem faz o quê ficam aqui; ler, escrever e calcular é das IAs de cada um. O trabalho sai para qualquer uma e volta pronto para
conferir, e o jeito de resolver vira [passo a passo](docs/receitas.md) que os colegas melhoram. [A régua](docs/principios.md#o-que-entra-e-o-que-fica-de-fora).

- **Onde estamos e o que falta: [docs/roadmap.md](docs/roadmap.md)**
- Como chegamos aqui: o que provocou cada mudança: [docs/progressao.md](docs/progressao.md)
- O que há em cada versão: [docs/versoes.md](docs/versoes.md)
- Hospedar vários escritórios num endereço só: [docs/varios-escritorios.md](docs/varios-escritorios.md)
- Pôr outras máquinas suas para consultar o diário: [docs/maquinas.md](docs/maquinas.md)
- Limites de uso, para hospedar outros escritórios: [docs/limites.md](docs/limites.md)
- Por que é assim: [docs/principios.md](docs/principios.md)
- **Testar com uma IA:** [às cegas](docs/teste-cego.md), [em 15 minutos](docs/roteiro-curto.md) ou [completo](docs/roteiro-de-testes.md)
- Regras de negócio (R-xx): [docs/regras.md](docs/regras.md)
- Decisões de implementação (D-xx): [docs/decisoes.md](docs/decisoes.md)
- **De onde vem cada informação** (DJEN, DJE, DataJud, PDPJ, tribunais): [docs/fontes-judiciais.md](docs/fontes-judiciais.md)
- O que é livre e o que se contrata: [docs/servicos.md](docs/servicos.md)

- **Instalar**: [docs/instalacao.md](docs/instalacao.md)
- **Entrar no ar**: [docs/entrada-no-ar.md](docs/entrada-no-ar.md)
- **Começar o piloto**: [docs/piloto.md](docs/piloto.md)
- **Testar uma IA antes de adotar**: [docs/roteiro-de-testes.md](docs/roteiro-de-testes.md), 58 situações com relatório
- **Uma IA coordenando subagentes**. Consulte a [receita da equipe](src/prumo/receitas/equipe-de-ias.md). A coordenadora inicia um lote de etapas pela API e consolida os resultados para revisão humana.
- **Criar um miniapp para o escritório**. Peça à sua IA “Leia a receita miniapp e monte uma tela para simular o custo de um prazo”. [Exemplo e cuidados](src/prumo/receitas/miniapp.md). Demonstração local com `uv run miniapp.py --demo` após baixar e revisar o script de `/receitas/miniapp.py`.
- **Ligar o seu robô, extensão ou serviço que lê o tribunal**: [docs/entrada-aberta.md](docs/entrada-aberta.md)
- Ligar um sistema que protocola: [docs/portas/executor_tribunal.md](docs/portas/executor_tribunal.md)

## O que já faz

A ordem do que falta está no [roadmap](docs/roadmap.md).

| Pronto | Ainda não |
|---|---|
| Notas tipadas (25 tipos em JSON Schema, mais os campos de cada casa), vínculos, histórico, proveniência por campo | |
| Equipe com 6 papéis; cada IA ligada **faz**, só **prepara** ou só **lê**, e quem escolhe é a pessoa (R-271) |  |
| **Aguenta IA que trabalha sozinha**: pedido repetido não duplica, texto de fora vem citado, aplicativo novo se apresenta pelo próprio endereço (R-270, R-272, D-147) | |
| **Acesso por caso**: cada um vê os casos em que está; sigilosos, privadas, cobertura de férias (R-40, R-41, R-190 a R-194) | aviso por webhook para acordar a IA |
| Estados protegidos (R-92), agenda com dono (R-30, R-96) | portas para Datalake e portal do cliente |
| `contexto_do_caso` para a equipe ou para o cliente (R-97), `painel` com o histórico | |
| **Agenda no celular**: dia e semana, mudar, arrastar, desfazer, transferir, copiar | |
| **Uma lista só para o dia**: “Vence logo”, “Decidir agora” e “Mudou”, iguais na conversa, na tela e no e-mail; o resto fica em “Mais” (R-439 a R-446) | |
| Pedidos, @menções, **passagem de caso com nota**, ausência com cobertura, quem entende do quê (R-87 a R-89, R-100 a R-102) | |
| **Link para o cliente subir documentos** → documento + prazo interno de conferência (R-99) | |
| Links de view com validade e revogação (R-98) | |
| **Trabalho e entrega**: a IA escreve no Drive do escritório (ou devolve a peça em Word), outra pessoa confere e o comprovante encerra o prazo (R-01 a R-05, R-105 a R-109) | |
| **Chegou**: publicações e recados com destino, conta do prazo à vista e o fio da publicação ao comprovante (R-07, R-10, R-11, R-110 a R-113) | |
| **Primeiro acesso pela conversa**: equipe, papéis, convite por e-mail ou WhatsApp, login da IA sem senha e vocabulário da casa (R-120 a R-125) | |
| **Guia da primeira conversa**: a IA recebe um passo por vez, aproveita o que a pessoa já usa e monta a carteira pelo diário, com poucas perguntas (R-185 a R-189) | |
| **Wiki para a IA**: uma página por assunto, lida só quando ele aparece, e as regras que o próprio escritório acrescenta (R-218 a R-221) | |
| **Pastas e nomes**: um padrão curto para o Drive; a IA aponta o que saiu dele e não mexe (R-195, R-196) | |
| **Publicações do DJEN todo dia**, sem IA: por OAB e pelos cadernos dos tribunais, lidas por um computador do escritório, com histórico de 5 anos (R-126 a R-132, R-161) | |
| **Triagem sem IA**: do que trata cada publicação, os prazos do texto em opções de data e o mesmo ato por duas fontes em um item só, com regras que o escritório ajusta (R-202 a R-207) | |
| **Falha à vista**: alerta com o motivo e o botão que resolve, e aviso no celular ou no grupo (R-162 a R-164) | |
| **Para decidir**: o que ficou em dúvida vira uma pergunta com opções, dono e data; nada muda até alguém responder (R-284 a R-286) | |
| **Pedidos a quem faz o Prumo**, sem dado de cliente, com resposta; quem hospeda vê os de todos os escritórios (R-166, R-287, R-288) | |
| **Trazer dados de outro sistema**: Excel, CSV, página salva ou print lido pela IA, com conferência, totais, desfazer e comparação enquanto os dois convivem (R-114 a R-119) | |
| **Acompanhar outros sistemas** com a sua IA: ela volta, traz o que mudou, e o Prumo avisa quando parou (R-356 a R-362) | |
| **Levar para outro sistema**: a IA de fora pergunta em SQL, só leitura, e monta a exportação que precisar; de um cliente só, quando o sistema é dele (R-366 a R-369) | |
| **O que dá para pedir**: uma ideia por semana, com a frase pronta (R-363, R-364) | |
| **IAs que trabalham**: cadastro com responsável, fila, acesso só ao caso do trabalho e uma pessoa que confere (R-134 a R-136) | |
| **Regras**: "quando sair sentença, peça isto", com ensaio antes; e as publicações parecidas da casa (R-137 a R-140) | |
| **Porta de protocolo**: um sistema de fora protocola, e o comprovante conferido encerra o prazo (R-141 a R-144) | |
| **Painel**: o que está parado, quem está cheio e os números da semana (R-148) | |
| **Avisos por e-mail** de prazo vencendo e pedido de colega, alarme às 17h do prazo de hoje sem comprovante e resumo da manhã, que cada um liga para si (R-199, R-200, R-210, R-211) | |
| **Pedido do começo ao fim**: a pessoa faz por fora, devolve o link ou um resumo, e quem pediu fica sabendo (R-208) | |
| **O que mudou desde a última vez**: a IA agendada recebe só o novo, com quem fez e por qual programa (R-201, R-209) | |
| **Histórico com a IA que agiu**: a pessoa, por onde e qual programa (R-197) | |
| **Agenda no calendário do celular** (iPhone, Google, Outlook) (R-145) | |
| **Cópia de segurança conferida** e volta da cópia (R-146, R-147) | |
| **Levar os dados embora** num .zip que abre no Excel e em outro Prumo; escritório novo em um passo (R-234 a R-237) | |
| **Arrumação do cadastro**: acha repetidos, junta, padroniza em lote e desfaz (R-155, R-156) | |
| Fotos de tela automáticas + site no GitHub Pages | |

### Como fica no dia a dia

| A pessoa diz à IA | A IA chama | Resultado |
|---|---|---|
| "Me manda a agenda do escritório" | `link_da_tela("agenda", de="escritorio")` | link para abrir no celular |
| "O João quer saber como está o caso" | `contexto_do_caso(id, para="cliente")` | resumo sem dado interno |
| "Manda notícia todo mês para o João" | `atualizar` o cliente; quando vence, `registrar` tipo noticia e `conferir` | recado pronto, com o link da página dele |
| "Fecha meu dia" | `onde_estamos`, `atualizar` | só o que era para hoje: feito, fica para depois ou travou; o que travou sobe para quem controla o caso |
| "Organiza nosso Drive" | `registrar` tipo conhecimento e documento, com `link` | os modelos da casa e os documentos de cada cliente, por link |
| "Manda um link pro João mandar os documentos" | `link_para_cliente(id)` | página de 7 dias que abre a pasta dele no Drive e avisa o escritório |
| "O que tem para mim?" | `onde_estamos` | o que vence, o que espera a pessoa e o que mudou, em texto curto |
| "Saiu esta publicação: …" | `registrar(tipo="publicacao")` e, com o seu ok, `triar(destino="prazo", campos={"dias": 15})` | acha o processo, conta os dias e cria o prazo para conferência |
| "Que prazo é esse?" | `contar_prazo(de=id)` | as datas para começar, para cumprir e a possível fatal; você escolhe com qual trabalhar |
| "Isso aqui não é sentença, corrige" | `fluxos` | mostra o que mudaria nas publicações recentes e, com o seu ok, passa a valer |
| "15 dias de ontem dá quando?" | `contar_prazo` | as datas possíveis e a conta |
| "Tem publicação nova no diário?" | `diario` | busca agora pela OAB; o dia a dia roda sozinho |
| "Acha os meus processos no diário" | `diario`, `diario(processos=true)` | lê até 5 anos, separa por área, aponta quem parece cliente e pergunta só o que falta |
| "Lê o diário pelo meu computador" | `diario` | lê agora e, com o seu ok, deixa lendo todo dia |
| "Aqui a data de trabalho é 2 dias antes da fatal" | `registrar` orientacao | vira regra da casa, e a IA de todos lê (sócio ou controladoria) |
| "Me ajuda a organizar o dia" | `tipos("rotina")`, `onde_estamos` | o que vence primeiro e por onde começar |
| "O que é esse tal de DJE?" | `tipos("fontes")` | o que é cada portal da Justiça, e em qual procurar |
| "Não sei de quem é isto, deixa para a Ana" | `registrar` tipo pendencia | a pergunta vai com opções, e o prazo continua contando |
| "O que está esperando a minha decisão?" | `pendencias` | a lista; você responde e a IA grava |
| "Isso não funcionou, avisa o pessoal do sistema" | `registrar` tipo pendencia, para='prumo' | mostra o texto e, com o seu ok, envia |
| "Sincroniza meu e-mail e minha agenda" | `registrar` | a sua IA, se tiver acesso, traz só o que é do escritório, sem repetir |
| "Vigia a Construtora Sol no diário" | `diario(vigiar=…)` | cria uma busca no texto dos cadernos, testada com um exemplo |
| "Cadastra uma IA para analisar recursos; o Nailton responde por ela" | `montar_escritorio` | a IA ganha fila e convite, e só vê o que receber |
| "Quando sair sentença improcedente, quero a análise e a mensagem ao cliente" | `fluxos` | mostra o que teria pego e, com o seu ok, passa a valer |
| "O que a gente fez da outra vez?" | `buscar(parecida_com=id)` | as publicações parecidas da casa, no que deram e as peças |
| "Traz meus dados do Astrea e acompanha o que mudar" | `importar(sistema=…)`, `decidir` | um pedido pronto para uma IA com navegador entrar lá, trazer tudo e voltar para o que mudar; você confere os cadastros e é avisado se ela parar |
| "Leva os casos da Construtora Sol para o sistema dela" | `importar(sistema=…, levar=…)` | um pedido pronto para uma IA estudar o outro sistema, tirar daqui no formato dele e lançar lá com o seu ok |
| "Organize as propostas e as horas faturáveis" | `tipos(tipo="externos")` | [como resolver na ferramenta já usada pelo escritório](src/prumo/paginas/externos.md), com acesso autorizado e revisão |
| "O que você sabe fazer?" | `tipos ideias` | frases prontas para pedir, por problema |
| "Tenho uma planilha do outro sistema" | `importar`, `decidir` | dá o link para a planilha, ajuda a acertar as colunas e mostra os números antes de gravar |
| "Quero que o Claude Code leia minha pasta e traga os dados" | `link_da_tela`, `decidir` | cria um endereço para a outra IA, com o que ela alcança; nada entra sem um sócio gravar |
| "Pede a minuta ao Agente de minutas" | `registrar`, `conferir` | a IA de fora recebe o trabalho sem os nomes, e a minuta volta com eles para uma pessoa conferir |
| "Cadastra estes processos" + a lista de números | `importar`, `decidir` | aponta número errado e repetido, pergunta de quem são e só grava com o ok |
| "Pede o RG para a Maria" | `link_para_cliente` | mensagem pronta, com a pasta e o e-mail; o RG entra na lista do que falta, com cada cobrança anotada |
| "Onde parou o caso do João?" | `contexto_do_caso` | última ação, o que travou, o que o cliente deve, prazos encerrados e o que ele já soube, numa consulta só |
| "Até quando dá para propor a ação da Maria?" | `atualizar` o caso | guarda a data e a conta que o advogado fez, e lembra até o processo ser registrado |
| "Fechamos acordo: 12 mil em seis vezes, cobra a primeira" | `registrar` prazo interno | a cobrança e o repasse viram prazos internos com dia e dono; o dinheiro fica no sistema financeiro |
| "Tem alguém livre na equipe?" | `equipe` | quem tem menos tempo marcado hoje e na semana, com quem está fora por último |
| "O que dá para resolver rápido?" | `onde_estamos` | cada item diz quanto leva: 30 minutos o interno, 60 o processual, ou o que você disse |
| "Qual o risco dos processos da construtora?" | `registrar` tipo risco, `conferir`, `painel` | a IA sugere a chance e o valor, você confirma, e o mês sai somado para a contabilidade |
| "Ganhamos o caso da construtora" | `registrar` tipo risco, `conferir` | perda evitada, com o valor: o relatório do mês mostra o que a defesa poupou |
| "Me avisa se processarem a construtora" | `atualizar` o cliente | procura o nome no diário todo dia; achou, pergunta se é nosso e abre o caso com um ok. Só vê o que saiu no diário |
| "Meu robô já lê o PJe, manda para cá" | `link_da_tela`, receita `coletor` | um endereço para o robô entregar publicações, movimentações e processos novos, sem senha ([como](docs/entrada-aberta.md)) |
| "O Caio saiu do escritório" | `passar`, depois `montar_escritorio` | tudo o que está com ele, passado de uma vez, com a lista do que não deu e por quê |
| "Vê os documentos que chegaram por e-mail" | `registrar`, `triar` | a sua IA lê a caixa e salva no Drive; o Prumo diz de que caso é ([como funciona](docs/documentos-por-email.md)) |
| "Vamos fazer a contestação do João" | `pegar_trabalho(id)`, depois com `link` | o caso, o modelo da casa e a pasta; a equipe vê onde a minuta está |
| "Faz um parecer para a Padaria" | `entregar("Padaria…", nome="Parecer", link=…)` | tudo num pedido, sem cadastrar nada antes |
| "Nossos modelos ficam nesta pasta" | `registrar(tipo="conhecimento", …link)` | aparecem sozinhos quando alguém começa um trabalho parecido |
| "Ficou boa, manda pra Ana conferir" | `entregar(id, revisor="Ana")` | o link na caixa da Ana; sem Drive, o texto vira Word |
| "Completa a vara e a classe dos processos antigos" | receita `processos`, `importar`, `decidir` | vem do DataJud; preenche o vazio e não troca o que alguém escreveu |
| "Me ajuda a montar o escritório" | `montar_escritorio`, `diario`, `importar` | começa pela OAB: em poucos minutos, os próprios processos; depois carteira, equipe e rotinas |
| "Todo dia 5, a Dora cobra os honorários" | `fluxos` | diz quando cai e para quem; com o ok, o prazo interno aparece sozinho no dia |
| "Publicação com prazo já entra na agenda, e a IA faz a minuta três dias antes" | `fluxos` | ensaia com o que já chegou; ligado, o prazo aparece com as datas possíveis, e você escolhe |
| "Vou apelar, e tem preparo" | `atualizar` | abre os prazos internos de gerar e pagar a guia, contados da data fatal |
| "Cliente sem notícia há 30 dias, quero saber" | `fluxos` | prazo interno para o responsável, até 3 por dia, dos mais antigos aos mais novos |
| "Pega meus processos no PJe" | receita `acervo`, `importar` | a IA lê a lista no navegador da pessoa, sem abrir intimação, que começaria o prazo |
| "Junta esses PDFs", "atualiza esse valor", "faz a procuração" | `tipos` receitas | os passos, os cuidados e um script que a IA roda no computador da pessoa |
| "O PJe caiu e vence hoje", "tenho audiência quinta" | `tipos` receitas | o que fazer agora, na ordem, com a lei conferida |
| "Leva meus prazos internos para o ChatGPT fazer" | `link_da_tela` fora | um recado para colar; vai sem o nome do cliente e volta para conferir |
| "Guarda isso como receita para os colegas" | `registrar` orientacao | sugestão à vista de todos; sócio ou controladoria consolida ([como a wiki cresce](docs/receitas.md)) |
| "Arruma os cadastros repetidos" | `arrumar`, `decidir` | mostra o que parece repetido e só junta com o seu ok; dá para desfazer |
| "Como vai o escritório?" | `painel` | o que parou, a carga de cada um e a semana |
| "Deixa no painel as propostas sem retorno há 7 dias" | `painel(mudar=…)` | um bloco que se refaz a cada abertura, só com o que a pessoa pode ver |
| "Perdi o celular, cancela meus links" | `link_da_tela("cancelar")` | nenhum link de tela dela abre mais |
| "Quero a agenda no meu celular" | `link_da_tela("calendario")` | página para assinar no iPhone, no Google ou no Outlook |
| "Pode protocolar" | `protocolar` | com um executor ligado: mostra o que vai e, com o seu ok, manda |
| "Protocolei, o comprovante está na pasta" | `entregar(id, link=…, comprovante=true)` | encerra o prazo, com o link da prova |
| "Me avisa por e-mail quando um prazo estiver vencendo" | `avisos` | confirma o endereço e passa a avisar |
| "Quero o resumo do meu dia às 8h30" | `avisos(resumo="08:30")` | todo dia útil, no e-mail, com um link de 24 horas |
| "Olha de hora em hora se tem algo novo" | `onde_estamos(desde=cursor)` | só o que mudou; sem novidade, a IA não incomoda |
| "Já revisei o que a Carla pediu, está neste link" | `entregar(id, link=…)` | o pedido se encerra e a Carla recebe o link |
| "Quem mexeu neste caso?" | `painel(relatorio={"tipo": "historico", "id": id})` | cada passo, com a pessoa e a IA que ela usou |
| "Não consigo fazer o que a Carla pediu" | `encerrar(id, "recusado", motivo=…)` | a Carla fica sabendo, com o motivo |
| "Abre minha tela de hoje" | `link_da_tela("caixa")` | link pessoal de 24 horas, com a agenda junto |
| "Pede pra Carla revisar a minuta até amanhã" | `registrar(tipo="pedido", ...)` | aparece na caixa da Carla |
| "Passa o caso do João pra Carla" | `passar(...)` e, com o seu ok, `passar(confirmar=...)` | caso e prazos mudam de mãos com a nota |
| "Vou viajar na quinta, a Carla cobre" | `registrar(tipo="ausencia", ...)` | alerta se algo ficar descoberto |
| "Quem entende de FIES aqui?" | `equipe(assunto="FIES")` | colegas e o porquê |
| "Empurra a reunião das 10h para quinta" | `mover_compromisso(id, quando=…)` | remarcado, com evento |

As telas estão no [site](https://nailtongomes.github.io/software-juridico-agentico/), refeitas a cada mudança. Para gerar no computador, em `site/`:

```bash
uv run --group telas python scripts/telas.py --site site
```

## Rodar no computador

Requer [uv](https://docs.astral.sh/uv/).

```bash
uv sync --managed-python
```

O `--managed-python` baixa um Python com o SQLite novo, de que o Prumo precisa (3.46 ou mais): o de alguns Linux ainda é antigo.

```bash
uv run prumo demo
```

O `demo` cria um escritório fictício (sócia, dois advogados, controladoria, secretaria e
estagiário) e mostra um token para cada pessoa. Guarde os tokens: eles não aparecem de novo.

```bash
uv run prumo servir
```

O MCP fica em `http://localhost:8000/mcp`, a API em `/v1` (documentação em `/docs`) e o guia
da IA em `/llms.txt`. O banco é um arquivo SQLite em `dados/prumo.db` (mude com `PRUMO_BANCO`).

## Ligar um programa seu

Crie um agente de IA na tela e use o endereço dele: aceita JSON e planilha, responde o que ficou de fora e por quê, e um sócio confere antes
de gravar. O próprio endereço, aberto com `curl`, explica os campos. O Prumo não roda programa de ninguém:
as [receitas](src/prumo/paginas/receitas.md) são sugestões que a IA da pessoa roda por conta dela.

## Começar um escritório de verdade

```bash
uv run prumo comecar --nome "Ana Lima" --oab "RN 1234"
```

O comando cadastra o primeiro sócio e mostra o convite dele. O convite ensina a ligar o Claude, o
ChatGPT ou outro programa. Depois é conversa: **"me ajuda a montar o escritório"**. A IA pede só a sua
OAB, mostra os seus processos e, depois, a equipe: com o seu ok, manda o convite de cada um por e-mail. Pelo WhatsApp, os convites saem da tela Equipe.

Para o Claude e o ChatGPT entrarem, o servidor precisa de um endereço público com HTTPS, informado em
`PRUMO_URL_PUBLICA`. Qualquer outra IA
com MCP entra do mesmo jeito: o convite copia um recado pronto, e ela se conecta com o código da pessoa (R-121).

**As publicações do DJEN são lidas por um computador do escritório**, porque o CNJ recusa servidor de hospedagem,
mesmo no Brasil. Prepara-se uma vez, em cinco minutos: [docs/instalacao.md](docs/instalacao.md#o-diário). O
servidor também tenta, uma vez por dia e só por OAB (`PRUMO_DIARIO_HORAS`). Se ninguém conseguir, o Prumo avisa.

**Nenhuma publicação fica esquecida.** Ela chega classificada em “É com você”, “Só ciência” ou “Dúvida”. A sua IA cadastra os prazos, a dúvida pela data mais próxima e a confirmar, e desfaz em lote o que errou (R-461, R-462).

Programas que só aceitam token (o convite também gera um):

```bash
claude mcp add --transport http prumo http://localhost:8000/mcp --header "Authorization: Bearer <token da pessoa>"
```

## Equipe e tokens

```bash
uv run prumo pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
```

```bash
uv run prumo token criar --pessoa pes_xxxxxxxx --nome "Claude da Ana"
```

```bash
uv run prumo token revogar --prefixo prumo_AbCdEf
```

Papéis: `socio`, `advogado`, `controladoria`, `secretaria`, `estagiario`, `agente`. Um token
com `--escopo leitura` só consulta; com `--escopo prepara`, deixa pronto e a pessoa decide (R-271).

## Instalar

Passo a passo, custos e como escolher: **[docs/instalacao.md](docs/instalacao.md)**.

| Onde | Como |
|---|---|
| Servidor com Docker | `compose.yaml` e um `.env`: a imagem está no ghcr.io |
| Sliplane e outros contêineres | `Dockerfile`, volume em `/dados` e `PRUMO_ROTINAS=1` |
| Windows (WSL) | dois cliques em `instalar/windows.cmd` |
| Demonstração grátis | `render.yaml` no Render, com dados inventados |

`prumo conferir` mostra o que falta. Levar as cópias para fora do servidor, ensaiar a volta e exportar tudo:
[docs/piloto.md](docs/piloto.md).

## Testes

```bash
uv run pytest -q
```

```bash
uv run ruff check src tests
```

## Licença

Prumo é software livre sob a [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0).

Em termos práticos:
- você pode usar, estudar, modificar e redistribuir, inclusive comercialmente;
- quem oferecer o Prumo **modificado** pela rede (como serviço para escritórios) precisa
  disponibilizar o código-fonte dessas modificações aos usuários, sob a mesma licença. As telas
  já trazem um link para o código-fonte: aponte-o para o seu repositório se modificar;
- extensões que conversam com o Prumo só pela API ou pelo MCP (Datalake, Alfred, monitores) são
  programas separados e podem ter licença própria.

Este resumo não substitui o texto da licença.

