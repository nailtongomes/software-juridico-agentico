# Piloto com quatro advogados

Plano de operação e aceite a partir da versão 2.65.0. Os nomes abaixo identificam perfis do exemplo. Nenhuma conta, permissão ou regra de produção é criada por este documento.

## Um dia no escritório

| Pessoa | Primeira tela desejada | O que precisa resolver |
|---|---|---|
| Fabiano, titular | Meus prazos de hoje | Ver vencidos, próximos vencimentos e o que precisa da sua decisão. Abrir uma minuta com sua IA. Ver exceções do escritório em separado. |
| João, sócio | Meus prazos de hoje | Conferir atos criminais e de improbidade, prazo, fonte e providência. Trabalhar com sua IA sem levar casos alheios ao chat. |
| Luciana e Gabriela, advogadas | Minhas publicações e Meus prazos | Alternar entre a triagem compartilhada e os próprios casos cíveis e de família. Ver o que a colega já assumiu e as dúvidas pendentes. |

**Na abertura**, uma das duas assume a conferência do dia e a outra cobre ausências. Conferir ontem, hoje e lacunas anteriores por fonte. Registrar quem conferiu e o período. Se a captura parar, consultar o canal oficial e anotar o que entrou manualmente para conciliar na retomada. Sem cobertura comprovada, mostrar “Leitura pendente”, mesmo com fila vazia.

**Durante o dia**, o advogado abre “O que vence hoje?”, escolhe um item e vê providência, data a conferir ou confirmada, processo, ato de origem, responsável e próxima etapa. No celular, priorizar leitura, decisão e pedido de ajuda. No desktop, manter lista e ficha lado a lado. Oferecer copiar instruções com contexto mínimo autorizado para quem só usa chat e delegar uma etapa para quem conectou uma IA. A minuta volta para revisão. O vencimento principal continua visível até a conferência da providência e da prova de cumprimento.

**Antes de encerrar**, reconciliar os atos do dia com os registros oficiais. Cada ato precisa de destino ou pendência explícita, com responsável e próxima conferência. Revisar também prazos de dias anteriores, sem responsável, sem validação, próximos do limite e sem prova. Se a dupla estiver indisponível ou houver urgência sem resposta, acionar o sócio de plantão por canal combinado. Conferir o recebimento. Não depender de uma sessão de chat aberta.

## O que existe e como orientar a IA hoje

Começar por `tipos()` no MCP. Essa é a ferramenta de documentação. Consultar `tipos(tipo="publicacoes")` para a sequência de triagem, `tipos(tipo="fontes")` para cobertura e `tipos(tipo="trabalho")` para execução. Consultar os campos da ferramenta antes de gravar. A [matriz de canais](canais.md) discrimina os contratos existentes.

| Trabalho | Web | MCP | API atual |
|---|---|---|---|
| Conferir captura | Cobertura do DJEN | `diario` | `GET /v1/diario/cobertura` |
| Examinar e simular destino | Publicações | `triar` sem argumentos, `ler`, `contar_prazo`, `triar` com `simular=true` | `GET /v1/triagem` e `POST /v1/triagem/{publicacao}`. |
| Consultar e organizar trabalho | Agenda e ficha | `agenda`, `pegar_trabalho`, `passar` | `GET /v1/fila` traz até dez trabalhos próprios. Não usar como agenda completa. |
| Criar principal com etapas | Editor de prazo | `registrar` com etapas | `POST /v1/prazos` |

**Como ativar o plantão na 2.66.0.** Em Escritório, um sócio abre Escolher quem faz a triagem e usa Incluir para cada advogada em Plantão de advogados. Para encerrar, usa Retirar. Cada advogada atualiza a mesa. A seção Triagem compartilhada mostra publicações novas visíveis sem controlador específico. Nenhum prazo muda de responsável. A autorização amplia a leitura apenas para entradas comuns novas sem vínculo e para a cobertura das OABs. Um sócio ou a controladoria ainda precisa verificar os cadernos, o radar de clientes e as demais buscas. Para processo restrito, conferir a equipe do caso separadamente. A fila não reserva itens. Combinar a divisão e atualizar antes de decidir.

**Agenda pessoal.** Em Prazos, conferir a lista Meus, de Atrasados até Depois. A data de trabalho pode antecipar a providência. A data fatal continua indicada. Para consultar todos, tocar em De todos.

