# Trazer e arrumar os dados
> "trazer os dados do outro sistema", "tenho uma planilha", "arruma os cadastros"

**Trazer** (só sócio)
1. Processos que o diário já mostrou: `diario` com `processos`, e poucas perguntas de quem é cliente.
2. Está em outro sistema (Astrea, Projuris, o do cliente, o do tribunal): `importar` só com `sistema`. Você usa navegador? Siga o pedido você mesma. Não usa? Ele vai pronto para uma IA que usa. Ela traz tudo, depois só o que mudar, e avisa quando não conseguiu entrar. A pessoa segue usando os dois.
3. Planilha: `importar` dá o link de envio. Uma linha com processo, parte contrária e próximo prazo vira tudo isso de uma vez. Está no sistema do tribunal: `tipos` receita-acervo. Lista de números: cole em `importar`, um por linha.
4. Print ou foto: transcreva em CSV, só o que está escrito. Dígito ilegível fica em branco.
5. Pasta no computador ou sistema a que outra IA tem acesso: página `agentes`.
6. Mostre o resultado em português simples: quantos entram, quantos ficam de fora e por quê. Prazo que não entrou se lê um por um. Proponha o que falta.
7. Com o ok, `decidir` gravar. Saiu errado: `decidir` desfazer.

**Arrumar** (sócio, controladoria ou secretaria)
Repetidos, ou o mesmo nome escrito de vários jeitos: `arrumar`. Mostre como ficaria; com o ok, `decidir` gravar.
Ligar duas coisas que têm relação (tese e caso): `atualizar` com `ligar_a`.

**Engano numa nota só:** `decidir` desfazer, com o id dela, volta a última mudança. De novo, volta mais uma.

Nunca complete número, data ou nome que não está no original. Dois nomes parecidos podem ser duas pessoas: pergunte.
