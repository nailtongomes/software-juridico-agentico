"""A página de lançamento e a conta que a própria pessoa cria (R-293 a R-296). Só no endereço de
vários escritórios; quem não traz código de nenhum cai aqui."""

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from pauta import contas, escritorios, limites, oauth
from pauta.config import Config
from pauta.erros import ErroPauta, Invalido
from pauta.web import DE_ACESSO, ENTRADA, SEM_CACHE, erro_html, telas

CAMPOS = ("escritorio", "nome", "oab", "email")
SITE = "https://nailtongomes.github.io/software-juridico-agentico/"

PARA_A_IA = """
## Criar a conta do escritório
{situacao}
- Pergunte à pessoa, se ainda não disse: o nome do escritório ou da equipe, o nome completo dela e a
  OAB (estado e número) ou o e-mail. Mais nada.
- Mostre o endereço {url}/termos e pergunte se ela aceita. Não aceite por ela.
- A equipe é de dentro de um escritório maior? Diga, antes de criar: os dados dos clientes são do
  escritório, e levá-los para outro sistema depende de autorização dele. Para experimentar sem isso,
  só com dados inventados.
- Consegue mandar um POST? {url}/contas com JSON escritorio, nome, oab, email e aceita_termos.
  A resposta traz o convite dela e diz como você se liga com ele.
- Não consegue? Dê à pessoa este link já preenchido, e ela só confere e toca em criar:
  {url}/conta?escritorio=NOME&nome=NOME&oab=UF+NUMERO&email=EMAIL
- Quem recebeu convite de um colega já tem escritório: não crie outro.
- Conta pronta e IA ligada: chame `onde_estamos` e conduza a montagem, um passo por vez.
"""


class NovaConta(BaseModel):
    escritorio: str = Field(max_length=200)
    nome: str = Field(max_length=200)
    oab: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    aceita_termos: bool = False


def para_a_ia(cfg: Config) -> str:
    porta = contas.porta(cfg)
    if not porta.aberta:
        return ""
    n = porta.vagas
    situacao = (
        f"Aberta: restam {n} de {cfg.contas} contas de teste."
        if n
        else "As contas de teste acabaram: com e-mail, a pessoa entra na lista de espera."
    )
    return PARA_A_IA.format(url=cfg.url_publica.rstrip("/"), situacao=situacao)


def pedido_a_ia(cfg: Config) -> str:
    """O que a pessoa cola na IA dela."""
    url = cfg.url_publica.rstrip("/")
    return (
        f"Quero criar a conta do meu escritório no Pauta. Leia {url}/llms.txt e siga a parte "
        "“Criar a conta do escritório”. Pergunte só o que faltar. Depois me ajude a ligar você ao "
        "Pauta e a montar o escritório: processos, equipe e rotinas."
    )


def renderizar_lancamento(cfg: Config, porta: contas.Porta, estatico: str = "/estatico") -> str:
    return telas.get_template("lancamento.html").render(
        aberta=porta.aberta,
        vagas=porta.vagas,
        quebrada=porta.quebrada,
        limite=cfg.contas,
        plano=limites.PLANOS["teste"],
        pedido=pedido_a_ia(cfg),
        contato=cfg.contato,
        responsavel=cfg.responsavel,
        url=cfg.url_publica.rstrip("/"),
        site=SITE,
        estatico=estatico,
    )


def renderizar_conta(
    cfg: Config,
    campos: dict[str, str],
    porta: contas.Porta,
    erro: str = "",
    app: str = "",
    conferir: str = "",
    pedido: str = "",
    feito: dict[str, Any] | None = None,
    estatico: str = "/estatico",
) -> str:
    return telas.get_template("conta.html").render(
        aberta=porta.aberta,
        campos=campos,
        vagas=porta.vagas,
        quebrada=porta.quebrada,
        erro=erro,
        app=app,
        conferir=conferir,
        pedido=pedido,
        feito=feito,
        contato=cfg.contato,
        estatico=estatico,
    )


