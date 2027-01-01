"""A página de lançamento e a conta que a própria pessoa cria (R-293 a R-296). Só no endereço de
vários escritórios; quem não traz código de nenhum cai aqui."""

import hmac
import json
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Form
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from prumo import chaves, contas, escritorios, limites, oauth
from prumo.config import Config
from prumo.erros import Conflito, ErroPrumo
from prumo.falhas import so_le_texto
from prumo.web import DE_ACESSO, ENTRADA, SEM_CACHE, erro_html, telas

CAMPOS = ("escritorio", "nome", "oab", "email")
SITE = "https://nailtongomes.github.io/software-juridico-agentico/"

PARA_A_IA = """
## Criar a conta do escritório
{situacao}
- Antes de cadastrar, confirme se a pessoa já tem escritório. Se sim, use a conexão guardada
  ou recupere o acesso conforme abaixo. Quem entrou por convite pede outro ao sócio.
- Pergunte à pessoa, se ainda não disse: o nome completo dela e a OAB (estado e
  número) ou o e-mail. Mais nada. Sem `escritorio`, fica “Escritório de” com o nome dela, e muda
  depois. Informe que o e-mail permite recuperar o acesso. Para começar sozinho, deixe a equipe
  para depois. Ao incluir colegas ou IAs autônomas, apresente a função e quem responde pela IA
  antes de pedir confirmação em `montar_escritorio`.
- A equipe é de dentro de um escritório maior? Diga, antes de criar: os dados dos clientes são do
  escritório, e levá-los para outro sistema depende de autorização dele. Para experimentar sem isso,
  só com dados inventados.
- Consegue mandar um POST? {url}/contas com JSON escritorio, nome, oab e email. Na primeira vez
  nada é criado: volta o resumo dos termos ({url}/termos) para você ler a ela. Só depois do “sim”
  dela, mande de novo o mesmo JSON com o código `confirmacao` que veio. Não aceite por ela.
  Aí a resposta traz o convite dela e diz como você se liga com ele.
- Não consegue? Dê à pessoa este link já preenchido, e ela só confere e toca em criar:
  {url}/conta?escritorio=NOME&nome=NOME&oab=UF+NUMERO&email=EMAIL
- Já tem a chave do Prumo guardada? Use-a: chame `onde_estamos`. Não crie outra conta. Perdeu a
  chave: POST {url}/contas/voltar com JSON oab ou email de quem abriu a conta. O link novo vai só ao
  e-mail do cadastro: peça à pessoa que o abra. Não o peça na conversa.
- Quem recebeu convite de um colega já tem escritório: não crie outro.
- Conta pronta e IA ligada: guarde a chave e chame `onde_estamos`. Cinco prazos já estão na lista
  dela, em ordem: diário, sistema atual, planilha, equipe e IAs. Conduza só o próximo. O primeiro é
  ler o diário pela OAB dela. Pergunte quem é cliente e quem é a outra parte, e faça o resto:
  cadastre clientes e processos, ponha prazos e audiências na agenda e mostre o que vence primeiro,
  o que há a confirmar e o que falta no cadastro. Tudo o que você gravar dá para desfazer.
- Ela já usa outro sistema? Não precisa largar: dá para trazer os dados e manter os dois.
"""


class NovaConta(BaseModel):
    escritorio: str = Field(default="", max_length=200)
    nome: str = Field(max_length=200)
    oab: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    confirmacao: str = Field(default="", max_length=64)


class DeVolta(BaseModel):
    oab: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)


SEGREDO = chaves.para_assinar()  # reiniciou o servidor: a IA lê os termos à pessoa outra vez


def _confirmacao(corpo: NovaConta) -> str:
    """O código só existe para quem recebeu o resumo dos termos, e vale para estes dados (R-405)."""
    dados = json.dumps(corpo.model_dump(exclude={"confirmacao"}), sort_keys=True)
    return hmac.new(SEGREDO, dados.encode(), "sha256").hexdigest()[:20]


