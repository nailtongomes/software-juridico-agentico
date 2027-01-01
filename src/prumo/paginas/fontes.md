# Onde está cada informação do processo
> "fomos citados?", "o que houve no processo?", DJEN, DJE, Domicílio, DataJud, PDPJ

- **DJEN**, Diário de Justiça Eletrônico Nacional: despachos, decisões, sentenças, atos ordinatórios e pautas. É o que a advocacia privada acompanha todo dia útil, e é o que o Prumo lê (`diario`). Publicação é o dia útil seguinte à disponibilização; o prazo conta do próximo.
- **Domicílio Judicial Eletrônico**, que muitos chamam de **DJE**: citações e intimações pessoais. É a caixa da parte e, em geral, da advocacia pública; pede login. O Prumo não lê: registre o que a pessoa trouxer (`registrar` publicacao, com a `fonte`).
  - Intimação pessoal: vale no dia em que é aberta ou, se ninguém abrir, 10 dias corridos após o envio. Conte com contado_de="intimacao" a partir desse dia.
  - Citação: pessoa física ou empresa confirma em 3 dias úteis; se não, será citada por outro meio. Ente público: sem consulta em 10 dias corridos, considera-se citado. Confirmada a citação, o prazo de resposta começa no 5º dia útil seguinte.
- **“DJE” tem dois sentidos**: também é o antigo Diário da Justiça Eletrônico de cada tribunal. A contagem muda. Na dúvida, pergunte de onde veio ou peça o print.
- **Sistema do tribunal** (PJe, eproc, Projudi, e-SAJ e outros): o único em tempo real, quase sempre com login. O painel repete o que sai no DJEN ou no Domicílio; intimação só no painel é rara, mas existe. Confira aqui antes de protocolar, de audiência e de prazo duvidoso.
- **Jus.br / PDPJ**: portal do CNJ que junta as consultas. Pede login e pode estar atrasado.
- **DataJud**: base estatística do CNJ, histórica e atrasada. Serve para classe, órgão e assunto. Nunca para dizer o que há de novo, nem para prazo.

Pergunta → fonte: “saiu publicação?” DJEN; “fomos citados?” Domicílio; “o que houve hoje?” sistema do tribunal; “de que vara é este processo antigo?” DataJud.

Não achar não é não haver: diga onde procurou e até que dia. Prazo se confere no ato, no tribunal.

## Antes de afirmar que não há publicações

Com acesso de sócio ou controladoria, consulte `diario` ou `GET /v1/diario/cobertura`. Verifique as datas de cada fonte. Lista vazia significa ausência de fontes configuradas. Se houver lacuna, peça conferência no DJEN e indique o período a verificar. Confirme quem assumiu antes de considerar a conferência delegada. Uma leitura recente pode abranger só parte do período.

No plantão de advogados, a consulta de cobertura mostra somente OABs. Peça ao sócio ou à controladoria que confira também cadernos e radar de clientes. Use `triar` sem argumentos para consultar as entradas visíveis e atualize antes de decidir com a colega. Para mudar a escala, oriente o sócio a abrir Minha mesa → Triagem do DJEN → Plantão de advogados. A escala não abre casos restritos nem reserva uma publicação.

Na ficha, use `ler` para comparar códigos e origens do DJEN. Um código encontrado por várias buscas representa um ato. Códigos distintos com texto igual exigem conferência antes de juntar. Se o conteúdo mudar, confira o original, as datas e os prazos. Atualize o coletor local. A busca por nome completo dos advogados com OAB usa somente os cadernos configurados. Confira manualmente abreviações, homônimos e tribunais ausentes.
