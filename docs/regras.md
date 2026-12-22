# Regras de negócio

Regras numeradas (R-xx), tiradas da experiência do especialista. Cada regra vira uma
validação no servidor ou um teste. A IA não precisa lembrar delas: o servidor recusa o que
as viola e explica o motivo em português.

Origem: respostas de 21/12/2026 às perguntas da proposta (seção 14 da v3).

## Prazos

**R-01 · Ciclo do prazo.** Todo prazo passa por estas situações:

```text
cadastrado ─> conferido ─> em_elaboracao ─> minuta_em_revisao ─> cumprido
     │            │               │                  │
     └────────────┴───────────────┴──────────────────┴─> dispensado | perdido (com justificativa)
```

**R-02 · Duas datas.** Todo prazo tem **data fatal** e **data interna**. A data interna é
calculada por regra do escritório (padrão: 2 dias úteis antes da fatal; configurável por
escritório e por tipo de prazo) e pode ser ajustada pela controladoria.

**R-03 · Dupla conferência.** Um prazo só passa de `cadastrado` para `conferido` quando uma
**segunda pessoa**, diferente de quem cadastrou, confere a data fatal. Valem a controladoria,
o advogado responsável ou um sócio. Isso vale também quando quem cadastrou foi a IA de alguém.

**R-04 · Revisão da minuta.** `minuta_em_revisao` registra quem revisou e quando. O revisor
precisa ser outra pessoa que não o autor, se o escritório ligar essa opção (padrão: ligada
para sócios revisarem associados).

**R-05 · Fechamento com evidência.** `cumprido` exige um comprovante de protocolo, vindo de
uma extensão na porta `executor_tribunal` (por exemplo, o Alfred) ou anexado como link ou arquivo. `dispensado` e `perdido` exigem justificativa
escrita. `perdido` gera alerta imediato aos sócios.

**R-06 · Responsável obrigatório.** Prazo sem responsável não pode ser conferido. O sistema
nunca deixa um prazo "do escritório": sempre tem um nome.

**R-07 · Memória de cálculo.** Ao cadastrar, o servidor mostra a contagem: data da
publicação ou intimação, início, dias úteis contados, feriados e suspensões considerados, e
se há prazo em dobro. A IA sugere; quem confere vê a conta, não só o resultado. Feriados
nacionais e por tribunal ficam numa tabela editável. O calendário forense do Rito (licença
MIT) pode servir de base.

## Publicações

**R-10 · Destino obrigatório.** Toda publicação sai de `nova` com um destino:

| Destino | Exige |
|---|---|
| `virou_prazo` | o prazo criado (vínculo) |
| `virou_tarefa_ou_compromisso` | a tarefa ou o compromisso criado (vínculo) |
| `ciencia_sem_providencia` | motivo |
| `descartada` | motivo: duplicada ou processo que não é do escritório |

**R-11 · Nada fica sem leitura.** Publicação ainda `nova` ao fim do dia útil em que chegou
gera alerta para a controladoria. No dia útil seguinte, o alerta vai também para os sócios.
O painel do sócio sempre mostra a contagem das publicações não tratadas.

**R-12 · Quem triou.** Toda triagem registra quem fez e por onde (tela, IA, integração).

## Casos e processos

**R-20 · Um caso, vários processos.** O cliente enxerga **casos**. Dentro de um caso, os
processos se ligam por pai e filho, com o tipo do desdobramento: recurso, cumprimento de
sentença, incidente, cautelar, execução ou administrativo.

**R-21 · Caso sempre tem responsável e controlador.** Os dois são obrigatórios. Prazos novos
do caso vão para o responsável, salvo indicação em contrário.

## Agenda e controladoria

**R-30 · Agenda tem dono.** Cada compromisso e cada prazo pertence à agenda de um advogado.

**R-31 · A controladoria manda na agenda de prazos.** Prazos e compromissos cadastrados pela
controladoria entram direto na agenda do advogado, sem aceite e sem aviso ativo (nenhuma
notificação é disparada). Ficam registrados na auditoria, com "adicionado por", e aparecem de
forma passiva na caixa de entrada e no "Hoje" do advogado.

**R-32 · Secretaria adiciona compromissos.** Reuniões e atendimentos cadastrados pela
secretaria também entram direto e registram "adicionado por".

## Visibilidade

**R-40 · Escritório aberto, exceto sigilosos.** Todo advogado vê todos os casos. Casos
marcados como `sigiloso` ficam visíveis só ao responsável, às pessoas incluídas e aos sócios.

**R-41 · A IA vê o que a pessoa vê.** As regras R-40 valem igualmente para a IA de cada
pessoa, inclusive nos resultados de busca e nas exportações.

## Leads

**R-50 · Canais iniciais.** Os leads entram pelo formulário do site (API de entrada), por
indicação (cadastro pela IA ou pela secretaria) e pelas redes sociais (cadastro manual ou
integração). Todo lead registra o canal de origem.

**R-51 · Funil mínimo.** As etapas são `novo` → `em_conversa` → `proposta_enviada` →
`virou_cliente` | `perdido` (com motivo). Ao virar cliente, o lead gera o `cliente` e o
primeiro `caso`, ligados ao lead de origem.

