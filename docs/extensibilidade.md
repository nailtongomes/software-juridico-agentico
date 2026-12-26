# Sistema que a IA evolui: workflows, kanban, rotinas, Lean e sandboxes

> O advogado diz à IA dele o que quer ("quero um quadro para os cumprimentos de sentença,
> com um campo de valor atualizado e um relatório semanal"). A IA **propõe** a mudança, o
> servidor **ensaia** a proposta sobre os dados reais sem alterá-los, o advogado **testa no
> próprio espaço** e, se der certo, **promove** para o escritório. Nenhum desenvolvedor no
> caminho, e nenhuma regra essencial quebrada.

Data: 21/12/2026 · Status: rascunho para discussão · Complementa a [proposta](proposta-mvp.md) e as [regras](regras.md)

---

## 1. Princípio: a extensão é dado declarativo, não código

Tudo o que um agente pode criar é uma **extensão**: um documento JSON ou YAML versionado no
próprio banco, validado por um schema e interpretado pelo servidor. O núcleo não executa
código escrito pela IA. A única exceção, se um dia existir, são os scripts da seção 6, que rodariam isolados.

| Extensão | O que define | Exemplo |
|---|---|---|
| **Campo** | campo novo num tipo existente | `valor_atualizado` em `caso` |
| **Tipo** | tipo novo de nota | `contrato_honorarios`, `pericia` |
| **Workflow** | ciclo de vida: estados, transições, guardas, ações, prazo por estado | "Cumprimento de sentença", "Onboarding de cliente" |
| **Quadro** | kanban sobre um workflow, com colunas, limite WIP e agrupamento | "Cumprimentos por advogado" |
| **Relatório** | consulta só de leitura com parâmetros e formato de saída | "Carga de prazos por advogado na semana" |
| **Automação** | quando *evento* e *condição*, faça *ação* | "publicação de sentença → criar card no quadro de recursos" |
| **Rotina** | tarefa agendada e determinística: consultar → transformar → agir | "toda segunda, consultar no DataJud os processos parados há mais de 60 dias" |
| **View** | modelo de página (leitura ou edição) | "ficha do cumprimento com cálculo" |

Por que declarativo:
- **Seguro:** o servidor sabe o que cada extensão pode fazer antes de rodá-la.
- **Ensaiável:** uma definição pode ser simulada sobre os dados de produção.
- **Reversível:** cada versão fica guardada; reverter é ativar a versão anterior.
- **Portável:** um workflow bom de um escritório vira um pacote para outro (seção 15).
- **Fácil para a IA:** gerar um JSON validado por schema é a tarefa em que os modelos mais acertam.

## 2. Workflows: você define o ciclo de vida da tarefa

```yaml
workflow: cumprimento_sentenca
versao: 3
tipo_base: tarefa
estados:
  - id: calcular
    rotulo: Calcular débito
    sla: 5 dias úteis            # passou disso, acende o andon (seção 4)
  - id: peticionar
    rotulo: Peticionar cumprimento
    checklist: [planilha de cálculo anexada, procuração atualizada]
  - id: aguardando_pagamento
    rotulo: Aguardando pagamento
    sla: 20 dias úteis
  - id: penhora
    rotulo: Pedir penhora (SISBAJUD)
  - id: encerrado
    final: true
transicoes:
  - de: calcular
    para: peticionar
    exige: [campo:valor_atualizado]                     # guarda (poka-yoke)
  - de: peticionar
    para: aguardando_pagamento
    exige: [evidencia:protocolo]                        # fecha com comprovante (R-05)
    acao: [cumprir_prazo_vinculado]
  - de: aguardando_pagamento
    para: penhora
    quando: sla_vencido                                 # transição sugerida pelo tempo
  - de: "*"
    para: encerrado
    quem: [responsavel, socio]
    exige: [justificativa]
acoes_ao_entrar:
  aguardando_pagamento: [agendar_lembrete: {dias: 15}]
```

- Os **guardas** (`exige`) são poka-yoke: o servidor recusa a transição e diz o que falta.
- O **SLA por estado** alimenta o andon e as métricas de fluxo.
- O **checklist** é o trabalho padronizado da Toyota: o jeito certo de fazer, escrito uma vez.
- O workflow `prazo` das regras R-01 a R-07 é um workflow do **núcleo protegido** (seção 8):
  pode ganhar estados e campos, mas não perde a dupla conferência nem a evidência.

## 3. Kanban

O quadro é só uma **visão** de um workflow. Cada coluna é um ou mais estados, e cada card é uma nota.

| Recurso | Como funciona |
|---|---|
| **Limite WIP** | por coluna e por pessoa ("no máximo 3 peças em elaboração por advogado"). Ao passar do limite, o card entra mas fica vermelho, e o sócio vê no painel |
| **Puxar, não empurrar** | `proxima_tarefa` devolve o card que a pessoa deve puxar agora: o da menor data interna dentro do WIP livre |
| **Raias** | por advogado, cliente ou área |
| **Idade do card** | dias no estado atual, para enxergar o que está parado |
| **Pela IA** | "move o cumprimento da Maria para aguardando pagamento" vira `mover`, que passa pelos guardas |
| **Pela tela** | view de quadro com arrastar e soltar (HTMX), como fallback |

## 4. Toyota aplicada ao escritório

| Conceito | No escritório | No Pauta |
|---|---|---|
| **Kanban + WIP** | limitar o trabalho simultâneo, porque advogado com 15 peças abertas não termina nenhuma | quadros com limite por pessoa (seção 3) |
| **Sistema puxado** | quem tem capacidade puxa a próxima tarefa | `proxima_tarefa` |
| **Heijunka (nivelamento)** | enxergar quando um advogado tem 6 prazos fatais na mesma semana e outro nenhum, ou quando alguém empilha datas internas irreais | **só indicador:** carga por pessoa e por semana. Nada é bloqueado; quem cria a sobrecarga é alertado, e o sócio vê no painel (R-80) |
| **Jidoka + Andon** | parar e sinalizar o problema, em vez de deixar passar | qualquer pessoa, a IA ou uma rotina "puxa o andon" num caso: o caso fica bloqueado no painel do sócio até alguém tratar. Rotina que falha acende o andon e não falha em silêncio |
| **Poka-yoke** | tornar o erro impossível | guardas dos workflows e regras R-xx (dupla conferência, destino obrigatório, evidência) |
| **Trabalho padronizado** | o mesmo serviço feito do mesmo jeito | workflows com checklist por tipo de serviço |
| **Fluxo de valor e lead time** | onde o trabalho espera | o tempo em cada estado é medido automaticamente pela trilha de `evento`: lead time, tempo de ciclo e gargalo por workflow |
| **Kaizen / PDCA** | melhoria pequena e contínua | toda extensão tem hipótese e métrica (seção 7); uma retrospectiva semanal automática mostra o que atrasou, onde parou e quais extensões funcionaram |
| **Gemba** | ver o trabalho real | o painel do sócio mostra o que aconteceu (eventos), não o que alguém declarou |
| **5S digital** | manter o ambiente limpo | rotina mensal sugere arquivar tarefas paradas, notas órfãs, campos nunca usados e extensões abandonadas |
| **Planejamento reverso** | começar pela data de entrega | a IA reserva blocos de foco na agenda do advogado, de trás para frente a partir da data interna. São sugestões; o dono aceita |

## 5. Relatórios que viram entrada de novas etapas

- O relatório é uma **consulta SQL só de leitura** sobre as views seguras do caderno, com parâmetros.
- O resultado pode ser **salvo como nota** do tipo `relatorio`, uma foto com data e
  parâmetros. Workflows, automações e rotinas podem usá-lo como entrada. Exemplo: o
  relatório de carga da semana alimenta o indicador de sobrecarga (heijunka).
- Saídas: tabela em Markdown (para a IA), CSV/planilha e view para o sócio.

Segurança com SQLite (sem dependência extra pesada):
- conexão aberta em **modo só leitura** (`mode=ro`) para relatórios;
- `sqlite3.set_authorizer` nega qualquer escrita e qualquer tabela fora das views permitidas;
- `set_progress_handler` corta consultas que passam de N segundos;
- as **views por pessoa** já aplicam a visibilidade (R-40, R-41): o relatório do advogado
  nunca enxerga um caso sigiloso de outro.

## 6. Rotinas determinísticas e consultas a sistemas públicos

A IA **escreve** a rotina uma vez. A rotina **roda sem IA**, sempre do mesmo jeito,
registra cada execução e é testada com exemplos fixos. Isso é mais barato, mais rápido e
auditável, e não sofre com alucinação nem com injeção de prompt vinda dos dados.

```yaml
rotina: processos_parados
quando: "seg 07:00"
passos:
  - buscar: {tipo: processo, filtro: "situacao = 'ativo'"}
  - para_cada:
      consultar: {conector: datajud, cnj: "{{cnj}}"}
      transformar: "ultimo_movimento = max(movimentos[].data)"
      se: "dias_desde(ultimo_movimento) > 60"
      fazer: [criar_tarefa: {o_que: "Verificar processo parado", quem: "{{caso.responsavel}}"}]
ao_falhar: andon
```

**Três níveis de rotina, do mais simples ao mais poderoso:**

| Nível | O que pode | Onde roda |
|---|---|---|
| **1. Sem código** | conectores prontos + transformação declarativa (expressões JSONata/JMESPath) + ações do Pauta | dentro do app |
| **2. HTTP declarativo** | chamar uma API pública nova a partir de uma lista de hosts permitidos, com mapeamento declarativo da resposta | dentro do app, com cliente HTTP restrito |
| **3. Script Python** | extração complexa (HTML, PDF), cálculo | **contêiner sandbox** separado, sem rede (ou só pela lista permitida), com limite de tempo e memória, entrada e saída validadas por JSON Schema |

**Conectores públicos iniciais:**
- **DataJud** (API pública do CNJ);
- **DJEN** (comunicações processuais);
- **BrasilAPI**: CNPJ, CEP e **feriados nacionais**, que alimentam a tabela da memória de cálculo da R-07;
- Receita/CNPJ via BrasilAPI.

O que exige login de advogado ou certificado **não** roda como rotina do núcleo: vai para uma
extensão de serviço na porta certa (seção 12), seja o Alfred, o Datalake ou uma captura própria.

**O nível 3 não existe hoje.** Houve uma biblioteca de scripts, que saiu (D-139). Hoje a
wiki sugere scripts, e quem roda é a IA da pessoa (D-141). O que se faz por fora entra pelo endereço de um agente de IA. O sandbox no servidor só vem se algo precisar rodar sozinho.

O nível 3 reaproveita o modelo do Datalake: o script tem `reconhece()`/`extrai()`, exemplos
fixos como testes e proposta com aprovação.

## 7. O ciclo de vida de uma extensão (sandbox e testes em produção)

```text
rascunho ─> ensaio ─> experimento pessoal ─> proposta ─> ativa no escritório ─> aposentada
              │              │                  │
              │              │                  └─ aprovada pelo guardião (sócio)
              │              └─ vale só para quem criou (feature flag por pessoa), com prazo de 30 dias
              └─ simulação sobre os dados reais, sem gravar nada
```

### Ensaio (dry-run sobre produção)

O servidor aplica a extensão numa **cópia descartável** do banco e devolve o impacto, sem
tocar na produção. Para um escritório de até 10 usuários, o SQLite tem poucas centenas de
MB, e a API de backup do SQLite copia isso em segundos. Exemplos de resposta:

- *Campo:* "230 casos vão ficar com `valor_atualizado` vazio; 12 relatórios não são afetados."
- *Automação:* "Nos últimos 30 dias, esta regra teria criado 14 tarefas: 9 para a Dra. Ana e 5 para o Dr. Nailton. Veja a lista."
- *Workflow:* "41 cards existentes vão ser mapeados assim; 3 ficam num estado que não existe mais. Proposta: movê-los para `calcular`."
- *Rotina:* executa contra os conectores reais, em modo leitura, e mostra o que faria.

### Experimento pessoal ("teste em produção")

A extensão fica ativa **só para quem a criou**, com dados reais. Os campos novos aparecem
só para ela, o quadro é só dela e as automações agem só nos casos dela. Os colegas não veem
nada. Assim o advogado testa no dia a dia sem atrapalhar ninguém. Depois de 30 dias sem
promoção, o experimento expira sozinho (5S).

### Promoção e reversão

- **Promover** abre uma proposta para o guardião (sócio ou administrador), com o resultado
  do ensaio, o uso no experimento e a métrica da hipótese. Esse modelo já existe no Alfred:
  propostas do agente com simulação e aprovação no painel (D85).
- **Reverter** ativa a versão anterior. Os dados gravados em campos de extensão continuam
  guardados (JSON), apenas deixam de ser exibidos.

### Cartão kaizen

Toda extensão nasce com um cartão kaizen: **problema**, **hipótese**, **métrica** e
**dono**. Exemplo: "Cumprimentos ficam parados após o protocolo. Com o SLA e o andon, o tempo
em 'aguardando pagamento' cai de 45 para 25 dias. Métrica: tempo médio no estado. Dono: Dra. Ana."
A retrospectiva semanal mostra se a métrica mexeu.

## 8. Limites de segurança (o que a IA não pode mudar)

| Regra | Motivo |
|---|---|
| **Núcleo protegido:** extensões não removem nem afrouxam R-03 (dupla conferência), R-05 (evidência), R-06 (responsável), R-10/R-11 (publicações) e R-40/R-41 (visibilidade) | são as falhas mais caras e a base da confiança no sistema |
| A extensão roda com as **permissões de quem a ativou** e nunca escala privilégio | a IA vê o que a pessoa vê (R-41) |
| Automações em cadeia: no máximo 3 níveis e limite de execuções por hora | evita laços infinitos e avalanches de tarefas |
| Ações destrutivas em lote (arquivar mais de 20 itens, mudar o responsável de muitos casos) exigem confirmação humana | o padrão do Alfred: resumo, "confirma" e janela para desistir |
| Rotinas de nível 2 e 3 só acessam hosts da lista permitida | evita vazamento de dados e SSRF |
| Dados externos (publicações, respostas de APIs) são marcados como **não confiáveis** e nunca viram instrução para a IA | evita injeção de prompt |
| Limites por escritório (por exemplo, 30 campos por tipo e 50 automações ativas) | mantém o sistema compreensível e rápido |

## 9. Ferramentas MCP para evoluir o sistema

| Ferramenta | O que faz |
|---|---|
| `manual_de_extensao` | recurso que explica para o agente os schemas, os exemplos e os limites |
| `extensoes` | lista o que existe, por escopo e situação |
| `propor_extensao` | cria um rascunho (campo, tipo, workflow, quadro, relatório, automação, rotina ou view) e já valida pelo schema |
| `ensaiar` | roda o ensaio e devolve o impacto |
| `ativar_para_mim` | inicia o experimento pessoal |
| `promover` | abre a proposta para o guardião |
| `reverter` | volta à versão anterior |
| `quadro` / `mover` / `proxima_tarefa` | kanban pela conversa |
| `rodar_relatorio` | executa um relatório e, se pedido, salva como nota |
| `andon` | puxa ou resolve um andon num caso |
| `retrospectiva` | lead time, gargalos, WIP e o efeito das extensões na semana |

## 10. Arquitetura (continua pequena)

```text
VPS
├─ app (FastAPI + MCP)         caderno, motor de workflow, motor de automação,
│                              relatórios, ensaios, agendador (APScheduler)
├─ sandbox (contêiner)         só os scripts de nível 3; sem rede ou com proxy de lista
│                              permitida; tempo e memória limitados; sem acesso ao banco
└─ volume: pauta.db (SQLite) + Litestream → S3/R2
```

- **Motor de automação:** lê a tabela `evento`, que já existe para a auditoria, como fila.
  Não é preciso adicionar Redis.
- **Tabela `extensao`:** id, tipo, versão, definição (JSON), escopo (pessoal ou escritório),
  situação, cartão kaizen, quem criou e quem aprovou.
- **Sandbox:** contêiner Python mínimo chamado pelo app via HTTP interno. Alternativas open
  source, para endurecer depois: nsjail ou bubblewrap, ou WebAssembly (Pyodide/wasmtime).

## 11. Como entra no plano

| Fase | O que entra |
|---|---|
| **Núcleo (semana 6)** | campos, tipos, relatórios só de leitura, kanban com WIP sobre os estados existentes |
| **Núcleo (semana 7)** | workflows declarativos, ensaio, teste pessoal, promoção e reversão, andon manual |
| **Núcleo (semanas 5 e 8)** | primeira porta (`fonte_publicacoes/v1`) na semana 5; demais portas e manifesto (seção 12) na semana 8 |
| **Depois do núcleo** | sandbox + agendador de rotinas; monitor de diários; rotinas criadas pela IA para APIs públicas; automações; retrospectiva semanal |
| **Mais adiante** | biblioteca de pacotes entre escritórios |

## 12. Extensões de serviço e portas

Há dois tipos de extensão:
- **de configuração** (seções 1 a 9): dados declarativos dentro do núcleo;
- **de serviço**: sistemas que rodam fora do núcleo e conversam com ele por uma **porta**.

O Alfred, o Datalake, o monitor de diários, o portal do cliente e qualquer API ou captura
própria que você criar são extensões de serviço.

### 12.1 As portas

| Porta | O núcleo recebe | O núcleo envia | Implementações possíveis |
|---|---|---|---|
| `fonte_publicacoes` | publicações (processo, data, teor, trecho, link, fonte) | termos monitorados e processos de interesse | Datalake, monitor de diários, API própria, lançamento manual |
| `fonte_processos` | ficha e movimentos do processo, documentos (como referência) | lista de processos (CNJ) a acompanhar | Datalake, DataJud direto, captura própria |
| `executor_tribunal` | situação do pedido e comprovante | pedido de protocolo ou de coleta (processo, arquivos, tipo) | Alfred, manual com comprovante |
| `canal_cliente` | documentos, respostas a formulários, agendamentos | atualizações liberadas, pedidos de documentos, horários livres | portal do cliente, e-mail, WhatsApp (via gateway) |
| `agenda_arquivos` | — (fase 1) | feeds `.ics`, links de arquivos | `.ics`, Google, Microsoft |

### 12.2 O contrato

> **Feito na semana 9:** [`executor_tribunal/v1`](portas/executor_tribunal.md). Mudou em relação ao desenho
> abaixo: o executor vem buscar em vez de receber webhook (D-56), e o sócio liga dando um nome e copiando a
> chave, sem manifesto, porque a porta só permite uma coisa.

- **Manifesto da extensão:** nome, versão, portas que implementa, eventos que consome e
  produz, ferramentas MCP que acrescenta, permissões pedidas, hosts que acessa e a URL do
  webhook. O sócio instala e vê exatamente o que a extensão pode fazer (R-91).
- **Entrada:** a extensão envia para `POST /portas/{porta}` com o token dela. O núcleo valida
  pelo schema da porta e grava as notas com `origem = extensão X` (proveniência).
- **Saída:** o núcleo publica eventos na tabela `evento`. A extensão os recebe por webhook
  assinado ou os consulta por `GET /portas/{porta}/eventos?desde=…`.
- **Idempotência:** toda entrada traz uma chave da origem; repetir não duplica (padrão do Datalake).
- **Versões:** cada porta tem versão (`fonte_publicacoes/v1`). Um teste de contrato roda no
  CI do núcleo e no de cada extensão.
- **Desligar não perde nada:** as notas criadas pela extensão continuam no caderno; só a
  automação para.

### 12.3 Extensões de primeira parte (o que já foi desenhado)

| Extensão | Porta | Resumo |
|---|---|---|
| **Datalake** | `fonte_processos`, `fonte_publicacoes` | adapta `GET /v1/entidades`, publicações e `o_que_mudou` ao contrato; usa etiquetas do escritório |
| **Alfred** | `executor_tribunal` | `cumprir_prazo(protocolar=true)` cria o pedido; o comprovante fecha o prazo (R-05) |
| **Monitor de diários** | `fonte_publicacoes` | rotina no sandbox: baixa os cadernos do dia, extrai o texto página a página (sem guardar o PDF), normaliza e procura todos os termos monitorados de uma vez (`pyahocorasick`) + regex de OAB, CPF/CNPJ e CNJ. Cada ocorrência vira publicação na triagem; homônimos são descartados com motivo (R-84) |
| **Portal do cliente** | `canal_cliente` | acesso por link mágico; situação liberada pelo advogado (R-81); envio de documentos com conferência (R-82); formulários; agendamento nos horários liberados. Caminho separado, limite de requisições, arquivos fora da pasta pública, ClamAV opcional |
| **Pacote de valores do processo** | (relatórios e sugestões sobre o tipo `valor`, que é do núcleo) | honorários, custas, depósitos, alvarás, RPV e precatórios por processo; a receber e a pagar pelo escritório e pelo cliente; sugestões a partir de publicações (R-83) |

## 13. Métricas

| Métrica | O que mostra |
|---|---|
| Extensões criadas por não desenvolvedores / total | se a promessa "sem dev" se cumpre |
| Experimentos promovidos / criados | qualidade das propostas |
| Reversões depois da promoção | se o ensaio está prevendo bem |
| Lead time e tempo em cada estado, por workflow | efeito real no fluxo (kaizen) |
| WIP médio por advogado e cards acima do limite | sobrecarga |
| Andons abertos e tempo até resolver | saúde da operação |

## 14. Riscos e resistências

| Risco | Mitigação |
|---|---|
| Cada advogado customiza do seu jeito e o sistema vira um Frankenstein | escopo pessoal por padrão; só o guardião promove; o 5S aposenta o que não é usado |
| "Isso é coisa de fábrica, não de escritório" | não falar em Toyota com o cliente: falar em "prazos parados", "carga da semana" e "alerta". O método fica nos bastidores |
| Sócio com medo de a IA "mexer no sistema" | o núcleo protegido, o ensaio antes de tudo e a reversão com um comando; mostrar isso na demonstração |
| Excesso de opções para quem tem pouca destreza em TI | a pessoa nunca edita YAML: ela conversa, a IA escreve, e o ensaio explica o impacto em português |
| Custo de tokens para gerar extensões | gerar extensão é raro; rodar é determinístico e não gasta tokens |

## 15. Monetização

- **Biblioteca de trabalho padronizado:** pacotes de workflow, quadro, relatórios e rotinas
  por área (cumprimento de sentença, previdenciário, trabalhista, família, recuperação de
  crédito). Os gratuitos atraem; os certificados por você são vendidos.
- **Pacote de método:** implantação de Lean jurídico (WIP, andon, retrospectiva), em que o
  software é a ferramenta e a consultoria é o produto.
- **Comunidade:** escritórios publicam pacotes, você faz a curadoria e fica com uma comissão.