Usar identidades individuais e testar a visibilidade de cada caso. Nunca emprestar o token de sócio. Para uma publicação já tratada, conferir o vínculo e distribuir o prazo existente. Criar outro principal por fora da triagem pode duplicar a obrigação.

**Pedido de exemplo para a IA da triagem**

> Consulte a documentação de publicações e as chegadas que posso ver. Informe quais fontes e datas conseguiu conferir. Mostre primeiro as urgências. Para cada ato, cite o trecho, o processo, o cliente, as datas possíveis e quem sugere com a justificativa. Simule antes de gravar. Se faltar acesso ou houver dúvida, mantenha o item pendente e faça uma pergunta objetiva. Ao final, informe os identificadores gravados e o que falta conferir.

**Pedido de exemplo para a IA do advogado**

> Revise minha agenda de hoje e os atrasados. Separe os prazos a confirmar. Para este prazo, leia o ato e prepare uma minuta com os documentos que faltam. Devolva para minha revisão. Não protocole nem encerre o prazo.

## Contrato proposto para o piloto

### 1. Captura e conciliação

- Inventariar as quatro inscrições por UF, nomes completos e variações aprovadas dos advogados, clientes monitorados, processos e tribunais. Conferir cobertura de cada busca separadamente. O radar de clientes usa nome da parte. Validar em amostra oficial a busca por nome do advogado e, quando necessário, a pesquisa no texto dos cadernos. Declarar limites e manter busca manual onde faltar cobertura.
- Todo ato encontrado, inclusive por um único nome, entra na triagem. Vincular as ocorrências do mesmo identificador oficial da mesma fonte a um único ato e preservar todas as buscas que o localizaram. Se não houver identificação segura, houver mudança de conteúdo ou republicação, sinalizar para comparação. Nunca descartar só porque o processo ou texto coincide.
- Exemplo de aceite com dados fictícios. Quatro buscas encontram o ato A. Só o nome de uma advogada encontra B. C é nova publicação do mesmo processo de A. Esperam-se seis ocorrências, três atos para decidir e nenhum novo ato ao repetir a coleta. Um ato pode gerar várias providências distintas.
- DJEN não cobre todo canal de intimação. Mapear também Domicílio Judicial Eletrônico, sistemas dos tribunais e diários próprios aplicáveis. Para cada canal, definir pessoa, substituto e rotina de verificação oficial.

### 2. Distribuição explicável

Ordem inicial proposta para aprovação do escritório. Primeiro a regra vigente do processo, depois a do cliente e por último o executor humano do último prazo judicial cumprido naquele processo, se o escritório habilitar esse critério. Excluir IA, subtarefas, cancelamentos e simples autoria do cadastro. Validar acesso, habilitação e disponibilidade. Especialidade ajuda a sugerir. Não basta para decidir sozinha.

- Regra inequívoca e autorizada pode distribuir automaticamente. Se houver conflito sem exceção aprovada, empate, homônimo, ausência de regra ou destinatário impedido, encaminhar à dupla. Manter a data mais conservadora visível para conferência, sem validar a contagem automaticamente.
- Exemplo de pergunta com dados fictícios. “O processo indica João e o cliente indica Fabiano. Quem assume este ato? Vale só agora ou quer propor uma exceção para este processo?” A opção inicial vale só para o ato.
- Luciana ou Gabriela pode resolver. A primeira decisão válida encerra a dúvida para ambas. A segunda recebe o estado atualizado. Guardar evidência, versão da regra, autor e resultado. Permitir simular mudanças, aprovar com permissão específica e revogar para o futuro. Não reatribuir prazos antigos em silêncio.
- Dúvida sobre contagem, regime, ciência ou estratégia vai ao advogado habilitado. Não aplicar automaticamente uma contagem cível em matéria criminal. Manter separadas a escolha do responsável e a validação jurídica.

### 3. Do ato ao cumprimento

Ao confirmar o destino, aplicar o fluxo aprovado em uma única gravação. Exemplo para manifestação cível com prazo suficiente. Principal humano, coleta de documentos, minuta pela IA individual, revisão pelo advogado, protocolo humano e conferência do recibo. Calcular metas internas de trás para frente. Se faltar tempo, pedir ajuste imediato sem mover a data judicial. Uma etapa sem executor válido não pode deixar um cadastro parcial invisível.

