# Proposta de MVP — "Pauta" (codinome provisório) · v2

> Um **caderno compartilhado do escritório**, pequeno, que roda numa VPS e que a IA de cada
> advogado consegue ler, escrever e administrar, dentro das permissões da pessoa.
> O advogado trabalha com a IA favorita dele; o Pauta é onde o trabalho do escritório se consolida.

Data: 21/12/2026 · Status: rascunho v2, após conversa sobre premissas

---

## 1. O paradigma

| Sistema jurídico tradicional | Pauta |
|---|---|
| O advogado vai até a tela | A IA do advogado vai até o sistema (MCP) |
| Quer ser o lugar de tudo (peças, financeiro, WhatsApp…) | Consolida o que importa e **se conecta** às ferramentas que o advogado já usa |
| Cada advogado é uma ilha com sua planilha e sua agenda | Ilhas conectadas: cada um dono do seu trabalho, todos visíveis para quem precisa |
| Tela é o produto | **MCP é o produto**; telas são fallback e "views editáveis" sob demanda |
| Dados presos em formulários | Base de conhecimento: registros tipados + notas livres + vínculos, como um Obsidian com SQLite |

**O fluxo que justifica o sistema:**

```text
Advogado + IA (mesma conversa)
  1. "Me mostra o prazo do processo X"            → Pauta: prazo, publicação de origem, caso
  2. redige a petição com a IA
  3. "Protocola e fecha o prazo"                  → Pauta pede o protocolo ao Alfred
  4. Alfred protocola no tribunal                 → avisa o Pauta
  5. Pauta fecha o prazo com o comprovante        → sócio e controladoria veem "cumprido"
```

Sem trocar de tela, sem copiar e colar, sem avisar ninguém por WhatsApp.

## 2. Premissas (confirmadas)

- Todo advogado tem uma IA (paga por ele ou pelo escritório). **MCP primeiro**; telas como fallback.
- Escritórios de **até 10 usuários**, com permissões diferentes. Uma VPS pequena.
- **Cada advogado é dono da sua agenda.** Controladoria e secretaria podem **adicionar** itens a ela.
- O advogado já tem muitas ferramentas externas (Drive, e-mail, calendário, WhatsApp,
  editores de peças). O Pauta **referencia e integra**, não substitui.
- **A IA herda as permissões da pessoa.** A IA do sócio vê o que o sócio vê; a do estagiário, o que o estagiário vê.
- O sistema é pequeno de propósito. O valor está no modelo de dados e nas conexões, não no tamanho.

## 3. O que o Pauta consolida

O sócio, ou a IA dele, precisa responder em uma pergunta:

| Pergunta do sócio | Entidade |
|---|---|
| Quem são os leads e em que pé está cada um? | `lead` |
| Quem são os clientes? | `cliente` |
| Quais processos e desdobramentos existem (recurso, cumprimento, incidente, administrativo)? | `caso`, `processo`, vínculo pai/filho |
| Quais publicações foram encontradas, quais foram tratadas e por quem? | `publicacao` |
| Quais prazos foram cadastrados, para qual advogado, por quem e quais foram cumpridos? | `prazo` |
| Quem é o controlador de cada carteira? | papel + `caso.controlador` |
| Que compromissos cada um tem? | `compromisso` (agenda do dono) |
| O que cada um fez esta semana? | `evento` (trilha de auditoria) |

## 4. Modelo de conhecimento: "Obsidian com SQLite"

Tudo é uma **nota**. Algumas notas têm **tipo** e campos estruturados; todas têm texto livre e vínculos.

```text
nota
  id, tipo, titulo, corpo_md            -- texto livre em Markdown
  campos_json                           -- campos do tipo, validados por JSON Schema
  dono_id, visibilidade                 -- privado | caso | escritorio
  criada_por, via (ia|tela|integracao), versao
vinculo(origem_id, destino_id, rotulo)  -- [[links]]: cliente↔caso, caso↔processo, prazo↔publicacao…
evento(quem, via, acao, nota_id, antes, depois, quando)   -- histórico e auditoria
anexo_ref(nota_id, url, origem)         -- aponta para o Drive/Dropbox/Alfred; não guarda o arquivo
```

Tipos iniciais (cada um é um JSON Schema versionado, como os tipos do Datalake):

