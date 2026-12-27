# Porta `executor_tribunal/v1`

Para o sistema que protocola no tribunal (o Alfred ou outro). O Prumo não sabe quem está do outro lado
e não guarda senha nem certificado: isso fica no executor.

## Como liga

Na tela **Equipe**, o sócio dá um nome ao sistema e copia a chave, que aparece uma vez. A chave abre só
esta porta. Um executor por vez. Desligar é na mesma tela, e nada do que ele já fez se perde.

O executor **vem buscar**: não precisa de endereço público, e o Prumo não chama ninguém.

## Os pedidos

Base: `https://<seu Prumo>/v1/portas/executor_tribunal` · `Authorization: Bearer porta_…`

| Chamada | O que faz |
|---|---|
| `POST /reservar` | Entrega o próximo pedido, pelo prazo mais curto. `204`: nada na fila |
| `GET /em-andamento` | O que foi reservado e não terminou. Consulte ao ligar |
| `POST /pedidos/{id}/andamento` | `{"texto"}`: aparece para a pessoa |
| `POST /pedidos/{id}/falha` | `{"motivo", "nao_saiu"}` |
| `POST /pedidos/{id}/comprovante` | `{"link", "texto", "protocolado_em", "numero"}`, com a hora em ISO 8601 e fuso |

O que vem em `/reservar` (dados fictícios):

```json
{
  "id": "ptc_1a2b3c4d",
  "processo": {"numero": "0801234-75.2025.8.20.0001", "orgao": "3ª Vara Cível", "sistema": "PJe"},
  "descricao": "Contestação",
  "data_fatal": "2026-03-20",
  "assina": {"nome": "Nailton Gomes", "oab": "RN 1234"},
  "arquivos": [{"id": "doc_9z8y7x6w", "nome": "contestacao.pdf", "link": "https://drive.google.com/file/d/…", "papel": "peca"}],
  "pedido_em": "2026-03-18T14:02:11+00:00"
}
```

## Os arquivos ficam no Drive

O Prumo não guarda arquivos (R-198). O executor baixa cada PDF pelo `link`, com um acesso próprio que o escritório
dá a ele no Drive, de preferência só às pastas dos casos. Nunca com "qualquer pessoa com o link". Sem acesso, o Drive
costuma devolver a página de entrada em vez do arquivo: confira que o conteúdo começa com `%PDF-` antes de enviar.

O comprovante faz o caminho de volta: o executor salva na pasta do caso e devolve o `link`, com o `texto` que está
escrito nele.

## O que o executor precisa cumprir

1. **Nunca protocolar de novo por conta própria.** Reservou e caiu no meio: chame `falha` com
   `nao_saiu: false`. Uma pessoa confere no site.
2. **`nao_saiu: true` só com certeza.** Vale antes do envio (credencial recusada, processo não achado).
   Depois de clicar em enviar, não vale mais.
3. **Repetir a entrega do comprovante é seguro.** O mesmo link não duplica nada.
4. **O `texto` precisa trazer o número do processo.** Vazio, ou de outro processo, o link fica
   anotado, mas não encerra o prazo: a resposta vem com `situacao: "conferir"`.

Situações: `aguardando`, `em_andamento`, `conferir`, `protocolado`, `falhou`, `cancelado`.

Comece por [`exemplos/executor_tribunal.py`](../../exemplos/executor_tribunal.py): só falta escrever
como baixar do Drive e como conversar com o tribunal. O teste `test_executor_de_exemplo` cobra este contrato a cada mudança.
