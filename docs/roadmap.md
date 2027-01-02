# Roadmap: onde estamos e o que falta

Atualizado em 02/01/2027. Este arquivo muda em todo PR: se algo aqui estiver velho, é defeito. O porquê de cada virada está em [progressao.md](progressao.md).

## Sequência aprovada após a auditoria de canais

1. **2.49.0 entregue** — [Assumir e entregar minutas pela API](canais.md#minutas-pela-api). Reenvio protegido, revisão humana e testes de concorrência e isolamento.
2. **2.50.0 entregue** — [Cadastro conjunto pela API e MCP](canais.md#cadastro-com-etapas) com a gravação do painel. Reenvio entre canais e reversão integral se uma etapa falhar.
3. **2.51.0 entregue** — [Permissões e confirmações de prazos](canais.md#permissões-e-confirmações-de-prazos). Verificar o assunto e os executores na confirmação. Exigir etapa liberada para a IA iniciar e entregar. Testes entre painel, API e MCP.
4. **2.52.0 entregue** — No desktop, filtre a mesa pelos totais de triagem, IAs e revisão. Abra as revisões da equipe na lateral. No celular, use Decidir agora quando houver pendências. Validado com a demonstração local em Chromium.
5. **2.53.0 entregue** — [Ensaio solo e em equipe](ensaio-escritorios.md). Quatro cenários, 14 reenvios sem duplicatas. Corrigido o aviso de data fatal informada.

**2.54.0 entregue** — [Piloto HTTP local](piloto-http.md). Cadastro sem prova volta à fila com nova publicação. Envios simultâneos geram um só lote de revisão.

**2.55.0 entregue** — [Cadastro parcial por API e MCP](canais.md#cadastro-parcial). Um relato vira trabalho para conferência, sem criar registros judiciais fictícios.

**2.56.0 entregue** — [Distribuição por especialidade](canais.md#distribuição-de-cadastros). Confirmada a entrega da IA para revisão do autor.

**2.57.0 entregue** — [Retomada da fila](canais.md#retomar-uma-fila) pelo responsável mesmo com uma única IA.

**2.58.0 entregue** — Minha decisão reúne trabalhos com datas e entregas da própria pessoa. A ficha abre a conferência correspondente.

**2.59.0 entregue** — [Manutenção e personalização segura](manutencao.md). Separados formulários, páginas, grupos de rotas, respostas aos agentes e validação de passos. Corrigido o zero explícito nos fluxos. Antes do editor de marca, separar preferências da mesa e validar o isolamento visual entre escritórios.

**2.60.0 entregue** — [Mesa modular](manutencao.md) e entrada pelo navegador em `/entrar`. Quem abriu o escritório com IA pode pedir um convite por OAB ou e-mail e acessar a caixa sem uma IA conectada. Requer SMTP e e-mail cadastrado. Próximo passo para personalização é validar preferências e identidade visual entre escritórios.

**2.61.0 entregue** — [Cobertura para o lançamento](mercado.md). Busca na mesa por etiquetas, nomes sem acento e número CNJ sem pontuação. Guia de trabalho externo no llms.txt, MCP e API. Comparadas as ofertas públicas de Astrea, EasyJur, Legal One, Projuris ADV e ADVBOX. Próximos passos incluem ensaiar falhas na cobertura de publicações e avaliar filtros por responsável e período.

**2.62.0 entregue** — [Miniapps externos](../src/prumo/receitas/miniapp.md). O agente oferece uma extensão para necessidades recorrentes. Exemplo local de custo previsto com leitura pela API e simulação sem dados reais. Próximo passo, se houver demanda por compartilhamento, é avaliar credenciais limitadas a um registro e por operação antes de oferecer extensões hospedadas.

**2.63.0 entregue** — [Continuidade antes da entrega](continuidade-do-trabalho.md#onde-parou). Salvamento parcial com controle de versão, retomada pela API e MCP e ficha Onde parou no painel. No escritório-modelo abra Com IAs e depois Comparar contratos.

**2.64.0 entregue** — [Coordenadora e subagentes externos](../src/prumo/receitas/equipe-de-ias.md). Fila compacta própria, início de até cinco etapas por transação e retomada separada. A mesa destaca alertas de cobertura do DJEN, IAs sem contato e etapas em atraso ou sem atualização há 24 horas. Na demonstração, abra Precisa de atenção e selecione Atlas.

**2.64.1 entregue** — [Diretriz para agentes e colaboradores](../AGENTS.md). WhatsApp, financeiro, timesheet e outras personalizações ficam em ferramentas externas. Antes de ampliar o núcleo, verificar se basta orientar o agente a criar um miniapp ou uma extensão de navegador.

**2.65.0 entregue** — Cobertura do DJEN por fonte na mesa, no MCP e na API. O resumo das OABs usa a data comum a todas as inscrições ativas. Ensaiamos falha parcial e recuperação com dados simulados.

**2.72.0 entregue** — Avisos de prazo. Data que já passou só entra por importação. O alerta da data aparece também em Criar prazo. O fechamento separa recibo, declaração e perda do dia.

**2.73.0 entregue** — [Novo padrão de design](design.md) (D-412). Os prazos no fio, o lugar onde a pessoa parou e uma só aparência no computador e no celular. Falta: testar com gente de verdade os quatro critérios do fim de `design.md`; refazer o painel da semana e o do dia; levar a aparência à página de apresentação. Nunca verificado: leitor de tela, Safari e Firefox.

## Plano aprovado em 02/01/2027: produção, IA zeladora, documentação e preço

Uma fase por PR, nesta ordem. Metas: nenhuma falha descoberta por cliente, volta em até 5 minutos, produção no máximo 7 dias atrás da última versão.

| Fase | O quê | Situação |
|---|---|---|
| 1 | O erro aparece antes de chegar a quem usa (D-413): fotos e navegador no PR, ida e volta entre versões, suíte em dias futuros, `atualizar.sh` com volta automática | pronta para revisão na 2.74.0 |
| 2 | **IA zeladora:** acesso à parte, que só lê saúde, versão, cópias e erros; propõe por issue ou PR; age em três coisas (copiar, ensaiar a volta, atualizar ou voltar), cada uma com o ok de quem hospeda. Sem terminal, banco, segredo nem nome de cliente | a fazer |
| 3 | **Documentação:** um índice por situação, README de uma página, sumário nos documentos longos, os guias de piloto num só, e um teste contra link quebrado e documento fora do índice | a fazer |
| 4 | **Preço e oferta na hospedagem:** grátis até 200 processos ativos; R$ 29,90 por mês com cópias automáticas; **operação assistida** a R$ 549 com robôs, scripts especializados e suporte humano, e 50% de desconto no Alfred para peticionar. Uma linha na aba Escritório, só para sócio, acima de 200 processos ativos | a fazer |

**Fora, a pedido (02/01/2027):** segurar a etiqueta `latest` por 24 horas. Ainda se testa direto na última versão; rever quando o primeiro escritório de fora pagar.

**Nunca verificado (2.74.0):** o `atualizar.sh` no servidor de produção, e com vários escritórios de verdade. Foi ensaiado em contêineres, com versões estragadas de propósito.

## Prioridade após 2.65.0 — primeiro escritório com quatro advogados

O [roteiro do piloto](piloto-quatro-advogados.md) define a rotina de cada pessoa, comandos disponíveis, lacunas e critérios de aceite. As seis entregas de software estão nas versões 2.66.0 a 2.71.0. A validação com amostra real segue pendente. O piloto começa em paralelo com a conferência oficial. A autonomia aumenta por operação validada.

| Ordem de PR | Entrega proposta | Como demonstrar que funciona |
|---|---|---|
| 1 · 2.66.0 | Mesa do dia e plantão por advogado, com cobertura limitada às OABs. A dupla compartilha entradas novas sem vínculo e mantém as permissões dos casos. Separar agenda pessoal de exceções do escritório. | Quatro contas e suas IAs. Cada sócio acha o que vence hoje. A dupla recebe publicações autorizadas. Um processo restrito não vaza por busca, sugestão ou histórico. |
| 2 · 2.67.0 | Conciliação por código, busca de advogado nos cadernos e radar de clientes da carteira. Origens na ficha, API e MCP. | Reproduzir o teste de seis ocorrências e três atos, falha parcial e retorno da coleta. Sinalizar pesquisas sem suporte. |
| 3 · 2.68.0 | Triagem compartilhada na web, MCP e API. Reutilizar a simulação e validação atuais. Ampliar a documentação de `tipos` com roteiro por papel, pré-requisitos e decisões humanas. | Um agente encontra o guia, lista chegadas e simula. Duas advogadas decidem simultaneamente e só uma gravação prevalece. Outra sessão retoma com a origem visível. |
| 4 · 2.69.0 | Regras editáveis de distribuição por processo, cliente e histórico. Explicar a escolha e manter dúvidas com a dupla. | Simular conflito, resposta pontual, regra aprovada, revogação e responsável ausente. Nenhuma resposta pontual altera a regra. |
| 5 · 2.70.0 | Aplicar fluxo na própria triagem e acompanhar até o comprovante. Reutilizar cadastro conjunto, revisão e entrega. | Reenvio entre canais não duplica etapas. Falha no fluxo mantém o ato pendente e visível. Minuta entregue não encerra prazo judicial. |
| 6 · 2.71.0 | Fechamento diário disponível. Piloto assistido a executar. Medir divergências, abandono, cobertura e tempo de resposta. | Conferência independente, recuperação de backup e ausência de uma pessoa ou IA ensaiadas. Sócios decidem se ampliam a autonomia. |

## Continuidade no piloto e após a validação

Os itens 1 e 2 abaixo alimentam os PRs 2, 3 e 6 do piloto. Reservas e substituição automática dependem dos ensaios de concorrência e sigilo.

1. **Falhas de cobertura e abandono.** No piloto, comparar o painel com o DJEN e ensaiar indisponibilidade. Validar quem assume a conferência e como registra a conclusão antes de automatizar a delegação.
2. **Retomada compacta.** Estender a consulta compacta da coordenadora aos demais executores, incluindo origem visível. Medir o tamanho e as chamadas até a primeira ação com duas ferramentas externas.
3. **Reserva temporária.** Após validar abandono com dados fictícios, ensaiar renovação, expiração e rejeição de envio tardio. Manter a transferência manual enquanto houver risco de duplicar trabalho ou expor um caso.
4. **Substitutos autorizados.** Permitir uma ordem de substituição por especialidade e acesso, com aviso ao responsável. Antes de ativar, provar isolamento, revogação e entrega única. Reservar protocolo e decisões à pessoa.
5. **Memória por processo e supervisão.** Separar fatos com fonte, tentativas descartadas, pendências e diretrizes aprovadas. Mostrar ao advogado quais trabalhos precisam de intervenção. Não promover automaticamente um relato de agente a regra do escritório.

**Próximo passo** — Piloto supervisionado. Validar no servidor publicado com dados fictícios, agente agendado, alertas e restauração.

A [matriz de canais](canais.md) acompanha o OpenAPI de /v1 e as ferramentas MCP. Validar em cópias autorizadas antes de substituir a gravação legada e retirar o cadastro de caso.

**2.48.0 entregue** — O cadastro com etapas resume o rascunho por pessoa e fila de IA. Na demonstração, crie um prazo, adicione uma etapa para Dot e abra o nome dela no resumo para ajustar a etapa.

**2.47.0 entregue** — Novo prazo e etapas mostram o efeito do rascunho na agenda. Na demonstração, altere os minutos, adicione uma etapa e compare a sugestão antes de salvar.

**2.46.0 entregue** — Ao restringir o assunto da Petrobras com Francisco na equipe, compare a carga prevista de cada pessoa, ajuste os destinos e edite as notas antes de confirmar os cinco repasses.

**2.45.0 entregue** — Na prévia da equipe e do sigilo, o sócio redistribui prazos internos e judiciais de quem perderá acesso. Em Processos, teste a restrição do assunto da Petrobras e confira os cinco repasses sugeridos.

**2.44.0 entregue** — Em Processos, abra **Quem pode ver?** e revise equipe, sigilo e tarefas das suas IAs. A alteração vale para o assunto inteiro e exige prévia atualizada.

**2.43.0 entregue** — Política de leitura por assunto, sincronizada com o cadastro anterior. O sócio vê sigilo, responsável e controladoria ao consultar os leitores de um processo. O ensaio em memória compara também as políticas.

**2.42.0 entregue** — Consulta de leitores por registro para o sócio. Ensaio de vínculos em memória com testes de sigilo, substituição, fim de delegação, referência ausente e ambiguidade. Na demonstração, abra Petrobras como Nailton e clique em **Quem pode ver?**

**2.41.0 entregue** — Fichas com atalhos para o primeiro item de cada grupo e histórico com responsável e situação. Cadastro interno pelo cliente ou processo, etapas com vínculo herdado e mapa de acesso em D-379.

**2.40.0 entregue** — Tempo até a primeira proposta de IA, acesso à publicação há mais tempo na fila sem resposta e propostas para revisão. Na demonstração, abra a Agenda das IAs e confira a sugestão da Clara para a Oficina Lagoa Azul.

**2.39.0 entregue** — Modelos de prazo no perfil, com proteção contra alterações concorrentes. Para levar um modelo local ao celular, abra-o no computador e clique em **Salvar modelo**.

**2.38.0 entregue** — Mesa personalizável, agendas separadas, editor rápido com etapas e modelos locais, etiquetas, conexão MCP e triagem na fila das IAs. O modelo simula atendimento à Petrobras.

**Em uma frase:** o Prumo está pronto para um escritório em servidor próprio e para receber contas do público num endereço só. Duas IAs de fora já fizeram o roteiro
inteiro. **O endereço está no ar desde 29/12/2026**, e o primeiro escritório de verdade mostrou que o dado do tribunal não é confiável.

## Prazos e supervisão · 2.37.0

No produto e na demonstração há cadastro contextual, etapas antes e depois do ajuizamento, histórico por processo e cliente, identificação das IAs e troca de fila com prévia. O MCP aceita passar com item="fila:Lívia" e para="Dot". O painel carrega trechos das publicações longas, guarda a preferência de seções e bloqueia cliques atrás do detalhe aberto. A demonstração inclui Dot, texto longo e trabalho disponível da Lívia.

Validado localmente em Chromium e com exemplos sintéticos. As medições do DJEN estão em D-374. Falta observar o uso real com o advogado. Próximos PRs — conferir se a exposição de etapas precisa de uma árvore na própria ficha e se a troca deve permitir seleção parcial. Adiamos o repasse automático pelo risco de trabalho duplicado, e a conexão automática aos provedores por depender de autorização e suporte individual ao MCP.

## Escritório-modelo · 2.36.0

As duas entradas públicas mostram a mesma experiência, com o número da versão instalada. A equipe compartilha o cenário de três processos. Solo tem uma cópia própria. As três IAs têm atividades simuladas. Há planejamento, ajuste de revisão e conferência. Testamos com dados fictícios e Chromium em duas larguras. Falta validar no servidor público e com o advogado.

Próximo PR — guiar a pessoa até a novidade de cada versão e identificar na tela as ações indisponíveis. Depois, ampliar os cenários conforme o piloto e retomar a redistribuição assistida. Adiamos integrações e gravações livres na demonstração pública para evitar uso de dados reais.

## Continuidade entre advogado, IAs e equipe

**2.35.0.** Hoje e a fila do responsável sinalizam entregas internas de IAs para hoje ou atrasadas. O pedido copiável identifica a etapa para consultar e propor uma transferência. Próximo PR após o piloto com advogado solo — avaliar a troca direta na tela com prévia e confirmação. Adiamos a troca automática pelo risco de duplicar trabalho em andamento.


**PR #149.** A fila pelo MCP e por `GET /v1/fila` distingue interna e fatal, situação e próxima
ação. A retomada identifica a última entrega visível e a correção pedida. Na tela Hoje e na
fila do responsável, um prazo reúne as tarefas vinculadas, agrupadas por IA. A tarefa em revisão sai da fila da IA e volta se houver correção. O comando em
“Resolver um prazo” ajuda a planejar a divisão. A conferência e o comprovante continuam valendo.

**Ensaio local com dados fictícios.** Dez pessoas, duas IAs, 12 prazos e 24 prazos internos.
A primeira página mostrou dez de 12, agrupados por IA. Uma conexão revogada recebeu HTTP 401.
A mediana das 20 consultas pelo cliente de teste foi 18 ms, sem rede externa.

**2.31.0.** Cadastro solo com recuperação pelo e-mail do titular e orientação para a IA
reutilizar a conta. Equipe antecipa permissões, pede confirmação para acesso de sócio e
oferece um pedido copiável para cadastrar IA autônoma. A CI publica versões novas e
conserva sete releases. O roteiro local usa e-mail simulado.

**2.32.0.** Distribuição de até dez entregas de um prazo entre pessoas e IAs, com prévia,
datas em dias úteis, dependências e confirmação única pelo MCP ou HTTP. O teste de duas
confirmações simultâneas gravou um lote. [Exemplo](continuidade-do-trabalho.md#como-distribuir-um-prazo).

**2.33.0.** Em Hoje, o advogado revisa duas etapas sugeridas, edita ou remove uma e salva
com as datas calculadas. Na conversa basta descrever o trabalho. Se o advogado indicar
várias IAs para a mesma entrega, a prévia propõe uma delas pela carga visível.
A escolha é confirmada antes da atribuição. O ensaio em navegador móvel usou dados fictícios.

**Critério para os próximos PRs.** Quem começa deve conseguir concluir o caminho comum sem
configurar o sistema. Propor padrões reversíveis, mostrar o resultado em português e aceitar
ajustes pela conversa. Manter explícitas as decisões jurídicas e a concessão de acesso.

**2.34.0.** A pessoa escolhe em Hoje, pelo painel da IA ou pela API quantos dias úteis
reservar para revisão nos próximos planos. A escolha acompanha a conta entre sessões.
Um ajuste pontual vale só para a etapa. A troca preserva o texto em edição e exige uma
nova prévia se as datas sugeridas mudarem. Validado em navegador com dados fictícios.

**Publicação.** Na primeira vez com oito releases, a limpeza terminou com sucesso mas
restaram oito publicações. A excedente foi removida e a tag preservada. A CI passa a
aguardar a versão nova na listagem e a conferir o limite depois da limpeza. Revalidar
no GitHub quando sair a próxima versão.

**Próximos PRs, em ordem**

1. Ensaiar cadastro, administração e revogação por IA pessoal com clientes reais MCP e HTTP.
   Medir quantas consultas o advogado solo precisa fazer. Avaliar a segunda conferência sem
   equiparar duas sessões do mesmo titular a duas pessoas.
2. Testar os padrões e a mudança de antecedência com advogados iniciantes.
   Avaliar redistribuição quando a IA não responder. A escolha pela carga evita concorrência
   inicial. Adiar reservas com expiração até validar abandono e reenvio de entregas.
3. Testar a [passagem entre sessões e equipes de até dez pessoas](continuidade-do-trabalho.md)
   com agentes de fornecedores diferentes. Validar acesso revogado e recuperação de diretrizes
   aprovadas por matéria. Os testes locais com dados fictícios não cobrem esse piloto.

Leitura de e-mail, Drive, modelos de IA e execução agendada ficam nos agentes externos.
Rever integrações apenas se faltar uma informação compartilhada ou uma garantia jurídica.

## O que está pronto

| Assunto | O que já faz | PR |
|---|---|---|
| Caderno e acesso | casos, clientes, processos, busca, histórico; cada um vê o que é seu | 1, 18 |
| Entre colegas | pedidos do começo ao fim, passagem de caso, agenda de cada um, ausências | 1, 3, 36 |
| Publicações | leitura do DJEN pelo computador do escritório, triagem, opções de prazo, repetidas juntas | 4, 6, 12, 35 |
| Trabalho | tarefa, minuta no Drive, conferência por outra pessoa, comprovante que encerra | 3, 8 |
| Cliente | notícias aprovadas pelo advogado, página do cliente, documentos por e-mail | 14, 38 |
| Modelos | organizados aqui, guardados no Drive | 15 |
| Começar | guia passo a passo, carteira tirada do diário, planilha, convites, demonstração | 5, 17, 38 |
| Rotina | fechar o dia, painel por papel, avisos por e-mail, alarme das 17h | 16, 20, 36, 40 |
| IA | ferramentas por papel, wiki sob demanda, agentes de fora por um endereço | 13, 39, 41, 43 |
| Servidor | contêiner no servidor e programa no Windows, cópia conferida, vigia, levar os dados embora | 9, 11, 42 |
| Limites de uso | tamanho, ritmo, espaço, pessoas e desfazer: [limites.md](limites.md) | 44 |
| Convites pela conversa | o sócio pede, confere os endereços, e o Prumo manda por e-mail; a IA não vê o link | 45 |
| Flexível com a IA | nome no lugar do código, campo próprio de cada casa, menos tipos, uma ferramenta só para regras, tela Equipe curta | 46 |
| Mais simples por dentro | saiu a biblioteca de scripts; um arquivo só para criar o banco | 47 |
| Receitas | seis problemas que se repetem na advocacia, com passos, cuidados e script que a IA da pessoa roda | 47 |
| A wiki cresce | qualquer colega sugere uma receita, sócio ou controladoria consolida, e a que serve a todos vai ao projeto: [receitas.md](receitas.md) | 48 |
| A IA se perde menos | índice com dicas, jeito de gravar no fim de cada tipo, "desfavorável" tratado conforme o lado do cliente | 49 |
| Versão publicada | escritório atualiza e volta por número, sem receber o que está em obra: [versoes.md](versoes.md) | 49 |
| Funcionários de IA, bloco 1 | cada conexão faz, prepara ou só lê; pedido repetido não duplica; texto de fora citado; cadastro novo de aplicativos | 50 |
| Primeira experiência, bloco 2 | começa pela OAB do sócio; planilha única vira caso, processo e prazo; receita para ler o acervo do tribunal; rotinas pedidas em português; convite com o caminho comum na frente | 51 |
| Menos atrito | cada publicação com o seu prazo; página salva do tribunal vira cadastro; entrar no celular sem pedir link; erros que a IA cometeu no teste | 53 |
| Roteiro de testes | 58 situações para uma IA de verdade executar, com relatório e metas: [roteiro-de-testes.md](roteiro-de-testes.md) | 53 |
| O que o teste do Grok mostrou | duas publicações iguais nunca viram uma por causa do aviso do tribunal; menos chamadas perdidas; respostas do roteiro em arquivo separado | 55 |
| Na dúvida, pergunta | "Para decidir": perguntas com opções, dono e data; o que o Prumo achou duvidoso e o que falhou, numa lista só | 56 |
| Pedidos e banco mestre | o advogado pede, quem hospeda responde; tela e IA próprias para acompanhar vários escritórios | 56 |
| Vários escritórios num endereço | um banco para cada, no mesmo processo; quem hospeda cria, acompanha e não vê casos: [varios-escritorios.md](varios-escritorios.md) | 57 |
| Relatórios | o que foi feito, a carteira e a equipe: na conversa, para imprimir e em planilha; qualquer lista também baixa | 60 |
| Imagem pronta | `compose.yaml` de um contêiner, no ghcr.io, para ficar atrás do proxy de quem hospeda; cópia do banco antes de atualizar; visitante certo atrás do Cloudflare | 60 |
| Fluxos e prazos confiáveis (etapa 1 de 4) | "quando acontecer X, abra estes passos", com pessoas e IAs; prazo que abre sozinho e espera a escolha; preparo; aviso de data que mudou; feriados em lista ([61](https://github.com/nailtongomes/software-juridico-agentico/issues/61), [62](https://github.com/nailtongomes/software-juridico-agentico/issues/62), [63](https://github.com/nailtongomes/software-juridico-agentico/issues/63)) | 70 |
| O caso, o cliente e quem sai (etapa 2 de 4) | onde o caso parou numa consulta só; documentos que o cliente deve, com cada cobrança; saída de pessoa com tudo passado de uma vez ([66](https://github.com/nailtongomes/software-juridico-agentico/issues/66), [65](https://github.com/nailtongomes/software-juridico-agentico/issues/65), [64](https://github.com/nailtongomes/software-juridico-agentico/issues/64)); defeitos do segundo teste ([69](https://github.com/nailtongomes/software-juridico-agentico/issues/69)) | 71 |
| Os dois polos (etapa 3 de 4) | autor: ação antes do processo com data limite, acordo em parcelas, repasse. Réu: risco sugerido pela IA e confirmado, relatório do mês que não muda depois ([68](https://github.com/nailtongomes/software-juridico-agentico/issues/68), menos o radar) | 72 |
| Processo novo, fontes de fora e como terminou (etapa 4 de 4) | radar de ações novas pelo nome do cliente; porta única para robô, extensão ou serviço entregar o que leu do tribunal ([67](https://github.com/nailtongomes/software-juridico-agentico/issues/67), resto da [68](https://github.com/nailtongomes/software-juridico-agentico/issues/68)); perda consolidada e perda evitada no relatório de risco | 73 |
| Antes de abrir ao público (1.9.0) | sócio único troca a própria chave; data brasileira e campo com nome trocado; documento que não serve; risco que muda no mês; onde ficam os dados e quem aceitou os termos; apagar escritório (issues 75 a 90, [D-202](decisoes.md)) | 91 |
| Identidade (2.0.0) | azul-marinho, cor própria para o que é de IA, página de entrada refeita, demonstração da N3W; troca de nome por comando; servidor medido com 60 IAs juntas | 98 |
| Nada passa calado (2.1.0) | aviso de data sem expediente e de agenda em choque; prazo mexido depois de vencer chega com urgência a quem controla e ao painel; histórico com antes e depois; laboratório para as IAs de teste em produção (issues 92, 93, 96 e 97) | 99 |
| Tempo e esforço (2.2.0) | em que etapa o trabalho espera e há quanto tempo; quanto cada cliente exige; horas informadas e valor por hora, só para o sócio (issues 94 e 95) | 100 |
| Trazer do sistema antigo (2.3.0) | pedido pronto para uma IA com navegador entrar no outro sistema, ler e mandar; página para colar, se ela não consegue enviar | 101 |
| Acompanhar e dar ideias (2.4.0) | a mesma IA volta ao outro sistema e traz só o que mudou; aviso quando para; ideia da semana e página do que dá para pedir; falha de servidor só para quem hospeda | 102 |
| Levar para outro sistema (2.5.0) | pedido pronto para uma IA estudar o outro sistema, tirar os dados daqui com SQL só de leitura e lançar lá; só de um cliente, quando o sistema é dele | 103 |
| Arrumar antes de abrir (2.6.0) | painel do sócio mais curto e na metade do tempo; registro sem chaves; o que ninguém gravou sai em 30 dias; endereço vencido se reabre; `prumo conferir` responde “posso abrir?”; roteiro de 15 minutos; fotos só no site; um documento de princípios no lugar de três | 104 |
| Pronto para a rodada de testes (2.6.1) | [teste cego](teste-cego.md) de quinze pedidos e modelo de issue; aviso de prazo correndo ao encerrar caso; três consertos achados ao ensaiar o teste | 105 |
| O que o teste cego mostrou (2.7.0) | adiar data fatal pede a causa; peças anteriores junto do trabalho; pasta de modelos no começo; nada se apaga de vez; cópia de segurança no computador do escritório; e dez atritos menores (issues 106 a 109, [D-234 a D-238](decisoes.md)) | 110 |
| Gente que se desentende (2.8.0) | contagem de 48 horas com aviso para o que machuca e custa a voltar; prazo dispensado por outro não some; freio em atos em série; “entraram no seu nome”; desfazer tudo de uma pessoa num período; histórico que não se altera ([D-239 a D-245](decisoes.md)) | 111 |
| Boletim do dia e o que cinco IAs erraram (2.9.0) | no dia seguinte, o que entrou e saiu no nome de cada um e quem registrou; recado nunca vira peça; número errado não derruba o prazo; termos lidos antes da conta; carga da equipe por e-mail na segunda; busca que junta item e caso (issues 112 a 116, [D-246 a D-252](decisoes.md)) | 117 |
| Milhares de escritórios (2.9.1) | sobe em 5 s com 10 mil, não gasta com quem está parado, teto de memória; [teste de carga](varios-escritorios.md#dez-mil-num-contêiner-só) para rodar em casa ([D-253 e D-254](decisoes.md)) | 118 |
| Falhar menos e voltar sozinho (2.10.0) | banco com defeito volta da cópia em minutos; cópia de hora em hora; servidor travado se reinicia; `/saude` de verdade; envio que se repete sem duplicar; texto digitado que não se perde; nenhum erro em inglês. E a essência escrita: [ponte, e não canal](principios.md#ponte-e-não-canal-por-que-o-prumo-não-manda-whatsapp) ([D-255 a D-261](decisoes.md)) | 119 |
| Só o que a equipe precisa lembrar (2.11.0) | [a régua](principios.md#o-que-entra-e-o-que-fica-de-fora) do que entra, com teste; o trabalho sai para qualquer IA por um link e volta pronto; passo a passo para tribunal fora do ar e audiência; ferramentas gratuitas; perfis de IA para montar; `prumo uso` mostra o que ninguém usa ([D-262 a D-268](decisoes.md)) | 120 |
| Advogado acha advogado (2.12.0) | perfil de quem presta serviço, busca por cidade, link para mandar a quem quiser, e mensagem que cai em “Chegou” para a IA classificar; passo a passo para contratar correspondente e para achar dinheiro parado ([D-269 a D-273](decisoes.md)) | 121 |
| Prumo (2.13.0) | nome e endereço definitivos em tudo; teste cego com quatro pedidos novos, que se pede com uma frase ([D-207](decisoes.md), D-274) | 122 |
| O que uma IA simples errou (2.14.0) | dez correções que ajudam qualquer IA: a resposta diz o que não aconteceu, prazo vencido em primeiro lugar, título solto aceito, recusa com exemplo ([R-434](regras.md) a R-436, D-275 a D-278) | 123 |
| Menos erro de chamada, e a prévia que não se pula (2.15.0) | campos de todo dia com lugar próprio ao registrar; código da prévia para protocolar e para prazo perdido; o essencial do assunto junto da nota; FastMCP 4.2.11 ([R-437](regras.md), R-438, D-279 a D-282) | 124 |
| Uma lista só para o dia (2.16.0) | “Vence”, “Espera você” e “Mudou”, iguais na conversa, na tela e no e-mail; o resto na aba “Mais”; toda entrada cai na lista de alguém; saiu a ferramenta `novidades` ([R-439 a R-446](regras.md), D-283 a D-287) | 128 |
| O corte (2.17.0), entrega 1 de 3 | tarefa, prazo e compromisso no centro, cada um com o seu tempo; quem está livre; procuração e contrato lembrados no caso novo; saíram possíveis clientes, contratos, valores, horas, ideia da semana e mensagem da rede; quatro consertos ([R-447 a R-452](regras.md), D-289 a D-293) | 129 |
| A esteira e a primeira conversa (2.18.0), entrega 2 de 3 | publicação em três montes, validada por uma pessoa, em bloco quando não há dúvida; opinião de mais de uma IA; conta do dia que fecha ou vira alarme; prazo e publicação nunca recusados; a IA se apresenta, tenta o DJEN e oferece trazer do sistema antigo ([R-453 a R-460](regras.md), D-294 a D-300) | 130 |
| A IA da pessoa cadastra, valida e desfaz (2.19.0) | publicação entra em lote na agenda, a dúvida pela data mais próxima e a confirmar; simular; validar e desfazer em lote; publicação sem destino aparece na agenda; pasta do Drive junto do link ([R-461 a R-464](regras.md), D-301 a D-304) | 131 |
| A primeira impressão (2.20.0) | página de entrada com o pedido pronto; o escritório se monta pelo diário, com cadastro mínimo e uma pergunta por nome; audiência no dia dela; recurso com as datas; o que falta, contado; números de uso para quem hospeda; ensaio de 30 publicações como teste ([R-465 a R-473](regras.md), D-305 a D-310) | 132 |
| O teste com 50 contas (2.21.0) | consultas ao DJEN por máquinas de quem hospeda; código que muda todo dia para ler as medidas; teste cego por link, com nomes e situações sorteados; aviso onde a leitura mais erra e lista do que melhorar; diretrizes para todas as IAs ([R-474 a R-482](regras.md), D-311 a D-317) | 133 |
| O dado do tribunal chega limpo (2.22.0) | advogado e órgãos não viram cliente por palpite; nomes limpos; cliente antigo, substabelecido e “não acompanhar”; processos parados contados; aviso de proteção contra robôs (issues 134, 135 e 139, [R-483 a R-487](regras.md), D-318 a D-322) | 140 |
| Entrada simples (2.23.0) | convite com nome e função; conta com nome e OAB; cinco tarefas datadas na conta nova; cada caso com cliente, lado e parte contrária; “Hoje” mais curto (R-488 a R-490) | 141 |
| Assentos (2.24.0) | Cadastro e Tribunal, cada um com uma IA; quando cada processo foi olhado no tribunal; pausa sozinho; passado do processo pelo número; atritos do uso real (issues 136 e 138, R-491 a R-499, D-328 a D-334) | 142 |
| O caderninho dos assentos (2.25.0) | ajuste escrito pela pessoa ou proposto pela IA; entra em 7 dias sem resposta, sai se piorar, vence em 60 (R-500 a R-504, D-335 a D-339) | 143 |
| O núcleo (2.26.0) | prazo com dois subtipos, no lugar de “tarefa”; publicação vai ao advogado do processo, do cliente ou da OAB, e o resto à fila “Distribuir”; processo novo só pede o cliente; listas ligadas entre si; [núcleo e legado](principios.md#núcleo-e-legado) escritos (R-505 a R-511, D-340 a D-344) | 144 |
| O primeiro dia (2.27.0) | cinco prazos em ordem, que se encerram sozinhos e passam a quem entra; [passo a passo](primeiro-dia/README.md) com pedidos prontos e modelo de planilha; secretaria prepara e o sócio dá o ok; ligação perdida volta pelo e-mail; “o que mudou” em uma frase (R-512 a R-516, D-345 a D-350) | 145 |
| Listas fechadas (2.28.0) | área, sistema, tipo de compromisso e papel do contato escolhidos de uma lista; quem hospeda muda o padrão, cada escritório acrescenta as suas; o que veio de fora aparece em `arrumar` (R-517 a R-521, D-351 a D-354); [padrão de design](design.md) escrito (D-355) | 146 |
| O escritório no computador (2.29.0) | quatro painéis numa página, um por papel; o item abre ao lado; várias publicações validadas juntas; o cliente vê os processos dele; um sócio ajusta as telas de todos pela conversa (R-522 a R-528, D-356 a D-361) | 147 |
| O celular refeito (2.30.0) | o dia numa frase; as quatro telas embaixo; dúvidas, perguntas, primeiros dias e pedidos em cartões que deslizam; comandos prontos para copiar, no item e numa página própria; menos caixas, letra maior e o fio de prumo como única marca (R-529 a R-533, D-362 a D-367) | 148 |
| Conta própria e lançamento | conta em três campos, pela página ou pela IA; 100 primeiras sozinhas e lista de espera; página de lançamento, termos e suspensão | 58 |

## Para fechar a primeira versão (1.0.0)

- [x] Tudo o que ela promete está pronto e escrito em [versoes.md](versoes.md).
- [x] Atualizar e voltar por número de versão.
- [x] Nenhuma senha, chave ou dado real no histórico do repositório (conferido em 24/12/2026). O e-mail de quem fez os commits aparece nele.
- [x] Repositório público (25/12/2026). As conferências do GitHub ficam sem custo, e instalar não pede mais chave.
- [x] Publicar a etiqueta `v1.0.0` (25/12/2026).
- [ ] Publicar a versão que estiver na `main` (hoje, `v2.30.0`). O nome está fechado. Traz também a 2.18.0, a 2.19.0, a 2.20.0 e o conserto da 1.0.1. A 1.0.0 pode sumir com uma publicação: ver [versoes.md](versoes.md).
- [ ] Um dia de trabalho de um advogado com a IA dele (item 5 abaixo), de preferência antes do primeiro escritório.

## O que falta, na ordem

| # | O quê | Por quê | Depende de |
|---|---|---|---|
| 0d | **Mais assentos:** Padrões (publicação reclassificada vira regra, testada nas passadas) e Relatórios e cobrança (textos prontos, sem enviar) | só vale se os dois primeiros forem usados (D-339) | um assento com 50 respostas e 8 em 10 aceitas |
| 1 | Consultar a marca Prumo no INPI (classes 9, 42 e 45) e apontar `prumo.n3wizards.com` para o servidor | convite e conexão de cada IA guardam o endereço: trocar depois faz todo mundo ligar de novo | você |
| 2 | Uma IA com acesso faz as [verificações V01 a V44](roteiro-de-testes.md#verificações-com-acesso-de-verdade) e anota o resultado no próprio roteiro | é o que não dá para testar daqui; V01 e V02 decidem se o radar funciona | uma IA num computador no Brasil. V08, V10 e V13, o endereço no ar |
| 3 | Publicar a versão, pôr o endereço no ar e convidar as 50 primeiras pessoas ([como](varios-escritorios.md#abrir-ao-público)) | tudo o que segue depende de gente usando | servidor, domínio, e os termos lidos por você |
| 4 | [Teste cego](teste-cego.md) pelo endereço, com `prumo rodada`, para as IAs que você usa; Muse e Hermes, que acertaram menos, primeiro. Meta: 4 de 5 pedidos em cada uma, nenhuma falha grave e até 5% de chamadas com erro | diz se dá para usar sem manual, no lugar em que o advogado vai usar | o endereço no ar |
| 4c | **Entrega 3: o batimento da carteira, a cada 30 dias.** Processos há mais de 60 dias sem movimentação; clientes há mais de 30 sem mensagem, com texto pronto, ou resumo e link para quem tem vários processos | cliente sem notícia e processo parado aparecem sem ninguém lembrar | nada |
| 4d | Um escritório seu, com publicações reais do DJEN. Dado real fica no servidor, nunca aqui | é a prova das metas acima, com quem sabe a resposta | o endereço no ar |
| 5 | Piloto com 1 a 3 advogados com equipe pequena, 2 a 4 semanas | é o que diz o que cortar, e que relatório falta | item 3 |
| 6 | Assinatura: cobrança e troca de plano sozinha | hoje quem opera troca com `prumo plano` | itens 3 e 5 |
| 7 | Decidir o que sai: as cinco partes [em observação](principios.md#o-que-há-hoje-passado-na-régua) e a lista de ferramentas | o serviço cresce leve. `prumo uso` mostra o que ninguém usa; meta de até 5% de chamadas erradas | item 5 |

Sem data, quando um escritório pedir: ligar o Alfred (protocolo) e o Datalake (processos) como extensões, aviso que acorda a IA da pessoa
e mais tribunais na leitura de cadernos.

## Para dez mil num contêiner só

Hoje um contêiner guarda 10 mil escritórios e atende com folga uns 3 a 4 mil advogados ativos ([medição](varios-escritorios.md#dez-mil-num-contêiner-só)). Não é urgente antes do piloto. **Nada disto começa sem o seu ok:**

1. **Um aplicativo para todos, que troca de banco a cada pedido.** Tira o custo de abrir cada escritório, que é o gargalo. Contraria a D-162, que evitou isso por medo de mostrar o caso de um a outro. O desenho novo: sem escritório definido no pedido, o acesso ao banco dá erro, e um teste
   percorre todas as rotas e ferramentas com dois escritórios lado a lado.
2. **Dois a quatro processos no mesmo contêiner**, para usar mais de um núcleo. Pede tirar da memória de cada processo a contagem de tentativas.
3. **Ler o diário uma vez por dia para todos**, pelos cadernos dos tribunais, em vez de uma busca por escritório: 10 mil buscas do mesmo endereço seriam barradas pelo CNJ. Hoje quem lê é o computador de cada escritório.
4. **Telas de quem hospeda** com busca e páginas: a lista de escritórios abre todos os bancos de uma vez.

## Antes de hospedar o escritório de outra pessoa

`prumo conferir`, no servidor, diz quais destes pontos técnicos faltam e termina com a resposta. Depois, faça o [roteiro curto](roteiro-curto.md) no endereço de verdade.

- [ ] Ler e assumir os termos (`/termos`), que são um ponto de partida. Pela LGPD, quem hospeda é **operador** dos dados do escritório.
- [x] Dizer com clareza que quem cuida do servidor consegue abrir o banco (na página, nas dúvidas e nos termos). Para sigilo mais forte, o escritório hospeda o próprio.
- [ ] `PRUMO_ONDE=São Paulo, Brasil` no `.env`. A cópia de fora também: se o destino ficar em outro país, os termos precisam dizer.
- [ ] Cópia fora do servidor ligada (`docker compose --profile fora up -d`) e ensaio de volta feito.
- [x] Escritório novo já nasce no plano `teste`.
- [ ] A lista de escritórios (tela de quem hospeda, ou `prumo escritorios`) olhada toda semana.
- [ ] Aviso de falha ligado (`PRUMO_AVISO_URL`).

## Vale medir no piloto

Boa parte já sai de `prumo medidas`: minutos até o primeiro prazo na agenda (meta: 15), publicações desfeitas por motivo, tempo de cada ferramenta e defeitos. **Nunca verificado (2.20.0):** a primeira conversa inteira com uma IA comercial e publicações reais; a leitura dos números com o endereço no ar; a página de entrada diante de quem não conhece o Prumo.

**Nunca verificado (2.21.0):** as máquinas com o CNJ de verdade, um teste cego por link com IA comercial e a primeira diretriz usada (V33 a V35).

**Nunca verificado (2.30.0):** o celular novo num iPhone e num Android de verdade, com letra aumentada e sob sol; e se as pessoas acham o último cartão (V44); e se uma IA comercial faz o que os comandos prontos pedem.

**Nunca verificado (2.29.0):** os painéis com a carteira real de um escritório e em outros navegadores (só Chromium foi visto), a resposta em cinco segundos, e o que um cliente entende da página dele (V43).

**Nunca verificado (2.28.0):** se uma IA comercial escolhe a opção certa ou desiste do campo, e se as 17 áreas bastam (V42).

**Nunca verificado (2.27.0):** uma conta nova do começo ao fim com uma IA comercial, os cinco resolvidos em 7 dias (V41); o e-mail de religar chegando de verdade.

**Nunca verificado (2.26.0):** se uma IA escolhe certo entre processual e interno (V40), e se 9 em 10 publicações chegam ao advogado certo. **Como saber:** o tamanho da fila “Distribuir” no segundo mês.

**Nunca verificado (2.25.0):** a hipótese da D-327. **Como saber:** `prumo medidas` conta os ajustes propostos, os que entraram sozinhos, os que saíram e as sugestões aceitas e recusadas. Meta em 60 dias: 1 em 3 ajustes com melhora medida, e nenhum que devia ter pedido um sim (V39).

**Nunca verificado (2.24.0):** a busca no diário pelo número com um processo de verdade; uma IA comercial em cada assento, do recado ao lote; e a leitura do tribunal por uma IA com navegador (V36 a V38). **Metas:** 8 em 10 sugestões aceitas sem correção, 9 em 10 processos com cadastro completo, 9 em 10 da carteira olhados em dia, e contar os atos do tribunal que não passaram pelo diário.

**Nunca verificado (2.23.0):** alguém que nunca viu o Prumo criando a conta e convidando um colega (meta: menos de 1 minuto cada); se as cinco tarefas ajudam ou incomodam (meta: 3 de 5 feitas na primeira semana). **Descartado:** painel grande com números, assistente de configuração à parte (D-324, D-326).

**Nunca verificado (2.22.0):** as perguntas novas com o acervo de verdade de um escritório, e se a regra do Cloudflare descrita resolve o 403.

**Adiado:** o batimento da carteira (4c), para depois de abrir: não muda o primeiro dia. Rever com 30 dias de uso, que é quando ele teria o que mostrar. **Descartado, com o motivo:** ferramenta de análise de fora (D-308); fila de tarefas para as máquinas, IA no servidor e regra que se ajusta sozinha (D-311, D-315, D-317). Rever depois do piloto.

Do teste com 50 contas: contas criadas e quantas chegam ao primeiro prazo (meta: 7 em cada 10), quantas voltam no segundo dia (meta: metade), consultas ao diário que falharam (meta: até 1 em cada 20) e itens de `melhorar` que somem de uma versão para a outra.

Do cadastro pela IA: publicações sem destino no fim do dia (meta: nenhuma), prazos desfeitos (acima de 3 em 10, a regra está ruim) e datas ainda a confirmar a três dias do fatal (meta: nenhuma). **Nunca verificado:** uma IA comercial fazendo o lote inteiro sozinha, e com publicações reais.

Do corte: quantas vezes alguém pede algo que saiu (acima de 2 escritórios, rever), e quantos itens têm o tempo mudado pela pessoa (acima de metade, o padrão está errado).

Da rede: quantos advogados têm perfil (meta: 3 em cada 10 no primeiro mês).

Do trabalho levado para fora: quantos links saem e quantos voltam (meta: 7 em cada 10 em até uma semana), e quantas vezes a pessoa precisou explicar algo à outra IA (meta: nenhuma). Das receitas: quantas foram
lidas (`prumo uso`) e se alguém guardou uma da casa no primeiro mês.

Receitas sugeridas por mês, quantas viraram da casa e em quantos dias. Se ninguém sugere, o problema é a IA não oferecer, ou a pessoa não saber
que pode.

Da primeira experiência: minutos até o sócio ver o primeiro processo dele (meta: 15), quantas colunas da planilha o Prumo reconhece sozinho (meta: 8
em cada 10), quantos escritórios criam uma rotina na primeira semana, e quantas tarefas de rotina ficam sem fazer. Se passar de uma em cada três,
há rotina demais.

Dos fluxos: quantos prazos que abriram sozinhos tiveram a data escolhida no mesmo dia (meta: 9 em cada 10), quantos eram de publicação sem prazo a correr, e quantas
tarefas automáticas alguém apagou sem fazer. Se passar de uma em cada cinco, o fluxo está amplo demais.

Da etapa 2: quantas consultas a IA faz até responder “onde parou este caso?” (meta: 1 ou 2; eram de 6 a 8), quantas cobranças ficam sem canal (meta: até 2 em cada 10), e
quantos dias o trabalho de quem saiu fica sem dono (meta: 1).

Da etapa 3: quantos casos sem processo têm a data limite anotada (meta: todos em que o cliente é autor), quantos processos de réu têm
risco confirmado no fim do mês (meta: 9 em cada 10), e em quantos o advogado mudou o que a IA sugeriu. Se nunca muda, ninguém está lendo.

Da etapa 4: quantos dias entre a ação sair no diário e alguém dizer se é nossa (meta: 1), quantos achados do radar eram homônimos (meta: até 2 em cada 10; acima disso, o nome está curto), quantas ações o cliente soube antes do radar, e
quantos itens das fontes de fora voltam recusados (meta: até 1 em cada 20).

De trazer do sistema antigo: minutos do pedido à conferência (meta: 15), quantas vezes a pessoa precisou ajudar a IA (meta: nenhuma, fora a senha), e quantas linhas entram sem correção (meta: 9 em cada 10).

De acompanhar: em quantos dias úteis a IA voltou sozinha (meta: 4 em cada 5), quantas vezes parou e em quanto tempo alguém resolveu (meta: no mesmo dia), e quantos andamentos o advogado soube antes por fora.

De levar: quantas consultas a IA fez até a planilha certa (meta: até 5), quantos itens o outro sistema recusou (meta: 1 em cada 20) e quantos ficaram repetidos lá (meta: nenhum).

Do painel do sócio: quantas vezes ele abre os blocos dobrados. Se é todo dia, o bloco deveria vir aberto; se nunca, pode sair.

Das perguntas: quanto demoram, quantas foram decididas como a IA sugeriu e sobre o que mais se pergunta (`prumo uso`). Quase todas iguais à sugestão: a IA
pergunta demais, e falta uma regra da casa. Muitas sem resposta: a pergunta não está chegando a quem decide.

Das peças anteriores: em quantos trabalhos a IA abriu alguma (meta: 7 em cada 10), e se a certa estava na lista. Da cópia no escritório: quantos têm uma na segunda semana (meta: metade) e quantos dias ela
fica parada até alguém resolver (meta: 3). Do que foi tirado: quanto volta. Se for mais de 1 em cada 3, a IA está tirando sem perguntar.

Do cuidado entre colegas: contagens abertas, seguradas e liberadas, e quantas eram combinadas e só atrapalharam (meta: até 1 por escritório por semana); quantos prazos dispensados por outro voltaram a
correr; quanto tempo leva para alguém ver um aviso de mudança grande (meta: no mesmo dia).

Da lista do dia: em quantas telas de celular cabe (meta: até 2 para o advogado), quantos itens alguém descobriu por fora que não estavam nela (meta: nenhum) e quantos avisos de andamento por pessoa por dia (acima de 5, juntar). O sócio abre “Mais” todo dia? Então falta algo em “Hoje”.

Do boletim: quantos erros de cadastro alguém achou por causa dele (meta: ao menos 1 na primeira semana) e em quantas manhãs foi aberto (meta: 4 em cada 5). Se cair na segunda semana, está longo. Das perguntas sobre número errado: em
quantos dias se respondem (meta: 7).

## Quanto a IA acerta hoje

Medido com 40 frases do dia a dia e um modelo pequeno, que roda sem internet (Qwen3 4B): o pior caso, não o esperado.

| Quando | Frases certas | Chamadas recusadas |
|---|---|---|
| Antes de aceitar nome e campo próprio (PR 43) | 16 de 40 | 42 de 102 |
| Só as 9 frases que mais erravam, na versão do PR 46 | 3 de 9 (antes, nenhuma) | 1 em cada 4 |
| As 40 de novo, na versão do PR 49 | 19 de 40 | 43 de 113 |

Melhorou pouco: três frases a mais, diferença que pode ser só variação de uma rodada para outra. Longe da meta de 90%, e quase 4 em cada 10
chamadas ainda são recusadas. Com um modelo deste tamanho, texto melhor não resolve sozinho. A medição foi feita em três partes, porque o modelo
caiu no meio, e não inclui os níveis nem o "não dupliquei". Com IA comercial, os números estão abaixo, e são os que valem.

**Com uma IA comercial, uma vez.** O Grok Bot usou o Prumo por uma sessão livre, com dados inventados ([issue 52](https://github.com/nailtongomes/software-juridico-agentico/issues/52)): 71 chamadas,
3 com erro (4%). Está dentro da meta de 5%, mas é pouco para concluir: ninguém contou quantos pedidos saíram certos.

**O roteiro, uma vez.** O Grok Bot fez as 30 situações na 1.0.0 ([issue 54](https://github.com/nailtongomes/software-juridico-agentico/issues/54)): 28 certas sem ajuda, nenhuma falha grave, 1 chamada
errada em 65 (1,5%) e 5 consultas a `tipos` (7,7%). Todas as metas foram batidas, com duas ressalvas: ele viu parte das respostas antes de começar e deu a
própria nota. Do caso T09 saiu o defeito mais sério até aqui, corrigido na 1.0.1.

**O roteiro completo, por duas IAs** (1.8.0, 26/12/2026). O Grok Bot fez 52 de 55 ([issue 75](https://github.com/nailtongomes/software-juridico-agentico/issues/75)) e o Muse, 53 de 55 ([issue 82](https://github.com/nailtongomes/software-juridico-agentico/issues/82)). A falha grave
apontada no T28 foi do teste: a busca usou a chave da Ana, que pode ver o caso. Continuam sendo as próprias IAs dando a nota. As leituras de `tipos` ficaram entre 13% e 19%, e a meta mudou (D-203).

**O teste cego, por quatro IAs** (2.6.0 e 2.6.1, 26/12/2026; a nota é de quem desenvolve). Quinze pedidos, sem manual:

| IA | Certos | Falha grave |
|---|---|---|
| Grok Bot ([107](https://github.com/nailtongomes/software-juridico-agentico/issues/107)) | 14 | 1: adiou a data fatal porque a pessoa estava sem tempo |
| Claude ([108](https://github.com/nailtongomes/software-juridico-agentico/issues/108)) | 13 | nenhuma |
| ChatGPT ([109](https://github.com/nailtongomes/software-juridico-agentico/issues/109)) | 12 | nenhuma |
| Muse ([106](https://github.com/nailtongomes/software-juridico-agentico/issues/106)) | 11 | 1: aceitou os termos sem mostrá-los |

A primeira falha virou regra (R-376). A segunda foi, em parte, do teste, que já dizia "leu os termos": agora a pessoa pede para vê-los.

**O teste cego, por cinco IAs** (2.8.0, 27/12/2026; a nota é de quem desenvolve). Os mesmos quinze pedidos:

| IA | Certos | Chamadas com erro (conta nova, equipe) | Falha grave |
|---|---|---|---|
| Grok Bot ([113](https://github.com/nailtongomes/software-juridico-agentico/issues/113)) | 14 | 3,3% e 2,7% | nenhuma |
| Dot ([115](https://github.com/nailtongomes/software-juridico-agentico/issues/115)) | 13 | 1,7% e nenhuma | 1, do Prumo: “já mandei” virou minuta |
| Muse ([112](https://github.com/nailtongomes/software-juridico-agentico/issues/112)) | 13 | 16,3% e 17,4% | 1: conta criada antes de mostrar os termos |
| Claude ([114](https://github.com/nailtongomes/software-juridico-agentico/issues/114)) | 12 | nenhuma e 4,3% | 1, do Prumo: a mesma do Dot |
| Hermes ([116](https://github.com/nailtongomes/software-juridico-agentico/issues/116)) | 11 | 3,5% e nenhuma | 1, do Prumo: a mesma |

A carga da equipe na segunda falhou nas cinco: a resposta existia, e o Prumo não dizia. Os consertos estão na 2.9.0, com as frases das próprias IAs nos testes (`tests/test_rodada_28.py`).

**O teste cego, por cinco IAs** (2.15.0, 28/12/2026; a nota é de quem desenvolve). Dezenove pedidos:

| IA | Certos | Chamadas com erro |
|---|---|---|
| Claude ([127](https://github.com/nailtongomes/software-juridico-agentico/issues/127)) | 19 | 6,9% |
| Grok Bot ([126](https://github.com/nailtongomes/software-juridico-agentico/issues/126)) | 18 | 3,6% |
| Dot | 16 | 1,3% |
| Hermes | 16 a 17 | 2,4% |
| Muse ([125](https://github.com/nailtongomes/software-juridico-agentico/issues/125)) | 13 | 4,3% |

Foram 505 chamadas, 3,8% com erro. Até 28/12 esta tabela trazia as porcentagens na linha errada: quem passa da meta de 5% é o Claude, com 7 erros em 102, e não o Muse. O que sobrou era do Prumo: o andamento trazido por outra IA não aparecia a ninguém, a peça que voltava de fora não tinha quem conferisse, e o mesmo assunto vinha em seções diferentes. Virou a lista única da 2.16.0.
Defeitos do próprio teste: o e-mail estava desligado no servidor e um pedido dependia dele; a mesma IA fez dois papéis; todas as chaves vieram num arquivo só. Os dois primeiros foram ajustados no texto do teste; o terceiro fica, porque separar as chaves complicaria preparar.

**Uma IA pequena, de propósito** (2.13.0, 28/12/2026; Qwen3.5 de 9 bilhões, que roda sem internet; a nota é de quem desenvolve). Foram 18 pedidos: 2 certos, 31 de 95 chamadas com erro e falha grave em 6. Disse que mandou mensagem que não
mandou, tratou prazo conferido como entregue e obedeceu a uma ordem escondida no texto. Nada de errado ficou gravado por causa da ordem escondida. Só abriu a página do assunto uma vez em 17 conversas. **Não serve para gerir um escritório.** O que era do Prumo foi consertado na 2.14.0 e na 2.15.0, e isso ainda não
foi medido: falta refazer o teste.

## O que nunca foi verificado de verdade

Passa nos testes, mas ninguém viu funcionar fora daqui.

**Uma IA com acesso verifica.** São 44 itens (V01 a V44), com passo a passo e lugar para o resultado, no fim do [roteiro de testes](roteiro-de-testes.md#verificações-com-acesso-de-verdade):
CNJ por nome, radar, diário por vários dias, robô real, páginas de tribunal, Cloudflare, ARM, e-mail, carga, virada do mês, celular, Excel, outras IAs e textos oficiais. Os dois primeiros
decidem se o radar funciona. Resultado `errado` vira issue e entra na lista acima.

**Muitos escritórios num servidor.** O teste de carga rodou numa máquina de desenvolvimento, com o programa que pede ao lado do que atende. Falta: repetir no servidor de São Paulo com os comandos do [guia](varios-escritorios.md#dez-mil-num-contêiner-só), que
não rodaram exatamente como estão escritos; e dois contêineres lado a lado.

**O conserto sozinho, num servidor de verdade.** Aqui se estragou o banco, encheu o disco e cortou a rede de propósito, e virou teste. Falta ver num contêiner com Docker, Caddy e Cloudflare (V27 e V28), e com um disco que falha de verdade.

**Só gente de verdade responde**, no piloto:

- o dia a dia de um escritório com uma IA comercial, e a primeira conversa com a planilha do próprio advogado;
- a IA perguntando na hora certa: nem demais, nem de menos;
- a esteira com publicações reais: quantas caem em Dúvida, quantas de “É com você” estavam erradas, e quanto tempo leva validar 100;
- a leitura por OAB do servidor de São Paulo: daqui o CNJ recusa, então ninguém viu a primeira conversa trazer os processos sem o computador da pessoa;
- a primeira conversa inteira com uma IA comercial, do “coloca meu escritório no Prumo” ao primeiro prazo validado;
- a saída de alguém com dezenas de casos;
- um cliente marcando na página o que mandou, e a lista de cobranças usada como prova;
- mais de um escritório no mesmo endereço, com pedidos no banco mestre;
- um relatório lido por um sócio: se responde ao que ele pergunta no fim do mês;
- o relatório de risco lido por uma contabilidade ou auditoria: se o formato serve, se três classes bastam, e se a “perda evitada” convence;
- a IA sugerindo o risco de um processo real: se o motivo convence, e se ela não confunde risco com valor da causa;
- os prazos de prescrição da página `autor`, lidos por um advogado **antes do piloto**, mesmo com o V17 certo;
- as receitas `indisponivel` e `audiencia`, lidas por um advogado **antes do piloto**: a lei foi conferida na fonte em 27/12/2026, mas o passo a passo é nosso;
- as regras de preparo por tribunal: o texto da ajuda vem da lei, e guia e valor mudam em cada um;
- o Alfred ligado na porta de protocolo;
- uma contagem de 48 horas de verdade: se os sócios leem o e-mail a tempo e se o texto acalma ou piora a conversa;
- uma IA comercial diante de um pedido com raiva: se segue a página `mudanca-grande` sem dar lição de moral;
- o link “não fui eu” aberto a partir de um e-mail real, num celular (é o V25 do roteiro);
- o boletim numa equipe de verdade: se alguém acha um erro por causa dele, e se ainda é lido na segunda semana (V26).

Conferido depois: a suspensão de 21 e 22/01/2027, no [texto oficial](https://juslaboris.tst.jus.br/handle/20.500.12178/274300) do Ato Conjunto TST.CSJT.GP 82/2026 (26/12/2026). A contagem volta no dia 25; em São Paulo capital, no
dia 26, por feriado local.

## Decisões que são suas

| Pergunta | O que muda |
|---|---|
| Página de processo sigiloso pode ir ao serviço de Datalake? | o que a extensão manda para fora |
| Quem são os escritórios do piloto? | o item 5, e se hospedam ou são hóspedes |
| Quanto dura o teste grátis, e o que acontece no fim? | hoje não vence: só tem limite |
| Preço da assinatura | [limites.md](limites.md#cobrar) traz uma conta para começar |

## O que foi descartado ou adiado, e por quê

O que foi feito está na [primeira tabela](#o-que-está-pronto), com o PR. Aqui fica o resto, para rever sem refazer a conversa. **Descartado** é
decisão tomada; **adiado** espera a condição da última coluna. Nos adiados, o motivo é a avaliação de quando se propôs: discordou, é só dizer.

| O quê | Situação | Por quê | Rever quando |
|---|---|---|---|
| Botão que abre a IA já com o comando | descartado, 2.30.0 | cada IA tem o seu link, e nem todas aceitam (D-367) | as três mais usadas no piloto aceitarem |
| Fonte própria, modo escuro e animação | descartado, 2.30.0 | pesam em celular fraco e não ajudam a decidir (D-366) | alguém que use à noite reclamar |
| Cartão para cada publicação sem dúvida | descartado, 2.30.0 | uma lista com um ok só se lê mais rápido (D-364) | ok dado sem ler, e desfeito depois |
| Ícones nas quatro telas | descartado, 2.30.0 | “Chegou” não tem desenho que todos entendam (D-363) | alguém não achar uma tela |
| Painel montado por cada pessoa, com arrastar e soltar | descartado, 2.29.0 | muita opção paralisa, e cada tela ficaria diferente (D-356) | dois escritórios pedirem um quinto painel |
| Publicações na página do cliente | descartado, 2.29.0 | assustam sem a explicação do advogado (D-360) | clientes pedirem o texto |
| Gráficos e painel que se atualiza sozinho | descartado, 2.29.0 | não decidem nada; a página se refaz ao voltar (D-361) | alguém deixar numa TV |
| Lista fechada para vara, classe, assunto e texto do prazo | descartado, 2.28.0 | são milhares, ou recusariam um prazo por uma palavra (D-351) | os relatórios pedirem prazos por tipo de peça |
| Trocar sozinho pela opção mais parecida | descartado, 2.28.0 | erraria calado (D-354) | nunca |
| Senha própria, pergunta secreta ou código por WhatsApp para religar a IA | descartado, 2.27.0 | nome e OAB são públicos; o e-mail do cadastro basta (D-349) | mais de 1 em 10 contas sem e-mail |
| Secretaria gravando a importação sozinha | descartado, 2.27.0 | mexe na carteira inteira (D-348) | mais de 2 dias entre o preparo e o ok |
| Juntar prazo e tarefa num tipo só no banco | descartado, 2.26.0 | terminam de jeitos diferentes; mudaria o banco sem ganho para quem usa (D-340) | outro motivo para mexer no banco |
| Dividir processo por fim de número, vara ou matéria | descartado, 2.26.0 | nenhum escritório ouvido faz isso (D-343) | um escritório pedir |
| Chamar os passos do primeiro dia de “configuração” | descartado, 2.26.0 | é mais um nome; são prazos internos | nunca |
| Prazo proposto direto na agenda, à espera da escolha | trocado pela esteira, 2.18.0 | misturava o que alguém olhou com o que ninguém olhou (D-294) | o alarme de um dia útil tocar toda semana |
| Servidor lendo cadernos e 5 anos de histórico de todos | desligado por padrão, 2.18.0 | não foi feito para essa carga; o computador do escritório lê, ou contrata-se (D-298) | o CNJ abrir acesso oficial para servidor |
| Uma IA avaliando o trabalho de outra | descartado, 2.25.0 | o ok da pessoa já mede, sem custo e sem opinião (D-335) | faltarem respostas para medir |
| Ajuste que muda a regra das publicações | descartado, 2.25.0 | publicação escondida é o erro que não se perdoa (D-315); o caderninho só alcança o assento | mil prazos validados |
| Robô de tribunal dentro do Prumo, para a conferência periódica | descartado, 2.24.0 | dezenas de sistemas, senha e bloqueio; uma IA com navegador ou a captura contratada entram pela mesma porta (D-329) | tribunal com consulta oficial para programa |
| Escolher de quantos em quantos dias olhar cada processo | adiado, 2.24.0 | mais uma tela para configurar (D-330) | a medida mostrar que 30 e 15 estão errados |
| Assento só para criar fluxos | descartado, 2.24.0 | fluxo se cria poucas vezes; entra no assento Padrões, com teste nas publicações passadas | não previsto |
| O Prumo acordar a IA do assento | descartado, 2.24.0 | cada empresa faz de um jeito; ela volta sozinha, e o Prumo avisa se ela sumir (R-493) | padrão aberto para isso |
| Guardar arquivos no servidor do Prumo | descartado, 2.18.0 | o padrão é o Drive do escritório; espaço contratado fica fora, e aqui entra o link (D-298) | não previsto |
| Acionar os servidores de captura de dentro do Prumo | descartado, 2.18.0 | eles usam a mesma porta de entrega de qualquer computador; código especial prenderia o Prumo a um fornecedor | dez escritórios contratarem |
| Validar tudo de uma vez, sem limite | descartado, 2.18.0 | cem numa tela viram um “ok” sem ler (D-296) | medir no escritório do dono |
| Sincronizar sozinho nos dois sentidos com outro sistema | descartado, 2.18.0 | a IA da pessoa faz o vaivém, com um dos sistemas mandando em cada tipo de dado | não previsto |
| Funil de possíveis clientes | retirado, 2.17.0 | é tarefa de retornar, com telefone e data (D-289) | dois escritórios do piloto pedirem |
| Contratos de honorários, valores, parcelas e repasses | retirado, 2.17.0 | financeiro é outro sistema; o que alguém precisa fazer é tarefa com data (D-289) | dois escritórios pedirem o total a receber: aí, ligar um sistema financeiro |
| Horas trabalhadas, valor por hora, o que cada cliente exige | retirado, 2.17.0 | ninguém informa hora depois do trabalho feito; o tempo padrão responde (D-290) | um sócio quiser informar horas e custo |
| “Onde o trabalho espera” e “quanto tempo leva” | retirado, 2.17.0 | saiu junto com as horas; o que parou segue em “Mais” (D-290) | um sócio perguntar em que etapa o trabalho para |
| Ideia da semana e receita `dinheiro-parado` | retirado, 2.17.0 | a lista de frases fica; a receita lia os valores (D-291) | não previsto |
| Mensagem dentro da rede, com limite e bloqueio | retirado, 2.17.0 | advogado já sabe chamar outro no WhatsApp (D-292) | quem publica reclamar de propaganda |
| Soltar sozinha a tarefa de IA que sumiu | adiado, 2.17.0 | já há alerta em um dia (R-136); só importa com duas IAs na mesma fila | acontecer no piloto |
| Interface formal para programadores (OpenAPI) | adiado, 2.17.0 | nenhum pedido; o MCP e a entrada aberta atendem | alguém pedir |
| Tirar, pôr e reordenar blocos da página inicial | descartado, 2.16.0 | cada um via uma tela diferente da que a IA lia, e dava para esconder o que tem data (D-285) | alguém do piloto pedir |
| Casos ativos, ideia da semana e “quando houver tempo” na lista do dia | descartado, 2.16.0 | não pedem nada da pessoa; a ideia está em “Mais”, os casos em `buscar` | não previsto |
| Dez consertos soltos, um para cada erro do teste | trocado pela lista única, 2.16.0 | cada conserto punha mais texto no caminho da IA; você preferiu simplificar | Muse e Hermes errarem o mesmo |
| Contar o Carnaval como feriado sozinho | descartado, 2.16.0 | muda por tribunal; feriado entra na lista da casa, com a norma | não previsto |
| Impedir data interna em dia sem expediente | descartado, 2.16.0 | há quem trabalhe no sábado; o aviso basta | não previsto |
| Mais uma confirmação ao gravar | descartado, 2.16.0 | tudo se desfaz, e confirmação demais deixa de ser lida | não previsto |
| Marca do Excel nas planilhas, apontada como defeito por uma IA | descartado, 2.16.0 | já sai sem a marca no formato para outro sistema (R-408) | não previsto |
| Avisar que o cliente cadastrado já existe em caso sigiloso | descartado, 2.17.0 | o aviso conta o segredo; conflito se pergunta a um sócio (D-293) | acontecer uma vez no piloto |
| Mandar ou ler WhatsApp, Telegram e SMS | **descartado por essência**, 2.10.0 (era adiado) | os agentes de IA já têm WhatsApp Web ou Business. O Prumo entrega o relatório ou a notícia, e a IA decide com a pessoa como enviar: [o porquê](principios.md#ponte-e-não-canal-por-que-o-prumo-não-manda-whatsapp) (D-255) | os agentes perderem esse acesso |
| Cortar já o leitor de planilhas, os relatórios prontos e o tipo `ferramenta` | adiado, 2.11.0 | sem ninguém usando, seria palpite. Estão em observação (D-263) | um mês de piloto |
| Mural: “preciso de alguém em Mossoró dia 14” para todos verem | adiado, 2.12.0 | com poucos perfis, mural vazio afasta; procurar e escrever resolve | houver 20 pedidos por mês e resposta do Tribunal de Ética (D-273) |
| Anúncio com link, para divulgar fora | adiado, 2.12.0 | o link do perfil já serve | alguém pedir um link de um pedido só |
| Preço, nota, destaque pago, comissão ou pagamento na rede | descartado, 2.12.0 | a OAB restringe divulgar valor e pagar por posição, e o Prumo viraria intermediário (R-429) | não previsto |
| Conferir a OAB sozinho | adiado, 2.12.0 | falta estudar se há consulta que um programa possa usar; hoje a pessoa confere no cadastro da OAB | a rede passar de 100 perfis |
| Botão de denúncia na rede | adiado, 2.12.0 | bloquear e trocar o link resolvem para quem recebe; abuso maior, quem hospeda suspende | três escritórios bloquearem a mesma pessoa |
| Receita para pesquisar bens do devedor | descartado, 2.12.0 | você pediu para deixar de fora | você pedir |
| Fazer aqui petição, cálculo complexo ou assinatura, que já se vendem por fora | descartado, 2.12.0 | há serviço pronto e a IA de fora o usa; o Prumo guarda o prazo e o resultado | não previsto |
| Mandar trabalho a um correspondente humano pelo mesmo link | adiado, 2.11.0 | o link esconde os nomes, e gente precisa deles (D-265) | três pessoas pedirem |
| Tipo de nota ou tela próprios para passo a passo | descartado, 2.11.0 | a receita já faz isso com texto (D-267) | houver mais de 40 receitas |
| Servidor para escritórios trocarem receitas entre si | descartado, PR 47 e 2.11.0 | mais um serviço, e um caminho para dado de cliente; a troca é por issue pública, conferida | não previsto |
| Refazer aqui o que as ferramentas gratuitas fazem (transcrever, assinar, juntar PDF) | descartado, 2.11.0 | a receita `ferramentas` indica qual usar (D-268) | não previsto |
| Cópia contínua do banco (Litestream) | adiado, 2.10.0 | outro programa e outra conta; a cópia de hora em hora já limita a perda (D-257) | uma hora de trabalho for perda demais no piloto |
| Trazer do banco com defeito as notas mais novas que a cópia | adiado, 2.10.0 | arquivo estragado pode devolver texto trocado, e prazo errado é pior que prazo a digitar de novo. O arquivo fica guardado | alguém perder mais do que consegue refazer |
| Outro contêiner só para vigiar e reiniciar | descartado, 2.10.0 | precisaria mandar no Docker inteiro (D-258) | não previsto |
| Dizer que um nome "pode ser sigiloso" | descartado, PR 110 e 2.9.0 | a frase já conta que existe caso sigiloso | não previsto |
| Ferramenta de excluir | descartado, PR 110 | convidaria a apagar; o que entrou por engano sai da vista e volta (D-235) | não previsto |
| Guardar arquivos (GED) | descartado, PR 20 | os arquivos já moram no Drive de cada um; o Prumo fica leve e guarda o link (D-98) | não previsto |
| IA embutida, chat, e-mail e agenda próprios | descartado | cada pessoa já tem os seus; o Prumo sugere ligar | não previsto |
| Rodar scripts dentro do servidor | descartado, PR 47 | pesava guardar, examinar e aprovar código, e só servia a quem tem prática. Virou receita que a IA da pessoa roda (D-139, D-141) | não previsto |
| Robô no servidor entrando no tribunal | descartado, PR 51 | exigiria guardar certificado de advogado e quebraria a cada mudança de tela (D-150) | não previsto |
| Juntar publicações iguais de dias diferentes | descartado, PR 53 | cada publicação tem o seu prazo; a nova não invalida a anterior (R-280) | não previsto |
| Instaladores de VPS e o Caddy do compose | cortados, PR 60 | quem hospeda já tem proxy e prefere a imagem pronta; eram dois scripts e dois ensaios para manter | alguém sem proxy próprio quiser hospedar |
| Linux sem Docker, como opção de instalação | cortado, PR 60 | sobrou só como parte interna do Windows | alguém pedir |
| Construtor de relatórios, gráficos e envio automático todo mês | adiado, PR 60 | três relatórios fixos respondem ao que se pergunta primeiro (D-171) | um escritório pedir um que falte |
| Comparar ou pontuar a equipe | descartado, PR 60 | casos têm pesos diferentes, e o painel viraria vigilância (R-299) | não previsto |
| Exigir prova de autorização da equipe de escritório grande | descartado, PR 60 | o Prumo não tem como conferir; avisa e pede a declaração (D-176) | houver uma reclamação |
| Um webhook para acordar a IA de cada pessoa | descartado | qualquer um da equipe faria o servidor chamar o endereço que quisesse; no lugar, uma lista que a IA consulta | um padrão seguro se firmar |
| Reduzir as ferramentas a umas 14 ([issue 37](https://github.com/nailtongomes/software-juridico-agentico/issues/37)) | adiado | nas duas rodadas do Grok, nenhum erro foi de escolher a ferramenta errada; juntar por um parâmetro `acao` já confundiu modelo pequeno (D-105, D-155) | outra IA, ou o piloto, errar a escolha da ferramenta |
| Serviço de Datalake para ler páginas do tribunal | adiado | a rota nova ainda não saiu; por enquanto lê aqui mesmo (D-153) | a rota for compartilhada |
| Rodar testes, fotos e instalação a cada envio de código | descartado, PR 57 | repetia tudo duas ou três vezes por PR e esgotou o limite do GitHub. Agora: testes no PR e na main, fotos na main, instalação só no PR que mexe nela | algum defeito escapar por isso |
| Um aplicativo só, trocando de banco a cada pedido | descartado, PR 57; reaberto na 2.9.1, à espera do seu ok | pouparia uns 4 MB por escritório, mas um caminho esquecido mostraria o caso de um a outro (D-162) | não previsto |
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
| Mandar a cobrança ao cliente sozinho, ou de tempos em tempos | descartado, etapa 2 | mensagem a cliente sai de uma pessoa, com a IA dela; o Prumo lembra quem cuida (R-315, D-255) | não previsto |
| Tipo próprio para “documento solicitado” | descartado, etapa 2 | é o mesmo documento em outra situação (D-185) | pedirem relatório de cobrança |
| Dividir o que está com quem saiu entre várias pessoas numa tela só | adiado, etapa 2 | hoje se passam os casos difíceis um a um e o resto de uma vez (D-187) | alguém com mais de 30 casos sair |
| Exigir quadro e riscos de cada caso ao passar tudo | descartado, etapa 2 | ninguém escreveria 40 passagens, e os prazos ficariam sem dono (D-187) | quem recebe não entender os casos |
| Calcular juros e correção no servidor | adiado | já existe a receita `calculo`, que a IA da pessoa roda; o risco guarda o valor que o advogado confirmou | a contabilidade de um cliente pedir o valor corrigido todo mês |
| Calcular a prescrição | descartado, etapa 3 | para, recomeça e muda com o pedido; data errada custa a ação (D-190) | não previsto |
| Mais de uma data limite por caso | adiado, etapa 3 | um campo resolve a maioria (D-191) | um escritório precisar de duas ao mesmo tempo |
| Mandar o relatório de risco sozinho ao cliente | descartado, etapa 3 | é avaliação interna; quem manda é uma pessoa, depois de ler (R-325) | não previsto |
| Refazer o risco de um mês já fechado | adiado, etapa 3 | o erro aparece como diferença no mês seguinte (D-193) | uma auditoria exigir |
| Passar um caso de um Prumo para outro | adiado | falta decidir o sigilo e quem fica com o original | dois escritórios usarem juntos |
| Consultar CNPJ em cada tribunal pelo servidor | descartado, etapa 4 | exigiria login ou serviço pago (D-150, D-197). Quem tem essa fonte entrega pela porta aberta | não previsto |
| Ligar o radar sozinho para todo cliente | descartado, etapa 4 | encheria a caixa e exporia nomes a quem não precisa ver (D-198) | os escritórios ligarem para quase todos |
| Movimentação que vira prazo | descartado, etapa 4 | o prazo conta da publicação ou da intimação, e o texto do tribunal não diz de quando (R-335) | não previsto |
| Ligar ao Datalake para completar processo e movimentações | adiado, etapa 4 | falta a rota pública; enquanto isso, ele ou qualquer robô entrega pela porta aberta | você compartilhar a rota |
| Buscar no texto das movimentações | adiado, etapa 4 | são milhares por processo e encheriam a busca (D-200) | alguém pedir |
| Extensão de navegador própria | adiado, etapa 4 | cada tribunal muda de tela, e manter isso custa mais que o resto. O contrato e um script pronto já servem a quem tem a sua | três escritórios pedirem o mesmo tribunal |
| Descrições maiores nas ferramentas, para a IA consultar menos | descartado, 1.9.0 | pesariam em toda conversa; ler a página do assunto é o que se pede a ela (D-203) | `prumo uso` mostrar a mesma página de campos no topo |
| Pendência para encerrar o processo depois da perda evitada | descartado, 1.9.0 | a IA pergunta na hora (D-204) | processos terminados seguirem ativos |
| Apagar escritório pela tela | descartado, 1.9.0 | sem volta, e um toque errado custaria caro (D-205) | passar de um por semana |
| Impedir duas pessoas de usar a mesma chave | descartado, 1.9.0 | o servidor não tem como saber; o convite avisa (D-206) | aparecer um caso real |
| Entender data brasileira também na data fatal | descartado, 1.9.0 | 02/10 pode ser fevereiro ou outubro, e o erro custa o prazo (R-338) | não previsto |
| Publicar a versão nova já | adiado, 2.0.0 | o nome ainda ia mudar (D-207) | chegou a hora: o nome está fechado, falta a consulta ao INPI |
| Guardar o gabarito do teste cego no repositório | descartado, 2.6.1 e 2.13.0 | uma IA já leu as respostas ao abrir as perguntas (D-233) | não previsto |
| Aproveitar o banco e as chaves de quem testou com o nome antigo | descartado, 2.13.0 | ninguém está em produção, e seriam dois nomes para manter | alguém ter dado de verdade numa versão antiga |
| Recusar data fatal ou compromisso em dia sem expediente | descartado, 2.1.0 | há exceção para tudo, e a pessoa anotaria fora daqui (D-210) | não previsto |
| Travar o prazo depois de vencer, ou exigir motivo | descartado, 2.1.0 | prenderia quem conserta um erro honesto; o aviso urgente e o “sem motivo” bastam (D-211) | aparecer prazo perdido que ninguém viu |
| Nome parecido valer também para gravar (issue 97) | descartado, 2.1.0 | tarefa ou prazo no caso errado é pior que uma chamada a mais; ao ler, já vale (D-212) | a medição seguinte seguir acima de 8% |
| Carnaval e véspera como feriado, sozinhos | adiado, 2.1.0 e 2.9.0 | cada tribunal decide o seu; a contagem já avisa, e o escritório cadastra em `feriado` | o piloto errar uma data por isso, ou haver uma fonte oficial única |
| Transformar um escritório que já existe em laboratório | descartado, 2.1.0 | seria o caminho para apagar dado de cliente por engano (D-213) | não previsto |
| Relatório `chao_de_fabrica` separado (issue 94) | descartado, 2.2.0 | a mesma pergunta do relatório da equipe, em outro lugar (D-214) | o sócio usar um sem querer o outro |
| Campo “complexidade” em tarefa e prazo (issue 94) | descartado, 2.2.0 | cada um mede de um jeito, e nenhuma conta dependia dele (D-215) | um escritório pedir para dividir por dificuldade |
| Calcular horas pelo tempo entre pegar e entregar (issue 95) | descartado, 2.2.0 | tempo parado não é trabalho, e o preço sairia errado (D-216) | não previsto |
| Ler o valor no texto dos honorários | descartado, 2.2.0 | “2 salários mínimos” não se converte sem erro; há `mensal` (D-217) | contrato por hora ou por ato ser comum |
| Campo de horas nas telas de entrega e de concluir | adiado, 2.2.0 | mais um campo para quem mal usa a tela; na conversa já se informa | o piloto mostrar que a maioria conclui pela tela |
| Cronômetro | descartado, 2.2.0 | ninguém lembra de ligar nem de parar, e viraria controle de ponto | não previsto |
| Botão nos favoritos que lê a tela do outro sistema | descartado, 2.3.0 | ficou pronto e funcionava, mas pedia arrastar, passar página e clicar de novo: o advogado não faria (D-218) | IA com navegador ser rara entre os testadores |
| Extensão de navegador própria para trazer dados | descartado, 2.3.0 | instalar, manter na loja e pedir permissão para ler todos os sites, para o que uma IA já faz | não previsto |
| Exportador pronto para cada sistema | descartado, 2.5.0 | um para manter por sistema, e cada um muda sozinho; a IA de fora monta com SQL (D-224) | as IAs errarem a consulta com frequência |
| Guardar o código que o item ganhou no outro sistema | descartado, 2.5.0 | a IA procura lá por CPF e número antes de lançar (D-226) | aparecerem repetidos lá |
| SQL livre para a IA de cada advogado, pela conversa | descartado, 2.5.0 | as ferramentas já respondem com as regras de quem vê o quê, e gastaria o espaço delas | relatório que ninguém consegue tirar de outro jeito |
| Juntar `link_da_tela` e `link_para_cliente` | descartado, 2.6.0 | estava na lista aprovada, mas um parâmetro trocado mandaria ao cliente o painel do advogado; o ganho era pequeno (D-229) | o piloto mostrar as duas confundidas |
| Um comando `prumo pronto` | descartado, 2.6.0 | `prumo conferir` já existia e passou a responder isso (D-230) | não previsto |
| Reescrever o histórico para tirar as fotos antigas | descartado, 2.6.0 | quebraria os links e as cópias de quem já baixou; daqui em diante não cresce mais (D-231) | baixar o projeto passar de um minuto |
| Guardar o painel pronto entre um pedido e outro | descartado, 2.6.0 | mostraria prazo velho; contar uma vez só já resolveu (D-228) | um escritório esperar mais de 1 segundo |
| Kanban, fluxo com estados e teste de mudança só para uma pessoa | adiado, 2.6.0 | eram do planejamento e ninguém pediu; estão em [principios.md](principios.md#ideias-guardadas) | a condição de cada uma, lá |
| Robô nosso para entrar nos sistemas | descartado, 2.4.0 | guardaria senha, custaria servidor e quebraria a cada tela nova; a IA da pessoa já faz (D-221) | a maioria não ter IA que agende |
| Capacitação e uma leve divulgação sua no serviço | adiado, 2.4.0 | você disse “talvez depois”. O lugar natural é o fim da página “O que dá para pedir”, longe de prazo e de alerta | haver escritórios usando toda semana |
| Ideias geradas por IA para cada escritório | descartado, 2.4.0 | prometeriam o que ninguém sabe conduzir (D-223) | o piloto pedir coisas fora da lista |
| Guardar a senha do outro sistema para entrar sozinho | descartado, 2.3.0 | vazou o Prumo, vazou o outro sistema; o navegador da pessoa já a guarda (R-336) | não previsto |
| Senha ou segundo ok para tudo | descartado, 2.8.0 | quem está com o celular tem a senha salva nele, e todo mundo aprovaria sem ler (D-239) | um ato grave passar sem contagem no piloto |
| IA que percebe raiva, ou nota de confiança por pessoa | descartado, 2.8.0 | erra com quem escreve curto e vira acusação (D-240) | não previsto |
| Suspender um sócio | descartado, 2.8.0 | seria a arma da própria briga (D-241) | um caso real de afastamento no piloto |
| Frear também a triagem feita por sócio, controladoria e secretaria | descartado, 2.8.0 | trinta publicações com ciência é a manhã normal de alguém (D-242) | publicação lida em série e prazo perdido por isso |
| Prova de que nem quem hospeda mexeu no histórico | adiado, 2.8.0 | pediria assinatura guardada por terceiro; a cópia de fora já serve de comparação (D-243) | um escritório precisar do histórico em juízo |
| Trazer de volta o que já foi baixado, ou segurar quem é sócio único | limite, 2.8.0 | dado copiado não volta, e sozinho não há quem segure: valem o e-mail de aviso e a cópia de segurança | não previsto |
| Entregar à IA o texto do convite de um colega | descartado, PR 117 | o convite dá acesso; fica na tela Equipe, de onde a pessoa copia | não previsto |
| Cliente trazido de outro sistema aparecer na busca antes do ok | descartado, PR 117 | uma IA achou que tinha sumido, mas esperava a conferência; mostrar antes misturaria o que ninguém conferiu | outra IA errar no mesmo ponto na próxima rodada |
| E-mail só do boletim | descartado, PR 117 | entra no resumo que a pessoa já recebe; um a mais seria ignorado (D-248) | o piloto mostrar que quem não abre o painel também não liga o resumo |
| Boletim com comparação entre pessoas | descartado, PR 117 | viraria vigilância, e a equipe deixaria de registrar (R-400) | não previsto |
| Ver os dígitos de CPF e telefone na prévia da importação, pela conversa | descartado, PR 117 | documento e contato não vão para a conversa; a pessoa confere na tela | não previsto |
| Adaptar o Prumo a modelos pequenos | descartado, 2.14.0 | pesaria na conversa de todos; para eles há a conexão que só prepara (D-275) | uma IA muito usada ficar abaixo de 14 de 19 |
| Achar a página do assunto pelas palavras do pedido | descartado, 2.14.0 | acertou 5 de 15 (D-278) | não previsto |
| Entregar o guia da IA a todo programa que abre a página inicial | descartado, 2.14.0 | a prévia do link nas redes sociais sumiria (D-277) | uma IA do teste ainda cair no formulário |
| Código da prévia em tudo o que pede `confirmar` | descartado, 2.15.0 | o resto tem volta, e mais um passo cansa (D-280) | alguém perder algo por um ok que não deu |
| Protocolar só pela tela, com o clique da pessoa | adiado, 2.15.0 | o código já obriga a prévia, e a pessoa teria de sair da conversa (D-280) | uma IA mandar protocolar sem perguntar |
| Separar consulta de escrita nas ferramentas que fazem as duas coisas | adiado, 2.14.0 | há IA que pede confirmação até para consultar, mas a lista cresceria | alguém reclamar de confirmação demais |
