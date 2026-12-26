# Proposta de MVP — "Têmis" (codinome provisório) · v3

> Um **motor de conhecimento** do escritório que **conecta advogados**, e que a IA de cada um
> consegue ler, escrever e evoluir dentro das permissões da pessoa. É pequeno, roda numa VPS e
> atende até 10 usuários. Captura de dados, protocolo, diários e portal do cliente são **extensões**.

Data: 21/12/2026 · Status: rascunho v3.1 (revisada). O foco passa a ser o núcleo (conhecimento + conexão
entre advogados). Alfred, Datalake e capturas próprias passam a ser extensões.

Documentos relacionados: [regras de negócio](regras.md) · [extensibilidade](extensibilidade.md)

> **Onde estamos hoje: [roadmap.md](roadmap.md).** Este documento é a proposta original.
>
> **Plano atualizado (22/12/2026):** [Têmis como ponto de encontro de IAs e pessoas](trabalho-e-agentes.md)
> traz o plano aprovado para as semanas 4 a 8, que substitui o da seção 10.

---

## 1. O paradigma

| Sistema jurídico tradicional | Têmis |
|---|---|
| O advogado vai até a tela | A IA do advogado vai até o sistema (MCP); a tela é fallback |
| Quer ser o lugar de tudo | Núcleo pequeno de **conhecimento e conexão**; o resto se pluga como extensão |
| Cada advogado é uma ilha | Ilhas conectadas: cada um é dono do seu trabalho, e pedidos, passagens e conhecimento circulam |
| Dados presos em formulários | Notas tipadas + texto livre + vínculos, como um Obsidian com SQLite compartilhado |
| Mudar o sistema exige desenvolvedor | A IA propõe, o servidor simula, o advogado testa e o sócio aprova |

## 2. Arquitetura em camadas

```text
        IAs das pessoas (Claude, ChatGPT…) · agente do escritório · telas de fallback
                                   │ MCP / API / views
┌──────────────────────────────────────────────────────────────────────────────┐
│ NÚCLEO                                                                       │
│  Motor de conhecimento        Conexão entre advogados       Regras (R-xx)    │
│  notas, tipos, vínculos,      caixa de entrada, pedidos,    prazos, visibi-  │
│  contexto para IA, busca,     passagem de bastão, menções,  lidade, auditoria│
│  linha do tempo, conhecimento cobertura, "quem sabe"                         │
│                                                                              │
│  Extensões de configuração: campos, tipos, workflows, quadros, relatórios    │
└──────────────────────────────┬───────────────────────────────────────────────┘
                               │ PORTAS (contratos estáveis)
      ┌───────────────┬────────┴────────┬────────────────┬──────────────────┐
      ▼               ▼                 ▼                ▼                  ▼
  fonte de        fonte de          executor de      canal com o        agenda e
  publicações     processos         tribunal         cliente            arquivos
  ──────────      ──────────        ──────────       ──────────         ──────────
  Datalake        Datalake          Alfred           Portal do          .ics, Drive,
  rotina de       DataJud direto    manual com       cliente            OneDrive
  diários         captura própria   comprovante      (e-mail, outros)
  API própria     API própria
  manual          manual
```

- **O núcleo funciona sem nenhuma extensão.** Tudo pode ser lançado à mão ou pela IA. Uma
  extensão só automatiza a entrada ou a saída (R-90).
- **O núcleo não conhece o Alfred nem o Datalake pelo nome.** Ele conhece portas. O Alfred é
  um *executor de tribunal*, e o Datalake é uma *fonte de processos e publicações*. Uma captura
  própria do escritório, ou uma API de dados que você venha a criar, se pluga na mesma porta.
- Detalhes do contrato das portas: [extensibilidade, seção 12](extensibilidade.md).

## 3. Motor de conhecimento

### 3.1 Tudo é nota

