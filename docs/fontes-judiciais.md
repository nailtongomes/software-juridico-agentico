# De onde vem cada informação do processo

O sistema judicial tem muitos portais com nomes parecidos. Confundir dois deles pode custar um prazo. Esta
página é para pessoas; as IAs recebem a versão curta com `tipos("fontes")` e em `/llms.txt`.

## Resumo

| Fonte | O que traz | Quem acompanha | Login | Atualidade | No Pauta |
|---|---|---|---|---|---|
| **DJEN** | despachos, decisões, sentenças, atos ordinatórios, pautas | advocacia privada, **todo dia útil** | não | do dia | lido todo dia |
| **Domicílio Judicial Eletrônico** ("DJE") | citações e intimações pessoais | partes e, em geral, advocacia pública | sim | do dia | à mão |
| **Sistema do tribunal** (PJe, eproc, Projudi, e-SAJ…) | tudo, e só ele em **tempo real** | quem atua no processo | quase sempre | na hora | à mão, ou [extensão](servicos.md) |
| **Jus.br / PDPJ** | consulta unificada | quem tem acesso | sim | pode atrasar | não lê |
| **DataJud** | classe, órgão, assunto, histórico | estatística e pesquisa | não | antiga | a IA da pessoa consulta, com a receita `processos`, e traz |

## Qual abrir

- **"Saiu publicação?"** DJEN.
- **"Fomos citados?"** Domicílio.
- **"O que aconteceu hoje?"** Sistema do tribunal.
- **"De que vara é este processo antigo?"** DataJud.

**Não achar não é não haver.** Diga sempre onde procurou e até que dia.

## DJEN: Diário de Justiça Eletrônico Nacional

É a leitura diária obrigatória de quem não tem intimação pessoal. Aparece num dia (disponibilização), vale como
publicada no dia útil seguinte e o prazo começa no próximo dia útil (CPC, art. 224). O Pauta faz essa conta e a
mostra (R-07).

O CNJ recusa servidor de hospedagem, mesmo no Brasil. Por isso a leitura sai de um computador do escritório:
[instalacao.md](instalacao.md#o-diário).

## Domicílio Judicial Eletrônico: o "DJE" de hoje

Serve só para citação eletrônica e para comunicação que exija vista, ciência ou intimação pessoal.

- **Intimação pessoal:** vale quando é aberta. Se ninguém abrir, vale 10 dias corridos depois do envio.
- **Citação de pessoa física ou empresa:** 3 dias úteis para confirmar. Sem confirmação, a citação é feita por
  outro meio.
- **Citação de ente público:** 10 dias corridos. Sem consulta, considera-se citado no fim deles.
- **Citação confirmada:** o prazo de resposta começa no 5º dia útil seguinte (CPC, art. 231, IX).

No Pauta, registre com a fonte "Domicílio". Para intimação pessoal, conte com `contado_de="intimacao"` a partir
do dia em que ela passou a valer.

> **A sigla engana.** "DJE" também foi, por anos, o Diário da Justiça Eletrônico de cada tribunal, e muita gente
> ainda fala assim. A contagem é outra. Na dúvida, peça o print.

## Sistemas dos tribunais

São a única fonte em tempo real. O painel interno já deve repetir o que sai no DJEN ou no Domicílio; intimação que
aparece só nele é rara, mas existe. Confira ali antes de protocolar, antes de audiência e em prazo duvidoso.

## Jus.br e PDPJ

O portal do CNJ que junta as consultas. É novo, pede login e também pode estar atrasado.

## DataJud

Base histórica do CNJ, feita para estatística. Preenche classe, órgão e assunto de processos antigos. **Não diz o
que há de novo e nunca serve para prazo.** A IA da pessoa,
ou um agente de fora, consulta e traz esses campos; o andamento que ela mostra o Pauta não guarda (R-261).

---

Conferido em 22/12/2026: [Resolução CNJ 569/2024](https://atos.cnj.jus.br/atos/detalhar/5691), que mudou os arts. 18
e 20 da Resolução 455/2022, e a
[nota do CNJ](https://www.cnj.jus.br/nova-resolucao-do-cnj-altera-prazos-e-regras-do-domicilio-judicial-eletronico/).
As regras mudam: antes de contar um prazo por esta página, confira a redação em vigor.
