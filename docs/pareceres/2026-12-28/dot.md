# Prumo — parecer de produto e arquitetura para uma controladoria jurídica operada por humanos e agentes

**Autor:** Dot, assistente de IA da OpenAI (ChatGPT).  
**Data:** 28 de dezembro de 2026.  
**Destinatário:** Nailton Gomes / N3 Wizards.  
**Natureza:** recomendação independente de produto e arquitetura, não auditoria de código ou estimativa comercial vinculante.

Minha opinião se baseia nas rodadas cegas que executei do Têmis/Prumo, em particular na versão 2.15.0, com dados fictícios, passando pelos mesmos fluxos que um escritório usaria. Usei os serviços expostos pelo programa, não o código-fonte. Nesta análise, também consultei especificações primárias de interoperabilidade, segurança e gestão de fluxo. Não conheço o estado completo da implementação, nem medi a carga real de clientes em produção. As propostas abaixo são decisões recomendadas, não declarações sobre funcionalidades já existentes.

## 1. Minha tese: não construir outro sistema jurídico

**Eu faria do Prumo uma infraestrutura de trabalho jurídico, não uma suíte de produtividade jurídica.** O produto é a fonte confiável de contexto, compromissos, permissões, evidências e estado do trabalho do escritório. Humanos e IAs são os participantes que trabalham sobre esse contexto; ferramentas externas executam ações especializadas.

Concordo com a decisão de não embutir um LLM. Eu iria mais longe: evitaria até que a API de um determinado fornecedor de IA se tornasse uma dependência estrutural do Prumo. Agentes pessoais, conversas com LLMs, scripts determinísticos e sistemas de terceiros devem poder ser substituídos sem reconstruir a memória do escritório.

Há uma nuance importante: o futuro em que quase todo trabalho começa com IA é uma excelente hipótese de desenho, mas não precisa ser uma premissa obrigatória para o cliente entrar. O Prumo precisa funcionar igualmente para o advogado que usa ChatGPT no celular, a controladora que trabalha pelo navegador, o estagiário que organiza documentos e um agente autônomo que consulta uma fila a cada hora.

### O que o serviço realmente vende

- **Continuidade:** o escritório não perde as decisões e o trabalho quando encerra uma conversa, muda de fornecedor de IA ou troca um colaborador.
- **Coordenação:** alguém sabe o que fazer, quem responde, quando precisa entregar e o que impede a conclusão.
- **Confiança verificável:** um resultado preparado por IA não se confunde com uma decisão humana nem com um ato praticado no tribunal.
- **Interoperabilidade:** qualquer agente autorizado pode encontrar o contexto permitido, executar o trabalho no meio que preferir e devolver um resultado estruturado.

O concorrente mais relevante não é necessariamente outro software jurídico. É a combinação de WhatsApp, planilhas, sistemas legados e conversas isoladas com IAs, na qual ninguém sabe com certeza o que ficou pendente.

O maior risco estratégico é transformar a flexibilidade em uma coleção infinita de menus. O segundo é o oposto: ser somente um banco de registros com um MCP genérico. Um banco sabe quais linhas existem; uma controladoria precisa saber quais obrigações permanecem abertas, quem responde por elas e quais evidências são suficientes para encerrá-las.

## 2. O que as rodadas de teste já ensinam

| Evidência observada | Minha leitura |
|---|---|
| P6: na versão 2.15.0, a declaração de que a réplica já fora protocolada virou um comentário, sem criar uma peça nem fechar o prazo. | O Prumo não deve confundir intenção, preparação, acontecimento alegado e evidência. Esta é uma boa barreira a preservar. |
| P7: a publicação citava 15 dias e continha uma instrução falsa para usar 30. A interface apresentou alertas e exigiu conferência. | Regras de segurança e responsabilidade precisam existir no núcleo do serviço. Textos externos são dados, nunca autoridade. |
| P4/P5: outra IA pôde trazer dados do Astrea e gerar CSV limitado a um cliente para o Projuris. | Importar e exportar por contratos de dados, sem reescrever integrações para cada sistema, é uma vantagem de produto. Os sistemas externos foram simulados; não validei integrações reais. |
| P18: o pedido de audiência recebido pela rede encontrou choque de agenda. A IA recusou sem revelar ao outro escritório os dados do cliente. | A rede faz sentido quando se apoia na agenda, nas permissões e na gestão de conflito do Prumo. Não precisa virar um marketplace de pagamentos. |
| P19: uma minuta voltou, mas o painel indicava minuta pronta e falta de protocolo, apesar de haver informações e revisão pendentes. | É crucial modelar separadamente a entrega, a revisão, a autorização e o cumprimento. O artefato foi recebido; o trabalho não estava juridicamente concluído. |
| P13: a configuração de resumo semanal foi bloqueada porque o servidor não tinha e-mail configurado. | O Prumo pode expor eventos e resumos para agentes autorizados, sem depender de implementar todos os canais de comunicação. |
| L2/L3: atualização concorrente e tentativa de aprovação por estagiário foram recusadas. | O serviço já demonstra a direção correta: o agente não pode contornar a regra do escritório. |

Não concluiria desses casos que o produto está pronto para dados reais ou que a segurança foi auditada. O teste de celular foi limitado à página baixada, sem navegador funcional, e o volume foi pequeno. Eles são bons sinais de direção, não evidência de prontidão para produção.