```text
nota
  id, tipo, titulo, corpo_md          -- texto livre em Markdown
  campos_json                         -- campos do tipo, validados por JSON Schema
  dono_id, visibilidade               -- privado | caso | escritorio (+ sigiloso, R-40)
  origem                              -- pessoa, IA de pessoa, extensão X
  versao, criada_em, atualizada_em
vinculo(origem_id, destino_id, rotulo)  -- [[links]] com rótulo: "cliente de", "desdobramento de", "fundamenta"
evento(quem, via, acao, nota_id, antes, depois, quando)   -- linha do tempo e auditoria
```

Tipos que já vêm prontos. Cada um é um JSON Schema versionado, e o escritório adiciona outros
pela IA, sem migração de banco:

| Grupo | Tipos |
|---|---|
| Pessoas e relações | `pessoa` (equipe), `cliente`, `lead`, `parte`, `parceiro` (correspondente, perito) |
| Trabalho jurídico | `caso`, `processo` (com quem está, próxima revisão, processo pai), `publicacao`, `prazo`, `compromisso`, `tarefa` |
| Conexão | `pedido` (entre colegas), `passagem` (de bastão), `comentario` |
| Conhecimento | `conhecimento` (tese, estratégia, modelo, aprendizado), `nota` (livre: ata, memória do cliente) |
| Impacto | `valor` (honorários, custas, alvarás, RPV): o tipo é do núcleo; painéis e sugestões automáticas vêm como pacote |

### 3.2 O que faz disso um motor, e não só um banco

| Capacidade | O que faz | Por que importa para a IA |
|---|---|---|
| **Contexto montado** | `contexto(caso)` devolve um dossiê em Markdown: resumo, partes, processos e desdobramentos, prazos abertos, com quem está, últimos eventos, conhecimento vinculado e pedidos pendentes | a IA começa a conversa sabendo do caso, em poucos tokens, sem 20 chamadas |
| **Linha do tempo única** | eventos de todas as fontes (pessoas, IA, extensões) num só fio por caso | responde "o que aconteceu desde a última vez que olhei?" |
| **Proveniência** | todo campo sabe de onde veio (pessoa, IA de pessoa, extensão) e quando | a IA distingue fato confirmado de sugestão (padrão do Datalake) |
| **Busca** | SQLite FTS5 no texto + filtros por tipo e campos; depois, busca semântica com `sqlite-vec` (open source, no mesmo arquivo) | responde "já fizemos uma contestação assim?" |
| **Backlinks** | toda nota mostra quem aponta para ela | uma tese mostra todos os casos em que foi usada |
| **Conhecimento reaproveitável** | ao encerrar um caso ou uma peça, a IA propõe extrair aprendizados (`conhecimento`), e a pessoa aprova | a cada caso o escritório fica mais inteligente, não só mais cheio |
| **Higiene** | rotina que sugere juntar duplicatas e aponta notas órfãs e campos nunca usados | a base continua confiável com o tempo |
| **Exportação** | vault Markdown com frontmatter (Obsidian) e JSON completo | o escritório nunca fica preso (R-61) |

## 4. Conexão entre advogados

O problema real do escritório pequeno não é falta de software. É **informação presa na
cabeça e na conversa de cada um**. O núcleo cria poucos mecanismos, bem definidos:

| Mecanismo | Como funciona | Regra |
|---|---|---|
| **Caixa de entrada por pessoa** | tudo o que chegou para mim: pedidos, menções, itens adicionados na minha agenda, prazos distribuídos, documentos de clientes | — |
| **Pedido entre colegas** | "pede para o Nailton revisar a minuta até quinta" vira um `pedido` com o quê, para quem, até quando e o vínculo ao caso. O outro aceita, devolve com resposta ou recusa com motivo | R-87 |
| **Passagem de bastão** | transferir um caso, prazo ou tarefa exige uma nota de passagem: situação, pendências, riscos e próximos passos. A IA rascunha a partir do caderno, e quem passa confirma | R-88 |
| **Menção** | `@pessoa` numa nota ou num comentário avisa a pessoa e cria um vínculo | — |
| **Cobertura** | com uma ausência registrada (férias, audiência fora), os prazos e as revisões do período mostram quem cobre, e a passagem é sugerida antes | R-89 |
| **Quem sabe sobre isto?** | perfil de experiência inferido do caderno: áreas, tipos de peça, tribunais e teses que a pessoa escreveu | ajuda a pedir à pessoa certa |
| **Feed do escritório** | o que aconteceu hoje, filtrável por caso, pessoa e tipo; o sócio enxerga o trabalho real | — |
| **Parceiro convidado** (fase 2) | correspondente ou advogado de outro escritório com acesso a um único caso, usando a própria IA | R-40 vale igual |

