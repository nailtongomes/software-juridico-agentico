# Proposta inicial de MVP — "Pauta" (codinome provisório)

> Software jurídico para escritórios de até 20 advogados, operado principalmente pela IA de
> cada advogado. A tela existe para **ver**; quem **faz** é a conversa.

Data: 21/12/2026 · Status: rascunho para discussão

---

## 1. A tese em uma frase

O advogado não abre sistema: ele fala com a IA dele ("anota que tenho que contestar o
processo da Maria até sexta", "o que vence esta semana?", "manda para o cliente como está o
processo dele"). O Pauta é a **fonte da verdade do trabalho do escritório** (tarefas, prazos,
agenda, casos, clientes) e gera **visões prontas** (agenda, painel do dia, página do
cliente) a partir de pedidos em linguagem natural.

## 2. Onde ele entra no que você já tem

Os três serviços se completam sem duplicar dados:

```text
              advogado ── IA própria (Claude, ChatGPT…) ──┐
                                                          │ MCP (token pessoal)
                                                          ▼
┌───────────────────────────────────────────────────────────────────────┐
│ PAUTA (novo) — o trabalho do escritório                               │
│ tarefas · prazos · agenda · casos · clientes · equipe · visões       │
└──────┬──────────────────────────────────────┬─────────────────────────┘
       │ lê ficha, eventos, sinais            │ pede entrega / coleta
       ▼                                      ▼
┌──────────────────────────────┐   ┌──────────────────────────────────┐
│ mcp-datalake-processos       │   │ mcp-servicos-judiciais (Alfred)  │
│ o QUE o processo é           │   │ o que se FAZ no tribunal         │
│ ficha, marcos, publicações,  │   │ protocolo, coleta, credenciais,  │
│ indicadores (sinais)         │   │ comprovantes                     │
└──────────────────────────────┘   └──────────────────────────────────┘
```

| Responsabilidade | Dono | O Pauta guarda |
|---|---|---|
| Dados do processo (partes, movimentos, publicações, indicadores) | Datalake | só o **CNJ** e a etiqueta do caso |
| Protocolo e coleta nos tribunais | Alfred | só o **id do pedido** e o status resumido |
| Quem faz o quê, até quando, para qual cliente | **Pauta** | tudo |

Regra de ouro: **o Pauta nunca raspa tribunal nem guarda credencial.** Isso mantém o
escopo pequeno e reaproveita o que já está maduro.

### O que pegar de cada referência

| Origem | Ideia aproveitada | O que **não** trazer |
|---|---|---|
| Rito | "Radar" (o dia do escritório numa tela), prazos com calendário forense, cargos com permissão por módulo, instalação no servidor do escritório | WhatsApp, financeiro, editor de peças, site do escritório (ficam para depois ou para integrações) |
| Datalake | etiquetas como forma de montar carteiras, ficha em Markdown para IA, `o_que_mudou`, visão de cliente por etiqueta, `/llms.txt` | esteira de scripts (continua lá) |
| Alfred | confirmação antes de efeito irreversível, `status_text`/`next_step` em português, link seguro para dados sensíveis, `onde_estamos` como primeira chamada | worker e credenciais (continuam lá) |
| Gestão de tarefas no estilo Neotriad | simplicidade radical no modelo de tarefa (ver §4) | não consegui abrir neotriad.com daqui; o modelo abaixo é uma proposta minha, para validar contra o que você gosta nele |

## 3. Para quem e quais jobs

**Persona principal:** advogado(a) de escritório pequeno/médio, pouca destreza com TI,
boa comunicação escrita/falada, já paga ou pagaria uma IA.

| # | Job (em linguagem do advogado) | Ferramenta MCP |
|---|---|---|
| 1 | "O que tenho hoje / nesta semana?" | `meu_dia`, `minha_semana` |
| 2 | "Anota: contestar no processo X até dia 10, é da Dra. Ana" | `anotar_tarefa` |
| 3 | "Chegou intimação no processo X, cria o prazo" | `registrar_prazo` (com sugestão de data, **confirmação humana**) |
| 4 | "Marca audiência dia 15 às 14h no processo X" | `marcar_compromisso` |
| 5 | "O que mudou nos processos da cliente Maria?" | `novidades_do_caso` (lê o Datalake) |
| 6 | "Gera a agenda da equipe desta semana em PDF/link" | `gerar_visao` |
| 7 | "Manda para o cliente um resumo de como está o processo" | `pagina_do_cliente` (link só-leitura com validade) |
| 8 | "Protocola esta petição no processo X" | `pedir_protocolo` (repassa para o Alfred) |
| 9 | "Passa essa tarefa para o João" / "o que a equipe tem atrasado?" | `delegar`, `painel_equipe` (sócio) |