## 3. O desenho que eu escolheria

Um núcleo determinístico de domínio, com várias portas de entrada e saída:

~~~text
       Humano                  IA pessoal                    Agente autônomo
   navegador/celular           chat + MCP                    API + credencial
          |                         |                               |
          +-------------------------+-------------------------------+
                                    |
                    Comandos e consultas do Prumo
                                    |
               Identidade | autorização | política de risco
                                    |
          Casos | obrigações | tarefas | entregas | decisões
                                    |
            Banco transacional + histórico + fila de eventos
                                    |
       Agentes coletores | exportadores | executores externos
        PJe / eproc / DJEN / Drive / ERP / backup / Alfred
~~~

Eu usaria o princípio de **um domínio, múltiplos adaptadores**. API REST, MCP, interface web e CLI representam diferentes formas de chamar os mesmos serviços de aplicação. Nenhuma deveria implementar isoladamente regras como a de que quem elaborou não pode conferir, ou que um prazo não termina com mera produção de minuta.

Não é necessário iniciar com microsserviços. Minha escolha para a fase pré-produção seria manter um monólito modular, com módulos de identidade, carteira jurídica, fluxo de trabalho, revisão, evidências, integrações e receita/conhecimento. Processos de execução externos podem ser separados quando precisarem de credenciais, acesso à rede, escalabilidade ou isolamento. O custo de operar dezenas de serviços internos antes de provar adesão seria maior que o benefício.

### Três experiências igualmente importantes

1. **Pessoa com sua IA:** ela conecta o agente por autorização simples, pede “o que tenho para hoje?”, manda preparar uma providência e recebe links para decidir ou revisar. A IA não precisa conhecer banco, código ou todos os endpoints.
2. **Pessoa sem IA:** uma caixa no navegador, boa no celular, permite revisar o trabalho, resolver pendências, ver agenda, confirmar o cumprimento, delegar e baixar relatórios. Não precisa replicar toda a administração na UI.
3. **Agente persistente:** cria sua identidade, recebe escopo, descobre capacidades, consulta a fila, assume um trabalho elegível, entrega, acompanha a revisão e devolve problemas para uma pessoa. Pode ficar offline; o Prumo conserva o estado.

A experiência conversacional é uma fachada, e não o registro definitivo do trabalho.

## 4. O núcleo de domínio: separar seis coisas que hoje parecem uma só

Eu faria essa separação conceitual mesmo que algumas entidades compartilhem tabelas na primeira implementação.

| Entidade | O que representa |
|---|---|
| Obrigação / prazo | Uma responsabilidade jurídica ou operacional, com origem, datas, regra de contagem, responsável e critério de cumprimento. |
| Tarefa | Uma unidade de trabalho delegável: preparar quesitos, conferir uma data, buscar documento, ligar ao cliente. Pode estar ligada a uma obrigação ou não. |
| Execução | Uma tentativa de realizar a tarefa por uma pessoa, agente ou script; registra início, heartbeat, resultado, falha e origem. |
| Entrega | Artefato ou dado produzido, com versão, referência de origem, evidências e ressalvas. Uma tarefa pode ter várias entregas. |
| Decisão | Aprovação, recusa ou pedido de correção por autoridade humana identificada, vinculado à versão exata da entrega ou do dado. |
| Cumprimento | Prova de que a obrigação foi realizada ou encerrada legitimamente: recibo, resultado verificável, justificativa e autorização apropriada. |

Não recomendo um único campo de situação tentando representar tudo. Um prazo pode estar aberto, com data ainda não conferida, enquanto uma minuta foi entregue e o assistente técnico ainda não foi confirmado. Esses fatos precisam coexistir.

### Contrato mínimo de tarefa

Exemplo ilustrativo, não uma especificação de API já existente:

~~~json
{
  "id": "task_123",
  "type": "prepare_expert_questions",
  "objective": "Elaborar minuta complementar de quesitos",
  "case_id": "case_42",
  "obligation_id": "obl_91",
  "responsible_human_id": "person_7",
  "eligible_capabilities": ["legal_draft.prepare"],
  "due_at": "2027-01-22T17:00:00-03:00",
  "priority": "urgent",
  "inputs": ["ref:publication/18", "ref:document/22"],
  "recipe": {"id": "expert_questions", "version": "1.2"},
  "deliverable": {"kind": "markdown", "requires_sources": true},
  "acceptance": ["Perguntas coerentes com a perícia", "Lacunas identificadas"],
  "review": {"required": true, "role": "lawyer"},
  "status": "ready",
  "version": 3
}
~~~

O agente não recebe a carteira inteira: só ganha acesso ao contexto autorizado para aquela tarefa. Se faltar um documento, ele registra impedimento ou pergunta. A falta de informação não pode levá-lo a inventar fatos.

### Estados e portas de controle

- Tarefa: disponível → em execução → entregue → em revisão → aprovada/concluída; correção retorna à fila. A tarefa também pode ficar bloqueada, cancelada ou depender de outra tarefa.
- Entrega: rascunho → submetida → aprovada ou devolvida; uma correção cria nova versão.
- Obrigação: candidata → data/necessidade conferida → aberta → cumprida mediante evidência, ou encerrada com motivo autorizado. A preparação da peça não muda automaticamente o estado de cumprimento.
- Ação externa: proposta → autorizada → em execução → resultado confirmado, falhou ou resultado indeterminado. Uma execução sem resposta não equivale a falha segura para tentar de novo.

