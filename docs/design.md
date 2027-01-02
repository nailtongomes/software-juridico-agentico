# Padrão de design

Decisão de 02/01/2027 ([D-412](decisoes.md)), que substitui a de 30/12/2026. Quem cria ou muda uma tela parte daqui. `tests/test_celular.py` confere o que dá para conferir sozinho.

## Para quem é

Profissional do Direito, em geral com mais de 40 anos, com pouca intimidade com tecnologia, **interrompido o tempo todo** e sem tempo de ficar numa tela. A tela resolve três perguntas, nesta ordem:

1. **Onde eu parei?**
2. **O que vence primeiro?**
3. **O que eu faço agora com isto?**

O trabalho longo acontece na IA da pessoa, pelo MCP ou pela API. O Prumo não coloca IA dentro da tela: mostra o que é certo, recebe a decisão e entrega o pedido pronto para levar.

## A ideia: o fio de prumo

O prumo é a ferramenta que mostra a linha certa e sempre volta ao mesmo lugar. Aqui ele é a linha do tempo.

- **O fio é o tempo.** Os prazos ficam pendurados nele: atrasados, hoje, amanhã, esta semana, depois.
- **O peso marca onde a pessoa está.** Ele para no prazo aberto. O fio é de latão até ali e cinza dali em diante.
- **Quem sai e volta acha o peso no mesmo prazo**, com “Você parou aqui”.

É o único enfeite permitido, e ele trabalha. Latão não aparece em mais nada.

## As regras

### 1. O prazo é o centro
- A tela abre nos prazos. Publicação, processo e cliente são **ligações opcionais**, sempre na mesma ordem, e o que falta aparece como “Sem processo”, sem alarme.
- Um prazo se lê como frase: “Réplica à contestação. Até **segunda, 4 de janeiro**, em 2 dias. Com Francisco.”
- **Quem manda na posição é a data fatal.** O dia de começar só antecipa o item para “Hoje”; nunca muda a data mostrada.
- Compromisso tem data: entra no mesmo fio.

### 2. Aguentar a interrupção
- O último item aberto fica marcado neste aparelho. Guarda-se só o código do item, nunca nome nem texto.
- Rascunho de prazo sobrevive a recarregar a página e some quando a aba fecha.
- Aviso fica até a pessoa fechar ou fazer outra coisa. **Nada some por tempo.**
- Voltou depois de cinco minutos, a tela se atualiza sozinha e mantém o lugar.
- Nenhuma tarefa exige memória: o que a pessoa precisa para decidir está à vista na hora.

### 3. Um caminho por vez
- **Um botão cheio por tela**, com verbo: “Marcar como cumprido”. O segundo é “Levar para a minha IA”. O resto fica em “Mais opções”.
- Cinco lugares, em palavras: Prazos, Publicações, Processos, Clientes, Escritório. No celular: Hoje, Chegou, Agenda, Mais.
- Uma busca só, que procura em tudo.
- Não se pergunta duas vezes. O que dá para preencher já vem preenchido, e o opcional fica fechado.
- Sempre há um jeito de voltar, e ele diz para onde.

### 4. Ler sem esforço
| | Medida |
|---|---|
| Texto que se lê | 18 px (`--corpo`), em `rem`, para obedecer ao tamanho escolhido no navegador |
| Menor letra | 16 px (`--menor`) |
| Contraste de texto | 7:1 ou mais |
| Alvo de toque | 44 px ou mais; botão principal, 54 |
| Data | dia da semana e mês por extenso; o ano aparece quando não é o corrente |

- Letra **Atkinson Hyperlegible Next**, do Braille Institute, feita para que nenhuma letra se confunda com outra. Vai junto com o Prumo, com a licença, e não busca nada fora.
- Cor nunca é o único sinal: atraso é vermelho **e** diz “Venceu ontem”.

### 5. Poucas cores, cada uma com um serviço
Só se declaram em `src/prumo/estatico/traco.css`.

