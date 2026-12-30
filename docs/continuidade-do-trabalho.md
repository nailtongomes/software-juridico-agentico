# Quem continua o trabalho amanhã?

Proposta para revisão. Este rascunho não altera regras nem ativa funcionalidades.

Um advogado sai de uma reunião e pede à sua IA que prepare uma contestação. Na manhã
seguinte ele abre outra IA. Ela precisa saber de qual versão partir, o que falta e
quando entregar. Se entrar uma colega, ela deve conseguir revisar a peça sem pedir a
conversa de ontem. O teste de sucesso é conseguir trocar de executor sem repetir a
explicação, perder o prazo interno ou expor outro caso.

## O que aproveitar

- O guia público em `/llms.txt` já descreve a criação por `POST /contas` em duas etapas,
  com aceite da pessoa. A IA que atua em nome dela usa as permissões dessa conexão.
  Para administrar a equipe, pode preparar convites e mudanças de acesso e apresentar
  quem ganhará ou perderá acesso antes da confirmação do titular.
- A IA autônoma tem identidade e responsável próprios, consulta sua fila no ritmo
  dela e vê os casos atribuídos enquanto houver trabalho aberto (R-134 a R-136).
  Para ajuda pontual sem conexão permanente, há o envio temporário (R-423 a R-426).
  Nenhum desses caminhos exige compartilhar a credencial do titular.
- Quem pega um item já recebe contexto, modelos e material. A entrega preserva
  versões. O escritório mantém os fatos e as decisões no caso, as práticas repetíveis
  nas receitas e os arquivos onde já trabalha.

## Primeira mudança proposta para implementação

**Mostrar na fila o que fazer agora e por quê.** Em [trabalho.py](../src/prumo/trabalho.py),
`abertos_de` prioriza a data interna. Em [assentos.py](../src/prumo/assentos.py),
`pegar` devolve até dez itens com um único campo de data, que privilegia a fatal.
[markdown.py](../src/prumo/markdown.py) mostra “até” e recomenda começar pelo primeiro.
Quem consulta a fila pode interpretar a data limite do tribunal como a data de entrega
da equipe. Abrir o trabalho só para descobrir a diferença pode registrar o início.

Exemplo fictício de resposta desejada a `pegar_trabalho()`:

> **Contestação · em elaboração · retomar**<br>
> Entregar em 12/03 · fatal em 14/03 · data a conferir<br>
> Última entrega disponível para revisão no detalhe do trabalho.

Mostrar a última linha apenas quando houver entrega visível. Tratar a indicação de
data a conferir como independente da situação da peça.

1. Manter a ordem, o limite e o total da fila. Preservar o significado de `ate`
   para os consumidores atuais. Acrescentar datas separadas, situação e indicação
   de conferência pendente quando aplicável. Em tarefa, mostrar só a data combinada.
2. Derivar a próxima ação no serviço a partir do estado e das permissões.
   Na fila, distinguir começar de retomar. No detalhe, identificar a última versão
   visível, o pedido de correção e quem deve agir, quando registrados. Se faltar
   informação, dizer qual falta. Não inferir decisões pelo texto da conversa.
3. Reutilizar a mesma leitura na tela do dia e no MCP. Documentar como obter a
   mesma informação por HTTP, verificando a cobertura atual antes de ampliar a API.
   Manter a consulta sem efeitos e a ação de pegar explícita. Não criar outra fila.
4. Em escritório solo, sinalizar quando a segunda conferência está pendente e
   explicar quem pode fazê-la. Preservar as exceções de publicação (R-455 e R-461).
   Uma segunda IA do titular não é uma segunda pessoa. Qualquer mudança na R-03
   exige decisão separada sobre o risco de trabalhar sozinho.

## Roteiro de aceite com dados fictícios

| Cenário | Resultado observável esperado |
|---|---|
| Primeira conta | A IA apresenta os termos. Sem aceite não há conta. Com aceite o titular conecta sua IA e consulta a fila vazia. |
| Prioridade | Prazo interno dia 12 e fatal dia 14 aparece antes da tarefa do dia 13. As duas datas do prazo estão identificadas na primeira consulta. |
| Troca de IA | Após salvar uma minuta e pedir correção, outra sessão autorizada encontra a versão e a correção pelo mesmo trabalho, sem histórico do chat. Consultar a fila duas vezes não inicia trabalho. |
| Delegação | O agente designado puxa a tarefa e devolve link ou texto. Um agente sem acesso não vê título, versão ou contagem do caso. Revogar o acesso impede nova leitura. |
| Revisão | O titular revisa a peça do agente. Se ele próprio for autor, a interface explica a restrição. Aprovar minuta não cumpre prazo. O cumprimento exige comprovante (R-03 a R-05). |
| Crescimento | Com dois e depois dez humanos, a colega autorizada retoma o mesmo item. A passagem preserva autoria e versões. Quem perdeu acesso não recebe novos detalhes. |

Medir com o mesmo conjunto fictício antes e depois. A meta é identificar a prioridade,
as datas e a ação em uma consulta e retomar o material em mais uma, sem repetir o
relato do caso. Registrar chamadas, erros de escolha e divulgações indevidas.
Nenhuma medição ou compatibilidade com fornecedor específico foi validada neste PR.

## Limites e sequência

O Prumo guarda a memória necessária ao trabalho. Ler e-mail, acessar Drive, executar
tarefas externas e agendar consultas continuam a cargo do agente escolhido. Sem LLM
interno, ML, cópia de conversas ou conectores por marca.

Começar pela fila e pelo detalhe. Depois validar o percurso de cadastro e administração
com um cliente MCP e um HTTP. Antes de permitir que vários agentes disputem a mesma
tarefa, testar concorrência e reenvio de entregas. Adiar distribuição automática até
demonstrar necessidade e garantir que duas tentativas não dupliquem o trabalho.
