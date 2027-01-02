# Instalar o Prumo

## Onde instalar

| | Para quê | Diário (DJEN) | Custo aproximado* |
|---|---|---|---|
| **Servidor com Docker**, seu ou alugado (LuraHosting, Contabo) | **o escritório de verdade: recomendado** | por um computador do escritório | de R$ 35/mês, ou US$ 5/mês com 8 GB |
| Contêiner gerenciado (Sliplane) | ninguém quer cuidar de servidor | por um computador do escritório | € 9/mês + imposto |
| Windows, por WSL | experimentar sozinho, com IA instalada no computador | sozinho, com o computador ligado | grátis |
| Render, plano grátis | mostrar a outras pessoas, com dados inventados | não lê | grátis |

\* Pesquisado em dezembro de 2026, em parte por fontes de terceiros. Confira no site antes de contratar.

**O país não resolve o diário.** O CNJ recusa servidor de hospedagem, mesmo no Brasil. Escolha pelo preço, pelo
suporte e pela LGPD, e separe **um computador do escritório para ler o DJEN**: veja [O diário](#o-diário).

**Tamanho.** É um contêiner só. Um servidor com 1 vCPU, **2 GB** e 30 GB de disco dá folga para 10 pessoas. Com 1 GB deve
rodar, sem sobra para os cadernos grandes do diário.

**LGPD.** Desde janeiro de 2026 a ANPD reconhece a União Europeia como adequada (Resolução CD/ANPD 32), o que
simplifica hospedar lá. Render e outros nos EUA: só a demonstração.

## O diário

O servidor guarda, avisa e atende as IAs. Quem lê o DJEN é um computador comum do escritório, na internet do
escritório ou de casa, no Brasil:

```
computador do escritório ──lê──▶ DJEN (CNJ)
          │
          └──entrega──▶ Prumo (servidor) ──▶ "Chegou", IAs e avisos
```

**Preparar, uma vez só (Windows, cinco minutos).** A controladoria ou um sócio abre o link pessoal, toca em
"Buscar publicações" e em "Preparar um computador com Windows". O comando que aparece instala o Python, se
faltar, e agenda a leitura para as 8h; se ela falhar, tenta às 13h. Computador desligado lê quando ligar. Não pede
senha de administrador. Sem o link à mão? Peça à IA: "lê o diário pelo meu computador".

**Mac ou Linux.** Baixe o `coletor.py` do mesmo link e agende. No `cron`, por exemplo:

```
0 8,13 * * 1-5 python3 ~/prumo/coletor.py
```

**Prepare dois computadores**, de pessoas diferentes, se puder. O segundo encontra tudo lido e não faz nada; se o
primeiro faltar, ele cobre.

**Se falhar, alguém fica sabendo:**

| O que falhou | Como aparece | O que fazer |
|---|---|---|
| O CNJ recusou ou não respondeu | alerta na hora, com o motivo | "Buscar publicações", pelo navegador |
| O computador ficou desligado | alerta no dia útil seguinte, no máximo no outro | idem |
| O navegador também não conseguiu | a página mostra o caminho manual | ler em [comunica.pje.jus.br](https://comunica.pje.jus.br) e registrar |
| Ninguém abriu o Prumo para ver o alerta | aviso no celular ou no grupo | configure em [entrada-no-ar.md](entrada-no-ar.md#avisos) |

O servidor também tenta, uma vez por dia. Se a rede dele for aceita, melhor: vira mais um leitor.

## 1. Servidor com Docker

A imagem pronta fica em `ghcr.io/nailtongomes/software-juridico-agentico`. Não precisa baixar o código: numa pasta vazia do
servidor, busque o `compose.yaml`:

```bash
curl -fsSLO https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/compose.yaml
```

Crie ao lado dele um arquivo `.env`:

```
PRUMO_URL_PUBLICA=https://prumo.exemplo.com.br
PRUMO_ESCRITORIO=N3W Advocacia
PRUMO_PRIMEIRO_SOCIO=Ana Silva
PRUMO_VERSAO=teste
```

É para hospedar vários escritórios? As linhas são outras: [varios-escritorios.md](varios-escritorios.md#ligar). E ligue:

```bash
docker compose up -d
```

O convite do sócio aparece no registro. Quem lê o registro vê o convite: abra-o logo.

```bash
docker compose logs prumo
```

O que falta, a qualquer momento:

```bash
docker compose exec prumo prumo conferir
```

**A versão.** `teste` é o que acabou de entrar no projeto. Sem `PRUMO_VERSAO`, vale a última [versão publicada](versoes.md). Com
um número, `2.21.0`, fica parado nele. As versões até a 1.3.0 não têm imagem.

**Atualizar.** O Prumo copia o banco antes de mudá-lo. Se a cópia falhar, ele não muda nada e diz por quê.

```bash
docker compose pull && docker compose up -d
```

**Atualizar com volta automática.** O `atualizar.sh` faz uma cópia, troca a versão e espera ela atender. Se não atender em três minutos, põe a anterior de volta, com os dados, e avisa por
`PRUMO_AVISO_URL`. Baixe uma vez, na pasta do `compose.yaml`:

```bash
curl -fsSLO https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/instalar/atualizar.sh
```

Só para saber se há versão nova, sem mudar nada:

```bash
bash atualizar.sh --ver
```

Para atualizar:

```bash
bash atualizar.sh
```

A versão que falhou não é tentada outra vez até sair a próxima, e o motivo fica em `prumo-falha-NÚMERO.log`, que só você lê: pode ter endereço de convite. Para não esquecer, agende para terça às 22h
com `crontab -e`, trocando a pasta:

```
0 22 * * 2 bash /opt/prumo/atualizar.sh >> /opt/prumo/atualizar.log 2>&1
```

Um número fixo em `PRUMO_VERSAO` continua valendo: aí não há o que atualizar. Se você mesmo baixou a imagem nova antes de rodar o script, ele busca a atual pelo número para poder voltar.

### O HTTPS

O contêiner só atende dentro do servidor, em `127.0.0.1:8000`. Quem põe o HTTPS na frente é o seu proxy.

**Caddy instalado no servidor.** No `Caddyfile`:

```
prumo.exemplo.com.br {
    reverse_proxy 127.0.0.1:8000
}
```

**Caddy em contêiner.** Ele não enxerga o `127.0.0.1` do servidor. Ponha os dois na mesma rede com um `compose.override.yaml` ao lado
do `compose.yaml`, trocando `caddy` pelo nome da rede dele (`docker network ls`), e use `reverse_proxy prumo:8000`:

```yaml
services:
  prumo:
    networks: [default, caddy]
networks:
  caddy: {external: true}
```

**Cloudflare Tunnel (cloudflared), com ou sem Caddy.** No túnel, aponte o endereço para o Caddy ou direto para o Prumo. Se passar pelo
Caddy, o bloco começa com `http://prumo.exemplo.com.br`, porque o certificado já é do Cloudflare. Mais três coisas:

1. **O endereço de quem visita.** Atrás do túnel, todos chegam com o mesmo endereço, e os limites contra abuso não sabem quem é quem. No
   `.env`:

   ```
   PRUMO_IP_DO_VISITANTE=CF-Connecting-IP
   ```

   Só use se o túnel for a única entrada: quem chegasse direto ao servidor poderia inventar esse endereço.
2. **A proteção contra robôs.** A IA do advogado chega de um servidor, e o Cloudflare pode tomá-la por robô: o sintoma é a IA não conseguir
   ligar, com a página abrindo bem no navegador. Em *Security*, veja *Bot Fight Mode* e o bloqueio de *AI bots*, e desligue-os para
   este endereço, ou para o domínio se o seu plano não separar. Confirme em *Security › Events*, onde aparece o que foi barrado.
3. **O 403 de programa simples.** A verificação de integridade do navegador (*Browser Integrity Check*) recusa quem se apresenta como
   `Python-urllib`, que é o padrão do Python. O coletor e as máquinas do Prumo usam outro nome e passam; o programa que uma IA escreve na
   hora, não. Crie uma regra de configuração que a desligue só para este endereço, ou oriente a IA a mandar um `User-Agent` com o nome dela
   (o `/llms.txt` já diz isso). `prumo conferir` avisa quando acontece.

Endereço no ar, dados de clientes ainda não: o caminho até o primeiro dia está em **[entrada-no-ar.md](entrada-no-ar.md)**, e a cópia fora
do servidor em [piloto.md](piloto.md#fora-do-servidor). Mudou o endereço? Troque `PRUMO_URL_PUBLICA`; cada pessoa conecta a IA outra vez.

## 2. Sliplane, ou outro serviço de contêiner

Um contêiner só faz tudo: servidor, diário e cópia. Crie um serviço a partir da imagem do ghcr.io, ou
do repositório (ele acha o `Dockerfile`), e preencha:

| Campo | Valor |
|---|---|
| Volume | montado em `/dados` (**sem ele, os dados somem a cada atualização**) |
| Verificação de saúde | `/saude` |
| `PORT` | `8000` |
| `PRUMO_ROTINAS` | `1` |
| `PRUMO_ESCRITORIO` | `N3W Advocacia` |
| `PRUMO_PRIMEIRO_SOCIO` | `Ana Silva` |
| `PRUMO_URL_PUBLICA` | `https://` + o endereço que o serviço der, ou o seu domínio |

O convite do sócio aparece no registro (*logs*) do serviço. Quem lê o registro vê o convite: abra-o logo.
Enquanto ninguém conectar uma IA, cada reinício faz um convite novo.

- Rode **uma cópia só** do contêiner: o banco é um arquivo.
- Segundo a documentação do Sliplane, serviço com volume para antes de trocar de versão (segundos fora do
  ar), e o volume tem cópia diária deles. As cópias do Prumo ficam no mesmo volume, então o painel continua
  avisando que elas não saíram dali. Baixe uma exportação de tempos em tempos.
- Os servidores ficam na Alemanha e na Finlândia. Para o diário, diga à sua IA: "o servidor está fora do
  Brasil, me ajuda a ler o diário por aqui".

## 3. Windows

1. No GitHub, **Code › Download ZIP**. Extraia a pasta (botão direito › Extrair tudo).
2. Abra a pasta `instalar` e clique duas vezes em **windows.cmd**. Se o Windows alertar sobre arquivo da
   internet, escolha "Mais informações › Executar assim mesmo".
3. Se ainda não houver Linux no Windows, ele instala e pede para reiniciar. Depois, clique em `windows.cmd`
   de novo.

O Prumo passa a ligar junto com o Windows, numa janela minimizada, e ganha um atalho na área de trabalho.
As cópias de segurança ficam em `Prumo-copias`, na pasta do seu usuário. Para atualizar, feche a janela do
Prumo, baixe o ZIP novo e repita.

**Limites:** só abre naquele computador. Claude Code e programas parecidos conectam; o Claude e o ChatGPT do
navegador e do celular, não, porque precisam de um endereço público. Para a equipe, use um servidor.

## 4. Demonstração grátis

No [Render](https://render.com): **New › Blueprint**, escolha o repositório e confirme. O `render.yaml` já
diz o resto. A página inicial mostra seis pessoas inventadas, e em cada uma dá para abrir as telas ou ligar
a própria IA.

- Depois de 15 minutos sem uso o serviço dorme, e o próximo acesso leva cerca de um minuto. **Abra a página
  antes da reunião.**
- Quando dorme, tudo volta ao começo. A IA ligada nela precisa ser ligada de novo.
- Todos mexem no mesmo escritório. Não aceita arquivos, e não se deve digitar dado real.

Para demonstrar no próprio computador:

```bash
PRUMO_DEMO=1 uv run prumo servir
```

O modo de demonstração nunca abre o banco do escritório, nem se for ligado por engano.

## Quando algo não funciona

`prumo conferir` diz o que falta e o próximo passo. No servidor:

```bash
docker compose exec prumo prumo conferir
```

| Aparece | Quase sempre é |
|---|---|
| "não responde" | o domínio não aponta para o servidor, o proxy está parado, ou as portas 80 e 443 estão fechadas |
| A página abre, mas a IA não liga | proteção contra robôs do Cloudflare, em [O HTTPS](#o-https) |
| "não é o Prumo" | o domínio aponta para outro servidor, ou há um site antigo nele |
| "O CNJ recusa este servidor" | é o esperado: prepare um computador do escritório, em [O diário](#o-diário) |
| Perdeu o convite, no Windows | abra o Ubuntu e rode `~/prumo/prumo convite --pessoa "Seu nome"` |
| "Não consigo gravar", "o espaço acabou" | volume não montado, ou disco cheio: abra espaço, e volta sozinho |
| "o Prumo diz que algo parou" | veja a parte. Banco: `prumo socorrer`. Rotinas: `docker compose restart prumo` |
| "PRUMO_… não serve" | o valor está errado no `.env`; a mensagem diz qual e o que pôr |

Fontes: [Sliplane, preços](https://sliplane.io/pricing) e
[serviços](https://docs.sliplane.io/services/deploying-a-service/) ·
[LuraHosting](https://lurahosting.net/vps) · [Contabo, comparador](https://vpsscouter.com/vps/contabo) ·
[Render grátis](https://render.com/docs/free) ·
[ANPD e União Europeia](https://www.mattosfilho.com.br/unico/brasil-ue-protecao-dados-equivalentes/)

## Mais um escritório

No mesmo endereço, com um banco para cada: [varios-escritorios.md](varios-escritorios.md). É uma linha no `.env`, e depois cada escritório nasce pela sua tela ou
com um comando.

Prefere separar de todo? Suba outro serviço igual ao primeiro, com `PRUMO_ESCRITORIO` e `PRUMO_PRIMEIRO_SOCIO` do novo: o convite sai no registro.
