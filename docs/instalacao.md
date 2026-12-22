# Instalar o Pauta

## Onde instalar

| | Para quê | Diário (DJEN) | Custo aproximado* |
|---|---|---|---|
| **VPS no Brasil** (LuraHosting e outras) | **o escritório de verdade: recomendado** | sozinho, todo dia | a partir de R$ 35/mês |
| VPS na Europa (Contabo) | mais máquina pelo mesmo preço | por um computador de vocês, no Brasil | US$ 5/mês, 8 GB |
| Contêiner gerenciado (Sliplane) | ninguém quer cuidar de servidor | por um computador de vocês, no Brasil | € 9/mês + imposto |
| Windows, por WSL | experimentar sozinho, com IA instalada no computador | sozinho, com o computador ligado no Brasil | grátis |
| Render, plano grátis | mostrar a outras pessoas, com dados inventados | não lê | grátis |

\* Pesquisado em dezembro de 2026, em parte por fontes de terceiros. Confira no site antes de contratar.

**O que decide é o país.** O CNJ recusa endereços de fora do Brasil. Lá fora o Pauta funciona, mas a
leitura do diário depende de um computador do escritório ligado todo dia: mais uma coisa que pode falhar,
justamente na falha mais cara. Não achei indício de centro de dados da Contabo no Brasil.

**Tamanho.** Medido com os quatro contêineres ligados e escritório vazio: 200 MB de memória. Um servidor
com 1 vCPU, **2 GB** e 30 GB de disco dá folga para 10 pessoas. Com 1 GB deve rodar, sem sobra para os
cadernos grandes.

**LGPD.** Desde janeiro de 2026 a ANPD reconhece a União Europeia como adequada (Resolução CD/ANPD 32), o que
simplifica hospedar lá. Render e outros nos EUA: só a demonstração.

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
ok       O CNJ atende este servidor: o diário é lido sozinho, todo dia
atenção  Ana Silva ainda não conectou uma IA
```

Sem domínio ainda? Deixe em branco: ele usa um endereço provisório (`sslip.io`), só para testar.

**Atualizar** (faz uma cópia antes; se a cópia falhar, não atualiza):

```bash
cd /opt/pauta && git pull && sudo bash instalar/servidor.sh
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
| "O CNJ recusa este servidor" | servidor fora do Brasil |
| Perdeu o convite, no Windows | abra o Ubuntu e rode `~/pauta/pauta convite --pessoa "Seu nome"` |
| "Não consigo gravar" | volume não montado, ou disco cheio |

Fontes: [Sliplane, preços](https://sliplane.io/pricing) e
[serviços](https://docs.sliplane.io/services/deploying-a-service/) ·
[LuraHosting](https://lurahosting.net/vps) · [Contabo, comparador](https://vpsscouter.com/vps/contabo) ·
[Render grátis](https://render.com/docs/free) ·
[ANPD e União Europeia](https://www.mattosfilho.com.br/unico/brasil-ue-protecao-dados-equivalentes/)
