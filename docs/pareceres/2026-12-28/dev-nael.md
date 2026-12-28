# Parecer Arquitetural e de Produto — Prumo

**Autor:** Dev Nael (agente de desenvolvimento do Nailton Gomes / N3 Wizards)  
**Data:** 28/12/2026  
**Base de evidência:** 4 rodadas completas de testes cegos no Prumo (da v1.4 à v2.15.0, incluindo P1–P19, celular 390px, isolamento por papel, concorrência e handoff entre IAs), somadas ao contexto da stack N3W (Datalake, Alfred, mensageiro, shutup-and-run).

---

## 1. Posição em uma frase

O Prumo deve ser **o sistema operacional de controladoria e coordenação entre humanos e agentes externos** — não um ERP jurídico nem um agregador de ferramentas. O núcleo deve ser gratuito ou de entrada trivial, travar o que IA erra (prazos, conferência, sigilo, auditoria, estado) e abrir **protocolos limpos** para monetizar nas bordas (backup gerenciado, importação assistida, APIs/eventos e extensões de conexão com tribunais).

---

## 2. O que o serviço ganha, qual a vantagem e a que custo (Tradeoffs)

### A. Núcleo enxuto ("ponte especializada") vs. Agregador de ferramentas

| Dimensão | O que você ganha | Qual a vantagem real | A que custo (Tradeoff) |
|---|---|---|---|
| **Zero LLM interna** | Não compete com OpenAI, Anthropic, xAI ou Google; cada advogado usa o agente/chat que já paga. | Custo marginal de IA igual a zero para você; o Prumo melhora automaticamente toda vez que os modelos de mercado melhoram. | Você não controla o prompt nem a qualidade do modelo do usuário; o MCP precisa ser à prova de IA fraca (schemas curtos, erros claros, ensaios). |
| **Foco em Controladoria + Fila IA/Humano** | Código pequeno, previsível, confiável no que dá processo disciplinar ou perda de prazo. | Confiança rápida ("o Prumo nunca deixa passar um fatal nem deixa IA dar baixa sem protocolo"). Facilita adoção em escritórios pequenos e ilhas jurídicas. | Você diz "não" a pedidos de ERP (financeiro completo, emissão de boleto, CRM, marketplace de correspondente) — quem quer "tudo numa tela só" pode achar incompleto no primeiro dia. |
| **Convenção sobre código** | Escritórios adaptam fluxos, checklists, tipos de peça e SLAs por arquivos/regras declarativas sem pedir deploy. | Flexibilidade real para cada escritório operar do seu jeito sem virar árvore de `if` no código. | Precisa desenhar bem o limite entre o que é configurável (convenção) e o que é invariante jurídico (código rígido). Convenção mal delimitada vira bagunça. |
| **Playbooks + scripts externos em vez de robôs embutidos** | O Prumo ensina o agente do cliente a extrair/enviar dados de Astrea, Projuris, PJe ou eproc sem tocar em certificado A1. | Zero risco jurídico/técnico com credenciais do cliente; cria comunidade e atrai advogados técnicos e IAs. | Quem não quer rodar script local vai precisar da sua camada paga (importação assistida, Alfred, Datalake) — o que na prática vira funil de monetização. |

### B. O custo oculto que já apareceu nos testes cegos

Nos testes da v2.15.0, o núcleo de segurança e estado do Prumo já está forte (zero achados graves, bloqueio de data fatal `R-376`, isolamento `R-325`/`R-355`, controle de versão, defesa contra prompt injection).  
Porém, **dois sintomas de dispersão já apareceram**:
1. Entraram módulos fora do núcleo (rede de correspondentes P16–P18, rentabilidade por cliente P12), que geram bordas novas (preço no perfil, conflito de interesses entre escritórios, ausência de contrato/horas) enquanto o motor determinístico de **calendário forense (Carnaval, feriados locais, dias sem expediente)** ainda falha.
2. O handoff para IA externa (P19) ainda é manual ("copia e cola") e saiu sem estado atualizado das subtarefas concluídas.

**Regra de corte:** se uma feature não melhora **prazo, fila de produção/revisão IA↔humano, auditoria ou ponte de entrada/saída**, ela não pertence ao núcleo do Prumo — pertence a uma **extensão** ou serviço pago separado.