A IA de cada pessoa é quem mais usa isso: "o que me pediram?", "passa o caso da Maria para o
Nailton, que eu entro de férias", "quem aqui já fez revisional de FIES?".

## 5. Pessoas, papéis e as IAs

| Papel | Vê | Pode |
|---|---|---|
| **Sócio/dono** | tudo | tudo; aprova extensões; configura papéis |
| **Advogado** | os casos em que está; todos os não sigilosos, se um sócio abrir (R-40, R-190) | trabalhar nos seus casos, conferir prazos de outros, pedir e passar |
| **Controladoria** | publicações, prazos e agendas de todos | triar, distribuir e conferir prazos; adicionar à agenda de qualquer um (R-31) |
| **Secretaria** | clientes, leads, agendas | cadastrar e adicionar compromissos |
| **Estagiário** | casos em que foi incluído | tarefas e notas; não confere nem fecha prazo |
| **Agente do escritório** | definido pelo sócio | notas, sugestões, relatórios e higiene; não confere nem fecha prazo |

- Um token por pessoa. A IA usa o token da pessoa e **vê o que a pessoa vê** (R-41).
- Toda ação registra quem e por onde ("Dra. Ana, via IA").
- O núcleo não tem IA dentro. Quem pensa é a IA das pessoas; quem garante as regras é o servidor.

## 6. Regras que moram no núcleo

As regras completas estão em [`regras.md`](regras.md). O núcleo garante, com ou sem extensões:

- Prazo: data fatal e interna, dupla conferência, responsável obrigatório e fechamento com evidência (R-01 a R-07).
- Publicação: destino obrigatório; sem tratamento no fim do dia, vira alerta (R-10 a R-12).
- Processo ativo: com quem está e próxima revisão (R-85, R-86).
- Agenda: tem dono, e a controladoria adiciona direto (R-30 a R-32).
- Carga: sobrecarga gera alerta, sem bloqueio (R-80).
- Conexão: pedido com resposta, passagem com nota e cobertura em ausência (R-87 a R-89).
- Estados protegidos só mudam pelas ferramentas específicas, nunca pelo `atualizar` genérico (R-92).
- Tudo gera `evento`; nada se apaga, só se arquiva, salvo a anonimização exigida pela LGPD (R-93).
- Cada pessoa tem uma view fixa pessoal ("Meu painel"), para o navegador, o celular ou o WhatsApp, como rede de segurança. Sem e-mail diário (R-94).
- O sigilo vale também para o que é derivado: contexto, "quem sabe", busca e relatórios (R-95).

## 7. Ferramentas MCP do núcleo

| Grupo | Ferramentas |
|---|---|
| Começo | `onde_estamos` (quem sou, minha caixa, o que mudou) |
| Conhecimento | `buscar`, `ler`, `contexto_do_caso`, `registrar`, `atualizar` (também liga duas notas) |
| Conexão | `novidades` (com o histórico), `passar`, `equipe` (a caixa vem no `onde_estamos`; pedido e ausência entram por `registrar`) |
| Trabalho | `pegar_trabalho`, `entregar`, `conferir`, `encerrar`, `agenda`, `mover_compromisso`, `triar`, `contar_prazo`, `montar_escritorio`, e as famílias de `importar`, `diario`, `roteiros` e `arrumar` (D-105, D-126) |
| Visão e aviso | `painel`, `link_da_tela`, `link_para_cliente`, `avisos` |
| Extensão | `protocolar` (só com um executor ligado) |
| Evolução | `propor_extensao`, `ensaiar`, `ativar_para_mim`, `promover`, `reverter` ([extensibilidade](extensibilidade.md)) |

