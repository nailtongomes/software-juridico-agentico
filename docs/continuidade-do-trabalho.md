# Quem continua o trabalho amanhã?

O PR #149 implementa a leitura da fila e a retomada descritas abaixo. O roteiro completo
de validação com fornecedores externos segue no [roadmap](roadmap.md).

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

## Como distribuir um prazo

No comando “Resolver um prazo”, peça a divisão e confira as datas. Cadastre uma tarefa por
entrega. Por exemplo, para pesquisar quatro dias úteis antes da fatal, use estes campos em
`registrar` do tipo `prazo interno`, substituindo os identificadores pelos do escritório.

```json
{"caso":"cas_exemplo","origem":"pra_exemplo","quem":"Pesquisadora","o_que":"Conferir precedentes","antes_do_fatal":4}
```

Para redigir a minuta, use o mesmo caso e prazo, outra IA em `quem`, dois dias úteis de
antecedência e, se precisar da pesquisa pronta, o id da pesquisa em `depois_de`.
A dependência impede que a minuta apareça antes da hora na fila de execução. Cada agente
puxa suas tarefas e devolve texto ou link por `entregar`. O advogado confere o resultado.

## Como retomar

- `pegar_trabalho()` sem id e `GET /v1/fila` com o token da pessoa mostram os primeiros dez
  trabalhos e o total. Consultar não inicia nenhuma tarefa. O campo legado `ate` conserva
  a fatal do prazo. Use `data_interna`, `data_fatal`, `a_conferir`, `situacao` e `acao`
  para planejar. Para tarefa, use `ate`. O agrupamento `ias` reúne as tarefas visíveis
  com origem naquele prazo por executor. Um prazo fora do lote pode ser consultado por
  quem vai executá-lo ao começar o trabalho.
- Para começar ou retomar, chame `pegar_trabalho(id)`. O detalhe traz a última entrega
  visível, quando houver, e o motivo de eventual devolução. Consulte o documento com `ler`.
- Na tela Hoje, abra o prazo para acompanhar as tarefas por IA. A segunda conferência
  continua sujeita às regras R-03, R-455 e R-461.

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
