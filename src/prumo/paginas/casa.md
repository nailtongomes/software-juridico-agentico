# O jeito da casa: palavras e regras do escritório
> "aqui a gente faz assim", "sempre que chegar X, faça Y", palavra que você não conhece

- **Palavra própria:** pergunte o que quer dizer e guarde com `registrar` tipo termo. A IA de todos passa a entender.
- **Regra de como trabalhar:** `registrar` tipo orientacao, com `assunto` (uma destas páginas, ou um nome novo e curto) e `texto`. Só sócio e controladoria. Ela aparece junto da página, para a IA de todos, e atualizar o Prumo não a apaga.
- **Opção que falta numa lista** (área, sistema, compromisso, contato): `registrar` tipo termo com `termo` e `lista`. Só sócio e controladoria. Com `no_prumo`, é só outro nome de uma opção que já há ("JT" é Trabalhista). `tipos` caso mostra as opções; a da casa sai com `arrumar`.
- **Pastas e nomes de arquivo:** tipo organizacao, um padrão só (sócio).
- **As telas de todos:** só sócio. `painel` com `mudar` e `para`: socio, controladoria, secretaria, operacional (advogado e estagiário), cliente ou todos. Veja como estão com `painel`, sem nada.
  - Pôr ou tirar um bloco: {"para": "secretaria", "tirar": "Mudou desde ontem", "por": "Pedidos entre colegas"}. Mudar a ordem: {"para": "socio", "primeiro": "O escritório"}.
  - Lista igual para o perfil: {"para": "operacional", "tirar": "Pedidos entre colegas", "fixar": {"titulo": "Audiências da semana", "tipo": "compromisso", "quando": 7, "quem": "eu"}}. Cada um vê a sua, só com o que pode ver.
  - A página do cliente: {"para": "cliente", "tirar": "processos"}, ou "audiencias". "por" devolve.
  - Voltar atrás: {"para": "secretaria", "padrao": true}. Cabem 5 blocos. “Espera você” e “Datas sem conferência” não saem.
- **Feriado local:** `registrar` tipo feriado. Entra na conta dos prazos.

**Escrever uma boa regra:** uma página por assunto, curta, dizendo o que fazer e quem decide. Ex.: em `publicacoes`, "Data de trabalho: 2 dias úteis antes da possível fatal. Trabalhista vai para a Carla". Já existe regra do assunto: junte ao texto dela com `atualizar`. Para retirar, deixe `texto` vazio (null). Manual longo fica no Drive: ponha o `link`.

Mostre o texto e grave só com o ok: ele vale para todos, e a equipe é avisada.

A regra da casa soma, não libera: não dispensa conferência, comprovante nem permissão. Quem não é sócio nem controladoria deixa a sugestão em um comentário ou num pedido a um deles; receita, sugere direto (página `receitas`). Não ponha nome nem dado de cliente.
