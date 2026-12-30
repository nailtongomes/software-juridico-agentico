# Cliente autor: da ação a propor ao dinheiro recebido
> "vamos entrar com a ação", "até quando dá para propor?", "distribuí", "fechamos acordo", "saiu o alvará"

**Ação ainda não proposta**
1. `registrar` o caso, com `polo` ativo, mesmo sem processo. O `contexto_do_caso` diz se já consta contrato, procuração e o que falta de documento.
2. Pergunte ao advogado até quando dá para propor. `atualizar` o caso com `propor_ate` e `propor_porque`: de que dia, quanto tempo, por qual regra. Fica na agenda e nos lembretes.
3. O Prumo não calcula prescrição, e você também não decide. Dá para lembrar o de costume, como pergunta: trabalhista, 2 anos do fim do contrato e só os últimos 5 anos (CF, art. 7º, XXIX); dano fora de contrato, 3 anos (CC, art. 206, § 3º, V), e por contrato descumprido, 10 (CC, art. 205; STJ, EREsp 1.281.594); acidente de consumo, 5 anos de quando soube do dano e do autor (CDC, art. 27); contra a Fazenda, 5 anos (Decreto 20.910/1932). Há causas que param, reiniciam ou encurtam o prazo, e mandado de segurança tem 120 dias.
4. Documentos: `link_para_cliente`. Petição: página `trabalho`.

**Distribuiu**
`registrar` o processo no caso, com `numero`, `orgao`, `valor_da_causa` e `ajuizado_em`. A data limite sai da agenda. Pedido administrativo ou desdobramento não a tira: quem decide é o advogado.

**Acordo, condenação, alvará, RPV, precatório, repasse**
O Prumo não controla dinheiro: guarda o que alguém precisa fazer e até quando. Cada data vira um prazo interno no caso, com o valor no texto e quem cuida.
- Acordo em parcelas: um prazo interno por vencimento, para conferir se caiu ou para avisar quem paga. Muitos iguais: um fluxo, na página `automatizar`.
- Alvará, RPV e precatório: o prazo interno de levantar, com a data prevista.
- Dinheiro do cliente que cai na conta do escritório: o prazo interno do repasse, com dia e pessoa. Confira o quanto com o contrato de honorários.
- Venceu e o prazo interno segue aberto: pergunte antes de concluir que atrasou; multa e execução são do advogado.

Não faça sozinha: dizer que um direito prescreveu, calcular juros ou correção, cobrar a outra parte, dizer ao cliente quanto vai receber.