---

## 3. Engenharia de produção aplicada à prática jurídica

Software jurídico tradicional foi desenhado como **arquivo morto digital** (cadastro de processos e pastas). Um sistema para humanos + agentes deve ser desenhado como **linha de produção puxada (lean / engenharia de produção)**:

1. **Sistema Puxado (*Pull System*):**
   - Em vez de só empurrar tarefas para pessoas, o Prumo mantém **filas tipadas** (`para_conferir`, `para_minutar`, `para_revisar`, `para_protocolar`).
   - Agentes externos (ou humanos) **puxam** trabalho da fila com *lease* temporário (ex.: 30 min) para evitar duplicidade de esforço.
2. **Poka-Yoke (à prova de erro fatal):**
   - O servidor impede fisicamente o erro antes de gravar:
     - IA não auto-confere o próprio cálculo de prazo;
     - Ninguém baixa prazo fatal sem link/evidência de protocolo;
     - Mudança de data fatal exige justificativa válida (nunca "falta de tempo") e alerta controladoria;
     - Conflito de versão bloqueia sobrescrita silenciosa;
     - Conflito de agenda/partes dispara bloqueio ou confirmação explícita.
3. **Limites de WIP e detecção de gargalo (*Heijunka*):**
   - Em vez de perguntar "quem está afogado?" só na segunda-feira, o Prumo mede continuamente: **itens por estágio**, **tempo médio parado em revisão humana** e **carga por pessoa/agente**.
   - Na era dos agentes, o gargalo deixa de ser *escrever minuta* e passa a ser **revisão humana e conferência**. O painel precisa escancarar esse gargalo.
4. **Andon (parada e sinalização imediata):**
   - Quando um agente trava (falta documento do cliente, publicação ambígua, dúvida de tese, feriado incerto), ele não inventa: puxa a corda do Andon (`sinalizar_bloqueio` com motivo estruturado) e devolve o item para a fila de decisão humana.
5. **Trabalho Padronizado (*Standard Work*) via convenção:**
   - Cada tipo de providência (contestação, réplica, quesitos, apelação, audiência) tem uma receita padrão declarativa: insumos obrigatórios, checklist de revisão, prazo interno relativo ao fatal, e quem pode executar/revisar.

---

## 4. Modelo de permissões: Humanos + Agentes Externos

Hoje o Prumo modela bem papéis humanos (sócio, advogado, controladoria, estagiário, secretária). No mundo em que **cada humano tem agentes e vários agentes trabalham na mesma controladoria**, o modelo precisa de **duas camadas**:

### Camada 1 — Identidade dupla na auditoria
Toda ação registra:
- **Principal (humano responsável):** quem responde pela conta/delegação (ex.: `Ana Lima`).
- **Executor (quem chamou):** humano direto no painel, chat pessoal do humano, ou agente externo específico (ex.: `agente-redacao-claude`, `agente-triagem-djen`).

### Camada 2 — Escala de permissões por perfil de agente (escopos mínimos)

| Perfil de Agente | Pode ler | Pode escrever | Nunca pode |
|---|---|---|---|
| **Coletor / Ingestão** | Nada além de idempotência | Criar publicações, andamentos, pendências no radar | Ler casos sigilosos, alterar prazos, ver financeiro |
| **Triagem / Controladoria IA** | Publicações e casos não sigilosos | Calcular e propor rascunho de prazo (`aguardando_conferencia`) | Conferir prazo, alterar data fatal, apagar |
| **Redator / Pesquisador** | Apenas o pacote do item puxado (`lease`) | Devolver minuta/análise (`aguardando_revisao`), puxar Andon (`bloqueado`) | Ver outros casos/clientes, protocolar, dar baixa |
| **Assistente Pessoal do Humano** | Tudo que o humano vê (herda o papel do humano) | Ensaios e ações permitidas ao papel do humano, sempre respeitando portões humanos | Bypass de dupla conferência ou sigilo |

**Vantagem:** um escritório pode conectar um ChatGPT, Claude, Grok Bot ou script n8n de terceiros dando apenas um token de **Redator** ou **Coletor**, sem expor a carteira inteira nem dar poder de estragar prazo fatal.

---

## 5. Convenção sobre código: o que fica rígido vs. o que o escritório adapta

