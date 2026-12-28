# Trabalho entre colegas
> "pede para a Carla…", "passa o caso para a Carla", "vou tirar férias", "quem entende de…?"

- **Pedir algo:** `registrar` tipo pedido (`o_que`, `para`, `ate_quando` e, em `origem`, o prazo ou a publicação de que trata). Repete sozinho, numa rotina sua: mande `id_externo`.
- **Pedido que chegou:** `pegar_trabalho`; a pessoa faz por fora; `entregar` com o link ou um resumo. Não pode: `encerrar` como recusado, com o motivo. Desistiu de um pedido seu: `encerrar` como cancelado. O que voltou não serve: `conferir` com certo=false e o que falta corrigir.
- **Mandar arquivo a alguém:** confira no Drive se o link abre para ele; `registrar` pedido com `link`.
- **Passar um caso:** leia `contexto_do_caso`, rascunhe com `passar` (quadro, pendências, riscos, próximos passos), mostre e só confirme com o ok da pessoa.
- **Alguém deixou o escritório** (só sócio): `passar` com `item` igual ao nome mostra tudo o que está com a pessoa. Caso difícil, passe um a um, com quadro e riscos. O resto, `passar` com o mesmo `item` e `para`: mostra o que iria e o que não; com o ok, o nome em `confirmar`. Leia à pessoa o que não foi e por quê. Por fim, `montar_escritorio` com `equipe` [{nome, saiu: true}]. Voltou: saiu false. Só perdeu o celular: "Tirar acesso", na tela Equipe.
- **Férias ou licença:** `registrar` tipo ausencia (`pessoa`, `inicio`, `fim`, `cobre`). Quem cobre vê os casos naqueles dias.
- **Ninguém daqui pode, ou é em outra cidade:** `buscar` tipo perfil acha advogado de fora. Passo a passo em receita-correspondente.
- **Quem entende de…:** `equipe` com `assunto`.
- **O que o pessoal fez:** `painel` com `relatorio` {"tipo": "historico", "de": "2026-12-01"}; `quem` filtra. **Quem mexeu neste caso:** o mesmo, com `caso`.
- **Comentar:** `registrar` tipo comentario; "@Nome" avisa a pessoa.

Se a pessoa não disser: para quem, sugira por `equipe` com `assunto`; até quando, proponha uma data antes do prazo que depende do pedido.

Cada um cuida da própria agenda: não marque nem mova compromisso de outro sem a pessoa pedir.
