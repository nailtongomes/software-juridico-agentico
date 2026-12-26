# Cliente réu: risco, provisão e acordo a pagar
> "fomos processados", "qual o risco deste processo?", "relatório para a auditoria", "vamos propor acordo"

**Saber da ação antes da citação (radar)**
1. No cliente, `atualizar` com `radar` ["Construtora Horizonte Ltda"]: até 10 nomes, como estão no processo. O Pauta procura cada um no diário todo dia.
2. Achou, vira pergunta em `onde_estamos`, para quem cuida do cliente. É nosso: `triar` com caso abre o caso, o processo e a tarefa de conferir a citação. Não é: descartar, com o motivo, e não volta.
3. Diga o limite: só aparece o que saiu no diário. **Não é citação e não conta prazo.** Confira o Domicílio Judicial Eletrônico (página `fontes`).
4. Nome comum traz homônimo: use o completo. Cliente que só tem caso sigiloso: pergunte antes de ligar, porque a equipe lê o nome nos alertas.

**Chegou processo contra o cliente**
1. Caso com `polo` passivo. Processo com `valor_da_causa` e `ajuizado_em`.
2. Prazo da defesa: página `publicacoes`. Citação fora do diário: página `fontes`.

**Risco de cada processo**
1. Leia o caso e proponha: `registrar` tipo risco com `processo`, `chance` (remota, possivel, provavel), `valor` (quanto o cliente pode perder; não é o valor da causa) e `por_que`, com a decisão ou a prova que sustenta.
2. É sugestão. Quem confirma é o advogado do caso ou um sócio: mostre a ele e, com o ok, `conferir`. Não é isso: `conferir` com certo=false e o motivo.
3. Mudou o processo (sentença, laudo, acórdão)? Registre outra avaliação. A anterior fica no histórico.
4. Terminou? Registre como: `chance` consolidada (perdeu: `valor` é o que ficou a pagar) ou evitada (ganhou ou saiu do processo sem pagar: `valor` é o que se deixou de perder). Perdeu menos do que pediam? `evitado` diz a diferença. Depois do ok, pergunte se encerra o processo.
5. Só o advogado do caso, os sócios e a controladoria veem. Não vai na página nem na mensagem ao cliente, a menos que a pessoa peça e leia antes.

**Relatório do mês**
`painel` com `relatorio` {"tipo": "risco", "cliente": "Construtora", "de": "2026-11"}. Traz a soma por chance, o que mudou desde o mês anterior, o que terminou em perda ou sem perda, e o que o cliente pagou. No fim de cada mês o Pauta guarda os números, e o relatório daquele mês não muda mais.
- Pela regra contábil (CPC 25), perda provável pede provisão, possível vai em nota explicativa e remota não se divulga. Quem lança é a contabilidade do cliente.
- Diga antes o que falta: processos sem avaliação e casos sem `polo`.
- "Todo dia 1, revisar o risco": um fluxo, na página `automatizar`.

**Acordo ou condenação a pagar**
`registrar` tipo valor, com `natureza`, `valor`, `vezes` e `data_prevista`, como na página `autor`. O vencimento entra na agenda e no lembrete de três dias antes, para avisar quem paga. Pagou: `pagou`. Bloqueio e penhora: a mesma nota, com a `natureza` certa.

Não faça sozinha: confirmar risco, oferecer ou aceitar acordo, mandar o relatório ao cliente ou à auditoria.