Painel, MCP e API devem usar a mesma decisão e a mesma chave de repetição por ato e providência. Preservar origem, versão, progresso, entrega e evidência. Se a IA cair após gravar, a próxima sessão consulta o resultado antes de repetir. Se a IA ficar indisponível, o advogado deve conseguir concluir pela web.

## Critério de entrada e de interrupção

Proposta de piloto assistido por dez dias úteis, mantendo o controle atual em paralelo. Usar casos fictícios para testar antes os eventos raros. A cada dia registrar fontes esperadas e conferidas, divergências, atos sem destino, prazos sem dono, dúvidas mais antigas, duplicações e vencimentos sem prova. Comparar com a fonte oficial por identificador e conteúdo, além dos totais.

Antes de ampliar a autonomia, exigir conciliação de todos os atos da amostra, nenhuma omissão ou duplicação inexplicada, prazos conferidos pelo advogado, zero acesso indevido e recuperação demonstrada após indisponibilidade, reenvio e decisão simultânea. Ensaiar restauração de backup em ambiente isolado e troca de responsável durante ausência. Fabiano e João devem conseguir localizar e concluir um prazo sem ajuda técnica.

Se faltar cobertura, suspender a automação afetada, manter o trabalho manual, avisar o plantão e reconciliar o intervalo antes de retomar. Em exposição indevida, interromper o acesso afetado e revisar permissões. Os dois sócios decidem a ampliação com base nas divergências registradas. O período de observação não garante ausência de perdas futuras.

## Ensaio da coleta na 2.67.0

1. Atualizar o servidor e baixar novamente o coletor pessoal no computador do escritório. Uma cópia antiga pode deixar de enviar atos encontrados apenas pelo nome. Conferir os quatro nomes completos, as OABs, os tribunais e as variações autorizadas no radar de clientes.
2. Com sócio ou controladoria, abrir Escritório e depois Cobertura do DJEN. Comparar as datas de cada caderno com o período esperado. A lista de nomes é a configuração atual. Ela não comprova pesquisa retroativa. Para grafias alternativas, configurar uma busca de texto com exemplo ou conferir manualmente.
3. Abrir a publicação na mesa, chamar `ler` no MCP ou consultar `GET /v1/notas/{nota_id}`. O campo `origens_djen` lista código, via e instante da primeira ocorrência por via. O plantão mantém as restrições de acesso aos casos. O radar aparece como “Radar de cliente” para evitar expor a lista pesquisada.
4. Conferir um ato por OAB, outro encontrado apenas pelo nome e um de cliente em processo da carteira. Repetir a coleta e verificar que a quantidade de atos não cresce. Comparar republicações, retificações e cancelamentos no site oficial. Se houver alteração do mesmo código, procurar a pendência em Chegou e reavaliar prazos já distribuídos.
5. No teste automatizado com dados fictícios, duas OABs, o radar e o caderno encontram A. Somente o nome localiza B. A OAB encontra C no mesmo processo de A. Seis evidências, três atos. Registrar divergências da amostra real antes de habilitar automação.

A busca por nome de advogado ocorre no texto e nos destinatários dos cadernos lidos, sem garantia nacional. O radar pelo nome da parte mantém o tratamento específico de possíveis processos novos contra o cliente. Um nome isolado fora da carteira não comprova representação. Manter a consulta oficial em paralelo.

## Conferência em dois aparelhos na 2.68.0

1. Luciana abre Publicações, confere o teor e usa **Simular sem salvar** antes de criar o prazo. Gabriela pode ler a mesma publicação. Simular não reserva o ato.
2. Pelo MCP, peça ao agente que leia `tipos(tipo="publicacoes")`, liste com `triar()`, abra a ficha com `ler` e use `triar` com a versão lida em `versao` e `simular=true`. Em lote, envie `versoes` por ID e confira os itens que ficaram pendentes. Com dúvida sobre destinatário ou contagem, peça conferência ao plantão.
3. Pela API, consulte `GET /v1/triagem` e siga `proximo` em `inicio` enquanto houver páginas. Leia o inteiro teor em `GET /v1/notas/{id}`. Para ensaiar uma réplica de 15 dias já conferidos, envie ao POST da tabela `{"versao":1,"destino":"prazo","campos":{"dias":15,"descricao":"Réplica"}}`, substituindo 1 pela versão lida. Para gravar, repita com `"simular":false`. Uma IA autônoma só propõe. Recomece a fila após cada gravação.
4. Se Luciana confirmar primeiro, Gabriela deve receber conflito ao confirmar a versão antiga (HTTP 409). Abra novamente a ficha, confira o destino e procure o prazo em `citada_por`. Faça o mesmo se a conexão cair durante o envio. Nunca reenvie automaticamente trocando a versão. Se a ficha ficar inacessível (404), peça ao responsável que confira o acesso.

