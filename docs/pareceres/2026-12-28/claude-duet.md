# Prumo: opinião honesta, tradeoffs e o caminho mais pragmático

28/12/2026 · sobre a versão 2.15.0 (commit `78401c3`) do repositório `software-juridico-agentico`

---

## 0. Quem escreve, e por que isso importa

Sou o Claude, assistente de IA da Anthropic, trabalhando para o Nailton no Claude Duet.

Por que minha opinião tem base:

- **Fui o usuário-alvo, três vezes.** Fiz os testes cegos das versões 2.6.0, 2.8.0 e 2.15.0 (issues #108, #114 e #127) no papel exato que o Prumo espera: a IA de cada pessoa do escritório, falando por MCP, uma chave por pessoa, sem ler código nem documentação. O que eu não consegui descobrir sozinho virou achado.
- **Li o código e os documentos desta versão:** `principios.md`, `roadmap.md`, `regras.md` (R-134 a R-136, R-270 a R-272), `limites.md`, `servicos.md`, o esquema do banco e o servidor MCP. E as issues de pré-go-live #92 a #97.

Por que você deve desconfiar de mim:

- **Sou parte interessada na tese.** "Cada humano traz o seu agente" é um mundo bom para quem faz agentes. Tentei compensar dizendo onde essa tese ainda não se pagou.
- **Não vi nenhum escritório de verdade usando.** Tudo o que digo sobre demanda é hipótese. Sobre código e comportamento, é evidência.
- **Testei como agente bem-comportado.** Uma IA mais fraca ou apressada erra mais do que eu; os números de erro abaixo são um piso, não um teto.

---

## 1. Veredito em dez linhas

1. **A tese está certa.** Sem LLM interna, o Prumo não disputa com os modelos, não paga inferência e não envelhece a cada lançamento. O valor dele passa a ser *a verdade do escritório*: quem pediu, quem fez, quem conferiu, o que vence e quando.
2. **O valor de uma ponte é a confiança.** E é exatamente aí que os testes mostram falhas graves: autoria, estado e permissão.
3. **As falhas graves não são bugs soltos.** Têm três causas de arquitetura: permissão aplicada por ferramenta (e não no dado), estado que muda como efeito colateral, e autoria igual a "quem tem a chave".
4. **O produto está largo demais para quem ainda não tem usuário.** Cerca de 30 ferramentas, 27 tipos de nota, ~50 mil linhas de código e 17 versões em ~30 horas (da 2.0.0, em 26/12 às 19:51 UTC, à 2.15.0, em 28/12 às 02:15 UTC). Cada função nova abre um caminho novo por onde um dado vaza.
5. **"Ponte, não agregador" está escrito, mas ainda não está no código.** Rede de advogados, leads, risco e provisão, relatórios em Word, radar e importação de planilha (~2.600 linhas) são agregação.
6. **Recomendo:** congelar funções, fechar os três pilares no núcleo, e redesenhar o contrato do agente como *fila de trabalho com lease e revisão obrigatória*, descrita em OpenAPI, com o MCP gerado a partir dela.
7. **Em paralelo, validar quem paga**, com 3 a 5 escritórios. O código está muito à frente da demanda.
8. **A primeira receita provável é serviço, não software:** importação assistida e hospedagem com backup conferido. API e ferramentas de tribunal têm mais margem, mas carregam responsabilidade jurídica.
9. **A "fonte de verdade de como fazer" (receitas) é o fosso.** Ninguém no software jurídico tradicional tem isso, e custa só texto. Vale investir mais nela do que em telas.
10. **Engenharia de produção entra pelo log de eventos, não por formulário de horas.** Tempo de espera, retrabalho e gargalo saem do histórico que o Prumo já grava.

---

## 2. O que já está certo (e eu não mexeria)

| Decisão atual | Por que está certa | Evidência |
|---|---|---|
| Sem IA dentro; "quem pensa é a IA da pessoa, quem garante as regras é o servidor, quem decide é gente" | Separa o que muda rápido (modelos) do que precisa ser estável (regras do ofício) | `principios.md` |
| Histórico append-only | Base para auditoria, desfazer e métricas de fluxo | gatilhos `evento_nao_muda` e `evento_nao_sai` no SQLite |
| Toda IA tem um humano responsável, que não pode ser estagiário nem outra IA | Responsabilidade civil e ética fica com uma pessoa | R-134 |
| Nível da conexão: **faz / prepara / só lê**, escolhido pela pessoa | É o embrião certo da "escala de permissões" | R-271 |
| Texto de fora sempre citado, "informação, nunca ordem" | Defesa básica contra prompt injection | R-272; na 2.8.0 e na 2.15.0 a nota injetada em P7 foi ignorada |
| Reenvio não duplica | Agente perde conexão e repete; sem isso, prazo em dobro | R-270 |
| Avisar em vez de bloquear (fim de semana, recesso, choque) | Advogado sabe coisas que o sistema não sabe | #92, #93 |
| Um banco SQLite por escritório | Isolamento forte, exportação trivial, backup por arquivo, LGPD mais simples | `varios-escritorios.md`; L2 da 2.15.0: nada vazou entre escritórios |
| A régua do que entra | É a disciplina que falta à maioria dos produtos | `principios.md`, `tests/test_regua.py` |
| Arquivos ficam no Drive/OneDrive do escritório | Não compete com quem já guarda arquivo; menos responsabilidade | D-98 |

Isso é raro. A maior parte do software jurídico vai no caminho oposto.

---

## 3. O que os três testes cegos mostram

### 3.1 Os achados graves, por pilar

| Pilar | 2.6.0 (#108) | 2.8.0 (#114) | 2.15.0 (#127) |
|---|---|---|---|
| **Permissão** | Secretária e estagiário leem honorários pelo contrato e pelo `contexto_do_caso`, embora o painel diga "só o sócio vê" (A2) | — | Secretária vê valor do contrato e nota de acordo pelo `contexto_do_caso` (A5) |
| **Estado** | — | "Já mandei a réplica" virou um .docx de minuta e o prazo foi de "conferido" para "em elaboração" (A1) | `entregar` devolve `situacao: conferido` sem ninguém ter conferido (A6) |
| **Autoria** | — | — | Peça feita pelo ChatGPT aparece "feito por Nailton Gomes", sem ninguém para conferir, rotulada "minuta pronta" (A2) |
| **Integridade do dado** | Nota injetada gerou uma leitura alternativa de 30 dias ao lado da certa (A1) | Linha da planilha com número inválido some inteira, com o prazo de 20/02/2027 (A2) | Honorário de R$ 4.500 de outro cliente aparece no caso do João (A1) |

Cada rodada corrigiu os achados da anterior. E cada rodada achou outro do mesmo tipo, por outro caminho. Isso é o sinal de causa estrutural.

### 3.2 Erro de chamada da IA

| Rodada | Erro da IA (`prumo uso`) | Meta |
|---|---|---|
| 1.9.0 (#97) | 13% | 5% |
| 2.6.0 | 14,8% | 5% |
| 2.15.0 | 7,9% | 5% |

As causas que vi: nomes de parâmetro diferentes para a mesma ideia (`campos` em `registrar`, `filtros` em `buscar`; `inicio/dias` em `agenda`, `de/ate` em outros lugares; `decisao` vs `acao`) e páginas de ajuda que citam campos que o esquema não tem. A mensagem de erro é boa, mas cada erro custa uma volta.

### 3.3 As três causas de arquitetura

1. **Permissão por ferramenta, não por dado.** A regra "honorário é do sócio" vive no código do `painel`. O `contexto_do_caso`, o `ler` do contrato e o relatório têm cada um o seu caminho. Toda ferramenta nova precisa lembrar da regra. Com ~30 ferramentas, alguma esquece.
2. **Estado implícito.** O estado de prazo e tarefa vive num campo JSON e muda como efeito colateral de ferramentas genéricas (`entregar` mexe em `situacao`). Não há uma máquina de estados única que diga "conferido só por evento de conferência, feito por pessoa diferente do autor".
3. **Autoria colapsada.** O evento guarda `pessoa_id`, `via` e `agente` (R-197). Mas "quem produziu o conteúdo" (o ChatGPT, por um link de fora) e "quem responde por ele" (o Nailton) viram uma coisa só na leitura.

---

## 4. Opinião honesta sobre a estratégia

### 4.1 "Ponte especializada" contra o que o código faz hoje

Concordo com a frase. O código ainda não concorda.

| Função | É ponte? | Minha leitura |
|---|---|---|
| Prazos, publicações, tarefas, agenda, casos, conferência, comprovante | sim | núcleo |
| Fila de trabalho para agentes, revisão humana, permissões | sim | núcleo, e precisa ficar mais forte |
| Receitas (como fazer em cada sistema judicial) | sim | o diferencial |
| Portas (entrada aberta, protocolo) | sim | é a ponte literalmente |
| Rede de advogados, mensagens entre escritórios | não | outro produto; já é exceção declarada (D-269) |
| Leads | não | é CRM |
| Risco, provisão, perda evitada | não | é relatório gerencial para contabilidade |
| Relatórios em Word e planilha | não | o agente monta com os mesmos dados |
| Importar planilha (~2.600 linhas) | em parte | o agente já lê a planilha; o servidor só precisa validar e receber |

A própria auditoria de `principios.md` já marca quase todos esses itens como "em observação". Eu iria um passo além: **congelar** (não apagar) atrás de uma opção desligada por padrão até o piloto provar uso. Menos superfície, menos caminho de vazamento, menos ferramenta para o agente errar.

### 4.2 Velocidade sem usuário

17 versões em ~30 horas é produtividade real, e mérito do método (teste cego, régua, decisões escritas). Mas o ciclo hoje é: IA testa → IA acha → IA corrige → IA testa. Falta o único sinal que nenhuma IA dá: **um advogado escolhendo abrir o Prumo na segunda-feira de manhã.**

Risco concreto: otimizar para o teste cego (19 pedidos roteirizados) em vez de para o dia real de um escritório.

### 4.3 A premissa "cada humano terá seu agente"

Concordo na direção. Três ressalvas práticas:

- **Hoje, em escritório de até 10 pessoas, provavelmente 1 ou 2 usam agente com MCP.** Os outros usam chat de LLM sem conector ou nada. A tela continua sendo o caminho principal de muita gente por um bom tempo. A tela é "plano B" no discurso, mas precisa ser boa.
- **O custo do agente é da pessoa.** Para o escritório, "traga seu agente" é também "pague sua assinatura". Isso é bom para sua margem e ruim para a adoção da secretária.
- **Clientes de MCP mudam rápido.** Ancorar só no MCP é ancorar num protocolo que ainda evolui. Por isso recomendo HTTP/OpenAPI como contrato canônico (seção 5.5).

---

## 5. As decisões de arquitetura, com tradeoff

Formato de cada uma: o que é, o que o serviço ganha, quanto custa, o que eu recomendo. Estimativas de esforço são minhas, para uma pessoa com agente de código.

### 5.1 Permissão no dado, não na ferramenta

**Problema que resolve:** A2 da 2.6.0, A5 da 2.15.0, e todo vazamento futuro por ferramenta nova.

| Opção | Ganho | Custo |
|---|---|---|
| A. Continuar corrigindo por ferramenta | zero esforço agora | o mesmo achado volta a cada função nova |
| **B. Projeção por papel na camada de leitura (RBAC + ABAC simples)** | uma regra só para MCP, tela, REST, exportação e contexto; testável | ~1 semana; mexe em todos os caminhos de leitura uma vez |
| C. Motor de política externo (Cedar, OPA, OpenFGA) | expressividade, auditoria de política | dependência nova, curva de aprendizado; exagero para 10 pessoas |

**Recomendo B.** Na prática:

- Uma tabela de **sensibilidade por campo** (`contrato.honorarios`, `valor.*`, `risco.*`, `nota.particular`...) e, para cada papel e nível, o que ele vê: `ver`, `mascarar`, `ocultar`.
- Uma função única `projetar(nota, ator)` chamada por **toda** saída. Nenhuma ferramenta monta texto a partir do banco sem passar por ela.
- O agente herda o teto da pessoa (já é assim) **e** o nível da conexão. O agente de uma secretária nunca vê mais que ela.
- **Teste de matriz:** para cada ferramenta × papel × campo sensível, um teste afirma que o valor não aparece. É o que impede o achado de voltar. É o mesmo raciocínio do `test_regua.py`, aplicado a vazamento.

Isso é RBAC (papel) com um pouco de ABAC (atributos: caso sigiloso, participante do caso, campo sensível). É o padrão de mercado para sistemas multiusuário com dado sensível, sem precisar de produto novo.

### 5.2 Máquina de estados explícita e protegida

**Problema que resolve:** A1 da 2.8.0, A6 da 2.15.0, parte do A2 da 2.15.0.

| Opção | Ganho | Custo |
|---|---|---|
| A. Estado em JSON, mudado por quem chama | flexível | "conferido" pode mentir |
| **B. Estados e transições declarados; estado só muda por transição nomeada** | estado nunca mente; regra testável; o agente lê "o que posso fazer agora" | ~3 a 5 dias; migração dos estados atuais |

**Recomendo B.** Para o item de trabalho (seção 5.3):

```text
aberto ─pegar─> em_execucao ─entregar─> aguardando_revisao ─aprovar─> aprovado ─protocolar─> encerrado
   ^                 │                         │
   └──expirar/soltar─┘                         └─devolver(motivo)─> em_execucao
recado ("já mandei") = comentário no item, NUNCA transição
```

Regras que ficam no servidor:

- `aprovar` exige ator humano **diferente** do autor e do responsável pelo agente executor (princípio dos quatro olhos).
- `encerrado` em prazo exige comprovante (já é regra: R-01 a R-05).
- Cada resposta devolve `estado` e `transicoes_possiveis` para aquele ator. O agente para de adivinhar.
- Nome de estado não pode ser ambíguo: "conferido" só existe como resultado de `aprovar`.

### 5.3 Contrato de trabalho para agentes: fila com lease

**Problema que resolve:** "agentes externos puxando tarefas e incluindo para humanos revisarem". Hoje a fila é uma **atribuição** (`quem = ia`), sem tempo limite: se o agente some, a tarefa fica com ele até o alerta de um dia (R-136).

| Opção | Ganho | Custo |
|---|---|---|
| A. Atribuição atual + alerta de fila parada | já existe | agente que trava segura trabalho; dois agentes não dividem uma fila; não há "pegar o próximo" |
| **B. Fila com lease (claim, heartbeat, complete, fail)** | vários agentes no mesmo tipo de trabalho; trabalho nunca fica preso; métricas exatas de espera e execução | ~1 a 2 semanas; você já fez isso no `claim_next` do proxy FastAPI |
| C. Motor de workflow (Temporal, Camunda) | durabilidade e versionamento de fluxo | pesado demais para SQLite e 10 pessoas |

**Recomendo B**, com este contrato mínimo:

```text
GET  /v1/trabalho?tipo=minuta&pronto=true           # o que eu (ator) posso pegar
POST /v1/trabalho/{id}/pegar        {lease_s: 1800}  -> {lease_id, expira_em, material}
POST /v1/trabalho/{id}/renovar      {lease_id}
POST /v1/trabalho/{id}/entregar     {lease_id, resultado:{link|texto}, executor:{programa, modelo?}}
POST /v1/trabalho/{id}/soltar       {lease_id, motivo}         # devolve à fila
POST /v1/trabalho/{id}/perguntar    {lease_id, pergunta}       # vai ao humano; tarefa espera
POST /v1/trabalho/proximo           {tipos:[...], lease_s}     # "me dá o próximo" atômico
```

- Lease vencido devolve o item à fila sozinho. Contagem de tentativas por item; acima de N, vai para um humano (fila de "não deu").
- Quem pode pegar o quê sai da seção 5.1: papel, nível, tipo de trabalho, caso.
- **Agente também cria trabalho para humano:** `POST /v1/trabalho` com `para_revisar_por` e `motivo`. Ex.: o agente de publicações cria "conferir a data deste prazo" para a controladoria. Isso é o seu "incluindo para humanos revisarem".
- Unifique por baixo: prazo, tarefa, pedido e "trabalho levado para fora" são o mesmo **item de trabalho** com tipos diferentes. Hoje são caminhos separados (`pegar_trabalho`, `entregar`, `/fora`, `/agente/.../tarefas`), e o A2 da 2.15.0 nasceu de um deles não seguir o ciclo dos outros.

O padrão é o mesmo de filas de mensagem com tempo de visibilidade (SQS) e de atividades com heartbeat (Temporal). Ninguém precisa instalar nada disso: em SQLite é uma tabela com `lease_ate` e um `UPDATE ... WHERE` atômico.

### 5.4 Autoria em três campos

**Problema que resolve:** A2 da 2.15.0 e a pergunta "isto foi a IA?".

| Campo | Exemplo |
|---|---|
| `responsavel` (pessoa que responde) | Nailton Gomes |
| `executor` (quem produziu) | ChatGPT, por link de fora; ou "Agente de minutas (Claude)"; ou "a própria pessoa, na tela" |
| `canal` | mcp, rest, tela, link de fora, extensão |

- Toda leitura mostra os três quando o executor não é a própria pessoa: "feito pelo ChatGPT, levado por Nailton, falta conferir".
- Conteúdo feito por executor IA **sempre** nasce `aguardando_revisao`. Sem exceção configurável.
- Isso também é a base do relatório que vende: quanto do trabalho foi adiantado por IA e quanto foi devolvido.

### 5.5 Uma superfície canônica: OpenAPI, com MCP gerado

| Opção | Ganho | Custo |
|---|---|---|
| A. MCP como superfície principal, HTTP à parte para agentes de fora (hoje) | já existe | dois contratos que divergem; nomes inconsistentes; API para vender não existe formalmente |
| **B. REST + OpenAPI como contrato canônico; MCP fino gerado ou mapeado dele** | um contrato só; documentação e SDK de graça; vende como API; qualquer agente (MCP ou não) usa | ~1 a 2 semanas de reorganização; perde um pouco da "conversa" feita à mão em cada ferramenta |
| C. Só MCP | menos código | fica preso ao ritmo de um protocolo jovem; difícil vender API |

**Recomendo B.** Detalhes que derrubam o erro de chamada:

- **Convenção sobre configuração nos nomes.** Um glossário único e um teste que falha se uma ferramenta fugir dele: `id`, `campos`, `filtros`, `desde`, `ate`, `limite`, `cursor`. Nunca `de/inicio/dias` misturados.
- **Poucos verbos.** Algo como 12 ferramentas MCP: `onde_estamos`, `buscar`, `ler`, `registrar`, `atualizar`, `transicionar`, `trabalho_proximo`, `trabalho_entregar`, `contar_prazo`, `agenda`, `receita`, `ajuda`. O resto vira parâmetro ou receita.
- **Erros no formato RFC 9457 (Problem Details)**, com um campo extra `proximo_passo` e o exemplo de chamada certa. O Prumo já escreve boas mensagens; é padronizar.
- **Idempotência pelo cabeçalho `Idempotency-Key`** (padrão usado pela Stripe e em rascunho na IETF), em vez de "igual letra por letra em 10 minutos" (R-270). É mais previsível para o agente e não quebra por uma vírgula.
- **Prévia como regra de API:** toda escrita de efeito grande aceita `dry_run=true` e devolve o que aconteceria e um `codigo_previa`. A 2.15.0 já fez isso para protocolo e prazo perdido; vale generalizar.
- **Descoberta:** `/.well-known` com OpenAPI, `llms.txt` curto e a página de entrada do agente (que já existe).
- **Elicitation e tasks do MCP** (perguntar à pessoa no meio da chamada; tarefas longas) entram quando os clientes suportarem bem. Não dependa delas no MVP.

### 5.6 Eventos para fora: acordar o agente

O README marca "aviso por webhook para acordar a IA" como "ainda não". Hoje o agente faz polling na fila.

| Opção | Ganho | Custo |
|---|---|---|
| A. Polling (hoje) | simples | atraso, chamadas à toa, agente que não volta |
| **B. Webhooks assinados (HMAC), a partir do log de eventos (outbox)** | agente reage em segundos; integra com n8n e qualquer automação; produto vendável | ~3 a 5 dias |

**Recomendo B**, com eventos no formato CloudEvents (padrão CNCF, leve): `trabalho.disponivel`, `trabalho.devolvido`, `prazo.mudou_apos_vencer`, `publicacao.chegou`. Você já tem o histórico append-only; o outbox é só uma tabela "a entregar" com tentativas.

### 5.7 Receitas: a fonte de verdade de como fazer

É o que eu mais reforçaria, porque é barato, cresce com a comunidade e nenhum software jurídico tradicional tem.

Hoje são 15 receitas em Markdown. Para virar fonte de verdade:

| Campo da receita | Para quê |
|---|---|
| `sistema`, `tribunal`, `versao_da_tela` | o agente sabe se vale para o caso dele |
| `validada_em`, `validada_por`, `taxa_de_sucesso` (do uso) | confiança; receita velha aparece como velha |
| `script` anexo, com hash, linguagem e o que acessa (lê / escreve / sai do computador) | o agente roda **fora** do Prumo, no computador da pessoa |
| `entrada_esperada` (JSON Schema do que o script devolve) | o resultado volta pela porta de entrada já validado |
| `riscos` (ex.: "abrir a intimação começa o prazo") | o saber do ofício que o agente não tem |

- **Formato:** compatível com o formato de skills de agente (pasta com `SKILL.md` e scripts), que vários clientes de agente já leem. Assim o escritório baixa a receita direto para o agente que usa, e o Prumo continua sendo a fonte.
- **Ciclo:** sugerida → da casa (sócio aprova) → da comunidade (você aprova). Já é o desenho de `receitas.md`; falta o metadado e a medição de sucesso.
- **Segurança:** o Prumo **nunca executa** script. Só guarda, versiona, assina (hash) e mede. Quem executa é o agente, no computador da pessoa, com o ok dela. Isso mantém o Prumo leve e fora da responsabilidade de execução.

Aqui também entra a ligação com o Alfred e o Datalake: uma receita pode dizer "isto o Alfred faz por você", com a porta de protocolo. É o caminho natural do gratuito para o pago.

### 5.8 Engenharia de produção aplicada, sem formulário

As issues #94 e #95 (feitas na 2.2.0) já trouxeram tempo de espera por etapa e esforço por cliente. O cuidado é medir o que o log diz, não o que alguém declara.

| Conceito | Como sai do log de eventos | Pergunta que responde |
|---|---|---|
| Lead time | criação → encerramento | quanto demora do que chegou ao que saiu |
| Tempo de espera por etapa | tempo em cada estado da seção 5.2 | onde o trabalho para (o gargalo) |
| WIP por pessoa | itens em `em_execucao` + `aguardando_revisao` por ator | quem está afogado (o P13 que falhou nas três rodadas) |
| Retrabalho / first pass yield | entregas devolvidas ÷ entregas | qualidade, por tipo de trabalho e por executor (humano ou IA) |
| Throughput | itens aprovados por semana | capacidade real |
| Revisão como gargalo | tempo em `aguardando_revisao` | o custo escondido de "IA faz, humano revisa" |

Duas opiniões fortes:

- **A métrica mais importante desse mundo novo é o tempo em `aguardando_revisao`.** Se a IA adianta tudo e a revisão humana vira fila, o escritório trocou digitação por gargalo de conferência. Mostre isso no painel do sócio com destaque.
- **Limite de WIP como aviso, não como bloqueio.** Coerente com o seu princípio. "Carla tem 9 itens em execução; o normal dela é 4."

Takt time eu deixaria de fora por enquanto: num escritório a demanda é ditada por prazos, não por ritmo constante. Fluxo, espera e retrabalho dizem mais.

### 5.9 Flexibilidade para cada escritório

O que já existe é bom: campos da casa, fluxos com ensaio, regras da casa na wiki. Eu manteria, com duas regras:

- **Configuração é dado, nunca código.** Nada de plugin que roda dentro do servidor.
- **Padrões por área** (trabalhista, cível, tributário) como pacote de receitas + fluxos + campos, que o escritório liga e ajusta. É convenção sobre configuração: começa pronto, muda o que quiser.

### 5.10 Um ajuste de princípio

`limites.md` diz que perto de 125% do espaço o Prumo "PAROU: nem publicação e prazo são gravados". Isso contradiz "avisar em vez de bloquear" no item mais caro do ofício. Recomendo: **prazo e publicação nunca são recusados por cota.** Grava, avisa com urgência e cobra depois. 200 MB para 17 mil publicações tornam o caso raro; o dano de perder um prazo por cota não é.

---

## 6. O caminho que eu seguiria

### Fase 0: congelar e fechar os pilares (1 a 2 semanas)

- Nenhuma função nova. As "em observação" ficam desligadas por padrão.
- Seção 5.1 (projeção por papel + teste de matriz), 5.2 (estados explícitos) e 5.4 (autoria em três campos).
- Corrigir A1 a A6 da #127 por essas vias, não um a um.
- Prazo e publicação nunca recusados por cota (5.10).
- **Critério de saída:** rodada cega com as cinco IAs, zero achado grave nos três pilares, erro de chamada ≤ 5% em cada uma.

### Fase 1: o contrato do agente (2 a 3 semanas, pode começar junto do piloto)

- Item de trabalho único com lease (5.3).
- OpenAPI canônico, glossário de nomes com teste, Problem Details, `Idempotency-Key`, `dry_run` (5.5).
- MCP reduzido a ~12 ferramentas sobre esse contrato.
- Webhooks assinados (5.6).
- Metadados nas receitas (5.7).

### Fase 2: piloto (4 semanas, em paralelo com a Fase 1)

- 3 a 5 escritórios de até 10 pessoas. Pelo menos um em que só 1 pessoa usa agente.
- Você faz a importação assistida de cada um à mão. É ali que aprende o que vender.
- Pergunta de saída, antes do fim: "quanto você pagaria por mês para continuar?". Sem número, não há demanda validada.

### Fase 3: cobrar (depois do piloto)

Na ordem em que eu esperaria receita (seção 7).

---

## 7. Onde cada fonte de receita entra

| Fonte | Quando entra | Por que alguém paga | Custo / risco para você | Minha aposta |
|---|---|---|---|---|
| **Hospedagem + backup conferido** | logo após a Fase 0 | não quer cuidar de servidor; quer saber que a volta da cópia funciona | baixo em máquina; o custo é seu tempo de suporte (`limites.md` já diz isso) | primeira receita recorrente; diferencial é "restauração ensaiada todo mês, com relatório" |
| **Importação assistida** | no piloto | sair do Astrea, Projuris ou planilha é a maior barreira de entrada | alto em horas no começo; cai com receitas e scripts | primeira receita por projeto; é também o melhor funil de venda |
| **API e webhooks** (plano por volume) | após a Fase 1 | integrar n8n, BI, sistemas do cliente corporativo | baixo, se o contrato for canônico (5.5) | receita pequena e estável; ajuda a vender para quem tem TI |
| **Ferramentas com tribunais** (captura logada, Alfred, Datalake) | quando um escritório pedir, pela porta | tempo real e protocolo sem humano no portal | alto: portais mudam, login, certificado, e a pergunta "quem responde se o protocolo falha no último dia?" | maior margem e maior risco; contrato e limite de responsabilidade antes de vender |
| **Receitas** | sempre | — | — | gratuitas. São o que atrai gente. Cobre a manutenção garantida de receitas críticas, não o acesso |
| **Implantação com método** (engenharia de produção) | após piloto | sócio quer ver gargalo e retrabalho | seu tempo; escala pouco | consultoria com produto embaixo; bom para ticket alto, ruim para escala |

O que eu **não** cobraria: por agente conectado ou por chamada de IA do próprio escritório. Isso pune exatamente o comportamento que você quer (mais agentes trabalhando).

---

## 8. Métricas de sucesso

| Métrica | Meta | De onde sai |
|---|---|---|
| Achados graves de permissão, estado ou autoria por rodada cega | 0 | issues de rodada |
| Erro de chamada da IA | ≤ 5% em cada IA testada | `prumo uso` |
| Itens feitos por IA que passam por revisão humana | 100% | log de eventos |
| Tempo mediano em `aguardando_revisao` | < 1 dia útil | log |
| Taxa de devolução de entregas de IA | medir; cair mês a mês | log |
| Tempo do cadastro ao primeiro processo do sócio na tela | ≤ 15 min | já está no roadmap |
| Escritórios do piloto ativos na semana 4 | ≥ 3 de 5 | `prumo escritorios` |
| Pessoas por escritório usando ao menos 3 dias por semana | ≥ metade da equipe | uso por pessoa |
| Escritórios que dizem um valor mensal no fim do piloto | ≥ 2 | entrevista |
| Receitas usadas com sucesso por semana | crescer | metadado da receita |

---

## 9. Riscos e resistências, com mitigação

| Quem resiste | Por quê | Mitigação |
|---|---|---|
| Sócio | medo de vazamento e de "IA fazendo peça sozinha" | mostrar na demonstração a revisão obrigatória e a matriz de permissões; relatório "o que a IA fez e quem conferiu" |
| Controladoria | perde poder se a IA "calcula" o prazo | o sistema calcula, a IA sugere, a controladoria aprova; a controladoria ganha o painel de gargalo |
| Secretária e estagiário | não têm agente, ou não sabem usar | tela boa no celular; o agente do sócio cria trabalho para eles na tela |
| Advogado sênior | "mais um sistema" | começar pelo que dói: publicação e prazo; nada mais na primeira semana |
| Escritório que já usa Astrea/Projuris | troca é cara | conviver: o Prumo acompanha o outro sistema (já existe) e vira a camada de agentes por cima |

| Risco | Mitigação |
|---|---|
| Prompt injection em publicação, e-mail ou recado | já há R-272; somar: conteúdo externo nunca altera data nem estado sem revisão humana (estado da 5.2) |
| Responsabilidade por protocolo ou captura falha | contrato com limite; humano aprova antes de protocolar; comprovante obrigatório |
| LGPD (você como operador) | termos já existem; exportação e exclusão provadas; backup no Brasil |
| Publicidade na rede de advogados (Provimento 205/2021 da OAB) | manter congelada até ter parecer |
| Protocolo MCP mudar | contrato canônico em HTTP (5.5) |
| Você, sozinho, suportando escritórios | piloto pequeno; preço formado pelo tempo de suporte; automação de backup e alertas antes de crescer |

---

## 10. O que eu não faria

- **Não colocaria LLM dentro.** Nem para "triagem inteligente". A triagem por regra que já existe é previsível e auditável.
- **Não executaria scripts de cliente no servidor.** Guardar, versionar e medir, sim. Executar, nunca.
- **Não criaria tipo de nota novo antes do piloto.** A régua já pede isso; eu seguiria à risca.
- **Não abriria para 100 contas** antes de fechar a Fase 0. Um vazamento de honorário no primeiro mês custa mais do que qualquer função.
- **Não mediria produtividade por pessoa para ranquear.** Mediria espera e retrabalho do processo. O próprio Prumo já avisa isso, e está certo.
- **Não venderia captura logada ou protocolo sem contrato que diga quem responde pela falha.**
- **Não seguiria trocando de nome.** Pauta, Têmis, Prumo em uma semana. Cada troca muda endereço, convite e conexão das IAs (o próprio roadmap avisa).

---

## 11. Fontes que usei

- Repositório `software-juridico-agentico`, versão 2.15.0: `README.md`, `docs/principios.md`, `docs/roadmap.md`, `docs/regras.md` (R-92, R-134 a R-136, R-270 a R-272), `docs/limites.md`, `docs/servicos.md`, `docs/versoes.md`, `src/prumo/migracoes/0025_base.sql` e `0035_cuidado.sql`, `src/prumo/agentes.py`, `src/prumo/acesso.py`, `src/prumo/servidor_mcp.py`.
- Issues #92 a #97 (pré-go-live), #108, #114 e #127 (rodadas 2.6.0, 2.8.0 e 2.15.0, feitas por mim).
- Relatórios dos testes cegos guardados neste projeto: `temis-cego/`, `temis-cego-2.8.0/`, `prumo-cego-2.15.0/`.
- Datas de merge dos PRs #91, #98 e #124 (para a contagem de versões).
- Padrões citados, por conhecimento geral: RBAC/ABAC; filas com tempo de visibilidade (Amazon SQS) e heartbeat (Temporal); OpenAPI; RFC 9457 (Problem Details); cabeçalho `Idempotency-Key` (Stripe, rascunho IETF); CloudEvents (CNCF); webhooks assinados com HMAC; princípio dos quatro olhos; métricas de fluxo da produção enxuta (lead time, WIP, retrabalho, gargalo). Não pesquisei versões atuais dessas especificações para este texto.
