"""MCP do Pauta: a porta de entrada da IA de cada pessoa do escritório.

Cada chamada traz o token da pessoa (Authorization: Bearer). A IA vê e faz exatamente o que a
pessoa vê e faz (R-41). As ferramentas não têm regra própria: chamam o caderno.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Literal, TypeVar

import anyio
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from mcp.types import ToolAnnotations
from pydantic import Field

from pauta import agenda, caderno, conexao, contexto, markdown, pessoas, views
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import ErroPauta

INSTRUCOES = """\
Você está no Pauta, o caderno compartilhado do escritório de advocacia: clientes, casos, \
processos, prazos, agenda, tarefas, pedidos entre colegas e conhecimento.

Como trabalhar:
1. Comece com `onde_estamos`: é a caixa de entrada da pessoa.
2. `buscar` antes de `registrar`, para não duplicar. `tipos` mostra os campos.
3. Pessoas podem ser indicadas por nome, e-mail ou id.
4. Para `atualizar`, leia antes com `ler` e passe a `versao`.
5. Se o servidor recusar, explique o motivo e siga o próximo passo. Não contorne.
6. A pessoa é advogada, não técnica: responda curto, em português simples, sem ids nem nomes de \
ferramenta. Repasse os `alertas` que voltarem.

A pessoa diz → você faz:
- "O que tem para mim?" → `onde_estamos`. Depois de contar as novidades, `marcar_visto`.
- "Me manda a agenda" / "me manda minha lista" → `gerar_view`; entregue o link.
- "Pede para a Carla…" → `registrar` tipo pedido (o_que, para, ate_quando, caso).
- "Responde que já fiz" → `responder_pedido`.
- "Passa o caso para a Carla" → `contexto_do_caso`, rascunhe a nota com `passar`, mostre e só \
confirme com o ok da pessoa.
- "Vou tirar férias" → `registrar` tipo ausencia (pessoa, inicio, fim, cobre).
- "Quem entende de…?" → `quem_sabe`.
- "O que o pessoal fez hoje?" → `linha_do_tempo` sem id, com `desde`.
- "O cliente quer saber do caso" → `contexto_do_caso` com para="cliente"; linguagem leiga.
- "Link para o cliente mandar documentos" → `gerar_view` "envio_documentos".
- Para avisar um colega dentro de uma nota ou comentário, escreva @Nome no texto.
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

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def onde_estamos() -> str:
        """Caixa de entrada da pessoa: pedidos, prazos, tarefas, agenda de hoje e novidades.
        Primeira chamada de cada conversa."""
        dados = await rodar(conexao.onde_estamos)
        return markdown.onde_estamos(dados, escritorio)

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def tipos(
        tipo: Annotated[str | None, Field(description="nome do tipo; vazio lista todos")] = None,
    ) -> str:
        """Tipos de nota do caderno e os campos de cada um (obrigatórios, opções, protegidos)."""
        ator()
        try:
            return markdown.tipos(tipo)
        except ErroPauta as erro:
            raise ToolError(erro.como_texto()) from None

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def equipe() -> str:
        """Pessoas do escritório, com id e papel.

        Use para indicar responsável, dono ou destinatário."""
        return markdown.equipe(await rodar(caderno.equipe))

    @mcp.tool(annotations=LEITURA, output_schema=None)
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

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def ler(id: Annotated[str, Field(description="id da nota")]) -> str:
        """Uma nota completa: campos, texto, vínculos, quem cita a nota, histórico e versão."""
        return markdown.nota(await rodar(caderno.ler, id))

    @mcp.tool(annotations=ESCRITA, output_schema=None)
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
            conexao.registrar,
            tipo,
            campos=campos,
            titulo=titulo,
            corpo_md=corpo_md,
            visibilidade=visibilidade,
        )

    @mcp.tool(annotations=ESCRITA, output_schema=None)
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

    @mcp.tool(annotations=ESCRITA, output_schema=None)
    async def vincular(
        origem: Annotated[str, Field(description="id da nota de origem")],
        destino: Annotated[str, Field(description="id da nota de destino")],
        rotulo: Annotated[
            str, Field(description="tipo de relação, ex.: fundamenta, mesmo_assunto")
        ] = "relacionado",
    ) -> dict[str, Any]:
        """Liga duas notas (ex.: uma tese a um caso). Aparece nos dois lados ao ler."""
        return await rodar(caderno.vincular, origem, destino, rotulo)

    @mcp.tool(annotations=LEITURA, output_schema=None)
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

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def linha_do_tempo(
        id: Annotated[
            str | None, Field(description="nota ou caso; vazio = o escritório inteiro")
        ] = None,
        desde: Annotated[str | None, Field(description="AAAA-MM-DD")] = None,
        pessoa: Annotated[str | None, Field(description="só o que esta pessoa fez")] = None,
        limite: Annotated[int, Field(ge=1, le=200)] = 30,
    ) -> str:
        """O que aconteceu, quem fez e por onde: numa nota, num caso ou no escritório."""
        dados = await rodar(contexto.linha_do_tempo, id, desde, limite, pessoa)
        return markdown.linha_do_tempo(dados)

    @mcp.tool(annotations=LEITURA, output_schema=None)
    async def quem_sabe(
        assunto: Annotated[str, Field(description="ex.: FIES, horas extras")],
    ) -> str:
        """Quem do escritório já trabalhou com um assunto, e em quê."""
        return markdown.quem_sabe(await rodar(conexao.quem_sabe, assunto))

    @mcp.tool(annotations=ESCRITA, output_schema=None)
    async def marcar_visto() -> dict[str, Any]:
        """Limpa as novidades da caixa, depois de contá-las à pessoa."""
        return await rodar(conexao.marcar_visto)

    @mcp.tool(annotations=ESCRITA, output_schema=None)
    async def responder_pedido(
        id: str,
        situacao: Literal["aceito", "atendido", "recusado", "cancelado"],
        resposta: Annotated[
            str | None, Field(description="obrigatória em atendido e recusado (motivo)")
        ] = None,
    ) -> dict[str, Any]:
        """Responde um pedido de colega, ou cancela um que a pessoa fez."""
        return await rodar(conexao.responder_pedido, id, situacao, resposta)

    @mcp.tool(annotations=ESCRITA, output_schema=None)
    async def passar(
        item: Annotated[str | None, Field(description="caso, prazo ou tarefa a passar")] = None,
        para: Annotated[str | None, Field(description="quem recebe")] = None,
        quadro: Annotated[str, Field(description="como está hoje")] = "",
        pendencias: str = "",
        riscos: Annotated[str, Field(description="ou 'nenhum'")] = "",
        proximos_passos: Annotated[str, Field(description="o que fazer primeiro")] = "",
        confirmar: Annotated[
            str | None, Field(description="id do rascunho, só com o ok da pessoa")
        ] = None,
        cancelar: Annotated[str | None, Field(description="id do rascunho")] = None,
    ) -> dict[str, Any]:
        """Passa caso, prazo ou tarefa a um colega. Primeiro cria o rascunho com a nota completa;
        só vale depois de `confirmar`. Com o caso vão os prazos, tarefas e compromissos abertos."""
        return await rodar(
            conexao.passar,
            item,
            para,
            quadro,
            pendencias,
            riscos,
            proximos_passos,
            confirmar,
            cancelar,
        )

    @mcp.tool(name="agenda", annotations=LEITURA, output_schema=None)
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

    @mcp.tool(annotations=ESCRITA, output_schema=None)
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

    @mcp.tool(annotations=ESCRITA, output_schema=None)
    async def gerar_view(
        modelo: Annotated[
            Literal["agenda", "caixa", "envio_documentos"],
            Field(
                description="agenda: ver e reorganizar; caixa: o que espera a pessoa (pessoal, "
                "não encaminhar); envio_documentos: para o cliente subir arquivos"
            ),
        ],
        pessoa: Annotated[
            str | None, Field(description="agenda: 'eu' (padrão), 'escritorio' ou alguém")
        ] = None,
        cliente_ou_caso: Annotated[str | None, Field(description="envio_documentos: id")] = None,
        pedido: Annotated[
            str | None, Field(description="envio_documentos: o que mandar, em uma frase")
        ] = None,
        validade_horas: Annotated[
            int | None, Field(description="padrão: 24h; envio, 7 dias")
        ] = None,
    ) -> dict[str, Any]:
        """Gera um link para abrir no celular. Entregue o `url` à pessoa."""
        if modelo == "envio_documentos":
            parametros = {"caso": cliente_ou_caso, "pedido": pedido}
            horas = validade_horas or cfg.validade_envio_dias * 24
        else:
            parametros = {"pessoa": pessoa} if modelo == "agenda" else {}
            horas = validade_horas or cfg.validade_view_horas
        parametros = {k: v for k, v in parametros.items() if v}
        return await rodar(views.gerar, modelo, parametros, horas, None, cfg.url_publica)

    return mcp
