"""Rotas dos links do escritório, registradas em grupos na ordem de atendimento.

O link identifica o acesso em views.abrir. Os formulários validam a entrada e os serviços
aplicam as regras. A demonstração também usa os renderizadores de paginas_web e os contratos
de formularios_web importados aqui.
"""

import os
from functools import partial
from pathlib import Path
from typing import Annotated, Any, BinaryIO, Literal
from urllib.parse import quote

import anyio
from fastapi import APIRouter, Form, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask
from starlette.datastructures import UploadFile

from prumo import (
    a_decidir,
    agenda,
    agentes,
    arrumacao,
    caderno,
    calendario,
    captura,
    central_prazos,
    chamados,
    chegou,
    conexao,
    contas,
    convite_email,
    convites,
    correio,
    db,
    diario,
    documentos,
    escritorio,
    estacao,
    fechamento,
    fora,
    importacao,
    levar,
    mesa,
    meu_painel,
    noticias,
    oauth,
    organizacao,
    pedidos,
    pessoas,
    planilha,
    plano_prazo,
    protocolos,
    regras_plantao,
    relatorios,
    remessas,
    saida,
    trabalho,
    views,
    vitrine,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.falhas import so_le_texto
from prumo.formularios_web import (
    Ajuste,
    Arrumacao,
    AvisosPorEmail,
    CadernoLido,
    Chegada,
    Conclusao,
    Conexao,
    Conferencia,
    Contagem,
    Decisao,
    DeOutroSistema,
    Destino,
    Email,
    EmBloco,
    Engano,
    Entrega,
    Executor,
    Fonte,
    Funcao,
    JanelaLida,
    Liberacao,
    Lista,
    Mover,
    MudancaDoPainel,
    NaoLeu,
    Nivel,
    Nome,
    Noticia,
    ParaOutroSistema,
    PedidoAoPrumo,
    Pessoa,
    PlanoPessoal,
    Protocolo,
    QuemEntra,
    RegraPlantao,
    Reorganizar,
    Resposta,
    RespostaDaPendencia,
    RespostaDoDia,
    Saida,
    Talvez,
    Visto,
)
from prumo.paginas_web import CODIGO_FONTE as CODIGO_FONTE
from prumo.paginas_web import (
    _filtro,
    erro_html,
    renderizar_agenda,
    renderizar_arrumar,
    renderizar_caixa,
    renderizar_calendario,
    renderizar_chegou,
    renderizar_cliente,
    renderizar_comandos,
    renderizar_convite,
    renderizar_diario,
    renderizar_entrar,
    renderizar_envio,
    renderizar_envio_ok,
    renderizar_equipe,
    renderizar_fechar,
    renderizar_importacao,
    renderizar_inicio,
    renderizar_lista,
    renderizar_mais,
    renderizar_mesa,
    renderizar_noticias,
    renderizar_pendencias,
    renderizar_relatorio,
    renderizar_saida,
    renderizar_trabalho,
    telas,
)
from prumo.paginas_web import _semana_de as _semana_de
from prumo.paginas_web import _trecho_publico as _trecho_publico
from prumo.relogio import hoje

PASTA_ESTATICA = Path(__file__).parent / "estatico"


def zip_da_copia(arquivo: BinaryIO) -> StreamingResponse:
    """O pacote desce aos poucos e some do servidor (R-234)."""
    cabecalhos = {
        **SEM_CACHE,
        "Content-Disposition": f'attachment; filename="prumo-{hoje().isoformat()}.zip"',
        "Content-Length": str(os.fstat(arquivo.fileno()).st_size),
    }
    partes = iter(partial(arquivo.read, 256 * 1024), b"")
    return StreamingResponse(
        partes,
        media_type="application/zip",
        headers=cabecalhos,
        background=BackgroundTask(arquivo.close),
    )


# o link que é só da pessoa: caixa, o que chegou, a agenda dela e, para sócio, a importação
# só diz por qual endereço este aparelho entra; quem dá o acesso é o link que ele guarda (R-282)
ENTRADA = "prumo_entrada"
PESSOAL = ("caixa", "chegou", "pendencias", "importacao", "painel")
DA_AGENDA = ("agenda", *PESSOAL)
DO_DIARIO = ("diario", *PESSOAL)
SEM_CACHE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
# telas que dão acesso não abrem dentro de outro site
DE_ACESSO = {**SEM_CACHE, "Content-Security-Policy": "frame-ancestors 'none'"}


async def _corpo(request: Request, demais: str) -> bytes:
    """Lê o corpo sem deixar passar do limite de um arquivo."""
    partes, tamanho = [], 0
    async for parte in request.stream():
        tamanho += len(parte)
        if tamanho > planilha.MAX_ARQUIVO:
            raise Invalido(demais, "Divida em partes.")
        partes.append(parte)
    return b"".join(partes)


async def _lido[M: BaseModel](request: Request, modelo: type[M]) -> M:
    corpo = await _corpo(request, "São publicações demais de uma vez.")
    try:
        return modelo.model_validate_json(corpo)
    except ValueError:
        raise Invalido("Não entendi o que chegou.", "Baixe o programa de novo.") from None


def _abas(token: str, ator: Ator) -> dict[str, Any]:
    return {
        "caixa": f"/v/{token}/caixa",
        "chegou": f"/v/{token}/chegou",
        "pendencias": f"/v/{token}/pendencias",
        "agenda": f"/v/{token}",
        "mais": f"/v/{token}/mais",
        "so_mostra": ator.escopo != "total",  # veio de uma IA que não decide (R-271)
    }


def pagina_prazos(
    banco: Path, ator: Ator, base: str, escritorio: str, request: Request
) -> HTMLResponse:
    q = request.query_params
    dados = central_prazos.opcoes(
        banco, ator, *(q.get(k, "") for k in ("origem", "caso", "processo", "cliente"))
    )
    html = telas.get_template("prazos.html").render(
        **dados, base=base, escritorio=escritorio, estatico="/estatico", hoje=hoje().isoformat()
    )
    return HTMLResponse(html, headers=SEM_CACHE)


def banco(request: Request) -> Path:
    return request.app.state.banco


def rotas_web(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)
    _rotas_mesa(r, cfg)
    _rotas_agenda(r, cfg)
    _rotas_entradas(r, cfg)
    _rotas_decisoes(r, cfg)
    _rotas_entregas(r, cfg)
    _rotas_acesso(r, cfg)
    _rotas_diario(r, cfg)
    _rotas_equipe(r, cfg)
    return r


def _rotas_mesa(r: APIRouter, cfg: Config) -> None:
    @r.get("/", response_class=HTMLResponse)
    def inicio(request: Request) -> Response:
        if so_le_texto(request):
            return PlainTextResponse(request.app.state.guia_da_ia(), headers={"Vary": "Accept"})
        if token := request.cookies.get(ENTRADA):
            try:
                views.abrir(banco(request), token, "caixa")
                return RedirectResponse(f"/v/{token}/caixa", 303, headers=SEM_CACHE)
            except ErroPrumo:  # venceu ou foi cancelado: a página comum diz como entrar
                r = HTMLResponse(renderizar_inicio(cfg.escritorio, []), headers=SEM_CACHE)
                r.delete_cookie(ENTRADA)
                return r
        gente = vitrine.equipe() if cfg.demo else []
        return HTMLResponse(renderizar_inicio(cfg.escritorio, gente), headers=SEM_CACHE)

    @r.get("/v/{token}", response_class=HTMLResponse)
    def ver_agenda(
        request: Request, token: str, pessoa: str | None = None, inicio: str | None = None
    ) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, *DA_AGENDA)
            html = renderizar_agenda(
                banco(request),
                ator,
                cfg.escritorio,
                base=f"/v/{token}",
                pessoa=pessoa or params.get("pessoa"),
                inicio=inicio,
                abas=_abas(token, ator) if params["_modelo"] in PESSOAL else None,
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/estacao")
    def indice(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(
            estacao.ler(banco(request), ator, cfg.diario_tribunais), headers=SEM_CACHE
        )

    @r.get("/v/{token}/estacao/{nota}/leitores")
    def leitores(request: Request, token: str, nota: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(estacao.leitores(banco(request), ator, nota), headers=SEM_CACHE)

    @r.post("/v/{token}/estacao")
    def agir(request: Request, token: str, corpo: estacao.Acao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return estacao.agir(banco(request), ator, corpo)

    @r.get("/v/{token}/prazos")
    def prazos(request: Request, token: str) -> HTMLResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return pagina_prazos(banco(request), ator, f"/v/{token}", cfg.escritorio, request)

    @r.post("/v/{token}/prazos")
    def organizar(request: Request, token: str, corpo: central_prazos.Pedido) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return central_prazos.executar(banco(request), ator, corpo)

    @r.get("/v/{token}/painel", response_class=HTMLResponse)
    def ver_mesa(request: Request, token: str, ver: str = "") -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_mesa(banco(request), ator, cfg.escritorio, f"/v/{token}", ver)
            views.anotar_abertura(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/item/{nota_id}")
    def ver_item(request: Request, token: str, nota_id: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(mesa.ao_lado(banco(request), ator, nota_id), headers=SEM_CACHE)

    @r.get("/v/{token}/caixa", response_class=HTMLResponse)
    def ver_caixa(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_caixa(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                _abas(token, ator),
                buscar=f"/diario/{token}",
                foco=request.query_params.get("conferir", ""),
            )
            views.anotar_abertura(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/mais", response_class=HTMLResponse)
    def ver_mais(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_mais(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                _abas(token, ator),
                arrumar=f"/arrumar/{token}",
                rede=f"/v/{token}/rede" if cfg.mestre else None,
                entrada=views.entrada(banco(request), token, ator),
                endereco=cfg.url_publica.rstrip("/").split("://")[-1],
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/comandos", response_class=HTMLResponse)
    def ver_comandos(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_comandos(ator, cfg.escritorio, f"/v/{token}", _abas(token, ator))
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/lista", response_class=HTMLResponse)
    def ver_lista(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_lista(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                dict(request.query_params),
                _abas(token, ator),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    def planilha_csv(dados: bytes, nome: str) -> Response:
        onde = f'attachment; filename="{nome}"'
        cabecalhos = {**SEM_CACHE, "Content-Disposition": onde}
        return Response(dados, media_type="text/csv; charset=utf-8", headers=cabecalhos)

    @r.get("/v/{token}/lista.csv")
    def baixar_lista(request: Request, token: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            f = _filtro(dict(request.query_params))
            dados = relatorios.planilha_da_lista(banco(request), ator, f)
        except ErroPrumo as erro:
            return erro_html(erro)
        return planilha_csv(dados, f"{f['tipo']}.csv")

    @r.get("/v/{token}/relatorio", response_class=HTMLResponse)
    def ver_relatorio(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_relatorio(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                dict(request.query_params),
                _abas(token, ator),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/relatorio.csv")
    def baixar_relatorio(request: Request, token: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            q = {k: v for k, v in request.query_params.items() if k in relatorios.CAMPOS}
            r = relatorios.montar(banco(request), ator, q)
        except ErroPrumo as erro:
            return erro_html(erro)
        return planilha_csv(relatorios.planilha(r), relatorios.nome_do_arquivo(r))


def _rotas_agenda(r: APIRouter, cfg: Config) -> None:
    @r.post("/v/{token}/painel")
    def mudar_painel(request: Request, token: str, corpo: MudancaDoPainel) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return meu_painel.mudar(banco(request), ator, corpo.mudar)

    @r.post("/v/{token}/cancelar")
    def cancelar_link(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return views.cancelar(banco(request), ator)

    @r.post("/v/{token}/manter")
    def manter_aberto(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        novo = views.manter(banco(request), token, ator)
        r = JSONResponse({"ir": novo["caminho"], "mensagem": "Pronto: este aparelho entra direto."})
        r.set_cookie(
            ENTRADA,
            novo["caminho"].split("/")[2],
            max_age=int(views.FIXA_AO_TODO.total_seconds()),
            httponly=True,
            secure=cfg.url_publica.startswith("https://"),
            samesite="lax",
        )
        return r

    @r.post("/v/{token}/sair")
    def sair_do_aparelho(request: Request, token: str) -> JSONResponse:
        views.abrir(banco(request), token, *PESSOAL)
        views.sair(banco(request), token)
        r = JSONResponse({"mensagem": "Este aparelho não entra mais direto."})
        r.delete_cookie(ENTRADA)
        return r

    # ---- a agenda no calendário do celular (R-145)

    @r.post("/v/{token}/calendario")
    def assinar_calendario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return {"ir": calendario.criar(banco(request), ator)["caminho"]}

    @r.get("/calendario/{token}", response_class=HTMLResponse)
    def ver_calendario(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "calendario")
        except ErroPrumo as erro:
            return erro_html(erro)
        base = f"/calendario/{token}"
        html = renderizar_calendario(ator, cfg.escritorio, base, cfg.url_publica.rstrip("/") + base)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/calendario/{token}/agenda.ics")
    def feed_do_calendario(request: Request, token: str) -> Response:
        ator, _ = views.abrir(banco(request), token, "calendario")
        return Response(
            calendario.feed(banco(request), ator),
            media_type="text/calendar; charset=utf-8",
            headers=SEM_CACHE,
        )

    @r.post("/calendario/{token}/trocar")
    def trocar_calendario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "calendario")
        return {"ir": calendario.trocar(banco(request), ator)["caminho"]}

    @r.post("/v/{token}/responder")
    def responder(request: Request, token: str, corpo: Resposta) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return pedidos.responder(
            banco(request), ator, corpo.id, corpo.situacao, corpo.resposta, corpo.link
        )

    @r.post("/v/{token}/tarefa")
    def tarefa(request: Request, token: str, corpo: Conclusao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return conexao.concluir_tarefa(banco(request), ator, corpo.id, corpo.feito)

    @r.post("/v/{token}/passagem")
    def passagem(request: Request, token: str, corpo: Decisao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        acao = "confirmar" if corpo.confirmar else "cancelar"
        return conexao.passar(banco(request), ator, **{acao: corpo.id})

    @r.post("/v/{token}/visto")
    def visto(request: Request, token: str, corpo: Visto) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return conexao.marcar_visto(banco(request), ator, corpo.ate)

    @r.post("/v/{token}/mover")
    def mover(request: Request, token: str, corpo: Mover) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DA_AGENDA)
        return agenda.mover(banco(request), ator, corpo.id, quando=corpo.quando, dono=corpo.dono)

    @r.post("/v/{token}/reorganizar")
    def reorganizar(request: Request, token: str, corpo: Reorganizar) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DA_AGENDA)
        return agenda.reorganizar(banco(request), ator, corpo.data, corpo.ordem)


def _rotas_entradas(r: APIRouter, cfg: Config) -> None:
    @r.get("/v/{token}/chegou", response_class=HTMLResponse)
    def ver_chegou(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_chegou(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/chegou")
    def guardar_que_chegou(request: Request, token: str, corpo: Chegada) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.guardar(banco(request), ator, corpo.resumo, corpo.de, corpo.link)

    @r.post("/v/{token}/regra-plantao/{publicacao}")
    def regra_plantao(
        request: Request, token: str, publicacao: str, corpo: RegraPlantao
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return regras_plantao.mudar(banco(request), ator, publicacao, **corpo.model_dump())

    @r.post("/v/{token}/triar")
    def triar(request: Request, token: str, corpo: Destino) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.triar(
            banco(request),
            ator,
            corpo.id,
            corpo.destino,
            corpo.campos,
            corpo.motivo,
            corpo.simular,
            versao=corpo.versao,
            fila="pendentes",
        )

    @r.post("/v/{token}/validar")
    def validar(request: Request, token: str, corpo: EmBloco) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        vistas = {x.id: x.data for x in corpo.itens if x.data}
        ids = [x.id for x in corpo.itens]
        quem = {x.id: x.quem for x in corpo.itens if x.quem}
        versoes = {x.id: x.versao for x in corpo.itens if x.versao is not None}
        return chegou.validar(
            banco(request), ator, ids, corpo.destino, "", vistas, quem=quem, versoes=versoes or None
        )

    @r.post("/v/{token}/contar")
    def contar(request: Request, token: str, corpo: Contagem) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.contar(banco(request), ator, corpo.id, corpo.campos)

    # ---- importação de outro sistema (quem pode o quê, o serviço confere)

    @r.get("/v/{token}/importar", response_class=HTMLResponse)
    @r.get("/v/{token}/importar/{importacao_id}", response_class=HTMLResponse)
    def ver_importacao(
        request: Request, token: str, importacao_id: str | None = None
    ) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            v = f"/v/{token}"
            html = renderizar_importacao(
                banco(request),
                ator,
                cfg.escritorio,
                f"{v}/importar",
                importacao_id,
                voltar=f"{v}/importar" if importacao_id else f"{v}/caixa",
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/importar")
    async def trazer_arquivo(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        form = await request.form(max_files=2, max_part_size=planilha.MAX_ARQUIVO)
        f = form.get("arquivo")
        if not isinstance(f, UploadFile) or not f.filename:
            raise Invalido("Nenhum arquivo enviado.", "Escolha a planilha.")
        d = await anyio.to_thread.run_sync(
            partial(
                importacao.trazer,
                banco(request),
                ator,
                str(form.get("sistema") or ""),
                planilha.Planilha(f.filename, f.file),
                str(form.get("assunto") or "") or None,
            )
        )
        return {"id": d["id"], "ir": f"/v/{token}/importar/{d['id']}", "mensagem": "Li o arquivo."}

    @r.post("/v/{token}/importar/pedido")
    def pedir_a_uma_ia(request: Request, token: str, corpo: DeOutroSistema) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.trazer_de(banco(request), ator, corpo.sistema, cfg.escritorio, cfg.url_publica)
        return JSONResponse({"recado": d["recado"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/levar")
    def pedir_para_levar(request: Request, token: str, corpo: ParaOutroSistema) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.levar_para(
            banco(request), ator, corpo.sistema, corpo.cliente, cfg.escritorio, cfg.url_publica
        )
        return JSONResponse({"recado": d["recado"], "cliente": d["cliente"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/copia")
    def pedir_a_copia(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.copiar_para(banco(request), ator, cfg.escritorio, cfg.url_publica)
        return JSONResponse({"recado": d["recado"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/parar")
    def parar_de_acompanhar(request: Request, token: str, corpo: Fonte) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return agentes.parar_de_acompanhar(banco(request), ator, corpo.ia)

    @r.post("/v/{token}/importar/reabrir")
    def reabrir(request: Request, token: str, corpo: Fonte) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return agentes.reabrir(banco(request), ator, corpo.ia)

    @r.post("/v/{token}/importar/gravar-prontos")
    def gravar_prontos(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return importacao.gravar_prontos(banco(request), ator)

    @r.post("/v/{token}/importar/lista")
    def colar_lista(request: Request, token: str, corpo: Lista) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = importacao.colar(banco(request), ator, corpo.texto)
        return {"id": d["id"], "ir": f"/v/{token}/importar/{d['id']}", "mensagem": "Li a lista."}

    @r.post("/v/{token}/importar/{importacao_id}/ajustar")
    def ajustar_importacao(
        request: Request, token: str, importacao_id: str, corpo: Ajuste
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        importacao.ajustar(banco(request), ator, importacao_id, corpo.mapa, corpo.ajustes)
        return {"mensagem": "Conferi de novo com as suas escolhas."}

    @r.post("/v/{token}/importar/{importacao_id}/{acao}")
    def concluir_importacao(
        request: Request,
        token: str,
        importacao_id: str,
        acao: Literal["gravar", "desfazer", "descartar"],
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        r = getattr(importacao, acao)(banco(request), ator, importacao_id)
        return {"mensagem": r["mensagem"]}


def _rotas_decisoes(r: APIRouter, cfg: Config) -> None:
    @r.post("/v/{token}/conferir")
    def conferir(request: Request, token: str, corpo: Conferencia) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return trabalho.conferir(banco(request), ator, corpo.id, corpo.certo, corpo.motivo)

    @r.get("/v/{token}/noticias", response_class=HTMLResponse)
    def ver_noticias(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_noticias(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/noticia")
    def noticia(request: Request, token: str, corpo: Noticia) -> dict[str, Any]:
        b = banco(request)
        ator, _ = views.abrir(b, token, *PESSOAL)
        if corpo.acao == "aprovar":
            return noticias.aprovar(b, ator, corpo.id, corpo.texto, corpo.falta, cfg.url_publica)
        if corpo.acao == "devolver":
            return trabalho.conferir(b, ator, corpo.id, False, corpo.motivo)
        if corpo.acao == "preparar":
            return noticias.recado(b, ator, corpo.id, cfg.url_publica)
        if corpo.acao == "mandei":
            return noticias.mandei(b, ator, corpo.id)
        campos = {"cliente": corpo.cliente, "texto": corpo.texto.strip()}
        return caderno.registrar(b, ator, "noticia", campos)

    @r.get("/v/{token}/fechar", response_class=HTMLResponse)
    def ver_fechar(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_fechar(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/fechar")
    def fechar(request: Request, token: str, corpo: RespostaDoDia) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fechamento.responder(banco(request), ator, corpo.id, corpo.resposta, corpo.motivo)

    casa = {"repo": cfg.chamados_repo, "escritorio": cfg.escritorio, "destino": cfg.mestre}

    @r.get("/v/{token}/pendencias", response_class=HTMLResponse)
    def ver_pendencias(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_pendencias(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator), casa
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/pendencias")
    def responder_pendencia(
        request: Request, token: str, corpo: RespostaDaPendencia
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        r = a_decidir.responder(
            banco(request),
            ator,
            corpo.id,
            corpo.resposta,
            por_onde=token,
            token=cfg.chamados_token,
            **casa,
        )
        if "pedido" not in r:
            return r
        pedido = r["pedido"]
        if not pedido["enviado"] and not pedido["url"]:
            raise Conflito(f"Não saiu: {pedido['erro']}.", "Ficou guardado. Tente daqui a pouco.")
        falta = {} if pedido["enviado"] else {"link": pedido["url"]}
        return {"mensagem": "Enviado. A resposta aparece aqui.", **falta}

    @r.post("/v/{token}/pedir")
    def pedir_ao_prumo(request: Request, token: str, corpo: PedidoAoPrumo) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chamados.pedir(banco(request), ator, {"tipo": corpo.tipo}, corpo.texto, **casa)

    # ---- avisos por e-mail: liga na lista e confirma pelo link que chegou

    @r.post("/v/{token}/avisos")
    def ligar_avisos(request: Request, token: str, corpo: AvisosPorEmail) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return correio.configurar(
            banco(request), ator, cfg, corpo.email, corpo.quando, corpo.resumo
        )

    def pagina_de_confirmar(d: dict[str, Any]) -> HTMLResponse:
        html = telas.get_template("confirmar_email.html").render(
            d=d, escritorio=cfg.escritorio, estatico="/estatico"
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/avisos/{codigo}", response_class=HTMLResponse)
    def ver_confirmacao(request: Request, codigo: str) -> HTMLResponse:
        try:
            return pagina_de_confirmar(correio.ver_codigo(banco(request), codigo))
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/avisos/{codigo}", response_class=HTMLResponse)
    def confirmar_email(request: Request, codigo: str) -> HTMLResponse:
        try:
            return pagina_de_confirmar(correio.confirmar(banco(request), codigo))
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/cliente/{token}", response_class=HTMLResponse)
    def ver_cliente(request: Request, token: str, recebido: str = "") -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "cliente")
            pagina = noticias.pagina(banco(request), ator, params["cliente"])
            expira = views.expira_em(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        aviso = "Recebido. O escritório foi avisado." if recebido == "1" else ""
        html = renderizar_cliente(pagina, cfg.escritorio, f"/cliente/{token}", expira, aviso)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/cliente/{token}")
    def do_cliente(
        request: Request,
        token: str,
        recado: Annotated[str, Form()] = "",
        mandou: Annotated[str, Form()] = "",
        link: Annotated[str, Form()] = "",
    ) -> Response:
        try:
            ator, params = views.abrir(banco(request), token, "cliente")
            noticias.recado_do_cliente(
                banco(request), ator, params["cliente"], recado, bool(mandou), link
            )
            views.contar_uso(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        # recarregar a página depois de enviar não manda de novo
        return RedirectResponse(f"/cliente/{token}?recebido=1", status_code=303)


def _rotas_entregas(r: APIRouter, cfg: Config) -> None:
    # ---- levar a outra IA (R-423): o recado para copiar

    @r.post("/v/{token}/fora")
    def levar_o_que_e_meu(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fora.levar(banco(request), ator, "", cfg.url_publica)

    @r.post("/v/{token}/trabalho/{nota_id}/planejar")
    def planejar_pela_caixa(
        request: Request, token: str, nota_id: str, corpo: PlanoPessoal
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return plano_prazo.pessoal(banco(request), ator, nota_id, corpo.etapas, corpo.confirmar)

    @r.post("/v/{token}/trabalho/{nota_id}/fora")
    def levar_da_caixa(request: Request, token: str, nota_id: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fora.levar(banco(request), ator, nota_id, cfg.url_publica)

    @r.post("/trabalho/{token}/fora")
    def levar_do_link(request: Request, token: str) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return fora.levar(banco(request), ator, p["trabalho"], cfg.url_publica)

    # ---- um trabalho: pela caixa (qualquer um que a pessoa veja) ou por link próprio (só ele)

    def pagina(request: Request, ator: Ator, nota_id: str, base: str, arquivos: str, voltar=None):
        ficha = trabalho.ficha(banco(request), ator, nota_id)
        porta = protocolos.para_tela(banco(request), ator, nota_id)
        html = renderizar_trabalho(
            ficha, ator, cfg.escritorio, base, arquivos, voltar, protocolo=porta
        )
        return HTMLResponse(html, headers=SEM_CACHE)

    def baixar(request: Request, ator: Ator, doc_id: str) -> Response:
        conteudo, nome = trabalho.word(banco(request), ator, doc_id, cfg.modelo_peca)
        return Response(
            conteudo.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                **SEM_CACHE,
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(nome)}",
            },
        )

    def receber_entrega(
        request: Request, ator: Ator, nota_id: str, corpo: Entrega
    ) -> dict[str, Any]:
        if corpo.link.strip() and corpo.rascunho:
            trabalho.pegar(banco(request), ator, nota_id, corpo.link.strip())
            return {"mensagem": "Anotado. A equipe já vê onde a minuta está."}
        return trabalho.entregar(
            banco(request),
            ator,
            nota_id,
            comprovante=corpo.comprovante,
            link=corpo.link,
            texto=corpo.texto,
            recado=corpo.recado,
            protocolado_em=corpo.protocolado_em or None,
            modelo_peca=cfg.modelo_peca,
        )

    def engano(request: Request, ator: Ator, nota_id: str, doc_id: str) -> dict[str, Any]:
        ficha = trabalho.ficha(banco(request), ator, nota_id)
        if doc_id not in {e["id"] for e in ficha["entregas"] if e["papel"] == "comprovante"}:
            raise NaoEncontrado("Este comprovante não é deste trabalho.")
        return trabalho.conferir(banco(request), ator, doc_id, False, "Enviado por engano.")

    def protocolar(request: Request, ator: Ator, nota_id: str, corpo: Protocolo) -> dict[str, Any]:
        if corpo.desistir:
            return protocolos.resolver(banco(request), ator, nota_id)
        return protocolos.pedir(banco(request), ator, nota_id, corpo.anexos, corpo.confirmar)

    @r.post("/v/{token}/trabalho/{nota_id}/protocolar")
    def protocolar_da_caixa(
        request: Request, token: str, nota_id: str, corpo: Protocolo
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return protocolar(request, ator, nota_id, corpo)

    @r.post("/trabalho/{token}/protocolar")
    def protocolar_do_link(request: Request, token: str, corpo: Protocolo) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return protocolar(request, ator, p["trabalho"], corpo)

    @r.get("/v/{token}/trabalho/{nota_id}", response_class=HTMLResponse)
    def ver_trabalho_da_caixa(request: Request, token: str, nota_id: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            v = f"/v/{token}"
            return pagina(
                request, ator, nota_id, f"{v}/trabalho/{nota_id}", f"{v}/arquivo", f"{v}/caixa"
            )
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/v/{token}/trabalho/{nota_id}")
    def entregar_pela_caixa(
        request: Request, token: str, nota_id: str, corpo: Entrega
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return receber_entrega(request, ator, nota_id, corpo)

    @r.post("/v/{token}/trabalho/{nota_id}/engano")
    def engano_da_caixa(
        request: Request, token: str, nota_id: str, corpo: Engano
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return engano(request, ator, nota_id, corpo.id)

    @r.get("/v/{token}/arquivo/{doc_id}")
    def baixar_da_caixa(request: Request, token: str, doc_id: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            return baixar(request, ator, doc_id)
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/trabalho/{token}", response_class=HTMLResponse)
    def ver_trabalho(request: Request, token: str) -> HTMLResponse:
        try:
            ator, p = views.abrir(banco(request), token, "trabalho")
            t = f"/trabalho/{token}"
            return pagina(request, ator, p["trabalho"], t, f"{t}/arquivo")
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/trabalho/{token}")
    def entregar(request: Request, token: str, corpo: Entrega) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        resultado = receber_entrega(request, ator, p["trabalho"], corpo)
        views.contar_uso(banco(request), token)
        return resultado

    @r.post("/trabalho/{token}/engano")
    def engano_do_link(request: Request, token: str, corpo: Engano) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return engano(request, ator, p["trabalho"], corpo.id)

    @r.get("/trabalho/{token}/arquivo/{doc_id}")
    def baixar_do_trabalho(request: Request, token: str, doc_id: str) -> Response:
        try:
            ator, p = views.abrir(banco(request), token, "trabalho")
            ficha = trabalho.ficha(banco(request), ator, p["trabalho"])
            if doc_id not in {x["id"] for x in [*ficha["entregas"], *ficha["arquivos"]]}:
                raise NaoEncontrado("Este arquivo não faz parte deste trabalho.")
            return baixar(request, ator, doc_id)
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/arquivo/{token}")
    def baixar_por_link(request: Request, token: str) -> Response:
        try:
            ator, p = views.abrir(banco(request), token, "arquivo")
            resposta = baixar(request, ator, p["documento"])
            views.contar_uso(banco(request), token)
            return resposta
        except ErroPrumo as erro:
            return JSONResponse(erro.como_dict(), status_code=erro.status_http)

    @r.get("/enviar/{token}", response_class=HTMLResponse)
    def ver_envio(request: Request, token: str) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            pagina = documentos.pagina(banco(request), ator, params)
            expira = views.expira_em(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_envio(pagina, ator.nome, cfg.escritorio, f"/enviar/{token}", expira)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/enviar/{token}", response_class=HTMLResponse)
    def enviar(
        request: Request,
        token: str,
        nome: Annotated[str, Form()] = "",
        o_que: Annotated[str, Form()] = "",
        link: Annotated[str, Form()] = "",
        veio: Annotated[list[str] | None, Form()] = None,
    ) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            resultado = documentos.receber(banco(request), ator, params, nome, o_que, link, veio)
            views.contar_uso(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_envio_ok(cfg.escritorio, resultado["mensagem"])
        return HTMLResponse(html, headers=SEM_CACHE)

    # ---- primeiro acesso: convite, login da IA e equipe


def _rotas_acesso(r: APIRouter, cfg: Config) -> None:
    @r.get("/convite/{token}", response_class=HTMLResponse)
    def ver_convite(request: Request, token: str, nova: bool = False) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "convite")
        except ErroPrumo as erro:
            return erro_html(erro)
        with db.leitura(banco(request)) as con:
            ve_tudo = pessoas.ve_tudo(con, ator.pessoa_id)
        html = renderizar_convite(
            ator,
            cfg.escritorio,
            f"/convite/{token}",
            f"{cfg.url_publica.rstrip('/')}/mcp",
            params.get("por", ""),
            ve_tudo=ve_tudo,
            nova=nova,
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/convite/{token}/abrir")
    def entrar_na_web(request: Request, token: str) -> Response:
        try:
            caminho = convites.entrar_na_web(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        return RedirectResponse(caminho, status_code=303, headers=DE_ACESSO)

    @r.get("/volta/{token}", response_class=HTMLResponse)
    def ver_volta(request: Request, token: str) -> HTMLResponse:
        """Do e-mail antigo. Abrir não faz nada: o leitor de e-mail abre sozinho (R-391)."""
        try:
            d = convites.ver_volta(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = telas.get_template("volta.html").render(
            **d, escritorio=cfg.escritorio, estatico="/estatico"
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/volta/{token}")
    def nao_fui_eu(request: Request, token: str) -> Response:
        try:
            d = convites.voltar(banco(request), token, cfg.escritorio, cfg.url_publica)
        except ErroPrumo as erro:
            return erro_html(erro)
        return RedirectResponse(d["url"], status_code=303, headers=DE_ACESSO)

    # só o toque no botão cria o código: a prévia do WhatsApp abre o link sozinha
    @r.post("/convite/{token}/codigo")
    def codigo_do_convite(request: Request, token: str, corpo: Nivel | None = None) -> JSONResponse:
        codigo = convites.novo_codigo(banco(request), token, corpo.nivel if corpo else "")
        recado = convites.recado_para_ia(cfg.url_publica, codigo)
        return JSONResponse({"codigo": codigo, "recado": recado}, headers=SEM_CACHE)

    @r.post("/conectar")
    def conectar_sozinha(request: Request, corpo: Conexao) -> JSONResponse:
        """A IA da pessoa troca o código do convite por um token (R-121)."""
        novo = convites.trocar_codigo(banco(request), corpo.codigo, corpo.programa)
        return JSONResponse(
            {
                "mcp": f"{cfg.url_publica.rstrip('/')}/mcp",
                "transporte": "streamable-http",
                "cabecalho": "Authorization: Bearer TOKEN",
                **novo,
                "proximo_passo": "Guarde o token na sua configuração de MCP e não o escreva na "
                "conversa. Reconecte e chame `onde_estamos`.",
            },
            headers=SEM_CACHE,
        )

    @r.post("/convite/{token}/token")
    def token_do_convite(request: Request, token: str, corpo: Nivel | None = None) -> JSONResponse:
        novo = convites.token_direto(banco(request), token, corpo.nivel if corpo else "")
        return JSONResponse({"token": novo}, headers=SEM_CACHE)

    @r.get("/entrar/{pedido}", response_class=HTMLResponse)
    def ver_entrada(request: Request, pedido: str) -> HTMLResponse:
        try:
            app, onde = oauth.quem_pede(banco(request), pedido)
        except ErroPrumo as erro:
            return erro_html(erro)
        # na entrada comum, quem chega pela IA sem ter escritório cria a conta no caminho (R-293)
        criar = f"/conta?pedido={pedido}" if contas.abertas(cfg) else ""
        html = renderizar_entrar(cfg.escritorio, app, conferir=onde, criar=criar)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/entrar/{pedido}", response_class=HTMLResponse)
    async def entrar(request: Request, pedido: str) -> Response:
        codigo = str((await request.form(max_files=0, max_fields=5)).get("codigo") or "")
        try:
            entrada = request.app.state.entrada
            app, onde = oauth.quem_pede(entrada, pedido)
            try:
                volta = oauth.aprovar(
                    banco(request), pedido, codigo, oauth.emissor(cfg.url_publica), entrada
                )
            except Invalido as erro:
                html = renderizar_entrar(
                    cfg.escritorio, app, f"{erro.mensagem} {erro.proximo_passo}", conferir=onde
                )
                return HTMLResponse(html, status_code=422, headers=DE_ACESSO)
        except ErroPrumo as erro:
            return erro_html(erro)
        return RedirectResponse(volta, status_code=303, headers=SEM_CACHE)


def _rotas_diario(r: APIRouter, cfg: Config) -> None:
    @r.get("/diario/{token}", response_class=HTMLResponse)
    def ver_diario(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
            html = renderizar_diario(banco(request), ator, cfg, f"/diario/{token}")
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/diario/{token}/janelas")
    def janelas_do_diario(request: Request, token: str, processos: bool = False) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        diario.exigir_papel(ator)
        views.renovar(banco(request), token)
        with db.leitura(banco(request)) as con:
            return JSONResponse({"janelas": captura.janelas(con, processos)}, headers=SEM_CACHE)

    @r.get("/diario/{token}/cadernos")
    def cadernos_do_diario(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        with db.leitura(banco(request)) as con:
            return JSONResponse(captura.procura(con, cfg.diario_tribunais), headers=SEM_CACHE)

    @r.post("/diario/{token}/preparar")
    def preparar_computador(request: Request, token: str) -> JSONResponse:
        """O link que fica no computador é outro: só serve para o diário."""
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        r = views.gerar(banco(request), ator, "diario", None, 24 * 90, None, cfg.url_publica)
        return JSONResponse({"comando": captura.comando(r["url"])}, headers=SEM_CACHE)

    @r.get("/diario/{token}/instalar.ps1")
    def instalador_do_coletor(request: Request, token: str) -> PlainTextResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        url = f"{cfg.url_publica.rstrip('/')}/diario/{token}"
        return PlainTextResponse(captura.instalador(url), headers=SEM_CACHE)

    @r.get("/diario/{token}/coletor.py")
    def coletor(request: Request, token: str) -> PlainTextResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        url = f"{cfg.url_publica.rstrip('/')}/diario/{token}"
        return PlainTextResponse(captura.script(url), headers=SEM_CACHE)

    @r.post("/diario/{token}/entregar")
    async def entregar_diario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        j = await _lido(request, JanelaLida)
        return await anyio.to_thread.run_sync(
            partial(captura.receber, banco(request), ator, **j.model_dump())
        )

    @r.post("/diario/{token}/caderno")
    async def entregar_caderno(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "diario")
        c = await _lido(request, CadernoLido)
        return await anyio.to_thread.run_sync(
            partial(
                captura.receber_caderno,
                banco(request),
                ator,
                **c.model_dump(),
                tribunais=cfg.diario_tribunais,
            )
        )

    @r.post("/diario/{token}/falhou")
    def diario_falhou(request: Request, token: str, corpo: NaoLeu) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        return captura.falhou(banco(request), ator, corpo.motivo, cfg.diario_tribunais)

    # ---- arrumar o cadastro: a pessoa, na tela


def _rotas_equipe(r: APIRouter, cfg: Config) -> None:
    @r.get("/arrumar/{token}", response_class=HTMLResponse)
    def ver_arrumar(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "arrumar", *PESSOAL)
            html = renderizar_arrumar(banco(request), ator, cfg.escritorio, f"/arrumar/{token}")
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/arrumar/{token}/{acao}")
    def arrumar(
        request: Request,
        token: str,
        acao: Literal[
            "propor", "diferentes", "fazer", "desfazer", "descartar", "acrescentar", "retirar"
        ],
        corpo: Arrumacao,
    ) -> dict[str, Any]:
        b = banco(request)
        ator, _ = views.abrir(b, token, "arrumar", *PESSOAL)
        if acao == "propor":
            return arrumacao.propor(b, ator, juntar=corpo.pares, origem="tela")
        if acao == "diferentes":
            return arrumacao.marcar_diferentes(b, ator, corpo.pares)
        if acao == "acrescentar":
            campos = {"termo": corpo.termo, "lista": corpo.lista}
            r = caderno.registrar(b, ator, "termo", campos)
            return {"id": r["id"], "mensagem": f"“{r['titulo']}” entrou na lista."}
        if acao == "retirar":
            r = caderno.tirar(b, ator, corpo.id)
            dito = "saiu da lista. O que já foi gravado com ela fica."
            return {"id": corpo.id, "mensagem": f"“{r['titulo']}” {dito}"}
        return getattr(arrumacao, acao)(b, ator, corpo.id)

    @r.get("/equipe/{token}", response_class=HTMLResponse)
    def ver_equipe(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            html = renderizar_equipe(
                banco(request),
                ator,
                cfg.escritorio,
                f"/equipe/{token}",
                manda_email=convite_email.ligado(cfg),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/equipe/{token}/convidar")
    def convidar(request: Request, token: str, corpo: Pessoa) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.convidar(
            banco(request),
            ator,
            corpo.id,
            escritorio=cfg.escritorio,
            url_publica=cfg.url_publica,
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/incluir")
    def incluir(request: Request, token: str, corpo: QuemEntra) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = escritorio.incluir(
            banco(request), ator, corpo.nome, corpo.papel, cfg.escritorio, cfg.url_publica
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/funcao")
    def mudar_funcao(request: Request, token: str, corpo: Funcao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return escritorio.mudar_funcao(banco(request), ator, corpo.id, corpo.papel)

    @r.post("/equipe/{token}/nome")
    def mudar_nome(request: Request, token: str, corpo: Nome) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        cfg.escritorio = organizacao.mudar_nome(banco(request), ator, corpo.nome)
        return {"mensagem": f"Pronto: agora é {cfg.escritorio}."}

    @r.post("/equipe/{token}/convidar-todos")
    def convidar_todos(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.convidar_todos(
            banco(request), ator, escritorio=cfg.escritorio, url_publica=cfg.url_publica
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/por-email")
    def convidar_por_email(request: Request, token: str, corpo: Talvez) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        gente = None
        if corpo.id:
            gente = [p for p in convites.equipe(banco(request), ator) if p["id"] == corpo.id]
        c = convite_email.mandar(banco(request), ator, cfg, gente, True, pela_tela=True)
        return {"mensagem": convite_email.frase(c["itens"])}

    @r.post("/equipe/{token}/tirar")
    def tirar_acesso(request: Request, token: str, corpo: Pessoa) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return convites.tirar_acesso(banco(request), ator, corpo.id)

    @r.post("/equipe/{token}/minha-chave")
    def trocar_a_minha(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.trocar_a_minha(banco(request), ator, cfg.escritorio, cfg.url_publica)
        return JSONResponse(c, headers=SEM_CACHE)

    @r.get("/equipe/{token}/saida/{pessoa}", response_class=HTMLResponse)
    def ver_saida(request: Request, token: str, pessoa: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            html = renderizar_saida(
                banco(request), ator, cfg.escritorio, f"/equipe/{token}", pessoa
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/equipe/{token}/saida")
    def encerrar_saida(request: Request, token: str, corpo: Saida) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        if corpo.so_passar:
            r = saida.passar_tudo(banco(request), ator, corpo.id, corpo.para, confirmar=True)
            return {"ficaram": r["ficaram"], "mensagem": saida.dizer(r)}
        r = saida.encerrar(banco(request), ator, corpo.id, corpo.para or None)
        return {"ficaram": r["ficaram"], "mensagem": r["mensagem"]}

    @r.post("/equipe/{token}/acesso")
    def mudar_acesso(request: Request, token: str, corpo: Liberacao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return escritorio.mudar_acesso(banco(request), ator, corpo.id, corpo.sim)

    @r.post("/equipe/{token}/email")
    def email_de_documentos(request: Request, token: str, corpo: Email) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return remessas.guardar_email(banco(request), ator, corpo.email)

    @r.post("/equipe/{token}/levar")
    def levar_embora(request: Request, token: str) -> Response:
        """Montado ao lado do banco, vai para a pessoa e não fica no servidor (R-234)."""
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            if cfg.demo:
                raise SemPermissao("Isto não funciona na demonstração aberta.", regra="R-150")
            arquivo = levar.baixar(banco(request), ator, cfg.escritorio)
        except ErroPrumo as erro:
            return erro_html(erro)
        return zip_da_copia(arquivo)

    @r.post("/equipe/{token}/executor")
    def ligar_executor(request: Request, token: str, corpo: Executor) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        if corpo.desligar:
            return JSONResponse(protocolos.desligar(banco(request), ator))
        return JSONResponse(protocolos.ligar(banco(request), ator, corpo.nome), headers=SEM_CACHE)


def montar_estatico(app: Any) -> None:
    app.mount("/estatico", StaticFiles(directory=PASTA_ESTATICA), name="estatico")
