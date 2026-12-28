# O que é livre e o que se contrata

O Prumo é software livre. Você pode instalar, usar e adaptar sozinho, sem pagar a ninguém. Quem preferir pode
contratar quem o mantém.

| | Como |
|---|---|
| **O Prumo inteiro**: caderno, prazos, agenda, publicações do DJEN, telas, conexão com a sua IA | livre: [instalacao.md](instalacao.md) |
| **Implantação**: servidor, computador que lê o diário, dados do sistema antigo, treinamento | contratado |
| **Manutenção**: atualizações, cópias, avisos de falha e pedidos acompanhados | contratado |
| **Hospedagem**: usar no nosso endereço, sem cuidar de servidor | gratuita nesta fase de testes |
| **Guarda de arquivos**, para quem não tem Drive | contratado, em espaço separado (Cloudflare R2) |
| **Captura do DJEN sem o computador do escritório**: histórico, cadernos inteiros, muitas OABs | contratado, em servidores nossos |
| **Captura nos sistemas dos tribunais**, com o acesso do próprio escritório: a única em tempo real | extensão, à parte |
| **Peticionamento** (Alfred), ligado pela [porta de protocolo](portas/executor_tribunal.md) | extensão, à parte |
| **Automações sob medida** para a rotina do escritório | algumas livres, outras contratadas |

**Por que ler muito do DJEN é à parte.** O servidor do Prumo pergunta por OAB, uma vez por dia, e isso é de todos. Cadernos inteiros e anos de histórico pesam,
e o CNJ recusa servidor de hospedagem. De graça, o computador do escritório lê: [como](instalacao.md#o-diário). O programa é um arquivo só (`coletor.py`), baixado do endereço do
próprio escritório, e entrega o que leu pela mesma porta. É esse mesmo arquivo que os nossos servidores rodam para quem contrata: nada fica preso a nós.

**Por que os arquivos ficam no seu Drive.** O Prumo guarda o link, e não o arquivo. É mais leve, e os documentos continuam seus. Quem não tem onde guardar contrata o espaço, e o
Prumo continua vendo só o link.

**Por que a captura logada é à parte.** Cada tribunal tem o seu portal, que muda sem aviso, pede login e exige
infraestrutura própria. É serviço contínuo, não um arquivo que se instala uma vez.

**O que nunca depende de contrato.** Seus dados saem inteiros a qualquer momento com `prumo exportar`, e as
extensões são programas separados: sem elas, o Prumo continua funcionando.

**Contato:** N3 Wizards. O e-mail ou telefone de quem hospeda está nos termos (`/termos`) do seu endereço. Sem ele, abra uma [issue](https://github.com/nailtongomes/software-juridico-agentico/issues) dizendo só que
quer conversar. Ela é pública: não escreva nada sobre clientes ou processos.
