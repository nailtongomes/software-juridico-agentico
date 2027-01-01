# Princípios: por que o Prumo é assim

O que continua valendo dos três documentos de planejamento de dezembro de 2026 (proposta, extensibilidade, trabalho e agentes). O resto virou
código, com as razões em [decisoes.md](decisoes.md), ou foi descartado, com o motivo em [roadmap.md](roadmap.md#o-que-foi-descartado-ou-adiado-e-por-quê).
Os textos originais estão no [histórico do repositório](https://github.com/nailtongomes/software-juridico-agentico/tree/bd45d01/docs).

## O que muda em relação ao software jurídico comum

| Comum | Prumo |
|---|---|
| O advogado vai até a tela | a IA dele vai até o sistema; a tela é o plano B |
| Quer ser o lugar de tudo | é o lugar da verdade da equipe; arquivo, e-mail e agenda continuam onde estão |
| Cada advogado é uma ilha | cada um é dono do seu trabalho; pedidos, passagens e conhecimento circulam |
| Mudar exige desenvolvedor | a pessoa pede, a IA propõe, o Prumo ensaia e alguém aprova |

O Prumo não tem IA dentro. **Quem pensa é a IA da pessoa, quem garante as regras é o servidor, e quem decide é gente.** O trabalho difícil fica com a
IA de fora; o nosso serviço continua leve.

## O que entra e o que fica de fora

Decisão de 27/12/2026, que guia a evolução daqui em diante: **só entra o que precisa ser lembrado e compartilhado entre pessoas do escritório.** Um
serviço leve cresce; um serviço que faz de tudo só engorda.

### Quando alguém perguntar “cadê essa função?”

Pergunte qual resultado a pessoa precisa obter. Explique o que o Prumo já registra e ofereça uma forma concreta de completar o trabalho. O escritório deve poder trocar de aplicativo amanhã sem perder um compromisso jurídico.

| Pedido | O agente do escritório pode construir | O Prumo preserva |
|---|---|---|
| “Cadê o WhatsApp?” | Extensão de navegador que transforma uma mensagem selecionada em proposta de prazo, com prévia antes de gravar | Providência confirmada, cliente, responsável e data |
| “Cadê o financeiro?” | Miniapp que compara parcelas com o extrato autorizado e aponta divergências | Prazo interno de cobrança ou repasse e quem responde por ele |
| “Cadê o timesheet?” | Cronômetro externo vinculado ao identificador da etapa, com pausas, tarifas e relatório de horas reais | Etapa, estimativa para distribuir trabalho e entrega |
| “Cadê XYZ?” | Usar o aplicativo existente para um pedido avulso. Para uma rotina, propor miniapp ou extensão conforme o local de trabalho | Apenas o resultado necessário para outra pessoa ou IA continuar |

Esses exemplos são propostas para o agente desenvolver. A [calculadora de custo previsto](../src/prumo/receitas/miniapp.md) já serve de exemplo executável. Uma estimativa não comprova horas faturáveis.

A extensão roda fora do servidor do Prumo. Peça acesso apenas ao site e à seleção necessários. Mostre a prévia, respeite as autorizações do canal e mantenha credenciais em serviço privado ou processo local protegido. Não injete chaves na página. Use a API para operações autorizadas e MCP para o agente. Se faltar uma operação, documente a lacuna e preserve a decisão humana.

**A régua.** Todo pedido novo passa por estas perguntas, na ordem, e para na primeira que responder:

| # | Pergunta | Se sim |
|---|---|---|
| 1 | A IA da pessoa, ou um programa que ela já tem, faz isso? | fica de fora. O Prumo entrega o dado e recebe o resultado |
| 2 | É um jeito de resolver um problema que se repete? | vira **receita**: texto na wiki, sem código no servidor |
| 3 | Existe ferramenta gratuita que resolve? | entra na receita `ferramentas`, dizendo se o arquivo sai do computador |
| 4 | Esquecer isto prejudica **outra** pessoa do escritório, ou o cliente? | vira **memória**: cabe num tipo de nota que já existe? |
| 5 | É uma regra que ninguém pode pular, nem a IA? | vira **regra** no servidor (prazo, sigilo, conferência, prova) |
| 6 | Nenhuma das anteriores | não entra. Fica anotado no [roadmap](roadmap.md#o-que-foi-descartado-ou-adiado-e-por-quê), com o motivo |

Ferramenta, tipo de nota ou dependência nova, além disso, pede uma decisão D-xx que diga **o que saiu no lugar**. O teste `tests/test_regua.py` conta: hoje são
29 ferramentas, 24 tipos e 14 dependências, e o número só muda com a decisão escrita.

**As três camadas**

| Camada | O que é | Quem mantém | Quanto pode crescer |
|---|---|---|---|
| Memória e regras | prazos, casos, publicações, quem faz o quê, a prova | o servidor | devagar: cada item pesa para sempre |
| Saber fazer | receitas, regras da casa, teses, modelos por link, ferramentas indicadas | o escritório e a comunidade | à vontade: é só texto |
| Fazer | ler, escrever, calcular, transcrever, navegar, enviar | as IAs de cada um | não é nosso |

**A exceção.** A [rede de advogados](decisoes.md) (D-269) não passa nesta régua: um perfil não é memória do escritório. Entrou por decisão de quem faz o Prumo, porque a IA de fora não teria onde achar outro advogado. Fica pequena: perfil, busca e contato direto, sem
preço, sem nota, sem pagamento, sem ferramenta nem tipo de nota novos, e longe dos dados dos casos.

### Várias IAs, um escritório só

Cada pessoa tem a IA que prefere, e pode ter mais de uma, com perfis diferentes: publicações, controladoria, minutas, atendimento. **Elas não conversam entre si: conversam
pelo Prumo.** A harmonia vem de quatro coisas, que são regra, e não combinado:

- **uma pessoa responde por cada IA**, e a IA alcança só o que essa pessoa alcança;
- **um trabalho tem um dono por vez**, e todos veem quem está com ele;
- **a IA prepara, a pessoa decide**: data de prazo, protocolo, encerramento e mensagem a cliente;
- **o que uma aprende fica no Prumo**, e não na memória de um aplicativo.

A receita [`equipe-de-ias`](../src/prumo/receitas/equipe-de-ias.md) traz os perfis e a rotina de cada um, para colar.

### O trabalho sai, é feito fora e volta

A minuta não precisa ser escrita aqui. A pessoa leva o trabalho a qualquer IA por um link, sem instalar nada, e ele volta de um destes jeitos: a peça, o link da peça ou só “ficou pronto”. O
Prumo guarda o que importa à equipe: com quem está, desde quando, e que voltou. **Voltar pronto não encerra**: alguém confere, e prazo só fecha com o comprovante.

### Passo a passo que a comunidade melhora

Problema que se repete na advocacia tem [receita](receitas.md): nasce com quem resolveu, vira da casa quando um sócio ou a controladoria confere e, se serve a todos, entra na versão seguinte. É aqui que o Prumo cresce sem pesar.

### Núcleo e legado

Decisão de 30/12/2026 ([D-340 a D-344](decisoes.md)). O **núcleo** é o mínimo que tem de funcionar bem, para gente e para IA. Defeito nele passa na frente de tudo.

| Núcleo | O que é | Liga-se a |
|---|---|---|
| **Cliente** | de quem é o problema, e quem cuida dele | seus processos, publicações e prazos |
| **Processo** | o número no tribunal | um cliente, um advogado que responde |
| **Publicação** | o que o tribunal disse; nunca fica sem destino | um processo; vira prazo, compromisso ou ciência |
| **Prazo** | tudo o que tem data para cumprir. **Processual** termina com o comprovante; **interno**, com “já fiz” | um processo ou um cliente, e uma pessoa |

Sustentam o núcleo e ficam: agenda, sigilo, conferência, histórico, contagem, distribuição e cópia de segurança.

**Legado** é nome ou jeito antigo que continua funcionando, para nada quebrar, mas que não se usa em nada novo:

| Legado | No lugar | Até quando |
|---|---|---|
| a palavra “tarefa”: tipo no banco, chaves (`minhas_tarefas`), endereços (`/tarefas/…`), assunto de importação | prazo interno; a tradução fica em `src/prumo/subtipos.py` | sai quando houver outro motivo para mexer no banco |
| criar o caso antes do processo | registrar o processo com o cliente (R-510) | o caso fica, para sigilo e para juntar processos |
| “data interna” do prazo processual (`data_interna`) | na tela, “deixar pronto até” | o nome do campo fica |
| ficar com a primeira OAB da publicação | cliente, OAB única, fila (R-507) | já saiu |
| as etapas de montagem separadas da lista do dia | os cinco prazos do primeiro dia (R-512) | já saiu |
| “Outros agentes”, com cinco permissões | assentos (D-328) | sai em 60 dias, se ninguém usar |

Código novo que escreve “tarefa” para alguém ler é defeito: `tests/test_nucleo.py` confere as telas e as respostas principais.

### O que há hoje, passado na régua

Auditoria de 27/12/2026. Em 28/12, depois da entrevista, saíram possíveis clientes, contratos, valores, horas e a mensagem da rede ([D-289 a D-292](decisoes.md)). Nas outras, a última coluna é o sinal que decide, no piloto.

| O que há | Situação | O que decide |
|---|---|---|
| Clientes, processos, publicações, prazos (processuais e internos), agenda, casos, pedidos, passagens, protocolo com prova | núcleo | não sai |
| Sigilo, conferência, histórico, contagem de 48 horas, cópia de segurança | núcleo: regra que ninguém pula | não sai |
| Teses, modelos por link, regras da casa, receitas | núcleo: é o saber da equipe | não sai |
| Pedidos, dúvidas e boletim do dia | núcleo: é a harmonia entre as pessoas | o boletim sai se ninguém o ler |
| Arquivos, WhatsApp, leitura de e-mail, minuta, script, transcrição, navegar em site | já são da IA de fora | não voltam |
| Ler planilha de outro sistema (`importacao.py`, `colunas.py`, cerca de 2.600 linhas) | em observação: a IA de fora já lê a planilha e manda linha a linha | menos de 1 em 5 escritórios enviar uma planilha |
| Rede de advogados: perfil e busca | em observação: é a exceção (D-269) | menos de 3 em 10 advogados com perfil em três meses |
| Relatórios prontos em planilha e Word | em observação: a IA monta com os mesmos dados | os sócios do piloto dizerem que não abrem. `prumo uso` não separa relatório de painel |
| Ferramentas ligadas de cada pessoa (tipo `ferramenta`) | em observação: talvez baste uma regra da casa | ninguém consultar |

Os números saem de `prumo uso --dias 30`, em cada escritório: o que se registrou, o que ninguém registrou, planilhas enviadas e trabalho levado para fora. Só quantidades.

Para tirar: mostrar os números, perguntar a quem usa, e deixar o dado sair em planilha antes.

## Ponte, e não canal: por que o Prumo não manda WhatsApp

Decisão de 27/12/2026, que faz parte da essência do projeto: **o que os agentes de IA já têm como ferramenta, o Prumo não faz.**

O foco é ser um serviço eficiente de controladoria jurídica: prazos, agendas e publicações, com dados padronizados e confiáveis para uma equipe trabalhar com segurança. O resto é ponte. O agente traz o que quiser e pega o que precisa, dentro do que a pessoa dele pode ver.

O WhatsApp é o exemplo mais pedido, e fica de fora por estes motivos:

- **O agente já tem.** Os oficiais e os não oficiais ligam uma sessão do WhatsApp Web ou o WhatsApp Business. Refazer isso aqui seria uma versão pior da mesma coisa.
- **O número e a conversa são da pessoa.** Ela escolhe a ferramenta, a conta e o custo, e troca quando quiser, sem mexer no Prumo.
- **Mensagem a cliente é ato do advogado.** Quem decide o que vai, quando e para quem é ele, com a IA dele.
- **Pesa e arrisca.** Seriam conta comercial, modelos de mensagem aprovados, sessão aberta, senha guardada e um número que pode ser bloqueado, em cada escritório. Um defeito ali tiraria a atenção do que não pode falhar: o prazo.

O que o Prumo entrega: o relatório, a lista do dia ou a notícia aprovada, já conferidos e só com o que a pessoa pode ver. O agente escreve a mensagem e combina com ela a rotina: por onde, a que horas e para quem. A orientação está na página `email` da ajuda.

O que o Prumo manda sozinho é só por e-mail, e quase só para a equipe: convite, resumo, alarme de prazo e aviso de mudança grande. É a rede de segurança de quem está sem IA naquela hora, e não um canal de conversa.

**A pergunta para todo pedido novo:** a IA da pessoa já faz isso, ou outro programa que ela usa? Então o Prumo não faz: entrega o dado certo e ensina o caminho. Mesmo critério de arquivos (D-98), leitura de e-mail e agenda.

## Tudo é um fio

```text
ENTRADA ──────> TRABALHO ──────> ENTREGA ──────> SAÍDA
o que chegou    o que fazer,     o que foi       o que saiu do escritório,
                quem, até quando produzido       com a prova
```

Publicação, prazo, minuta e comprovante são passos do mesmo fio, e não cadastros separados. De qualquer ponto se responde “por que isto existe?” e
“no que deu?”. É esse histórico que não se compra pronto: com ele, `buscar` mostra as publicações parecidas e o que a casa fez em cada uma, com os
exemplos à vista e sem inventar porcentagem.

## O que veio de quem conhece o ofício

Respostas de 21/12/2026, que viraram regra:

| Tema | Decisão | Regras |
|---|---|---|
| Ciclo do prazo | data interna, revisão, dupla conferência, fechamento só com protocolo | R-01 a R-05 |
| Publicação | sempre tem destino, com motivo | R-10 a R-12 |
| Desdobramentos | um caso, vários processos | R-20, R-21 |
| Controladoria | adiciona direto na agenda, sem aceite | R-31 |
| Falhas mais caras | publicação não lida, prazo contado errado, ninguém responsável | R-11, R-07, R-06 |
| Carga | só indicador; nada é bloqueado | R-80 |
| Alfred e Datalake | são extensões; o núcleo não os conhece pelo nome | R-90, R-91 |

## Sistemas de fora entram por uma porta

O núcleo funciona sem nenhuma extensão. Quem traz ou leva dado conversa por um contrato, e trocar de fornecedor não mexe no Prumo:

| Para quê | Como, hoje |
|---|---|
| Protocolar | porta [`executor_tribunal/v1`](portas/executor_tribunal.md) (Alfred, ou outro) |
| Trazer publicação, andamento e cadastro | o endereço de uma IA ou robô: [entrada-aberta.md](entrada-aberta.md) (Datalake, captura própria) |
| Agenda no celular | `.ics` |

**Começa do lado da IA, que não custa nada.** Vira porta quando mais de uma pessoa precisar, ou quando não puder depender de alguém lembrar.

## O método, sem o nome

O desenho vem da produção enxuta, mas **não se fala em Toyota com o cliente**: fala-se em “prazo parado”, “carga da semana” e “alerta”.

| Ideia | No Prumo |
|---|---|
| Não deixar o erro passar | dupla conferência, destino obrigatório, comprovante |
| Parar e avisar | nada falha em silêncio: o que parou aparece para quem resolve |
| Nivelar a carga | “Quem está com o quê”, sem comparar pessoas |
| Trabalho padronizado | fluxos, com os passos e quem faz |
| Ver o trabalho real | o painel conta o que aconteceu, e não o que alguém declarou |

## Ideias guardadas

Nenhuma está no plano. Voltam se a condição acontecer:

| Ideia | Rever quando |
|---|---|
| Quadro kanban com limite de tarefas por pessoa | um escritório pedir para ver o trabalho em colunas |
| Fluxo com estados e desvios | três escritórios pedirem o mesmo desvio (D-178) |
| Tempo parado em cada etapa, com um resumo do que melhorou | houver três meses de uso real para medir |
| Testar uma mudança só para si antes de valer para todos | uma mudança aprovada atrapalhar a equipe |
| Advogado de outro escritório num caso só | dois escritórios usarem juntos |
| Busca por significado, e não só por palavra | a busca atual não achar o que a pessoa sabe que existe |
| Pacotes de fluxos por área, trocados entre escritórios (as receitas já fazem isso com texto) | dois escritórios da mesma área montarem coisas parecidas |

## De onde pode vir receita

O núcleo é livre. O que se cobra é o que dá trabalho a alguém: hospedar e cuidar (assinatura), implantar com método, extensões por uso (protocolo,
captura) e pacotes prontos por área. A conta para começar está em [limites.md](limites.md#cobrar).
