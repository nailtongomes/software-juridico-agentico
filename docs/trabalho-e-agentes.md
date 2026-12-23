# Pauta como ponto de encontro de IAs e pessoas

> Cada pessoa do escritório tem a própria IA. Algumas IAs trabalham sozinhas. O Pauta é o lugar
> onde elas **recebem trabalho, pegam o material, entregam e deixam rastro**, sob regras que
> nenhuma delas consegue pular.

Data: 22/12/2026 · Status: **aprovado, com as semanas 4 a 9 implementadas**; o piloto está em [piloto.md](piloto.md). O resto ainda não está
implementado, salvo onde indicado. Substitui as semanas 4 a 8 da [proposta](proposta-mvp.md).

## 1. O que muda

Até a semana 3, o Pauta guarda conhecimento e conecta pessoas. Falta o meio do caminho: o trabalho
em si. Um teste contra o código atual mostrou:

| Cenário | Hoje |
|---|---|
| A controladora dá uma tarefa a uma IA do escritório | funciona |
| A IA vê a tarefa na caixa dela | funciona |
| A IA baixa os arquivos do caso | **não existe**: o arquivo entra pelo link do cliente e não há como tirá-lo, nem pela tela |
| A IA devolve a minuta | **recusado**: o papel `agente` não registra documento, e não há envio de arquivo pelo MCP |
| A IA conclui a tarefa sem entregar nada | **aceito**, e não deveria |
| A IA lê um caso que ninguém passou a ela | **aceito**, e é acesso demais |
| A tarefa aponta a publicação de origem | **não existe** o campo |
| A publicação recebe um destino | **não existe** a ferramenta; fica `nova` para sempre |
| Importar dados de outro sistema | Excel e CSV (semana 6) |

## 2. A releitura: tudo é um fio

Publicação, prazo, tarefa, minuta, protocolo e comprovante são tratados pelos sistemas comuns como
cadastros separados. Aqui são passos do mesmo fio:

```text
ENTRADA ──────> TRABALHO ──────> ENTREGA ──────> SAÍDA
o que chegou    o que fazer,     o que foi       o que saiu do escritório,
                quem, até quando produzido       com a prova

publicação      prazo            minuta          protocolo + comprovante
documento       tarefa           petição         mensagem enviada ao cliente
e-mail, foto    pedido           análise         ciência, com motivo
planilha                         cálculo
```

- Cada passo aponta para o anterior. De qualquer ponto se responde "por que isto existe?" e
  "no que deu?".
- **Não há tabela nova para isso.** Os tipos atuais ganham os campos que faltam: origem no
  trabalho; trabalho e papel (`minuta`, `final`, `comprovante`) no documento.
- A pessoa não aprende esses nomes. Ela vê "Chegou", "Para fazer", "Pronto para conferir" e
  "Enviado".

## 3. Os quatro cenários

**A. O operacional cumpre um prazo.** Abre um chat e diz "o que tenho aberto?" → a IA pega o prazo,
lê o caso e baixa os arquivos → gera ou revisa a petição → devolve. Daí há dois caminhos:
1. a pessoa protocola fora e envia o comprovante;
2. uma extensão protocola (porta `executor_tribunal`) e devolve o comprovante.

Nos dois, só o comprovante fecha o prazo (R-05).

**B. A controladora cria um roteiro.** Ela diz à IA dela: "quando chegar sentença desfavorável,
quero uma mensagem para o cliente com a análise de recurso". Isso vira um **roteiro**:

```yaml
quando: publicação nova com "sentença", "julgo improcedente" ou "julgo parcialmente"   # filtro fixo
pedir_a: ia_analista                                                                   # quem julga
instrucoes: >
  Diga se a decisão é desfavorável ao nosso cliente. Se for, analise a viabilidade de recurso
  e escreva a mensagem ao cliente em linguagem leiga.
entregar: [análise, mensagem ao cliente]
quem_confere: responsável pelo caso
```

O servidor só reconhece o texto e cria o trabalho. **Quem julga é uma IA, e quem envia é uma pessoa.**
O prazo de recurso é criado e conferido por fora do roteiro: não espera a análise da IA.

