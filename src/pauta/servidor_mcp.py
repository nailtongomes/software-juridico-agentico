"""MCP do Pauta: a porta de entrada da IA de cada pessoa do escritório.

Cada chamada traz o token da pessoa (Authorization: Bearer). A IA vê e faz exatamente o que a
pessoa vê e faz (R-41). As ferramentas não têm regra própria: chamam o caderno.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated, Any, TypeVar

import anyio
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from mcp.types import ToolAnnotations
from pydantic import Field

from pauta import agenda, caderno, contexto, markdown, pessoas, views
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import ErroPauta

INSTRUCOES = """\
Você está conectado ao Pauta, o caderno compartilhado do escritório de advocacia. Ele guarda \
clientes, casos, processos, prazos, publicações, agenda, tarefas, pedidos entre colegas e o \
conhecimento do escritório, como notas com campos, texto livre e vínculos.

Como trabalhar:
1. Comece cada conversa com `onde_estamos`: diz quem é a pessoa, o papel dela e o que está pendente.
2. Antes de registrar, use `buscar` para não duplicar (cliente, caso e processo costumam \
já existir).
3. Use `tipos` para ver os campos de um tipo. Pessoas da equipe podem ser indicadas por id, nome \
ou e-mail (`equipe` lista todos).
4. Para alterar, `ler` primeiro e passe a `versao` lida para `atualizar`.
5. Campos de estado protegidos (situação do prazo, destino da publicação, responsável) não mudam \
pelo `atualizar`: o servidor recusa e diz qual ferramenta usar. Não tente contornar.
6. Fale com a pessoa em português simples. Mostre ids só quando ajudar.
7. Se o servidor recusar algo, explique o motivo e siga o próximo passo indicado.

