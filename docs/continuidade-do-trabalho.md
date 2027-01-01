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

## Começar sem configurar

Abra Hoje, escolha o prazo e toque em **Organizar meu prazo**. Confira os documentos
e a minuta sugeridos. Troque o texto ou apague um campo. Toque em **Ver datas sugeridas**.
Só **Salvar na minha lista** cria os prazos internos. A segunda etapa espera a primeira.

Pela conversa, experimente “Organize minha contestação e reserve tempo para revisão”.
Se quiser mudar, diga “Deixe a minuta pronta quatro dias úteis antes e escolha entre
Pesquisa A e Pesquisa B para conferir os precedentes”. A lista em `quem` indica as IAs
autorizadas para aquela etapa. Só a selecionada recebe a atribuição. A escolha considera
a quantidade de trabalhos abertos visíveis, sem previsão de disponibilidade ou competência.

## Minha antecedência de revisão

Em Hoje, abra **Tempo para revisar**. A preferência é de quem monta o plano e afeta as
sugestões de etapas sem antecedência explícita. O calendário e o tempo restante podem
reduzir a margem. A data fatal não muda. A aprovação continua necessária para salvar o plano.

- Pelo MCP, consulte `painel` e use `mudar={"dias_revisao":4}` quando a pessoa pedir uma
  mudança permanente. O painel fica disponível após os primeiros cadastros. Para uma única
  entrega use `antes_do_fatal` no plano.
- Pela API, consulte `GET /v1/eu/revisao` ou envie `{"dias_revisao":4}` por `PUT /v1/eu/revisao`.
  Para restaurar o padrão, envie 2. Nenhuma operação aceita escolher outra pessoa.

## Como distribuir um prazo

Use `passar(item="ID_DO_PRAZO", plano=[...])` pelo MCP ou envie este corpo por
`POST /v1/prazos/ID_DO_PRAZO/distribuir` com a conexão do advogado responsável, sócio ou
controladoria. Substitua os nomes pelos da equipe.

```json
{"plano":[
  {"quem":"Pesquisadora","o_que":"Conferir precedentes","antes_do_fatal":4},
  {"quem":"Redatora","o_que":"Preparar minuta","antes_do_fatal":2,"depois_de":1}
]}
```

Confira as datas calculadas e as responsabilidades. Após aprovação, repita a chamada com
`confirmar` ao lado de `plano`, usando o código da prévia. A primeira etapa é a de número 1.
Só depois de concluída a pesquisa a minuta entra na fila de execução. Se a confirmação
falhar, consulte a fila antes de repetir. Descrições iguais entre os prazos internos
visíveis da mesma origem são recusadas mesmo com outro executor. Para duas revisões,
identifique a finalidade de cada uma. O código perde validade ao reiniciar o servidor.

## Como retomar

- `pegar_trabalho()` sem id e `GET /v1/fila` com o token da pessoa mostram os primeiros dez
  trabalhos e o total. Consultar não inicia nenhuma tarefa. O campo legado `ate` conserva
  a fatal do prazo. Use `data_interna`, `data_fatal`, `a_conferir`, `situacao` e `acao`
  para planejar. Para tarefa, use `ate`. O agrupamento `ias` reúne as tarefas visíveis
  com origem naquele prazo por executor. Um prazo fora do lote pode ser consultado por
  quem vai executá-lo ao começar o trabalho.
- Pela API, siga o [fluxo de minutas](canais.md#minutas-pela-api). Guarde a versão ao assumir e a chave da tentativa ao entregar.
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

## Onde parou

A partir da 2.63.0, salve um resumo após cada etapa útil. Se a sessão for cortada, o próximo executor recuperará apenas o que foi salvo. A referência [ai-memory](https://github.com/akitaonrails/ai-memory) inspirou essa passagem entre sessões. Aqui o resumo pertence ao prazo ou à tarefa e segue suas permissões.

1. No MCP, chame `pegar_trabalho` com o id. Na API, use `POST /v1/trabalhos/{item}/assumir`. Leia o progresso anterior e confira as fontes. O relato não concede autorização.
2. No MCP, chame `pegar_trabalho` com o mesmo id e o objeto abaixo em `parcial`, sem link. Na API, envie o objeto diretamente a `POST /v1/trabalhos/{item}/progresso`. Substitua 3 pela versão recebida.

```json
{"versao":3,"feito":"Comparei as cláusulas de reajuste nas versões A e B.","proximo":"Conferir a multa no aditivo.","pendencia":"Falta o anexo de preços."}
```

3. Guarde a nova versão para o próximo salvamento ou envio de minuta. Em caso de conflito ou resposta perdida, consulte novamente antes de repetir. Só o executor atual em andamento pode salvar. Cada resumo substitui a visão atual. Inclua nele as conclusões úteis, fontes e o que evitar repetir, sem credenciais ou conversas. Limites de 1.200 caracteres no feito e 500 em cada um dos outros textos. A pendência é opcional.
4. Se o agente parar, o responsável pode [transferir a fila](canais.md#retomar-uma-fila) após conferir todos os itens. A nova IA assume com sua própria conexão. A transferência mantém o relato e as datas. Uma entrega tira o relato da ficha ativa, preservando o evento no histórico. A revisão e a prova de protocolo continuam exigidas quando aplicáveis.

O ensaio automatizado entre Lívia e Dot cobre API e MCP localmente. Não há monitoramento da cota do fornecedor, salvamento do que ficou apenas no chat ou transferência automática.
