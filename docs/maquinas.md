# Máquinas que consultam o diário

O CNJ recusa muitos servidores de hospedagem, e o do Prumo é pequeno. Quem hospeda pode deixar as consultas ao DJEN com **outras máquinas suas**: um computador
do escritório, um mini PC, outro servidor no Brasil. O Prumo pede, a máquina consulta e devolve a resposta sem mexer. Classificar, contar prazo e guardar continua no Prumo.

É opcional. Sem máquina nenhuma, o servidor consulta por conta própria, como antes.

## Ligar

**1. A chave**, uma só para todas, no servidor do Prumo:

```bash
docker compose exec prumo prumo maquina --nova-chave
```

**2. Em cada máquina**, um arquivo só, com Python 3.9 ou mais novo e nada para instalar:

```bash
curl -fsSLO https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/src/prumo/maquina.py
```

```bash
PRUMO_MAQUINAS_CHAVE=a-chave-do-passo-1 python3 maquina.py --porta 8200
```

Ele atende só dentro da própria máquina. Para o Prumo chegar até lá, use um túnel com HTTPS, como o `cloudflared`, sem abrir porta no roteador:

```bash
cloudflared tunnel run --url http://127.0.0.1:8200 maquina-1
```

Deixe os dois ligados sozinhos quando a máquina reiniciar (serviço do sistema, ou Agendador de Tarefas no Windows).

**3. No `.env` do Prumo**, os endereços separados por vírgula, e reinicie:

```bash
PRUMO_MAQUINAS=https://maquina-1.exemplo.com,https://maquina-2.exemplo.com
PRUMO_MAQUINAS_CHAVE=a-chave-do-passo-1
```

**4. Confira.** Faz uma consulta de verdade por cada uma e diz qual não respondeu:

```bash
docker compose exec prumo prumo conferir
```

Fora da sua rede, o endereço precisa ser `https`: com `http`, a chave viajaria aberta, e o Prumo não sobe.

## O que acontece quando uma falha

- **Elas se revezam**, uma consulta para cada, e nenhuma chega sozinha ao limite do CNJ.
- **Falhou**, a seguinte atende na hora. A que o CNJ recusou descansa uma hora; a que caiu, cinco minutos.
- **Nenhuma serviu**, o próprio servidor tenta. Se também não der, vale o aviso de sempre: “diário não lido”, sem falha calada.
- **Quanto cada uma atendeu** aparece em `/medidas`, como “máquina 1”, “máquina 2”.

Cada máquina faz uma consulta por vez, com um segundo de folga: umas 2 mil por hora, no máximo. Com 50 contas e uma OAB cada, uma basta; a segunda é para quando a primeira cair.

## O que elas veem, e o que não fazem

Passam por elas a OAB ou o nome a procurar e as publicações, que são públicas. Não guardam nada, e o registro não diz o que foi consultado. Não chegam a caso, cliente ou agenda.

Com a chave só se faz a consulta de comunicações e a do caderno do dia, no endereço do CNJ. Não é um proxy: qualquer outro pedido é recusado. Vazou a chave? Crie outra e troque
nos dois lados.

## Se a sua máquina recebe tarefas de outro jeito

Uma máquina que é acionada por HTTP e baixa um script para rodar também serve: mande-a baixar o `maquina.py` e deixá-lo ligado. Para ler cadernos inteiros ou o histórico de cinco anos,
que é pesado, o caminho é outro: a [entrada aberta](entrada-aberta.md), em que a máquina manda as publicações prontas.
