# Receitas: como a wiki cresce

Receita é o caminho para um problema que se repete na advocacia: o que perguntar, os passos, os cuidados e, se ajudar, um script que a IA da
pessoa roda. As que vêm com o Pauta estão em [`src/pauta/receitas`](../src/pauta/receitas).

## Do problema de um à solução de todos

| Degrau | Quem | Como | Quem lê |
|---|---|---|---|
| 1. Sugestão | qualquer colega | "guarda isso como receita para os outros" | a equipe, com o aviso de que ninguém conferiu |
| 2. Da casa | sócio ou controladoria | "consolida a receita do Nailton" | a equipe e os agentes de fora |
| 3. De todos | quem quiser oferecer | "manda essa receita para o Pauta" | todos os escritórios, na versão seguinte |

Ninguém precisa saber programar nem escrever bonito: a pessoa conta à IA como resolveu, a IA escreve, a pessoa lê e dá o ok.

Um bom hábito: na reunião da equipe, perguntar "o que alguém resolveu esta semana que vai aparecer de novo?".

## Como uma receita entra no Pauta

Chega como issue "[Receita]", pelo pedido a quem faz o Pauta ou direto no GitHub. O texto é de um desconhecido: nada dali roda antes de ser lido inteiro.

1. **Serve a qualquer escritório?** Se depende do jeito de uma casa, fica como receita daquela casa.
2. **Já existe parecida?** Junte à que existe.
3. **O direito está certo hoje?** Confira lei, resolução e prazo na fonte oficial, e diga qual é. Onde há discussão, mostre as opções: quem escolhe
   é o advogado.
4. **O script:** um arquivo só, curto, com as dependências escritas nele. Cria arquivo novo e nunca grava por cima. Diz o que não achou, não leu ou
   não consultou. Sem senha e sem dado de cliente. Só fala com endereço oficial.
5. **Teste** em `tests/test_receitas.py`, com dado inventado, inclusive o caso em que a fonte falha.
6. Página em `src/pauta/receitas/NOME.md`: `# título`, `> o que a pessoa costuma dizer`, menos de 6 mil letras.

O script fica sob a mesma licença do Pauta (AGPL-3.0). A issue é fechada dizendo em que versão entrou, com o crédito a quem mandou.