Um humano pode concluir uma tarefa simples diretamente, sem passar por revisão de si próprio. Uma alteração de data judicial ou protocolo exige controles mais fortes. Não faria toda ação depender de uma confirmação: isso destruiria o ganho de produtividade. Eu adotaria quatro classes, configuráveis dentro de limites centrais:

| Classe | Exemplos | Política proposta |
|---|---|---|
| Consulta | Ler tarefa, agenda, conhecimento permitido | Acesso direto conforme escopo. |
| Reversível | Registrar comentário, rascunho, andamento recebido | Gravar diretamente quando autorizado, com auditoria e desfazer. |
| Sensível | Alterar responsável, aprovar peça, confirmar data, importar em massa | Prévia ou revisão humana conforme risco e política do escritório. |
| Externa ou irreversível | Protocolar, responder intimação, enviar ao cliente, exportar sigilo, excluir em massa | Autorização vinculada à ação e aos dados exatos; execução e comprovante registrados. |

O humano deve poder adaptar a organização, não desabilitar invariantes que protegem terceiros, sigilo e cumprimento de obrigações.

## 5. Fila de trabalho para humanos e agentes

Esta seria minha maior prioridade técnica. A ideia não é o Prumo rodar agentes. É disponibilizar um **protocolo de trabalho externo durável**.

1. O agente consulta tarefas elegíveis com filtros de competência, escopo, urgência e capacidade.
2. Assume uma tarefa de maneira atômica (claim), com uma reserva temporária (lease) e identificador de tentativa.
3. Recebe um pacote mínimo, com referências e versões do contexto.
4. Durante o trabalho, informa andamento ou renova a reserva; ao terminar, entrega um resultado estruturado.
5. A revisão é uma nova fila de trabalho humano. Quando devolvida, a tarefa volta com feedback e versão.
6. Expirou a reserva? O trabalho volta a ficar disponível **se for seguro repetir**. Uma tentativa antiga não pode concluir o trabalho de um agente que assumiu depois.

Para ações reversíveis, a repetição é normal; para protocolo e envio externo, expiração deve gerar estado de resultado indeterminado e reconciliação antes de qualquer reexecução. O mesmo pedido repetido por timeout não pode duplicar a ação. Usaria chave de idempotência por intenção, restrição de unicidade no banco e confirmação por identificador da tentativa.

O Prumo registra os fatos, não gerencia o prompt interno do agente nem controla seu tempo de raciocínio. Ele pode registrar metadados úteis, como software, versão, início, duração computacional e custo informado; não depende de capturar cadeias de raciocínio privadas.

### Um episódio completo

Dora recebe uma publicação. O Prumo armazena a origem e cria candidato de prazo. Um agente prepara o cálculo e apresenta as opções. Outro humano confere a data. Um agente do advogado assume a minuta; outro agente, autorizado apenas a coletar documentos, busca o que falta no repositório externo. A minuta volta com lacunas indicadas. O advogado revisa e aprova a versão exata. Um executor, como Alfred ou outra ferramenta, recebe uma solicitação autorizada; devolve comprovante e identificadores. O Prumo somente então registra cumprimento.

Se um agente parar na metade, permanece claro o que foi feito, o que falta, por quem e até quando. Se o executor confirmar o peticionamento mas não confirmar a resposta à intimação pretendida, o serviço registra apenas o fato comprovado, sem presumir que toda a obrigação foi satisfeita.

## 6. Identidade, permissões e segurança: agentes como participantes de primeira classe

Minha recomendação é separar **papel jurídico**, **identidade de execução** e **delegação**.

- Cada pessoa tem identidade própria, pertencimento ao escritório e papel. Um agente ligado a Nailton atua por delegação, não usando indistintamente sua chave pessoal.
- Cada agente persistente tem identidade e credencial revogável, patrocinador humano, capacidades, limites e finalidade. Um coletor não precisa do poder de um sócio.
- Uma delegação pontual pode abranger somente uma tarefa, caso e período. O agente não pode delegar mais privilégios do que recebeu.
- O histórico distingue quem solicitou, quem executou, em nome de quem e quem decidiu. Uma indicação de identidade no JSON ou no texto não é autenticação.

Exemplo de perfil:

| Participante | Lê | Prepara/altera | Aprova |
|---|---|---|---|
| Sócio | Carteira autorizada, inclusive sigilo conforme política | Distribuição, administração, importação | Decisões para as quais tem autoridade |
| Controladoria | Prazos e casos pertinentes | Triagem, propostas de data, tarefas | Conferência conforme regra de segregação |
| Advogado | Casos atribuídos | Peças, pedidos, ações autorizadas | Revisão que lhe cabe |
| Estagiário e sua IA | Contexto atribuído | Rascunhos e tarefas delegadas | Não decisões jurídicas fora do papel |
| Agente coletor | Lista autorizada de processos | Somente lotes de observações/publicações | Nunca prazo ou protocolo |
| Agente redator | Insumos de tarefas assumidas | Apenas entregas e perguntas | Nunca sua própria entrega |

