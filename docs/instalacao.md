# Instalar o Pauta

## Onde instalar

| | Para quê | Diário (DJEN) | Custo aproximado* |
|---|---|---|---|
| **VPS**, no Brasil (LuraHosting) ou na Europa (Contabo) | **o escritório de verdade: recomendado** | por um computador do escritório | de R$ 35/mês, ou US$ 5/mês com 8 GB |
| Contêiner gerenciado (Sliplane) | ninguém quer cuidar de servidor | por um computador do escritório | € 9/mês + imposto |
| Windows, por WSL | experimentar sozinho, com IA instalada no computador | sozinho, com o computador ligado | grátis |
| Render, plano grátis | mostrar a outras pessoas, com dados inventados | não lê | grátis |

\* Pesquisado em dezembro de 2026, em parte por fontes de terceiros. Confira no site antes de contratar.

**O país não resolve o diário.** O CNJ recusa servidor de hospedagem, mesmo no Brasil. Escolha pelo preço, pelo
suporte e pela LGPD, e separe **um computador do escritório para ler o DJEN**: veja [O diário](#o-diário).

**Tamanho.** Medido com os quatro contêineres ligados e escritório vazio: 200 MB de memória. Um servidor
com 1 vCPU, **2 GB** e 30 GB de disco dá folga para 10 pessoas. Com 1 GB deve rodar, sem sobra para os
cadernos grandes.

**LGPD.** Desde janeiro de 2026 a ANPD reconhece a União Europeia como adequada (Resolução CD/ANPD 32), o que
simplifica hospedar lá. Render e outros nos EUA: só a demonstração.

## O diário

O servidor guarda, avisa e atende as IAs. Quem lê o DJEN é um computador comum do escritório, na internet do
escritório ou de casa, no Brasil:

```
computador do escritório ──lê──▶ DJEN (CNJ)
          │
          └──entrega──▶ Pauta (servidor) ──▶ "Chegou", IAs e avisos
```

**Preparar, uma vez só (Windows, cinco minutos).** A controladoria ou um sócio abre o link pessoal, toca em
"Buscar publicações" e em "Preparar um computador com Windows". O comando que aparece instala o Python, se
faltar, e agenda a leitura para as 8h; se ela falhar, tenta às 13h. Computador desligado lê quando ligar. Não pede
senha de administrador. Sem o link à mão? Peça à IA: "lê o diário pelo meu computador".

**Mac ou Linux.** Baixe o `coletor.py` do mesmo link e agende. No `cron`, por exemplo:

```
0 8,13 * * 1-5 python3 ~/pauta/coletor.py
```

**Prepare dois computadores**, de pessoas diferentes, se puder. O segundo encontra tudo lido e não faz nada; se o
primeiro faltar, ele cobre.

**Se falhar, alguém fica sabendo:**

| O que falhou | Como aparece | O que fazer |
|---|---|---|
| O CNJ recusou ou não respondeu | alerta na hora, com o motivo | "Buscar publicações", pelo navegador |
| O computador ficou desligado | alerta no dia útil seguinte, no máximo no outro | idem |
| O navegador também não conseguiu | a página mostra o caminho manual | ler em [comunica.pje.jus.br](https://comunica.pje.jus.br) e registrar |
| Ninguém abriu o Pauta para ver o alerta | aviso no celular ou no grupo | configure em [entrada-no-ar.md](entrada-no-ar.md#avisos) |

O servidor também tenta, uma vez por dia. Se a rede dele for aceita, melhor: vira mais um leitor.

## 1. VPS com Ubuntu ou Debian

Antes: crie no painel do seu domínio um registro **A**, por exemplo `pauta.silva.adv.br`, com o IP do
servidor. Se o provedor tiver firewall, abra as portas 80 e 443.

Enquanto o repositório for privado, o servidor precisa de uma chave só de leitura. Crie a chave:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub
```

Cole a linha em GitHub › repositório › Settings › Deploy keys, sem marcar "Allow write access". Depois:

```bash
git clone git@github.com:nailtongomes/software-juridico-agentico.git /opt/pauta
```

```bash
sudo bash /opt/pauta/instalar/servidor.sh
```

O instalador pergunta o endereço, o escritório e o primeiro sócio. Ele instala o Docker, cuida do
certificado HTTPS, faz a primeira cópia de segurança, mostra o convite do sócio e termina com uma
conferência:

```
ok       https://pauta.silva.adv.br responde com HTTPS e pede login à IA
atenção  O CNJ recusa este servidor, como recusa hospedagem em geral, mesmo no Brasil
atenção  Ana Silva ainda não conectou uma IA
```

Sem domínio ainda? Deixe em branco: ele usa um endereço provisório (`sslip.io`), só para testar.

**Atualizar** para a [versão publicada](versoes.md) mais nova (faz uma cópia antes; se a cópia falhar, não atualiza):

```bash
bash /opt/pauta/instalar/atualizar.sh
```

**Trocar o endereço**: mude `PAUTA_DOMINIO` e `PAUTA_URL_PUBLICA` no `.env` e rode o instalador de novo. Cada
pessoa precisa conectar a IA outra vez.

Servidor pronto? O caminho até o primeiro dia de uso está em **[entrada-no-ar.md](entrada-no-ar.md)**. Antes de
pôr dados de clientes, leve as cópias para fora do servidor: [piloto.md](piloto.md).

## 2. Sliplane, ou outro serviço de contêiner

Um contêiner só faz tudo: servidor, diário e cópia. Crie um serviço a partir do repositório (ele acha o
`Dockerfile`) e preencha:

| Campo | Valor |
|---|---|
| Volume | montado em `/dados` (**sem ele, os dados somem a cada atualização**) |
| Verificação de saúde | `/saude` |
| `PORT` | `8000` |
| `PAUTA_ROTINAS` | `1` |
| `PAUTA_ESCRITORIO` | `Silva Advogados` |
| `PAUTA_PRIMEIRO_SOCIO` | `Ana Silva` |
| `PAUTA_URL_PUBLICA` | `https://` + o endereço que o serviço der, ou o seu domínio |

O convite do sócio aparece no registro (*logs*) do serviço. Quem lê o registro vê o convite: abra-o logo.
Enquanto ninguém conectar uma IA, cada reinício faz um convite novo.

- Rode **uma cópia só** do contêiner: o banco é um arquivo.
- Segundo a documentação do Sliplane, serviço com volume para antes de trocar de versão (segundos fora do
  ar), e o volume tem cópia diária deles. As cópias do Pauta ficam no mesmo volume, então o painel continua
  avisando que elas não saíram dali. Baixe uma exportação de tempos em tempos.
- Os servidores ficam na Alemanha e na Finlândia. Para o diário, diga à sua IA: "o servidor está fora do
  Brasil, me ajuda a ler o diário por aqui".

## 3. Windows

1. No GitHub, **Code › Download ZIP**. Extraia a pasta (botão direito › Extrair tudo).
2. Abra a pasta `instalar` e clique duas vezes em **windows.cmd**. Se o Windows alertar sobre arquivo da
   internet, escolha "Mais informações › Executar assim mesmo".
3. Se ainda não houver Linux no Windows, ele instala e pede para reiniciar. Depois, clique em `windows.cmd`
   de novo.

O Pauta passa a ligar junto com o Windows, numa janela minimizada, e ganha um atalho na área de trabalho.
As cópias de segurança ficam em `Pauta-copias`, na pasta do seu usuário. Para atualizar, feche a janela do
Pauta, baixe o ZIP novo e repita.

**Limites:** só abre naquele computador. Claude Code e programas parecidos conectam; o Claude e o ChatGPT do
navegador e do celular, não, porque precisam de um endereço público. Para a equipe, use uma VPS.

Em Linux, sem Docker: `bash instalar/local.sh`.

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
PAUTA_DEMO=1 uv run pauta servir
```

O modo de demonstração nunca abre o banco do escritório, nem se for ligado por engano.

## Quando algo não funciona

`pauta conferir` diz o que falta e o próximo passo. Na VPS:

```bash
docker compose exec pauta pauta conferir
```

| Aparece | Quase sempre é |
|---|---|
| "não responde" | o domínio não aponta para o servidor, ou as portas 80 e 443 estão fechadas no provedor |
| "não é o Pauta" | o domínio aponta para outro servidor, ou há um site antigo nele |
| "O CNJ recusa este servidor" | é o esperado: prepare um computador do escritório, em [O diário](#o-diário) |
| Perdeu o convite, no Windows | abra o Ubuntu e rode `~/pauta/pauta convite --pessoa "Seu nome"` |
| "Não consigo gravar" | volume não montado, ou disco cheio |

Fontes: [Sliplane, preços](https://sliplane.io/pricing) e
[serviços](https://docs.sliplane.io/services/deploying-a-service/) ·
[LuraHosting](https://lurahosting.net/vps) · [Contabo, comparador](https://vpsscouter.com/vps/contabo) ·
[Render grátis](https://render.com/docs/free) ·
[ANPD e União Europeia](https://www.mattosfilho.com.br/unico/brasil-ue-protecao-dados-equivalentes/)

## Mais um escritório

Um passo cria a pasta do escritório, o banco já atualizado, as configurações e o convite do primeiro sócio:

```bash
pauta novo silva --escritorio "Silva Advogados" --socio "Ana Silva" --endereco https://pauta.silva.adv.br
```

Para começar com os dados de outro Pauta, troque o nome e o sócio por `--de pacote.zip` (veja [piloto.md](piloto.md), “Levar tudo
embora”). O comando mostra onde ficou e como ligar:

```bash
pauta --pasta dados/escritorios/silva servir --tudo --porta 8001
```

Vai hospedar outra pessoa no seu servidor? Acrescente `--plano teste` ao `pauta novo` e veja [limites.md](limites.md).

`--pasta` vale para qualquer comando: `copiar`, `conferir`, `convite`. Cada escritório tem o seu banco e o seu processo, e precisa do
próprio endereço com HTTPS. O Caddy que vem no `compose.yaml` atende um só. Vários escritórios num processo só é a
[issue 28](https://github.com/nailtongomes/software-juridico-agentico/issues/28).

Num provedor de contêiner (Render, Sliplane), o caminho mais simples é outro serviço igual ao primeiro, com `PAUTA_ESCRITORIO` e
`PAUTA_PRIMEIRO_SOCIO` do novo: o convite sai no registro.