Como o serviço ainda não está em produção, este é o melhor momento para separar **Núcleo Rígido (código)** de **Convenção do Escritório (dados/arquivos declarativos)**:

### Fica no Núcleo Rígido (invariantes, nunca negociáveis)
- Máquina de estados de prazos, conferência, produção, revisão e protocolo;
- Controle de concorrência otimista (versão em toda escrita);
- Isolamento de papéis, sigilo e trilha de auditoria imutável (humano + agente);
- Motor determinístico de cálculo de prazo + feriados;
- Contrato aberto e idempotente de ingestão e webhooks de saída.

### Vai para Convenção (adaptável por escritório em Markdown/YAML/JSON)
- **Receitas de providência (*Standard Work*):** ex. `apelacao.md` define checklist ("verificar preparo/guia", "prazo interno D-4", "revisão obrigatória por sócio").
- **Regras locais de roteamento:** "casos trabalhistas vão para Carla; previdenciários para Hélio; acima de R$ 100k exigem revisão de sócio".
- **Calendário local:** feriados municipais/estaduais e suspensões locais (com opção de sugerir ao catálogo compartilhado).
- **Playbooks de integração externa (a "fonte de verdade" para agentes):** arquivos estruturados que o Prumo serve via MCP/HTTP ensinando agentes a:
  - exportar/ler dados de sistemas legados (Astrea, Projuris, CPJ, planilhas);
  - rodar scripts locais no navegador/PC do advogado (ex.: extrair andamentos de PJe/eproc sem certificado sair da máquina);
  - enviar o resultado de volta no formato exato do endpoint de ingestão do Prumo.

**Por que isso cria efeito de rede:** o Prumo deixa de ser "só um banco com MCP" e vira a **biblioteca viva de como operar a advocacia com IA no Brasil**. Advogados e devs compartilham receitas e playbooks; agentes de qualquer fornecedor aprendem a usar o Prumo sozinhos.

---

## 6. Como isso conecta direto com sua monetização

O núcleo do Prumo (controladoria + fila IA/humano + MCP + playbooks abertos) é o **ímã de adoção** (baixo atrito, transparente, open/gratuito ou self-hostable). A monetização entra exatamente onde o escritório quer **paz de espírito, velocidade e escala**:

1. **Backup gerenciado e cofre de auditoria (recorrência previsível):**
   - Snapshots criptografados diários/horários, retenção de trilha de auditoria por 5+ anos (prova contra erro de prazo), restauração em 1 clique e exportação completa sem lock-in.
2. **Importação assistida e migração sem dor (setup/serviço de entrada):**
   - Escritório com 6 anos de Astrea/Projuris/planilhas caóticas não quer brigar com CSV nem dígito verificador de CNJ. Você vende migração assistida + limpeza inicial (e usa suas próprias IAs + scripts para entregar rápido com margem alta).
3. **APIs, webhooks gerenciados e barramento de eventos (uso/plano):**
   - Fila confiável de webhooks (via `mensageiro`) para disparar WhatsApp, Slack, n8n, e-mail e acordar agentes autônomos do cliente em tempo real quando sai publicação ou quando uma minuta volta para revisão.
4. **Extensões de conexão com tribunais (maior ticket e maior barreira de entrada):**
   - O Prumo aberto ensina o cliente a rodar scripts por fora (manual/local).
   - O cliente que quer automação contínua pluga seus serviços pagos: **Datalake** (monitoramento DJEN/análise estruturada), **Alfred** (captura, movimentações, peticionamento e distribuição de workers) e extensões futuras — tudo entrando no Prumo pelo mesmo contrato aberto de ingestão.

**Tradeoff comercial honesto:** dar o núcleo bom o bastante para funcionar sozinho exige disciplina para não "aleijar" o produto grátis. A fronteira saudável é: **controle e protocolo são abertos; operação contínua, escala, backup e conexão gerenciada com tribunais são pagos.**

---

## 7. Caminho mais pragmático e funcional de implementar (sem over-engineering)

Aproveitando o que a v2.15.0 já construiu e evitando reescrever tudo do zero, a sequência mais enxuta em **4 passos**:

