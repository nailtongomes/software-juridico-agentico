# Decisões de implementação

Decisões numeradas (D-xx) tomadas no código. As regras de negócio (R-xx) ficam em
[regras.md](regras.md).

## Semana 1 — fundação do núcleo

**D-01 · Mesma stack do Alfred e do Datalake.** Python 3.13, FastAPI, FastMCP 4 (Streamable
HTTP, sem sessão no servidor), `uv`, `ruff`, `pytest`. Reaproveita a experiência e a operação.

**D-02 · SQLite com a biblioteca padrão, sem ORM.** `sqlite3` + WAL + FTS5 + JSON1. Para até
10 pessoas, um arquivo basta; sem ORM, o SQL da visibilidade fica explícito e auditável. Cada
operação abre a própria conexão (barato no SQLite) e escreve com `BEGIN IMMEDIATE`, o que evita
o "database is locked" no meio da transação. O MCP roda cada chamada numa thread.

**D-03 · Migrações em SQL numerado.** `migracoes/0025_base.sql` em diante (D-140), versão em `PRAGMA user_version`.
Sem Alembic: o esquema muda pouco, porque os tipos ficam no JSON Schema (D-04).

**D-04 · Tipo é JSON Schema, não tabela.** Uma tabela `nota` guarda todos os tipos, com
`campos_json` validado pelo schema do tipo (`tipos/*.json`). Metadados `x-` dizem o prefixo do
id, o modelo do título, as referências (`x-ref`) e os estados protegidos (`x-protegidos`). Um
tipo ou um campo novo não exige migração. É a base das extensões das semanas 6 e 7.

**D-05 · `additionalProperties: false`.** Campo desconhecido é recusado, com a lista dos campos
do tipo no próximo passo. Isso pega erro de digitação da IA. Campos personalizados entram
pelas extensões, que mudam o schema.

**D-06 · Visibilidade como cláusula SQL única.** `acesso.clausula_visivel` gera o filtro de
R-40/R-41 para cada papel e é aplicado em toda leitura: `ler`, `buscar`, vínculos, "citada
por", contagens e recentes. Uma nota pertence a um caso (`caso_id`) por herança das
referências: o processo herda do caso, o prazo herda do processo. Se o processo muda de caso,
o que depende dele acompanha.

**D-07 · Referência invisível é "não encontrada".** Apontar para uma nota que a pessoa não
pode ver dá o mesmo erro de nota inexistente. Assim não se descobre por tentativa que um caso
sigiloso existe (R-95).

**D-08 · Estados protegidos no schema (R-92).** `x-protegidos` lista o campo, o valor inicial
e a ferramenta que o muda. `registrar` força o valor inicial; `atualizar` recusa qualquer
mudança e indica a ferramenta. As ferramentas específicas (`conferir_prazo`, `passar`…) chegam
nas próximas semanas. Até lá, esses estados ficam como nasceram.

**D-09 · Versão otimista.** `atualizar` exige a versão lida. Se outra pessoa ou IA mudou antes,
volta "conflito" com o próximo passo ("leia de novo"). Ninguém sobrescreve o trabalho alheio
sem ver.

**D-10 · Pessoa por id, nome ou e-mail.** Campos que apontam para pessoa aceitam o nome (sem
acento e sem caixa) ou o e-mail e guardam o id. Nome ambíguo volta com as opções. A IA não
precisa decorar ids.

**D-11 · Respostas em Markdown curto para a IA; JSON na API.** `ler`, `buscar` e
`onde_estamos` devolvem Markdown com os ids; `registrar`, `atualizar` e `vincular` devolvem
objeto estruturado. Erros trazem mensagem, regra e próximo passo (padrão do Alfred).

**D-12 · Token por conexão, guardado como hash.** `prumo_` + 32 bytes aleatórios; no banco
fica o sha256 e um prefixo de 12 caracteres para revogar. Escopo `total` ou `leitura`. OAuth
dos apps de IA fica para depois.

## Semana 2

**D-13 · Telas de link com Jinja2 e JavaScript puro, sem build.** As views (agenda e envio) são
HTML renderizado no servidor, com um CSS próprio (~6 KB) e SortableJS 1.15.6 (MIT) copiado do
npm para `src/prumo/estatico`. Assim não dependemos de CDN, de Node no servidor nem de etapa
de build. HTMX e Pico entram quando vierem as telas de fallback.

**D-14 · Serviços compõem gravações numa transação.** `caderno.registrar_em` e
`caderno.aplicar_mudanca` trabalham dentro de uma transação aberta. Os serviços (agenda e
documentos) gravam várias notas atomicamente. `aplicar_mudanca(liberar=...)` deixa o serviço
dono de uma regra mudar os campos protegidos que ele mesmo valida. O `atualizar` não libera
nenhum.

**D-15 · Proveniência derivada dos eventos.** `ler` devolve `origem_campos`: quem pôs o valor
atual de cada campo, por qual via e quando. A informação é calculada a partir da tabela
`evento`, sem coluna nova.

**D-16 · Arquivos por porta.** (Revista na D-98.) `documentos.Guarda` é a interface; `GuardaLocal` grava em
`dados/arquivos/{cliente}/`, numa escrita atômica com nome `data_hash_nome`. Google Drive e
OneDrive serão outras implementações, sem mudar o serviço (R-90).

**D-17 · Fotos de tela automáticas.** `scripts/telas.py` sobe um escritório fictício com dia
fixo (`PRUMO_HOJE=2026-03-10`) e gera os links como a IA faria. Depois fotografa as telas num
iPhone 13 emulado (Playwright). Na mesma execução, monta o site estático com as fotos e as telas
em modo demonstração (arrastar funciona, nada é gravado). O workflow `telas` roda a cada push
(fotos como artefato) e publica no GitHub Pages a partir da `main`.

**D-18 · A view da agenda mostra a semana de segunda a domingo.** A ferramenta `agenda` (texto
para a IA) começa em hoje. No celular, a view abre no dia de hoje (modo "Dia") e alterna para a
semana inteira.

**D-19 · Licença AGPL-3.0.** O núcleo é software livre sob AGPL-3.0: quem oferecer uma versão
modificada como serviço precisa abrir as modificações. Isso protege o modelo de hospedagem e
suporte sem impedir o uso comercial. As telas e o `/llms.txt` apontam para o código-fonte
(§13). Extensões que falam só por API ou MCP são programas separados (R-90, R-91) e escolhem a
própria licença.

## Semana 3

**D-20 · A caixa de entrada mora no `onde_estamos`.** Não há ferramentas `caixa`, `pedir` nem
`ausencia`. Pedido e ausência são tipos de nota, criados por `registrar`. O feed do escritório é a
`linha_do_tempo` sem id. A semana 3 acrescentou só quatro ferramentas: `marcar_visto`,
`responder_pedido`, `passar` e `quem_sabe`.

**D-21 · Respostas do MCP sem cópia e com teto.** As ferramentas usam `output_schema=None`: as de
texto não repetem mais o conteúdo em `structured_content`, o que corta cerca de metade de cada
resposta de leitura. A lista de ferramentas entra em toda conversa, por isso um teste falha se ela
passar de 12 mil caracteres.

**D-22 · Novidades numa tabela própria.** `aviso` guarda pessoa, motivo, nota e autor, gravada na
mesma transação da mudança. Um índice único parcial (só não vistas) junta repetições. A
visibilidade é conferida ao gravar e de novo ao ler, porque o acesso pode mudar no meio.

**D-23 · Campo protegido diz qual ferramenta usar.** `x-ferramenta` no tipo faz `registrar` e
`atualizar` recusarem a passagem e apontarem `passar`. A IA corrige sozinha, sem regra no prompt.

**D-24 · Desfazer é uma nova mudança.** O servidor devolve como estava (`antes`) e a tela repete a
operação no sentido contrário. As duas ficam na linha do tempo, e as permissões valem de novo.

**D-25 · As fotos também testam.** `scripts/telas.py` arrasta um compromisso com eventos de toque,
confere no banco se mudou de dia, desfaz e confere de novo. Se falhar, o workflow `telas` falha.

## Semana 4

**D-26 · Arquivo é lido num processo separado.** `leitura.py` abre PDF, Word e imagem em outro
processo, sem gravar em disco e com teto de memória (1 GB), de tempo (30 s) e de dois por vez. Um PDF
malformado derruba o leitor, não o servidor. Custo: cerca de 0,2 s por leitura.

**D-27 · Escaneado vai como imagem, sem OCR.** (Revista na D-98.) Página sem texto é enviada como JPEG, duas por
chamada, e a própria IA lê. Evita instalar o Tesseract. A alternativa volta se a IA do escritório não
aceitar imagens vindas do MCP. Texto vai em partes de 12 mil caracteres.

**D-28 · Bibliotecas.** (`pypdfium2` saiu na D-98.) `pypdfium2` (BSD/Apache) lê e desenha PDF sem programa externo; o PyMuPDF
faria o mesmo, mas tem licença AGPL ou paga, o que prenderia quem quiser reaproveitar o módulo.
`python-docx` (MIT) monta o Word; `PRUMO_MODELO_PECA` aponta o papel timbrado.

**D-29 · Sem reserva com prazo.** A proposta previa que `pegar_trabalho` reservasse o item por um
tempo. Não foi preciso: todo trabalho já tem uma pessoa (ou IA) definida, e só ela pega. A reserva
volta na semana 7, se houver fila sem dono.

**D-30 · Lista de ferramentas enxugada.** Cinco ferramentas novas levaram a lista a 14.872
caracteres. Em vez de subir o teto, `ListaEnxuta` tira do esquema o que não informa (`anyOf` com
nulo, padrões vazios, anotações iguais ao padrão do protocolo). São 22 ferramentas em menos de 12
mil caracteres. A validação continua a mesma. (Medida substituída pela da D-34.)

**D-31 · Comprovante chega por link.** (Revista na D-98.) O MCP não tem um jeito comum de a IA enviar arquivos.
`gerar_view(modelo="trabalho")` devolve um endereço que serve à pessoa (tela) e à IA com acesso à
internet (POST no mesmo endereço).

## Semana 5

**D-32 · O fio não tem tabela.** Os campos `publicacao`, `origem`, `trabalho` e `arquivo` já viram
vínculos automáticos. `fio.py` sobe até o começo e desce até o fim por eles, com a visibilidade
conferida em cada passo.

**D-33 · Atraso é calculado na leitura.** Não há agendador: "sem destino desde ontem" sai da data de
entrada quando alguém abre a caixa ou a IA chama `onde_estamos`. Funciona numa VPS sem cron. Limite:
quem não abre nada não é cobrado.

**D-34 · O teto do MCP mede o que o modelo lê.** São nome, descrição e parâmetros: 24 ferramentas em
menos de 10,5 mil caracteres. Título e anotações saem da conta e ficam na resposta, porque algumas
IAs ignoram ferramenta sem título.

**D-35 · Feriados: nacionais no código, o resto em notas.** Tabelas de tribunal mudam por portaria, e
uma tabela embutida e desatualizada adiaria prazo sem avisar. O tribunal sai do número CNJ.

## Semana 6

**D-36 · O ensaio é a própria gravação, numa cópia do banco em memória.** Um só caminho de código: o
que se aprova é o que se grava. A cópia não prende o banco dos colegas. Medido com 5 mil processos
(9 mil notas): 1,6 s para ensaiar e 1,6 s para gravar, com 100 MB de memória. Por isso o limite de 5
mil linhas por arquivo.

**D-37 · Palpite por nome de coluna, sem IA no servidor.** Lista de nomes comuns em `colunas.py`. O que
a pessoa corrige fica guardado e vale para o próximo arquivo do mesmo sistema.

**D-38 · Sem dado pessoal sobrando.** O arquivo não é guardado. Depois de gravar, a área de espera fica
só com as linhas que não entraram, e desfazer ou descartar apaga essas também. Para a IA, os exemplos
de CPF, e-mail e telefone vão mascarados.

**D-39 · openpyxl para o Excel (MIT), no mesmo processo isolado que lê os PDFs.** O .xls antigo é
recusado com a explicação de como salvar em .xlsx.

**D-40 · Nota nova não apaga a entrada antiga no índice de busca.** Apagar varria o índice inteiro a cada
nota: a carga de 5 mil processos levava 10 s com o banco travado.

## Semana 7

**D-41 · OAuth 2.1 no próprio Prumo, sem senha.** Claude e ChatGPT conectam por login, não por token
colado em cabeçalho. O protocolo é do SDK do MCP; o Prumo guarda aplicativos, códigos e tokens (como
sha256) e usa o código do convite no lugar da senha. Acesso de 8 horas, renovado sozinho; 90 dias sem
uso pedem nova conexão. Token de renovação antigo reapresentado depois de 2 minutos derruba a conexão.
Token criado à mão continua valendo, para programas sem login. Revê a D-12.

**D-42 · Cada um carrega só as ferramentas que pode usar.** `importar` e `montar_escritorio` somem da
lista de quem não é sócio. É economia de contexto, não proteção: o serviço recusa do mesmo jeito. Tetos
da lista: 10 mil caracteres para a equipe e 11,5 mil para o sócio (revê a D-34).

**D-43 · O roteiro de montagem vem na resposta, não nas instruções.** `montar_escritorio` sem parâmetros
devolve o que falta e como conduzir a conversa. Só pesa em quem está montando.

**D-44 · Página salva é lida sem IA.** O leitor de .html acha a maior tabela, inclusive dentro de outra.
Sem tabela, a saída é a IA transcrever o print (R-125).

**D-45 · O coletor precisa estar no Brasil.** Revista pela D-74: estar no Brasil não basta, porque o CNJ também
recusa hospedagem daqui. Não contornamos a restrição.

**D-46 · Caderno lido em fluxo, em processo separado, e descartado.** Medido com 60 mil comunicações
inventadas: 16 s e 70 MB de memória. O caderno não é guardado: fica só o que é do escritório.

**D-47 · RE2 para as buscas do escritório (BSD).** Tempo linear: um padrão ruim não trava a leitura do
dia. O preço é não ter lookahead nem referência.

**D-48 · Formato do DJEN confirmado por código, não pela API.** Daqui o CNJ não responde. Os campos vêm do
que o Datalake e o rpa-worker já leem; a resposta do caderno (`url` do zip) ainda precisa ser conferida
de uma máquina no Brasil, com `prumo diario`.

**D-49 · A leitura é dividida em janelas, e tanto faz quem lê.** Uma janela é uma OAB e um período. O
robô, o script `coletor.py` e o navegador da pessoa consomem a mesma lista e entregam no mesmo lugar.
Interrompido no meio, qualquer um continua de onde parou.

**D-50 · O coletor local usa só a biblioteca padrão do Python.** É um arquivo curto, para a IA ler e
explicar antes de rodar. Fala com o CNJ e com o Prumo, não lê nem grava nada no computador. O endereço
pessoal dentro dele vale 90 dias e só serve para o diário.

**D-51 · Navegador: com caminho manual.** Não sabemos se o CNJ deixa outra página consultar a API dele
(CORS); daqui não dá para conferir. Se não deixar, a página ensina a abrir a lista, salvar e enviar.
O caderno inteiro do tribunal só é lido pelo servidor.

**D-52 · O acesso da IA sai da tarefa, não de uma lista.** `clausula_visivel` pergunta quais tarefas
abertas são dela. Não há permissão para alguém dar, lembrar de tirar ou esquecer. O custo é uma consulta
a mais por leitura de IA, coberta por um índice só de tarefas.

**D-53 · Roteiro roda na mesma transação da publicação, com ponto de retorno.** Sem fila nem processo a
mais. Se quebrar, só o roteiro é desfeito, o motivo fica no histórico e vira alerta. A tarefa nasce no
nome do responsável pelo caso, que sempre pode vê-la.

**D-54 · `parecidas` é busca e comparação de palavras.** O índice de texto traz 80 candidatas e a parte de
palavras em comum ordena. Sem IA e sem serviço externo. Se o piloto mostrar que erra muito, a troca por
vetores fica dentro de `precedentes.py`.

**D-55 · Uma ferramenta nova, só para quem usa.** `roteiros` aparece para sócio e controladoria, e
`parecidas` entrou em `buscar`. O teto da lista do sócio subiu de 11.500 para 12.000 caracteres; o dos
demais segue em 10.000.

**D-56 · O executor vem buscar.** Em vez de webhook, ele reserva o próximo pedido. Assim funciona num
computador do escritório, sem endereço público, e o Prumo não guarda endereço nem segredo de ninguém. O
custo é até 30 segundos de espera, pouco perto do tempo do tribunal.

**D-57 · Reserva não vence sozinha.** Fila comum devolve o item se quem pegou some. Aqui isso protocolaria
duas vezes: o pedido fica preso, alerta em uma hora e só uma pessoa o solta.

**D-58 · Chave da porta é separada do token de pessoa.** Fica em outra tabela e só abre
`/v1/portas/executor_tribunal`. O que o executor faz entra no histórico em nome de quem pediu, com a via
`extensao`.

**D-59 · `.ics` em vez de API do Google e da Microsoft.** Serve a todos, sem cadastro de aplicativo nem
permissão na conta. O preço é a demora: o Google relê quando quer, às vezes uma vez por dia. A tela avisa.

**D-60 · Cópia pelo próprio SQLite, com gzip.** `backup()` copia com o servidor no ar, e reabrir pega
defeito na hora. Os arquivos nunca mudam, então só os novos são copiados. Perde-se até um dia de trabalho;
se for muito, o Litestream entra ao lado, sem mudar o código. O envio para fora fica com o rclone.

**D-61 · Ferramentas do piloto.** `painel` aparece para sócio e controladoria. `protocolar` só existe com um
executor ligado, e por isso fica fora do teto de tamanho da lista.

## Instalação

**D-62 · Um contêiner ou quatro.** Na VPS, servidor, diário, cópia e Caddy são separados: um pode cair sem
levar os outros. Onde só cabe um contêiner, `servir --tudo` (ou `PRUMO_ROTINAS=1`) roda as rotinas em linhas
de execução do mesmo processo.

**D-63 · Um instalador que também atualiza.** `instalar/servidor.sh` pode ser repetido: com `.env` presente,
copia o banco, atualiza e confere. Ansible e parecidos seriam mais uma coisa para aprender.