| Nome | Cor | Serve para |
|---|---|---|
| Bancada | `#e9edf0` | o fundo onde ficam as listas e o alto da página |
| Papel | `#ffffff` | a folha do item aberto e o que está selecionado |
| Tinta | `#17202b` | texto e lugar atual |
| Giz | `#1f4a94` | o que se toca: a linha de giz azul que marca onde cortar |
| Latão | `#a9761f` | só o fio e o peso |
| Risco | `#96190f` | só atraso e falha |
| Máquina | `#07524b` | só o que uma IA fez |

### 6. Não entra
Cartão arredondado em volta de tudo, caixa dentro de caixa, botão em pílula, fundo pastel para cada aviso, etiqueta em maiúsculas, círculo com iniciais, quadro de números, sombra, degradê, ícone de enfeite, emoji, conversa com IA dentro da tela. Número só quando leva a uma decisão, e dentro de uma frase.

## Computador
Duas metades: à esquerda o fio, à direita a folha do item aberto. Cabe em 1440 × 900; cada lado rola sozinho. Há sempre um item aberto, e trocar não faz perder o lugar. O estado do escritório (fechamento, leitura do Diário, filas das IAs) fica em Escritório; havendo problema, uma linha vermelha aparece nos prazos e leva até lá.

## Celular
Uma coluna, com uma mão.
- O alto diz como está o dia. Logo abaixo, o fio. No máximo dois atalhos antes dele.
- As quatro telas ficam embaixo, ao alcance do polegar.
- **Cartões que deslizam** só para 2 a 8 blocos que se resolvem um por vez: cada um com 88% da largura, “2 de 5” e uma ação. A classe é `deslizam`.
- Nunca em carrossel: lista que se busca, formulário, fatal, atrasado e alarme. O que se valida junto fica em lista (D-364).

## Palavras
Frase curta, na língua do advogado, com verbo na ação. O botão e o aviso dizem a mesma coisa: “Marcar como cumprido” responde “Cumprido”. Erro diz o que houve e o que fazer. Em vez de “diga à sua IA que…”, o texto pronto com “Copiar” (R-532).

## De onde vêm as regras

| Regra | Fonte |
|---|---|
| Não há um “design para mais velhos”; há telas que respeitam quem perde cerca de 0,8% de velocidade por ano a partir dos 25 | Nielsen Norman Group, [usuários de meia-idade](https://www.nngroup.com/articles/middle-aged-web-users/) |
| 16 px no mínimo, e mais para quem passou dos 40 | US ODPHP, [Health Literacy Online](https://odphp.health.gov/healthliteracyonline/2016/display/section-3-3/) |
| Retomar leva cerca do dobro do tempo entre ações comuns (3,8 s contra 1,9 s), e o sinal visto antes da pausa ajuda a voltar | Altmann e Trafton, *Task interruption: resumption lag and the role of cues* (2004) |
| O que continua visível na tela serve de lembrete | Iqbal e Horvitz, [CHI 2007](https://www.erichorvitz.com/CHI_2007_Iqbal_Horvitz.pdf) |
| Contraste 7:1, alvo de 44 px, não pedir de novo o que já se informou | [WCAG 2.2](https://www.w3.org/TR/WCAG22/), 1.4.6, 2.5.5 e 3.3.7 |
| Perguntar só o necessário, aceitar o “não sei”, começar tarefa com verbo | [GOV.UK Design System](https://design-system.service.gov.uk/patterns/) |

São estudos gerais, e não com advogados brasileiros. O piloto confirma ou derruba.

## Como saber se deu certo
Com cinco pessoas do piloto, sem ajuda:
1. Em cinco segundos, dizer o que vence primeiro.
2. Interromper por dez minutos: voltar ao mesmo prazo em até dez segundos.
3. Criar um prazo interno em menos de um minuto.
4. Ninguém precisar aumentar a letra do navegador.

## O que ainda não segue o padrão
- O painel da semana e o do dia (`mesa.html`, pelo menu antigo) têm as cores e a letra novas, com letra de 15 px e cartões.
- A página de apresentação do site e as imagens de divulgação seguem o azul-marinho antigo.
