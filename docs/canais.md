# O que cabe ao painel, ao MCP e à API

Auditoria da versão 2.48.0 para um escritório de uma a dez pessoas. **A API geral cobre parte do trabalho.** Antes de oferecer integrações sob medida, completar um ciclo comum para qualquer agente externo consultar a fila, assumir um item e devolver o resultado para revisão.

## Como ler a matriz

As colunas descrevem os caminhos identificados no código. “Mesa” no celular significa abrir a mesa rápida, não uma segunda implementação. Um traço indica que não identificamos operação dedicada equivalente. A possibilidade de escrever uma nota genérica não comprova que a transição do trabalho seja a mesma.

As rotas da API abaixo têm prefixo `/v1`. Links de tela com token, acessos específicos de agentes e a entrada de contas são interfaces HTTP separadas. O inventário cobre as operações publicadas no OpenAPI de /v1 e as ferramentas declaradas no servidor MCP, incluindo as condicionais. A comparação web é por fluxo, sem inventariar cada botão.

| Fluxo | Desktop | Celular | MCP | API geral | Controle e decisão proposta |
|---|---|---|---|---|---|
| Abrir conta | Formulário | Mesmo formulário | — | — | Na instalação com central, IA usa `POST /contas` e `POST /contas/voltar` antes de ter credencial. Manter essa entrada separada. |
| Configurar escritório e equipe | Equipe e agentes | Link de gestão | `montar_escritorio`, `equipe` | `GET /equipe` | Montagem pelo sócio. Listar membros não concede poder de administrá-los. |
| Orientar a IA | Comandos e links | Mais | `onde_estamos`, `tipos`, `link_da_tela` | `GET /eu`, `GET /tipos` | Aplicar identidade e visibilidade do solicitante. Links de tela ficam fora dos dados de negócio. |
| Cliente, processo, publicação e prazo | Fichas e busca | Lista e ficha | `buscar`, `ler`, `contexto_do_caso` | `GET /notas`, `GET /notas/{nota_id}` | Preservar sigilo também em vínculos e resultados. Falta equivalência do contexto consolidado. |
| Registrar, alterar e relacionar | Formulários e vínculos | Cadastro rápido | `registrar`, `atualizar` | `POST /notas`, `PATCH /notas/{nota_id}`, `POST /vinculos` | Alteração requer versão. Registro e vínculo são operações distintas. Não presumir repetição segura de criação. |
| Tratar DJEN e contar prazo | Publicações e triagem | Chegadas | `diario`, `triar`, `contar_prazo` | — | Separar proposta de triagem, validação e decisão jurídica. Implantar contrato específico só após testar permissões. |
| Criar principal com etapas | Editor com resumo | Criar prazo | — | — | Gravação conjunta em `central_prazos.executar`. Escopo total e papel de revisão. Judicial exige advogado ou sócio como responsável. |
| Distribuir prazo existente | Organização de prazo | Organizar meu prazo | `passar` com plano | `POST /prazos/{prazo}/distribuir` | Escopo total. Prévia e código vinculados ao plano. Repetição confirmada pode gerar conflito. Reusar este serviço. |
| Consultar e assumir | Agendas | Lista | `pegar_trabalho` sem ou com identificador | `GET /fila` | A consulta traz até dez itens próprios e não inicia trabalho. Falta a ação de assumir em /v1. |
| Entregar, revisar e fechar | Ficha e revisão | Ações do trabalho | `entregar`, `conferir`, `encerrar` | — | Separar entrega para revisão de encerramento por comprovante. A conexão que só prepara não decide. |
| Protocolar | Configuração do executor | Acompanhamento | `protocolar` | Porta especial abaixo | Advogado ou sócio com decisão e executor habilitado. Não confundir com enviar uma minuta. |
| Alterar equipe e sigilo do assunto | Quem pode ver? | Mesa | — | — | Sócio com acesso total. Prévia atualizada, repasses e notas na mesma transação. Conservar a espera aplicável ao sigilo. |
| Agenda e carga | Pessoas e IAs separadas | Agenda | `agenda`, `mover_compromisso` | — | Distinguir leitura de alteração. A projeção do rascunho é local e não reserva tempo. |
| Relatórios e preferências | Painel, histórico e modelos | Mais e mesa | `painel` | `GET /eu/revisao`, `PUT /eu/revisao` | API específica para antecedência pessoal. Não implica suporte aos modelos ou ao histórico completo. |
| Acompanhar novidades | Avisos | Resumo | `avisos` configura e-mail | `GET /avisos` consulta mudanças | Funções diferentes. Guardar o cursor após processar o lote e evitar reenviar avisos. |
| Importar e corrigir dados | Importação e revisão | Link de revisão | `importar`, `arrumar`, `decidir` | — | Separar proposta e gravação. Conferir papel e escopo por ação, inclusive ao desfazer. |
| Rotinas e pendências | Listas | Lista do dia | `fluxos`, `pendencias` | — | Priorizar os comandos já usados por agentes. Verificar demanda antes de criar novos endpoints. |
| Pedir documentos | Link de envio | Link de envio | `link_para_cliente` | — | Sócio, advogado ou secretaria com decisão. Preservar acesso limitado do destinatário. |
| Reiniciar laboratório | Demonstração isolada | Demonstração | `recomecar` | — | Ferramenta restrita a sócio em laboratório, com confirmação. Reiniciar visita de demonstração é outra operação. |

