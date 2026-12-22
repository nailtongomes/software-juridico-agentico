# O que é livre e o que se contrata

O Pauta é software livre. Você pode instalar, usar e adaptar sozinho, sem pagar a ninguém. Quem preferir pode
contratar quem o mantém.

| | Como |
|---|---|
| **O Pauta inteiro**: caderno, prazos, agenda, publicações do DJEN, telas, conexão com a sua IA | livre: [instalacao.md](instalacao.md) |
| **Scripts recomendados** (DJEN, caderno do tribunal, DataJud) | livres, já vêm no Pauta |
| **Implantação**: servidor, computador que lê o diário, dados do sistema antigo, treinamento | contratado |
| **Manutenção**: atualizações, cópias, avisos de falha e chamados acompanhados | contratado |
| **Captura nos sistemas dos tribunais**, com o acesso do próprio escritório: a única em tempo real | extensão, à parte |
| **Peticionamento** (Alfred), ligado pela [porta de protocolo](portas/executor_tribunal.md) | extensão, à parte |
| **Automações sob medida** para a rotina do escritório | algumas livres, outras contratadas |

**Por que a captura logada é à parte.** Cada tribunal tem o seu portal, que muda sem aviso, pede login e exige
infraestrutura própria. É serviço contínuo, não um arquivo que se instala uma vez.

**O que nunca depende de contrato.** Seus dados saem inteiros a qualquer momento com `pauta exportar`, e as
extensões são programas separados: sem elas, o Pauta continua funcionando.

**Contato:** abra uma [issue](https://github.com/nailtongomes/software-juridico-agentico/issues) dizendo só que
quer conversar. Ela é pública: não escreva nada sobre clientes ou processos.
