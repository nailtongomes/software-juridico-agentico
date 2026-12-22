# Porta `executor_tribunal/v1`

Para o sistema que protocola no tribunal (o Alfred ou outro). O Pauta não sabe quem está do outro lado
e não guarda senha nem certificado: isso fica no executor.

## Como liga

Na tela **Equipe**, o sócio dá um nome ao sistema e copia a chave, que aparece uma vez. A chave abre só
esta porta. Um executor por vez. Desligar é na mesma tela, e nada do que ele já fez se perde.

O executor **vem buscar**: não precisa de endereço público, e o Pauta não chama ninguém.

## Os pedidos

Base: `https://<seu Pauta>/v1/portas/executor_tribunal` · `Authorization: Bearer porta_…`

| Chamada | O que faz |
|---|---|
| `POST /reservar` | Entrega o próximo pedido, pelo prazo mais curto. `204`: nada na fila |
| `GET /em-andamento` | O que foi reservado e não terminou. Consulte ao ligar |
| `GET /pedidos/{id}/arquivos/{arquivo}` | O PDF. Confira o `sha256` |
| `POST /pedidos/{id}/andamento` | `{"texto"}`: aparece para a pessoa |
| `POST /pedidos/{id}/falha` | `{"motivo", "nao_saiu"}` |
| `POST /pedidos/{id}/comprovante` | multipart: `arquivo`, `protocolado_em` (ISO 8601 com fuso), `numero` |

O que vem em `/reservar` (dados fictícios):

```json
{
  "id": "ptc_1a2b3c4d",
  "processo": {"numero": "0801234-56.2025.8.20.0001", "orgao": "3ª Vara Cível", "sistema": "PJe"},
  "descricao": "Contestação",
  "data_fatal": "2026-03-20",
  "assina": {"nome": "Bruno Costa", "oab": "RN 1234"},
  "arquivos": [{"id": "doc_9z8y7x6w", "nome": "contestacao.pdf", "sha256": "…", "tamanho": 48211, "papel": "peca"}],
  "pedido_em": "2026-03-18T14:02:11+00:00"
}
```

## O que o executor precisa cumprir

1. **Nunca protocolar de novo por conta própria.** Reservou e caiu no meio: chame `falha` com
   `nao_saiu: false`. Uma pessoa confere no site.
2. **`nao_saiu: true` só com certeza.** Vale antes do envio (credencial recusada, processo não achado).
   Depois de clicar em enviar, não vale mais.
3. **Repetir a entrega do comprovante é seguro.** O mesmo arquivo não duplica nada.
4. **O comprovante precisa ter o número do processo em texto.** Foto, ou recibo de outro processo, fica
   guardado, mas não encerra o prazo: a resposta vem com `situacao: "conferir"`.

Situações: `aguardando`, `em_andamento`, `conferir`, `protocolado`, `falhou`, `cancelado`.

Comece por [`exemplos/executor_tribunal.py`](../../exemplos/executor_tribunal.py): só falta escrever a
função que conversa com o tribunal. O teste `test_executor_de_exemplo` cobra este contrato a cada mudança.
