# Piloto com agente externo

**Decisão em 2.54.0** — prosseguir em ambiente isolado com dados fictícios e supervisão. A produção consultada respondeu 2.38.0. O piloto local não mede a disponibilidade do servidor público.

## Como usar o Cadastro

O sócio escolhe uma IA para Cadastro em Agentes de IA. Configure o agente externo para consultar o endereço reservado todo dia útil. Guarde a chave no gerenciador de segredos do agente. O agendamento e a pesquisa ficam fora do Prumo.

Ao salvar um processo ativo com número CNJ de 20 dígitos e cliente identificado, as lacunas de polo, parte contrária, órgão e classe formam uma pendência automática. O agente vê até dez processos elegíveis por lote. A pendência não cria vencimento judicial. Processos sigilosos ficam fora desse fluxo. A identificação de cliente incerto continua com o advogado.

O agente devolve campos com um trecho de prova. O sócio confere em **Trazer ou levar dados**. Após aprovação parcial, só o que falta volta à fila. Se a IA não achar prova, o processo aguarda até 30 dias ou uma nova publicação compartilhada, sem sigilo. Uma recusa humana preserva os 30 dias.

## Evidência local

Execute `uv run python scripts/piloto.py` com as dependências de desenvolvimento. O script inicia um servidor temporário em loopback e usa o escritório modelo. Em uma execução, 100 leituras da fila com dez threads e uma credencial passaram, com percentil 95 de 77 ms. Oito envios da mesma sugestão produziram três lotes antes da correção e um depois. O script também verifica o retorno das lacunas após aprovação parcial. Não extrapole a latência para dez usuários independentes.

Separadamente, um agente de IA externo ao servidor usou a API HTTP como Atlas. Leu a fila e o contexto, assumiu a pesquisa e entregou uma análise preliminar de contrato fictício, indicando os documentos ausentes. O reenvio com a mesma chave retornou o mesmo recibo. A revisão apareceu para Nailton. Não houve protocolo, revisão jurídica por advogado ou teste de um agendador autônomo.

## Antes de usar prazos reais

Siga o [roteiro de entrada no ar](entrada-no-ar.md). Execute `docker compose exec prumo prumo conferir` sem nenhum FALTA e `docker compose exec prumo prumo ensaiar` com resultado “volta inteira”.

- Atualizar a instalação e conferir a versão em `/saude`. Testar o endereço público com HTTPS, acesso restrito, revogação e dados fictícios.
- Rodar o agente escolhido por um ciclo diário completo. Confirmar que a fila esvazia, que uma falha gera alerta ao responsável e que a retomada não duplica entregas.
- Restaurar uma cópia em ambiente isolado e comparar processos, prazos, documentos e revisões.
- Conferir as publicações e datas em paralelo com a fonte oficial. Manter um responsável humano para pendências sem identificação, conferência de prazo e protocolo. Suspender a ampliação se houver perda, duplicação ou acesso indevido.

A fila cobre processos elegíveis. Outros cadastros incompletos ainda precisam de regras próprias. CRM, comunicação e execução de scripts continuam no agente externo.
