# Limites de uso

Para o uso de um escritório, por engano ou por excesso, não derrubar o servidor nem os vizinhos. Regras R-244 a R-253 em
[regras.md](regras.md).

## Os planos

| | `proprio` | `teste` | `assinatura` |
|---|---|---|---|
| Para quem | hospeda o próprio Prumo | hóspede, de graça | hóspede que paga |
| Espaço do banco | sem limite | 200 MB | 2 GB |
| Pessoas | sem limite | 10 | 20 |
| Chamadas da IA de cada um, por minuto | 300 | 60 | 120 |
| Chamadas das IAs do escritório, por dia | sem limite | 3.000 | 20.000 |

200 MB guardam cerca de 17 mil publicações. Um escritório que recebe 50 por dia leva mais de um ano para encher.

O plano fica no banco do escritório. Nenhuma tela, ferramenta ou IA do escritório consegue mudá-lo: só quem hospeda, pela tela dele, pela IA dele
([varios-escritorios.md](varios-escritorios.md)) ou no servidor:

```bash
prumo novo --escritorio "N3W Advocacia" --socio "Ana Silva" --plano teste
```

```bash
prumo --em k7pm plano assinatura
```

```bash
prumo --em k7pm plano teste --banco-mb 400
```

```bash
prumo escritorios
```

A mudança vale na hora, sem reiniciar. O último comando lista todos os hospedados, com espaço, pessoas, chamadas e o último uso.

## O que acontece no limite

| Quando | O que a pessoa vê | O que continua |
|---|---|---|
| 80% do espaço | aviso ao sócio, à controladoria e a quem cuida do servidor | tudo |
| 100% | "o espaço acabou" para todos; texto novo e importação são recusados | publicação, prazo, agenda, tarefa e pedido |
| Perto de 125% | "PAROU": nem publicação e prazo são gravados | ler, levar os dados embora e aumentar o plano |
| Chamadas demais no minuto | a IA é avisada para esperar | as telas, e a IA dos colegas |
| Chamadas do dia | a IA avisa a pessoa | as telas |

Nada é cortado pela metade nem apagado para abrir espaço. O que não cabe é recusado inteiro, com o motivo.

## O que vale em qualquer plano

- **Tamanho:** título até 500 letras, texto até 100 mil (umas 40 páginas). Acima disso é arquivo, e arquivo mora no Drive.
- **IA que sai mudando tudo:** depois de 40 mudanças em 10 minutos, ela para e a pessoa confere.
- **Engano se desfaz:** "volta essa nota como estava". A IA desfaz uma mudança por vez. Nada se apaga de verdade no Prumo.
- **Porta:** pedido grande demais nem é lido, e chutar códigos de convite para em 60 tentativas por minuto.
- **Contêiner:** memória e número de processos com teto (`PRUMO_MEMORIA`, padrão 1,5 GB). Se estourar, reinicia só ele.

## O que os limites não resolvem

- **Ataque de rede com muitos computadores.** Ponha o domínio atrás de um serviço como o Cloudflare, que tem plano grátis.
- **Alguém de dentro com acesso legítimo** que copia o que vê. O histórico mostra quem mudou, não quem leu. Levar tudo de uma vez espera 48 horas e avisa os sócios (R-387); o que já foi baixado não volta.
- **Sócio único.** Não há outro para segurar: valem o e-mail de aviso e a cópia fora do servidor.
- **O disco do servidor.** Some a cota de todos e reserve o dobro: as cópias diárias, semanais e mensais também ocupam.

## Cobrar

Uma conta para começar, com os seus próprios valores: divida o custo mensal do servidor pelos escritórios que cabem nele. Cem
escritórios em uso ocupam uns 500 MB de memória num processo só ([medição](varios-escritorios.md#quantos-cabem)). O custo de máquina
tende a ser pequeno perto do seu tempo de suporte: é ele que deve formar o preço.

Para medir antes de cobrar, olhe `prumo escritorios` por um mês. Quem usa toda semana e passa de metade do espaço é quem pagaria.