## Integrações (dia 1)

**R-60 · Google e Microsoft.** A agenda de cada advogado sai como feed `.ics`, compatível com
Google Calendar e Outlook. Anexos são referências a arquivos do Drive ou do OneDrive.

**R-61 · Convivência com outros softwares jurídicos.** Há importação de carteira (clientes,
casos, processos, prazos abertos) por CSV ou planilha, com um mapeamento para os formatos
mais comuns (Astrea, Projuris, ADVBOX, Legal One). Há também exportação completa a qualquer
momento: o escritório nunca fica preso.

## Extensões e evolução pela IA

Detalhes em [`extensibilidade.md`](extensibilidade.md).

**R-70 · Extensão é declarativa.** Campos, tipos, workflows, quadros, relatórios, automações,
rotinas e views são definições validadas por schema. Código só roda no sandbox (rotina de nível 3).

**R-71 · Ciclo da extensão.** As etapas são rascunho → ensaio → experimento pessoal →
proposta → ativa → aposentada. Nada chega ao escritório sem ensaio e sem aprovação do guardião.

**R-72 · Experimento pessoal.** Uma extensão em experimento afeta só quem a criou e expira em
30 dias sem promoção.

**R-73 · Núcleo protegido.** Nenhuma extensão remove ou afrouxa as regras R-03, R-05, R-06,
R-10, R-11, R-40 e R-41.

**R-74 · Sem escalada.** A extensão roda com as permissões de quem a ativou.

**R-75 · Freios.** Automações em cadeia têm no máximo 3 níveis e um limite de execuções por
hora. Ação em lote acima de 20 itens exige confirmação humana.

**R-76 · Rede controlada.** Rotinas e scripts só acessam hosts da lista permitida. Dados
externos são marcados como não confiáveis.

**R-77 · Cartão kaizen.** Toda extensão tem problema, hipótese, métrica e dono.

**R-78 · Andon.** Rotina que falha, SLA de estado vencido ou sinal manual bloqueia o caso no
painel do sócio até alguém tratar. Nada falha em silêncio.

**R-79 · WIP.** O limite WIP por coluna e por pessoa não impede a entrada do card, mas
sinaliza a sobrecarga ao sócio.

## Carga, revisões, valores e portal

**R-80 · Sobrecarga é alerta, não bloqueio.** O sistema calcula a carga de cada pessoa por
semana (prazos fatais, datas internas, compromissos, WIP). Quem cadastra ou redistribui algo
que leva alguém acima do limite do escritório, ou empilha datas internas irreais (por
exemplo, várias peças para o mesmo dia), recebe um alerta com os números. A ação não é
impedida. O sócio vê os alertas no painel.

**R-81 · Portal só mostra o que foi liberado.** Por padrão, nada do caso aparece ao cliente.
Atualizações para o portal são rascunhadas (pela IA ou pela pessoa) e só aparecem depois da
aprovação do advogado responsável. Casos sigilosos nunca aparecem a terceiros vinculados.

**R-82 · Documento do cliente gera conferência.** Todo arquivo enviado pelo portal cria um
`documento` em "recebido" e uma tarefa de conferência para o responsável do caso. O documento
sai de "recebido" como "conferido" ou "recusado" (com motivo, que o cliente vê).

**R-83 · Valores são sugeridos, não lançados.** Eventos do processo (alvará, sentença com
sucumbência, acordo) geram sugestões de `valor`. Só uma pessoa muda um valor para "devido" ou
"pago".

**R-84 · Citação em diário vira publicação.** Toda ocorrência de termo monitorado encontrada
por rotina vira `publicacao` com trecho e link e segue R-10 e R-11. Homônimo é descartado
com motivo, e o termo guarda a exceção.

**R-85 · Todo processo ativo tem revisão.** Processo ativo sem `proxima_revisao` não pode
ser salvo como ativo. Revisão vencida aparece em "Hoje" do responsável e conta como
pendência no painel do sócio.

**R-86 · Com quem está.** Todo processo ativo indica com quem está a vez: juízo, parte
contrária, escritório, cliente ou terceiro. "Escritório" sem tarefa ou prazo aberto gera alerta.

## Conexão entre advogados

**R-87 · Pedido tem resposta.** Um pedido entre colegas tem o quê, para quem, até quando e o
caso. Ele termina como `atendido` (com resposta), `recusado` (com motivo) ou `cancelado`.
Pedido vencido sem resposta aparece para quem pediu e no painel do sócio.

**R-88 · Passagem de bastão com nota.** Transferir um caso, prazo ou tarefa para outra pessoa
exige uma nota de passagem: situação, pendências, riscos e próximos passos. A IA pode
rascunhar, mas quem passa confirma. A transferência só vale depois da confirmação, e quem
recebe é avisado na caixa de entrada.

**R-89 · Ausência tem cobertura.** Ausência registrada com prazos fatais ou revisões no
período exige alguém que cubra. Sem cobertura, o sistema alerta a pessoa e a controladoria.

## Núcleo e extensões de serviço

