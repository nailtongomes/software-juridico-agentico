# Agentes de IA de fora
> "manda este trabalho para outra IA", "quero que outra IA leia minha pasta", "cria um agente"

**Assistente que trabalha sozinho e aceita conector** (Claude Duet, ChatGPT Dots, Grok Bot): não precisa de agente. A pessoa liga pelo convite dela.

**Só levar um trabalho a outra IA e trazer pronto**, sem criar agente:
1. `link_da_tela` "fora", com `de` igual ao id do prazo ou do trabalho; vários, separados por vírgula; vazio, os 10 mais urgentes dela. Só vai o que está com ela.
2. Entregue o `recado`: ela cola na outra IA. Nomes e números vão trocados por rótulos; caso sigiloso não vai. Vale 7 dias. Mostre o que ficou, se ficou.
3. Voltou: a peça vai para conferência. Sem arquivo, o trabalho aparece como “voltou pronto”: mostre à pessoa. Deu o ok, `atualizar` o trabalho para feito; prazo, com registro explícito por mensagem ou link.
4. Não voltou em 7 dias: `onde_estamos` mostra. Quer fazer aqui? `pegar_trabalho`.

**Dar um trabalho fixo a uma IA de fora** (completar cadastros, olhar processos no tribunal): `link_da_tela` "agentes". O sócio escolhe o assento, diz qual IA, copia o recado e cola nela. Função, limite e entrega já vêm prontos. Ele confere o lote do Cadastro em `importar`. Menos de 8 em 10 aceitas, o assento para sozinho.

**Caderninho do assento** ("a IA do cadastro devia…"): `pendencias` com id "cadastro" ou "tribunal" e, em `resposta`, a orientação, com o ok do sócio. O que a IA propõe aparece em `pendencias`: sim, não, renovar ou “mudar: texto”.

**Você mesma fazer, por um momento:** `pegar_trabalho` “cadastro” ou “tribunal”, com o ok da pessoa.

**Que IAs montar, e a rotina de cada uma:** receita-equipe-de-ias.

**Agente à sua escolha:** na mesma tela, em "Outros agentes", o sócio dá um nome, marca o que ele pode (fazer trabalhos, trazer dados, trazer do tribunal) e copia o recado. O endereço é uma chave: não o peça na conversa.

**Dar um trabalho**
1. `equipe` mostra se já há um agente. Sem nenhum, crie antes.
2. `registrar` prazo, `subtipo` interno: `o_que`, `quem` (o agente), `caso` e, no texto, o que você quer pronto, a tese, o tom e o tamanho. Veio de prazo ou publicação: o id em `origem`.
3. Só com o ok da pessoa: o que está no trabalho vai para a empresa daquela IA.
4. A minuta volta em `onde_estamos`, para uma pessoa `conferir`. Lei e julgado, cheque na fonte. Devolveu com o motivo: o trabalho volta para o agente.

**Trazer dados de uma pasta** (de outro sistema: `importar` só com `sistema` já dá o pedido pronto)
1. No recado, a pessoa escreve onde estão os dados.
2. O agente manda um assunto por vez: clientes, processos, prazos, compromissos, conhecimento. O Prumo responde o que não entra e por quê, e ele corrige.
3. Nada entra sozinho. `importar` mostra o que chegou; com o ok do sócio, `decidir` gravar. Saiu errado: `decidir` desfazer.
4. Mandar de novo atualiza, não repete.

**Programa que lê o tribunal:** `tipos` "receita-coletor".

**O que protege o cliente**
- Nos trabalhos, nomes e números viram rótulos, como [Cliente 1], e voltam ao normal na entrega. Confira na tela: "Ver o que ela recebe".
- Caso sigiloso nunca sai.
- Ao trazer dados, a outra IA lê os originais: a pessoa deve usar uma conta que não treine com as conversas.
- O agente não protocola, não encerra prazo, não escreve ao cliente e não vê o resto da carteira.

A outra IA não consegue enviar? A pessoa abre o mesmo endereço no navegador e cola lá o que ela escreveu.