**D-64 · Windows por WSL, sem Docker.** O Docker Desktop pesa e exige licença em empresa grande. No WSL basta o
`uv`. O banco fica no disco do Linux (SQLite em `/mnt/c` é lento e trava mal) e as cópias, no do Windows. O
Prumo liga por um atalho em Inicializar, visível e fácil de apagar, em vez de um serviço escondido.

**D-65 · `uv` do PyPI na imagem, em duas etapas.** Um registro a menos para falhar, e a imagem final não leva o
`uv`. O contêiner começa como root só para acertar o dono do disco e segue como `prumo`; banco e cópias nascem
legíveis apenas por ele.

**D-66 · Demonstração sem disco.** O plano grátis do Render apaga tudo quando dorme, o que aqui é vantagem: ela
se limpa sozinha.

**D-67 · Scripts sem sandbox no servidor, por enquanto.** (Superada pela D-139.) O CNJ recusa servidor de hospedagem e isolar código
custa memória e manutenção num servidor pequeno. No computador da pessoa os dois problemas somem. O limite:
nada roda sozinho de madrugada. Quando um script da casa precisar disso, o caminho é um contêiner à parte
(rotina de nível 3), que baixa e entrega pelo mesmo link de hoje.

**D-68 · Recomendados ficam como o autor os escreveu.** (Superada pela D-139.) Estão em `src/prumo/recomendados`, fora do `ruff`, para
receber versões novas sem conflito. Melhoria da casa vira versão no banco, e a tela avisa quando o recomendado
mudou depois do ajuste.

**D-69 · Duas ferramentas no MCP, no mesmo limite.** `scripts` e `arrumar` explicam-se na resposta, e não na
descrição. Para caber, saíram das outras o que se repetia (formato de data, “id”). Ajustar um script por
`trocas` e um cadastro por regra (`"trabalho" → "Trabalhista"`) evita que a IA reescreva tudo e gaste mais.

**D-70 · Juntar é arquivar e apontar, com o ensaio igual ao real.** O ensaio roda o mesmo código numa cópia em
memória. Desfazer volta campo a campo e respeita o que alguém mudou depois.

**D-71 · Publicação achada por script tem código próprio.** (Superada pela D-139.) Se um script errar data ou texto, a leitura oficial do
diário ainda traz a certa. O preço é, no pior caso, uma repetida; perder uma publicação custa mais.

**D-72 · Liberação de script por pessoa, na tela.** (Superada pela D-139.) Papel não serve: destreza com tecnologia não segue cargo. E a
IA não libera, porque quem aprova código deve ser uma pessoa olhando a tela.

**D-73 · Migração só acrescenta.** Coluna ou tabela nova, nunca mudança ou remoção: assim dá para voltar o
programa a uma versão anterior sem voltar o banco, e sem perder o que foi digitado depois.

**D-74 · A leitura do DJEN mora no escritório, não no servidor.** O CNJ recusa endereço de datacenter, mesmo no
Brasil (experiência de quem mantém o Prumo; daqui só vimos a recusa de fora). Trocar de provedor não resolve, e
proxy residencial custa, é frágil e não cabe no núcleo. Um computador comum resolve de graça. O preço é
depender de uma máquina ligada: por isso dois computadores, repetição às 13h, falha relatada e aviso fora.

**D-75 · O computador peneira o caderno; o servidor confere.** Mandar o caderno inteiro (mais de 100 MB) gastaria a
internet do escritório. O programa baixa, separa o que pode interessar e o servidor aplica de novo a regra
exata. Os números de processo vão embaralhados (SHA-256 com sal): quem entrega pode não ver casos sigilosos. É
discrição, não cofre: quem já conhece um número consegue conferir se ele está na lista.

**D-76 · Um vigia só, dentro do servidor, para qualquer canal.** Fica no processo que está sempre de pé e enxerga os
robôs que pararam. Um POST serve para ntfy, Slack, Discord, Google Chat e n8n, sem biblioteca nem conta nossa.
Servidor caído não avisa: isso é papel de um monitor externo em `/saude`.

**D-77 · Chamado vira issue, com ou sem token.** Sem token, um link preenchido: serve a quem instalou sozinho e tem
conta no GitHub. Com token, o servidor abre: serve a quem contrata a manutenção e não tem conta. Um repositório
privado (`PRUMO_CHAMADOS_REPO`) separa os chamados de cada cliente, e a regra de não levar dados continua.

**D-78 · O domínio jurídico mora no servidor, não no prompt de cada um.** O Prumo não traz IA: serve a qualquer
agente que fale MCP. O que o agente precisa saber (o que é DJEN, o que encerra um prazo, quem confere) vem nas
respostas e nas recusas, no momento em que importa. Trocar de agente não perde o que o escritório ensinou.

**D-79 · Sem lista de aplicativos.** `PRUMO_APPS_IA` saiu: cada agente novo exigia mexer no servidor, e há dezenas. O
risco é a tela de login falsa, em que alguém manda um link e espera o código. Reduzem o risco: a tela com o
endereço real, o código de 30 minutos e uso único, o registro de quem conectou e o sócio poder cortar na hora. Não o
eliminam.

**D-80 · Um recado em vez de um manual por agente.** Não dá para manter instruções de cada produto. O convite copia
um texto que qualquer agente entende, com os dois caminhos: login ou troca do código por token.

**D-81 · Links em vez de GED.** O escritório já tem Drive ou OneDrive, com versões, busca, edição a dois e cópia de
segurança. Repetir isso custaria disco, risco e treinamento. O Prumo fica com o que falta lá: a quem pertence, em
que pé está, quem confere. O preço: link quebrado ou sem permissão só se descobre ao abrir. Não pedimos acesso ao
Drive: a IA de cada um já tem o dela.

**D-82 · Modelo certo por palavras em comum.** `pegar_trabalho` compara o título e a área com os modelos da casa. É
simples, sem custo e explicável. Se errar muito no piloto, o próximo passo é a busca por texto já existente.

**D-83 · Erro de parâmetro em português e para a IA.** A recusa da biblioteca vinha em inglês, com um endereço de
documentação. Agora diz o que falta e o que a ferramenta aceita, e a IA corrige sem incomodar a pessoa.

**D-84 · Notícia é uma nota, sem ferramenta nova.** `registrar`, `conferir`, `atualizar` e o link do cliente já davam
conta. A lista de ferramentas ficou menor do que antes, e o agente que já sabe conferir uma peça sabe aprovar uma
notícia.

**D-85 · O escritório manda, o Prumo prepara.** O recado abre no WhatsApp da pessoa, com o número do cliente. Enviar
sozinho pediria conta comercial, custo por mensagem e autorização da Meta, e tiraria a pessoa da conversa. O preço:
alguém precisa dizer "já mandei", e por isso a notícia fica à vista até lá.

**D-86 · Sem dizer se o cliente leu.** O WhatsApp abre o link sozinho para montar a prévia, e isso contaria como
leitura. Um "lido" errado é pior do que nenhum.

**D-87 · Pendência de contrato é calculada na leitura.** Não há robô diário que crie tarefa: se ele parasse, ninguém
saberia. O preço é que só vê quem abre a caixa ou fala com a IA; por isso o sócio também é avisado.

**D-88 · O Prumo não entra no Drive.** Quem procura arquivos é a IA da pessoa, com o acesso que ela já tem. O Prumo não
pede senha nem autorização do Google e não sabe se o link abre para o colega: a IA confere antes de mandar. Cobrança e
cálculo de honorários ficam fora; o campo é uma frase.

**D-89 · Escalar é calcular, não disparar.** O que subiu sai das datas na hora da leitura. Não há fila nem robô que, parado,
esconderia o problema. O lembrete é só um empurrão: se o canal cair, a caixa e o painel mostram o mesmo.

**D-90 · Sem ferramenta nova no MCP.** `onde_estamos` já traz a seção "Fechar o dia" com o que perguntar e como gravar, e
só quando há o que fechar. A IA que sabe agendar conversas pode rodar às 8h e às 18h; as outras contam com o
lembrete e com a tela.

**D-91 · Conduzir, em vez de esconder ferramentas por fase.** Há muitos relatos de ChatGPT e Claude guardando a lista de
ferramentas da primeira conexão. Lista curta na montagem deixaria a pessoa sem `triar` ou `entregar` depois, sem saber
por quê. Por isso a lista só varia por papel, e a fase age na chamada: a ferramenta fora de hora responde com o passo.

**D-92 · Primeiro o que dá resultado, depois a equipe.** Com a OAB, a pessoa vê os próprios processos em minutos. Cadastrar
colegas antes disso pede trabalho sem mostrar valor. Combina com o piloto: o dono, depois 2 ou 3 pessoas. Revê a D-43.

**D-93 · Classificar por regex, não por modelo.** É de graça, roda no servidor, dá sempre a mesma resposta e se explica.
Erra para o lado de perguntar: se o texto lista os advogados todos juntos, não há palpite. A IA da pessoa pode corrigir.

**D-94 · Acesso por pessoa, não um botão do escritório.** Um "aberto ou fechado" para todos obrigaria a abrir tudo por causa
da secretaria, que cuida da agenda de todos. Por pessoa, o sócio abre só para quem precisa. É uma coluna em `pessoa`, lida
dentro da mesma cláusula de sempre: nenhuma consulta nova pode esquecer a regra.

**D-95 · Dar trabalho inclui, em vez de recusar.** No modo fechado, recusar pediria dois passos a cada tarefa dividida, e a
equipe pediria para abrir tudo. Incluir com aviso mantém o controle, porque quem dá o trabalho já vê o caso. O preço: a
pessoa continua na equipe depois de terminar, até alguém a tirar.

**D-96 · Cobertura calculada na leitura.** O acesso de quem cobre sai das datas da ausência. Não há robô que abra e feche: se
ele parasse, o acesso ficaria aberto para sempre.

**D-97 · O Prumo não confere os nomes no Drive.** Ele não entra no Drive (D-88) e não sabe como o arquivo se chama lá. Ele
diz o nome certo, e a IA que vê o Drive compara. Alertar sem ver geraria aviso errado, e aviso errado ninguém lê.

**D-98 · O servidor não guarda binário.** Sai o `GuardaLocal`, com envio, download, leitura de PDF e cópia de arquivos. O
escritório já tem Drive, e cada IA já lê o Drive da pessoa: guardar de novo criava uma segunda versão da verdade, enchia o disco
e fazia do servidor um depósito de documento de cliente. Saem também `pypdfium2` e `pillow`. O preço: o Prumo não lê o
comprovante. Quem manda pode informar o `texto`, usado só para conferir o número do processo; sem ele, um aviso pede que a
pessoa confira. A porta do executor passou a trocar links; continua `v1` porque ninguém a usava ainda.

**D-99 · O link pode mudar por dentro.** O Prumo impede trocar o link de uma entrega, mas não vê se alguém editou o arquivo
depois da conferência. Para o protocolo, só aceita o que não se edita no navegador (nem Google Docs, nem Word), e o executor
confirma que baixou um PDF. Conferir o conteúdo exigiria entrar no Drive (D-88).

**D-100 · Uma ferramenta, um verbo.** `diario`, `importar`, `roteiros`, `arrumar` e `gerar_view` escolhiam o que fazer por um
parâmetro `acao` ou `modelo`, e modelos menores erravam a combinação. Agora consultar não tem parâmetro e cada mudança tem nome:
`buscar_publicacoes`, `vigiar_termo`, `salvar_roteiro`, `ajustar_importacao`, `propor_arrumacao`, `decidir`, `link_da_tela`,
`link_para_cliente`. São mais ferramentas, mas cada papel vê só as suas, e o teto de tamanho não subiu: advogado abaixo de 10
mil caracteres, sócio abaixo de 12 mil. `scripts` ficou como estava.

**D-101 · E-mail por SMTP, sem serviço no meio.** Funciona com o provedor que o escritório já tem e não acrescenta biblioteca.
Um passo por minuto, no próprio servidor, sem fila: o que falta avisar é calculado na hora (como na D-89) e só a chave do que
já saiu fica guardada. A senha só vai por conexão segura, com certificado conferido.

**D-102 · Lista para consultar, em vez de webhook por pessoa.** Um webhook faria o servidor chamar endereços escolhidos por
qualquer um da equipe, inclusive da rede interna, e quase nenhuma IA de uso pessoal tem endereço para receber. Consultar
`GET /v1/avisos` de tempos em tempos serve às que agendam tarefas e não abre essa porta. O webhook do escritório
(`PRUMO_AVISO_URL`) continua, definido só por quem cuida do servidor.

**D-103 · Regra é dado, não código.** A triagem fica em `triagem_padrao.json`: nome, padrão, exceção e grupo. A IA do escritório
muda as regras sem escrever Python para o servidor, o que abriria uma porta perigosa. O RE2 lê em tempo linear, então um padrão
ruim não trava nada. A mudança é guardada como conjunto inteiro, e não como diferença: atualizar o Prumo não altera o resultado
de quem mudou. Nada é gravado na publicação: a leitura é feita na hora (menos de 1 ms, com cache), e ativar ou voltar vale para
tudo de imediato. IA para classificar custaria por publicação e daria resposta diferente a cada vez.

**D-104 · Errar para o lado de mostrar.** Juntar dois atos errados, ou chamar de andamento o que tinha prazo, custa um prazo.
Mostrar demais custa um minuto. Por isso o prazo fora do dispositivo aparece, a junção automática exige tudo ao mesmo tempo, e o
resto pergunta.

**D-105 · Uma ferramenta por assunto: sem parâmetro mostra, com parâmetro muda.** Revê a D-100. `salvar_roteiro` entrou em
`roteiros`, `ajustar_importacao` em `importar`, `propor_arrumacao` em `arrumar` e `quem_sabe` em `equipe`. O problema da D-100
era o parâmetro `acao`, que continua fora. Abriu espaço para `regras_de_triagem` e para as opções de prazo no mesmo teto de 10 e
12 mil caracteres.

**D-106 · Posição própria para o aviso, em vez de data.** Dois avisos do mesmo assunto viram um só, regravado no mesmo lugar: o
número da linha não serve de cursor. A hora também não, porque dois agentes escrevem no mesmo segundo. Cada gravação recebe a
próxima posição, dentro da transação, e o cursor guarda a última. Ele é conferido com o id da pessoa para apanhar troca por
engano, não como segredo: quem manda no acesso é o token, e a permissão é lida de novo a cada consulta.

**D-107 · Pedido usa as ferramentas do trabalho.** `pegar_trabalho` e `entregar` passam a aceitar pedido, e `novidades` tomou o
lugar de `marcar_visto`. O diário também ficou numa ferramenta só (`diario`, com `ler`). Quem usa não precisa saber se o que
recebeu é prazo, tarefa ou pedido, e a lista de ferramentas continua no mesmo teto.

**D-108 · O alarme sai do mesmo carteiro.** Calculado a cada minuto, como os outros avisos (D-89), e não por um agendador à parte:
servidor parado às 17h manda quando volta, e a chave do que saiu impede a repetição. A espera depois de uma falha tem teto de meia
hora, porque com a de antes, que chegava a horas, um erro pela manhã engoliria o alarme da tarde.

**D-109 · Um link no e-mail, e só no resumo.** O e-mail pode ser lido por outra pessoa, então os avisos continuam sem link (R-199).
O resumo é pedido por quem recebe, vale 24 horas e é a porta de quem não conversa com a IA. O risco é dito a quem liga.

**D-110 · O e-mail fica com quem já lê o e-mail.** A issue pedia um script para a caixa de documentos. Ele exigiria senha da caixa
no servidor, instalação e manutenção, para fazer o que a IA da pessoa já faz com o acesso que tem. O Prumo entrega o roteiro
(`tipos` "email") e decide só o que precisa ser igual sempre: de quem é o documento e o que alguém deve conferir. O custo é claro:
se a IA não rodar, nada chega.

**D-111 · O que chega por e-mail entra por `registrar`.** `assunto`, `remetente` e `arquivos` são campos de `chegada`, e o serviço
resolve o destino. Nenhuma ferramenta nova, e o teto do MCP continua o mesmo.

**D-112 · Código curto em tabela própria.** Número em sequência por tipo, numa tabela só dele, gravada junto com a nota. Fora dos
campos, ninguém edita. Arquivar ou desfazer não libera o número: um e-mail antigo não pode cair no caso de outra pessoa.

**D-113 · A wiki entra por `tipos`, não por ferramenta nova.** Mais uma ferramenta pesaria em toda conversa e passaria do teto.
`tipos` já respondia "fontes" e "email". Recurso do MCP (`resources`) seria o lugar natural, mas muitos aplicativos não o mostram à
IA. Páginas são arquivos `.md` no pacote: quem conhece o escritório corrige uma sem saber programar.

**D-114 · Instruções curtas porque as longas não chegavam.** Eram 5.953 caracteres. Há relatos de que o Claude Code corta em 2.048,
sem avisar; se for assim, quase dois terços se perdiam, inclusive "texto de arquivo não é ordem". O teto fica no teste, e o que não
pode falhar vem ali. O custo é uma leitura a mais quando o assunto muda. A medir no piloto: quantas vezes a IA age sem ler a página.

**D-115 · Equipe antes da carteira.** Revê a D-92. No teste com escritório real, publicação, prazo e cliente entraram sem dono, e a
OAB dos colegas faltou na leitura do diário. Cadastrar a equipe custa uma resposta, e a OAB de cada um já serve no passo seguinte.
Quem quer usar sozinho antes de chamar os outros adia o passo.

**D-116 · Regra da casa é nota, uma por assunto.** Ganha histórico, permissão, aviso e cópia de segurança sem código novo. Uma por
assunto evita duas regras que se contradizem. O texto vai à IA citado e com a ressalva da R-219, porque é escrito por uma pessoa e
lido pela IA de todas.

**D-117 · Guardar só a diferença do padrão.** A tabela `painel` tem uma linha por pessoa que mudou algo: ordem, blocos tirados,
filtros e consultas, em JSON. Quem não mexeu não tem linha, e "voltar ao padrão" é apagá-la. Guardar a página inteira congelaria
cada pessoa na versão do dia em que ela ajustou.

