# Entrada aberta: ligar a sua fonte de dados ao Prumo

Cada escritório lê os tribunais de um jeito: um robô próprio, uma extensão do navegador, um serviço pago, a IA da pessoa. O Prumo não entra em
tribunal nenhum e não guarda senha (D-150). Ele oferece uma porta só, igual para todos. Esta página basta para uma IA escrever o coletor.

## O caminho

1. Um sócio abre **Agentes de IA**, cria um agente e marca **Trazer do tribunal**. O endereço que aparece é a chave.
2. O coletor manda `POST {endereço}/dados`, em JSON.
3. O que chega cai em “Chegou” e no histórico dos casos. Nada vira prazo sem uma pessoa.

```json
{
  "sistema": "PJe TJRN",
  "assunto": "movimentacoes",
  "ensaio": true,
  "linhas": [
    {"processo": "0801234-56.2025.8.20.0001", "data": "2026-03-10T14:05", "texto": "Conclusos para decisão", "codigo": "98765"}
  ]
}
```

`GET {endereço}` devolve estas mesmas instruções, com o que aquele endereço pode receber.

## Os três assuntos

| Assunto | Campos (* obrigatório) | O que acontece | Por vez |
|---|---|---|---|
| `publicacoes` | `processo`*, `disponibilizada_em`*, `teor`*, `codigo`, `link` | entra em “Chegou”, com as opções de prazo, como as do diário. Só dos últimos 45 dias | 500 |
| `movimentacoes` | `processo`*, `data`*, `texto`*, `codigo` | vira histórico do caso. Se for citação ou intimação dos últimos 10 dias que não passou pelo diário, vira uma pergunta | 5.000 |
| `processos_novos` | `numero`*, `cliente`*, `classe`, `orgao`, `partes`, `ajuizado_em`, `sigiloso` | vira a pergunta “É nosso?”, a mesma do radar | 500 |

- **Datas:** `AAAA-MM-DD` ou `DD/MM/AAAA`, com a hora se houver. Com fuso (`…Z`), o Prumo converte para o horário de Brasília. Data futura é recusada.
- **`cliente`:** nome ou CPF/CNPJ de quem é réu, como no cadastro. Pelo documento não há homônimo.
- **`partes`:** texto, ou uma lista de `{"nome": "…", "polo": "A"}`.
- **`sistema`:** sempre igual para a mesma fonte. Publicação lida do DJEN: use `DJEN` e o `id` da comunicação em `codigo`, e ela não repete a que o Prumo já leu.

Cadastro de clientes, processos, prazos e outros entra pela mesma porta, com a permissão **Trazer dados**, e espera o ok de um sócio. Para tirar de outro sistema jurídico, a tela
“Trazer ou levar dados” já dá o pedido pronto, com o endereço (R-356), e a IA volta para trazer o que mudar. Andamento e publicação também entram em planilha ou CSV (R-360). A capa de um
processo salva do navegador (Ctrl+S) também, com ou sem tabela na página: `POST` como formulário, com `arquivo`, `sistema` e `assunto=processos`.

## A resposta

```json
{
  "assunto": "movimentacoes", "itens": 3, "novos": 1, "repetidos": 1, "para_conferir": 0,
  "fora": [{"quantos": 1, "motivo": "Este processo não está no Prumo.", "como": "Mande antes em `processos`…", "linhas": [3]}],
  "proximo_passo": "Leia `fora`, corrija o que der e diga à pessoa o que não entrou."
}
```

Um item torto não impede os outros. **Mostre `fora` à pessoa**: é a diferença entre “não há novidade” e “não consegui entregar”.

| Resposta | Quer dizer |
|---|---|
| 200 | recebido; leia `fora` |
| 403 | o endereço não recebe este assunto, ou foi desligado. Sem mensagem em JSON, foi a proteção contra robôs do servidor: mande um `User-Agent` com o nome do seu programa |
| 422 | o envio inteiro foi recusado: a mensagem diz o motivo |
| 429 | o limite do dia acabou (50 envios, até 500 se um sócio mudar), ou veio rápido demais |

## Mandar de novo não repete

Pode mandar os últimos dias inteiros a cada vez, que é mais seguro do que tentar adivinhar o que é novo.

- Com `codigo`, o mesmo ato da mesma fonte entra uma vez. Dois códigos diferentes são dois atos, ainda que o texto seja igual.
- Sem `codigo`, vale processo, dia e texto: dois atos iguais no mesmo dia viram um. Tem o código? Mande.
- Processo novo descartado por alguém não volta a perguntar.

## O que não entra

- **Senha, certificado, token, cookie.** Um campo com nome de credencial recusa o envio inteiro, e nada é guardado. A pessoa entra no tribunal no computador dela.
- **Campo que o assunto não conhece.** É recusado, para um erro de nome não passar calado.

## Captura contratada, de ponta a ponta

O Prumo não tem robô de tribunal. Quem não quer olhar processo por processo contrata a captura, ou põe uma IA com navegador, e ela entra por aqui. É o assento **Tribunal**:

1. Um sócio abre **Agentes de IA**, dá o assento Tribunal e passa o endereço a quem vai capturar.
2. **O que olhar.** `GET {endereço}` devolve até 10 processos, os que estão há mais tempo sem ninguém olhar. Olhou e avisou, os próximos aparecem.
3. **O que achou.** `POST {endereço}/dados`, com os assuntos acima.
4. **O que olhou, com ou sem novidade.** É o que faz a carteira ficar em dia:

```json
{"situacao": "feita", "recado": "", "processos": ["0801234-56.2025.8.20.0001"]}
```

vai em `POST {endereço}/visita`. A resposta diz quantos contaram (`olhados`), quais o Prumo não conhece (`nao_conheco`) e quantos faltam. Não conseguiu entrar: `"situacao": "parou"`, com o motivo em `recado`, e só os que chegou a olhar.

**Para demonstrar sem gravar:** mande `"ensaio": true` em `/dados`. A resposta é a mesma, e nada fica. Dá para mostrar ao escritório o que chegaria, com processos de verdade, antes de fechar negócio.

**Para continuar todo dia:** repita os passos 2 a 4 até a lista vir vazia. O limite é de 100 usos por dia. O endereço vale 30 dias, e um sócio renova com um toque. Se a captura sumir por mais de 10 dias com processo esperando, o Prumo avisa o sócio.

O processo cadastrado à mão, com número válido, busca sozinho o próprio passado no DJEN (R-495): a captura não precisa trazê-lo.

## Cuidados de quem escreve o coletor

- **Não abra intimação pendente.** No processo eletrônico, a consulta ao teor pode valer como intimação e começar o prazo (Lei 11.419/2006, art. 5º).
- Falhou no meio, caiu a sessão, mudou a tela: avise a pessoa. Coletor que falha calado é pior do que não ter coletor.
- Confira se o tribunal permite acesso automático, e vá devagar.

**Extensão ou página do tribunal.** O endereço aceita pedido de outra página (CORS). Mesmo assim, a proteção da página do tribunal (CSP) pode impedir a saída:
nesse caso, faça o envio no *service worker* da extensão, com o endereço do Prumo em `host_permissions`.

**Programa no computador.** A receita [`coletor`](../src/prumo/receitas/coletor.md) traz um script pronto que ensaia, divide em partes e mostra o que ficou de fora.
Serve para a saída de qualquer robô que já exista, em CSV ou JSON.