| Tipo | Campos essenciais |
|---|---|
| `lead` | contato, origem, interesse, etapa (novo → conversa → proposta → virou cliente / perdido) |
| `cliente` | nome, CPF/CNPJ, contatos, responsável |
| `caso` | cliente, responsável, controlador, área, situação |
| `processo` | CNJ ou número administrativo, órgão, caso, **processo pai** (desdobramentos) |
| `publicacao` | processo, data, teor/resumo, fonte (Datalake), situação: nova → triada → virou prazo / sem providência, triada por |
| `prazo` | processo, publicação de origem, responsável, data fatal, data interna, situação (sugerido → confirmado → cumprido / perdido / dispensado), **evidência de cumprimento** |
| `compromisso` | dono, quando, tipo (audiência, reunião, perícia), processo, **adicionado por** |
| `tarefa` | o quê, quem, até quando, situação (a fazer, fazendo, aguardando, feito) |
| `nota` | livre (ata de reunião, estratégia do caso, memória do cliente) |

Por que esse desenho:
- **Escala sem migração de banco:** um tipo novo (ex.: `contrato_honorarios`) é um JSON Schema novo, sem tabela nova.
- **A IA entende Markdown + vínculos** muito melhor que tabelas normalizadas.
- **Busca:** SQLite FTS5 no texto; filtros por `json_extract` nos campos.
- **Saída para o Obsidian:** exportar o caderno (ou só a parte que a pessoa vê) como vault Markdown com frontmatter. Quem gosta de Obsidian usa; quem não gosta nem percebe.

### Regras de negócio que ficam no servidor, não na IA

- Prazo só passa a **confirmado** por pessoa com permissão (advogado responsável ou controladoria).
- Prazo só **fecha** com evidência: comprovante do Alfred, link de protocolo ou justificativa escrita.
- Publicação só sai de "nova" com destino: virou prazo, virou tarefa ou "sem providência" com motivo.
- Item que outra pessoa adiciona na agenda do advogado fica marcado como "adicionado por" e aparece nas novidades dele.
- Tudo gera `evento`; nada se apaga, só se arquiva.

## 5. Pessoas, papéis e a IA de cada um

| Papel | Vê | Pode |
|---|---|---|
| **Sócio/dono** | tudo | tudo; configura papéis e integrações |
| **Advogado** | seus casos + os compartilhados + agenda própria | criar e editar nos seus casos; confirmar e fechar os próprios prazos |
| **Controladoria** | publicações, prazos e agendas de todos | triar publicações, cadastrar e confirmar prazos para qualquer advogado, adicionar compromissos |
| **Secretaria** | clientes, leads, agendas | cadastrar leads e clientes, adicionar compromissos |
| **Estagiário/assistente** | casos em que foi incluído | criar tarefas e notas; não confirma nem fecha prazo |

- **Um token por pessoa**, e a IA usa o token da pessoa (depois, OAuth do Claude e do ChatGPT, como no Alfred).
- Escopo opcional mais restrito para a IA (ex.: "só leitura" para um agente de relatório automático).
- Toda ação registra **quem** e **por onde** ("Dra. Ana, via IA", "Carlos, via tela", "Datalake, integração").

## 6. Views editáveis (o fallback que vira recurso)

Quando conversar fica pior que olhar, a IA gera uma **view**: uma página curta, com link
assinado e validade, que a pessoa abre, edita e salva. O que ela salva volta para o caderno
com o nome dela na auditoria.

| View | Uso típico |
|---|---|
| **Triagem de publicações** | a controladoria vê as 23 publicações do dia, marca o destino de cada uma e já distribui prazos |
| **Meu dia / minha semana** | prazos, compromissos e tarefas do advogado |
| **Visão do escritório** | sócio: prazos por advogado, publicações não tratadas, leads por etapa, o que está parado |
| **Ficha do caso** | cliente, processos e desdobramentos, prazos, notas, linha do tempo |
| **Cadastro rápido** | a IA pré-preenche o lead ou o cliente a partir da conversa; a pessoa confere e salva |
| **Página do cliente** | só leitura, para o cliente final, com validade e revogável |

Implementação: modelos Jinja2 do próprio servidor + um formulário gerado a partir do JSON
Schema do tipo. A IA escolhe o modelo e os filtros; não gera HTML, o que mantém o
resultado previsível, barato e seguro.

## 7. Conexões

```text
                 IA do advogado (Claude, ChatGPT, outra)
                 ├── conectores dele (Drive, Gmail, Calendar…)
                 └── MCP Pauta (token dele)
                              │
            ┌─────────────────┼──────────────────┬─────────────────────┐
            ▼                 ▼                  ▼                     ▼
      Datalake           Alfred             Calendário            Webhooks / n8n
  publicações, ficha   protocolo, coleta   .ics por advogado     e-mail, WhatsApp,
  do processo          e comprovante       (bidirecional depois)  outros sistemas
```