## Distribuição na 2.69.0

Em **Publicações**, abra **Regras de distribuição**. Em **Chegou**, expanda **Ler ou mudar** se necessário e procure **Quem recebe os próximos prazos?** na publicação vinculada. O plantão, a controladoria e os sócios podem simular e salvar uma escolha por vez. Confira o nome do cliente antes de salvar. A regra do cliente vale também nos demais processos dele. Para revogar, escolha **Sem regra** e salve. Isso não muda a equipe, os prazos abertos nem a data fatal.

- Para o teste, escolha João no processo e Fabiano no cliente. Simule a segunda mudança. A divergência pede uma decisão humana. Ao salvar as duas, confirme que o prazo sai do lote de validação rápida. Escolha o responsável somente para esse prazo e confira se a próxima publicação ainda pede decisão.
- O histórico é opcional por processo e só se aplica sem regra do cliente. Considera quem registrou o último cumprimento visível com comprovante, em prazo judicial ainda cumprido. O registro pode ter sido feito por outra pessoa que não redigiu a peça. Confira essa prática antes de ativar. Ausência registrada para hoje, inatividade, falta de acesso e falta de histórico impedem a indicação. Confira também futuras férias e impedimentos específicos.
- Com plantão designado, a falta de regra em processo vinculado e acessível pede escolha. Sem plantão e sem regra, continuam os padrões do caso e do fluxo. Uma publicação ainda sem processo precisa primeiro de identificação.
- No MCP use `triar()` e leia o motivo. Se houver dúvida, pergunte à dupla e informe `campos.responsavel` só para aquele prazo. A IA autônoma apenas sugere. Para alterar a política, encaminhe a pessoa ao painel ou use a API com autorização individual.
- A API retorna `distribuicao` em `GET /v1/triagem`. Para testar uma regra, envie a `POST /v1/triagem/{publicacao}/regra` os campos `alvo` (processo ou cliente), `versoes` (copie o mapa recebido) e `escolha` (ID da equipe, `historico` no processo ou string vazia para revogar). Confira o resultado e repita com `simular=false` para aprovar. Após 409 releia e simule novamente. A simulação usa o processo aberto, sem projetar o impacto sobre toda a carteira. A triagem reavalia as regras vigentes ao gravar.

## Ensaio do fluxo na 2.70.0

Antes de usar dados reais, configure um fluxo de publicação para “réplica” com o comando de fluxo do escritório. Ensaie antes de confirmar. Substitua os nomes pelos cadastros exatos. O advogado responsável pelo principal continua respondendo pela data judicial.

| Passo | Executor | Meta | Dependência |
|---|---|---|---|
| Réplica com `prazo=true` | Advogado escolhido na triagem | Conferir no ato | Confirmação do plantão |
| Reunir documentos | Luciana | Hoje ou próximo dia útil | Nenhuma |
| Preparar minuta | IA autorizada pelo escritório | `antes_do_fatal=3` | `depois=true` |
| Revisar a peça | João | `antes_do_fatal=2` | `depois=true` |
| Protocolar | Responsável pelo prazo, omitindo `quem` | `antes_do_fatal=1` | `depois=true` |

