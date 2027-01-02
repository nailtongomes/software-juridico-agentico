# O que cabe ao painel, ao MCP e à API

Auditoria da versão 2.48.0 atualizada na 2.51.0 para um escritório de uma a dez pessoas. **A API geral cobre parte do trabalho.** O ciclo de consulta, início e entrega de minutas para revisão já está disponível.

## Como ler a matriz

As colunas descrevem os caminhos identificados no código. “Mesa” no celular significa abrir a mesa rápida, não uma segunda implementação. Um traço indica que não identificamos operação dedicada equivalente. A possibilidade de escrever uma nota genérica não comprova que a transição do trabalho seja a mesma.

As rotas da API abaixo têm prefixo `/v1`. Links de tela com token, acessos específicos de agentes e a entrada de contas são interfaces HTTP separadas. O inventário cobre as operações publicadas no OpenAPI de /v1 e as ferramentas declaradas no servidor MCP, incluindo as condicionais. A comparação web é por fluxo, sem inventariar cada botão.

| Fluxo | Desktop | Celular | MCP | API geral | Controle e decisão proposta |
|---|---|---|---|---|---|
| Abrir conta | Formulário | Mesmo formulário | — | — | Na instalação com central, IA usa `POST /contas` e `POST /contas/voltar` antes de ter credencial. Manter essa entrada separada. |
| Configurar escritório e equipe | Equipe e agentes | Link de gestão | `montar_escritorio`, `equipe` | `GET /equipe` | Montagem pelo sócio. Listar membros não concede poder de administrá-los. |
| Orientar a IA | Comandos e links | Mais | `onde_estamos`, `tipos`, `link_da_tela` | `GET /eu`, `GET /tipos` | Aplicar identidade e visibilidade do solicitante. Links de tela ficam fora dos dados de negócio. |
| Cliente, processo, publicação e prazo | Fichas e busca | Lista e ficha | `buscar`, `ler`, `contexto_do_caso` | `GET /notas`, `GET /notas/{nota_id}` | A ficha de publicação inclui `origens_djen` quando disponíveis. Preservar sigilo também em vínculos e resultados. Falta equivalência do contexto consolidado. |
| Registrar, alterar e relacionar | Formulários e vínculos | Cadastro rápido | `registrar`, `atualizar` | `POST /notas`, `PATCH /notas/{nota_id}`, `POST /vinculos` | Alteração requer versão. Registro e vínculo são operações distintas. Não presumir repetição segura de criação. |
| Tratar DJEN e contar prazo | Publicações e triagem | Chegadas | `diario`, `triar`, `contar_prazo` | `GET /triagem`, `POST /triagem/{publicacao}`, `POST /triagem/{publicacao}/regra` | A API simula por padrão. A versão lida protege a decisão. Agente autônomo só sugere. | |
| Criar principal com etapas | Editor com resumo | Criar prazo | `registrar` com etapas | `POST /prazos` | Gravação conjunta em `central_prazos`. Escopo total e papel de revisão. Judicial exige advogado ou sócio como responsável. |
| Retomar ou transferir fila | Escritório, Passar a fila de uma IA | Passar a fila de uma IA | `passar` | `POST /fila/transferir` | Só entre IAs próprias ou de uma delas para o responsável. Prévia e confirmação. |
| Distribuir prazo existente | Organização de prazo | Organizar meu prazo | `passar` com plano | `POST /prazos/{prazo}/distribuir` | Escopo total. Prévia e código vinculados ao plano. Repetição confirmada pode gerar conflito. Reusar este serviço. |
| Coordenar subagentes | Linha nos prazos e Escritório | Todos os prazos do escritório | `tipos` com subagentes e execução individual | `GET /fila/coordenacao`, `POST /fila/coordenacao` | Início atômico de até cinco etapas novas da própria IA. Execução no cliente. |
| Consultar e assumir | Agendas | Lista | `pegar_trabalho` sem ou com identificador | `GET /fila`, `POST /trabalhos/{item}/assumir` | A consulta traz até dez itens próprios. Assumir inicia prazo ou etapa. |
| Salvar progresso | Onde o trabalho parou, na ficha | Todos os prazos do escritório | `pegar_trabalho` com id e parcial | `POST /trabalhos/{item}/progresso` | Só o executor em andamento pode gravar. Atualizar a versão antes de entregar. |
| Entregar, revisar e fechar | Ficha e revisão | Ações do trabalho | `entregar`, `conferir`, `encerrar` | `POST /trabalhos/{item}/minutas` | Apenas envio à revisão. Separar entrega para revisão de encerramento por comprovante. A conexão que só prepara não decide. |
| Protocolar | Configuração do executor | Acompanhamento | `protocolar` | Porta especial abaixo | Advogado ou sócio com decisão e executor habilitado. Não confundir com enviar uma minuta. |
| Alterar equipe e sigilo do assunto | Quem pode ver? | Mesa | — | — | Sócio com acesso total. Prévia atualizada, repasses e notas na mesma transação. Conservar a espera aplicável ao sigilo. |
| Fechamento | Escritório | Fechar o dia | `agenda` com pessoa fechamento, `entregar` | `GET /fechamento`, `POST /prazos/{prazo}/cumprir` | Sócios e controladoria veem o balanço visível. Para cumprir, mensagem e versão do prazo. |
| Agenda e carga | Pessoas e IAs separadas | Agenda | `agenda`, `mover_compromisso` | — | Distinguir leitura de alteração. A projeção do rascunho é local e não reserva tempo. |
| Relatórios e preferências | Painel, histórico e modelos | Mais e mesa | `painel` | `GET /eu/revisao`, `PUT /eu/revisao` | API específica para antecedência pessoal. Não implica suporte aos modelos ou ao histórico completo. |
| Acompanhar novidades | Avisos | Resumo | `avisos` configura e-mail | `GET /avisos` consulta mudanças | Funções diferentes. Guardar o cursor após processar o lote e evitar reenviar avisos. |
| Importar e corrigir dados | Importação e revisão | Link de revisão | `importar`, `arrumar`, `decidir` | — | Separar proposta e gravação. Conferir papel e escopo por ação, inclusive ao desfazer. |
| Rotinas e pendências | Listas | Lista do dia | `fluxos`, `pendencias` | — | Priorizar os comandos já usados por agentes. Verificar demanda antes de criar novos endpoints. |
| Pedir documentos | Link de envio | Link de envio | `link_para_cliente` | — | Sócio, advogado ou secretaria com decisão. Preservar acesso limitado do destinatário. |
| Reiniciar laboratório | Demonstração isolada | Demonstração | `recomecar` | — | Ferramenta restrita a sócio em laboratório, com confirmação. Reiniciar visita de demonstração é outra operação. |
| Cobertura do DJEN | Escritório | Todos os prazos do escritório | `diario` | `GET /diario/cobertura` | Sócios e controladoria consultam as fontes atuais. Advogado no plantão recebe apenas OABs, com `escopo=oabs`. A escala é administrada por sócio na mesa. |

