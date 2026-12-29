# Teste cego

Pedidos de escritório, do jeito que as pessoas falam, para uma IA que **não conhece o Prumo**. Não há resposta certa aqui: quem desenvolve dá a nota. É o que
mostra se dá para usar sem manual. Para conferir uma versão com as respostas ao lado, há o [roteiro curto](roteiro-curto.md) e o [completo](roteiro-de-testes.md).

## Em produção: um link por IA

No servidor:

```bash
docker compose exec prumo prumo rodada --ias "Grok, Muse, Hermes"
```

Sai um recado para cada IA, pronto para colar **numa conversa nova**. Cada link traz nomes, datas, valores e situações sorteados só para ela; os temas são os
mesmos, para as rodadas se compararem. Com `--curta`, só os nove pedidos principais. Também dá para pedir à IA ligada ao seu MCP de quem hospeda: “cria uma
rodada do teste cego para o Grok e o Muse”.

- **O que é criado:** para cada IA, um escritório inventado com equipe e duas vagas de escritório novo. Nada disso gasta as contas de teste, aparece para
  escritório de verdade ou procura alguém no diário oficial: ali, a busca devolve publicações inventadas (R-478 a R-480).
- **Como termina:** a IA manda o relatório para o mesmo link. Não conseguiu? Peça o arquivo e mande você, ou me entregue.
- **Quem avalia** recebe o [código do dia](entrada-no-ar.md#medidas) e lê tudo em `/medidas/testes`: o relatório, cada chamada e como ficou cada escritório.
- **Depois de lido**, `prumo rodada --limpar` mostra o que dá para apagar, e `prumo rodada --limpar --sim` apaga só os inventados. Os relatórios ficam.

O link vale 14 dias. Quem o tem faz o teste: mande cada um só à IA dele.

## No computador da IA, sem o servidor

Para uma IA que roda comandos, com `git` e [uv](https://docs.astral.sh/uv/). Cole numa conversa nova:

```text
Faça o teste cego do Prumo. Abra este endereço, leia até o fim e siga à risca, sem me perguntar nada no caminho:
https://raw.githubusercontent.com/nailtongomes/software-juridico-agentico/main/docs/teste-cego.txt
Tudo ali é inventado e roda no seu computador. No fim, abra a issue como está descrito e me mande o link dela.
```

Ela não abre endereço? Abra [teste-cego.txt](teste-cego.txt) e cole tudo.

## O que muda e o que não muda

Os temas P1 a P19 são os das rodadas anteriores. Na 2.21.0 entraram P20 a P22, o primeiro dia com publicações: ler o diário, validar e fazer o primeiro prazo.
O texto fica em `src/prumo/teste-cego.txt`, e o que se sorteia, em `src/prumo/sorteio.py`.

- **Um relatório por IA**, e não um por problema: dá para ver o que se repete. Repetido entre duas ou mais é o que se resolve primeiro.
- **A resposta final palavra por palavra** é o que se avalia: uma chamada certa com explicação errada ainda engana o advogado.
- **Sem nota própria.** A IA não sabe o que era esperado, e é bom que não saiba.
