# Princípios: por que o Têmis é assim

O que continua valendo dos três documentos de planejamento de dezembro de 2026 (proposta, extensibilidade, trabalho e agentes). O resto virou
código, com as razões em [decisoes.md](decisoes.md), ou foi descartado, com o motivo em [roadmap.md](roadmap.md#o-que-foi-descartado-ou-adiado-e-por-quê).
Os textos originais estão no [histórico do repositório](https://github.com/nailtongomes/software-juridico-agentico/tree/bd45d01/docs).

## O que muda em relação ao software jurídico comum

| Comum | Têmis |
|---|---|
| O advogado vai até a tela | a IA dele vai até o sistema; a tela é o plano B |
| Quer ser o lugar de tudo | é o lugar da verdade da equipe; arquivo, e-mail e agenda continuam onde estão |
| Cada advogado é uma ilha | cada um é dono do seu trabalho; pedidos, passagens e conhecimento circulam |
| Mudar exige desenvolvedor | a pessoa pede, a IA propõe, o Têmis ensaia e alguém aprova |

O Têmis não tem IA dentro. **Quem pensa é a IA da pessoa, quem garante as regras é o servidor, e quem decide é gente.** O trabalho difícil fica com a
IA de fora; o nosso serviço continua leve.

## Ponte, e não canal: por que o Têmis não manda WhatsApp

Decisão de 27/12/2026, que faz parte da essência do projeto: **o que os agentes de IA já têm como ferramenta, o Têmis não faz.**

O foco é ser um serviço eficiente de controladoria jurídica: prazos, agendas e publicações, com dados padronizados e confiáveis para uma equipe trabalhar com segurança. O resto é ponte. O agente traz o que quiser e pega o que precisa, dentro do que a pessoa dele pode ver.

O WhatsApp é o exemplo mais pedido, e fica de fora por estes motivos:

- **O agente já tem.** Os oficiais e os não oficiais ligam uma sessão do WhatsApp Web ou o WhatsApp Business. Refazer isso aqui seria uma versão pior da mesma coisa.
- **O número e a conversa são da pessoa.** Ela escolhe a ferramenta, a conta e o custo, e troca quando quiser, sem mexer no Têmis.
- **Mensagem a cliente é ato do advogado.** Quem decide o que vai, quando e para quem é ele, com a IA dele.
- **Pesa e arrisca.** Seriam conta comercial, modelos de mensagem aprovados, sessão aberta, senha guardada e um número que pode ser bloqueado, em cada escritório. Um defeito ali tiraria a atenção do que não pode falhar: o prazo.

O que o Têmis entrega: o relatório, a lista do dia ou a notícia aprovada, já conferidos e só com o que a pessoa pode ver. O agente escreve a mensagem e combina com ela a rotina: por onde, a que horas e para quem. A orientação está na página `email` da ajuda.

O que o Têmis manda sozinho é só por e-mail, e quase só para a equipe: convite, resumo, alarme de prazo e aviso de mudança grande. É a rede de segurança de quem está sem IA naquela hora, e não um canal de conversa.

**A pergunta para todo pedido novo:** a IA da pessoa já faz isso, ou outro programa que ela usa? Então o Têmis não faz: entrega o dado certo e ensina o caminho. Mesmo critério de arquivos (D-98), leitura de e-mail e agenda.

## Tudo é um fio

```text
ENTRADA ──────> TRABALHO ──────> ENTREGA ──────> SAÍDA
o que chegou    o que fazer,     o que foi       o que saiu do escritório,
                quem, até quando produzido       com a prova
```

Publicação, prazo, minuta e comprovante são passos do mesmo fio, e não cadastros separados. De qualquer ponto se responde “por que isto existe?” e
“no que deu?”. É esse histórico que não se compra pronto: com ele, `buscar` mostra as publicações parecidas e o que a casa fez em cada uma, com os
exemplos à vista e sem inventar porcentagem.

## O que veio de quem conhece o ofício

Respostas de 21/12/2026, que viraram regra:

| Tema | Decisão | Regras |
|---|---|---|
| Ciclo do prazo | data interna, revisão, dupla conferência, fechamento só com protocolo | R-01 a R-05 |
| Publicação | sempre tem destino, com motivo | R-10 a R-12 |
| Desdobramentos | um caso, vários processos | R-20, R-21 |
| Controladoria | adiciona direto na agenda, sem aceite | R-31 |
| Falhas mais caras | publicação não lida, prazo contado errado, ninguém responsável | R-11, R-07, R-06 |
| Carga | só indicador; nada é bloqueado | R-80 |
| Alfred e Datalake | são extensões; o núcleo não os conhece pelo nome | R-90, R-91 |

## Sistemas de fora entram por uma porta

O núcleo funciona sem nenhuma extensão. Quem traz ou leva dado conversa por um contrato, e trocar de fornecedor não mexe no Têmis:

| Para quê | Como, hoje |
|---|---|
| Protocolar | porta [`executor_tribunal/v1`](portas/executor_tribunal.md) (Alfred, ou outro) |
| Trazer publicação, andamento e cadastro | o endereço de uma IA ou robô: [entrada-aberta.md](entrada-aberta.md) (Datalake, captura própria) |
| Agenda no celular | `.ics` |

**Começa do lado da IA, que não custa nada.** Vira porta quando mais de uma pessoa precisar, ou quando não puder depender de alguém lembrar.

## O método, sem o nome

O desenho vem da produção enxuta, mas **não se fala em Toyota com o cliente**: fala-se em “prazo parado”, “carga da semana” e “alerta”.

| Ideia | No Têmis |
|---|---|
| Não deixar o erro passar | dupla conferência, destino obrigatório, comprovante |
| Parar e avisar | nada falha em silêncio: o que parou aparece para quem resolve |
| Nivelar a carga | “Quem está com o quê”, sem comparar pessoas |
| Trabalho padronizado | fluxos, com os passos e quem faz |
| Ver o trabalho real | o painel conta o que aconteceu, e não o que alguém declarou |

## Ideias guardadas

Nenhuma está no plano. Voltam se a condição acontecer:

| Ideia | Rever quando |
|---|---|
| Quadro kanban com limite de tarefas por pessoa | um escritório pedir para ver o trabalho em colunas |
| Fluxo com estados e desvios | três escritórios pedirem o mesmo desvio (D-178) |
| Tempo parado em cada etapa, com um resumo do que melhorou | houver três meses de uso real para medir |
| Testar uma mudança só para si antes de valer para todos | uma mudança aprovada atrapalhar a equipe |
| Advogado de outro escritório num caso só | dois escritórios usarem juntos |
| Busca por significado, e não só por palavra | a busca atual não achar o que a pessoa sabe que existe |
| Pacotes de fluxos por área, trocados entre escritórios | dois escritórios da mesma área montarem coisas parecidas |

## De onde pode vir receita

O núcleo é livre. O que se cobra é o que dá trabalho a alguém: hospedar e cuidar (assinatura), implantar com método, extensões por uso (protocolo,
captura) e pacotes prontos por área. A conta para começar está em [limites.md](limites.md#cobrar).
