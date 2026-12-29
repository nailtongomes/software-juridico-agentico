# Vários escritórios num endereço só

Para quem hospeda o Prumo para outros. Um endereço, um servidor, e **um banco para cada escritório**. Quem tem servidor próprio não precisa de nada disto.

## Ligar

Na [instalação](instalacao.md#1-servidor-com-docker), o `.env` fica assim. Num servidor que já existe, acrescente só a linha que falta:

```
PRUMO_URL_PUBLICA=https://prumo.exemplo.com.br
PRUMO_ESCRITORIOS=/dados/escritorios
```

`docker compose up -d`. O registro do servidor mostra dois endereços só seus: a tela de quem hospeda e a conexão da sua IA. Para ver de novo:

```bash
docker compose exec prumo prumo mestre
```

Num provedor sem terminal (Sliplane), acrescente `PRUMO_ROTINAS=1` e copie o endereço do registro. `PRUMO_BANCO`, `PRUMO_ESCRITORIO` e
`PRUMO_PRIMEIRO_SOCIO` deixam de valer.

## Criar um escritório

Na tela, em **Escritórios**, preencha o nome e o sócio. O Prumo mostra um recado pronto, com o convite, para mandar a ele. Já atende: não é
preciso reiniciar. Pelo terminal:

```bash
docker compose exec prumo prumo novo --escritorio "N3W Advocacia" --socio "Ana Silva"
```

O escritório nasce no plano `teste` ([limites.md](limites.md)). Já tinha um Prumo em outro lugar? Leve o pacote ("levar tudo embora"):

```bash
docker compose exec prumo prumo novo --de /dados/pacote.zip
```

O convite se perdeu antes de o sócio entrar? A tela faz outro. Depois que alguém entrou, quem convida é um sócio, na tela Equipe.

## Um laboratório para as IAs de teste

Para uma IA de desenvolvimento testar no endereço de verdade sem chegar perto de cliente:

```bash
docker compose exec prumo prumo novo --laboratorio --plano proprio
```

Sai uma chave por pessoa da equipe inventada (Ana é a sócia). Entregue à IA o endereço `/mcp` e as chaves, uma conexão por pessoa; para um aplicativo que só liga por convite,
use `prumo --em CÓDIGO convite --pessoa "Ana Lima"`.

Ao terminar, a IA chama `recomecar` como Ana. Os testes somem, e a demonstração volta como nova, com as datas do dia. As chaves continuam valendo. Essa ferramenta só existe
no laboratório: nos outros escritórios ela não aparece e, se for chamada, recusa (R-350). Um escritório que já existe não vira laboratório.

Duas cautelas. As chaves são de um escritório de verdade no seu servidor: gastam espaço e chamadas, então suspenda quando não estiver testando. E convite por e-mail, lá, sai de
verdade para quem a IA escrever; só os endereços inventados não recebem.

## Abrir ao público

Com quatro linhas no `.env`, qualquer pessoa cria a própria conta pela página inicial, e o escritório nasce no plano de teste:

```bash
PRUMO_CONTAS=50
PRUMO_RESPONSAVEL=Sua empresa Ltda.
PRUMO_CONTATO=contato@sua-empresa.com.br
PRUMO_ONDE=São Paulo, Brasil
```

`PRUMO_CONTAS` é quantas contas entram sozinhas; as do [teste cego](teste-cego.md) não contam. Os outros aparecem nos termos. Sem o responsável e o contato, a página não abre contas, e `prumo conferir` diz o que falta. Sem `PRUMO_ONDE`, os termos avisam que não se sabe onde fica o servidor.

**Antes de divulgar:**

1. Leia `/termos` como advogado. O texto é um ponto de partida: promete aviso de 30 dias, apagar os dados em até 30 dias após o pedido e não abrir o banco
   de ninguém sem pedido ou ordem judicial. Só publique o que você vai cumprir. Para mudar, edite `src/prumo/telas/termos.html` e a data em `contas.py`.
2. Ligue o e-mail ([como](entrada-no-ar.md)). Sem ele, quem sai da lista de espera só recebe o convite se você mandar.
3. Deixe o diário com [outras máquinas suas](maquinas.md), se tiver: o servidor fica leve, e o CNJ costuma recusar hospedagem.
4. Ligue a cópia fora do servidor e o aviso de falha (`PRUMO_AVISO_URL`).
4. Crie uma conta de teste pelo celular, ligue uma IA e depois suspenda a conta: a vaga volta.

**Acabou a cota?** A página passa a oferecer a lista de espera. Na tela **Escritórios**, toque em "Liberar a conta" em cada um, ou aumente o número e reinicie.

**Suspender.** Também em **Escritórios**, com o motivo. Nada se apaga, a cópia diária continua, e o escritório pode pedir os dados: `prumo --em k7pm exportar`.

**Encerrar e apagar.** A pedido do escritório, em até 30 dias, como dizem os termos. Mande antes os dados, se ele quiser, e suspenda na tela **Escritórios**. Depois:

```bash
docker compose exec prumo prumo apagar k7pm --nome "N3W Advocacia"
```

Sem o nome por extenso, só mostra o que seria apagado. Vão o banco, as cópias deste servidor e o cadastro, **sem volta**. Apague também a pasta dele na cópia de fora. O cadastro ainda
fica nas cópias do banco mestre, que saem sozinhas em 14 dias.

**Quem aceitou os termos.** A tela **Escritórios** mostra o nome, o dia e a versão, e avisa quando já há outra.

## Como se separam

- Cada escritório tem um código sorteado, de 4 letras e números: `k7pm`. Ele vai na frente de todo link, convite e chave de IA: `/convite/k7pm.Qm4…`.
- O código só diz qual banco abrir. **Não dá acesso a nada:** a chave inteira é conferida dentro daquele banco. Trocar o código de uma chave
  a torna inválida.
- O endereço que o advogado cola na IA é o mesmo para todos. Quem diz de qual escritório ele é é o começo do código do convite (`K7PM-ABCDE-FGHJK`).
- Cada um tem o próprio programa ligado em memória, com o próprio banco: não há uma tabela com os casos de todos.

Quem entra no servidor consegue abrir os bancos. Isso vale para qualquer hospedagem: diga ao escritório, e ofereça que ele hospede o próprio.

## Cuidar

```bash
docker compose exec prumo prumo escritorios
```

Mostra código, nome, plano, uso e o que falhou, com os problemas primeiro. É o mesmo que está na tela e na conexão da sua IA. **Casos, clientes e
publicações não aparecem em nenhum dos três.** Para um comando num escritório só, use o código:

```bash
docker compose exec prumo prumo --em k7pm plano assinatura
```

| Se | Acontece |
|---|---|
| o banco de um quebra | só ele responde "fora do ar"; os outros seguem, e ele aparece no topo da lista |
| o banco mestre quebra | a sua tela some; nenhum escritório para |
| o servidor cai | voltam todos juntos; cada um liga na primeira visita, em geral em menos de um segundo |
| `PRUMO_AVISO_URL` está preenchido | um aviso por dia, com o código de quem pede atenção. Nada sobre prazos: isso é de cada um |

**Voltar a cópia de um só.** Cada escritório tem a sua pasta de cópias. Tire o banco com defeito do lugar, sem apagar, e volte:

```bash
docker compose exec prumo mv /dados/escritorios/k7pm/prumo.db /dados/escritorios/k7pm/com-defeito.db
```

```bash
docker compose exec prumo prumo --em k7pm restaurar
```

**Papel timbrado:** ponha o `modelo.docx` do escritório dentro da pasta dele.

## Dez mil num contêiner só?

Medido em 27/12/2026 com 10 mil escritórios inventados, um advogado e 40 casos em cada (6,7 GB em disco), num contêiner de 2 núcleos e 4 GB, com `PRUMO_ABERTOS=600`:

| | Antes (2.9.0) | Agora (2.9.1) |
|---|---|---|
| Subir e atender | 4 min 10 s | 5 s |
| Processador, com ninguém usando | mais de um núcleo, sempre | 0,2%, depois de uns 6 minutos se acomodando |
| Memória | 1 GB com 200 abertos, e subindo | para no teto que você escolher: uns 4 MB por escritório |

**Guardar 10 mil: sim. Atender 10 mil no mesmo dia: ainda não.** O limite é o processador, e não o espaço. Cada advogado que chega e não está na memória custa cerca de um terço de segundo de um núcleo.

| Uso | Primeira resposta (a do meio e a de 5% dos casos) | As seguintes |
|---|---|---|
| 1 conversa nova por segundo | 0,4 s e 2 s | 0,03 s e 1,4 s |
| 2 conversas novas por segundo | 1,6 s e 18 s | 2,8 s e 18 s |
| 20 chamadas soltas por segundo, entre 100 já abertos | | 0,3 s e 0,6 s |

Uma conversa por segundo são 3.600 por hora. Se cada advogado abrir três por dia, e a hora cheia tiver o triplo da média, isso atende uns **3 a 4 mil advogados** num contêiner. É conta, e não medição: o piloto dirá quantas conversas
cada um abre. Houve 4 conexões perdidas em 488 chamadas: o servidor fechava a conexão parada no instante em que ela era reaproveitada. Corrigido na 2.10.0 (D-261). O programa que pedia rodava na mesma máquina.

**Até lá:** mais de um contêiner, cada um com o seu endereço e a sua pasta de escritórios. Não foi medido, mas cada um é um servidor completo. O que falta para um só está no [roadmap](roadmap.md#para-dez-mil-num-contêiner-só).

**O que este teste não mede:** a leitura do diário (o CNJ não foi chamado), e-mail de verdade, disco lento e telas abertas por muita gente. A cópia diária dos 10 mil leva uns 21 minutos.

Para repetir, com [uv](https://docs.astral.sh/uv/) e Docker num Linux. A pasta é só do teste:

```bash
uv run python scripts/carga.py montar carga/e --escritorios 10000 && chmod -R a+rwX carga/e
```

```bash
docker build -t prumo:carga . && docker run -d --name carga --network host --memory 4g --cpus 2 -v "$PWD/carga/e:/dados/escritorios" -e PRUMO_ESCRITORIOS=/dados/escritorios -e PRUMO_ABERTOS=600 prumo:carga
```

```bash
uv run python scripts/carga.py dia --escritorios 10000 --conversas 1 --segundos 60
```

Espere uns 6 minutos depois de subir, até `docker stats` ficar perto de zero. No fim, `docker rm -f carga` e apague a pasta `carga`.

## Quantos cabem

Medido em 25/12/2026, num processo só, com bancos novos e uma visita e uma chamada de IA em cada:

| Escritórios | Memória, todos em uso | Primeira visita depois de reiniciar |
|---|---|---|
| 1 | 140 MB | 0,3 s |
| 10 | 172 MB | 0,3 s |
| 50 | 317 MB | 0,2 s (a pior, 1,3 s) |
| 100 | 495 MB | 0,2 s (a pior, 2 s) |

Quem ninguém abriu desde o último reinício não ocupa memória. Com o teto padrão do contêiner (1,5 GB), 100 escritórios cabem com folga. Banco cheio e muita gente
ao mesmo tempo ainda não foram medidos com uso real.

**Com 60 IAs de 20 escritórios ao mesmo tempo** (26/12/2026, dois núcleos, uma chamada por segundo cada): cerca de 590 chamadas, nenhum erro. A resposta do meio ficou entre 0,5 e 0,7 s, e a caixa de entrada em 1,5 s; 5% passaram
de 8 s, na hora em que todas se ligaram juntas. Com uma de cada vez, 10 a 20 ms. A memória parou em 383 MB. Derrubado no meio da gravação, voltou em 1,9 s, com as 202 gravações confirmadas e todos os bancos íntegros.
