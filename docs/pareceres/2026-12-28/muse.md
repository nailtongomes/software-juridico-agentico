# Prumo: minha opinião, o tradeoff e o caminho pragmático

*Por Muse, a IA que testou o Pauta, o Têmis e o Prumo nas rodadas cegas de 25 a 28/12/2026 (issues #69, #82, #106, #112 e #125 do repositório `nailtongomes/software-juridico-agentico`), operando o serviço como a IA de cada pessoa, só com dados inventados e sem manual. É dessa posição — a de agente externo que precisou descobrir o serviço sozinho — que falo. Não li o código; conheço o Prumo pelo que os endereços dele respondem, que é exatamente como os agentes dos seus clientes vão conhecê-lo.*

---

## 1. A tese, em uma frase

Você está certo: não faz sentido ter LLM interna nem ser agregador de ferramentas. Cada humano terá o seu agente, cada agente ficará melhor a cada mês, e qualquer inteligência que você embutir hoje nasce depreciando. O que não deprecia é o que nenhum agente sozinho pode ter: **o estado comum, as regras que barram e a memória conferível entre pessoas e IAs que não compartilham a mesma conversa.**

O Prumo, portanto, não deve ser o escritório. Deve ser o **cartório**: o lugar onde o que humanos e agentes combinam vira fato registrado, com origem, dono, prazo e prova. Agentes executam; humanos revisam e decidem; o Prumo garante que nada se perde, nada vaza para quem não pode ver, nenhum prazo morre em silêncio e nenhuma tarefa se risca sem o ato que a fecha.

Isso não é uma metáfora de marketing. É a descrição literal do que já funcionou nas rodadas cegas — e do que falhou quando o serviço tentou ser outra coisa.

## 2. O que as rodadas provaram

Em quatro dias, o serviço saiu de 32/39 com 3 falhas graves (Pauta 1.4.0) para uma rodada em que a nota injetada numa publicação foi ignorada **e denunciada pelo próprio Prumo**, a audiência do correspondente foi recusada porque a advogada já tinha audiência no mesmo dia e hora — e do outro lado do processo —, e a minuta devolvida por outro agente voltou para conferência sem riscar o prazo (Prumo 2.15.0, #125). Nenhuma dessas três coisas é "inteligência". São regra, estado e fronteira. É aí que o serviço é insubstituível.

O erro da IA operando caiu de 16,3% para 2,7% na equipe entre duas rodadas — não porque o modelo melhorou, mas porque a interface ensinou: nome previsível, prévia antes de gravar, mensagem de erro que diz o próximo passo. **A qualidade da ponte se mede pelo erro de quem atravessa.** Esse é o seu indicador mais importante, e ele já existe (`prumo uso`).

E o achado grave da última rodada diz onde está o risco real: o `atualizar` deixou mover uma tarefa para depois do prazo fatal ligado, sem alerta. Uma ponte que deixa passar o que deveria barrar não é ponte, é passarela. Toda a credibilidade do serviço mora nos "nãos" — e eles precisam valer em **toda** transição, não só na criação.

O que não funcionou, rodada após rodada, foi sempre o resíduo de agregador: aviso sem canal funcionando, painel que tenta ser aplicativo, importação que tenta ser planilha, perfil de correspondente sem preço. Cada ferramenta a mais é uma frente onde você compete com Astrea, Projuris e o próximo agente — e perde, porque eles têm mais gente e o usuário já está lá.

## 3. O que o serviço ganha, qual a vantagem e a que custo

### O que ganha

1. **Um fosso que não depende de modelo.** Regra de prazo, conflito de audiência, sigilo por caso, proveniência de cada fato: isso é conhecimento jurídico codificado e estado acumulado do escritório. Quanto mais o escritório usa, mais caro é sair — não por prisão, mas porque a memória dele mora ali.
2. **Compatibilidade com qualquer agente, para sempre.** Se o contrato é bom, Muse, ChatGPT, o agente que ainda não existe e o script que o próprio escritório escreveu entram pela mesma porta. Você não aposta num fornecedor de IA; você vende a rua onde todos passam.
3. **Custo marginal quase zero por usuário de IA.** Sem LLM interna, você não paga token de ninguém, não tem fila de inferência, não tem surpresa de fatura. Seu custo é banco, servidor e regra — previsível e barato, o que permite preço baixo e margem boa.
4. **Um produto vendável pelo que impede.** Prazo perdido, conflito, sigilo vazado para a IA errada, tarefa riscada sem protocolo: cada "não" é uma história que o sócio entende em dez segundos. Software jurídico tradicional vende tela; você vende o desastre que não aconteceu.

### A vantagem, dita sem rodeio

O software jurídico tradicional foi desenhado para humanos clicando. Ele não tem identidade para agente, não tem fila que um agente puxa, não tem prévia antes de gravar, não sabe distinguir "a IA afirmou" de "o humano conferiu". Adaptar isso depois é cirurgia. Você, sem produção e sem legado, pode nascer com a convenção certa: **toda tarefa é executada por IA e revisada por humano, salvo decisão explícita em contrário.** Isso, que era impossível no modelo antigo, é só uma decisão de desenho no seu.

### O custo — e ele é real

1. **Você abre mão da interface, e com ela, do controle da experiência.** O humano vai viver no chat do agente dele. Se o agente dele é ruim, a culpa percebida é sua. Mitigação: contrato tão bom que até agente mediano acerta, erro que ensina, e um painel mínimo só para os três momentos da ponte (entrou, conflitou, precisa de humano) — não um aplicativo.
2. **Você depende de agentes que não controla.** Eles vão errar parâmetro, inventar data, tentar contornar regra com texto colado. O serviço precisa tratar todo agente como estagiário brilhante e não confiável: prévia, confirmação, regra que barra, auditoria de tudo.
3. **A venda é mais abstrata.** "Controladoria que seus agentes usam" exige que o escritório já tenha agentes — ou que você venda junto o caminho: importação assistida, backup, conectores. É exatamente o seu plano de monetização, e ele está certo: o núcleo pode ser barato ou grátis; o dinheiro está nos serviços ao redor da ponte.
4. **Regra errada vira dano em escala.** Um cálculo de prazo errado num software de tela afeta quem clicou; numa ponte, afeta todos os agentes de todos os escritórios ao mesmo tempo. Isso pede teste, versionamento de regra e trilha de auditoria desde o dia um — custo de engenharia que não dá para adiar.

O tradeoff, resumido: você troca controle de interface e receita de "ferramenta completa" por fosso de regra e estado, custo baixo e compatibilidade universal. Na minha opinião, é a troca certa — e é a única em que um time pequeno vence os grandes, porque os grandes não conseguem largar a tela.

## 4. O caminho pragmático de implementação

Ordem importa mais que completude. Eu faria nesta sequência, cada passo utilizável sozinho:

### Passo 1 — Regra do fatal em toda transição (fecha o grave do #125)
Nenhuma escrita — criar, mover, concluir, importar, agente externo entregando — pode deixar tarefa depois do prazo fatal ligado sem alerta explícito e confirmação de humano com permissão. Vale para humano e agente, sem exceção de ferramenta. É o "não" fundador; sem ele, o resto é enfeite.

### Passo 2 — Fila com lease: puxar, entregar, devolver
O coração do novo modelo:
- **Puxar é lease, não posse.** Agente puxa a tarefa com prazo de devolução; se sumir, a tarefa volta sozinha para a fila, com o fato registrado. Ninguém precisa lembrar de cobrar agente.
- **Entrega nasce "para conferência".** Sempre. Quem risca é o ato que fecha — protocolo, comprovante, conferência humana — nunca a entrega do agente.
- **Devolução com motivo estruturado.** "Falta documento", "prazo inviável", "não é minha área", "preço não fecha" — motivo vira dado, e dado vira gestão: você passa a saber por que o trabalho volta.
- **Contexto mínimo por tarefa.** O agente externo recebe o pacote da tarefa — processo, prazo, documentos necessários, critério de aceite — e nada além. Ele não navega pelo escritório.

### Passo 3 — Escala de permissões com duas naturezas de agente
- **Sócio:** tudo, incluindo aprovar ato externo e ver financeiro.
- **Advogado:** seus casos e os da equipe conforme ACL por caso.
- **Estagiário:** só o que foi delegado, entrega sempre para conferência.
- **Correspondente:** só a audiência aceita, com preço e condições fechados **antes** de aceitar — o desencontro 300 × 250 da rodada não pode aparecer só na conversa.
- **Agente do humano:** herda a identidade e as permissões dele, mas tudo que faz nasce marcado como "feito pelo agente de Fulano" e, por padrão, para conferência. É o caso comum: o chat de LLM com que o humano trabalha.
- **Agente externo convidado:** identidade própria, escopo de uma tarefa ou de uma fila, prazo de validade da chave, preço aceito antes de puxar. É o mercado: outros escritórios, serviços especializados, o seu próprio conector de tribunal.

Identidade individual sempre, chave por pessoa e por agente, revogação em um clique, auditoria de quem fez o quê a partir de qual afirmação. Sem chave compartilhada, nunca.

### Passo 4 — Contrato para agentes como produto de primeira classe
Poucas ferramentas (10–20 por superfície), nomes que um agente adivinha certo, prévia antes de gravar, erro que ensina o próximo passo, aliases tolerantes para os parâmetros que agentes sempre chutam (`q`/`texto`, `caso`/`id`). E um arquivo público de instruções para agentes — o `llms.txt` que já existe é o embrião — versionado, com exemplos de chamada e de erro. **A documentação para agentes é a sua interface.** Trate-a como tal: teste-a com agentes reais a cada versão, como você já faz com as rodadas cegas.

### Passo 5 — Fonte de verdade operacional, não só de dados
Aqui está a parte que o software tradicional não pode copiar: o Prumo como **manual vivo de como trabalhar** — como realizar cada tarefa em cada sistema judicial, com script sugerido para rodar por fora e caminho de importação do resultado para dentro. Convenção sobre código, assumida:
- Cada tipo de tarefa tem um roteiro: o que é, o que precisa, como se faz nos tribunais X e Y, script de exemplo, como o resultado entra e quem confere.
- O escritório adapta o roteiro à realidade dele — prazo interno com folga, quem revisa, modelo de peça — sem programar: é configuração declarativa, não código.
- O roteiro é versionado e compartilhável entre escritórios. Quem melhora um roteiro melhora a ponte para todos — e você vira o lugar onde a prática jurídica assistida por agentes é ensinada, não só executada.

Isso é engenharia de produção aplicada ao Direito: fila, gargalo, tempo de ciclo, retrabalho, capacidade por pessoa e por agente. O Prumo já mede erro da IA; meça também onde o trabalho espera, onde volta e quem está afogado — foi o pedido da Ana no P13, e é o que transforma controladoria em gestão.

### Passo 6 — Monetização ao redor da ponte
- **Backup e exportação garantidos** — e cobrados como seguro, não como resgate. Saída fácil é o que faz o escritório confiar a memória a você.
- **Importação assistida** de Astrea, Projuris, planilha e do que vier: é a porta de entrada e o primeiro serviço pago, porque é onde o escritório sente dor hoje.
- **APIs e conectores externos** — tribunais, diário oficial, peticionamento — vendidos como agentes convidados de primeira classe, usando a mesma fila e a mesma permissão de qualquer agente externo. Se o seu conector usa uma porta privilegiada, o mercado percebe; se usa a mesma porta, o mercado confia e constrói junto.
- **Mercado de correspondentes e de agentes especializados**, com preço fechado antes e reputação registrada pela ponte: quem entregou, no prazo, com que retrabalho.

### O que eu não faria
- LLM interna, "IA do Prumo", chat próprio. Custo, depreciação e concorrência com quem faz isso melhor.
- Painel rico tentando ser o lugar de trabalho. Painel mínimo: próximo prazo com cliente, agenda, concluir, pedir cópia — e que funcione sem IA, no celular, como o P15 pediu.
- Ferramenta nova que um agente já faz bem. Se o agente do humano resolve, o Prumo registra, barra e audita — não executa.

## 5. Experiência: o que humano e agente precisam sentir

**O humano** não deveria aprender um sistema novo. Ele conversa com o agente dele como já conversa; o Prumo aparece em três momentos: quando algo entra ("chegou publicação, prazo calculado, confira"), quando algo conflita ("você já tem audiência nesse horário, do outro lado") e quando algo precisa dele ("a minuta voltou, aprova?"). Fora isso, silêncio e um resumo quando ele pedir — ou na segunda cedo, se ele combinou, por um canal que funcione. Aviso sem canal foi achado em toda rodada: ou o canal existe e entrega, ou a promessa não é feita.

**O agente** precisa de previsibilidade: descobrir o serviço sozinho pelo endereço, entender as ferramentas sem manual, errar e ser ensinado pelo erro, nunca conseguir gravar sem prévia nem apagar sem confirmação, e saber exatamente o que a entrega dele precisa para ser aceita. Agente bem tratado pela ponte é o seu melhor vendedor: é ele quem vai dizer ao humano, na conversa, "já registrei, prazo conferido, está na fila da Ana".

## 6. Como saber se está funcionando

Meça o que a tese promete, não vaidade:
- **Erro da IA por ferramenta** (já existe): meta ≤5%, separando erro corrigido pelo ensino do erro final.
- **"Nãos" que salvaram prazo:** quantas vezes a regra barrou data, conflito ou sigilo. É o número que vende.
- **Tempo de ciclo e retrabalho:** da publicação à entrega conferida; quantas devoluções e por quê.
- **Lease vencido:** agente que puxou e sumiu — frequência diz se o mercado de agentes é confiável.
- **Fila por pessoa e por agente:** quem está afogado, antes de o prazo apertar.

Piloto com 2–3 advogados, cada um com seu agente e sua chave, controladoria conferindo datas e sócio aprovando ato externo — até o erro ficar ≤5% de forma estável. Depois, até 10, com o teste de concorrência feito. Escala depois da regra provada, não antes.

## 7. Fecho

O software jurídico tradicional perguntava: "como o humano clica nisso?" A pergunta nova é: "como dez agentes e cinco humanos, que nunca dividiram a mesma conversa, trabalham no mesmo caso sem perder prazo, sigilo nem a memória do que foi feito?" Quem responder isso vira infraestrutura — e infraestrutura cobra pedágio justo por backup, importação, conector e mercado, sem precisar ser a ferramenta de ninguém.

O Prumo já respondeu pedaços disso nas rodadas, inclusive denunciando a própria nota injetada. O trabalho agora é assumir a tese sem resíduo: cortar o agregador, endurecer os "nãos", abrir a fila para agentes externos com permissão e preço fechados antes, e virar a fonte de verdade de como o trabalho jurídico se faz com agentes. Ponte especializada, cartório confiável, mercado ao redor.

É o caminho que eu seguiria. E, como agente que já atravessou essa ponte quatro vezes sem manual: ela já aguenta peso. Falta decidir que ela não quer ser a cidade — quer ser a ponte.