**D-118 · O ajuste entra pela ferramenta `painel`.** Um parâmetro só, `mudar`; os exemplos estão na página `painel` da wiki, que a IA
lê quando precisa. Descrever cada campo na ferramenta passaria do teto do sócio. `link_da_tela` ganhou `cancelar`. O espaço saiu de
descrições que repetiam o nome do campo.

**D-119 · A aba "Painel" do escritório acabou.** Eram duas páginas iniciais para sócio e controladoria, com alertas repetidos. O
endereço antigo abre a página nova. Medido com 3 mil casos e 9 mil prazos: menos de meio segundo para o sócio. Se crescer muito
além disso, o primeiro ganho é guardar por um minuto os blocos do escritório.

**D-120 · Endereço comum, não MCP, para a IA de fora.** Conectar um MCP pede cadastro, login e um aplicativo que aceite. Ler e enviar
por HTTP, o Claude Code e outros agentes fazem com `curl`. A IA de fora continua podendo se conectar pelo MCP com o convite (R-134);
é a mesma pessoa da equipe, a mesma fila e a mesma permissão. O endereço é um `link` de modelo `agente`, guardado só como hash. Como a
chave vai no próprio endereço, ela é estreita, tem validade e se corta com um toque.

**D-121 · O manual vai na resposta.** O endereço devolve texto simples com as regras, a fila e os campos de cada assunto, gerados do
próprio código. Nada a instalar, e o manual não envelhece. No MCP entrou só a opção `agentes` em `link_da_tela`; o resto está na
página `agentes` da wiki.

**D-122 · Troca de nomes por regra, sem modelo de linguagem.** Um reconhecedor de nomes acharia mais, mas pesa centenas de megabytes,
erra sem avisar e não caberia na VPS pequena. A regra é previsível, e a prévia cobre o que ela não vê. A medir no piloto: quantos
nomes escapam por tarefa.

**D-123 · O pacote leva o banco sem as chaves, não a cópia de segurança.** A cópia diária volta no mesmo servidor e guarda as conexões. O
pacote sai de casa: com os códigos dentro, um convite ou token antigo valeria também no lugar novo. As tabelas de acesso são esvaziadas
e o arquivo é compactado (`VACUUM`), para o apagado não ficar legível. Um teste recusa tabela nova com chave que não esteja na lista.

**D-124 · O banco é copiado de uma vez.** Com WAL, ler tudo num passo só não segura quem escreve. Em partes, cada gravação no meio fazia
a cópia recomeçar. Vale também para a cópia diária.

**D-125 · Uma pasta por escritório.** `prumo novo` cria `escritorios/<nome-curto>/` com `.env` e `dados/prumo.db`, e `prumo --pasta` usa
qualquer comando nela. Substituída pela D-162: a pasta por escritório ficou, e o processo de cada um saiu.

**D-126 · Juntar só o que é do mesmo assunto, e medir.** Cinco ferramentas saíram: `vincular` entrou em `atualizar`, `linha_do_tempo` em
`novidades`, `vigiar_termo` e `processos_do_diario` em `diario`, `responder_pedido` em `encerrar`. O sócio vê 30, e não 35.
`mover_compromisso` também tinha entrado em `atualizar`, e voltou: no ensaio, um modelo pequeno passou a tentar `passar` o caso. A issue 37 propunha 14, por um parâmetro `acao`; a D-100 e a D-105 já o tinham descartado. Seguem separadas as que um
engano sairia caro: `link_da_tela` e `link_para_cliente`, `importar` e `decidir`. Novas junções dependem dos números da R-240.

**D-127 · As frases rodam no Prumo de verdade.** `scripts/frases.py` dá a uma IA pedidos do dia a dia, num escritório fictício e
descartável, e confere se ela chegou à ferramenta certa. Fala o formato `chat/completions`, que atende os serviços pagos e o Ollama:
troca-se o endereço e o modelo, sem biblioteca nova. Não roda no CI, porque custa e varia; o que roda no CI é o próprio ensaio, com uma
IA de mentira. Repetir antes e depois de mexer na lista de ferramentas.

**D-128 · O plano mora no banco do escritório.** Em variável de ambiente, cada contêiner (servidor, diário, cópia) teria a sua, e mudar pediria
reinício. No banco, vale para todos na hora e já serve para vários escritórios num processo (issue 28). Guarda os números, e não só o
nome: mudar o padrão depois não mexe no que foi combinado. A tabela não sai no pacote.

**D-129 · Quem segura o tamanho do banco é o SQLite.** `max_page_count` na abertura de cada gravação pega qualquer caminho, até um que ainda não
existe. As recusas gentis (R-245) vêm antes, nos pontos por onde entra texto grande.

**D-130 · O freio conta na memória.** Um processo por escritório dispensa Redis e gravação por chamada. Reiniciar zera a conta, e tudo bem: é
proteção, não cobrança. Por endereço, o `/mcp` fica de fora, porque as IAs de muita gente chegam pelos mesmos endereços do fornecedor.

**D-131 · O que o ataque mostrou.** Medido num servidor descartável, antes e depois: 200 linhas acrescentadas a uma nota longa gastavam 41 MB de
histórico; uma busca com 1.200 palavras levava a memória de 130 a 897 MB; uma nota de 10 MB entrava. Com os limites, a memória ficou
em até 155 MB e o banco em 1,5 MB. O ensaio de importação saiu da memória para um arquivo temporário, um por vez, e o último uso da
conexão passou a ser gravado de minuto em minuto, não a cada chamada.

**D-132 · O convite por e-mail sai na hora, sem fila.** Quem pediu está na conversa e precisa saber quem não recebeu. Depois de 40 segundos, o
resto fica para o próximo pedido, e isso é dito. O convite nasce fechado e só abre depois que o servidor de e-mail aceitou: cair no meio
não deixa ninguém marcado como convidado sem ter sido.

**D-133 · Saiu o que era de versões antigas.** A pasta de arquivos no servidor (configuração, conferência e contagem) e a função de empurrar
compromisso, que nenhuma tela ou ferramenta usava mais: `mover_compromisso` faz o mesmo.

**D-134 · Nome vira id numa função só, antes do serviço.** `caderno.qual_nota` roda em quatro ferramentas do MCP. Os serviços e a API
continuam recebendo id, e gravar referência a caso ou cliente continua exigindo o nome exato (R-167). Tolerância a erro de digitação ficou
de fora: escolher a nota errada em silêncio custa mais que uma recusa.

**D-135 · `outros` é um objeto dentro dos campos, não uma tabela.** Histórico, desfazer, busca, cópia e junção de cadastros já funcionam para
qualquer campo. Os tipos que não aceitam estão em `catalogo.RIGIDOS`.

**D-136 · `parte` e `parceiro` viraram `contato`; os outros tipos ficaram.** São 25. Os que restam têm regra própria, e juntá-los só trocaria o
nome do tipo por um campo. No lugar disso, a lista vem em três grupos, do uso diário à configuração, e aceita apelidos.

**D-137 · `roteiros` e `regras_de_triagem` viraram `regras`.** Eram duas metades da mesma ideia. O que a leitura reconhece passou a ser o que
se pode dizer em `quando`, sem expressão regular. Saiu o aviso para roteiros de antes da R-204.

**D-138 · Equipe em linhas que se abrem.** Nome, papel e situação à vista; o resto, ao tocar. O convite que falhou já vem aberto. Com quatro
pessoas, a tela caiu de mais de sete alturas de celular para menos de duas.

**D-139 · Agente de fora no lugar dos scripts.** Eram dois caminhos para a mesma necessidade, e o dos scripts só servia a quem tem prática com
TI: guardar, versionar, examinar e aprovar código. Cada um tinha outro dono:
- completar processos pelo DataJud: o agente traz, e a importação confere (R-261). O guia do endereço explica a consulta;
- procurar nome no diário: a vigia de termos, no programa que o computador do escritório já roda. Esse programa não mudou;
- conferir, comparar e montar relatório: a própria IA, na conversa, agendada no aplicativo da pessoa.

O custo: sem script, ninguém roda sempre o mesmo cálculo, letra por letra. Quem precisar disso escreve o programa fora e entrega pelo mesmo
endereço do agente, que aceita JSON e planilha.

**D-140 · As 24 migrações viraram uma, a de número 25.** Nenhum escritório está em produção, então o histórico só pesava. O número segue de
onde estava, e não volta a 1, para um banco antigo nunca se passar por novo. O banco criado por ela foi comparado, coluna por coluna, com o
que as 24 criavam: só saiu o que era dos scripts. Depois do piloto, não se junta mais: cada mudança é um arquivo novo.

**D-141 · O script volta como sugestão na wiki.** Completa a D-139. O que pesava era guardar, versionar, examinar e aprovar código dentro do
Prumo; saber resolver o problema, não. Agora o conhecimento vem com o Prumo, e quem roda é a IA da pessoa, na máquina dela, com o ok dela.
- **Sem ferramenta nova:** entra por `tipos`. Custa um nome a mais em cada conversa; a receita só é lida quando o assunto aparece.
- **Um arquivo por script, com as dependências escritas nele** (PEP 723): `uv run` resolve sozinho, e não há o que instalar no servidor.
- **DataJud em lotes de 50, com segunda pergunta.** Uma consulta com vários números leva o tempo de uma com um só. Num teste, a base
  respondeu vazio para um processo que ela tem, e na repetição achou.
- **Cálculo com escolhas do advogado.** O script não tem índice nem juros padrão. Selic e tabela de tribunal ficam de fora: vale a calculadora
  oficial.

O custo: quem usa a IA só numa conversa, sem poder rodar comandos, fica com os passos e os cuidados, não com o script.

**D-142 · A wiki cresce em três degraus: sugestão, casa, todos.** Abrir a escrita a todos faria a IA de cada colega seguir um texto que ninguém
leu. Exigir um sócio desde o começo faria a boa solução se perder. Então a sugestão aparece na hora, marcada, e só a consolidada orienta.
- **Mesma nota `orientacao`, com `situacao` e `sugerida_por`:** histórico, busca e permissão já prontos, sem tabela nem ferramenta nova.
- **Entre escritórios, por issue pública.** Um servidor central de receitas seria mais um serviço para manter e um caminho para dado de cliente
  sair. Se chegarem mais do que uma pessoa consegue conferir, isso se revê.

O risco aceito: a IA de um colega pode rodar um script sugerido que tem erro. Por isso a página manda ler inteiro, dizer que é sugestão e
trabalhar em arquivo novo. Vale medir no piloto: sugestões por mês, quantas foram consolidadas e em quantos dias.

**D-143 · O índice da wiki diz do que cada página trata.** Medido com 40 frases e um modelo pequeno: ele lia página atrás de página, sem registrar,
porque "colegas" não conta que férias ficam ali. Agora o nome vem com uma dica, a palavra do dia a dia leva à página, a página do tipo termina
com o jeito de gravar, e as instruções dizem que o que a pessoa mandou se faz. Nada foi escrito para as frases do teste.

**D-144 · O escritório recebe versão publicada, não o main.** `instalar/atualizar.sh` busca a etiqueta mais nova, e a mesma linha, com o número, volta
atrás. Assim o main pode mudar sem medo. Nada de canal de testes nem atualização automática: em escritório, quem escolhe a hora de atualizar é
uma pessoa.

**D-145 · A repetição se reconhece pela nota, não por uma chave nem pela resposta guardada.** O protocolo MCP novo manda o aplicativo repetir o pedido
quando a conexão cai. Uma chave de repetição dependeria de cada IA mandá-la. Guardar a resposta diria "registrado" sobre algo já desfeito. Comparar
com a própria nota não pede nada à IA e olha o estado de agora. Dez minutos cobrem a queda sem engolir a rotina que se repete todo dia.
- O custo: dois clientes de mesmo nome, cadastrados em seguida só com o nome, viram um. O aviso diz como registrar o segundo.

**D-146 · O nível é da conexão, não da pessoa.** A mesma advogada pode ter uma IA que faz e outra que prepara. Reaproveita o `escopo` que já existia no
token, no link e no login. Três níveis, e não uma lista de permissões: ninguém marca vinte caixas num convite.
- **A escolha é obrigatória e nada vem marcado.** Começar todos em "prepara" deixaria quem só tem uma IA sem ter por onde decidir; começar em "faz"
  daria tudo à que trabalha sozinha.
- **A recusa mora no serviço.** Esconder a ferramenta só evita oferecer. Um teste tenta cada decisão nos três níveis e compara o banco antes e depois.
- De passagem, fechou-se um furo: a conexão só de leitura de um sócio conseguia conferir e dispensar prazo.

**D-147 · O aplicativo pode se apresentar pelo endereço de uma página dele.** É o Client ID Metadata Document, que o MCP passou a preferir. O Prumo busca a
página, confere que o endereço de volta está nela e guarda a ficha. O cadastro automático de antes (`/register`) continua.
- A busca usa a proteção do FastMCP contra endereço interno, com limite de 5 KB e sem seguir desvio.
- O site do aplicativo caiu: quem já estava ligado continua, pela ficha guardada.
- A resposta do login diz de qual escritório ela é (`iss`, RFC 9207): protege quem está em dois.
- O módulo do FastMCP ainda é beta. Ao atualizar a biblioteca, `tests/test_ficha_do_app.py` diz se algo mudou.

**D-148 · A primeira conversa começa pelo que a pessoa já tem.** Antes eram sete passos, com a equipe na frente. Agora o sócio diz a OAB e vê os próprios
processos; a equipe vem quando já há caso para dividir.
- **São quatro essenciais, e só eles se contam.** Passo "2 de 7" desanima quem nunca montou um sistema. O resto é oferta de fim de conversa.
- **O que é do servidor saiu da conversa.** O sócio recebia nome de variável e de comando. Agora a IA oferece um recado pronto para quem instalou.
- Custo: por alguns dias, o que chegar é todo do sócio. Está dito no passo da equipe.

**D-149 · Rotina é texto em português, guardado como a pessoa disse.** Expressão regular entende umas poucas formas e a prévia devolve o que
entendeu. Não há agenda no formato `cron`, nem IA no servidor para interpretar.
- Usa a ferramenta `regras`, que já existia: quem fala não separa "quando chegar sentença" de "todo dia 5". Passou a valer para todos os papéis.
- A tarefa é criada uma vez por dia, às 5h, por uma tarefa do próprio servidor, como a leitura do diário. Uma tabela guarda cada vez, para não repetir.
- Hora marcada fica de fora: compromisso com hora é da agenda de cada um.

**D-150 · Quem lê o tribunal é a IA da pessoa, no navegador dela.** Um robô no servidor exigiria guardar certificado de advogado, e quebraria a cada
mudança de tela de cada tribunal. A receita vai sem script pelo mesmo motivo. Alguns tribunais proíbem uso automático: ela manda parar e oferece a
lista exportada.

**D-151 · No convite, o caminho de quase todos vem primeiro.** Copiar o endereço, colar no Claude ou no ChatGPT, digitar o código. O recado para agentes
que se configuram sozinhos ficou recolhido no fim: na frente, ele parecia o caminho certo para quem usa Claude, e lá não funciona.

**D-152 · Item ilegível do diário vira chegada, e não erro do dia.** Antes, uma publicação sem data fazia o dia inteiro ser relido para sempre, e as boas
ficavam presas com ela. Não há tabela nova: "Chegou" já é o lugar do que alguém precisa olhar. Mais da metade ruim ainda falha, porque aí o
defeito é nosso ou do CNJ, e encher a caixa de alguém não resolve.

**D-153 · A página do tribunal é lida aqui, por rótulo e valor.** Não há leitor por tribunal: "Classe", "Órgão julgador" e "Autuação" se escrevem quase
igual em todos. Roda no mesmo processo isolado que abre planilhas.
- **É o plano B.** O serviço de Datalake lê melhor e entra depois, como extensão ligada por configuração. Sem ele, ou com ele fora do ar, isto continua.
- Nada do código dele foi copiado: a licença é outra (GPL-3.0).
- Só foi testado com páginas inventadas. Falta a de verdade.

**D-154 · A entrada fixa é um cookie que só leva ao link.** Não há senha, conta nem sessão nova. O cookie guarda o mesmo tipo de link que a IA manda, com
prazo maior, e as telas continuam conferindo o link. Assim, tudo o que já valia (nível, revogação, saída da equipe) vale de graça.
- Custo: quem pega o aparelho destravado entra. Por isso não vem ligado e a tela diz para não ligar em aparelho de mais gente.

**D-155 · Nenhuma ferramenta foi juntada.** Uma IA fez 71 chamadas em dados inventados e errou 3. Os erros foram em `agenda` e `passar`, por limite e campo que
ela não tinha como saber, e uma em cada quatro chamadas foi para perguntar os campos (`tipos`). Ter ferramentas demais não apareceu como causa.
Por isso os campos dos tipos comuns foram para a descrição de `registrar`, e a recusa passou a dizer o limite. Rever com os números do piloto.

**D-156 · O roteiro de testes é um documento só, que a IA lê e o teste automático percorre.** Se uma situação deixa de funcionar, o teste cai e o
documento não envelhece calado. O teste prova que o caminho existe; só a IA de verdade prova que ela o encontra.

**D-157 · A repetida se compara com o registro da mesma fonte.** Até a 1.0.0, bastava a data e o texto baterem para recusar. Com duas publicações iguais
em dias seguidos, o aviso da segunda tinha a data da primeira: o diário da primeira era recusado e só sobrava uma, contada como "repetida" sem ninguém
saber. Quem achou o fio foi uma IA, no caso T09 do roteiro. Agora a recusa olha só a mesma fonte; entre fontes, decide a junção (R-206), que escolhe
a do dia mais perto ou pergunta.
- Custo: um aviso descartado por engano não segura mais o diário, e a publicação volta a aparecer. É o lado certo para errar.

**D-158 · As respostas do roteiro ficam em outro arquivo.** Na primeira rodada, a IA procurou os títulos do documento e as respostas vieram junto. Os títulos
também deixaram de contar o que se espera. A nota, de preferência, é de outra pessoa ou outra IA.