São ~15 ferramentas no total. **Limite deliberado:** quanto mais ferramentas, mais a IA
erra a escolha e mais tokens gasta por conversa.

## 4. Modelo de tarefa simplificado

Toda tarefa precisa só de **três coisas**: **o quê**, **quem**, **até quando**. O resto é opcional.

```text
Tarefa
  o_que           texto livre ("contestar", "ligar para cliente")
  quem            pessoa do escritório (padrão: quem pediu)
  ate_quando      data (opcional) + tipo: "fatal" (prazo processual) | "meta" (interno)
  situacao        a_fazer | fazendo | aguardando (alguém de fora) | feito
  caso            opcional → cliente + CNJs
  origem          conversa | sinal do datalake | pedido do alfred | painel
  criada_por      pessoa + "via IA de fulano" (auditoria)
```

- **Só quatro situações.** Nada de prioridade numérica, sprint ou story point.
- **Prazo fatal é especial:** só fica "confirmado" quando um humano confirma a data; até
  lá aparece em amarelo como "sugerido". A IA nunca é a última palavra sobre prazo.
- **Tarefa nasce de sinal:** publicação nova ou indicador do Datalake ("citação",
  "prazo decorrido") vira uma **sugestão** de tarefa na caixa do responsável do caso; a IA
  apresenta na próxima conversa ("Chegaram 3 intimações; quer que eu crie os prazos?").

## 5. Visões (o que se vê sem precisar de IA)

As visões são páginas HTML geradas pelo servidor a partir de modelos fixos, com link
assinado. A IA só escolhe o modelo e os filtros, o que deixa o resultado previsível, barato
(não gasta token gerando HTML) e seguro.

| Visão | Para quem | Conteúdo |
|---|---|---|
| **Meu dia** (Radar) | advogado | prazos fatais, compromissos, tarefas atrasadas, novidades dos meus casos |
| **Agenda da equipe** | sócio, secretaria | semana em grade, por pessoa; exporta `.ics` |
| **Carteira** | sócio | casos por responsável/cliente/etiqueta, com o que está parado |
| **Página do cliente** | cliente final | situação do processo em linguagem simples, próximos passos, próxima audiência. Só-leitura, expira e pode ser revogada |
| **Relatório semanal** | sócio, cliente PJ | o que foi feito e o que vem, por caso |

**Agenda = feed `.ics`** que cada advogado assina no Google/Outlook/celular. Não construa
um calendário: aproveite o que já está no bolso dele. É o maior ganho de adoção pelo menor
custo.

## 6. Arquitetura (MVP)

Mesma stack dos seus dois serviços, para reaproveitar código, CI e operação:

| Uso | Escolha |
|---|---|
| App | Python 3.13, FastAPI, Pydantic v2, FastMCP (Streamable HTTP em `/mcp`) |
| Banco | SQLite (WAL) no MVP → PostgreSQL quando precisar; SQLAlchemy 2 + Alembic |
| Visões | Jinja2 + HTML estático; `.ics` via `icalendar`; PDF depois (WeasyPrint) |
| Agendador | APScheduler no próprio processo (resumo diário, sincronização com o Datalake) |
| Integração | cliente HTTP para Datalake (`/v1/entidades`, `o_que_mudou`) e Alfred (`/v2/jobs`) |
| Deploy | 1 contêiner + volume; Caddy ou Cloudflare Tunnel; imagem no GHCR |

**Decisão central: uma instância por escritório (single-tenant).**
- Para ≤ 20 usuários, SQLite aguenta com folga e o backup é um arquivo.
- LGPD e sigilo ficam mais fáceis de explicar ("seu servidor, seus dados"), como no Rito.
- Você vende instalação gerenciada (VPS de R$ 30–60/mês por escritório) sem precisar de
  isolamento por RLS desde o primeiro dia.
