# Agentes de IA de fora
> "manda esta tarefa para outra IA", "quero que outra IA leia minha pasta", "cria um agente"

**Assistente que trabalha sozinho e aceita conector** (Claude Duet, ChatGPT Dots, Grok Bot): não precisa de agente. A pessoa liga pelo convite dela e escolhe "Ela trabalha sozinha": ele anota, escreve e sugere, e ela decide. Já usou o convite? O sócio manda outro.

**Só levar um trabalho a outra IA e trazer pronto**, sem criar agente nem esperar um sócio:
1. `link_da_tela` "fora", com `de` igual ao id do prazo ou da tarefa; vários, separados por vírgula; vazio, os 10 mais urgentes dela. Só vai o que está com ela.
2. Entregue o `recado`: ela cola na outra IA. Nomes e números vão trocados por rótulos; caso sigiloso não vai. Vale 7 dias. Mostre o que ficou, se ficou.
3. Voltou: a peça vai para conferência. Sem arquivo, o trabalho aparece como “voltou pronto”: mostre à pessoa o que foi dito. Deu o ok, `atualizar` a tarefa para feito; prazo, só com o comprovante.
4. Não voltou em 7 dias: `onde_estamos` mostra. Quer fazer aqui? `pegar_trabalho`.

**Que IAs montar, e a rotina de cada uma:** receita-equipe-de-ias.

**Agente:** uma IA de fora que trabalha sempre para o escritório, por um endereço: lê, faz e envia pela internet. Quem cria é um sócio, na tela.

**Criar:** `link_da_tela` "agentes". Lá a pessoa dá um nome, marca o que o agente pode (fazer tarefas, trazer dados, trazer do tribunal), o limite por dia, e copia o recado para colar na outra IA. O endereço é uma chave: não o peça na conversa.

**Dar uma tarefa**
1. `equipe` mostra se já há um agente. Sem nenhum, crie antes.
2. `registrar` tipo tarefa: `o_que`, `quem` (o agente), `caso` e, no texto, o que você quer pronto, a tese, o tom e o tamanho. Veio de um prazo ou de uma publicação: ponha o id em `origem`. O prazo continua com a pessoa.
3. Só com o ok da pessoa: o que está na tarefa vai para a empresa daquela IA.
4. A minuta volta em `onde_estamos`, para uma pessoa `conferir`. Lei e julgado, cheque na fonte. Devolveu com o motivo: a tarefa volta para o agente.

**Trazer dados de uma pasta** (de outro sistema: `importar` só com `sistema` já dá o pedido pronto)
1. No recado, a pessoa escreve onde estão os dados. No computador, serve um agente que abre pastas, como o Claude Code.
2. O agente manda um assunto por vez: clientes, processos, prazos, tarefas, compromissos, possíveis clientes, conhecimento. O Prumo responde o que não entra e por quê, e ele corrige.
3. Nada entra sozinho. `importar` mostra o que chegou; com o ok do sócio, `decidir` gravar. Saiu errado: `decidir` desfazer.
4. Mandar de novo atualiza, não repete.

**Programa ou extensão que lê o tribunal** entrega publicações, movimentações e processos novos direto em “Chegou” (publicação, processo novo) ou “Mudou” (andamento): `tipos` "receita-coletor".

**O que protege o cliente**
- Nas tarefas, nomes e números viram rótulos, como [Cliente 1], e voltam ao normal na entrega. Um nome solto no texto pode escapar: na tela, "Ver o que ela recebe".
- Caso sigiloso nunca sai.
- Ao trazer dados, a outra IA lê os originais: a pessoa deve usar uma conta que não treine com as conversas.
- O agente não protocola, não encerra prazo, não escreve ao cliente e não vê o resto da carteira.

A outra IA não consegue enviar? A pessoa abre o mesmo endereço no navegador e cola lá o que ela escreveu.