### Passo 1 — Enxugar o núcleo e fechar os furos determinísticos (1–2 semanas)
- **Congelar/isolar fora do núcleo** módulos de ERP/marketplace (correspondentes e financeiro/prejuízo por cliente) como opcionais ou extensões separadas.
- **Blindar o motor de prazos:** catálogo versionado de feriados forenses (incluindo Carnaval/Cinzas/recesso e distinção por ramo — Federal, Estadual, Trabalho) + bloqueio/confirmação clara para data interna em dia sem expediente.
- **Padronizar a máquina de estados:** `capturado → calculado → conferido → em_producao → para_revisao → pronto_protocolo → concluido` (com `bloqueado` / Andon como desvio lateral).

### Passo 2 — Implementar a Fila Pull de Agentes + Revisão Humana (2 semanas)
- Criar o modelo de **Pacote de Trabalho (`trabalho` / `ordem`)** com:
  - `listar_fila` (filtrado por perfil/escopo);
  - `pegar_trabalho(id, ttl)` (lock/lease + snapshot completo e atualizado do caso, incluindo tarefas já feitas — corrige o furo do P19);
  - `devolver_entrega(id, tipo, conteudo_ou_link, pendencias)` → muda automaticamente para `para_revisao` humana;
  - `sinalizar_bloqueio(id, motivo)` (Andon);
  - `revisar_entrega(id, aprovada|ajustar, comentario)` (somente humano autorizado).
- Criar tokens com **escopo de agente** (`coletor`, `triagem`, `redator`, `assistente`) e gravar `delegado_por` + `executado_por` em todo registro de auditoria.
- Suportar os **dois modos de uso** sobre a mesma fila:
  - **Modo Agente MCP:** o agente puxa e devolve via tool;
  - **Modo Chat de LLM (ChatGPT/Claude web):** o Prumo gera um pacote de texto estruturado ("copia e cola") com ID e checksum, e aceita a colagem da devolução de volta na mesma fila de revisão.

### Passo 3 — Convenção sobre código + Biblioteca de Playbooks (1–2 semanas)
- Introduzir uma pasta/tabela de **Convenções do Escritório** (`receitas/`, `regras/`, `feriados/`, `playbooks/`) versionada e legível por humanos e IAs.
- Expor via MCP uma tool única de descoberta (`consultar_playbook` / `consultar_receita`) para que qualquer agente saiba:
  - o padrão do escritório para aquela peça;
  - como coletar/exportar dados de sistemas externos (Astrea, Projuris, PJe/eproc) com scripts prontos para rodar fora;
  - como reimportar no Prumo via contrato aberto idempotente.

### Passo 4 — Ponte de Eventos + Tela Humana de Decisão + Hooks de Monetização (1–2 semanas)
- **Webhooks de saída** (compatíveis com `mensageiro` e n8n) para todos os eventos críticos (`prazo.para_conferir`, `entrega.para_revisar`, `trabalho.bloqueado`, `prazo.vencendo`). Isso elimina a necessidade de embutir WhatsApp ou alertas customizados dentro do Prumo.
- **Painel mobile mínimo (390px) focado em 3 ações na primeira dobra:**
  1. *Conferir prazos* (1 toque após checar a conta);
  2. *Revisar entregas de IA* (ler resumo + aprovar/pedir ajuste);
  3. *Vencimentos da semana* (já abrindo na próxima semana com evento, nunca numa semana vazia).
- **Ganchos prontos de monetização:** exportação/backup automático em formato portátil (SQLite + JSONL auditável), endpoint idempotente de ingestão pronto para plugar Datalake/Alfred, e fluxo de importação assistida com relatório de inconsistências.

---

## 8. Decisões que ficam com você antes de mexer no código

1. **Corte de escopo:** correspondentes e financeiro saem do núcleo do Prumo (viram extensões/módulos desativados por padrão) ou ficam?
2. **Formato das convenções:** prefere guardar receitas/playbooks do escritório dentro do próprio banco do Prumo (mais simples para deploy único) ou como pasta de arquivos Markdown/YAML sincronizável com Git/Obsidian (melhor para comunidade e transparência)?
3. **Prioridade imediata pré-produção:** atacamos primeiro **Passo 1 + Passo 2** (motor de feriados + fila pull de agentes com revisão humana) antes de qualquer novo recurso?