| Conexão | Direção | MVP |
|---|---|---|
| **Datalake** | entra: publicações novas e ficha do processo, por etiqueta do escritório | sim |
| **Alfred** | sai: pedido de protocolo; entra: situação e comprovante, que fecham o prazo | sim |
| **Calendário** | sai: feed `.ics` da agenda de cada advogado e do escritório | sim (Google bidirecional depois) |
| **Webhooks de saída** | eventos (prazo confirmado, publicação nova, lead novo) para n8n/Make | sim |
| **API de entrada** | outros sistemas criam leads e publicações (formulário do site, e-mail) | sim |
| Arquivos | só referências (link do Drive, comprovante do Alfred) | sim |

## 8. Ferramentas MCP (o contrato inicial)

Poucas ferramentas, de verbos claros, com respostas em português e próximo passo sugerido
(padrão do Alfred).

| Ferramenta | O que faz |
|---|---|
| `onde_estamos` | quem sou, meu papel, novidades desde a última conversa, o que espera por mim |
| `buscar` | busca em todo o caderno que posso ver (texto + filtros por tipo e campos) |
| `ler` | uma nota com campos, vínculos e linha do tempo (Markdown) |
| `registrar` | cria uma nota de qualquer tipo (lead, cliente, caso, processo, tarefa, nota…) |
| `atualizar` | muda campos ou texto (com versão para evitar sobrescrever edição alheia) |
| `vincular` | liga duas notas (ex.: processo filho ao pai) |
| `agenda` | lista ou adiciona compromissos (na minha agenda ou na de outro, se meu papel permitir) |
| `prazos` | lista prazos por pessoa, situação e período |
| `confirmar_prazo` | sugerido → confirmado (regra de permissão no servidor) |
| `cumprir_prazo` | fecha com evidência; com `protocolar=true` e o PDF, pede ao Alfred e fecha quando o comprovante chegar |
| `publicacoes` | lista e tria publicações (destino + motivo) |
| `painel` | visão consolidada para o meu papel (escritório para o sócio, carteira para a controladoria) |
| `gerar_view` | cria uma view editável ou de leitura e devolve o link |
| `novidades` | o que mudou desde a última consulta deste app |

`registrar`, `atualizar` e `buscar` são genéricas por tipo, por isso a lista fica pequena
mesmo com muitos tipos. A IA aprende os tipos lendo `/llms.txt` e o recurso MCP `pauta://tipos`.

## 9. Arquitetura

| Uso | Escolha |
|---|---|
| App | Python 3.13, FastAPI, FastMCP em `/mcp` (mesmo padrão do Alfred e do Datalake) |
| Banco | **SQLite** (WAL, FTS5, JSON1); um arquivo por escritório |
| Backup | **Litestream** (open source) replicando o SQLite para S3/R2 continuamente |
| Validação | JSON Schema por tipo (`jsonschema`) |
| Views | Jinja2 + formulário gerado do schema; HTMX para salvar sem framework JS |
| Agenda | `icalendar` para os feeds `.ics` |
| Tarefas periódicas | APScheduler no processo (sincronizar o Datalake, avisos de prazo) |
| Deploy | 1 contêiner + volume na VPS (1 vCPU, 1–2 GB); Caddy ou Cloudflare Tunnel |

Uma instância por escritório. Para 10 usuários, SQLite sobra; o backup é um arquivo e a
restauração cabe num comando. Nada de Redis, fila ou Postgres no MVP.

## 10. Escopo do MVP

| Entra | Depois |
|---|---|
| Caderno: notas tipadas, vínculos, busca, histórico | Tipos de financeiro e contratos |
| Pessoas, papéis, token por pessoa, auditoria | OAuth dos apps de IA |
| Prazos com ciclo completo e evidência | Contagem automática com calendário forense |
| Agenda por dono + "adicionado por" + `.ics` | Google Calendar bidirecional |
| Publicações do Datalake + triagem | Captura de publicações de outras fontes |
| `cumprir_prazo` com protocolo via Alfred | Coleta de documentos via Alfred |
| Views: triagem, meu dia, escritório, ficha do caso, cadastro rápido | Página do cliente com marca do escritório |
| Webhooks de saída + API de entrada | Conectores prontos (WhatsApp, e-mail) |
| Exportação para vault Obsidian | Sincronização bidirecional com o Obsidian |