**R-90 · Núcleo independente.** O núcleo funciona sem nenhuma extensão: tudo o que uma
extensão traz pode ser lançado à mão ou pela IA. O núcleo nunca importa código de uma
extensão; ele conhece apenas as portas.

**R-91 · Extensão declara o que faz.** Toda extensão de serviço tem um manifesto com as portas,
os eventos, as ferramentas MCP, as permissões e os hosts. Instalar exige aprovação do sócio.
A extensão grava com proveniência própria, e desligá-la não apaga o que ela criou.

## Garantias do núcleo (revisão da v3)

**R-92 · Estados protegidos.** As ferramentas genéricas (`registrar`, `atualizar`) não mudam
os estados protegidos de prazo, publicação, pedido e passagem. Essas mudanças só passam pelas
ferramentas específicas (`conferir_prazo`, `cumprir_prazo`, `publicacoes`, `responder_pedido`,
`passar`), que aplicam as regras. Sem isso, uma IA contornaria a dupla conferência com um
simples `atualizar`.

**R-93 · Arquivar, salvo exigência da LGPD.** Em regra, nada se apaga, só se arquiva. Quando
há pedido do titular ou fim do prazo de guarda, o sócio executa a **anonimização**: os dados
pessoais da nota e do histórico são substituídos, e o evento registra quem fez, quando e por
qual fundamento.

**R-94 · Ninguém depende de abrir a IA.** Cada pessoa tem uma **view fixa pessoal** ("Meu
painel"), sempre atualizada, com os prazos da semana (data interna e fatal), as revisões do
dia, os pedidos recebidos e vencidos, as passagens recebidas e os alertas. É um endereço
permanente que a pessoa fixa no navegador, instala como atalho na tela do celular (PWA) ou
deixa numa conversa de WhatsApp com ela mesma. Não há e-mail diário, para não virar lixo na
caixa de entrada.

Segurança do link fixo:
- é pessoal, longo, só de leitura e **revogável** a qualquer momento (gera outro);
- mostra o mínimo para agir (título, data, cliente abreviado);
- o detalhe e qualquer edição exigem entrada com link mágico no aparelho;
- casos sigilosos aparecem só como "1 item sigiloso", sem conteúdo;
- todo acesso fica registrado.

**R-95 · Sigilo vale para tudo o que é derivado.** `contexto`, `quem_sabe`, a busca, o feed,
os relatórios e as exportações respeitam R-40. Um caso sigiloso não aparece nem como
contagem nem como experiência inferida para quem não pode vê-lo.

## Dia a dia pelo celular (semana 2)

**R-96 · Reorganizar a agenda não é editar.** A agenda tem dono (R-30). O dono, os sócios, a
controladoria e a secretaria podem **remarcar** (mudar dia e hora, empurrar para amanhã ou uma
semana, reordenar o dia arrastando) e **transferir** um compromisso. Advogado registra
compromisso só na própria agenda. Pela view não se cancela nem se edita o conteúdo.
- `quando` e `dono` do compromisso são protegidos (R-92): só mudam por `mover_compromisso` ou
  pela view, nunca pelo `atualizar`.
- Reordenar um dia redistribui os horários que já existem: muda quem fica em cada um. Quem vem
  de outro dia chega no mesmo horário.
- Só sócio ou advogado recebe transferência. Em caso sigiloso, só quem tem acesso ao caso.
- Cada mudança é um evento "remarcou" ou "transferiu", com a via ("ia", "link").
- Prazos aparecem na agenda (data interna e fatal), mas só para ver: prazo não se arrasta.

**R-97 · O que pode ir ao cliente.** `contexto_do_caso(para="cliente")` traz só o que se pode
contar ao cliente: situação, processos e com quem estão, próximos prazos, compromissos que o
envolvem (audiência, perícia, atendimento) e últimas movimentações. Nunca saem dali:
- o texto interno do caso, notas, conhecimento e estratégia;
- pedidos, tarefas, valores e comentários;
- o controlador e a linha do tempo interna.
A IA reescreve em linguagem simples e não promete resultado nem data que não estejam ali.

**R-98 · Link de view é uma chave.** Links de agenda e de envio de documentos:
- são aleatórios, guardados só como hash, com validade (agenda 24 h, envio 7 dias), revogáveis
  e presos ao modelo (o link de agenda não abre o envio, e o contrário também vale);
- agem em nome de quem os gerou, com as permissões dessa pessoa: um token só de leitura gera um
  link que só mostra;
- respondem com `no-store`, `noindex` e sem referrer;
- não levam nenhum dado pessoal na URL.

**R-99 · Documento do cliente entra como "recebido" e vira conferência.** Cada arquivo enviado
pelo link vira um `documento` (situação protegida "recebido", R-82). Ele fica na pasta do
cliente e guarda o sha256 e quem disse que enviou. O responsável pelo caso (ou pelo cliente)
recebe uma tarefa de conferência no mesmo dia. Limites:
- até 15 arquivos por envio e 25 MB por arquivo;
- só extensões de documento, imagem, áudio e vídeo;
- o nome do arquivo é limpo antes de gravar.
