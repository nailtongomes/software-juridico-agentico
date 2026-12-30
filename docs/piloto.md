# Piloto: do sistema antigo ao Prumo

O caminho até o primeiro dia está em [entrada-no-ar.md](entrada-no-ar.md). Aqui: o dia a dia, o que medir e as
cópias de segurança.

Para 3 a 10 pessoas. Os dois sistemas andam juntos por 2 a 4 semanas; o antigo só sai quando os números
baterem.

## Antes do primeiro dia

| O quê | Como | Pronto quando |
|---|---|---|
| Servidor com HTTPS | [instalacao.md](instalacao.md) | `prumo conferir` não mostra FALTA |
| Diário | um computador do escritório lendo: [instalacao.md](instalacao.md#o-diário) | aparece uma publicação que vocês já conhecem |
| Cópia de segurança | `docker compose exec prumo prumo copiar` | diz "Cópia pronta e conferida" |
| Cópia fora do servidor | seção abaixo | o aviso some do Painel |
| **Ensaio de volta** | `docker compose exec prumo prumo ensaiar` | diz "volta inteira" |
| Equipe, papéis e OABs | "me ajuda a montar o escritório" | todos "Conectado" na tela Equipe |
| Carteira | "trazer os dados do outro sistema" | os totais batem com o sistema antigo |

Não comece sem o ensaio de volta. Cópia que ninguém testou não é cópia.

## O primeiro dia

1. **Cedo.** A controladoria abre **Chegou** e dá destino a cada publicação. Outra pessoa confere a data.
2. **Manhã.** Cada um pergunta à IA: "o que tem para mim?". Quem não quiser conversar abre o link pessoal.
3. **Trabalho.** "Vamos fazer o prazo X": a IA lê, minuta, e outra pessoa confere.
4. **Protocolo.** No site do tribunal, como sempre. O comprovante encerra o prazo.
5. **Às 17h.** Prazo de hoje sem comprovante gera um e-mail a quem faz, à controladoria e aos sócios.
6. **Fim do dia.** O sócio olha o **Painel** por dois minutos e pergunta: o que ficou só no sistema antigo?

Prazo e agenda continuam **também** no sistema antigo até a decisão final.

## A primeira conversa

O sócio conecta a IA e diz **"me ajuda a montar o escritório"**. A IA conduz, um passo por vez:

| Passo | O que ela pergunta | O que ele ganha |
|---|---|---|
| 1. Seus processos | qual a sua OAB? | os processos dele e o que tem prazo, nos últimos 45 dias |
| 2. Carteira | tem uma planilha? "BANCO X" é cliente ou parte contrária? | o que o diário não mostrou, sem digitar |
| 3. Equipe | com quem você divide o trabalho? | cada caso com dono, e o convite de cada um |
| 4. Rotinas | o que se repete e alguém esquece? | o prazo interno aparece sozinho no dia |
| 5. Pasta do escritório | tem uma pasta só com os modelos e as peças de que mais gosta? | toda peça sai com a cara da casa, seja qual for a IA |

Com os cinco, o escritório já anda. Depois, quando houver tempo e um por vez: o que ele já usa, pastas, cópia de segurança e as palavras da casa.

"Agora não" adia o passo por uma semana. Meta: ver os próprios processos no Prumo em até 15 minutos. O diário é lido por
um computador do escritório; se ele não estiver pronto, comece pelo passo 2 com uma planilha.

## As regras da casa

A IA já sabe conduzir cada assunto. O que é próprio do escritório, sócio ou controladoria dita uma vez: "aqui a data de
trabalho é sempre 2 dias úteis antes da fatal; guarde essa regra". A IA de todos passa a seguir, a equipe é avisada, e atualizar o
Prumo não apaga. Comece com duas ou três regras; muitas de uma vez ninguém confere.

No piloto, anote quando a IA errar o caminho ou agir sem consultar a página do assunto. É o que diz qual página melhorar.

## Quem vê o quê

Cada advogado e a secretaria veem só os casos em que estão. Dar um prazo interno a alguém já inclui a pessoa no caso. Para
quem precisa ver todos, menos os sigilosos, o sócio toca em **Deixar ver todos os casos** na tela Equipe.

| O que vão dizer | O que responder |
|---|---|
| "Sumiu um caso que eu via" | peça ao responsável para incluir você, ou ao sócio para abrir |
| "A secretaria não consegue marcar" | se ela cuida da agenda de todos, deixe-a ver todos os casos |
| "Preciso esperar 48 horas para mandar no meu escritório?" | só em quatro atos que custam a voltar; os outros sócios liberam com um toque, e tirar quem não é sócio vale na hora |
| "Vocês estão escondendo coisas?" | é o sigilo do cliente; teses e modelos continuam de todos |
| "Não vou mudar minhas pastas" | não precisa: o padrão vale só para o que for criado |

Na segunda semana, conte quantas vezes alguém pediu para ver um caso. Se passar de uma por pessoa por dia, abra o acesso
de quem mais pediu.

## A rotina

O sistema não organiza ninguém sozinho. O que organiza é a rotina, e ela precisa de **uma pessoa que cuide dela**, em
geral a controladoria.

| Quando | Quem | O quê | Tempo |
|---|---|---|---|
| 8h | cada um | "o que tem para mim?" | 2 min |
| 13h | controladoria | prazo de hoje ainda sem protocolo | 2 min |
| 18h | cada um | "fecha meu dia": feito, fica para depois ou travou | 1 min |
| 18h15 | sócio | “Hoje”: o que parou. “Mais”: quem está cheio | 2 min |

IA que sabe agendar conversas pode fazer isso sozinha às 8h e às 18h. Se o fechamento passar de um minuto, há coisa
demais marcada para o mesmo dia: mude as datas, não as pessoas.

## Em que ordem as pessoas entram

1. **Só o dono, ou quem o representa (1 semana).** Liga a própria IA ao Drive, ao e-mail e à agenda, só para ler, e
   anota onde os prazos moram hoje: planilha, caderno, sistema antigo, cabeça de alguém.
2. **Mais 2 ou 3 pessoas (3 semanas).** Começam pela rotina de cima, sem mudar as pastas que já usam.
3. **Medir.** Compare a primeira semana com a última: prazos quase perdidos, prazos internos parados e publicações sem
   destino. Só então entram os outros.

## O que medir

Os quatro primeiros e o do painel aparecem para sócio e controladoria em "Mais", nos últimos 7 dias.

| Medida | Meta em 2 semanas | Se não chegar |
|---|---|---|
| Publicações com destino em até 1 dia | todas | ver quem é o controlador e quem cobre a falta dele |
| Prazos cumpridos antes do último dia | 8 em cada 10 | olhar a data interna e a carga de cada um |
| Prazos quase perdidos (só no último dia) | cada semana menos | olhar o que travou e com quem |
| Prazos perdidos | nenhum | parar e entender antes de seguir |
| Publicações que só um dos sistemas achou | nenhuma | comparar toda sexta e anotar o motivo |
| Pessoas que abriram o painel | metade ou mais | normal, se elas perguntam tudo à IA; senão, mandar o link no resumo da manhã |
| Pessoas que usaram na semana | todas | conversar uma a uma; ver "usou" na tela Equipe |
| Chamadas com erro da IA (`prumo uso`) | até 5% | ver qual ferramenta e qual aplicativo, e pedir o conserto a quem faz o Prumo |
| Registros em dobro | nenhum | anotar qual IA e o que ela mandou; é defeito, avisar quem faz o Prumo |
| Trabalho da IA que prepara aceito sem correção | metade ou mais | olhar os motivos de devolução: quase sempre falta uma regra da casa |

**Decisão:** duas semanas seguidas sem publicação perdida e sem prazo que só o sistema antigo tinha. Aí o
antigo fica só para consulta. Se não der, a exportação leva tudo embora.

**Para quem cuida do servidor.** `prumo uso --dias 14` mostra em quais ferramentas as IAs erram, sem dizer quem
pediu nem o quê. Antes de recomendar uma IA ao escritório, dê a ela o [roteiro de testes](roteiro-de-testes.md): 30 situações
com dados inventados e o que é falha grave em cada uma. Para comparar modelos sem ninguém olhando, `scripts/frases.py` dá a ela 40 pedidos do
dia a dia num escritório inventado e diz quantos acertou. Funciona com um modelo gratuito no próprio computador.

## Onde costuma haver resistência

| O que se ouve | O que fazer |
|---|---|
| "Mais um sistema para alimentar" | nas primeiras semanas, só a controladoria lança; os outros recebem |
| "Não confio na IA com prazo" | mostrar que a conta aparece inteira e que outra pessoa confere |
| "E se ela fizer algo sozinha?" | ligar no nível "prepara": ela deixa pronto e não decide nada |
| "Minha planilha é uma bagunça" | mandar assim mesmo: nada entra sem ele ver, e dá para desfazer |
| "O sistema fica me mandando tarefa" | rever as rotinas: comece com uma ou duas, e pare a que ninguém faz |
| "Fechar o dia é mais uma obrigação" | mostrar que são três respostas, e que "travou" traz ajuda em vez de cobrança |
| "Mais uma tela para configurar" | não precisa: já vem pronta; quem quiser muda falando com a IA |
| "O painel é para vigiar a gente" | dizer antes: mostra trabalho parado e quem está cheio; não mede horas nem uso |
| "Prefiro meu calendário" | Agenda → "Ver a agenda no calendário do celular" |

## Cópia de segurança

A cópia roda todo dia às 2h (`PRUMO_COPIA_HORA`): copia o banco, abre a
cópia e confere. Ficam 14 diárias, 8 semanais e 12 mensais. Se passar de um dia e meio sem cópia boa, os
sócios e a controladoria veem o alerta.

### Fora do servidor

Escolha um destino que o [rclone](https://rclone.org) aceite (Google Drive, S3, Backblaze B2) e crie dois
destinos na configuração: o do serviço e, por cima, um do tipo `crypt` chamado `prumo`. Assim a cópia sai
cifrada. **Guarde a senha do `crypt` fora do servidor**: sem ela, a cópia não abre.

```bash
docker compose --profile fora run --rm --entrypoint rclone fora config
```

```bash
docker compose --profile fora up -d
```

### Quando o banco estraga

O Prumo percebe, fecha a porta para ninguém gravar à toa e se conserta em minutos (R-413):

| O que houve | O que ele faz | O que se perde |
|---|---|---|
| só um índice estragou | refaz | nada |
| o arquivo estragou, com cópia de menos de 24 horas | volta a mais nova que abrir e guarda o estragado | o que se gravou depois da cópia: no máximo cerca de uma hora |
| cópia mais velha, nenhuma cópia, ou terceira vez no dia | espera você e avisa | depende da sua escolha |

Todos leem por três dias a hora da cópia. Nos dois últimos casos, veja antes o disco e as cópias; depois:

```bash
docker compose exec prumo prumo socorrer
```

### Ensaio de volta

Não toca no banco em uso: abre a cópia mais nova à parte, confere e apaga o ensaio.

```bash
docker compose exec prumo prumo ensaiar
```

Para voltar um dia escolhido, pare os serviços, **mova** o banco
quebrado para outro nome e rode `prumo restaurar` com o caminho de sempre. As chaves voltam como estavam no dia da cópia: se alguém trocou a chave ou perdeu
o acesso depois dela, refaça a troca.

**Ensaiado em 26/12/2026** com o escritório de demonstração (85 notas, 5 casos, 2 prazos, 6 pessoas), fora do servidor de verdade:

| Passo | Levou | Conferido |
|---|---|---|
| `prumo copiar` | 0,5 s | cópia aberta e conferida |
| `prumo ensaiar` | 0,5 s | "volta inteira" |
| `prumo restaurar`, em pasta vazia | 0,5 s | mesmas notas, casos, prazos, pessoas e as 6 chaves |
| `prumo exportar` e `prumo restaurar --de`, em outra pasta | 0,5 s cada | mesmos dados e nenhuma chave, como deve ser |

Repita no seu servidor, com a cópia de fora, antes do primeiro dado real: aqui não havia rede nem banco grande.

## Levar tudo embora

```bash
docker compose exec prumo prumo exportar --para /dados/escritorio.zip
```

Um sócio também baixa pela tela **Equipe → Levar os dados embora**, sem depender do servidor.

O pacote traz uma planilha por tipo (abre no Excel), tudo em JSON, os links dos arquivos e o banco pronto para
outro Prumo. As senhas e conexões não vão. Inclui casos sigilosos e dados de clientes: guarde e apague com cuidado. Pelo comando, vão
também as notas particulares; pela tela, as dos colegas ficam de fora.

### Abrir o pacote em outro lugar

Num Prumo recém-instalado, sem banco ainda:

```bash
prumo restaurar --de escritorio.zip
```

Depois, `prumo convite --pessoa "Ana Silva"`: as conexões não viajam, e o sócio convida os outros. Conferiu? Desligue o antigo.
