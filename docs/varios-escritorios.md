# Vários escritórios num endereço só

Para quem hospeda o Pauta para outros. Um endereço, um servidor, e **um banco para cada escritório**. Quem tem servidor próprio não precisa de nada disto.

## Ligar

Na [instalação](instalacao.md#1-servidor-com-docker), o `.env` fica assim. Num servidor que já existe, acrescente só a linha que falta:

```
PAUTA_URL_PUBLICA=https://pauta.exemplo.com.br
PAUTA_ESCRITORIOS=/dados/escritorios
```

`docker compose up -d`. O registro do servidor mostra dois endereços só seus: a tela de quem hospeda e a conexão da sua IA. Para ver de novo:

```bash
docker compose exec pauta pauta mestre
```

Num provedor sem terminal (Sliplane), acrescente `PAUTA_ROTINAS=1` e copie o endereço do registro. `PAUTA_BANCO`, `PAUTA_ESCRITORIO` e
`PAUTA_PRIMEIRO_SOCIO` deixam de valer.

## Criar um escritório

Na tela, em **Escritórios**, preencha o nome e o sócio. O Pauta mostra um recado pronto, com o convite, para mandar a ele. Já atende: não é
preciso reiniciar. Pelo terminal:

```bash
docker compose exec pauta pauta novo --escritorio "Silva Advogados" --socio "Ana Silva"
```

O escritório nasce no plano `teste` ([limites.md](limites.md)). Já tinha um Pauta em outro lugar? Leve o pacote ("levar tudo embora"):

```bash
docker compose exec pauta pauta novo --de /dados/pacote.zip
```

O convite se perdeu antes de o sócio entrar? A tela faz outro. Depois que alguém entrou, quem convida é um sócio, na tela Equipe.

## Abrir ao público

Com quatro linhas no `.env`, qualquer pessoa cria a própria conta pela página inicial, e o escritório nasce no plano de teste:

```bash
PAUTA_CONTAS=100
PAUTA_RESPONSAVEL=Sua empresa Ltda.
PAUTA_CONTATO=contato@sua-empresa.com.br
PAUTA_ONDE=São Paulo, Brasil
```

`PAUTA_CONTAS` é quantas contas entram sozinhas. Os outros aparecem nos termos. Sem o responsável e o contato, a página não abre contas, e `pauta conferir` diz o que falta. Sem `PAUTA_ONDE`, os termos avisam que não se sabe onde fica o servidor.

**Antes de divulgar:**

1. Leia `/termos` como advogado. O texto é um ponto de partida: promete aviso de 30 dias, apagar os dados em até 30 dias após o pedido e não abrir o banco
   de ninguém sem pedido ou ordem judicial. Só publique o que você vai cumprir. Para mudar, edite `src/pauta/telas/termos.html` e a data em `contas.py`.
2. Ligue o e-mail ([como](entrada-no-ar.md)). Sem ele, quem sai da lista de espera só recebe o convite se você mandar.
3. Ligue a cópia fora do servidor e o aviso de falha (`PAUTA_AVISO_URL`).
4. Crie uma conta de teste pelo celular, ligue uma IA e depois suspenda a conta: a vaga volta.

**Acabou a cota?** A página passa a oferecer a lista de espera. Na tela **Escritórios**, toque em "Liberar a conta" em cada um, ou aumente o número e reinicie.

**Suspender.** Também em **Escritórios**, com o motivo. Nada se apaga, a cópia diária continua, e o escritório pode pedir os dados: `pauta --em k7pm exportar`.

**Encerrar e apagar.** A pedido do escritório, em até 30 dias, como dizem os termos. Mande antes os dados, se ele quiser, e suspenda na tela **Escritórios**. Depois:

```bash
docker compose exec pauta pauta apagar k7pm --nome "Silva Advogados"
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
docker compose exec pauta pauta escritorios
```

Mostra código, nome, plano, uso e o que falhou, com os problemas primeiro. É o mesmo que está na tela e na conexão da sua IA. **Casos, clientes e
publicações não aparecem em nenhum dos três.** Para um comando num escritório só, use o código:

```bash
docker compose exec pauta pauta --em k7pm plano assinatura
```

| Se | Acontece |
|---|---|
| o banco de um quebra | só ele responde "fora do ar"; os outros seguem, e ele aparece no topo da lista |
| o banco mestre quebra | a sua tela some; nenhum escritório para |
| o servidor cai | voltam todos juntos; cada um liga na primeira visita, em geral em menos de um segundo |
| `PAUTA_AVISO_URL` está preenchido | um aviso por dia, com o código de quem pede atenção. Nada sobre prazos: isso é de cada um |

**Voltar a cópia de um só.** Cada escritório tem a sua pasta de cópias. Tire o banco com defeito do lugar, sem apagar, e volte:

```bash
docker compose exec pauta mv /dados/escritorios/k7pm/pauta.db /dados/escritorios/k7pm/com-defeito.db
```

```bash
docker compose exec pauta pauta --em k7pm restaurar
```

**Papel timbrado:** ponha o `modelo.docx` do escritório dentro da pasta dele.

## Quantos cabem

Medido em 25/12/2026, num processo só, com bancos novos e uma visita e uma chamada de IA em cada:

| Escritórios | Memória, todos em uso | Primeira visita depois de reiniciar |
|---|---|---|
| 1 | 140 MB | 0,3 s |
| 10 | 172 MB | 0,3 s |
| 50 | 317 MB | 0,2 s (a pior, 1,3 s) |
| 100 | 495 MB | 0,2 s (a pior, 2 s) |

Quem ninguém abriu desde o último reinício não ocupa memória. Com o teto padrão do contêiner (1 GB), 100 escritórios cabem com folga. Banco cheio e muita gente
ao mesmo tempo ainda não foram medidos com uso real.