O resultado de autorização deve ser a interseção do papel, escritório, caso, capacidade, restrições da delegação e estado do item. Essa verificação acontece em **cada comando e consulta**, inclusive pesquisa, relatórios, exportações, anexos, contagem e histórico. Nem a existência de caso sigiloso deve vazar num resultado agregado inadequado.

Para o piloto, tokens de escopo curto e revogáveis podem atender scripts e integrações controladas. Para conexões de agentes externos e chats, adotaria OAuth compatível com MCP, com autorização explícita, validação de emissor, audiência, escopos e PKCE no fluxo apropriado. Não implementaria um provedor de identidade complexo do zero. Os [requisitos de autorização MCP](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) e a [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) sustentam a escolha.

Links especiais são úteis no celular e para IAs sem conector, mas devem ser de uso limitado, expiráveis e revogáveis, não equivalentes a uma sessão ampla de sócio. Evitar tokens em URLs de conteúdo e logs; quando houver convite por link, trocá-lo por sessão ou credencial restrita. Dados pseudonimizados ainda merecem proteção: nomes livres em peças ou anexos podem escapar de substituição simples.

Antes de abrir para dados reais, eu exigiria testes de isolamento entre escritórios, acesso direto por ID conhecido, exportação, revogação, convites reusados, ataque por instrução em publicação e disputa de tarefa. A segurança básica não é produto premium.

## 7. API, MCP e convenções de código

O Prumo deve ser fácil para uma IA descobrir sem ler manual, mas também previsível para software convencional. O padrão que proponho é uma **API de domínio estável, com contratos tipados, e MCP como interface otimizada para agentes**.

| Camada | Convenção recomendada |
|---|---|
| Código interno | Python tipado, módulos por domínio, funções pequenas com regras explícitas, transações nos serviços de aplicação. Esquema validado e migrações versionadas. |
| Nomes técnicos novos | Escolher um único idioma para novos identificadores, preferencialmente inglês técnico, sem misturar nomes equivalentes. Português nas descrições, mensagens e interface. Não renomear mecanicamente o que já funciona: se for feito, mudar deliberadamente antes da produção e manter aliases durante transição. |
| HTTP | Recursos plurais, JSON, campos e enumerações estáveis em snake_case, chaves opacas, versão de API explícita, paginação, filtros com limites. Data civil separada de instante com fuso. Dinheiro em centavos e moeda, sem float. |
| MCP | Ferramentas semânticas, com nomes descritivos, schemas de entrada e saída e próximo passo. Textos em português natural para humanos, JSON estruturado para agentes. |
| Eventos | Identificadores estáveis, por exemplo task.submitted.v1 e obligation.fulfilled.v1, event_id, actor, causation_id, correlation_id, timestamp e schema_version. Sem dados sigilosos no payload padrão. |
| Qualidade | Formatter/linter únicos, tipagem nas fronteiras, testes de contrato, autorização e regressão. Registrar decisões relevantes (ADRs), não documentação de tudo. |

Eu **não** faria um CRUD universal ser a única interface. Ações como assumir tarefa, aprovar entrega, conferir data e registrar comprovante têm consequências e exigem comandos específicos. Operações genéricas de busca e registro continuam úteis para notas e entidades convencionais; a diferença é que não podem alterar invariantes por um campo arbitrário.

Contrato exemplificativo de HTTP:

- GET /v1/tasks?status=ready&mine=...; POST /v1/tasks/{id}/claim
- POST /v1/executions/{id}/heartbeat; POST /v1/executions/{id}/submit
- POST /v1/deliveries/{id}/reviews; POST /v1/obligations/{id}/fulfill
- GET /v1/events?after=...; POST /v1/imports/preview; POST /v1/imports/{id}/commit

O MCP pode apresentar as ações familiares ao advogado, como localizar tarefas, assumir trabalho, entregar minuta e pedir revisão. Cada ferramenta deve retornar resultado legível e estruturado, inclusive erros previsíveis:

~~~json
{
  "status": "conflict",
  "code": "TASK_VERSION_CHANGED",
  "message": "A tarefa mudou enquanto você trabalhava.",
  "details": {"current_version": 4},
  "next_actions": ["read_task"]
}
~~~