1. Em Chegou, abra o formulário de prazo e use **Simular sem salvar**. Confira responsáveis, metas, revisão e prazo fatal. Se uma meta já passou ou excede a data judicial, ajuste o fluxo antes da confirmação ou reorganize as etapas imediatamente após cadastrar. O alerta não altera a data judicial. Para conferir entregas com um revisor fixo, escolha outra pessoa com acesso ao caso, diferente dos executores.
2. No MCP, use `triar` com a versão da publicação e `simular=true`. Na API, `POST /v1/triagem/{publicacao}` já simula por padrão. A prévia em `resultado.etapas_fluxo` não contém IDs provisórios das tarefas. Depois de conferir, confirme com `simular=false`. Uma IA autônoma continua limitada à proposta.
3. Desative um executor em ambiente de teste. Confirme que a publicação fica pendente, sem etapas parciais. Corrija ou pause o fluxo e repita a triagem. Em lote, os demais atos válidos podem entrar normalmente.
4. Interrompa a sessão. Reabra a publicação, siga o vínculo até o prazo e leia a ficha com `ler` ou `GET /v1/notas/{id}`. Confira `etapas_fluxo` e `fio`. O reenvio com versão antiga é recusado. Para o mesmo ato, a mesma descrição de providência, ignorando caixa e espaços repetidos, também é recusada. Não mude a descrição para repetir um envio. Uma obrigação realmente distinta precisa de descrição própria.
5. Marque a coleta como feita e confira se a minuta aparece na fila da IA. Revise o que ela entregar. A etapa de protocolo integra a organização interna. Para cumprir o prazo judicial, registre o comprovante no principal e confira o recibo na ficha. A validação jurídica do protocolo cabe à equipe.

O fluxo de publicação abre uma vez por ato. Os fluxos de prazo novo obedecem ao gatilho de cada prazo. A alteração não recria etapas para prazos antigos. Execute o ensaio com dados fictícios antes da conferência paralela com o diário oficial.

Exemplo de argumentos para a ferramenta MCP `fluxos`. Confira a prévia e os nomes com a pessoa autorizada. Só depois altere `confirmar` para `true`.

```json
{
  "nome": "Réplica cível",
  "quando": "réplica",
  "confirmar": false,
  "passos": [
    {"o_que": "Réplica", "prazo": true},
    {"o_que": "Reunir documentos", "quem": "Luciana"},
    {"o_que": "Preparar minuta", "quem": "IA do escritório", "antes_do_fatal": 3, "depois": true},
    {"o_que": "Revisar a peça", "quem": "João", "antes_do_fatal": 2, "depois": true},
    {"o_que": "Protocolar", "antes_do_fatal": 1, "depois": true}
  ]
}
```

## Fechamento no piloto a partir da 2.71.0

Fabiano abre **Escritório → Fechamento do escritório** ou **Fechar o dia** no celular. Sócios e controladoria podem pedir o mesmo resumo a uma IA pessoal com MCP `agenda(pessoa="fechamento")` ou consultar `GET /v1/fechamento`. A contagem inclui pendências anteriores e mostra até dez exemplos por grupo. O acesso respeita a visibilidade de quem consulta.

1. Luciana e Gabriela confrontam as publicações sem destino com o diário oficial e conferem a cobertura das buscas. Uma fila vazia não certifica a captura.
2. Os sócios verificam prazos sem advogado ativo e os abertos com data fatal até hoje. Conferem também a agenda interna e as ausências previstas.
3. Abram as tarefas pendentes das IAs. Uma etapa futura pode estar aguardando a anterior. Se o agente parar, confiram o progresso e transfiram o trabalho.
4. Verifiquem os cumprimentos sem evidência visível. Para registrar um cumprimento, basta **Marcar como cumprido** e uma frase como “Protocolei a réplica no PJe”. O link continua opcional. A declaração registra autoria e data. Não envia a peça nem confirma o resultado no tribunal. Para corrigir, abra Arquivos e entrega e use Corrigir registro.
5. No MCP, após confirmação humana, use `entregar(id=..., comprovante=true, texto="Protocolei pelo PJe")`. Na API use `POST /v1/prazos/{prazo}/cumprir` com `{"versao":1,"mensagem":"Protocolei pelo PJe"}`, substituindo a versão pela que leu. Um comentário ou uma minuta não encerram o prazo.

Antes de ampliar a autonomia, registrem em cada dia do piloto o total oficial e capturado, divergências, tempo até a primeira resposta e itens sem continuidade. Reproduzam a ausência de uma pessoa e de um agente e restaurem uma cópia em ambiente isolado. A equipe ainda precisa fazer esses ensaios com a carteira real.