Pedidos comuns do dia a dia:
- "Me manda a agenda" / "abre minha semana": `gerar_view` com modelo "agenda". Entregue o link; \
no celular a pessoa arrasta, empurra de dia, transfere e copia o texto.
- "O cliente quer saber como está o caso": `contexto` com para="cliente" e escreva um resumo \
curto, em linguagem leiga, sem jargão nem informação interna.
- "Manda um link para o cliente subir os documentos": `gerar_view` com modelo "envio_documentos" \
e o cliente ou o caso. Os arquivos chegam como documentos e viram tarefa de conferência.
- Antes de trabalhar num caso, `contexto` (para="equipe") traz tudo numa chamada só.
"""

LEITURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ESCRITA = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
)

T = TypeVar("T")


def criar_mcp(banco: Path, cfg: Config) -> FastMCP:
    escritorio = cfg.escritorio
    mcp = FastMCP("pauta", instructions=INSTRUCOES)

    def ator() -> Ator:
        try:
            cabecalho = get_http_request().headers.get("authorization", "")
        except RuntimeError:
            raise ToolError("O MCP do Pauta só atende por HTTP, com o token.") from None
        token = cabecalho[7:].strip() if cabecalho.lower().startswith("bearer ") else None
        try:
            return pessoas.autenticar(banco, token, "ia")
        except ErroPauta as erro:
            raise ToolError(erro.como_texto()) from None

    async def rodar(funcao: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        quem = ator()
        try:
            return await anyio.to_thread.run_sync(partial(funcao, banco, quem, *args, **kwargs))
        except ErroPauta as erro:
            raise ToolError(erro.como_texto()) from None

    @mcp.tool(annotations=LEITURA)
    async def onde_estamos() -> str:
        """Primeira chamada de cada conversa: quem é a pessoa, papel, prazos, pedidos, tarefas,
        casos dela e o que os colegas mexeram por último."""
        dados = await rodar(caderno.onde_estamos)
        return markdown.onde_estamos(dados, escritorio)

    @mcp.tool(annotations=LEITURA)
    async def tipos(
        tipo: Annotated[str | None, Field(description="nome do tipo; vazio lista todos")] = None,
    ) -> str:
        """Tipos de nota do caderno e os campos de cada um (obrigatórios, opções, protegidos)."""
        ator()
        try:
            return markdown.tipos(tipo)
        except ErroPauta as erro:
            raise ToolError(erro.como_texto()) from None

    @mcp.tool(annotations=LEITURA)
    async def equipe() -> str:
        """Pessoas do escritório, com id e papel.

        Use para indicar responsável, dono ou destinatário."""
        return markdown.equipe(await rodar(caderno.equipe))

    @mcp.tool(annotations=LEITURA)
    async def buscar(
        texto: Annotated[
            str | None, Field(description="palavras a procurar (sem acento funciona)")
        ] = None,
        tipo: Annotated[str | None, Field(description="só notas deste tipo")] = None,
        caso: Annotated[str | None, Field(description="só notas deste caso (id)")] = None,
        filtros: Annotated[
            dict[str, Any] | None,
            Field(description='campo = valor, ex.: {"situacao": "ativo"}'),
        ] = None,
        limite: int = 20,
        pagina: int = 1,
    ) -> str:
        """Busca no caderno o que a pessoa pode ver: por texto, tipo, caso e campos."""
        resultado = await rodar(
            caderno.buscar,
            texto=texto,
            tipo=tipo,
            caso=caso,
            filtros=filtros,
            limite=limite,
            pagina=pagina,
        )
        return markdown.busca(resultado)

    @mcp.tool(annotations=LEITURA)
    async def ler(id: Annotated[str, Field(description="id da nota")]) -> str:
        """Uma nota completa: campos, texto, vínculos, quem cita a nota, histórico e versão."""
        return markdown.nota(await rodar(caderno.ler, id))

    @mcp.tool(annotations=ESCRITA)
    async def registrar(
        tipo: Annotated[str, Field(description="tipo da nota (veja `tipos`)")],
        campos: Annotated[
            dict[str, Any] | None, Field(description="campos do tipo, como objeto")
        ] = None,
        titulo: Annotated[
            str | None, Field(description="opcional: sem ele, o título sai dos campos")
        ] = None,
        corpo_md: Annotated[str, Field(description="texto livre em Markdown")] = "",
        visibilidade: Annotated[
            str, Field(description="'escritorio' (padrão) ou 'privado' (só você vê)")
        ] = "escritorio",
    ) -> dict[str, Any]:
        """Registra uma nota nova de qualquer tipo. Busque antes, para não duplicar."""
        return await rodar(
            caderno.registrar,
            tipo,
            campos=campos,
            titulo=titulo,
            corpo_md=corpo_md,
            visibilidade=visibilidade,
        )

    @mcp.tool(annotations=ESCRITA)
    async def atualizar(
        id: Annotated[str, Field(description="id da nota")],
        versao: Annotated[int, Field(description="a versão que você leu com `ler`")],
        campos: Annotated[
            dict[str, Any] | None,
            Field(description="só os campos que mudam; null remove o campo"),
        ] = None,
        titulo: str | None = None,
        corpo_md: Annotated[str | None, Field(description="substitui o texto inteiro")] = None,
        acrescentar_ao_corpo: Annotated[
            str | None, Field(description="acrescenta ao fim do texto, sem apagar")
        ] = None,
    ) -> dict[str, Any]:
        """Altera campos, título ou texto de uma nota. Não muda campos de estado protegidos."""
        return await rodar(
            caderno.atualizar,
            id,
            versao,
            campos=campos,
            titulo=titulo,
            corpo_md=corpo_md,
            acrescentar_ao_corpo=acrescentar_ao_corpo,
        )

    @mcp.tool(annotations=ESCRITA)
    async def vincular(
        origem: Annotated[str, Field(description="id da nota de origem")],
        destino: Annotated[str, Field(description="id da nota de destino")],
        rotulo: Annotated[
            str, Field(description="tipo de relação, ex.: fundamenta, mesmo_assunto")
        ] = "relacionado",
    ) -> dict[str, Any]:
        """Liga duas notas (ex.: uma tese a um caso). Aparece nos dois lados ao ler."""
        return await rodar(caderno.vincular, origem, destino, rotulo)

    @mcp.tool(annotations=LEITURA)
    async def contexto_do_caso(
        id: Annotated[str, Field(description="id do caso, do cliente ou de qualquer nota do caso")],
        para: Annotated[
            str,
            Field(
                description="'equipe' (tudo, para trabalhar) ou 'cliente' (só o que se pode "
                "contar ao cliente)"
            ),
        ] = "equipe",
    ) -> str:
        """Dossiê do caso numa chamada: situação, processos, com quem está, prazos, agenda,
        movimentações, tarefas, pedidos, valores e conhecimento ligado. Com para='cliente',
        traz só o que pode ir ao cliente; resuma em linguagem simples."""
        dados = await rodar(contexto.contexto, id, para)
        return markdown.contexto(dados)

    @mcp.tool(annotations=LEITURA)
    async def linha_do_tempo(
        id: Annotated[str, Field(description="id da nota ou do caso")],
        desde: Annotated[
            str | None, Field(description="só eventos a partir desta data (AAAA-MM-DD)")
        ] = None,
        limite: Annotated[int, Field(ge=1, le=200)] = 30,
    ) -> str:
        """O que aconteceu, quem fez e por onde (IA, tela, link). Num caso, inclui tudo dele."""
        dados = await rodar(contexto.linha_do_tempo, id, desde, limite)
        return markdown.linha_do_tempo(dados)

    @mcp.tool(name="agenda", annotations=LEITURA)
    async def ver_agenda(
        pessoa: Annotated[
            str | None,
            Field(description="'eu' (padrão), 'escritorio' ou nome/e-mail/id de alguém"),
        ] = None,
        inicio: Annotated[str | None, Field(description="primeiro dia (AAAA-MM-DD)")] = None,
        dias: Annotated[int, Field(ge=1, le=31)] = 7,
    ) -> str:
        """Compromissos e prazos do período, dia a dia. Para ver no celular, use `gerar_view`."""
        dados = await rodar(agenda.listar, pessoa, inicio, dias)
        return markdown.agenda(dados)

    @mcp.tool(annotations=ESCRITA)
    async def mover_compromisso(
        id: Annotated[str, Field(description="id do compromisso")],
        quando: Annotated[
            str | None, Field(description="novo dia e hora, AAAA-MM-DDTHH:MM")
        ] = None,
        dono: Annotated[
            str | None, Field(description="transferir para este advogado (nome, e-mail ou id)")
        ] = None,
    ) -> dict[str, Any]:
        """Remarca e/ou transfere um compromisso. Não cancela nem edita (R-96)."""
        return await rodar(agenda.mover, id, quando, dono)

    @mcp.tool(annotations=ESCRITA)
    async def gerar_view(
        modelo: Annotated[
            str,
            Field(
                description="'agenda' (agenda no celular, arrastar e reorganizar) ou "
                "'envio_documentos' (link para o cliente subir arquivos)"
            ),
        ],
        pessoa: Annotated[
            str | None,
            Field(description="agenda: 'eu' (padrão), 'escritorio' ou alguém da equipe"),
        ] = None,
        cliente_ou_caso: Annotated[
            str | None, Field(description="envio_documentos: id do cliente ou do caso")
        ] = None,
        pedido: Annotated[
            str | None,
            Field(description="envio_documentos: o que o cliente deve mandar, em uma frase"),
        ] = None,
        validade_horas: Annotated[
            int | None, Field(description="padrão: 24h (agenda) e 7 dias (envio)")
        ] = None,
    ) -> dict[str, Any]:
        """Gera um link para abrir no navegador do celular. Entregue o `url` à pessoa."""
        if modelo == "envio_documentos":
            parametros = {"caso": cliente_ou_caso, "pedido": pedido}
            horas = validade_horas or cfg.validade_envio_dias * 24
        else:
            parametros = {"pessoa": pessoa}
            horas = validade_horas or cfg.validade_view_horas
        parametros = {k: v for k, v in parametros.items() if v}
        return await rodar(views.gerar, modelo, parametros, horas, None, cfg.url_publica)

    return mcp
