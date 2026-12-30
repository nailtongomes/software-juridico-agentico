# Padrão de design

Decisão de 30/12/2026 ([D-355](decisoes.md)). Celular e computador servem a momentos diferentes, e cada um tem a sua regra. Quem cria ou muda uma tela parte daqui.

| | No celular | No computador, no painel |
|---|---|---|
| Momento | entre uma audiência e outra, com uma mão | sentado, começando o dia ou cobrando a equipe |
| Pergunta | “o que eu faço agora?” | “como está o escritório?” |
| Forma | **cartões que deslizam para o lado**, um assunto em cada | **tudo organizado e visível numa página só**, sem rolar |
| Efeito | resolver em segundos | impressionar: a pessoa abre e entende o escritório inteiro |

## Celular: cartões que deslizam

Página comprida cansa e esconde o que está embaixo. Blocos do mesmo nível viram cartões lado a lado.

**Usar** quando são de 2 a 8 blocos que se resolvem um por vez, sem comparar: decisões que esperam a pessoa, publicações a validar, os passos do primeiro dia, resumos por assunto.

**Não usar** em:
- lista que se percorre com os olhos ou se busca (processos, clientes, prazos do mês): essa continua na vertical;
- formulário: campo escondido ao lado parece que não existe;
- **fatal, atrasado e alarme:** ficam no alto, sempre à vista, fora do carrossel. Nada que vence pode depender de um gesto.

**Como é:**
1. O cartão ocupa 88% da largura. A ponta do próximo aparece, e é ela que diz “tem mais”.
2. Cada cartão diz onde está: “2 de 5”. Mais de 8, os primeiros e um “ver todos” em lista.
3. Um assunto e uma ação principal por cartão, com botão de pelo menos 44 pontos.
4. O cartão cabe na tela. O que não couber vai para “ver mais”, nunca para uma rolagem dentro dele.
5. Resolveu, o próximo ocupa o lugar. Não anda sozinho.
6. Funciona sem o gesto: pelo teclado e pelo leitor de tela, na ordem em que aparecem.

**Sem cartão:** o que se valida junto, com um ok só, fica em lista (D-364).

No código, a classe é `deslizam`, em `prumo.css`: só CSS, sem biblioteca. No computador os mesmos cartões ficam lado a lado, sozinhos.

## A cara do Prumo, e o que não entra

O nome já diz: a referência é o fio de prumo e a pauta de audiências, e não um aplicativo qualquer.

- **O fio de latão** desce do cabeçalho e separa o dia (ou a hora) do que fazer. Só onde há tempo. Latão não se usa para mais nada.
- **O alto da tela é uma frase** que diz como está o dia, e não o nome da página.
- **As quatro telas ficam embaixo,** em palavras.
- **O que separa é espaço, tamanho de letra e uma linha fina.** Caixa com borda, só no cartão que desliza, no campo de digitar e no comando para copiar.
- **Diga o que fazer, e entregue o comando.** Em vez de “diga à sua IA que…”, o texto pronto com “Copiar” (R-532).
- **Um botão cheio por assunto.** Os outros têm só o contorno.

**Não entra**, porque é o que toda tela feita em série tem: caixa branca arredondada em volta de tudo, caixa dentro de caixa, botão em pílula, fundo pastel para cada aviso, tarja colorida na lateral, etiqueta em maiúsculas, círculo com iniciais, quadro de número grande, sombra, degradê, ícone de enfeite e emoji.

## Computador: o painel numa página só

1. **Cabe em 1440 × 900 sem rolar a página.** Lista grande rola dentro da própria coluna, com o total no alto.
2. **Nada de carrossel** nem de aba que esconda número importante.
3. **Uma resposta em cinco segundos:** o que vence, quem está com o quê e o que espera decisão.
4. **O “uau” vem da ordem e do dado vivo:** a semana inteira da equipe numa grade, o que mudou desde ontem, tudo levando ao item com um toque. Não vem de enfeite, animação nem gráfico que não decide nada.
5. **O item abre ao lado,** e a pessoa não perde o lugar.
6. **Cada papel tem o seu:** sócio, controladoria, secretaria e quem executa (advogado e estagiário). Sem ranking de pessoas.
7. **Escritório vazio também impressiona:** com pouco dado, o painel mostra o que falta e como preencher, e não quadros em branco.

As outras telas, no computador, seguem o painel quando mostram o conjunto. Formulário e leitura continuam numa coluna estreita, que se lê melhor.

## Vale para as duas

Marinho para gente, verde-azulado só para o que uma IA fez, vermelho só para risco de prazo. Letra do sistema, nunca menor que 14 pontos; o texto que se lê tem 16 ou 17. Frase curta, na língua do advogado. A tela é o apoio: o caminho principal é pedir à IA.

## Onde aplicar

| Tela | Situação |
|---|---|
| Listas do escritório e de quem hospeda | já deslizam (2.28.0) |
| Painel de sócio, controladoria, secretaria e operacional no computador | pronto (2.29.0), em `mesa.html` |
| Página do cliente | processos deslizam no celular e ficam ao lado das notícias no computador (2.29.0) |
| Para decidir; publicações em dúvida; outras coisas que chegaram; primeiros dias; pedidos para trazer e levar dados | deslizam (2.30.0) |
| Publicações sem dúvida, com um ok só | lista na vertical (D-364) |
| Processos, clientes, agenda, formulários | na vertical, com a cara nova (2.30.0) |

**Como saber se deu certo:** no celular, 8 em 10 pessoas chegam ao último cartão sem ajuda; no computador, a pessoa responde “o que vence amanhã e com quem está” em cinco segundos.
