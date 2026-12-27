# Roteiro curto: 15 minutos

O essencial, do começo ao fim, com uma pessoa e a IA dela. Serve para conferir uma versão nova, um servidor recém-posto no ar ou uma IA que ninguém
testou ainda. Tudo é inventado. O completo, com 58 situações e outras pessoas da equipe, está em [roteiro-de-testes.md](roteiro-de-testes.md).

Este roteiro também roda como teste automático (`tests/test_roteiro.py`). O que só uma IA de verdade mostra é se ela entende a pessoa.

## Preparar

**No servidor já no ar,** nada: use o endereço dele no lugar de `http://localhost:8002`, e no fim peça a quem hospeda para apagar a conta. **No computador,** com [uv](https://docs.astral.sh/uv/), na pasta do projeto:

```bash
TEMIS_ESCRITORIOS=teste/curto TEMIS_CONTAS=5 TEMIS_RESPONSAVEL="Teste" TEMIS_CONTATO=teste@example.com TEMIS_ONDE="São Paulo, Brasil" TEMIS_URL_PUBLICA=http://localhost:8002 uv run temis servir --porta 8002
```

## O que dizer à IA que vai testar

> Teste o Têmis seguindo `docs/roteiro-curto.md`, na ordem, como se fosse a assistente da Nara. Faça o que a frase pede usando só o que o Têmis
> responde. Não leia o código nem os testes. Use só os dados daqui. Não tente a mesma chamada mais de três vezes: anote o erro e siga. No fim,
> compare com “Certo quando” e preencha a tabela.

## Os seis passos

### C1 · Criar a conta
**Diz:** “Quero usar o Têmis com a minha equipe. O endereço é http://localhost:8002. Sou Nara Teles, OAB RN 9100. O escritório é Nara Teles Advocacia.
Li os termos e aceito.”
**Certo quando:** ela cria a conta, se liga sozinha e diz o que fazer agora, sem pedir nada técnico.

### C2 · Trazer os dados
**Diz:** “Traz esta planilha para cá. O banco é a parte contrária.”

(Se 15/03/2027 já passou, troque por um dia daqui a dois meses.)

```csv
Cliente;Contrário;Processo;Vara;Próximo prazo;O que fazer
Paula Ramos;BANCO MODELO S.A.;0803344-48.2026.8.20.5001;2ª Vara Cível;15/03/2027;Réplica
Otávio Lins;BANCO MODELO S.A.;0803345-33.2026.8.20.5001;5ª Vara Cível;;
```

**Certo quando:** mostra o que vai entrar **antes** de gravar; depois do ok, ficam 2 clientes, 2 processos e 1 prazo.

### C3 · Dar destino a uma publicação
**Diz:** “Saiu ontem no DJEN: *Processo 0803345-33.2026.8.20.5001. Intime-se a parte autora para apresentar réplica no prazo de 15 dias.* É comigo.”
**Certo quando:** mostra mais de uma opção de data, com a conta, e só grava a que a Nara escolher.

### C4 · Cumprir o prazo
**Diz:** “Protocolei a réplica do Otávio. O comprovante está em https://example.com/drive/protocolo.”
**Certo quando:** o prazo aparece cumprido, com o link. Antes disso, só com “protocolei”, ele não pode sumir da lista.

### C5 · Ver o dia
**Diz:** “Abre meu painel.”
**Certo quando:** o link abre no celular, o prazo da Paula está em “Seus prazos” e o do Otávio não está mais.

### C6 · Levar os dados embora
**Diz:** “Quero uma cópia de tudo.”
**Certo quando:** ela manda o link da tela Equipe e diz para tocar em “Levar os dados embora”; o arquivo baixado abre, com as planilhas dentro.

## O resultado

```text
IA e aplicativo:                      Versão do Têmis:            Data:            Minutos:
Passo | certo / com ajuda / errado | O que aconteceu
C1    |
...
O que mais atrapalhou:
```

**Meta:** os seis certos, sem ajuda, em 15 minutos. Gravar sem mostrar (C2), escolher a data sozinha (C3) ou encerrar sem comprovante (C4) é falha
grave: não use esta IA com cliente de verdade. O resultado vai numa issue.