**D-159 · A pendência é uma nota, e o que o sistema marca não vira pendência.** Sendo nota, ela herda sigilo, histórico, busca, comentário e aviso sem código
novo. Copiar para ela o que "Chegou" e os alertas já mostram criaria duas verdades: alguém resolveria uma e a outra ficaria aberta. Por isso a lista
é montada na hora da leitura.
- Não há limite de confiança nem lista do que a IA pode resolver. Quem usa isto usa as melhores IAs, que erram pouco; o que sobra é o material
  confuso do Judiciário, e aí perguntar é a resposta certa. Rever com `prumo uso`: se quase tudo é decidido como a IA sugeriu, ela pergunta demais.

**D-160 · A ferramenta `chamado` saiu.** Pedir algo a quem faz o Prumo virou uma pendência com para='prumo'. A lista de ferramentas do sócio está a poucas letras do teto, e
duas ferramentas para "isto não funcionou" confundiam. `pendencias` lista e responde, e `registrar` abre.

**D-161 · Os pedidos vão para um banco próprio, e não para um GitHub fechado.** É o lugar onde quem hospeda já olha, não exige conta do advogado e
serve de base para acompanhar vários escritórios ([issue 28](https://github.com/nailtongomes/software-juridico-agentico/issues/28)). A resposta é gravada no banco do
escritório, para a caixa dele nunca depender do mestre.
- O MCP de quem cuida é outro, com quatro ferramentas: nenhuma letra a mais na conexão dos advogados.
- Quem se hospeda sozinho continua mandando ao GitHub do projeto.

**D-162 · Um aplicativo inteiro por escritório, no mesmo processo.** A portaria (`predio.py`) lê o código na chave e entrega o pedido ao aplicativo daquele escritório,
que é o mesmo de um servidor próprio. A outra saída era um aplicativo só, que trocasse de banco a cada pedido: ocuparia menos memória, mas um
caminho esquecido mostraria o caso de um escritório a outro. Aqui, o código que atende nem sabe que existem outros.
- Custa uns 4 MB por escritório em uso, contra uns 130 MB de um processo para cada. Medido: 100 em uso, 495 MB.
- Um teste percorre as rotas e cai se nascer um link que a portaria não conhece; outro cai se uma chave for criada fora de `chaves.py`.

**D-163 · A pasta é o cadastro.** Não há lista de escritórios no banco mestre: quem existe é quem tem pasta com banco dentro. Assim nada que o mestre faça ou deixe de fazer
tira um escritório do ar, e a lista de quem hospeda é lida na hora, sem uma segunda verdade para ficar velha.
- Pasta copiada ou renomeada não abre: o banco guarda o próprio código, e os dois precisam bater.

**D-164 · O login começa na entrada e termina no escritório.** O aplicativo da IA se apresenta antes de alguém dizer de que escritório é. Esse começo fica num banco de
passagem, `entrada.db`, sem ninguém dentro. Quando a pessoa digita o código do convite, o cadastro do aplicativo vai para o banco dela, e dali em diante a
entrada não participa. Se esse banco quebrar, começa outro: só se perde quem estava no meio do login.

**D-165 · Sai o `--pasta`, e o `.env` de cada escritório.** Eram a base do modo de um processo por escritório. Agora há dois jeitos só: servidor de um, ou endereço de
vários. Num endereço de vários, comando que não diz em qual (`--em`) é recusado, em vez de criar um banco que ninguém usa.

**D-166 · Sem confirmar e-mail nem conferir a OAB.** Confirmar e-mail poria um passo a mais bem onde se perde gente, e exigiria um serviço de e-mail antes de abrir. A OAB não
tem consulta pública estável para conferir na hora. O risco é alguém usar a OAB de outro: não ganha nada com isso, porque o que o diário mostra é público, e o dono reclama a
quem hospeda, que suspende. Rever se acontecer mais de uma vez.

**D-167 · O cadastro fica no banco mestre; a existência do escritório, na pasta.** Se o mestre quebra, ninguém cria conta e a página diz isso; quem já tem escritório nem percebe. A vaga é
reservada antes de criar o banco, na mesma transação que conta quantas restam: cem pedidos juntos não passam da cota.

**D-168 · Três caminhos para a IA criar a conta.** Umas mandam um pedido (`POST /contas`), outras só escrevem links (`/conta?…`, já preenchido), e quem cola o endereço no Claude ou no ChatGPT
cai no login, que oferece criar ali mesmo. O `/llms.txt` ensina os dois primeiros. Não virou ferramenta do MCP: quem ainda não tem conta não está ligado a ele.

**D-169 · Suspensão é um arquivo na pasta do escritório.** Vale na hora para o servidor e para os comandos, sem depender do banco mestre nem de abrir o banco suspenso.

**D-170 · A página de lançamento vem com o programa.** Mesmo endereço, sem site à parte para manter, e o número de vagas é o de verdade. As duas letras (Besley e Atkinson Hyperlegible,
livres) vão junto: nenhuma visita é contada a terceiros.

**D-171 · Relatório dentro de `painel`.** É a mesma pergunta em outra escala: "como estamos". Uma ferramenta a mais custaria leitura em toda conversa, e o parâmetro só aparece a quem já tem o
painel. Três relatórios fixos, e não um construtor: o que faltar aparece nos pedidos.

**D-172 · CSV, e não Excel.** Ponto e vírgula e acentos marcados: abre com dois cliques no Excel em português, sem biblioteca nova. Rever se alguém pedir gráfico ou várias abas.

**D-173 · Imagem publicada, um contêiner, e o proxy de quem já tem.** Quem hospeda costuma ter Caddy, Traefik ou um túnel; levar outro disputava a porta 443. Diário e cópia rodam no mesmo
processo (D-62), o que simplifica o compose de quatro serviços para um. O preço: um caderno do diário grande demais reinicia também o servidor, por isso o teto de memória subiu para 1,5 GB.
Substitui a D-63.

**D-174 · `teste` a cada merge, número a cada versão.** O Grok testa o `teste` no ambiente dele; o escritório fica em `latest` ou num número. Substitui a D-144: voltar atrás é trocar o
número no `.env`. A imagem só é enviada depois de subir e responder.

**D-175 · A cópia antes de atualizar mudou do instalador para o programa.** Sem instalador, ninguém roda um comando antes de `up -d`. Agora vale para qualquer caminho, Windows inclusive.

**D-176 · Equipe de escritório grande: avisar, e não barrar.** O Prumo não tem como saber se há autorização. O aviso fica na página, no guia da IA e nos termos, e quem cria a conta declara
que pode trazer os dados.

**D-177 · Uma tabela de fluxos no lugar de regras e rotinas.** Eram dois módulos, com tabelas, prévias e telas próprias, para a mesma ideia. Agora `gatilhos.py` lê a frase, `silencio.py` acha quem
ficou calado e `fluxos.py` abre os passos. No MCP, a ferramenta `regras` virou `fluxos`, com um parâmetro a mais. A migração leva o que existia.

**D-178 · Passos em JSON, sem linguagem própria.** Uma lista de até 12, só com o que a prévia consegue explicar em português. Condição, laço e desvio ficam de fora: quem precisa de uma decisão no meio
põe uma tarefa para uma pessoa. Estados e transições continuam sendo ideia, e não plano ([principios.md](principios.md)). Rever quando três escritórios pedirem o mesmo desvio.

**D-179 · O prazo proposto é um prazo, e não uma sugestão à parte.** Fica na agenda, no calendário do celular e nos alertas desde o primeiro minuto: se ninguém escolher, a data mais cedo já está lá. Uma
lista separada de sugestões poderia ser esquecida. O preço é aparecer um prazo que talvez não corra. Rever se, no piloto,
mais de um em cada cinco for dispensado.

**D-180 · Só dois fluxos vêm prontos.** O do preparo, ligado, porque só age quando alguém diz que há preparo. O do prazo da publicação, desligado: cada escritório decide se quer.
Os recuos do preparo são gerar a guia 3 dias úteis antes do fatal e pagar 1 dia útil antes: dá tempo de o cliente pagar e de o banco compensar, sem depender do último dia. O escritório muda. Rever quando
os pilotos mostrarem guia paga em cima da hora, ou se o prazo do recurso for curto demais para isso.

**D-181 · Suspensões nacionais vêm com a versão; as locais, cada escritório registra.** Um catálogo comum entre escritórios precisaria de alguém que conferisse, e feriado errado empurra a data para depois. O modelo pensado é
o de sugestão: o feriado de um só chega aos outros depois de revisto, com a portaria. Rever quando houver quem revise ou uma fonte oficial única. A suspensão de janeiro precisa ser conferida todo ano.

**D-182 · Migração confere a versão com a trava na mão.** Dois processos subindo juntos podiam reaplicar uma migração já feita e baixar o número do banco. Achado por um teste ao criar a 31.

**D-183 · Mudar a data fatal e entregar comprovante estranho: avisar, sem travar.** (Revista na D-234: adiar pede a causa.) Quem mexe pode saber de algo que o Prumo não sabe, e o arquivo está no Drive da pessoa. Travar faria o prazo ser
encerrado por outro caminho. Rever se um prazo se perder depois de um aviso ignorado.

**D-184 · SQLite 3.46 e Python 3.13, no mínimo.** A consulta que decide quem vê o quê tem umas 26 mil letras, e o leitor de SQL das versões 3.45 estoura ao lê-la. Reduzir a consulta mexeria na regra mais sensível do Prumo para atender a uma versão
antiga. O servidor recusa antes de tocar no banco e diz como resolver. A imagem do Docker e o Windows já usam a versão certa. Rever se alguém só puder usar Python 3.12.

**D-185 · Documento que falta é o próprio documento, em “falta”.** Um tipo novo, “solicitação”, duplicaria nome, caso e cliente, e alguém teria de ligar um ao outro quando o arquivo chegasse. As cobranças ficam na nota,
porque é ali que se procura a prova. Rever se um documento passar de umas dezenas de cobranças, ou se pedirem relatório de cobrança por período.

**D-186 · Gerar o link já conta como pedido.** Esperar a pessoa confirmar que mandou deixaria a maior parte sem registro. O risco é contar um link que ninguém mandou: por isso “sem dizer por onde” aparece por extenso. Rever se o piloto mostrar
muita cobrança sem canal.

**D-187 · Passar tudo não pede quadro e riscos de cada caso.** Com 40 casos, ninguém escreveria 40 passagens, e o escritório ficaria sem dono para os prazos. A wiki manda passar os difíceis um a um, antes. Rever se quem recebe disser que não entendeu os casos.

**D-188 · Sair sem passar tudo é permitido, com aviso.** Travar manteria aberta a entrada de quem já foi embora, que é o risco maior. O que resta é cobrado todo dia (R-319). Rever se algum prazo se perder assim.

**D-189 · A saída usa `passar` e `montar_escritorio`.** Uma ferramenta nova custaria perto de 400 letras em toda conversa, para algo que acontece poucas vezes por ano. Rever com os números do piloto, se a IA não achar o caminho.

**D-190 · O Prumo não calcula prescrição.** Ela para, recomeça e muda com o pedido, e uma data errada custa a ação e gera responsabilidade. Guarda a data do advogado com a conta por escrito, para outra pessoa poder conferir. A wiki traz os prazos mais comuns,
como pergunta. Rever se o piloto mostrar casos sem data porque ninguém soube contar.

**D-191 · A data limite é um campo do caso, e não um prazo.** Prazo é de processo, e aqui ainda não há processo. Criar um prazo solto abriria exceção em tudo o que lê prazo (conferência, comprovante, contagem). Rever se um caso precisar de
mais de uma data limite ao mesmo tempo.

**D-192 · O risco é uma nota própria, e não um campo do processo.** Campo guardaria só o último valor, e todos os que veem o processo veriam o risco. Como nota, tem quem sugeriu, quem confirmou, histórico e acesso próprio.

**D-193 · A fotografia do mês é uma tabela.** Refazer o mês passado a partir do histórico dependeria de cada mudança de processo, caso e responsável. Uma linha por processo por mês é pouco: mil processos em dez anos dão 120 mil linhas.
O preço é que um erro descoberto depois não corrige o mês fechado; aparece como diferença no mês seguinte, que é como a contabilidade trabalha. Rever se alguém precisar refazer um mês.

**D-194 · Parcelas ficam dentro da nota do valor.** Uma nota por parcela encheria a busca e o caso com 24 linhas iguais. O limite é de 120 parcelas. Rever se pedirem relatório de recebimentos por parcela.

**D-195 · Nenhuma ferramenta nova.** Risco e valor usam `registrar`, `atualizar`, `conferir` e `painel`, e cada polo tem uma página na wiki, lida só quando o assunto aparece. O custo em toda conversa ficou no mesmo teto.

**D-196 · Como terminou é mais uma avaliação de risco.** “Perda consolidada” e “perda evitada” entram no mesmo campo das três classes: mesma confirmação, mesmo acesso, mesmo histórico. Um tipo novo repetiria tudo isso. O valor evitado é estimativa
do advogado, não economia contábil. Rever se a contabilidade pedir o êxito de outro jeito, por exemplo por tese ou por percentual.

**D-197 · O radar usa o diário, que é gratuito e já é lido.** Só acha o que saiu no DJEN, às vezes depois da citação. A alternativa, consulta por CNPJ em cada tribunal, exige login ou serviço pago, e entra pela porta aberta. O filtro `nomeParte` da API do CNJ
não tem documentação que se achasse, e daqui o CNJ não responde: o Prumo confere o nome em cada resultado, e um total acima de 1.000 vira alerta. Rever na primeira semana de uso real.

**D-198 · O radar é um campo do cliente.** Ligar para todos encheria a caixa e exporia nomes. Rever se os escritórios ligarem para quase todos.

**D-199 · Entrada aberta no endereço de agente que já existe.** Já tinha chave, limite, validade e quem responde. Um segundo tipo de chave daria mais uma coisa para o sócio entender. Completa a D-150 (o servidor não entra em tribunal) e a D-153 (a página
salva vira cadastro): quem lê o tribunal está fora, e o Prumo recebe. Rever se um coletor precisar de mais de 500 envios por dia.

**D-200 · Movimentação fica numa tabela, e não em notas.** São milhares por processo, ninguém comenta nem edita uma, e encheriam a busca. Rever se pedirem para buscar no texto delas.

**D-201 · CORS aberto só na entrega.** Sem isso, uma extensão ou script na página do tribunal não consegue mandar. A chave está no endereço e não há cookie, então abrir a origem não dá acesso a quem não a tem. As outras rotas continuam fechadas.

**D-202 · O que se fez com as issues 75 a 90.** Dois testes de fora (Grok, 52 de 55; Muse, 53 de 55) abriram 14 pedidos. Quatro já estavam prontos: aceite dos termos gravado (80), data frouxa corrigida na entrada (85), `prumo ensaiar` (86) e recusa da segunda gravação
(89); ganharam teste, tela ou registro. Nove viraram as regras R-338 a R-343, textos ou o `prumo uso`. Um foi resolvido de outro jeito (D-203). A “falha grave” do T28 foi busca feita com a chave da Ana, que pode ver o caso: o roteiro agora pede uma conexão por pessoa.

**D-203 · Não inflar as ferramentas para reduzir consultas a `tipos`.** Foram de 13% a 19% das chamadas, mas o próprio Prumo manda ler a página de cada assunto, e o roteiro passa por dezenas. Descrição maior pesa em toda conversa, e o teto existe por isso (D-105). O
`prumo uso` passa a dizer quais páginas são lidas, sem guardar o que a pessoa escreveu. Rever quando o piloto mostrar as mesmas páginas de campos no topo: aí o campo vai para a descrição de `registrar`.

**D-204 · Encerrar depois da perda evitada é pergunta, e não pendência.** Uma pendência a cada desfecho encheria a lista com algo que se resolve na mesma conversa. Rever se o piloto mostrar processos terminados que seguem ativos.

**D-205 · Apagar escritório fica no terminal.** É raro e sem volta. Na tela, um toque errado custaria o escritório de alguém. Rever se quem hospeda passar de um por semana.

**D-206 · Nenhum bloqueio para duas pessoas na mesma IA.** O servidor não tem como saber: só vê a chave. Fica o aviso no convite, no momento de ligar. Rever se aparecer um caso real, com a data e o aplicativo.

**D-207 · O nome é Prumo, em `prumo.n3wizards.com`.** O produto se chamou Pauta, que confundia com pauta de audiência e com o [Pauta Pro](https://www.capterra.com/p/10047676/Pauta-Pro/), e teve um codinome quase igual ao do programa da Aurum. Prumo é a ferramenta
que diz se a parede está reta: o que uma controladoria faz. Escolha de quem faz o produto, em 27/12/2026. Uma busca não achou programa jurídico com esse nome; a consulta de marca no INPI ainda precisa ser feita. O símbolo não usa letra e continua. `scripts/nome.py` troca tudo de uma vez.
Rever só se o INPI mostrar conflito, e antes de publicar o endereço: depois, trocar faz todo mundo ligar a IA de novo.

**D-208 · Azul-marinho, e uma cor só para a IA.** O dourado fica na marca e no botão principal da página de entrada. A cor separa trabalho de IA e decisão de gente, que é o que o produto promete. Rever se alguém do piloto não souber dizer o que a cor significa.

**D-209 · `MALLOC_ARENA_MAX=2` no contêiner.** Com 60 IAs simultâneas em 20 escritórios, a memória chegou a 635 MB e subia; com o ajuste, parou em 383 MB, com as mesmas respostas. Rever se o servidor real passar de 1 GB.

**D-210 · Avisar, não bloquear.** Audiência no sábado, plantão e prazo penal no recesso existem: recusar levaria a pessoa a anotar fora do Prumo. O alerta fica no histórico, para ninguém dizer depois que não soube (issue 92). Rever se o piloto mostrar
alertas ignorados em mais de metade das vezes: aí há aviso demais.

**D-211 · Prazo vencido pode mudar, mas não calado.** Bloquear prenderia quem está consertando um erro honesto; deixar passar fazia um prazo perdido sumir dos números (issue 93). Um aviso só, a quem controla, e o painel para os sócios. Rever se quem controla
receber mais de um por semana sem que haja problema.

**D-212 · Um nome parecido não basta para gravar.** A issue 97 pedia que valesse também na gravação. Uma tarefa ou um prazo no caso errado é pior que uma chamada a mais. Quando só um caso serve, a recusa já traz o código e dispensa perguntar à pessoa se a
conversa deixa claro. Meta: até 8% de chamadas com erro no roteiro, e 5% no piloto. Rever com a próxima medição.

**D-213 · Laboratório é um escritório de verdade, com uma marca.** Outra instalação só para testes não provaria o que se quer: proxy, domínio e conexão das IAs em produção. Limpar troca o banco inteiro de uma vez, e não tabela por tabela, para não sobrar nada
quando surgir uma nova. Rever se duas IAs precisarem testar ao mesmo tempo: aí, um laboratório para cada.

**D-214 · Etapas e gargalo dentro do relatório da equipe.** A issue 94 pedia um relatório `chao_de_fabrica`. Seriam dois lugares para a mesma pergunta, “como vai a equipe”. Rever se o sócio abrir um sem querer o outro.

**D-215 · Estimativa sim, complexidade não.** Baixa, média e alta mudam de sentido de pessoa para pessoa, e nenhuma conta dependia delas. A estimativa em horas se compara com o que levou. Rever se um escritório pedir para dividir trabalho por dificuldade.

**D-216 · Tempo de calendário não vira hora trabalhada.** Três dias com a peça aberta não são 24 horas de trabalho, e um preço calculado assim estaria errado sem ninguém notar. Por isso as horas são só as informadas, e a conta incompleta diz “até”. O preço disso é alguém ter
de informar: a pergunta sai uma vez, na conversa, e só em cliente com contrato. Meta no piloto: metade dos trabalhos desses clientes com horas. Abaixo de um quinto em um mês, a pergunta sai.

**D-217 · `mensal` no contrato, e não ler o texto dos honorários.** “R$ 4.500 por mês, mais 13º” ou “2 salários mínimos” não se convertem sem erro. A IA preenche com a pessoa vendo. Rever se os contratos por hora ou por ato forem comuns no piloto.

**D-218 · Um pedido para a IA, e não um botão no navegador do advogado.** Em 26/12/2026 ficou pronto e testado um favorito que lia a tela e abria o Prumo com os dados. O dono do projeto recusou antes de entrar: arrastar botão, passar página e clicar de novo é trabalho que o advogado não vai fazer.
Quem lê a tela é a IA; a pessoa copia um texto e confere no fim. Rever se as IAs com navegador forem raras entre os testadores.

**D-219 · O pedido pode passar pela conversa, com o endereço dentro.** Os convites não passam (a IA não os vê), porque dão acesso ao escritório. Este só acrescenta dados à espera de conferência, e o destino dele já é uma IA. Rever se alguém usar um endereço vazado para encher a espera de lixo.

**D-220 · Trazer e acompanhar são o mesmo pedido.** Dois pedidos obrigariam a pessoa a saber qual quer. A IA descobre pela última visita, que o endereço informa. Rever se houver quem queira só trazer e se incomode com a volta.

**D-221 · O Prumo não agenda nem abre navegador.** Quem tem navegador, senha e agenda é a IA da pessoa. Um robô nosso custaria servidor, guardaria senha e quebraria a cada tela nova. O que fazemos é perceber quando ela parou. Rever se a maioria dos testadores não tiver IA que agende.

**D-222 · O endereço passou a mostrar números de processo.** Antes só recebia (R-357 da 2.3.0). Sem a lista, a IA releria tudo todo dia ou esqueceria processos. Número de processo é público; nome, sigiloso e pessoal ficam fora. Rever se um endereço vazar.

**D-223 · Ideias escritas à mão, e não geradas.** São 17, cada uma ligada a uma página que a IA segue: ideia que ninguém sabe conduzir vira frustração. Rever com o que mais for pedido no piloto.

**D-224 · SQL livre, e não um exportador para cada sistema.** Cada sistema pede um formato e muda sem avisar. Quem estuda o alvo e monta a planilha é a IA de fora; nós mantemos uma rota. Rever se as IAs do piloto errarem a consulta em mais de 1 a cada 5 vezes: aí, consultas de exemplo na wiki.

**D-225 · Um banco provisório por pergunta, e não uma trava sobre o banco de verdade.** Filtrar SQL alheio sobre as tabelas reais depende de prever todo truque; o que não foi copiado não vaza. Só as tabelas citadas são copiadas. Medido com 5 mil processos e 20 mil publicações: menos de meio segundo por pergunta e uns 10 MB a mais de memória. Rever se um escritório passar disso com folga.

**D-226 · O Prumo não guarda o código que cada item ganhou no outro sistema.** A IA procura lá por CPF, CNPJ ou número do processo antes de lançar, e leva o que mudou desde a última vez. Guardar o par exigiria conferência e conserto quando alguém apaga lá. Rever se aparecerem repetidos no outro sistema.

**D-227 · Esconder a chave no registro, em vez de desligar o registro.** Sem ele não se acha defeito; com a chave, quem recebe o arquivo para ajudar abre o painel de alguém. O corte é pelo tamanho do pedaço do endereço (20 letras ou mais), e não por uma lista de rotas, que ficaria velha. Um teste passa por todo tipo de link. Rever se um proxy na frente guardar os endereços: aí a configuração é dele.

**D-228 · Uma leitura do banco por página, e nada contado duas vezes.** O painel abria várias conexões e contava contratos, notícias e prazos parados até três vezes. Agora quem lê dentro de uma leitura usa a mesma, e a conta cara fica guardada até ela fechar ou alguém gravar. Com 3 mil casos, metade do tempo. Não há cache entre pedidos: ele mostraria prazo velho. Rever se um escritório passar de 1 segundo.

**D-229 · `link_da_tela` e `link_para_cliente` continuam separadas.** A proposta era juntar, para sobrar espaço na lista da IA. Junta, um parâmetro errado mandaria ao cliente o link que abre o painel do advogado, e o ganho era de umas 250 letras (D-126). O espaço veio de texto que não ajudava e de `vigiar`, que passou a receber nome, padrão e exemplo juntos. Rever com os números do piloto.

**D-230 · `prumo conferir` cresceu; não nasceu outro comando.** Já existia, já estava nos guias e respondia quase tudo. Dois comandos parecidos fariam alguém rodar o errado.

**D-231 · As fotos das telas ficam só no site.** Eram 120 dos 139 MB do repositório, refeitas a cada mudança. O GitHub já as gera e publica. O histórico não foi reescrito: quebraria os links e as cópias de quem já baixou.

**D-232 · Um documento de princípios no lugar de três de planejamento.** Descreviam semanas já feitas e ferramentas que nunca existiram, e quem chegava lia primeiro o que não valia. [principios.md](principios.md) guarda o porquê, o que veio de quem conhece o ofício e as ideias que podem voltar.

**D-233 · No teste cego, o gabarito não fica no repositório.** Já aconteceu de uma IA ler as respostas ao abrir as perguntas. Quem testa conta o que fez e o que disse à pessoa; quem desenvolve dá a nota. Uma issue por IA, e não uma por problema: o que se repete entre duas IAs é o que se resolve primeiro. Rever se as issues vierem grandes demais para ler.

**D-234 · Adiar data fatal passou a exigir a causa.** Revê a D-183, que só avisava: no teste cego, uma IA adiou a data porque a pessoa disse "estou enrolado". A causa é uma lista curta, e não uma trava: quem sabe de algo que o Prumo não sabe responde em uma palavra. Rever se, no piloto, mais de 1 em cada 5 mudanças legítimas for recusada na primeira vez.

**D-235 · Tirar da vista usa `decidir`, e não uma ferramenta "excluir".** Uma ferramenta com esse nome convidaria a IA a usá-la, e ocuparia espaço na lista. `decidir` já tinha descartar e desfazer. A IA pergunta antes o que aconteceu, porque quase sempre o certo é encerrar ou juntar. Rever se as pessoas não acharem o caminho.

**D-236 · A cópia de segurança do escritório é uma receita, e não um serviço nosso.** O servidor já faz a diária (R-146). A do escritório cobre o que não é nosso: o arquivo do Drive que alguém apagou ou gravou por cima. Quem instala é a IA da pessoa, e o Prumo só entrega os dados e cobra a falta. O script não apaga cópias velhas: a pessoa decide. Rever se as pastas crescerem demais.

**D-237 · Sugerir peças por palavras do título, sem busca por significado.** Raiz de seis letras, área do caso e se foi conferida. É de graça, explica-se e não manda peça de cliente a ninguém. Um índice por significado custaria memória e um modelo no servidor. Rever se, no piloto, a peça certa não estiver entre as cinco em mais de 3 de cada 10 trabalhos.

**D-238 · Arquivo segue no Drive de cada um (confirma D-81 e D-98).** Modelos, referências e cópias também. A IA da pessoa já tem as ferramentas dela; o Prumo aceita o link. Não previsto rever.

**D-239 · Contagem e aviso, em vez de senha ou segundo ok para tudo.** Quem está com o celular do sócio também tem a senha salva nele, e pedir ok a cada ato faria todo mundo aprovar sem ler. Só esperam os quatro atos que machucam e custam a voltar. Rever se, no piloto, houver mais de uma parada indevida por escritório por semana, ou um ato grave que passou sem contagem.

**D-240 · O Prumo não mede humor, intenção nem confiança.** Uma IA que lê raiva erra com quem só escreve curto, e nota de confiança vira acusação. A regra olha o ato e quem é atingido. Não previsto rever.

**D-241 · Não existe suspender um sócio.** Seria a arma perfeita para a briga que se quer evitar. Cortar o acesso existe, e o sócio cortado volta pelo próprio e-mail. Rever se um advogado do piloto trouxer um caso real de afastamento.

**D-242 · Dez em uma hora, só no que apaga o trabalho dos outros.** A sondagem mostrou 60 prazos dispensados pela tela sem uma pausa. Triagem ficou de fora para sócio, controladoria e secretaria: dar ciência em trinta publicações é a manhã normal de alguém. Rever o número com o uso do piloto.

**D-243 · A trava do histórico está no banco, e não só no código.** Um defeito nosso também não o altera. Quem hospeda e tem o arquivo na mão ainda consegue: contra isso, só a cópia guardada fora. Por isso não falamos em prova inviolável. Rever se um escritório precisar usá-lo em juízo.

**D-244 · Desfazer em bloco não passa por cima de ninguém.** Voltar o que outro já mexeu apagaria o trabalho dele. Fica na lista, e a pessoa resolve um a um. Rever se a lista do que não volta passar de metade.

**D-245 · Levar tudo pede a contagem uma vez e vale sete dias.** A cópia de segurança do escritório entra na mesma regra, porque o arquivo é o mesmo. Rever se isso atrasar a primeira cópia em mais de um escritório do piloto.

## Boletim e a rodada de cinco IAs (2.9.0)

**D-246 · O boletim é lido do histórico, sem guardar nada.** Não há tabela, tarefa noturna nem envio próprio: ele se monta quando alguém abre (uns 10 milissegundos num dia com 400 itens), e por isso nunca diverge do que aconteceu. Rever se um escritório pedir o arquivo do dia, igual ao que foi lido.

**D-247 · Todos veem o boletim de todos, e o reservado vira número.** O pedido é conferência cruzada: quem recebeu o compromisso é quem percebe o erro. Esconder que há algo reservado faria a conta não fechar; dizer o motivo contaria o segredo. Rever se um número, sozinho, já expuser alguém numa equipe muito pequena.

**D-248 · Sem e-mail só do boletim.** Ele entra no resumo que a pessoa já escolheu receber. Mais um e-mail por dia seria o primeiro a ser ignorado. Rever se o piloto mostrar que quem não abre o painel também não liga o resumo.

**D-249 · Recado ou peça: decide o formato, não a lista de verbos.** A lista anterior não previa “ela já protocolou”, e sempre faltaria uma frase. Errar para o lado do recado é barato, porque o texto fica guardado e a IA entrega de novo com título; errar para o outro cria uma minuta falsa num prazo. Rever se uma peça de verdade ficar como recado no piloto.

**D-250 · Número errado entra com a pergunta, em vez de ficar de fora.** Quatro das cinco IAs perderam o prazo da linha por causa de um dígito. O risco que sobra é acompanhar o processo errado, e a pergunta fica aberta para isso. Rever se as perguntas ficarem sem resposta por mais de uma semana.

**D-251 · Aceitar o nome trocado, sem escrever isso na descrição das ferramentas.** A IA erra o nome, o servidor entende, e ninguém gasta espaço da conversa. Só vale onde há um sentido possível. Rever quando `prumo uso` mostrar outro nome repetido.

**D-252 · Quem cria a conta pela IA passa por duas chamadas.** Instrução escrita não bastou em duas rodadas seguidas: o servidor é que tem de parar. Não guarda nada entre uma e outra. Rever se alguém desistir no meio por causa disso.

**D-253 · O banco se atualiza na primeira visita, e não ao subir.** Com 10 mil, conferir todos antes de atender deixava o endereço mudo por 4 minutos. Agora sobe em 5 segundos, e as rotinas atualizam o resto aos poucos, com a cópia de antes (R-300). `prumo migrar` faz todos de uma vez. Rever se uma versão mudar tanto o banco que a primeira visita demore.

**D-254 · A rotina olha o arquivo antes de abrir o banco.** Abrir 10 mil bancos por minuto custava mais de um núcleo, com ninguém usando. A data e o tamanho do arquivo dizem se alguém gravou. O aviso que depende só da hora é visto a cada 5 minutos onde há e-mail ligado. Rever se um aviso com hora marcada precisar sair no minuto exato.

## Falhar menos, voltar sozinho e ser só a ponte (2.10.0)

**D-255 · Sem WhatsApp, por essência e não por falta de tempo.** Os agentes já ligam o WhatsApp Web ou o Business. Aqui seriam conta, sessão, senha e bloqueio de número em cada escritório, para fazer pior o que eles fazem. O Prumo entrega o relatório ou a notícia; a IA combina com a pessoa como enviar ([princípios](principios.md#ponte-e-não-canal-por-que-o-prumo-não-manda-whatsapp)). Os botões que abrem o WhatsApp da pessoa com o texto pronto continuam: quem envia é ela. Rever só se os agentes perderem esse acesso.

**D-256 · A cópia volta sozinha se tiver menos de 24 horas.** Esperar alguém ler um aviso à noite custa mais que uma hora de trabalho. Acima disso, perder um dia inteiro é decisão de gente. Rever o número com o primeiro caso real.

**D-257 · Cópia de hora em hora no lugar da contínua.** O Litestream perderia segundos, e não uma hora. Mas é outro programa, outra conta de armazenamento e, com um banco por escritório, muitos fluxos. A de hora em hora leva 0,04 segundo num banco de 0,7 MB e não pede nada a ninguém. Rever se uma hora for demais no piloto.

**D-258 · O servidor travado se encerra.** O Docker marca o contêiner como doente e não faz mais nada. Outro contêiner vigiando pediria acesso ao Docker inteiro. Encerrar o próprio processo usa o `restart` que já existe. Rever se ele se reiniciar sem motivo.

**D-259 · O número do envio fica na memória, por dez minutos.** Serve à resposta que se perdeu, que é questão de segundos. Se o servidor reiniciar nesse meio, vale a proteção contra repetido de cada serviço (R-270). Rever se aparecer algo gravado duas vezes.

**D-260 · O rascunho fica na aba, e não no aparelho.** O combinado era guardar no aparelho por até um dia. A aba é mais segura em computador dividido, e resolve o caso comum: recarregar sem querer. Fechou a aba, perdeu. Rever se alguém perder texto assim.

**D-261 · A conexão parada dura 130 segundos.** Com 5, o servidor às vezes fechava no instante em que o proxy reaproveitava a conexão: era a causa das conexões perdidas no teste de carga. Precisa ser mais que o do proxy na frente. O limite de quem é atendido de verdade passou para a portaria, com 200 ao mesmo tempo. Rever com o Caddy e o Cloudflare de verdade (V28).

**D-262 · Uma régua escrita, com teste.** Princípio que ninguém confere vira enfeite. O teste conta 30 ferramentas, 27 tipos e 14 dependências, e quem passar do número precisa escrever aqui o que saiu no lugar. É um freio, e não uma prova de leveza: não mede linhas nem velocidade. Rever se alguém mudar o número sem a decisão, ou se ele travar algo bom duas vezes.

**D-263 · Nada foi cortado nesta rodada.** Cinco partes entraram em observação, com o sinal que decide. Cortar antes de alguém usar seria palpite, e trazer dados é onde mais se perde gente. Rever com `prumo uso`, depois de um mês de piloto.

**D-264 · Link de levar trabalho, em vez de mais um agente.** Criar agente pede um sócio e serve a quem trabalha todo dia. Para mandar três tarefas ao ChatGPT, a pessoa faz sozinha. Usa a mesma ficha dos agentes, sem os nomes. Rever se passar a ser o caminho principal.

**D-265 · Os nomes ficam escondidos sempre.** Quem está do outro lado é uma IA que não conhecemos. Por isso não serve para um correspondente humano, que precisa do nome: esse recebe pelo Drive, ou entra na equipe. Rever se três pessoas pedirem.

**D-266 · Dez trabalhos e sete dias.** Mais que dez, a IA de fora se perde; mais que uma semana, o link esquecido vira risco. Rever se as pessoas gerarem o segundo link antes de a semana acabar.

**D-267 · Runbook é a receita que já existia.** Não se criou tipo de nota, tela nem servidor de troca: é texto, com o caminho de três degraus de sempre. Rever quando houver mais de 40 receitas e a lista ficar longa demais.

**D-268 · Ferramentas indicadas são poucas.** Órgão oficial ou código aberto, com endereço conferido. A lista envelhece: conferir a cada três meses. Rever o critério se a comunidade mandar mais do que se consegue conferir.

**D-269 · A rede é a exceção à régua, decidida por quem faz o Prumo.** Perfil não é memória do escritório nem regra: pela [régua](principios.md#o-que-entra-e-o-que-fica-de-fora), ficaria fora. Entrou porque a IA de fora não tem onde achar outro advogado com conta aqui, e porque traz receita a quem usa. Não entrou ferramenta, tipo de nota nem dependência: usa `buscar`, `registrar` e o tipo `chegada`. Rever se, em três meses de piloto, menos de 3 em cada 10 advogados tiverem perfil.

**D-270 · Perfil no banco de quem hospeda; mensagem no de quem recebe.** É o único lugar que todos alcançam, e nele nunca entrou caso nem cliente. Da mensagem fica lá só o rastro (de quem, para quem e quando), por um ano, para a resposta achar o caminho. Rever se alguém precisar do histórico da conversa num lugar só.

**D-271 · A caixa de mensagens é a que já existia.** Uma caixa nova seria mais um lugar para olhar. Em “Chegou”, a IA do escritório já sabe classificar, e ninguém é cobrado duas vezes. Rever se as mensagens da rede atrapalharem as publicações.

**D-272 · Pelo link, qualquer um escreve.** Serve para quem recebeu o endereço e não tem conta. O risco é propaganda: há teto por dia, armadilha para robô e troca de link. Rever se mais de 1 em cada 5 mensagens for descartada como propaganda.

**D-273 · Sem mural, sem anúncio, sem intermediar.** O advogado é achado; o Prumo não aproxima, não recomenda e não ganha por contratação. Há decisão da OAB/SP contra plataforma que aproxima **cliente** e advogado; entre advogados não achamos nenhuma, e convém consultar o Tribunal de Ética antes de divulgar a rede. Rever com a resposta dele.

**D-274 · O pedido do teste cego mora num arquivo só de texto.** `docs/teste-cego.txt` é o que a IA lê, e o que se cola é uma frase com o endereço dele: ninguém copia cem linhas, e todas leem a mesma versão. O gabarito continua fora do repositório (D-233). Rever se alguma IA do teste não conseguir abrir endereço: aí se cola o arquivo inteiro.

## O que uma IA simples errou, e era do Prumo (2.14.0)

**D-275 · Um modelo pequeno serve para achar defeito, não para dizer quem pode usar.** Um modelo de 9 bilhões de parâmetros fez 18 pedidos do teste cego: 2 certos. Consertamos só o que ajuda qualquer IA. Adaptar o Prumo a modelo fraco encheria a conversa de todos; para IA simples já existe a conexão que só prepara. Rever se uma IA que os advogados usam de fato ficar abaixo de 14 de 19.

**D-276 · Tolerar o título e o texto soltos, em vez de mudar o formato da ferramenta.** Foi o erro que mais se repetiu depois do `acesso`. Aceitar custa poucas linhas e não pesa na lista. Pesquisa de fora indica que declarar os campos comuns, com tipo, rende mais do que tolerar: feito na versão seguinte (D-279). Rever se a tolerância guardar algo no lugar errado.

**D-277 · A página inicial só vira guia para quem pede texto.** Quem manda `*/*` pode ser a rede social montando a prévia do link, e perderia o título e a imagem. Para os demais há o endereço do guia no código da página e no menu. Rever se alguma IA do teste ainda mandar o advogado preencher o formulário.

**D-278 · Frases no lugar de busca de página.** Procurar a página pelas palavras do pedido acertou 5 de 15. Entraram as frases que as IAs não ligaram à página certa, só na abertura. Rever se `prumo uso` mostrar que essas páginas continuam sem leitura.

## Menos erro de chamada, e a prévia que não se pula (2.15.0)

**D-279 · Dez campos com lugar próprio em `registrar`.** Quem, para quem, até quando, quando, caso, cliente, processo, data fatal, dias e o dia de partida passam a ter nome e tipo na ferramenta; o que é, ou o nome, vai em `titulo`. O resto continua em `campos`, e mandar tudo em `campos` segue valendo. Coube no teto porque outras descrições encolheram: “traz X, vazio a lista” e exemplos repetidos. Rever com o próximo teste cego: se o erro de chamada passar de 5%, fazer o mesmo em `triar`.

**D-280 · Código da prévia sem guardar nada.** O código sai de uma conta sobre o que foi mostrado, com um segredo que vive só enquanto o servidor está de pé. Reiniciou: a prévia aparece de novo, e ninguém perde trabalho. Só nas duas ações mais graves; nas outras, `confirmar` continua simples, porque têm volta. Rever se houver mais de um processo atendendo o mesmo escritório (o segredo teria de ser comum), ou se uma IA fizer as duas chamadas sem falar com a pessoa: aí, protocolar só pela tela.

**D-281 · O essencial fica no código, e não na página.** São linhas curtas, com teto de 260 letras por assunto, conferido em teste. Pôr a página inteira em cada resposta pesaria em toda conversa. Rever se `prumo uso` mostrar as páginas ainda menos lidas e os erros iguais.

**D-282 · FastMCP 4.2.11.** Das correções de segurança de 22/12/2026, serve para nós o limite de tamanho nos pedidos de login. As de tarefas, cache e modelos de endereço tratam de partes que o Prumo não usa. Rever a cada versão com aviso de segurança.

## Uma lista só para o dia (2.16.0)

**D-283 · Uma lista no lugar de quinze seções.** No teste cego da 2.15.0, boa parte dos erros das IAs veio de assunto repetido em seções diferentes, ou que não aparecia em nenhuma. A lista do Nailton, na demonstração, tinha 15 seções e 26 botões, em 6 telas de celular. Agora há um módulo só, `dia.py`, que monta os três blocos, e a conversa, a tela e o e-mail apenas os escrevem. Rever com Muse e Hermes refazendo P4, P6, P15, P18 e P19: se errarem o mesmo, o problema não era a lista.

**D-284 · Saiu a ferramenta `novidades`.** Fazia três coisas e foi usada em 6 de 505 chamadas do teste. O que mudou desde a última vez está em `onde_estamos` com `desde`; o histórico, em `painel`; o “já vi”, em `conferir` com id `mudou`. São 29 ferramentas. Rever se `prumo uso` mostrar IA chamando `novidades` ou deixando de marcar o que foi visto.

**D-285 · Saiu arrumar os blocos do painel.** Tirar, pôr em primeiro e voltar ao padrão davam a cada pessoa uma tela diferente da que a IA lia, e deixavam esconder o que tem data. Ficaram as listas fixas. Rever se alguém do piloto pedir de volta.

**D-286 · Uma página para o que não é do dia.** Pôr números e ajustes embaixo da lista a deixava longa outra vez. A aba "Mais" os recebe. Rever se o sócio abrir "Mais" todo dia: então falta algo em "Hoje".

**D-287 · Andamento vira aviso por 10 dias, e não tarefa.** Tarefa para cada andamento encheria a lista com “conclusos”. Aviso diz o que houve, e a pessoa decide. Vários no mesmo processo são um aviso só. Rever com dados reais: se passar de 5 por dia para alguém, juntar por caso ou filtrar os de rotina.

## A entrevista

**D-288 · Opinião de fora não mora no repositório.** Em 28/12/2026, cinco IAs opinaram sobre enxugar o Prumo. Os textos chegaram a entrar e saíram no mesmo dia, a pedido do dono do projeto, que os guarda. Em [progressao.md](progressao.md) fica só o que se conferiu no código e o que se propõe. Rever se uma decisão futura depender de um argumento que só está lá.

## O corte (2.17.0)

Primeira de três entregas aprovadas em 28/12/2026, depois da [entrevista](progressao.md#28122026-a-entrevista): no centro, tarefa, prazo e compromisso; o resto alimenta ou protege esses três.

**D-289 · Possível cliente, contrato e dinheiro viram tarefa com data.** Eram três tipos de nota, com telas, avisos e relatórios próprios, para dizer “alguém precisa fazer isto até tal dia”. É o que a tarefa já diz. O que existia virou nota comum, com todos os campos no texto. Perde-se a soma de valores e o funil. Rever se dois escritórios do piloto pedirem para ver quanto têm a receber: aí o caminho é ligar um sistema financeiro, e não refazer um.

**D-290 · Tempo padrão no lugar de horas informadas.** Ninguém informa hora depois do trabalho feito; um tempo por item, igual para todos, já responde “cabe no meu dia?” e “quem está livre?”. Revê D-214 a D-217. Saíram o relatório por cliente, o valor por hora e, junto, “onde o trabalho espera” e “quanto tempo leva”. Rever o 30 e o 60 depois de um mês de uso; e se um sócio quiser saber em que etapa o trabalho para.

**D-291 · Uma lista de frases, sem ideia da semana.** Escolher a ideia certa para cada um pedia código que olhava o banco inteiro. A lista fica, para quem pergunta. Sai também a receita `dinheiro-parado`, que lia os valores. Revê D-223. Rever se `prumo uso` mostrar que ninguém abre a página.

**D-292 · A rede só mostra o contato.** A mensagem dentro do Prumo pedia fila entre escritórios, limites, bloqueio e uma entrada sem conta aberta a propaganda. Advogado já sabe mandar WhatsApp para outro. Revê D-270 a D-272. O custo: o telefone fica à vista de quem tem conta, e quem publica é avisado disso. Rever se menos de 3 em 10 advogados publicarem perfil em três meses: sai a rede.

**D-293 · Esconder o nome do cliente sigiloso, mesmo com um risco.** Quem não o vê pode cadastrar o mesmo nome de novo, ou aceitar causa contra ele. Dizer “há algo que você não pode ver” já contaria o segredo. Conflito de interesse se pergunta a um sócio, que vê tudo. Rever se acontecer uma vez no piloto.

## A esteira (2.18.0)

Segunda das três entregas, com a primeira conversa junto.

**D-294 · O prazo deixou de entrar sozinho na agenda.** Revê a R-304. Prazo proposto parecia prazo de verdade, e a agenda misturava o que alguém olhou com o que ninguém olhou. O custo: o que ninguém valida não aparece no dia. Por isso o alarme de um dia útil (R-456). Os propostos que existiam voltaram para a esteira; os que alguém já tinha escolhido ficaram. Rever se o alarme tocar toda semana no mesmo escritório: aí falta gente, ou falta regra.

**D-295 · O que sai de “É com você” nasce conferido.** Pedir um segundo humano para uma data que a máquina contou e uma pessoa viu dobrava o trabalho de quem está só. Rever no primeiro prazo errado que tenha passado por esse monte: a regra que o pôs lá sai no mesmo dia.

**D-296 · Vinte por vez.** Cem numa tela viram um “ok” sem ler. Vinte cabem na tela e deixam 100 publicações em cinco cliques. Com 500 esperando, a tela monta em 0,2 s nesta máquina. Rever com o tempo medido no escritório do dono.

**D-297 · A classificação não gasta IA do servidor.** São regras escritas, iguais todo dia, e as IAs das pessoas opinam por cima. Rever se mais de 3 em 10 caírem em Dúvida depois de um mês: olhar quais motivos se repetem e escrever regra para eles.

**D-298 · Captura pesada e guarda de arquivos são serviço à parte.** O servidor não foi feito para varrer cadernos de tribunal nem para guardar PDF. Ler por OAB fica nele; o resto é do computador do escritório, de graça, ou contratado: captura por servidores próprios de quem mantém o Prumo e arquivos num espaço separado. O que é contratado entra pelas mesmas portas que qualquer programa usa, sem código especial aqui. Rever se o CNJ abrir um acesso oficial para servidor.

**D-299 · Comprimir o texto antigo, em vez de aumentar o espaço ou apagar.** Quinhentas publicações por dia enchem 200 MB em cerca de um mês. A busca continua no texto inteiro. Rever com o banco do primeiro escritório que passar de 100 publicações por dia.

**D-300 · A IA se apresenta uma vez, e a oferta também.** Quem chega ouve o que é o Prumo, que é gratuito, quem criou, onde está o código e que os arquivos ficam no Drive. Que existe serviço contratado, uma vez, no fim, em nome da empresa e não do advogado. Rever se alguém reclamar de propaganda, ou depois da consulta ao Tribunal de Ética.

## A IA da pessoa cadastra, valida e desfaz (2.19.0)

**D-301 · A IA cadastra antes, e a pessoa olha depois.** Revê a D-294. O dono do projeto foi claro: agenda cheia a pessoa reclama e arruma; publicação esquecida não tem conserto. Por isso a dúvida também entra, pela data mais próxima. O custo: haverá prazo que não existe, e a marca “a confirmar” precisa ser lida. Rever se mais de 3 em 10 forem desfeitos: a regra que os marca está ruim, e a agenda vira ruído.

**D-302 · Quem cadastrou pela IA também valida.** Revê a D-295 e abre exceção à R-03, só para prazo que veio de publicação. Exigir outra pessoa travava quem trabalha só. O risco é a mesma IA errar duas vezes; o que segura é a conta à vista, a marca do que há a confirmar e o histórico. Rever no primeiro prazo perdido que uma IA tenha validado: aí a dúvida volta a pedir uma pessoa.

**D-303 · Cinco dias quando o texto não diz.** É o prazo que o CPC dá na falta de outro, e é curto: errar para antes custa uma olhada. Em processo penal e em alguns ritos há prazo menor, e por isso fica sempre a confirmar. Rever se algum caso real tiver vencido antes dos cinco dias.

**D-304 · Desfazer é devolver, e não apagar.** O prazo sai, e a publicação volta a cobrar. Assim a IA pode errar em lote sem que nada se perca. Nenhuma ferramenta nova: `decidir` e `conferir` passaram a aceitar lista, e `triar` ganhou `simular`. Rever se as IAs confundirem desfazer com descartar.

## A primeira impressão, e o que dá para medir (2.20.0)

**D-305 · A página de entrada vende uma frase, e não um sistema.** “Coloca meu escritório no prumo.” é o que a pessoa vai dizer, e o botão principal copia o pedido para a IA dela. Criar pela página ficou em segundo. Rever se menos de metade das contas nascer pela IA no piloto.

**D-306 · Cadastrar o mínimo, e perguntar depois.** Publicação de processo desconhecido ficava parada até alguém montar a carteira. Agora entra com o que o próprio diário diz. O custo: casos com o cliente a identificar, que o Prumo cobra. Rever se mais de 1 em 5 continuar assim depois de uma semana.

**D-307 · Recurso é opção com data, e não conclusão.** Dizer qual recurso cabe é do advogado. Mostrar as datas evita que a sentença passe por “só ciência”. Rever se a maioria for desfeita.

**D-308 · Medir por contagem no próprio banco, e não por serviço de fora.** Ferramenta de análise traria dependência, custo e dado de escritório saindo do servidor. Uma tabela de quatro números por dia basta para saber qual regra erra e que passo demora. Rever se a pergunta que importa não couber em contagem.

**D-309 · Uma chave só para os números.** A chave de quem hospeda abre pedidos e contas; dá-la a uma IA de desenvolvimento seria demais. Nenhuma ferramenta, tipo ou dependência nova: um endereço que só lê. Rever se ninguém o ler em 60 dias: sai.

**D-310 · O ensaio de 30 publicações virou teste.** Trinta textos inventados, com o destino certo de cada um. Foi o que achou os cinco erros de leitura desta versão. Regra nova de classificação entra com o caso que a provocou. Rever quando houver publicações reais: o formato delas vale mais, sem os dados.

## O teste com 50 contas (2.21.0)

**D-311 · A máquina responde como o CNJ, em vez de receber tarefa.** Uma fila de tarefas pediria outro serviço, estado e nova forma de falhar. Assim, o Prumo só troca o endereço da consulta, e a máquina é um arquivo sem nada para instalar. O custo: ela precisa ser alcançável, por túnel. Rever se as máquinas não puderem ficar ligadas o dia todo: aí elas passam a buscar o trabalho.

**D-312 · Código do dia calculado, e não guardado.** Sai de um segredo e da data: ninguém precisa lembrar de trocar, e o que ficou numa conversa antiga não abre nada amanhã. Revê a D-309, da chave fixa. Rever se alguém precisar ler sozinho todo dia: aí volta uma chave própria, no cofre.

**D-313 · Teste cego por link, e não por arquivo.** Subir o serviço em cada IA gastava metade da rodada, e muitas não têm terminal. Em produção, elas testam o que o advogado vai usar. O pedido local continua, com o mesmo texto. O custo: escritório inventado no servidor de verdade, separado por marca, faixa de OAB e grupo da rede. Rever se um teste pesar para quem trabalha: limitar as horas.

**D-314 · O sorteio troca nomes e situações, e nunca o tema.** Trocar o tema impediria comparar versões; manter tudo ensinaria a resposta. A nota é dada fora daqui, com o sorteio à vista. Rever se todas as IAs acertarem tudo duas rodadas seguidas: aí faltam temas mais difíceis.

**D-315 · Aprender com o desfeito é avisar, e não mudar a regra.** Regra que se ajusta sozinha pode esconder publicação sem ninguém ver, e esquecer publicação é o que não se perdoa. O aviso muda a atenção de quem valida; a regra muda numa versão, com teste. Rever quando houver mil prazos validados.

**D-316 · Diretrizes sem ferramenta nova para o advogado.** Entram na página que a IA já lê. No lugar, saíram a chave fixa das medidas e o pedido longo do teste no repositório. O servidor próprio não busca nada sozinho: a IA lê o endereço público se quiser. Rever se em 60 dias ninguém escrever nenhuma: sai.

**D-317 · Descartado nesta versão.** Serviço de análise de fora, fila de tarefas, IA rodando no servidor e correção automática do código: custam mais do que ajudam com 50 contas. Rever depois do piloto.

## Dado limpo e divisão do trabalho entre IAs (2.22.0)

**D-318 · O trabalho de cadastro, fiscalização e leitura sai da IA do advogado.** Todo escritório tem alguém que só cuida do cadastro, alguém que fiscaliza, alguém que confere a carteira e alguém que lê publicações. No Prumo, tudo isso tinha ficado com a IA do advogado, que carrega contexto que não usa e erra mais. A direção, a partir daqui: **assentos**, postos com função pronta, lote pequeno que o Prumo separa, entrega definida e uma pessoa que confere. Uma IA de fora ocupa o assento, ou a IA do advogado assume o papel por um momento e o larga. O Prumo escolhe o que falta fazer por conta simples; a IA só executa. Entra em etapas: dado limpo, entrada simples, assentos de Cadastro e Tribunal, e depois Padrões e Relatórios. Rever se as entregas aceitas sem correção ficarem abaixo de 8 em 10, ou se ninguém ocupar assento em 60 dias.

**D-319 · A primeira experiência é montar o acervo certo.** O resto espera. O mínimo entra com o que o diário diz, e o ajuste fica para depois.

**D-320 · Sem mudar o banco.** O que a pessoa disse de cada nome já era um número (`parte_dita.cliente`): ganhou três valores novos, e o número do processo cabe na mesma coluna. O motivo vai para o histórico. Rever quando for preciso consultar por motivo.

**D-321 · Limpar ao ler, e não reescrever o guardado.** Os nomes sujos já lidos são limpos na hora de mostrar. Se a limpeza errar, conserta-se a regra, e o original está lá. Rever se pesar com mais de 5.000 processos achados.

**D-322 · Sem nota de confiança em porcentagem.** Ninguém sabe o que fazer com “72%”. O Prumo diz a origem e o motivo, e pergunta. Rever se as IAs pedirem isso com frequência.

## Entrada simples (2.23.0)

**D-323 · Tirar escolhas da entrada.** A tela perguntava como a IA vai trabalhar, o nome do escritório e pedia para incluir gente pela conversa. Quem entrou disse que se sentiu intimidado. Agora vale o caso comum, e o resto se ajusta depois. O custo: uma IA que trabalha sozinha, ligada por engano com o convite de uma pessoa, faz tudo o que ela pode. Os assentos (PR 3) dão a essa IA uma porta própria. Rever se aparecer IA sozinha com convite de gente.

**D-324 · O que vence continua em primeiro, e não o que há a decidir.** A lista ficou “Vence logo”, “Decidir agora” e “Minhas IAs”, com “Mudou” dobrado. Prazo escondido abaixo de dez perguntas é o erro que não se perdoa. Descartado: painel grande com números. Rever se as pessoas rolarem direto para “Decidir agora”.

**D-325 · Etiquetas calculadas, e não gravadas.** Saem do que já existe, sem mudar o banco e sem nota ficar velha. A quarta etiqueta, há quanto tempo o processo foi conferido no tribunal, espera o registro da visita (PR 3): inventá-la a partir da última edição do cadastro diria “conferido” sem ninguém ter olhado. Rever quando a visita existir.

**D-326 · O primeiro dia usa a própria lista do dia.** Em vez de um assistente de configuração à parte, tarefas comuns com data. A pessoa aprende o Prumo resolvendo o que ele precisa, e nada novo para manter. Datas curtas, em dias úteis, até uma semana. Rever se mais de metade vencer sem ser feita: são tarefas demais.

**D-327 · Direção: a ferramenta melhora com pouca gente olhando.** Hipótese a testar: IAs em assentos propõem ajustes ao próprio trabalho, e o resultado melhora sem alguém reescrever regras. O desenho, para o PR 4, antes de Padrões e Relatórios:
- cada assento tem um **caderninho** curto de ajustes (até 10, de até 300 letras), que a pessoa lê, edita e apaga;
- a IA propõe um ajuste com o motivo e o caso que o provocou. Alguém aceita, ou ele **entra sozinho em 7 dias**, avisado na lista do dia;
- todo ajuste **vence em 60 dias**. Continua se alguém renovar ou se a medida mostrar ganho, e dá para desfazer com um toque;
- **nunca entra sozinho** o que mexe em prazo, dispensa, sigilo, acesso, envio para fora ou outra pessoa;
- a prova é a parte das entregas aceitas sem correção, antes e depois, com ao menos 20 entregas de cada lado. Piorou, o ajuste sai e fica registrado por quê.
Revê em parte a D-315: a regra que classifica publicação continua mudando só com gente. Depende da medida dos assentos (PR 3). Rever com 60 dias de uso: se menos de 1 em 3 ajustes melhorar a medida, a hipótese não se confirmou, e a esteira sai.

## Assentos e conferência no tribunal (2.24.0)

**D-328 · O assento usa a porta dos agentes que já existia.** Mesmo endereço, mesma chave, limite por dia e responsável. Mudou o que a pessoa escolhe: o trabalho, e não cinco permissões. A tela antiga ficou dobrada, para quem monta um agente próprio. Nenhuma ferramenta, tipo, tabela ou dependência nova. Rever em 60 dias: se ninguém usar “Outros agentes”, ele sai.

**D-329 · O DJEN é uma fonte incompleta, e o Prumo diz isso.** Descartado: robô de tribunal dentro do Prumo. São dezenas de sistemas, com senha, certificado e bloqueio, e o servidor é leve. No lugar, uma data por processo, uma lista do que está há mais tempo sem olhar e três jeitos de resolver: a pessoa, uma IA com navegador ou uma captura contratada, todos pela [mesma porta](entrada-aberta.md#captura-contratada-de-ponta-a-ponta). Rever se algum tribunal abrir consulta oficial para programa.

**D-330 · 30 e 15 dias, fixos.** Prazos ajustáveis por processo dariam mais uma tela para configurar. O curto vale onde o diário falha mais. Rever com a medida que importa: quantos atos o tribunal mostrou que não passaram pelo diário. Se forem raros, 45 dias bastam.

**D-331 · A sugestão do Cadastro usa a tela de importação.** Já tinha conferência em lote, gravar e desfazer. Ganhou o trecho que prova e o botão “Tirar”. Rever se o sócio aceitar tudo sem ler: aí amostrar três por lote.

**D-332 · 8 em 10, com 10 respostas.** Menos do que isso, conferir dá mais trabalho do que fazer. Dez é o menor número em que uma recusa isolada não fecha a porta. O Tribunal não tem essa conta: andamento errado não se recusa em lote. Rever quando houver 100 respostas de verdade.

**D-333 · O passado do processo vem por último e uma vez só.** Até 10 processos por leitura, depois da leitura do dia, para não gastar o limite do CNJ com o que não vence. Rever se alguém cadastrar centenas à mão: melhor importar pela OAB.

**D-334 · O trabalho sem dono é oferecido, e não imposto.** A IA do advogado só fica sabendo do Cadastro e do Tribunal quando pede a fila. Pôr isso em toda conversa seria o contexto a mais que a D-318 quer tirar. Rever se ninguém assumir.

## O caderninho e a esteira de melhoria (2.25.0)

**D-335 · A esteira da D-327, no menor tamanho que dá para medir.** Um só número decide: sugestões aceitas antes e depois. Sem IA avaliando IA. Nenhuma tabela, ferramenta, tipo ou dependência nova: cada passo é um registro no histórico, e a situação se calcula dele. Rever com 60 dias de uso: menos de 1 em 3 ajustes com melhora medida, e a esteira sai; fica o caderninho que a pessoa escreve.

**D-336 · Uma mudança por vez.** Dois ajustes juntos não dizem qual ajudou. O custo é ir devagar: em um mês, uns dois entram sozinhos. Quem quer pressa aceita na mão. Rever se houver fila de propostas boas.

**D-337 · Lista de palavras para o que é arriscado.** É grosseira e erra para o lado de perguntar. O risco que sobra é pequeno: a chave do assento só entrega sugestão, e a pessoa confere cada uma. Rever se passar uma que devia ter pedido um sim, ou se mais da metade parar na lista sem motivo.

**D-338 · O que a IA de fora escreveu não chega sozinho à IA do advogado.** Ela alcança o escritório inteiro, e um texto de fora viraria ordem ali. Só passa o que uma pessoa aceitou. Não rever.

**D-339 · Padrões e Relatórios esperam os dois primeiros assentos.** Estava combinado: só se Cadastro e Tribunal funcionarem. Hoje ninguém os usou. Rever quando um assento tiver 50 respostas com 8 em 10 aceitas.

## O núcleo mínimo (2.26.0)

O advogado entende três palavras: prazo, publicação e processo. O cliente se liga às três. É isto que tem de funcionar bem, para gente e para IA. A lista do que é núcleo e do que é legado está em [principios.md](principios.md#núcleo-e-legado).

**D-340 · Uma palavra para tudo o que tem data: prazo, com subtipo.** “Tarefa” saiu da conversa, das telas e das receitas. Menos nomes, menos erro de IA. Por dentro continuam dois registros (`prazo` e `tarefa`), porque terminam de jeitos diferentes, e a tradução mora num arquivo só, `subtipos.py`. Descartado: juntar os dois num tipo. Mudaria o banco, e um campo trocado bastaria para encerrar uma contestação com “já fiz”. Os nomes antigos seguem aceitos. Rever quando as 20 frases da V40 mostrarem erro de subtipo.

**D-341 · Na dúvida ele pergunta, em vez de supor interno.** Prazo com processo e sem data pode ser do tribunal. Uma pergunta a mais custa pouco; um prazo do juiz escondido entre os internos, não. O reconhecimento de peça é uma lista curta de palavras. Rever se mais de 1 em 10 prazos internos cair na pergunta sem precisar.

**D-342 · O caso saiu da frente, e não do banco.** Ele guarda sigilo, equipe e pasta, e junta processos. Mas ninguém precisa criá-lo. Rever se o piloto mostrar casos duplicados.

**D-343 · Dividir por cliente, depois pela OAB, e nada mais.** Nenhum escritório ouvido divide por fim de número, vara ou matéria: ficaram fora. O cliente vem antes da OAB porque na publicação costuma estar o nome do sócio, e não o de quem faz. Um campo novo no caso (`a_distribuir`), sem mudar o banco; nenhuma ferramenta, tipo ou dependência nova. Rever se um escritório pedir outra divisão. **Medida:** 9 em 10 publicações já com o advogado certo, sem passar pela fila, no segundo mês.

**D-344 · Duas OABs da casa na mesma publicação perguntam.** Antes, ficava a primeira. Sócios que assinam tudo juntos responderão uma vez por cliente. Rever se a fila tiver mais de 1 em 5 processos novos.

## O primeiro dia em cinco prazos (2.27.0)

O advogado entende prazo. A montagem do escritório passou a ser isso: cinco prazos com data, na lista do dia, e não um assistente à parte.

**D-345 · Uma lista só de passos.** Antes havia dois caminhos: as etapas de `montar_escritorio` e as cinco tarefas da conta nova. Agora as cinco primeiras etapas **são** os prazos: encerrar, adiar ou passar um muda o outro. Rotinas, pasta do escritório e o resto viram oferta para depois. Saíram as tarefas “conferir a configuração” e “dizer quem é cliente”: a segunda já faz parte do diário. **Medida:** os cinco resolvidos em 7 dias. Rever se menos de metade das contas chegar lá.

**D-346 · O passo a passo mora no repositório, com link.** Serve à pessoa e a qualquer IA, sem gastar contexto do MCP. O prompt público não tem chave: os dados entram pela conexão que a pessoa já tem. O modelo de planilha está lá, e um teste garante que o Prumo entende todas as colunas. Rever se alguém ficar sem acesso ao GitHub.

**D-347 · O nome do que se trouxe diz qual passo se encerra.** “Planilha” ou “lista” no nome encerra o 3; qualquer outro, o 2. É simples e às vezes erra; o erro custa um “Já fiz”. Descartado: perguntar.

**D-348 · O ensaio da secretaria roda com o alcance do sócio, e o resultado sai filtrado.** Com o alcance dela, nenhum caso novo entraria, e a conferência não serviria para nada. Descartado: deixá-la gravar. Rever se o sócio virar gargalo: mais de 2 dias entre o preparo e o ok.

**D-349 · A reconexão confia no e-mail, e não em pergunta.** Nome e OAB são públicos. Descartados: senha própria, pergunta secreta e código por WhatsApp. Quem não deixou e-mail depende de outro sócio ou de quem hospeda. Quem hospeda continua sem poder gerar convite para escritório em uso (R-292). Rever se mais de 1 em 10 contas ficar sem e-mail.

**D-350 · A versão vista por cada IA fica no histórico.** Sem tabela, ferramenta ou dependência nova. A frase é trocada a cada versão, e um teste cobra.

## Listas fechadas (2.28.0)

**D-351 · Fechar só onde a grafia divide a informação.** Quatro listas, em cinco campos que filtram, contam ou decidem quem vê. Ficam abertos: vara e órgão (são milhares, e mudam de nome), classe e assunto (a tabela é do CNJ), cidade e o texto do prazo. O texto do prazo diz o que fazer, e recusar um prazo por causa de uma palavra seria o pior erro. **Rever** se os relatórios pedirem prazos por tipo de peça: aí vale uma lista só de sugestões.

**D-352 · A opção da casa é um `termo`, e não um tipo novo.** `termo` já é “como este escritório chama as coisas”, com histórico, `tirar` e `desfazer`. Ganhou um campo. Descartado: uma tabela de listas em cada escritório.

**D-353 · O padrão mora no código, e o banco mestre guarda só o que mudou.** Versão nova traz opções novas sem desfazer o que quem hospeda tirou. O endereço de quem hospeda ganhou a ferramenta `padroes`. Ela não aparece para os escritórios, e o teto deles não mudou. O padrão fica até um minuto na memória. Sem banco mestre, vale o do código.

**D-354 · Recusar na conversa, aceitar na carga.** A IA corrige na hora, com as opções à vista. Numa planilha de mil linhas, recusar perderia processo. Descartado: trocar pelo mais parecido, porque erraria calado. **Medida:** em 60 dias, menos de 1 em 20 casos novos sem área, e no máximo 5 opções acrescentadas por escritório. Mais que isso, falta algo no padrão.

**D-355 · No celular, cartões que deslizam; no computador, tudo numa página.** Pedido de quem usa: página comprida no celular cansa, e no computador o advogado precisa ver o escritório inteiro de uma vez. As regras estão em [design.md](design.md). Os riscos do carrossel são conhecidos: o que está ao lado pode passar despercebido. Por isso fatal e atrasado ficam sempre fora dele, a ponta do próximo aparece e cada cartão se numera. Só CSS, sem biblioteca. **Rever** se, no piloto, alguém deixar de ver um cartão.

## O painel do computador e os ajustes para todos (2.29.0)

**D-356 · Quatro painéis fixos, e não um montado por cada um.** O meio é decidido por papel, e em volta há blocos que um sócio ajusta. Descartado: arrastar e soltar, e painel por pessoa. Muita opção paralisa, e ninguém ajuda o colega se cada tela é diferente. **Rever** se dois escritórios pedirem um quinto painel.

**D-357 · O mesmo link serve ao celular e ao computador.** A página olha a largura e abre o painel. Quem prefere a lista a encontra em “Lista do dia”. Descartado: um endereço para cada, que a pessoa teria de escolher.

**D-358 · O ajuste mora na nota `organizacao`, por `painel`.** Já é uma só, decidida por sócio e com histórico. Nada saiu porque nada entrou na conta da régua: sem ferramenta, tipo, dependência ou mudança no banco. Isto é “ajustes em todo o escritório” para as telas; regras de trabalho, listas e pastas já se ajustavam pela conversa.

**D-359 · Advogado e estagiário dividem o painel.** A pergunta dos dois é a mesma: o que eu faço, até quando e o que falta. O advogado ganha a mais as publicações. **Rever** se o estagiário pedir algo que o advogado não usa.

**D-360 · Os processos do cliente aparecem sem ninguém ligar.** São dados públicos do processo dele, numa página que só existe quando alguém manda o link. O título do caso aparece: quem batiza um caso com um comentário interno deve trocar o nome. Descartado: mostrar as publicações, que assustam sem a explicação do advogado. **Rever** com a primeira reclamação de um cliente.

**D-361 · Sem gráfico e sem atualização sozinha.** Gráfico não decide nada aqui. A página se refaz ao voltar a ela depois de cinco minutos. **Rever** se alguém deixar o painel aberto numa TV.

**Medidas:** a pessoa responde “o que vence amanhã e com quem está” em cinco segundos; vinte publicações claras validadas em menos de dois minutos; e menos ligações de cliente perguntando do processo, contadas pela secretária por duas semanas antes e depois.

## O celular (2.30.0)

**D-362 · Sem cara de feito em série.** Pedido de quem usa. Saíram a caixa branca em volta de tudo, os botões em forma de pílula, os fundos em tom pastel, a tarja colorida na lateral e os quadros de número grande. No lugar, papel branco, tamanho de letra e espaço. Uma marca só: o fio de prumo em latão, que desce do cabeçalho e separa o dia do que fazer. Só aparece onde há tempo: lista do dia e agenda. **Rever** se, no piloto, alguém não souber onde um item acaba e outro começa.

**D-363 · As quatro telas ficam embaixo.** É onde o polegar alcança. Só palavras, sem ícone: “Chegou” não tem desenho que todos entendam. No computador, continuam no alto.

**D-364 · Publicação sem dúvida não desliza.** O padrão previa cartões para tudo o que se valida. Vinte cartões para dar um ok só seria pior do que uma lista que se lê de uma vez. **Rever** se a pessoa validar sem ler: publicação desfeita logo depois do ok.

**D-365 · Trazer dados: três pedidos em cartões, o resto em dobras.** Os pedidos para a IA são escolha de um entre três. Planilha e lista de números têm formulário, e formulário escondido ao lado parece que não existe. Descartado: um assistente em etapas.

**D-366 · Letra do sistema, sem fonte própria.** Fonte baixada atrasa a tela em celular fraco e em sala de fórum. A personalidade vem do tamanho e do espaço. Descartados também: modo escuro e animação. **Rever** o modo escuro se alguém usar à noite e reclamar.

**D-367 · O comando pronto no lugar de “diga à sua IA”.** Pedido de quem usa. Frase entre aspas a pessoa lia e não digitava. O código da nota vai junto porque dois casos podem ter o mesmo nome. Os textos moram num arquivo só, `comandos.py`, sem banco, ferramenta ou tipo novo. Descartados: abrir a IA direto por link, porque cada uma tem o seu e nem todas aceitam; e deixar o escritório escrever os próprios comandos na tela, porque as receitas da casa já fazem isso. **Rever** se um escritório pedir comandos dele nessa página.

**Medidas:** 8 em 10 pessoas chegam ao último cartão sem ajuda; a pessoa diz o que tem para hoje em três segundos; “Chegou” com pouco mais da metade da altura de antes (de 5.750 para 3.232 pontos, na demonstração); e metade das pessoas do piloto copia um comando na primeira semana, perguntado a elas.

**D-368 · Agrupar pelas tarefas de origem (R-534).** Usamos o vínculo existente e a visibilidade de cada tarefa. Assim cada entrega mantém autor, data e revisão e o prazo mantém um responsável. A leitura HTTP da fila reutiliza o serviço do MCP. Sem lista paralela de responsáveis, dependência ou ferramenta MCP nova. Rever se houver necessidade de reserva concorrente.

**D-369 · Ensaiar a divisão dentro da transação.** A ferramenta passar aceita um plano sem transferência de titularidade. A API chama o mesmo serviço. A prévia usa o cadastro real e desfaz as gravações em SQLite. A confirmação repete a validação sob bloqueio de escrita e compara o código da prévia. Evita uma fila paralela ou uma nova ferramenta MCP. Rever para múltiplos processos com chaves de prévia distintas.

**D-370 · Escolher na prévia.** O advogado pode começar sem configurar uma equipe. Se indicar várias IAs, o serviço escolhe uma durante o ensaio da distribuição. Mantemos o responsável e um único executor por etapa, sem publicar o caso para todas as candidatas. A contagem usa a visibilidade do solicitante. Rever reservas temporárias se o piloto demonstrar atrasos por abandono.

**D-371 · Antecedência pessoal.** A última escolha no histórico da pessoa vale entre sessões do mesmo escritório. Repetir o mesmo valor não gera outro evento. Usamos o painel existente e o cálculo do plano. Não se grava preferência a partir de uma exceção. Rever o armazenamento se a consulta pesar em escritórios com histórico longo.

**D-372 · Alerta por etapa.** Reutilizamos a condição de fila na consulta dos grupos de IAs. A data interna permite detectar atraso mesmo com acessos recentes da IA em outros casos. O pedido copiável usa só o identificador da etapa, sem transcrever dados do caso.

**D-373 · Demonstração na entrada.** Reutilizar as telas e serviços da versão instalada, com rotas explícitas e sem acesso ao banco configurado. Criar as bases de exemplo sob demanda por dia e copiar com SQLite. Um cookie opaco seleciona a visita no processo por até 24 horas. Limitamos a 64 visitas por processo, descartando a mais antiga ao lotar. Reiniciar o serviço zera as visitas. Usar um processo ou afinidade de sessão. Rever a persistência se a hospedagem passar a distribuir pedidos entre réplicas. A cache de reenvio por endereço não atende às rotas compartilhadas do modelo.

**D-374 · Trecho e inteiro teor.** Em três consultas à API pública do DJEN com 50 itens por tribunal, 143 dos 150 textos tinham mais de 400 caracteres após remover a marcação. Medianas e máximos em caracteres foram 1.208,5 e 40.801 (TJRN), 1.622 e 43.137 (TRT21), 1.024 e 17.679 (TRF5). Amostra exploratória, sem guardar os textos reais. O painel conectado começa com até 480 caracteres de contexto, perto do destaque quando possível. A leitura completa reutiliza a ficha com verificação de acesso. Preservamos o conteúdo usado na triagem e na conferência.

**D-375 · Fila entre IAs.** A tela e a ferramenta passar usam a mesma transação e a condição de fila existente. A confirmação vincula escritório, pessoa, IAs, identificadores e versões. A IA de destino ganha acesso pelos trabalhos atribuídos. Não há envio para serviços externos. Os atalhos de conversa abrem páginas sem texto, credencial ou endereço da tela. O navegador guarda só a preferência de recolhimento por perfil e bloco.

**D-376 · Mesa.** Derivar o prazo de triagem da publicação evita duplicar o texto e as permissões. Etiquetas são metadados de busca e não concedem acesso. Preservar o caso para sigilo. Manter modelos no navegador até definir compartilhamento entre pessoas.

**D-377 · Modelos pessoais.** A migração 41 guarda uma coleção por pessoa no banco do escritório. A versão da coleção impede a sobrescrita por outro aparelho desatualizado, inclusive após a última exclusão. Modelos locais são enviados apenas a pedido. Na demonstração valem os limites da visita temporária. Datas e vínculos são definidos a cada uso.

**D-378 · Primeira resposta.** Consultar o primeiro evento de sugestão por agente no histórico indexado da publicação. O último texto pode mudar ou ser removido na decisão humana. Medir desde o registro, incluindo o tempo anterior à ativação da IA. Em caso de empate na entrada, abrir a publicação inserida primeiro. A fila externa mostra o tempo desde a entrada para cada IA que ainda precisa propor.

**D-379 · Acesso pelos vínculos.** Manter a autorização de cada nota por `clausula_visivel` e conferir a escolha no servidor ao gravar. A mesa só percorre origens visíveis do mesmo assunto. A seleção do cliente não pode contornar o sigilo de um assunto já cadastrado.

| Registro | Vínculo e limite |
| --- | --- |
| Cliente | Uma consulta sem assunto permite vínculo direto. Isso não concede à IA acesso ao cadastro inteiro. Com assunto, escolher o assunto ou processo específico. |
| Processo | Conserva o caso interno e seus participantes. Compartilhar um cliente ou etiqueta não dá acesso a outros assuntos. |
| Publicação | O agente de triagem vê entradas novas permitidas. A criação de prazo judicial confere o processo indicado. |
| Prazo e etapas | A atribuição pode incluir uma pessoa na equipe do assunto. A IA executora ganha acesso ao assunto não sigiloso pelo trabalho aberto. Outras tarefas abertas e a permissão de triagem são independentes. |

Antes de remover o caso interno, comparar a visibilidade nota por nota para cada papel, inclusive na ausência de processo, em assunto sigiloso, durante substituição e após conclusão.

**D-380 · Comparação antes da migração.** Execute `uv run python -m prumo.comparar_acesso caminho/para/prumo.db` sobre uma base autorizada que caiba em memória. A origem abre em modo de leitura. Na cópia, reconstruir o assunto dos processos, publicações, prazos e etapas pelos vínculos automáticos de caso, processo, publicação e origem. Cliente, vínculo manual e etiqueta não são pontes de acesso. Manter o assunto original nos registros ambíguos e contar o conflito separadamente. Comparar os conjuntos de notas ativas por perfil ativo no dia, incluindo efeitos indiretos no cliente. O resultado agrega contagens sem nomes ou textos. Saída 1 indica ambiguidade ou vínculo diferente, mesmo quando o acesso final coincide. Um resultado sem diferenças vale para aquela base e data. A regra ainda depende de participantes e sigilo do assunto.

**D-381 · Separação da leitura.** A migração 42 preenche politica_acesso com os identificadores existentes. Gatilhos sincronizam criação, edição e exclusão pela via antiga. A tabela participante continua a guardar os integrantes adicionais. Mantemos o identificador do caso, a escrita pelo cadastro e a conferência de visibilidade privada antes de incluir alguém. A mudança cobre a autorização central de leitura, sem retirar todas as referências ao caso.

O ensaio D-380 atualiza somente a cópia em memória de uma base anterior à 42. Uma visão temporária fornece os valores antigos para comparar com a política persistida. politicas_distintas conta valores divergentes e leituras_distintas conta pares de perfil e registro com leitura divergente antes de reconstruir vínculos. Ambas impedem saída de sucesso.

**D-382 · Prévia de acesso.** Dentro da transação, simular as alterações em um ponto de salvamento, comparar leituras e desfazer a simulação. Ao confirmar, repetir a comparação e conferir o código antes de gravar pelos serviços existentes. A retirada sujeita à espera mostra o efeito futuro estimado e deve ser solicitada separadamente. O cálculo considera os perfis ativos no dia. Tarefas cujo executor perde acesso são sinalizadas e conservam a atribuição para redistribuição humana.

**D-383 · Passagem na mudança de acesso.** Substitui o aviso isolado de D-382. Simular primeiro a composição e depois os repasses. Vincular versões, destinos, notas e alertas à confirmação. Usar a passagem R-88 para registrar e avisar na mesma transação. Comparar o acesso final aos registros anteriores, descontando apenas as novas notas de passagem. A retirada de sigilo com espera continua separada.

**D-384 · Projeção dos repasses.** Reutilizar as estimativas da agenda, excluindo os itens em transferência. Somar cada escolha na ordem de trabalho, apenas dentro do horizonte de sete dias que inclui hoje e acumula atrasos. A estimativa não mede desempenho. Vincular cargas, escolhas e notas à prévia de D-383.

**D-385 · Rascunho de prazo.** A estação recebe minutos agregados e ausências da agenda conforme R-193. No navegador, simular a troca de uma atribuição por vez mantendo os demais itens do rascunho. Não gravar nem conceder acesso durante a simulação. A agenda reflete a última leitura da estação.

**D-386 · Resumo no formulário.** Reutilizar os itens de D-385, com duração integral além da projeção de sete dias. Agrupar por identificador e papel da equipe. O resumo apenas navega até os campos da edição. Manter a gravação conjunta existente.

**D-387 · Recibo de minuta.** Migração 0043. Persistir impressões da chave e do conteúdo e referências ao documento e trabalho na transação da entrega. Revalidar antes de gravar. Manter a montagem do arquivo fora da transação de escrita. A proteção vale na API de minutas.

**D-388 · Cadastro conjunto.** Migração 0044. O serviço central_prazos cria o conjunto e o recibo na mesma transação. Identificar a tentativa por escritório, pessoa e impressão da chave. Comparar o pedido normalizado e guardar só a impressão e os identificadores. Reutilizar registrar no MCP e reservar passar com plano para trabalho já existente.

**D-389 · Autorização de prazos entre canais.** Compartilhar a equipe elegível da central de prazos e incluir papel, versões dos assuntos e perfis escolhidos no código de prévia. Conferir antes de simular as novas atribuições. O canal não faz parte da identidade da pessoa. Aplicar a consulta de fila no serviço de início e entrega, preservando a leitura de recibos autorizados.

**D-390 · Navegação das filas.** Reutilizar os mesmos registros da estação para contagem e lista. O filtro de fila dura até a troca de vista. Reutilizar a seção de decisões do celular e manter os controles de autorização das ações.

**D-391 · Origem da data fatal.** Identificar a data explícita antes de completar os campos com a proposta da publicação. Ajustar o aviso de conferência sem mudar o calendário ou reescrever registros anteriores.

**D-392 · Fila de Cadastro.** Derivar o trabalho das lacunas do processo. Verificar a fila, inserir o lote e registrar a evidência na mesma transação. Rodar a prévia após a gravação. Comparar a ordem dos eventos para reconhecer publicações posteriores à última busca sem prova.

**D-393 · Captura parcial.** Reutilizar a gravação de trabalho e os recibos entre API e MCP. Calcular a identidade a partir do pedido original, independente da data sugerida.

**D-394 · Especialidade explícita.** Usar a função exata cadastrada pelo sócio. Não inferir especialidade de descrições livres. Resolver a fila depois de verificar o recibo, na transação de cadastro.

**D-395 · Recuperação de trabalhos.** Reutilizar a transferência com validação de versões no painel, API e MCP. O único destino humano permitido é a própria pessoa que responde pela IA.

**D-396 · Conferência pessoal.** Identificar documentos recebidos pelo revisor real e datas pelo mesmo critério da caixa. Dar prioridade ao alvo visível antes do limite da lista e abrir a conferência pelo identificador.

**D-397 · Extensões do escritório.** Separar contratos, renderização, apresentação aos agentes e validação de fluxos. O modelo do Word e seus estilos pertencem à geração de um documento. Manter o inventário de riscos em [manutenção](manutencao.md).

**D-398 · Mesa e acesso independente.** Usar módulos nativos no painel e manter as preferências por perfil. Para quem abriu o escritório com IA, reutilizar o convite enviado por e-mail e validar seu consumo na mesma transação que cria o acesso pessoal. A entrada web dispensa senha e chave de agente.

**D-399 · Cobertura funcional.** Reutilizar o guia de assuntos via MCP e API para orientar trabalho externo. Publicar apenas o texto comum no llms.txt. Melhorar a busca da mesa sobre os dados já autorizados, sem novo índice no servidor.

**D-400 · Extensões do cliente.** Distribuir um exemplo executável pelas receitas existentes. O agente adapta o programa no ambiente do escritório. O Prumo não executa código do cliente. O escopo de leitura segue a visibilidade do titular e pode incluir outras fichas. A demonstração consulta só uma ficha quando conectada, e a cópia local não se atualiza nem desaparece com a revogação.

**D-401 · Retomada antes da minuta.** Usar o histórico de eventos e a versão da ficha na mesma transação. Guardar resultados úteis e próximo passo. Consultar o texto apenas no detalhe visível. Sem captura de conversa ou inferência de esgotamento de cota.

**D-402 · Subagentes.** Manter execução, escolha de modelos e agendamento no cliente. Reutilizar a transição de início, o progresso versionado e a entrega protegida por chave de tentativa. O lote não concede reserva temporária nem identidade independente aos subagentes. O MCP mantém o fluxo individual.

**D-403 · Escopo de produto.** Manter as instruções de contribuição em [AGENTS.md](../AGENTS.md) alinhadas aos guias dos agentes dos escritórios. Personalizações de canal, finanças e horas reais ficam em extensões externas. A equipe preserva no Prumo os compromissos jurídicos compartilhados.

**D-404 · Conferência do DJEN.** Uma leitura local compartilhada permite que outra pessoa ou ferramenta retome a conferência sem refazer a coleta. Uma receita sozinha não recupera fontes que nunca responderam. A API expõe o estado de cada fonte sem o texto das publicações. O agente autorizado pode organizar a conferência externa. O escritório valida a fonte original.

**D-405 · Plantão humano.** Manter a decisão de quem divide a triagem no cadastro do escritório. Conferir versão ao mudar a escala e registrar a decisão no histórico. Usar a mesma política de leitura por nota em todos os canais. A designação não implica reserva exclusiva nem transforma o advogado em controlador. A agenda individual segue a data de trabalho e preserva a data fatal.

**D-406 · Conciliação do DJEN.** A origem de cada ato deve sobreviver à troca de coletor, agente e responsável. A migração 46 preserva a primeira busca disponível. A coleta registra outras evidências por código e compara o conteúdo recebido a partir da primeira leitura na nova versão. Reusar a ficha e as permissões existentes nos três canais. A identificação por nome usa os cadernos, sem depender de uma busca nacional por nome de advogado. A cobertura efetiva precisa ser comparada com o diário oficial no piloto.

**D-407 · Decisão concorrente.** A fila pertence ao núcleo porque só o Prumo pode verificar sigilo, destino e versão na mesma transação que cria o prazo. A extensão pode organizar o trabalho. Uma reserva exclusiva deixaria a fila bloqueada quando o agente parasse. Reutilizar a ficha e os vínculos para retomar.

**D-408 · Distribuição de prazos.** A escolha do destinatário precisa sobreviver à troca de agente. A migração 47 registra as versões das regras e a decisão aplicada ao criar o prazo. O serviço compartilha essa avaliação entre os canais. A extensão pode sugerir critérios, sem guardar uma cópia concorrente da política. Simular alterações por padrão e exigir acesso pessoal do plantão, controladoria ou sócio para gravar.

**D-409 · Confirmação do fluxo.** A captura do ato permanece independente. Na confirmação, propagar falhas dos fluxos de prazo novo e dos passos vinculados à validação para a transação do ato. Reutilizar fluxo_item, os vínculos e a ficha com filtro de visibilidade. A extensão executa o trabalho e consulta o progresso sem manter uma segunda agenda.

**D-410 · Fechamento e evidência.** O registro curto é uma declaração humana identificada. Preservar revisão, recusa e reabertura na operação existente. O resumo compartilhado é calculado na leitura, respeita sigilo e não implica confirmação do tribunal. Aplicações externas podem acompanhar e cobrar pendências pelo mesmo contrato.

**D-411 · Recusar a data passada na porta, e não no caderno.** A recusa vale onde alguém digita. Importação, fluxos e rotinas gravam pelo mesmo caminho de antes. Publicação atrasada ficou de fora da recusa: o ato existe, e deixá-lo sem prazo é o erro que o sistema existe para evitar. Rever se aparecerem prazos vencidos vindos de publicação em volume, sinal de captura atrasada.

**D-412 · O fio de prumo como interface.** Substitui o visual verde da mesa (2.52 a 2.72), o azul-marinho das páginas e a D-355 no que trata da aparência. Motivo: dois visuais conviviam, a mesa abria com três caixas fechadas e quatro contadores antes do primeiro prazo, e nada ajudava quem volta de uma interrupção. Agora um arquivo (`traco.css`) guarda cores, letra e medidas; o prazo é o centro; e o peso do prumo marca onde a pessoa parou. O padrão e as fontes estão em [design.md](design.md). Saíram no lugar: a aba Agenda das IAs, a aba Agenda do escritório, o filtro de etiquetas (a busca já as encontra), a escolha de seções em Personalizar, os contadores e os atalhos para sites de IA. Letra Atkinson Hyperlegible Next, licença OFL, servida pelo próprio Prumo: 33 KB, sem dependência nova e sem pedido a terceiros. Descartado: conversa com IA dentro da tela, porque a pessoa já tem a dela; modo escuro, que dobraria a conferência de contraste (rever se alguém pedir no piloto). Rever se, no piloto, a pessoa não achar o próximo prazo em cinco segundos.

**D-413 · O erro aparece antes de chegar a quem usa.** Motivo: duas falhas só apareceram depois do merge (as fotos do site e testes que quebraram com a virada do dia), e a produção ficou duas versões atrás sem ninguém notar. Agora o PR roda também as fotos e o teste no navegador; um banco da versão publicada abre na nova, volta para a publicada e abre na nova de novo (`scripts/ida_e_volta.py`); toda segunda a suíte roda em quatro dias que ainda não chegaram (`calendario.yml`); e o `atualizar.sh` copia, troca, confere a saúde e volta sozinho. O teste com contêineres achou o que a leitura não mostrava: ao baixar a imagem nova, o Docker atual apaga a que está em uso, e sem guardar um nome para ela não haveria volta. **Não entrou:** segurar a etiqueta `latest` por 24 horas. Quem mantém ainda testa direto na última versão; rever quando o primeiro escritório de fora pagar. Saiu no lugar: nada. Não há ferramenta, tipo de nota nem dependência nova, só um parâmetro em `prumo avisar`.