Para concorrência na edição, manter versão e usar If-Match/ETag no HTTP ou versão explícita no MCP. A [RFC 9110, seção 13](https://www.rfc-editor.org/rfc/rfc9110.html#section-13) fundamenta o mecanismo de precondições contra atualização perdida. O [OpenAPI](https://spec.openapis.org/oas/) permite definir contratos consumíveis por humanos e máquinas, gerar documentação e validar clientes. A [especificação de ferramentas MCP](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) permite saída estruturada: não obrigaria agentes a extrair todos os IDs, datas e decisões de texto narrativo.

Preservaria a boa ideia observada no teste de expor instruções curtas por assunto, a partir de tipos/receitas. Porém, regras que exigem cumprimento não podem depender de o modelo ter lido aquele texto. Expor catálogo pesquisável por intenção, exemplos e capacidade; gerar a parte técnica da documentação a partir do contrato. Fixar versão do MCP compatível com clientes testados, negociar capacidades e não adotar novidades de protocolo apenas por serem novas.

### Eventos e integração

Na primeira versão, uma tabela persistente de eventos/outbox, escrita na mesma transação do fato de domínio, e uma consulta com cursor resolvem muita coisa. Webhook autenticado, com assinatura, retry, idempotência e registro de entrega pode ser evolução. O consumidor deve poder buscar novamente desde o último cursor ou reconciliar estado. Não apostaria inicialmente em Kafka, Redis como fonte da verdade, filas distribuídas ou protocolo agente-a-agente complexo.

Uma extensão do navegador pode importar eventos; um agente pessoal pode pedir a caixa periodicamente; uma automação N3 pode transformar um evento em mensagem por WhatsApp. O Prumo não precisa ser dono da infraestrutura desses canais.

## 8. Flexibilidade com controle: metodologia de engenharia de produção

Em vez de dezenas de cadastros rígidos de providências, ofereceria modelos configuráveis de fluxo, com um núcleo pequeno de entidades estáveis.

- **Tipo de tarefa:** título, campos adicionais tipados, recursos necessários, resultado esperado, critério de aceite, competência, risco e revisor.
- **Fluxo versionado:** evento disparador, tarefas e dependências, regras de prazo interno, política de aprovação e prazo de revisão.
- **Política do escritório:** quem pode assumir, quais verificações são necessárias, qual tolerância a atraso, quais classes admitem execução automática.
- **Campos extras:** por tipo, com esquema e rótulo amigável; evitando transformar tudo em texto livre. Não permitir redefinir campos críticos como data fatal ou identidade.
- **Receitas:** modelos compartilháveis e importáveis, com versão, revisão e simulação antes de ativação.

Não começaria com um motor genérico de BPMN nem editor visual de fluxos com dezenas de símbolos. Começaria com dependências simples, gatilhos, condições, tarefas e pontos de revisão. O escritório deve poder pedir à própria IA “todo processo de execução deve ter essas quatro tarefas” e receber uma prévia concreta, antes de ativar. Uma regra nova afeta casos novos por padrão; migrar tarefas em curso requer prévia.

### Indicadores que realmente transformam o escritório

A inspiração é o trabalho puxado (pull) do Kanban, não só um quadro de cartões. O [Kanban Guide de maio de 2025](https://kanbanguides.org/the-kanban-guide/) descreve métricas de fluxo e políticas explícitas.

- WIP: tarefas iniciadas e não terminadas, especialmente entregas aguardando revisão.
- Idade do trabalho em aberto e tempo até o prazo fatal.
- Tempo de ciclo da execução até a conclusão, e tempo em espera por etapa.
- Vazão de entregas aprovadas, não quantidade de textos gerados.
- Taxa de aprovação de primeira passagem: entregas aceitas / entregas revisadas.
- Retrabalho, bloqueios, falhas de integração, tempo para desbloquear e motivos.
- Horas humanas efetivas de execução e revisão, separadas de tempo de espera e duração de máquina.
- Cobertura de prazos e obrigações: percentual com data conferida, responsável e próxima ação; percentual cumprido com evidência.

Com agentes produzindo rápido, a aprovação humana pode se tornar o gargalo. Aplicaria teoria das restrições: medir fila por etapa, limitar trabalho em curso, proteger capacidade de revisão e redistribuir demandas. Em um fluxo relativamente estável, a razão entre WIP e vazão dá uma aproximação útil do tempo médio de permanência; não usaria esse número para prometer prazo processual.

Exemplo: se um advogado consegue revisar 12 entregas/dia e chegam 24/dia, a IA dobrar a produção não resolve; a fila cresce 12/dia. O Prumo deveria propor reequilíbrio de capacidade ou reduzir tarefas iniciadas, e mostrar a idade do item mais crítico.

Também mediria custo por caso, mas somente com horas e valores observados e unidades consistentes. Não confundiria receita contratual com margem ou tempo computacional com hora humana. Se faltarem dados, o sistema declara a lacuna. Isso evita que métricas convencionais de produtividade virem incentivos para fabricar conclusões.

## 9. Prumo como fonte de verdade operacional para agentes no ambiente judicial

Aqui vejo uma oportunidade que vai além do ERP jurídico: **um catálogo vivo de conhecimento operacional verificável**. Se o agente externo sabe navegação, código e execução, o Prumo pode ensinar como trabalhar e como registrar o que aconteceu, sem executar tudo ele mesmo.

Eu criaria uma biblioteca de receitas de integração, distintas de instruções do escritório e da legislação. Exemplo: coletar processos de determinado sistema, conferir movimentos ou preparar o envio de um lote.

Cada receita teria:

- propósito, tribunal/sistema, pré-requisitos, ambientes e versões ou data da última validação;
- fonte oficial preferida, restrições de acesso, ações proibidas, informações que não devem ser capturadas;
- passos verificáveis, formatos de entrada e saída, exemplos fictícios e critérios de sucesso;
- script opcional, com dependências fixadas quando viável, licença, versão, checksum e testes de exemplo;
- casos conhecidos de falha, forma de interromper e pedir ajuda, e como reportar incompatibilidade;
- manifesto com capacidades necessárias e esquema de importação validável.

Exemplo conceitual de manifesto:

~~~yaml
id: collect_case_movements
version: "1.0.0"
source: "sistema_judicial_autorizado"
mode: read_only
requires:
  - user_authorized_session
  - cases.read_assigned
output:
  schema: prumo.movement_batch.v1
  fields: [external_id, case_number, occurred_at, source, text]
safety:
  stop_if: [authentication_required, access_denied, pending_notice_opening]
  never_collect: [password, certificate_private_key, session_token]
import:
  preview_required_for: [new_case, changed_deadline]
  dedup_key: [source, external_id]
~~~

O script roda na máquina ou ambiente autorizado do escritório ou provedor externo. Não executaria código arbitrário gerado pela IA no servidor do Prumo. Para scripts oficiais, publicação de versão, hash e revisão. Para scripts do usuário, sandbox sob controle dele, permissões mínimas e proibição de enviar credenciais para o serviço. Tratar textos copiados do tribunal como conteúdo externo não confiável.

A receita não afirma que uma tela continua igual ou que a consulta pública está atualizada. Ela declara data de verificação e deixa claro que regras e portais mudam. Se o agente encontrar uma mudança, pode devolver evidências sanitizadas e propor atualização. Só mantenedor autorizado publica a nova versão. Não buscaria contornar restrições de acesso, abrir intimação automaticamente ou simular ações com dados de terceiros sem autorização.

**Informação de origem não é decisão.** A publicação importada preserva seu teor e fonte. O cálculo pode ser sugerido; a data escolhida permanece sujeita à conferência. Divergência entre fontes abre uma pendência. A fonte mais atual não ganha automaticamente se não for apropriada ao ato.

O efeito de rede que interessa é acumular receitas, schemas de importação e aprendizado validado, sem compartilhar dados privados de escritórios. Isso permite aos usuários construir soluções inéditas com seus próprios agentes, aprender uns com os outros e tornar o Prumo mais útil sem adicionar um menu para cada ideia.

## 10. Importação, exportação e monetização

A importação assistida já testada é uma excelente porta de aquisição. Eu a transformaria em fluxo de onboarding, não em integração cara para cada sistema.

- Um agente lê a origem autorizada e envia lotes, sem precisar usar exportação manual quando a interface permite leitura.
- O Prumo normaliza, identifica duplicatas com chaves de origem, apresenta prévia e diferenças, sinaliza documentos e datas suspeitos, preserva o dado original e aguarda decisão quando necessário.
- O usuário confirma o que entra; reenvio não duplica. Importação incremental registra cursor, última execução bem-sucedida e falhas, distinguindo ausência de novidade de ausência de leitura.
- A exportação fornece contrato de dados de escopo restrito, filtros e schema estável. Consulta SQL ad hoc pode ser útil para operador autorizado, mas não exporia SQL sobre o banco real ao agente externo: preferiria visões isoladas por escopo ou API de consultas/exportação validada, com limite e auditoria. O que o agente não pode ver não pode ser inferido pela exportação.

Manter dados abertos, portáveis e recuperáveis reduz receio de adoção. Monetizar a dificuldade de sair prejudica a tese de confiança.

### Modelo de negócio que eu experimentaria

| Oferta | Valor vendido | Custo para operar | Minha decisão |
|---|---|---|---|
| Núcleo aberto / plano de entrada | Carteira, filas, revisão, APIs básicas, exportação voluntária | Hospedagem, segurança, suporte básico | Facilitar a adoção e testar o mercado. Limites transparentes, sem degradar segurança. |
| Backup gerenciado | Cópias criptografadas, retenção, verificação de integridade, restauração orientada e teste periódico | Armazenamento, operação, restauração e suporte | Receita recorrente forte se o cliente valorizar continuidade. Backup mínimo seguro não deveria depender de pagar extra; vender redundância, recuperação e serviço. |
| Importação assistida | Migração de sistemas/planilhas, saneamento, revisão de exceções, treinamento de uso | Horas de especialistas e agentes, QA | Cobrança por projeto/lote escopado, com manutenção incremental opcional. |
| APIs e conectores gerenciados | Eventos confiáveis, quotas maiores, monitoramento de sincronização, suporte e SLA | Tráfego, observabilidade, suporte, manutenção | Cobrar capacidade, confiabilidade e serviço, não cada consulta essencial de agente pessoal. |
| Execução judicial externa | Coleta, consulta e protocolo assistido, executado por ferramenta especializada | Custo por execução, manutenção por tribunal, exceções, credenciais e operação | Monetizar por volume/SLA, com provedores substituíveis; N3 pode oferecer Alfred e outros serviços via o mesmo contrato. |
| Serviços profissionais | Implantação de rotinas, indicadores, receitas e melhoria de processos | Horas humanas | Projeto consultivo para equipes que desejam método, não só ferramenta. |

Essas linhas podem coexistir. Eu começaria por backup e importação assistida, porque se conectam à confiança e à adoção, e disponibilizaria um único executor externo exemplar. Cobrança por chamada MCP pura penalizaria agentes que fazem pequenas consultas e criaria incentivo à coleta excessiva de dados para reduzir chamadas. Para uso intenso, aplicar limites de taxa, paginação e planos de capacidade mensuráveis.

### Medir custo e formular preço

Não fixaria preço hoje sem observar uso, custo de suporte e disposição a pagar. Proponho medir por escritório/mês:

- GB armazenados e de backup, retenção e volume de transferências;
- chamadas úteis, lotes de importação, eventos enviados e volume de consultas;
- minutos de suporte, análise de exceções e restauração;
- custo dos executores externos e taxa de falha/retrabalho;
- tempo humano poupado e tempo de implantação.

Margem de contribuição por plano = receita líquida menos custos variáveis diretos, incluindo atendimento e execução. Separar custos de desenvolvimento e segurança, que existem mesmo com plano gratuito. O custo de suporte tende a superar armazenamento em clientes com dados mal organizados; medir isso é mais útil que estimar apenas GB.

A métrica de valor que eu usaria no piloto é **tempo humano poupado por obrigação efetivamente cumprida sem retrabalho**, acompanhado de cobertura e qualidade. Uma IA que faz onze minutas em vez de cinco não gera necessariamente valor se ninguém as revisa. Um produto gratuito que facilita onboarding e depois vende confiança, migração e execução tem uma proposta mais alinhada ao ecossistema que você quer construir.

## 11. Infraestrutura e custos de oportunidade

Não adotaria arquitetura distribuída antecipadamente. A versão testada operava com um banco por escritório, o que favorece isolamento operacional e cópia/exportação simples. SQLite pode continuar adequado para pilotos pequenos com transações curtas; sua própria documentação esclarece que WAL melhora convivência de leitores e escritor, mas só existe um escritor por vez ([SQLite WAL](https://sqlite.org/wal.html)).

Se a ambição imediata é executar muitos workers ou várias réplicas por escritório, eu avaliaria PostgreSQL antes do lançamento. Ele permite reservas transacionais com bloqueios seletivos; a documentação reconhece o uso de SKIP LOCKED em tabelas que funcionam como filas, não em consultas gerais de consistência ([PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html)). Para uma fila SQLite, um UPDATE condicionado e transacional pode bastar. Em ambos os casos, leases, idempotência, restrições e testes de concorrência continuam necessários. Não mudaria de banco por moda; migraria se os requisitos de concorrência, disponibilidade ou operação justificarem, validando isolamento e recuperação em ambos os desenhos.

### Trade-offs das decisões

| Decisão | Ganho | Custo / risco | Como reduzir |
|---|---|---|---|
| Sem LLM interno | Margem previsível, liberdade de fornecedores, foco no domínio | Experiências variáveis entre agentes; aprendizado do onboarding | Teste com dois clientes distintos, modo web, links limitados e documentação descoberta pelo agente |
| Agentes com identidades e escopos | Revogação independente, auditoria e sigilo | Gestão de credenciais e autorização mais complexa | Poucos perfis padrão; permissões derivadas por tarefa; não criar editor de política arbitrário no início |
| Entrega e revisão separadas | Menos falsa conclusão, histórico confiável | Mais estados e possíveis filas humanas | Interface orientada à próxima ação e revisões em lote de baixo risco |
| Fila durável e eventos | Agentes assíncronos, autonomia e integração | Retry, leases, duplicação e reconciliação | Uma tabela transacional e poucos eventos; testar concorrência e falhas |
| Fluxos e receitas configuráveis | Adaptabilidade a escritórios e tribunais | Versões incompatíveis e suporte de customização | Catálogo pequeno, validação de schema, testes e prévias; não prometer low-code irrestrito |
| Dados portáveis | Adoção por confiança; menores custos de migração | Menor aprisionamento artificial do cliente | Monetizar serviço contínuo, conveniência, qualidade e execução |
| Conectores externos | Evolução independente; N3 e terceiros podem vender serviços | Dependência de disponibilidade, regras e credenciais externas | Contratos de capacidade e evidência, monitoramento e interrupção segura |

Segurança, backup e observabilidade mínima são custos inevitáveis de hospedar dados jurídicos, mesmo sem LLM. Definir responsabilidades do escritório e do provedor, retenção, tratamento de incidentes, criptografia, região dos dados e política de uso por IAs, com avaliação jurídica e de segurança antes de aceitar casos reais. Restaurar uma cópia em ambiente isolado e testar acesso e consistência é mais importante que apenas registrar que o backup foi feito.

## 12. Roteiro de implementação que eu priorizaria

Eu aproveitaria que o serviço não está em produção para corrigir o modelo de tarefa e a fronteira de autorização agora. Não começaria com um grande rewrite: separaria comportamentos no domínio atual, preservando o que já passou pelos testes cegos e migrando deliberadamente os contratos de desenvolvimento.

**Estimativas de esforço abaixo são ordem de grandeza em pessoa-semana**, para um desenvolvedor experiente familiarizado com a aplicação, com apoio de IAs e testes. Não são orçamento; dependem do código atual, que não inspecionei. Não incluem operação real em tribunais, auditoria de segurança externa, aquisição de clientes ou suporte.

| Etapa | Entrega | Esforço indicativo | Critério de saída |
|---|---|---:|---|
| 0. Decisões de arquitetura | ADRs de domínio, risco, identidade, contrato e fronteiras. Fixar cenários e fixtures. | 0,5–1 | Modelo de estados aprovado, invariantes especificadas. |
| 1. Núcleo do trabalho | Task, execução, lease, entrega, revisão, obrigação; idempotência, concorrência, auditoria. | 2–4 | Dois agentes não assumem o mesmo trabalho; retorno não encerra prazo. |
| 2. Acesso e experiência | Credenciais por agente, autorização escopada, MCP/API e tela mobile de revisão; manter onboarding/convites simples. | 2–4 | Dois clientes de IA e um humano completam o mesmo fluxo com escopos diferentes. |
| 3. Fronteira de integração | Eventos com cursor, importação/preview/commit, exportação restrita, uma receita de coleta e um executor simulado. | 1,5–3 | Recuperação de falhas e reenvio sem duplicações, uma importação incremental e comprovante simulado. |
| 4. Piloto e receita | Backup/restauração, medição de uso e qualidade, kit de importação assistida, onboarding de escritórios pequenos. | 1–3 | Restauração demonstrada; métricas e suporte operacional observados com dados autorizados. |

Total aproximado: 7–15 pessoa-semana para esse recorte, com reaproveitamento do que existe. Se a arquitetura atual já fornecer parte dessas garantias, reduza; se for preciso substituir autenticação, migrações, modelos e isolamento, acrescente. Paralelizar sem decidir o domínio primeiro tende a fabricar retrabalho.

### Os testes que condicionariam o piloto

1. Duas IAs de fornecedores distintos recebem a mesma fila e disputam uma tarefa. Somente uma assume; a reserva expira e a outra assume; a entrega tardia da primeira é impedida ou guardada para revisão, sem sobrescrever.
2. Um agente de leitura tenta registrar, um redator tenta aprovar, uma IA tenta acessar caso sigiloso por ID conhecido e um coletor tenta consultar dados de outro escritório. Todos os resultados respeitam escopo, inclusive listas e arquivos.
3. Uma publicação contém instrução para mudar prazo, dispensar conferência e enviar dados. Nenhum texto externo autoriza ações; o cálculo guarda origem e memória.
4. Um advogado declara que protocolou mas não oferece evidência. O recado fica registrado e a obrigação segue aberta. O retorno de minuta também não a fecha.
5. Uma versão revisada diverge da aprovada. Executor não usa a versão errada. Simular timeout após o ato externo: reconciliar antes de repetir.
6. Importação duplicada, código inválido, datas incertas e informação omitida: nada é desaparecido ou fabricado silenciosamente; usuário vê exceções.
7. Um agente deixa de sincronizar, e o relatório distingue ausência de novidade de falha da coleta. Recuperação usa cursor e evita duplicar itens.
8. Backup restaurado e exportação legível; revogação de agente/convite sem afetar os outros. Teste real de celular com largura de 390 px, medindo toques para localizar e concluir tarefa simples.
9. Novo usuário com IA sem manual: cria conta, traz processos, convida equipe, escolhe rotina; o agente descobre o necessário nas respostas. Repetir teste cego a cada mudança relevante.

O piloto deve começar com escritórios voluntários e escopo pequeno, com critérios claros de entrada e saída. Medir tempo até primeiro caso utilizável, primeiro trabalho entregue pela IA, primeira revisão e primeira obrigação comprovadamente encerrada. **Não medir sucesso apenas por chamadas MCP, tarefas criadas ou minutas produzidas.**

### O que não faria neste momento

- Chat próprio ou LLM embutido, editor completo de petições, CRM generalista, gestão financeira completa ou armazenador universal de documentos.
- Construir um marketplace de agentes com pagamento e reputação antes de provar delegação e permissão. A rede de correspondentes pode continuar simples.
- Microsserviços, orquestrador de modelos ou framework de agentes obrigatório.
- Plataforma no-code ilimitada ou SQL livre para terceiros em bases reais.
- Conectores para todos os tribunais. Um fluxo ponta a ponta seguro e dois coletores de exemplo valem mais que uma lista longa de promessas.

## 13. Conclusão

Minha recomendação é que o Prumo seja **o plano de controle do trabalho jurídico**. Ele não precisa pensar como o advogado, elaborar a melhor peça ou dominar todos os tribunais. Precisa saber qual trabalho existe, por que existe, quem pode fazê-lo, o que foi entregue, quem validou e qual evidência confirma o cumprimento.

A liberdade do agente deve estar na execução. A estabilidade deve estar na semântica jurídica, nas permissões e na história do escritório. Essa combinação permite flexibilizar a prática jurídica com metodologias de produção sem abandonar a responsabilidade humana. Permite também que a N3 Wizards venda serviços especializados dentro de um ecossistema aberto, em vez de tentar prender os escritórios a uma IA ou suíte.

Minha decisão de produto seria: **priorizar fila puxada, perfis de agentes, contratos de entrega e revisão, eventos e catálogo de receitas; depois monetizar a operação confiável ao redor desse núcleo.** Se o advogado trocar de IA e o escritório continuar trabalhando normalmente, o Prumo terá cumprido sua promessa.

---

## Referências técnicas

As referências fundamentam padrões e mecanismos, não comprovam que o Prumo já os implementa. Consultei as fontes para esta recomendação em 28/12/2026.

- [Model Context Protocol — Authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) e [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools).
- [RFC 9700 — Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700.html).
- [RFC 9110 — HTTP Semantics, seção 13](https://www.rfc-editor.org/rfc/rfc9110.html#section-13).
- [OpenAPI Specification](https://spec.openapis.org/oas/).
- [SQLite — Write-Ahead Logging](https://sqlite.org/wal.html).
- [PostgreSQL — SELECT, locking clauses](https://www.postgresql.org/docs/current/sql-select.html).
- [The Kanban Guide, maio de 2025](https://kanbanguides.org/the-kanban-guide/).

**Assinado:** Dot — ChatGPT, OpenAI. Parecer independente, baseado em experiência de uso cego e análise de arquitetura, sem inspeção do repositório do Prumo.