As extensões de serviço trazem as próprias ferramentas quando são instaladas (ex.: `protocolar`
pelo executor de tribunal, `portal` pelo canal com o cliente). Sem a extensão, as ferramentas
não aparecem, e a IA não oferece o que o escritório não tem.

## 8. Telas de fallback (enxutas)

**Hoje / Meu painel** (prazos, revisões, caixa de entrada, alertas; link fixo pessoal, R-94) · **Agenda** · **Casos** (lista ou
quadro; com quem está, próxima revisão) · **Conhecimento** (busca e backlinks) ·
**Escritório** (sócio: carga, pedidos parados, o que está sem dono).

Stack: Jinja2 + HTMX + Pico.css, sem framework JavaScript e sem etapa de build. Para o que é
mais fácil de ver do que de conversar, a IA gera views editáveis com link assinado.

## 9. Stack

| Uso | Escolha |
|---|---|
| App | Python 3.13, FastAPI, FastMCP em `/mcp`, Pydantic v2, `uv` |
| Banco | SQLite (WAL, FTS5, JSON1), um arquivo por escritório; `sqlite-vec` depois |
| Validação | JSON Schema por tipo (`jsonschema`) |
| Agendador | APScheduler no processo |
| Backup | Litestream para S3/R2 |
| Deploy | 1 contêiner + volume na VPS (1–2 vCPU, 2 GB); Caddy ou Cloudflare Tunnel. O contêiner `sandbox` só entra com as extensões de rotina |

## 10. Escopo e plano

### Núcleo (MVP), ~8 semanas

| Semana | Entrega | Pronto quando |
|---|---|---|
| 1 | Notas, tipos (JSON Schema), vínculos, eventos, pessoas e papéis, tokens; MCP `buscar/ler/registrar/atualizar`; estados protegidos (R-92) | a IA cadastra cliente, caso e processo, a IA do sócio enxerga e o `atualizar` recusa mudar estado protegido |
| 2 | `contexto` (com teto de tamanho), linha do tempo, proveniência, busca FTS5, backlinks, tipo `conhecimento`, sigilo nos derivados (R-95) | "me contextualiza no caso X" responde certo em uma chamada, com menos de ~2 mil palavras |
| 3 | Conexão: caixa de entrada, pedidos, menções, passagem de bastão com nota, ausência e cobertura | um advogado passa um caso para outro, e o outro começa a trabalhar só com o contexto da passagem |
| 4 | Prazos (ciclo, dupla conferência, memória de cálculo), agenda com dono, `.ics`, revisões, "com quem está", alerta de sobrecarga | a controladoria distribui, a advogada vê no celular, e nenhum processo ativo fica sem revisão |
| 5 | Publicações: primeira porta (`fonte_publicacoes/v1`), lançamento manual e triagem; view fixa "Meu painel" com link revogável e atalho no celular (R-94); telas Hoje, Agenda, Casos, Conhecimento e Escritório | o escritório trabalha um dia inteiro só com o núcleo |
| 6 | Campos e tipos pela IA, relatórios só de leitura, kanban sobre os estados existentes | um advogado cria um campo e um relatório pela IA, sem desenvolvedor |
| 7 | Workflows declarativos, ensaio, teste pessoal, promoção e reversão | um workflow vai de rascunho a ativo no escritório, com o ensaio mostrando o impacto |
| 8 | Demais portas e manifesto (R-91), importação de carteira, Litestream, exportação, anonimização (R-93) | uma extensão de exemplo se pluga e se despluga sem mexer no núcleo; começa o piloto |

A versão anterior concentrava workflows, kanban, relatórios, ensaio e teste pessoal numa só
semana. Era o ponto mais arriscado do plano, por isso virou duas semanas.

### Extensões (depois do núcleo, na ordem do valor percebido no piloto)