- Multi-tenant (SaaS) vira uma decisão de fase 2, com Postgres e RLS, quando houver mais de
  ~30 escritórios e o custo de operar instâncias passar a pesar.

**Sem Redis, Celery ou fila externa no MVP**, mesma premissa do Alfred. Eventos ficam numa
tabela `eventos` (outbox), que alimenta `novidades` e webhooks.

### Modelo de dados mínimo

```text
pessoa(id, nome, oab, papel[socio|advogado|assistente], token_hash, ativo)
cliente(id, nome, cpf_cnpj, contato)
caso(id, cliente_id, titulo, responsavel_id, etiqueta_datalake, situacao)
caso_processo(caso_id, cnj)
tarefa(id, o_que, quem_id, ate_quando, tipo_data, situacao, caso_id, origem, confirmada_por, ...)
compromisso(id, quando, duracao, tipo[audiencia|reuniao|pericia|outro], caso_id, pessoas[])
sugestao(id, origem_ref, texto, caso_id, para_id, situacao[pendente|aceita|descartada])
visao(id, modelo, filtros_json, token, expira_em, criada_por)
evento(id, quem, via[ia|painel|sistema], acao, alvo, antes, depois, quando)  -- auditoria
```

### Identidade e permissões

- Cada advogado tem o **próprio token**; a IA dele conecta com ele (depois, OAuth do
  Claude/ChatGPT, como no Alfred). Tudo é auditado como "Dra. Ana, via IA".
- Três papéis: **sócio** (vê tudo), **advogado** (vê os casos dele e os da equipe que
  compartilharem), **assistente** (cria e atualiza, não confirma prazo fatal).
- Cliente final não tem login: recebe link de visão.

## 7. Escopo do MVP

| Entra | Fica para depois |
|---|---|
| Tarefas, prazos (com confirmação), compromissos | Contagem automática de prazo com calendário forense (no MVP, a IA sugere e o humano confirma) |
| Casos e clientes mínimos, vínculo com CNJ | Financeiro, honorários, contratos |
| ~15 ferramentas MCP + `/llms.txt` + `onde_estamos` | WhatsApp (usar Rito ou um gateway via webhook) |
| Integração de leitura com o Datalake (novidades → sugestões) | Editor de peças / modelos |
| Repasse de protocolo ao Alfred | Multi-tenant |
| Visões: Meu dia, Agenda equipe, Página do cliente + feed `.ics` | App mobile (o `.ics` e a IA no celular resolvem) |
| Painel web **só-leitura** e auditoria | Edição completa pelo painel |
| Resumo diário por e-mail às 7h (opcional) | Notificações push |

## 8. Plano de entrega (~7 semanas, 1 dev + IA)

| Semana | Entrega | Critério de pronto |
|---|---|---|
| 0 | Contrato das ferramentas MCP (nomes, entradas, respostas em português) e modelo de dados | 10 conversas roteirizadas passam "no papel" |
| 1–2 | Tarefas, prazos, compromissos, pessoas, tokens, auditoria, MCP | um advogado registra e consulta o dia só pela IA |
| 3 | Visões Meu dia + Agenda equipe + `.ics` | agenda aparece no Google Calendar do advogado |
| 4–5 | Integração com o Datalake (casos ↔ etiquetas, novidades → sugestões) | intimação nova vira sugestão de prazo em < 1 h |
| 6 | Página do cliente + repasse ao Alfred | cliente abre link e entende sem ligar para o escritório |
| 7 | Piloto em 1 escritório (5–10 advogados), Docker, backup | 2 semanas de uso real |

## 9. Métricas de sucesso do piloto

| Métrica | Meta do piloto |
|---|---|
| Advogados ativos semanais / total | ≥ 70% |
| Tarefas criadas via IA (vs. painel/sistema) | ≥ 60% |
| Prazos fatais confirmados por humano antes de D-2 | 100% |
| Prazos perdidos | 0 (inegociável) |
| Tempo entre publicação e prazo registrado | < 4 h úteis (hoje, medir antes) |
| Ligações de cliente perguntando "como está meu processo" | −50% após página do cliente |
| Conversas que terminam em erro/abandono da IA | < 10% (avaliado pelos logs do MCP) |

Meça a linha de base **antes** do piloto: sem ela, não há como provar ganho na venda.