### Porta exclusiva do executor de tribunal

Credencial de extensão e prefixo `/v1/portas/executor_tribunal`. A reserva e a consulta de trabalho em andamento pertencem ao executor. Antes de repetir um envio externo de resultado incerto, reconciliar o pedido e o comprovante.

- `POST /reservar` e `GET /em-andamento`
- `POST /pedidos/{pedido}/andamento`
- `POST /pedidos/{pedido}/falha`
- `POST /pedidos/{pedido}/comprovante`

## Decisões propostas para a primeira equipe real

1. **Primeiro PR de produto** — Expor em /v1 o início e a entrega para revisão usando os mesmos serviços de `pegar_trabalho` e `entregar`. Limitar o primeiro contrato à minuta. Testar duas IAs concorrentes, reenvio após perda da resposta, item sigiloso, escritório errado e conexão sem poder de decisão. Aceitar quando a mesma tentativa produzir uma só entrega e a pessoa puder revisá-la no painel.
2. **Segundo PR** — Permitir a criação conjunta nos canais necessários, com uma transação e proteção contra duplicação. Comparar os resultados da web, MCP e API em bases idênticas. Se uma etapa falhar, nenhum item deve ficar gravado. Manter a distribuição posterior como operação distinta.
3. **Antes de expandir** — Simular um dia com advogado solo e depois com dois colaboradores. Medir tarefas repetidas, entregas duplicadas e intervenções do sócio. Decidir então sobre triagem e administração por API. Manter o controle de acesso e as regras de decisão no serviço compartilhado.

O escritório configura papéis, filas e modelos reutilizáveis. A pessoa escolhe preferências de visualização e antecedência. Nenhum fluxo deve depender do nome do escritório, do agente ou do fornecedor de IA. No desktop, concentrar comparação e revisão. No celular, priorizar consulta, captura e decisão curta. Deixar leitura de e-mail, Drive e geração de textos com os agentes externos.

## Evidência e manutenção

- [Web](../src/prumo/web.py), [cadastro](../src/prumo/central_prazos.py), [estação](../src/prumo/estacao.py), [contas](../src/prumo/porta_contas.py) e [acesso específico de agentes](../src/prumo/porta_agente.py).
- [MCP](../src/prumo/servidor_mcp.py) filtra por papel, escopo e instalação. [API geral](../src/prumo/api.py) autentica por Bearer. [Porta do executor](../src/prumo/portas.py) tem autenticação própria. A autorização precisa valer no serviço, inclusive quando a ferramenta está oculta.
- [Testes de distribuição](../tests/test_plano_prazo.py) cobrem prévia MCP confirmada via HTTP, concorrência e repetição pelo celular. [Testes de equipe](../tests/test_equipe_processo.py) cobrem mudança de carga e reversão de repasses.
- [Teste de inventário](../tests/test_canais.py) compara nomes e métodos. Mudanças de parâmetros, permissões e efeitos exigem revisão funcional. A auditoria não certifica equivalência de comportamento nem repetição segura de todos os comandos.
