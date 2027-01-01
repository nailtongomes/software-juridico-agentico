# Cobertura para o lançamento

Esta matriz avalia o Prumo 2.61.0 para um advogado solo ou equipe de até dez pessoas. Compara pedidos de trabalho com funções anunciadas pelos fornecedores. As páginas comerciais não comprovam desempenho, cobertura de todos os tribunais nem equivalência entre planos.

## O que demonstrar a quem está migrando

| Pedido | O que já se pode mostrar | O que continua fora ou exige validação |
|---|---|---|
| Trazer a carteira | Importação, mapeamento de colunas e conferência com `importar` e `decidir` | Obter a exportação autorizada. Validar cada formato com amostras antes de prometer compatibilidade. |
| Achar um processo e seus prazos | Busca local na mesa por CNJ com e sem pontuação, nome sem acentos e etiquetas vinculadas | Busca limitada aos registros carregados e trechos disponíveis. |
| Evitar perda de prazo | Triagem de publicações, contagem assistida, responsável, etapas, revisão e comprovante | Conferir fontes e indisponibilidades por tribunal. Não prometer captura universal nem data fatal automática. |
| Dividir serviço e cobrir ausências | Agenda de pessoas e de IAs, estimativas, modelos, filas e fluxos recorrentes | Validar a entrega e a retomada com o agente escolhido pelo cliente. |
| Manter o cliente informado | Prazos de retorno, links de documentos e histórico | Agente prepara a mensagem no canal do escritório. Envio depende de autorização. |
| Justificar trabalho e honorários | Relatórios de carteira, equipe, risco e boletim. Lembretes de cobrança e repasse | Horas reais, conciliação, emissão e cobrança ficam com as ferramentas financeiras. |
| Trabalhar com documentos | Referências, modelos, minutas e conferência | Permissões, versões, assinatura e certificado no provedor escolhido. |
| Organizar a captação | O trabalho jurídico aceito pode virar cliente ou pendência de cadastro | Funil, propostas e contatos comerciais no CRM ou na planilha do escritório. |

Consulte o [guia entregue ao agente](../src/prumo/paginas/externos.md) e o [critério de escopo](principios.md#o-que-entra-e-o-que-fica-de-fora). Uma orientação para a IA não equivale a uma integração pronta.

## Funções encontradas nas páginas oficiais

Consulta em 01/01/2027. A lista é seletiva e não atribui a todos os planos uma função anunciada pelo fornecedor. Ausência de menção significa que o item não foi verificado.

| Produto e evidência | Funções anunciadas | Decisão para o Prumo |
|---|---|---|
| [Astrea · Central de Ajuda](https://astrea.aurum.com.br/pt-BR/) e [Publicações e prazos](https://astrea.aurum.com.br/pt-BR/collections/1402848-publicacoes-e-prazos) | Atualizações dos tribunais, bloqueio de publicações duplicadas, alertas de falha em intimações, contagem de prazos, agenda, Kanban, atendimentos, honorários, indicadores e IA. | Destacar a última leitura bem-sucedida e os limites de cada fonte. Verificar duplicidade e falhas antes de expandir os formatos do painel. |
| [EasyJur](https://easyjur.com/) | Captura de intimações e andamentos, cálculo de prazos, CRM, financeiro, fluxos com agentes de IA, integração via MCP e avisos por WhatsApp e e-mail. A oferta inclui também serviços de operação jurídica. | MCP por si só já aparece no mercado. Demonstrar um agente do cliente assumindo uma etapa, outro continuando e o advogado revisando, sem exigir um modelo de IA específico. |
| [Legal One Firm · pacotes](https://www.thomsonreuters.com.br/pt/juridico/legal-one/firm/pacotes.html) | Importação por planilha, acompanhamento de andamentos, painel de publicações, agenda Google e Outlook, modelos preenchidos, controle de horas e acessos, automações e APIs. Analytics e Workflow aparecem também como adicionais. | Demonstrar a importação e o calendário. Distinguir assinatura do calendário de sincronização bidirecional. Reservar a estimativa para carga de trabalho. |
| [Projuris ADV](https://www.projuris.com.br/adv/) | Intimações, andamentos, cálculo de prazos, agenda e tarefas, coleta de documentos, WhatsApp, espaço do cliente, Kanban, distribuição, auditoria, apontamento de horas e financeiro. | Testar o percurso do pedido de documentos até a revisão. Manter o canal de atendimento no aplicativo do escritório. |
| [ADVBOX](https://advbox.com.br/software-juridico) | Workflow jurídico, CRM, financeiro, indicadores de produtividade, Taskscore e IA Justine para interpretar intimações e sugerir ações. | Mostrar carga, revisão e o que está sem responsável. Evitar pontuar funcionários por volume. |

## Teste de lançamento sugerido

Com dados fictícios, receber uma publicação e conferir a origem. Vincular cliente e processo, criar um prazo com duas etapas e delegar a primeira a um agente externo. Interromper o agente, retomar a fila com acesso autorizado e conferir que há uma única entrega. Pedir ao revisor que devolva a minuta para correção. Verificar que o fechamento exige a prova aplicável e que uma pessoa sem acesso ao assunto não consegue lê-lo. Repetir com apenas o advogado como revisor e depois com uma equipe de três.

Registrar tempo até a primeira entrega, intervenções manuais, duplicações e falhas sem alerta. O resultado precisa indicar o que ainda depende de uma pessoa. Um teste de demonstração não comprova cobertura judicial em produção.

## Próximas decisões

1. **Baixo custo.** Validar se o filtro de responsável e período na mesa reduz a procura manual na reunião semanal. Respeitar os mesmos registros visíveis e filtros das contagens.
2. **Antes do piloto.** Confrontar publicações de uma amostra autorizada com a fonte original e simular uma IA indisponível. Verificar quem recebe o alerta e quem retoma o trabalho. Uma lacuna aqui tem prioridade sobre filtros.
3. **Conforme demanda.** Para faturar por hora, orientar a criação de um timesheet externo ligado às etapas pela API. Manter horas reais e tarifas no aplicativo do escritório. Seguir a [diretriz de escopo](principios.md#o-que-entra-e-o-que-fica-de-fora).