### Porta exclusiva do executor de tribunal

Credencial de extensão e prefixo `/v1/portas/executor_tribunal`. A reserva e a consulta de trabalho em andamento pertencem ao executor. Antes de repetir um envio externo de resultado incerto, reconciliar o pedido e o comprovante.

- `POST /reservar` e `GET /em-andamento`
- `POST /pedidos/{pedido}/andamento`
- `POST /pedidos/{pedido}/falha`
- `POST /pedidos/{pedido}/comprovante`

## Decisões aprovadas

Ver [sequência do roadmap](roadmap.md#sequência-aprovada-após-a-auditoria-de-canais).

## Permissões e confirmações de prazos

| Ação | Quem pode fazer | Se algo mudar |
|---|---|---|
| Criar o principal com etapas | Sócio, advogado ou controladoria com escopo total. O advogado pode cadastrar um novo prazo judicial para um colega habilitado. | Reenvio com a mesma chave exige acesso aos registros e vínculos originais. |
| Acrescentar etapa a prazo judicial existente | Advogado responsável, sócio ou controladoria com acesso total. | A inclusão direta pelo cadastro verifica o responsável atual. Distribuir por plano requer prévia e confirmação. |
| Distribuir por plano | Mesmo grupo. A tela pessoal atribui a quem planeja. No MCP e na API, cada IA indicada, inclusive como opção, deve estar sob responsabilidade da pessoa. | O código vale para a mesma pessoa e o mesmo plano. Uma alteração no assunto, no prazo, nas etapas visíveis ou no perfil escolhido exige revisar novamente. |
| Transferir fila de IA | Na tela ou no MCP, ambas as IAs devem estar sob responsabilidade da pessoa autorizada. | A prévia perde validade se mudar o assunto de qualquer item, a fila ou o nome de uma das IAs. |
| Iniciar ou entregar como agente autônomo | No MCP e na API, a etapa precisa estar disponível na fila da IA. | Uma etapa dependente permanece bloqueada até a conclusão da anterior. Consultar o recibo de uma entrega não inicia outra. |

O código de distribuição pode passar de um canal a outro para a mesma pessoa com acesso total e o mesmo plano. Se a confirmação falhar, consulte a situação atual antes de pedir nova aprovação. A autorização de leitura ou preparação não permite confirmar a distribuição.

Os [testes entre canais](../tests/test_permissoes_canais.py) cobrem estes fluxos. Outros atos, como protocolo e administração de contas, mantêm suas próprias regras.

## Cadastro com etapas

Use uma conexão de sócio, advogado ou controladoria com escopo total. Um agente autônomo pode receber etapas. Os IDs de responsáveis e revisores estão em `equipe` ou `GET /v1/equipe`. O cadastro grava diretamente e pode ampliar o acesso ao assunto. Confira os destinatários antes de enviar.

Na API, envie `POST /v1/prazos` com Bearer, JSON e o cabeçalho `Idempotency-Key: inicial-001`. No MCP, chame `registrar` com o exemplo abaixo. Para converter o exemplo para a API, use o objeto `campos` como corpo, remova `tentativa` e inclua `"tipo":"tarefa"`. Substitua os IDs fictícios e as datas.

```json
{
  "tipo": "tarefa",
  "campos": {
    "tentativa": "inicial-001",
    "descricao": "Preparar petição inicial",
    "quem": "id_advogado",
    "data": "2027-02-12",
    "etapas": [
      {"descricao": "Pesquisar precedentes", "quem": "id_ia", "data": "2027-02-09", "revisor": "id_advogado", "duracao_min": 45},
      {"descricao": "Reunir documentos", "quem": "id_colega", "data": "2027-02-10"}
    ]
  }
}
```

- Para trabalho interno, use `tipo` igual a `tarefa` e opcionalmente um vínculo com cliente, caso ou processo. Para judicial, use `prazo`, informe `processo`, a data fatal e um advogado ou sócio responsável. O ID da publicação pode ser enviado em `origem` no judicial.
- Uma a dez etapas internas herdam o vínculo. Cada data deve ser igual ou anterior à principal. Duração de 5 a 1440 minutos. A IA escolhida precisa estar sob responsabilidade de quem cadastra.
- O retorno inclui `id` do principal e `etapas` com os IDs na ordem enviada. Leia os alertas da criação quando presentes. Se a última etapa falhar, o conjunto inteiro é desfeito.
- Use uma chave inédita por cadastro e pessoa no escritório, com 1 a 128 letras ASCII, números ou sinais `._:-`. Após falha de rede, repita os mesmos dados e chave pela API ou MCP. O recibo devolve os IDs enquanto todos estiverem acessíveis. Alertas não são armazenados no recibo. Trocar os dados com chave já gravada gera conflito (HTTP 409). O painel não compartilha essa chave.
- Para dividir um prazo que já existe, use a prévia de `passar` com plano ou `POST /v1/prazos/{prazo}/distribuir`.

## Minutas pela API

Use o token Bearer do escritório em todas as chamadas. Um agente autônomo só inicia etapas atribuídas a ele e liberadas na fila. Publicações e pedidos seguem seus próprios fluxos.

1. Consulte `GET /v1/fila` e escolha um trabalho disponível.
2. Faça `POST /v1/trabalhos/{item}/assumir` sem corpo. Guarde a versão retornada junto com o identificador. Para prazo judicial, a data precisa estar conferida antes da entrega.
3. Envie `POST /v1/trabalhos/{item}/minutas` com uma chave inédita por pessoa no escritório. Exemplo para versão 2, com texto em Markdown ou, em vez de texto, o campo `link`.

```http
Content-Type: application/json
Idempotency-Key: 3e173274-33ca-4787-ba28-77a806e9e33e

{"versao":2,"texto":"# Minuta de contestação","recado":"Conferir os valores."}
```

O recibo contém `id` do documento, `trabalho` e `versao_recebida`. A revisão cabe a outra pessoa com acesso. Se faltar revisor automático, indique `revisor`. A rota não aceita comprovante nem encerra o trabalho.

Se a resposta se perder, repita a mesma chave, versão e conteúdo enquanto tiver acesso. A chave vale para essa tentativa de entrega pela API, inclusive em chamadas simultâneas. Dados divergentes ou versão superada em nova tentativa geram 409. Confira o andamento antes de tentar de novo. Para corrigir uma minuta devolvida, obtenha a nova versão e use outra chave. Não alterne entre MCP e API para repetir uma entrega.

O escritório configura papéis, filas e modelos reutilizáveis. A pessoa escolhe preferências de visualização e antecedência. Nenhum fluxo deve depender do nome do escritório, do agente ou do fornecedor de IA. No desktop, concentrar comparação e revisão. No celular, priorizar consulta, captura e decisão curta. Deixar leitura de e-mail, Drive e geração de textos com os agentes externos.

## Evidência e manutenção

- [Web](../src/prumo/web.py), [cadastro](../src/prumo/central_prazos.py), [estação](../src/prumo/estacao.py), [contas](../src/prumo/porta_contas.py) e [acesso específico de agentes](../src/prumo/porta_agente.py).
- [MCP](../src/prumo/servidor_mcp.py) filtra por papel, escopo e instalação. [API geral](../src/prumo/api.py) autentica por Bearer. [Porta do executor](../src/prumo/portas.py) tem autenticação própria. A autorização precisa valer no serviço, inclusive quando a ferramenta está oculta.
- [Testes de distribuição](../tests/test_plano_prazo.py) cobrem prévia MCP confirmada via HTTP, concorrência e repetição pelo celular. [Testes de equipe](../tests/test_equipe_processo.py) cobrem mudança de carga e reversão de repasses.
- [Teste de inventário](../tests/test_canais.py) compara nomes e métodos. Mudanças de parâmetros, permissões e efeitos exigem revisão funcional. A auditoria não certifica equivalência de comportamento nem repetição segura de todos os comandos.

## Cadastro parcial

Para guardar dados insuficientes, envie a `POST /v1/prazos` com Bearer e `Idempotency-Key` o seguinte corpo.

```json
{"tipo":"cadastro","assunto":"processo","descricao":"Oficina Lagoa Azul, número começa por 0812"}
```

No MCP, use `registrar(tipo="cadastro", campos={"assunto":"processo","descricao":"Oficina Lagoa Azul, número começa por 0812","tentativa":"entrada-17"})`. Use a mesma chave ao repetir entre canais.

Escolha `cliente` ou `processo`. Informe até 240 caracteres, sem dados sensíveis no título. Se já há assunto no escritório, informe o ID em `caso` para aplicar o acesso correspondente. Sem vínculo, o trabalho é do escritório. Opcionais incluem `quem` (ID) e `data` (AAAA-MM-DD). A data padrão é hoje. Na ausência de especialista habilitada, o autor recebe o trabalho. Ao delegar a uma IA própria, o autor revisa. Depois da identificação, pesquise duplicatas e registre ou complete a ficha correta. Uma entrega sozinha não cria cliente, processo ou prazo judicial.

### Distribuição de cadastros

Peça à sua IA “Configure Dot para receber meus cadastros incompletos de clientes e deixe a revisão comigo”. O sócio define o campo `faz` da IA na equipe exatamente como **Cadastro automático de clientes** ou **Cadastro automático de processos**. Para desligar, altere a função. O assento Cadastro continua pesquisando processos com número completo em seu próprio canal.

Apenas relatos sem `caso` e sem `quem` entram nessa distribuição. Só vale uma IA ativa do autor com a especialidade exata e um token total válido, limitado pelo papel de agente. Se houver empate ou nenhuma elegível, o trabalho permanece com o autor. Para escolher outra pessoa ou IA própria, informe `quem`. Uma repetição com a mesma chave preserva o destino, mesmo depois de reconfigurar a equipe. A IA consulta a fila e entrega a proposta ao autor pelo fluxo de minutas.

## Retomar uma fila

Em Filas das IAs, escolha a origem e **Eu assumo**. No MCP, use `passar(item="fila:Dot", para="mim")`. Pela API, envie `{"de":"Dot","para":"mim"}` a `POST /v1/fila/transferir`. O destino também pode ser outra IA sob sua responsabilidade.

Mostre os itens ao responsável e aguarde autorização. Repita o pedido com `confirmar` da prévia. A aprovação vale para aquela pessoa, itens, versões e destino. Se a lista mudar, refaça a prévia. A transferência preserva datas. Só entram trabalhos disponíveis e visíveis. Etapas bloqueadas e entregas aguardando revisão permanecem no fluxo original.
