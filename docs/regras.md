# Regras de negócio

Regras numeradas (R-xx), tiradas da experiência do especialista. Cada regra vira uma
validação no servidor ou um teste. A IA não precisa lembrar delas: o servidor recusa o que
as viola e explica o motivo em português.

Origem: respostas de 21/12/2026 às perguntas da proposta (seção 16).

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

**R-05 · Fechamento com evidência.** `cumprido` exige um comprovante de protocolo, vindo do
Alfred ou como link ou arquivo de referência. `dispensado` e `perdido` exigem justificativa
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
controladoria entram direto na agenda do advogado, sem aceite e sem aviso. Ficam registrados
na auditoria, com "adicionado por".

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
