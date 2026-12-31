# Um expediente no escritório modelo

Na versão 2.53.0, simulamos a distribuição de uma publicação com sugestão de triagem. Um pedido pela API com a credencial de Nailton cadastra o prazo e duas etapas. A controladoria confere a data. Atlas pesquisa e Lívia prepara a manifestação. O advogado revisa ambas as entregas. No cenário com correção, ele pede a Lívia que identifique o anexo e confere a nova versão.

| Cenário | Nailton | Adélia | Francisco | Entregas | Reenvios |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo | 4 | — | — | 2 | 3 |
| Equipe | 1 | 1 | 2 | 2 | 3 |
| Solo com correção | 5 | — | — | 3 | 4 |
| Equipe com correção | 1 | 1 | 3 | 3 | 4 |

Contamos um cadastro por credencial e uma ação por conferência, aprovação ou devolução. O cadastro pode ser automatizado. A equipe redistribuiu as decisões sem diminuir seu total. Uma devolução exigiu uma nova entrega e uma revisão adicional.

Repetimos o cadastro e cada entrega. Os 14 reenvios não criaram duplicatas. Nos quatro cenários, as etapas terminaram e o prazo judicial permaneceu aberto, com a data conferida. O ensaio termina antes do protocolo.

## Como reproduzir

Execute `uv run pytest -q -s tests/test_dia_modelo.py`. Cada cenário usa banco temporário, perfis simulados, API local e ações de conferência do painel. A data de hoje mais 15 dias é fictícia. O teste não valida contagem jurídica, qualidade das peças, cliques, tempo de trabalho ou conexões externas.

## Próxima observação

Com dados fictícios, peça a um advogado e a um agente externo que repitam o fluxo. Registre tempo até a primeira entrega, dúvidas sobre a origem da data, intervenções do sócio e devoluções por falta de contexto. Verifique se o advogado percebe que ainda precisa protocolar.