## 11. Plano (~6 semanas)

| Semana | Entrega | Pronto quando |
|---|---|---|
| 1 | Caderno (nota, tipos, vínculos, evento), pessoas e papéis, MCP `buscar/ler/registrar/atualizar` | a IA cadastra um cliente com caso e processo e o sócio vê pela IA dele |
| 2 | Prazos e agenda com as regras do servidor, `.ics` | a controladoria cadastra o prazo na agenda da advogada e ela vê no celular |
| 3 | Datalake → publicações + view de triagem | as publicações do dia são triadas em uma tela, com a auditoria |
| 4 | `cumprir_prazo` + Alfred | na mesma conversa: petição → protocolo → prazo fechado com comprovante |
| 5 | Painel do sócio, views editáveis, webhooks, exportação Obsidian | o sócio responde "o que está pendente no escritório?" em uma pergunta |
| 6 | Piloto num escritório (3–10 pessoas), Litestream, onboarding | 2 semanas de uso real |

## 12. Métricas do piloto

| Métrica | Meta |
|---|---|
| Ações feitas via IA vs. via tela | ≥ 70% via IA |
| Publicações tratadas no mesmo dia útil | ≥ 95% |
| Prazos fechados com evidência | 100% |
| Prazos perdidos | 0 |
| Tempo entre "petição pronta" e "prazo fechado" | < 10 min |
| Perguntas do sócio respondidas sem chamar ninguém | registrar caso a caso nas 2 semanas |

## 13. Resistências e riscos

| Ponto | Mitigação |
|---|---|
| Controladoria acostumada à planilha | a view de triagem precisa ser mais rápida que a planilha; importar a planilha atual no dia 1 |
| "Minha agenda é minha" | dono explícito, "adicionado por" visível, e o advogado pode recusar o item |
| Advogado esconde o que faz | visibilidade por caso é configurável, mas prazos e publicações são sempre visíveis ao sócio e à controladoria (regra do escritório, não da IA) |
| A IA grava errado | versão por nota, histórico completo, desfazer pelo `evento` e confirmação humana nos estados críticos |
| Respostas grandes demais | `buscar` devolve resumos paginados; `ler` sob demanda |
| Edição simultânea | versão otimista: a segunda gravação recebe "mudou desde que você leu" |

## 14. Monetização

- **Núcleo aberto** (caderno + MCP), que atrai como o Rito.
- **Instalação gerenciada por escritório** (VPS + backup + atualizações), preço fixo mensal.
- **Pacote integrado:** Pauta + Datalake (publicações e processos) + Alfred (protocolo por entrega).
- **Implantação e método:** importar a carteira, configurar papéis, treinar o escritório a trabalhar com IA. É aqui que entra a sua experiência.

## 15. Transformar a sua experiência em produto

Proposta: registrar o conhecimento como regras de negócio numeradas (`docs/regras.md`,
D-01, D-02…), como já é feito no Datalake e no Alfred. Cada regra vira uma validação no
servidor ou um teste, e não um texto que a IA pode esquecer.

Perguntas para começar (seção 16).

## 16. Perguntas para o especialista

1. **Ciclo do prazo:** quais situações um prazo atravessa na prática? Existe prazo interno
   (D-2, D-5) além do fatal? Quem define cada um?
2. **Publicação "tratada":** qual o critério de que uma publicação foi tratada? Quais destinos
   existem além de "virou prazo" e "sem providência"?
3. **Desdobramentos:** como classificar processo pai/filho (recurso, cumprimento, incidente,
   cautelar, administrativo)? O cliente enxerga isso como um caso só?
4. **Controladoria:** é uma pessoa por escritório ou por carteira? Ela cadastra prazo
   direto na agenda do advogado, ou o advogado precisa aceitar?
5. **Leads:** quais etapas o funil tem num escritório pequeno? Onde o lead chega hoje
   (WhatsApp, site, indicação)?
6. **Visibilidade:** o advogado associado deve ver os casos dos outros? Há casos sigilosos
   que nem a controladoria pode ver?
7. **Falhas mais caras que você já viu:** quais erros (prazo perdido, publicação ignorada,
   audiência esquecida) mais aconteceram e por quê? Isso define as primeiras regras do servidor.
8. **Ferramentas externas mais comuns** nos escritórios que você atende: com quais o Pauta
   precisa conversar no dia 1?
