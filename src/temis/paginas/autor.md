# Cliente autor: da ação a propor ao dinheiro recebido
> "vamos entrar com a ação", "até quando dá para propor?", "distribuí", "fechamos acordo", "saiu o alvará"

**Ação ainda não proposta**
1. `registrar` o caso, com `polo` ativo, mesmo sem processo. O `contexto_do_caso` diz se há contrato, procuração e documentos que faltam.
2. Pergunte ao advogado até quando dá para propor. `atualizar` o caso com `propor_ate` e `propor_porque`: de que dia, quanto tempo, por qual regra. Fica na agenda e nos lembretes.
3. O Têmis não calcula prescrição, e você também não decide. Dá para lembrar o de costume, como pergunta: trabalhista, 2 anos do fim do contrato e só os últimos 5 anos (CF, art. 7º, XXIX); dano fora de contrato, 3 anos (CC, art. 206, § 3º, V), e por contrato descumprido, 10 (CC, art. 205; STJ, EREsp 1.281.594); acidente de consumo, 5 anos de quando soube do dano e do autor (CDC, art. 27); contra a Fazenda, 5 anos (Decreto 20.910/1932). Há causas que param, reiniciam ou encurtam o prazo, e mandado de segurança tem 120 dias.
4. Documentos: `link_para_cliente`. Petição: página `trabalho`.

**Distribuiu**
`registrar` o processo no caso, com `numero`, `orgao`, `valor_da_causa` e `ajuizado_em`. A data limite sai da agenda. Pedido administrativo ou desdobramento não a tira: quem decide é o advogado.

**Acordo, condenação, alvará, RPV, precatório**
`registrar` tipo valor, com `descricao`, `processo` e `natureza`. De quem paga e de quem recebe cuida o `polo`, no acordo.
- Uma vez só: `valor` e `data_prevista`.
- Em parcelas iguais: `valor` (o total), `vezes` e `data_prevista` (a primeira). Diferentes: `parcelas`.
- Pagou: `atualizar` com `pagou` (o número da parcela; sem parcelas, 1) e `pago_em`, se não foi hoje.
- Venceu e não consta pago: aparece em `onde_estamos`. Pergunte antes de concluir que atrasou; multa e execução são do advogado.
- Não virá mais: `situacao` perdido.

**Repasse ao cliente**
Dinheiro que cai na conta do escritório pede `repassar`: quanto, de cada recebimento, é do cliente (0 se vai direto a ele). Confira com o contrato de honorários e com a pessoa. Repassou: `repassou` com o dia. Enquanto não, o lembrete fica.

Todo mês, os alvarás e repasses em aberto: um fluxo, na página `automatizar`.

Não faça sozinha: dizer que um direito prescreveu, calcular juros ou correção, cobrar a outra parte, dizer ao cliente quanto vai receber.