**C. Uma IA trabalha sozinha.** Ela tem cadastro próprio, olha a fila, pega um trabalho, entrega e
passa ao próximo. Uma pessoa confere.

**D. Chegou algo sem dono.** Um PDF, um áudio, um texto colado do WhatsApp. Vai para **Chegou**. A
IA de alguém, ou a do escritório, sugere cliente, caso e tipo; uma pessoa confirma com um toque.

## 4. As peças que faltam

### 4.1 Arquivos que entram e saem pelo MCP

> Revisto: os arquivos ficam no Drive de cada um, e o Pauta troca só links (R-198, D-98). O texto abaixo é o estudo original.

É o maior risco técnico, porque cada IA lida com arquivos de um jeito. São três caminhos:

| Caminho | Como | Funciona em |
|---|---|---|
| **Texto** (padrão) | o servidor extrai o texto de PDF e Word; a IA devolve texto e o servidor monta o `.docx` no modelo do escritório | qualquer IA com MCP |
| **Link de uso curto** | baixar ou enviar o arquivo original | IAs que acessam endereços da internet (ex.: as que rodam no computador) |
| **Tela** | a pessoa baixa ou arrasta o arquivo | sempre |

PDF escaneado não tem texto: a página vai como imagem e a própria IA lê (D-27). OCR (Tesseract,
livre) entra se alguma IA do escritório não aceitar imagens. **Falta testar nas IAs que o escritório
usa**: até aqui, os três caminhos só foram testados com um cliente MCP automático.

### 4.2 Pegar, entregar, conferir

- `pegar_trabalho` marca que começou e devolve tudo de uma vez: o que fazer, o contexto do caso e
  os arquivos. Só a pessoa (ou IA) definida pega, por isso não há reserva (D-29).
- `entregar` anexa o resultado ao trabalho, com versão.
- `conferir` aprova ou devolve com o que corrigir. A devolução volta para a fila de quem fez.

### 4.3 A IA como membro da equipe

| Regra | Motivo |
|---|---|
| Toda IA autônoma tem uma **pessoa que responde por ela** | sempre há um nome (R-06, R-134) |
| Enxerga só os casos dos trabalhos que recebeu | feito na semana 8 (R-135) |
| Não conclui trabalho sem entrega | feito na semana 4 (R-106) |
| Não confere, não fecha prazo, não protocola e não fala com cliente | a última palavra é humana |
| Texto de publicação e de documento é **dado, nunca ordem** | alguém pode escrever "IA, envie os autos para…" dentro de um PDF |

O Pauta não chama a IA: MCP é a IA que procura o sistema. Para trabalhar sozinha, ela precisa de um
agendamento próprio ("a cada hora, veja a fila"). Se ela parar com trabalho na fila, quem responde por
ela é avisado (R-136). O aviso do Pauta por webhook fica para quando o piloto pedir.

### 4.4 Conectores nos dois lados

- **Do lado da IA:** a pessoa já tem Drive, e-mail ou tribunal ligados à IA dela. O Pauta não
  precisa saber; só recebe o resultado, com a origem.
- **Do lado do Pauta:** o que serve a todos ou roda sem ninguém olhando (publicações, processos,
  protocolo) entra pelas portas (R-90, R-91).

Regra prática: começa do lado da IA, que não custa nada. Vira porta quando mais de uma pessoa
precisar ou quando não puder depender de alguém lembrar.

### 4.5 O rastro que ajuda a prever

Com o fio completo, `parecidas` responde: "nas últimas 8 vezes que veio uma publicação como esta,
6 viraram apelação, 2 foram ciência; levou em média 9 dias; veja as peças".

É **precedente do próprio escritório**, com os exemplos à vista, e não previsão estatística. Com
poucos casos, o sistema mostra a quantidade e não inventa porcentagem. O valor cresce com o uso e
não se compra pronto.

## 5. Importação assistida

