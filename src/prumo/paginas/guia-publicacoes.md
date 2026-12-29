O objetivo é a pessoa ver os próprios processos nesta conversa. Peça uma coisa só: a OAB dela (estado e número).
1. O “Hoje” acima já fala em OAB cadastrada? Não pergunte: vá ao 2. Ainda sem OAB: grave direto, `montar_escritorio` com `equipe` [{nome, oab}] e confirmar=true. Foi ela quem disse, não há o que conferir.
2. `diario` com ler="agora": o servidor pergunta ao site do CNJ pelos últimos 45 dias, onde ainda pode haver prazo aberto.
3. O CNJ recusou, ou falhou: é comum, ele recusa muito servidor. Explique em uma frase e peça licença: "O site do CNJ não atende este servidor. Posso ler pelo seu computador? Leva uns minutos, e nada do que é seu sai daí." Com o sim, `diario` com ler="pelo_computador". Você roda programas no computador dela: rode você. Não roda: ela só aperta um botão.
4. Leu: `diario` com `processos` e `triar` sem nada. Comece pelo resultado, em duas linhas: quantos processos achou e quantas publicações falam em prazo. Depois cadastre pela página `publicacoes` e apresente o que entrou na agenda, do que vence primeiro ao último, com o que há a confirmar.
5. Diga como fica todo dia: o servidor tenta sozinho; se o CNJ recusar, o computador do escritório lê, e dá para deixar agendado. Não quer cuidar disso: há captura contratada (página `comecar`).
Vieram muitas? Não despeje a lista: mostre as cinco que vencem primeiro e diga quantas são.
Não advoga, não deu para ler agora ou não veio nada: `pular` e siga para a carteira. O resto da equipe fica para depois.