## 10. Resistências esperadas e como mitigar

| Resistência | Mitigação |
|---|---|
| "Não confio em IA com prazo" | prazo fatal só vale com confirmação humana; visão "Meu dia" sempre disponível sem IA; resumo diário por e-mail como rede de segurança |
| "Não sei usar MCP/conectar a IA" | onboarding de um passo: link que adiciona o conector + um texto pronto de instruções para colar no projeto da IA; sessão de 30 min por advogado |
| "Já uso planilha/agenda do Google" | o `.ics` mantém a agenda dele; importação de planilha de prazos na semana 0 |
| Sócio quer controle | painel de equipe e auditoria ("quem fez, via qual IA") |
| Custo da IA individual | listar o custo real (US$ 20–25/mês por advogado) e o tempo economizado; o Pauta funciona com qualquer cliente MCP, inclusive modelos locais |

## 11. Riscos técnicos e gargalos

- **Excesso de ferramentas e respostas longas** é o gargalo nº 1 de custo e acerto:
  respostas paginadas, com resumo primeiro e detalhe sob demanda (padrão `ficha?formato=md`
  do Datalake).
- **Polling do Datalake:** prefira webhook/evento do Datalake → Pauta; no MVP, o polling a
  cada 15 min por etiqueta é suficiente para 20 advogados.
- **SQLite com escrita concorrente:** WAL + transações curtas aguentam 20 usuários; migre
  para Postgres se aparecer `database is locked`.
- **Responsabilidade por prazo:** termos de uso deixam claro que a contagem é do advogado;
  o sistema registra quem confirmou.
- **Drift entre os três serviços:** versionar os contratos (OpenAPI) e manter um teste de
  contrato no CI de cada lado.

## 12. Premissas a questionar antes de codar

1. **Cada advogado terá IA própria paga?** Se metade não tiver, o painel precisa ser
   editável mais cedo, ou o escritório precisa de uma IA compartilhada.
2. **Quem registra prazo hoje?** Se é a secretaria/controladoria, a persona principal da
   semana 1 é ela, não o advogado.
3. **Agenda: construir ou sincronizar?** Minha recomendação é sincronizar (`.ics` agora,
   Google Calendar bidirecional depois).
4. **Cliente quer link ou WhatsApp?** Teste com o link; se ninguém abrir, o canal certo é o
   WhatsApp (integrar com o Rito ou com um gateway).
5. **Uma instância por escritório é aceitável para o seu modelo de venda?** Se o plano é
   escalar para centenas de escritórios rápido, antecipe o multi-tenant.

## 13. Validação rápida (antes das 7 semanas)

- **Semana 0, "Mágico de Oz":** dê a 3 advogados de um escritório um projeto no Claude
  com instruções e um Google Sheets como "banco" (via conector). Peça que usem por 5 dias
  para tarefas e prazos. Se não usarem nem assim, o problema não é o software.
- **Protótipo das visões:** gere a "Página do cliente" com dados de 5 casos reais
  (anonimizados) e mostre a 5 clientes. Pergunte: "isso evita uma ligação?"

## 14. Monetização

| Oferta | Modelo |
|---|---|
| Pauta (núcleo) | open-core: núcleo aberto (atrai como o Rito); instalação gerenciada por escritório (ex.: R$ 300–800/mês até 20 usuários) |
| Pacote Datalake | por processo monitorado/mês |
| Pacote Alfred | por entrega/coleta, como já desenhado |
| Implantação | setup + treinamento + "prompt pack" do escritório (serviço de consultoria, seu ponto forte) |
| Parceria | comissão para quem indica (o Alfred já tem `referrals`) |

O diferencial vendável é **o pacote dos três**: "seu escritório fala com a IA e ela cuida
de prazo, agenda, tribunal e cliente". Nenhum concorrente pequeno entrega isso integrado.

## 15. Próximos passos sugeridos

1. Validar as premissas da §12 (30 min de conversa com 1 escritório piloto).
2. Fechar o contrato das ~15 ferramentas MCP (doc `docs/ferramentas.md`).
3. Esqueleto do repositório: `uv`, FastAPI, FastMCP, Alembic, Dockerfile, CI, copiando os
   padrões do Alfred e do Datalake.
4. Sprint 1: tarefas + prazos + `meu_dia`.