| Extensão | Porta | Observação |
|---|---|---|
| Datalake | fonte de processos e publicações | já existe; adaptar ao contrato |
| Alfred | executor de tribunal | já existe; habilita `cumprir_prazo` com protocolo |
| Monitor de diários oficiais | fonte de publicações | rotina própria no sandbox (Aho-Corasick + regex) |
| Portal do cliente | canal com o cliente | situação liberada, documentos, formulários, agendamento (R-81, R-82) |
| Pacote de valores do processo | — (relatórios e sugestões sobre o tipo `valor`) | a receber e a pagar por caso, advogado e escritório; sugestões a partir de publicações (R-83) |
| Captura ou API própria | fonte de processos e publicações | para quando o escritório quiser ter a própria fonte de dados |

## 11. Métricas do piloto

| Métrica | Meta |
|---|---|
| Ações feitas via IA vs. via tela | ≥ 70% via IA |
| Passagens de bastão com nota completa | 100% |
| Pedidos entre colegas respondidos no prazo | ≥ 90% |
| Perguntas "como está o caso X?" resolvidas por `contexto`, sem chamar o colega | registrar caso a caso |
| Notas de `conhecimento` criadas por mês e reusadas (backlinks) | crescendo mês a mês |
| Processos ativos com revisão agendada | 100% |
| Prazos perdidos | 0 |

## 12. Resistências e riscos

| Ponto | Mitigação |
|---|---|
| "Não quero que vejam meu trabalho" | visibilidade por nota e casos sigilosos; prazos e publicações sempre visíveis à controladoria e ao sócio (regra do escritório) |
| Passagem de bastão vista como burocracia | a IA rascunha a nota a partir do caderno, e a pessoa só confere |
| Base de conhecimento que ninguém alimenta | a IA propõe a extração ao fechar a peça ou o caso, sem trabalho extra |
| A IA grava errado | versão por nota, proveniência, histórico, desfazer pelo `evento` e confirmação humana nos estados críticos |
| Respostas grandes demais | `contexto` e `buscar` devolvem resumos, com detalhe sob demanda |
| Acoplamento com o Alfred e o Datalake | portas versionadas e teste de contrato; o núcleo nunca importa código das extensões |

## 13. Monetização

- **Núcleo aberto** (motor de conhecimento + conexão + MCP), que atrai como o Rito.
- **Instalação gerenciada** por escritório (VPS, backup, atualizações), com preço fixo mensal.
- **Extensões pagas:** Alfred (por entrega), Datalake (por processo monitorado), monitor de
  diários e portal do cliente.
- **Pacotes de trabalho padronizado** (workflows, tipos e relatórios por área) e **implantação
  com método** (Lean jurídico, gestão do conhecimento). É aqui que entra a sua experiência.

## 14. Respostas do especialista (21/12/2026)

| Tema | Decisão | Regras |
|---|---|---|
| Ciclo do prazo | data interna, revisão da minuta, dupla conferência, fechamento com protocolo | R-01 a R-05 |
| Publicação tratada | quatro destinos, com motivo | R-10 a R-12 |
| Desdobramentos | um caso, vários processos (pai e filho) | R-20, R-21 |
| Controladoria | adiciona direto na agenda, sem aceite e sem aviso | R-31 |
| Leads | site, indicação, redes sociais | R-50, R-51 |
| Visibilidade | cada um vê os casos em que está; o sócio abre por pessoa | R-40, R-41, R-190 |
| Falhas mais caras | publicação não lida, prazo contado errado, responsável indefinido | R-11, R-07, R-06 |
| Integrações do dia 1 | Google, Microsoft, importação de outros softwares | R-60, R-61 |
| Nivelamento de carga | só indicador; alerta quem empilha prazos irreais | R-80 |
| Alfred e Datalake | são extensões; o sistema pode ter APIs e capturas próprias | R-90, R-91 |
| Foco | motor de conhecimento e conexão entre advogados | R-87 a R-89 |
| Quem divide a instância | um escritório com sócios (não um coletivo de autônomos) | R-40 mantida |
| Rede de segurança | view fixa pessoal, sem e-mail diário | R-94 |
| Piloto | escritório definido, com 3 a 10 pessoas; os papéis e as regras dele entram nos dados de teste desde a semana 1 | — |
