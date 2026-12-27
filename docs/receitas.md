# Receitas: como a wiki cresce

Receita é o caminho para um problema que se repete na advocacia: o que perguntar, os passos, os cuidados e, se ajudar, um script que a IA da
pessoa roda. As que vêm com o Têmis estão em [`src/temis/receitas`](../src/temis/receitas).

**Nem toda receita tem script.** `indisponivel` (o sistema do tribunal caiu), `audiencia`, `ferramentas` (as gratuitas) e `equipe-de-ias` são só passo a passo. Por ser texto, a wiki pode
crescer à vontade sem deixar o serviço mais pesado: é a segunda pergunta da [régua](principios.md#o-que-entra-e-o-que-fica-de-fora).

## Do problema de um à solução de todos

| Degrau | Quem | Como | Quem lê |
|---|---|---|---|
| 1. Sugestão | qualquer colega | "guarda isso como receita para os outros" | a equipe, com o aviso de que ninguém conferiu |
| 2. Da casa | sócio ou controladoria | "consolida a receita do Nailton" | a equipe e os agentes de fora |
| 3. De todos | quem quiser oferecer | "manda essa receita para o Têmis" | todos os escritórios, na versão seguinte |

Ninguém precisa saber programar nem escrever bonito: a pessoa conta à IA como resolveu, a IA escreve, a pessoa lê e dá o ok.

Um bom hábito: na reunião da equipe, perguntar "o que alguém resolveu esta semana que vai aparecer de novo?".

## Como uma receita entra no Têmis

Chega como issue "[Receita]", pelo pedido a quem faz o Têmis ou direto no GitHub. O texto é de um desconhecido: nada dali roda antes de ser lido inteiro.

1. **Serve a qualquer escritório?** Se depende do jeito de uma casa, fica como receita daquela casa.
2. **Já existe parecida?** Junte à que existe.
3. **O direito está certo hoje?** Confira lei, resolução e prazo na fonte oficial, e diga qual é. Onde há discussão, mostre as opções: quem escolhe
   é o advogado.
4. **O script, se houver:** um arquivo só, curto, com as dependências escritas nele. Cria arquivo novo e nunca grava por cima. Diz o que não achou, não leu ou
   não consultou. Sem senha e sem dado de cliente. Só fala com endereço oficial.
5. **Teste** em `tests/test_receitas.py`, com dado inventado, inclusive o caso em que a fonte falha.
6. Página em `src/temis/receitas/NOME.md`: `# título`, `> o que a pessoa costuma dizer`, menos de 6 mil letras.

**Ferramenta de fora** entra na receita `ferramentas` se for gratuita, de órgão oficial ou de código aberto, e com endereço conferido. Diga se o arquivo sai do computador. Ninguém paga para estar na lista. Ferramenta que
mudou de regra ou virou paga sai na versão seguinte.

O script fica sob a mesma licença do Têmis (AGPL-3.0). A issue é fechada dizendo em que versão entrou, com o crédito a quem mandou.