def rotas_das_contas(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)
    porteiro = contas.Porteiro()

    def criar(request: Request, p: contas.Pedido, por: str) -> dict[str, Any]:
        de = request.client.host if request.client else ""
        feito = contas.criar(cfg, p, por, na_fila=not porteiro.cabe(de))
        porteiro.contar(de)
        return feito

    @r.get("/", response_class=HTMLResponse)
    def inicio(request: Request) -> HTMLResponse:
        resposta = HTMLResponse(renderizar_lancamento(cfg, contas.porta(cfg)))
        resposta.headers["Cache-Control"] = "no-cache"
        if ENTRADA in request.cookies:  # a entrada fixa de um escritório que não existe mais
            resposta.delete_cookie(ENTRADA)
        return resposta

    @r.get("/termos", response_class=HTMLResponse)
    def termos() -> HTMLResponse:
        html = telas.get_template("termos.html").render(
            responsavel=cfg.responsavel,
            contato=cfg.contato,
            onde=cfg.onde.strip(),
            plano=limites.PLANOS["teste"],
            data=contas.TERMOS,
            estatico="/estatico",
        )
        return HTMLResponse(html)

    @r.get("/conta", response_class=HTMLResponse)
    def ver_conta(request: Request, pedido: str = "") -> HTMLResponse:
        """Aceita os campos no endereço: é o link que a IA monta para a pessoa só conferir."""
        app = onde = ""
        try:
            if pedido:
                app, onde = oauth.quem_pede(request.app.state.entrada, pedido)
        except ErroPauta as erro:
            return erro_html(erro)
        campos = {c: request.query_params.get(c, "")[:200] for c in CAMPOS}
        html = renderizar_conta(
            cfg, campos, contas.porta(cfg), app=app, conferir=onde, pedido=pedido
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/conta", response_class=HTMLResponse)
    async def criar_pela_tela(request: Request) -> Response:
        f = await request.form(max_files=0, max_fields=10)
        campos = {c: str(f.get(c) or "")[:200] for c in CAMPOS}
        return await run_in_threadpool(
            pela_tela, request, campos, bool(f.get("termos")), str(f.get("pedido") or ""),
            str(f.get("nivel") or ""),
        )  # fmt: skip

    def pela_tela(
        request: Request, campos: dict[str, str], termos: bool, pedido: str, nivel: str
    ) -> Response:
        app = onde = ""
        entrada = request.app.state.entrada
        try:
            if pedido:  # veio do login da IA: vence antes de criar a conta, e não depois
                app, onde = oauth.quem_pede(entrada, pedido)
        except ErroPauta as erro:
            return erro_html(erro)
        try:
            if pedido and not nivel:
                raise Invalido("Falta dizer como a IA vai trabalhar.")
            dados = contas.Pedido(**campos, aceita_termos=termos)
            feito = criar(request, dados, "login" if pedido else "tela")
        except ErroPauta as erro:
            html = renderizar_conta(
                cfg,
                campos,
                contas.porta(cfg),
                f"{erro.mensagem} {erro.proximo_passo or ''}".strip(),
                app,
                onde,
                pedido,
            )
            return HTMLResponse(html, status_code=erro.status_http, headers=DE_ACESSO)
        if feito["situacao"] == "espera":
            html = renderizar_conta(cfg, campos, contas.Porta(True, 0), feito=feito)
            return HTMLResponse(html, headers=DE_ACESSO)
        chave = feito["convite"].rsplit("/", 1)[1]
        if not pedido:
            return RedirectResponse(f"/convite/{quote(chave)}?nova=1", 303, headers=SEM_CACHE)
        codigo = contas.codigo_para_o_login(cfg, feito, nivel)
        volta = oauth.aprovar(
            escritorios.config_de(cfg, feito["codigo"]).banco,
            pedido,
            codigo,
            oauth.emissor(cfg.url_publica),
            entrada,
        )
        return RedirectResponse(volta, 303, headers=SEM_CACHE)

    @r.post("/contas")
    def criar_pela_ia(request: Request, corpo: NovaConta) -> JSONResponse:
        feito = criar(request, contas.Pedido(**corpo.model_dump()), "ia")
        dito = {k: v for k, v in feito.items() if k not in ("recado", "erro_no_email")}
        if feito["situacao"] == "criada":
            dito["proximo_passo"] = (
                "Entregue o convite à pessoa: é só dela, vale 7 dias, e a página ensina a ligar a "
                "IA. Se você consegue se ligar sozinha, pergunte se ela vai conversar com você "
                "(total) ou se você trabalha sozinha (prepara), e mande POST para o convite + "
                '"/codigo" com JSON {"nivel": …}. A resposta traz o recado com o resto.'
            )
        return JSONResponse(dito, headers=SEM_CACHE)

    return r
