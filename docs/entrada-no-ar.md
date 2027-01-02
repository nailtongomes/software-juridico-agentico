# Entrada no ar

Do servidor contratado ao primeiro dia de uso. Cerca de uma semana, com poucas horas por dia. O que medir
depois, a decisão de desligar o sistema antigo e as resistências estão em [piloto.md](piloto.md).

**Três papéis, que podem ser duas pessoas:** quem cuida do **servidor**, o **sócio** que decide e a
**controladoria**, que confere publicações e prazos.

## O placar

Um comando diz o que falta e termina com a resposta: “tudo pronto para abrir”, ou quantos pontos faltam. O sócio vê a mesma lista ao pedir à IA "me ajuda a montar o escritório".

```bash
docker compose exec prumo prumo conferir
```

**Dados reais só entram** sem nenhum `FALTA`, com a cópia fora do servidor e com o ensaio de volta feito.
**O primeiro dia só começa** com a lista inteira em `ok`, ou com cada `atenção` aceita pelo sócio.

## Uma semana antes: o servidor

| Passo | Quem | Pronto quando |
|---|---|---|
| Ligar o Prumo num servidor com Docker (2 GB) e pôr o endereço na frente: [instalacao.md](instalacao.md#1-servidor-com-docker) | servidor | a página abre com HTTPS |
| Preparar **dois computadores do escritório** para ler o DJEN: [instalacao.md](instalacao.md#o-diário) | servidor | "Pronto." no fim, nos dois |
| Ligar os avisos no celular: [abaixo](#avisos) | servidor | o teste chegou |
| Configurar o e-mail dos avisos: [abaixo](#e-mail) | servidor | `ok` no placar |
| Levar as cópias para fora: [piloto.md](piloto.md#fora-do-servidor) | servidor | `ok` no placar |
| Ensaiar a volta: `docker compose exec prumo prumo ensaiar` | servidor | "volta inteira" |

"O CNJ recusa este servidor" é o esperado, em qualquer provedor. O que não pode faltar é um computador do
escritório lendo: **sem isso, pare aqui**.

### Avisos

O alerta dentro do Prumo só ajuda quem abre o Prumo. Escolha para onde mandar uma frase quando algo falhar:

1. Instale no celular o [ntfy](https://ntfy.sh) (livre, sem cadastro) e assine um tema com nome comprido e difícil
   de adivinhar: quem souber o nome lê os avisos. Também servem Slack, Discord, Google Chat ou n8n, pelo endereço
   de webhook de cada um.
2. No `.env` do servidor, `PRUMO_AVISO_URL=https://ntfy.sh/seu-tema`, e `docker compose up -d`.
3. Teste: `docker compose exec prumo prumo avisar`.

Pelo mesmo canal saem os lembretes de abrir e fechar o dia, às 8h e às 18h, só em dia útil e só se houver o que
responder. Para mudar: `PRUMO_LEMBRETES=08:30,17:30`, ou `nenhum`.

O aviso de falha sai uma vez por dia, das 9h às 20h, até alguém resolver, e outra vez quando se resolve. Não leva cliente
nem processo.

### E-mail

Com isto, cada pessoa pode pedir "me avisa por e-mail" e receber o prazo que está vencendo. O servidor manda pela conta
de e-mail do escritório, ou por uma criada só para isso. No `.env`:

```
PRUMO_EMAIL_SERVIDOR=smtp.gmail.com:587
PRUMO_EMAIL_USUARIO=prumo@seu-escritorio.adv.br
PRUMO_EMAIL_SENHA=a-senha-de-aplicativo
```

- **Senha:** no Google e em outros com verificação em duas etapas, crie uma *senha de aplicativo*; a normal é recusada.
  No Microsoft 365, o administrador precisa permitir o envio por SMTP autenticado nessa conta.
- `PRUMO_EMAIL_DE` só é preciso se o remetente for diferente do usuário.
- `docker compose up -d`, e depois `prumo conferir`: ele entra na conta, sem mandar nada, e diz se deu certo.
- Não respondeu? Alguns provedores de VPS bloqueiam a saída de e-mail até você pedir a liberação ao suporte.

Cada um liga o próprio aviso, na conversa com a IA ou na página "Mais", e confirma pelo link que chega. Peça
que olhem o spam na primeira vez. O e-mail não leva cliente, caso nem número de processo (R-199).

**Alarme de fim de dia.** Às 17h, quem faz, quem controla o caso e os sócios recebem um e-mail se um prazo de hoje ainda
estiver sem comprovante (R-210). Só chega a quem confirmou o e-mail: a tela **Equipe** e o `prumo conferir` dizem quem falta.
Para mudar a hora: `PRUMO_ALARME=16:30`, ou `nenhum`.

**Resumo da manhã.** É opcional, e cada um escolhe a hora (R-211). Leva um link que abre a lista da pessoa por 24 horas, sem
senha. Diga à equipe para não encaminhar esse e-mail; quem divide a caixa de entrada com alguém não deve ligar.

**Se o servidor inteiro cair**, ele não consegue avisar. Ponha um vigia de fora no endereço
`https://SEU-ENDERECO/saude`: o [Uptime Kuma](https://github.com/louislam/uptime-kuma) (livre) em outra máquina, ou
um serviço de monitoramento. Ele responde 503 se o banco, o disco ou as rotinas pararem, e diz qual em `partes`. `atencao` vem com 200: o disco está
enchendo, ou o banco de um escritório está em conserto.

### Banco mestre

Só para quem hospeda o Prumo para outros. Com [vários escritórios num endereço](varios-escritorios.md), já vem ligado: pule esta parte. Os pedidos ("falta algo", "não funcionou") chegam a você num banco à parte, em vez de irem para o GitHub. No
`.env`, na mesma pasta do banco do escritório:

```bash
PRUMO_MESTRE=/dados/mestre.db
```

Reinicie e peça o endereço, que é só seu:

```bash
docker compose exec prumo prumo mestre
```

O primeiro link abre a tela; o segundo, com `/mcp` no fim, liga a sua IA. Vazou? Repita com `--cortar`: os anteriores param. A cópia diária leva este banco junto.

## Medidas

O que mostra se funciona, para você e para a IA que ajuda a melhorar o Prumo. Só no servidor que tem o banco mestre. O **código do dia** abre a leitura e muda sozinho à
meia-noite; o de ontem ainda vale até as 6h. Está na página dos pedidos, que abre no celular, ou aqui:

```bash
docker compose exec prumo prumo medidas
```

Mande o código à IA que vai avaliar. Ele só lê, e não abre caso, pedido nem tela. Vazou? `prumo medidas --cortar` troca o de hoje.

| Endereço, com `Authorization: Bearer CÓDIGO` | O que vem |
|---|---|
| `/medidas?dias=30` | por onde começar a melhorar (`melhorar`); publicações por destino e motivo, quantas foram desfeitas; minutos até o primeiro prazo; tempo e erro de cada ferramenta; a ordem das chamadas; consultas ao DJEN por máquina; defeitos |
| `/medidas/testes` | os testes cegos, e em que pé estão |
| `/medidas/testes/1` | tudo de um teste: o que foi sorteado, o relatório, cada chamada com a resposta e como ficou cada escritório. É tudo inventado |

Nos escritórios de verdade, cada um é um número, e não sai nome, processo nem texto. Das chamadas vem a ferramenta, o nome dos campos, se deu certo e quanto levou. Para
olhar antes o que vai: `prumo medidas --ver`. Quem hospeda o próprio Prumo não envia nada a ninguém.

## Diretrizes: o que toda IA precisa saber

Novidade de tribunal, erro a não repetir, roteiro que funciona. Diga à **sua** IA, ligada ao MCP de quem hospeda: “guarda para todos: o Projudi do TJMA passou a exigir certificado,
desde 01/02/2026”. Vale na hora, sem versão nova. A IA de cada escritório encontra junto da página do assunto, pela sigla do tribunal ou pedindo `diretrizes`. Vai com data e fonte, e como
informação: não dispensa conferência nem ok. `/diretrizes` é pública, para quem hospeda o próprio também ler: nunca escreva ali dado de cliente.

### Listas: as opções de todos

Área do direito, sistema do processo, tipo de compromisso e papel do contato são listas. No painel, em “Listas de todos os escritórios”, ou dizendo à sua IA “acrescente
Aeronáutico às áreas”, a opção vale para todos em até um minuto. Tirar não muda o que já foi gravado, e cada escritório acrescenta as suas (R-517 a R-521).

## Três dias antes: equipe e carteira

1. O sócio conecta a própria IA e pede: "me ajuda a montar o escritório". Ela conduz um passo por vez: a **OAB** dele,
   que já mostra os processos; a carteira; a equipe, com a OAB de cada um; e uma ou duas rotinas. O resto fica para quando houver tempo.
2. O diário já traz boa parte dos processos. Para o resto, uma planilha **pequena** primeiro, com uns 10 processos. Confira na tela e só então traga o resto.
   Uma planilha só serve: cliente, parte contrária, processo e próximo prazo na mesma linha. **Leia a lista "Prazos que não entram"**: são os que
   ficaram de fora, com o motivo.
   A planilha aceita os links do Drive (pasta do cliente e do caso). Sem planilha, cole só os números dos processos.
   Quem procurou o escritório e ainda não fechou entra como prazo interno de retornar: é outra lista, no mesmo lugar.
3. "Arruma os cadastros repetidos". Só junte o que tiver certeza.
4. A controladoria confere as datas dos prazos que vieram, um por um, em "Hoje".
5. Compare 10 publicações da última semana com o sistema antigo. **Se faltar uma, não avance:** quase sempre
   é OAB errada ou tribunal fora da lista.

6. O sócio informa na tela Equipe o e-mail em que o escritório recebe documentos, e quem cuida dele lê
   [como funciona](documentos-por-email.md).

## Um dia antes: as pessoas

Diga à sua IA “convida a equipe”: ela mostra os endereços e, com o ok, o Prumo manda um link a cada pessoa. Sem e-mail configurado, ou para mandar pelo WhatsApp, a tela Equipe prepara todos de uma vez. Uma mensagem para mandar no grupo:

> Amanhã começamos a usar o Prumo junto com o sistema atual. Nada sai do sistema atual por enquanto.
> Você só precisa de uma pergunta, de manhã, para a sua IA: **"O que tem para mim?"**
> Se preferir não conversar com a IA, abra o link pessoal que você recebeu: é a mesma lista, com botões.
> Prazo: confira sempre a data que aparece. Dúvida ou coisa estranha, me chame na hora.

Sente 10 minutos com cada pessoa e faça, no aparelho dela, só isto: conectar, perguntar "o que tem para mim?"
e concluir um prazo interno. Não ensine mais nada no primeiro dia.

**Agentes de IA de fora ficam para depois.** A partir da segunda semana, se fizer falta, um sócio cria o
primeiro na tela Agentes de IA.

## O primeiro dia

O passo a passo está em [piloto.md](piloto.md#o-primeiro-dia). Quem cuida do servidor confere o placar às 8h30,
depois da leitura das 8h, e fica disponível até o fim do dia.

## Se algo der errado

O sistema antigo continua valendo, então voltar é barato. **Não espere para ver se melhora.**

| Aconteceu | O que fazer |
|---|---|
| Prazo com data errada, ou publicação que faltou | usar o sistema antigo, avisar todos e entender antes de seguir |
| "Diário não lido" | "Buscar publicações", na própria tela; se não der, [comunica.pje.jus.br](https://comunica.pje.jus.br) |
| Algo do Prumo não funciona como deveria | dizer à IA "avisa quem faz o Prumo", ou usar a tela "Para decidir": o texto aparece antes de sair |
| Celular perdido ou alguém saiu | Equipe › Tirar acesso: vale na hora. Mexeram em algo antes? “Desfaz o que foi feito no nome da Ana hoje” (R-394) |
| O Prumo não abre | `docker compose ps` e `docker compose logs --tail 50` |
| Uma atualização piorou | voltar à versão anterior, abaixo |
| “O banco deste escritório apresentou um defeito” | espere dois minutos: ele [se conserta](piloto.md#quando-o-banco-estraga) e avisa. Continua? `docker compose exec prumo prumo socorrer` |

**Voltar à versão anterior.** Os dados ficam: o banco novo só ganha colunas e tabelas, e a versão anterior
continua abrindo. Cada mudança é testada assim, com ida e volta. O [`atualizar.sh`](instalacao.md#1-servidor-com-docker) volta sozinho. À mão: escolha o número em [versoes.md](versoes.md), ponha no `.env` e ligue de novo:

```
PRUMO_VERSAO=2.21.0
```

```bash
docker compose up -d
```

Se você testou uma versão de quando os arquivos ficavam no servidor: eles continuam em `arquivos`, ao lado do banco, mas
a cópia diária não os leva mais. `prumo conferir` diz quantos são. Leve para o Drive e anote os links nos documentos.

## Depois

- **Toda sexta, 15 minutos:** comparar as publicações dos dois sistemas e olhar o Painel.
- **Não atualize na segunda nem em véspera de prazo.** Prefira terça ou quarta, depois das 18h, com o `atualizar.sh`.
- **Todo mês:** `prumo ensaiar`.