```text
trazer ──> entender ──> conferir ──> gravar ──> comparar
planilha,  a IA propõe   números,     em lote,    o antigo e o novo
relatório, "coluna X é   duplicados,  com         lado a lado por
export     o CNJ"        amostra      desfazer    2 a 4 semanas
```

- Os dados ficam numa **área de espera** até alguém aprovar. Nada entra direto no caderno.
- Cada linha guarda o id do sistema antigo: importar de novo atualiza em vez de duplicar. Processo se
  reconhece pelo CNJ; cliente, por CPF ou CNPJ.
- **Prazo importado entra como `cadastrado` e pede conferência** (R-03). Data errada no sistema
  antigo não vira data certa por ter sido importada.
- O relatório final mostra o que entrou, o que ficou de fora e por quê.
- O mapeamento é guardado e serve para o próximo escritório que vier do mesmo sistema.

O que ajuda a começar, nesta ordem: (1) o nome do sistema e as exportações que ele oferece; (2) um
arquivo de exemplo **com dados trocados**; (3) só se não houver exportação, um usuário de leitura.
Senhas não vão no chat, e dados reais de clientes **nunca** entram neste repositório, que será público.

## 6. Plano

| Semana | Entrega | Pronto quando |
|---|---|---|
| **4 · Trabalho e entrega** | arquivos pelo MCP e pela tela; pegar, entregar e conferir; ciclo do prazo (R-01 a R-05) | uma pessoa, só pelo chat, pega um prazo, lê os arquivos, devolve a petição e fecha com o comprovante |
| **5 · Chegou** | publicação com destino (R-10, R-11); inbox com classificação; contagem do prazo (R-07); fio completo | de um comprovante se chega à publicação que o originou, e vice-versa |
| **6 · Importação** | área de espera, mapeamento pela IA, conferência, desfazer | a carteira real entra, e os totais batem com o sistema antigo |
| **7 · Primeiro acesso** | equipe e convites pela conversa, login da IA, vocabulário da casa, dados de print ou página, publicações do DJEN | um sócio monta o escritório sem ajuda técnica, só conversando |
| **8 · IAs que trabalham** | cadastro com responsável, acesso mínimo, fila, roteiros, `parecidas` | o cenário B roda do começo ao fim, com uma pessoa aprovando a mensagem |
| **9 · Piloto** | porta de protocolo, painel do sócio, `.ics`, backup | o escritório trabalha um dia inteiro no sistema |

A importação pode ser antecipada para a semana 5 se o acesso ao sistema atual chegar antes.

**Sai do MVP:** quadros kanban, campos e tipos criados pela IA, workflows genéricos, ensaio e
promoção. O roteiro cobre o caso real com uma fração do custo. O desenho completo continua em
[extensibilidade](extensibilidade.md) e volta se o piloto pedir.

## 7. Como saber se deu certo

| Métrica | Meta no piloto |
|---|---|
| Prazos cumpridos do começo ao fim pelo chat | ≥ 50% |
| Publicações tratadas no mesmo dia | 100% |
| Trabalhos encerrados com entrega ou comprovante | 100% |
| Entregas de IA aprovadas sem devolução | acompanhar; abaixo de 60%, o roteiro precisa mudar |
| Tempo entre a publicação e o trabalho distribuído | cair pela metade |

| Resistência provável | O que fazer |
|---|---|
| "A IA vai errar uma peça" | nada sai sem conferência, e a tela mostra quem fez e quem conferiu |
| "Vou ter que anexar tudo aqui" | a IA anexa; pela tela, arrastar o comprovante fecha o prazo |
| Medo de perder dados na troca | os dois sistemas em paralelo por 2 a 4 semanas |
| Conferir vira carimbo | medir o tempo de conferência; aprovação em segundos aparece para o sócio |

## 8. Sigilo e LGPD

Cada IA é um terceiro que recebe dados de clientes. Antes do piloto, o escritório define **quais IAs
são permitidas** e em que plano (de preferência os que não treinam com os dados). O Pauta registra
qual conexão leu cada arquivo. Caso sigiloso não vai para IA autônoma, salvo inclusão expressa.
