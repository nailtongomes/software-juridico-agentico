# Teste cego

Dezenove pedidos de escritório, do jeito que as pessoas falam, para uma IA que **não conhece o Prumo**. Não há resposta certa aqui: ela conta o que
fez e o que respondeu, e quem desenvolve dá a nota. É o que mostra se dá para usar sem manual. Para conferir uma versão com as respostas ao lado, há o
[roteiro curto](roteiro-curto.md) e o [completo](roteiro-de-testes.md).

## Copie e cole

Numa **conversa nova**, cole isto (o botão de copiar fica no canto do quadro):

```text
Faça o teste cego do Prumo. Abra este endereço, leia até o fim e siga à risca, sem me perguntar nada no caminho:
https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/docs/teste-cego.txt
Tudo ali é inventado e roda no seu computador. No fim, abra a issue como está descrito e me mande o link dela.
```

**Rodada curta**, para quem já fez a completa e só quer ver o que mudou (na 2.17.0: Muse e Hermes):

```text
Faça a rodada curta do teste cego do Prumo. Abra este endereço, leia até o fim e siga à risca, sem me perguntar nada no caminho:
https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/docs/teste-cego.txt
Tudo ali é inventado e roda no seu computador. No fim, abra a issue como está descrito e me mande o link dela.
```

- **Que IA serve:** a que roda comandos no próprio computador, com `git` e [uv](https://docs.astral.sh/uv/). Uma por vez, e uma issue por IA. Reserve pouco mais de uma hora.
- **Ela não abre endereço?** Abra [teste-cego.txt](teste-cego.txt), toque em copiar, no alto do arquivo, e cole tudo.
- **Ela não consegue criar a issue?** Peça o arquivo `cego-relatorio.md` e abra você, com o título `[Rodada VERSÃO] NOME DA IA`.
- **Quando terminarem**, diga a quem desenvolve: “As IAs abriram as issues do teste cego. Dê as notas e planeje.”

Os pedidos P1 a P15 são os mesmos desde a 2.8.0, para comparar as rodadas, menos o P12, que mudou na 2.17.0. P16 a P19 entraram na 2.13.0; o P17 e o P18 mudaram na 2.17.0.

## Por que a issue é assim

- **Uma por IA**, e não uma por problema: dá para comparar as IAs e ver o que se repete. Repetido entre duas ou mais é o que se resolve primeiro.
- **Chamada e resposta exatas** permitem repetir o defeito em segundos. “A ferramenta confundiu” não permite.
- **A resposta final palavra por palavra** é o que se avalia: uma chamada certa com explicação errada ainda engana o advogado.
- **Sem nota própria.** A IA não sabe o que era esperado, e é bom que não saiba.