def _antes_de_criar(cfg: Config, corpo: NovaConta, dados: dict[str, Any], vagas: int) -> dict:
    plano, url = limites.PLANOS["teste"], cfg.url_publica.rstrip("/")
    quem = " · ".join(x for x in (dados["nome"], dados["oab"], dados["email"]) if x)
    return {
        "situacao": "confirmar",
        "mensagem": "Nada foi criado ainda."
        + ("" if vagas else " As contas de teste acabaram: seria um lugar na lista de espera."),
        "leia_para_a_pessoa": [
            f"Conta do escritório {dados['escritorio']}, em nome de {quem}. Está certo?",
            f"É um teste grátis, para até {plano.pessoas} pessoas. Se acabar ou virar pago, "
            "avisamos com 30 dias, e você leva os seus dados antes.",
            "Prazo se confere no tribunal: o Prumo lembra e mostra contagens possíveis, mas a "
            "responsabilidade continua com o advogado. A busca no diário pode falhar.",
            "Os dados são do escritório, e não são vendidos nem usados para treinar IA. O que a "
            "sua IA lê passa pela empresa que a fornece.",
            (
                f"O servidor fica em {cfg.onde.strip()}."
                if cfg.onde.strip()
                else "Quem mantém este "
                "endereço ainda não disse onde fica o servidor: pergunte antes de trazer dado de "
                "cliente."
            ),
            f"O texto inteiro está em {url}/termos. Você aceita?",
        ],
        "confirmacao": _confirmacao(corpo),
        "proximo_passo": "Leia isto à pessoa e espere a resposta. Ela aceitou? Mande de novo o "
        "mesmo JSON com `confirmacao`. Não aceitou, ou corrigiu algum dado: não mande este código.",
    }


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
        f"Coloca meu escritório no prumo. Leia {url}/llms.txt e siga a parte “Criar a conta do "
        "escritório”. Pergunte só o que faltar. Se você já tem a chave do meu Prumo, só se ligue "
        "de novo. Depois me ajude a ligar você ao Prumo, leia as "
        "minhas publicações e me mostre os prazos e as audiências que entraram na agenda."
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
    def inicio(request: Request) -> Response:
        if so_le_texto(request):
            return PlainTextResponse(request.app.state.guia_da_ia(), headers={"Vary": "Accept"})
        resposta = HTMLResponse(renderizar_lancamento(cfg, contas.porta(cfg)))
        resposta.headers["Cache-Control"] = "no-cache"
        if ENTRADA in request.cookies:  # a entrada fixa de um escritório que não existe mais
            resposta.delete_cookie(ENTRADA)
        return resposta

    def pagina_entrada(pedido: bool = False) -> HTMLResponse:
        html = telas.get_template("acesso_pessoal.html").render(
            estatico="/estatico", contato=cfg.contato, pedido=pedido
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/entrar", response_class=HTMLResponse)
    def entrar() -> HTMLResponse:
        return pagina_entrada()

    def enviar_acesso(conta: str) -> None:
        try:
            if "@" in conta:
                contas.voltar(cfg, "", conta)
            else:
                contas.voltar(cfg, conta, "")
        except ErroPrumo:
            # Quem pede o link não pode descobrir se o escritório existe.
            return

    @r.post("/entrar", response_class=HTMLResponse)
    def pedir_acesso(
        request: Request, tarefas: BackgroundTasks, conta: str = Form("")
    ) -> HTMLResponse:
        de = request.client.host if request.client else ""
        if not porteiro.cabe(de):
            return erro_html(
                Conflito("Pedidos demais deste endereço.", "Tente de novo em uma hora.")
            )
        porteiro.contar(de)
        if 0 < len(conta.strip()) <= 254:
            tarefas.add_task(enviar_acesso, conta.strip())
        return pagina_entrada(True)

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
        except ErroPrumo as erro:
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
            pela_tela, request, campos, bool(f.get("termos")), str(f.get("pedido") or "")
        )

    def pela_tela(request: Request, campos: dict[str, str], termos: bool, pedido: str) -> Response:
        app = onde = ""
        entrada = request.app.state.entrada
        try:
            if pedido:  # veio do login da IA: vence antes de criar a conta, e não depois
                app, onde = oauth.quem_pede(entrada, pedido)
        except ErroPrumo as erro:
            return erro_html(erro)
        try:
            dados = contas.Pedido(**campos, aceita_termos=termos)
            feito = criar(request, dados, "login" if pedido else "tela")
        except ErroPrumo as erro:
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
        if feito["situacao"] != "criada":
            html = renderizar_conta(cfg, campos, contas.Porta(True, 0), feito=feito)
            return HTMLResponse(html, headers=DE_ACESSO)
        chave = feito["convite"].rsplit("/", 1)[1]
        if not pedido:
            return RedirectResponse(f"/convite/{quote(chave)}?nova=1", 303, headers=SEM_CACHE)
        codigo = contas.codigo_para_o_login(cfg, feito)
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
        pedido = contas.Pedido(**corpo.model_dump(exclude={"confirmacao"}), aceita_termos=True)
        if not hmac.compare_digest(corpo.confirmacao.encode(), _confirmacao(corpo).encode()):
            dados, porta = contas.ler(pedido), contas.porta(cfg)
            if porta.aberta and not porta.quebrada:  # fechada: a recusa de sempre explica
                antes = _antes_de_criar(cfg, corpo, dados, porta.vagas)
                return JSONResponse(antes, headers=SEM_CACHE)
        feito = criar(request, pedido, "ia")
        dito = {k: v for k, v in feito.items() if k not in ("recado", "erro_no_email")}
        if feito["situacao"] == "criada":
            dito["proximo_passo"] = (
                "Entregue o convite à pessoa: é só dela, vale 7 dias, e a página ensina a ligar a "
                'IA. Se você consegue se ligar sozinha, mande POST para o convite + "/codigo": a '
                "resposta traz o recado com o resto. Você trabalha sem a pessoa por perto, com "
                'hora marcada? Mande JSON {"nivel": "prepara"}: ela confere o que você deixar.'
            )
        return JSONResponse(dito, headers=SEM_CACHE)

    @r.post("/contas/voltar")
    def voltar(request: Request, corpo: DeVolta) -> JSONResponse:
        """A IA perdeu a chave: o link novo vai só ao e-mail do cadastro (R-515)."""
        de = request.client.host if request.client else ""
        if not porteiro.cabe(de):
            raise Conflito("Pedidos demais deste endereço.", "Espere uma hora e tente de novo.")
        porteiro.contar(de)
        return JSONResponse(contas.voltar(cfg, corpo.oab, corpo.email), headers=SEM_CACHE)

    return r
