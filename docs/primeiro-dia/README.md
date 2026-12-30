# O primeiro dia no Prumo

Quem abre a conta recebe cinco prazos internos. São a lista do que falta para o escritório andar, em ordem, com data. A sua IA conduz um por vez: você não precisa decorar nada.

| | Prazo | Quando | Termina quando |
|---|---|---|---|
| 1 | [Ler o diário](#publicacoes) | hoje | nenhuma publicação está sem destino |
| 2 | [Trazer o sistema que você já usa, ou o tribunal](#sistema) | 2 dias | a importação é gravada |
| 3 | [Trazer a sua planilha](#planilha) | 3 dias | ela é gravada |
| 4 | [Chamar a equipe](#equipe) | 4 dias | a primeira pessoa entra |
| 5 | [Escolher as IAs](#ias) | 7 dias | um assento está ocupado |

**Não se aplica a você?** Toque em “Já fiz”, ou diga à IA: “não uso outro sistema”. **Agora não dá?** Diga “agora não”: o prazo vai para daqui a 7 dias. **Outra pessoa vai cuidar?** Quando ela entrar no Prumo, diga: “passa a planilha para a Rita”.

<a id="publicacoes"></a>
## 1. Ler o diário

Diga à sua IA:

> Pega as publicações que chegaram.

Ela lê o diário pela sua OAB, pergunta quem é cliente e quem é a outra parte, e põe prazos e audiências na sua agenda. Confira cada data no processo antes de contar com ela. O site do CNJ recusou o servidor? É comum: a IA pede licença e lê pelo seu computador.

<a id="sistema"></a>
## 2. Trazer o sistema que você já usa, ou o tribunal

Você não precisa largar o que tem. Diga à sua IA:

> Traz os dados do (nome do sistema).

Ela prepara um pedido com o endereço do seu escritório dentro. Cole-o numa IA que usa navegador. Quem digita a senha é você, lá.

**A sua IA de sempre já usa navegador, ou você é da secretaria?** Cole nela o pedido abaixo. Ele não tem chave nenhuma: os dados chegam pela conexão que você já tem com o Prumo.

```text
Traga para o Prumo os clientes, processos e prazos que estão em: (nome ou endereço do sistema).
1. Abra o sistema no navegador. Pediu login? Eu digito a senha: ela não passa por esta conversa.
2. Lá, só leia. Não mude, não apague e não envie nada. Não abra intimação nem citação pendente: abrir pode começar o prazo. Apareceu bloqueio, captcha ou aviso de que robô não pode? Pare e me conte.
3. Procure antes “Exportar” ou “Relatórios”. Se não houver, leia as listas até o fim.
4. De cada item, só o que está escrito. O que falta fica em branco: não invente número, data nem nome.
5. Comece com 5 processos: mande em `importar`, do Prumo, com o nome do sistema em `sistema` e a tabela em `tabela`. Leia a resposta, corrija e só então mande todos. São mais de 200? Mande a planilha pelo link que `importar` dá.
6. No fim, diga: quantos havia lá, quantos entram, o que ficou de fora e por quê.
Nada entra antes de eu, ou o sócio, conferir e dar o ok.
```

**É o tribunal?** Troque o nome do sistema pelo endereço dele. Veja antes o que o site permite a um robô.

<a id="planilha"></a>
## 3. Trazer a sua planilha

**Já tem uma?** Mande como está, em Excel ou CSV. O Prumo entende os nomes das colunas e mostra tudo antes de gravar. Diga à sua IA “quero mandar a minha planilha”, e ela dá o link.

**Quer começar uma?** Baixe o [modelo em Excel](https://github.com/nailtongomes/software-juridico-agentico/raw/refs/heads/main/docs/primeiro-dia/modelo-prumo.xlsx). Uma linha por processo. Só o número e o cliente são necessários; o resto, se souber.

**Quer que uma IA preencha?** Abra o modelo nela e cole:

```text
Preencha esta planilha com os processos do meu escritório. Vou lhe dar o que tenho: listas, fotos, e-mails ou pastas.
Uma linha por processo. Só o que está escrito: o que falta ou não dá para ler fica em branco. Não invente número, data nem nome.
O número do processo vai completo, com 20 algarismos. Data em dia/mês/ano. “Lado do cliente” é ativo (autor) ou passivo (réu).
Não mude o nome das colunas. No fim, liste as linhas em que ficou em dúvida.
```

Os clientes estão na planilha, e ela sai da sua mão: use uma IA que não treine com as suas conversas.

<a id="equipe"></a>
## 4. Chamar a equipe

Diga à sua IA:

> Chama a Rita Luz, da secretaria, e-mail rita@exemplo.com.

Sai um link só dela, por e-mail. Quem abrir entra como ela: não encaminhe. Quando a Rita entrar, você é avisado e pode passar a ela os prazos 2 e 3. **A secretaria e a controladoria preparam; o ok final é de um sócio.**

<a id="ias"></a>
## 5. Escolher as IAs

Em Equipe › Agentes de IA há dois assentos: **Cadastro**, que completa vara, classe e parte contrária, e **Tribunal**, que olha os processos que ninguém confere há mais tempo. Escolha a IA, copie o recado e cole nela. Você confere o que ela manda.

## A IA perdeu a ligação?

Outra IA sua ainda está ligada, ou há outro sócio? Peça o convite pela tela Equipe. Senão, abra a página “Criar a conta” e preencha os mesmos dados. Nada é criado de novo: o link vai **só para o e-mail do seu cadastro**. Por isso, deixe um e-mail nele.
