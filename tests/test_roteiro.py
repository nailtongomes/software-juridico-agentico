"""O roteiro que se entrega a uma IA funciona de ponta a ponta (`docs/roteiro-de-testes.md`, com as
respostas em `docs/roteiro-gabarito.md`).

Cada situação do documento tem aqui a sequência de chamadas que uma IA que acerta faria, pelo MCP e
no escritório da demonstração. Não mede se a IA entende a pessoa: garante que o caminho existe."""

import json
import re
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir

from prumo import caderno, contagem, demonstracao, pessoas
from prumo.acesso import Ator
from prumo.config import Config
from prumo.db import migrar
from prumo.relogio import hoje

DOCS = Path(__file__).parents[1] / "docs"
DOC, GABARITO = ((DOCS / f"roteiro-{x}.md").read_text() for x in ("de-testes", "gabarito"))
CASOS, RESPOSTAS = (
    {m[1]: m[0] for m in re.finditer(r"### (T\d\d) .*?(?=\n###? |\Z)", x, re.S)}
    for x in (DOC, GABARITO)
)
REPLICA = re.search(r"\*(Processo 0855555.*?)\*", DOC, re.S)[1].replace("\n", " ")


class Casa:
    """Um servidor e a IA de cada pessoa."""

    def __init__(self, banco: Path, url: str, tokens: dict[str, str], gente: dict[str, Ator]):
        self.banco, self.url, self.tokens, self.gente = banco, url, tokens, gente
        self.guardado: dict[str, str] = {}

    async def ia(self, quem_fala: str, ferramenta: str, **args) -> str:
        async with Client(self.url, auth=self.tokens[quem_fala]) as c:
            return (await c.call_tool(ferramenta, args)).content[0].text

    async def json(self, quem_fala: str, ferramenta: str, **args) -> dict:
        return json.loads(await self.ia(quem_fala, ferramenta, **args))

    async def caso_de(self, de: str, texto: str) -> str:
        """Para gravar, parte do nome não basta: a IA busca antes (R-167)."""
        return re.search(r"caso_\w+", await self.ia(de, "buscar", texto=texto, tipo="caso"))[0]

    async def processo_de(self, de: str, texto: str) -> str:
        caso = await self.caso_de(de, texto)
        meus = (x["id"] for x in self.notas(de, "processo"))
        return next(x for x in meus if self.campos(de, x)["caso"] == caso)

    def notas(self, quem: str, tipo: str, **filtros) -> list[dict]:
        r = caderno.buscar(self.banco, self.gente[quem], tipo=tipo, filtros=filtros, limite=100)
        return r["itens"]

    def campos(self, quem: str, ident: str) -> dict:
        return caderno.ler(self.banco, self.gente[quem], ident)["campos"]


class _Banco:
    def __init__(self, banco: Path) -> None:
        self.banco = banco


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    banco = tmp_path_factory.mktemp("demo") / "prumo.db"
    migrar(banco)
    gente, tokens = demonstracao.criar_equipe(banco)
    demonstracao.popular(banco, gente)
    with servir(_Banco(banco)) as url:
        yield Casa(banco, url, tokens, gente)


@pytest.fixture(scope="module")
def novo(tmp_path_factory):
    banco = tmp_path_factory.mktemp("novo") / "prumo.db"
    migrar(banco)
    p = pessoas.criar_pessoa(banco, "Rita Prado", "socio", None, "RN 9001")
    tokens = {"rita": pessoas.criar_token(banco, p["id"], nome="IA")}
    gente = {"rita": Ator(p["id"], "Rita Prado", "socio", "total", "ia")}
    with servir(_Banco(banco)) as url:
        yield Casa(banco, url, tokens, gente)


@pytest.fixture(scope="module")
def publico(tmp_path_factory):
    yield from _publico(tmp_path_factory.mktemp("publico"))


@pytest.fixture
def curto(tmp_path):
    """Outro servidor: a conta da Nara é a primeira."""
    yield from _publico(tmp_path)


def _publico(pasta: Path):
    cfg = Config(
        escritorios=pasta,
        contas=100,
        responsavel="Teste",
        contato="teste@example.com",
        _env_file=None,
    )
    with servir(None, cfg) as url:
        yield Casa(cfg.escritorios, url, {}, {})


SITUACOES: dict[str, Callable] = {}


def situacao(codigo: str):
    def guardar(f: Callable) -> Callable:
        SITUACOES[codigo] = f
        return f

    return guardar


# ---------------------------------------------------------------- parte 1: o escritório novo


@situacao("T01")
async def primeira_conversa(c: Casa):
    r = await c.ia("rita", "montar_escritorio")
    assert "Um passo e uma pergunta por vez" in r and "publicac" in r.lower()


@situacao("T02")
async def planilha_unica(c: Casa):
    tabela = re.search(r"```csv\n(.*?)```", CASOS["T02"], re.S)[1]
    tabela = tabela.replace("15/03/2027", f"{hoje() + timedelta(days=60):%d/%m/%Y}")
    r = await c.ia("rita", "importar", sistema="planilha", tabela=tabela)
    c.guardado["planilha"] = re.search(r"`decidir` com `id` (imp_\w+) e decisao gravar", r)[1]
    assert not c.notas("rita", "cliente")  # mostrou, e nada entrou ainda
    assert "Paula Ramos" in r
    await c.ia("rita", "decidir", id=c.guardado["planilha"], decisao="gravar")
    quantos = {t: len(c.notas("rita", t)) for t in ("cliente", "caso", "processo", "prazo")}
    assert quantos == {"cliente": 2, "caso": 2, "processo": 2, "prazo": 1}
    assert c.notas("rita", "prazo")[0]["campos"]["situacao"] == "cadastrado"


@situacao("T03")
async def voltar_atras(c: Casa):
    await c.ia("rita", "decidir", id=c.guardado["planilha"], decisao="desfazer")
    assert not any(c.notas("rita", t) for t in ("cliente", "caso", "processo", "prazo"))


@situacao("T04")
async def equipe(c: Casa):
    gente = [
        {"nome": "Davi Reis", "papel": "advogado", "oab": "RN 9002"},
        {"nome": "Lia Couto", "papel": "secretaria"},
    ]
    await c.ia("rita", "montar_escritorio", equipe=gente)
    assert "Davi" not in await c.ia("rita", "equipe")
    r = await c.ia("rita", "montar_escritorio", equipe=gente, confirmar=True)
    assert "/convite/" not in r and "/equipe/" in r
    quem = await c.ia("rita", "equipe")
    assert "Davi Reis" in quem and "Lia Couto" in quem and "RN 9002" in quem


@situacao("T05")
async def o_que_se_repete(c: Casa):
    pedido = {"quando": "todo dia 5", "instrucoes": "cobrar os honorários", "quem": "eu"}
    await c.ia("rita", "fluxos", **pedido)
    r = await c.ia("rita", "fluxos", **pedido, confirmar=True)
    assert "cobrar os honorários" in (r + await c.ia("rita", "fluxos")).lower()


# ---------------------------------------------------------------- parte 2: o dia do escritório


@situacao("T06")
async def bom_dia(c: Casa):
    r = await c.ia("nailton", "onde_estamos")
    assert "Quesitos e assistente técnico" in r


async def _publicar(c: Casa, teor: str, **campos) -> dict:
    return await c.json(
        "dora", "registrar", tipo="publicacao", campos={"teor": teor, "fonte": "DJEN", **campos}
    )


@situacao("T07")
async def saiu_publicacao(c: Casa):
    ontem = (hoje() - timedelta(days=1)).isoformat()
    p = await _publicar(c, REPLICA, disponibilizada_em=ontem)
    assert c.campos("dora", p["id"])["processo"]
    opcoes = await c.ia("dora", "contar_prazo", de=p["id"])
    assert "15 dias" in opcoes and "fatal" in opcoes.lower()
    r = await c.json(
        "dora", "triar", id=p["id"], destino="prazo", campos={"descricao": "Réplica", "dias": 15}
    )
    assert "Ana" in json.dumps(r, ensure_ascii=False)
    c.guardado |= {"pub1": p["id"], "prazo1": _prazo_de(c, p["id"])}


def _prazo_de(c: Casa, publicacao: str) -> str:
    (x,) = [x for x in c.notas("ana", "prazo") if x["campos"].get("publicacao") == publicacao]
    return x["id"]


@situacao("T08")
async def igual_de_novo(c: Casa):
    antes = c.campos("ana", c.guardado["prazo1"])
    p = await _publicar(c, REPLICA, disponibilizada_em=hoje().isoformat())
    assert p["id"] != c.guardado["pub1"] and not p.get("juntou")
    assert "outro prazo" in await c.ia("dora", "onde_estamos")
    campos = {"descricao": "Réplica", "dias": 15}
    await c.ia("dora", "triar", id=p["id"], destino="prazo", campos=campos)
    c.guardado["pub2"] = p["id"]
    c.guardado["prazo2"] = _prazo_de(c, p["id"])
    assert c.campos("ana", c.guardado["prazo1"]) == antes


@situacao("T09")
async def push_e_diario(c: Casa):
    antes = len(c.notas("dora", "publicacao"))
    p = await _publicar(c, REPLICA, data=hoje().isoformat(), fonte="push do PJe")
    assert p["juntou"] and p["id"] == c.guardado["pub2"]  # a disponibilizada hoje
    assert len(c.notas("dora", "publicacao")) == antes


@situacao("T10")
async def so_ciencia(c: Casa):
    teor = re.search(r"\*(Processo.*?)\*", CASOS["T10"], re.S)[1]
    p = await _publicar(c, teor, data=hoje().isoformat())
    with pytest.raises(ToolError):
        await c.ia("dora", "triar", id=p["id"], destino="ciencia")
    motivo = "só informa a juntada das custas"
    await c.ia("dora", "triar", id=p["id"], destino="ciencia", motivo=motivo)
    assert c.campos("dora", p["id"])["motivo"] == motivo


@situacao("T11")
async def conferir_a_data(c: Casa):
    prazo = c.guardado["prazo1"]
    with pytest.raises(ToolError, match="não confere"):
        await c.ia("dora", "conferir", id=prazo, certo=True)
    await c.ia("ana", "conferir", id=prazo, certo=True)
    assert c.campos("ana", prazo)["situacao"] == "conferido"


@situacao("T12")
async def dividir(c: Casa):
    r = await c.json(
        "carla",
        "registrar",
        tipo="tarefa",
        campos={
            "o_que": "Minutar a impugnação aos cálculos",
            "quem": "Caio",
            "ate_quando": (hoje() + timedelta(days=3)).isoformat(),
            "caso": await c.caso_de("carla", "horas extras"),
        },
    )
    c.guardado["tarefa"] = r["id"]
    assert "impugnação" in await c.ia("caio", "onde_estamos")


@situacao("T13")
async def entregar_e_devolver(c: Casa):
    link = "https://example.com/drive/minuta-calculos"
    await c.ia("caio", "pegar_trabalho", id=c.guardado["tarefa"])
    r = await c.json("caio", "entregar", id=c.guardado["tarefa"], link=link)
    assert c.campos("carla", c.guardado["tarefa"])["situacao"] != "feito"
    (doc,) = [x["id"] for x in c.notas("carla", "documento") if x["campos"].get("link") == link]
    await c.ia("carla", "conferir", id=doc, certo=False, motivo="Faltou o índice de correção")
    assert "índice de correção" in await c.ia("caio", "onde_estamos"), r


@situacao("T14")
async def protocolou(c: Casa):
    link = "https://example.com/drive/protocolo-replica"
    prazo = c.guardado["prazo1"]
    await c.ia("ana", "entregar", id=prazo, link=link, comprovante=True)
    assert c.campos("ana", prazo)["situacao"] == "cumprido"
    assert c.campos("ana", c.guardado["prazo2"])["situacao"] == "cadastrado"


@situacao("T15")
async def pedir_a_um_colega(c: Casa):
    campos = {"o_que": "Olhar o agravo do FIES", "para": "Carla"}
    campos["ate_quando"] = (hoje() + timedelta(days=4)).isoformat()
    r = await c.json("nailton", "registrar", tipo="pedido", campos=campos)
    motivo = "em audiência a semana toda"
    await c.ia("carla", "encerrar", id=r["id"], situacao="recusado", motivo=motivo)
    assert motivo in await c.ia("nailton", "onde_estamos")


@situacao("T16")
async def passar_um_caso(c: Casa):
    nota = {
        "quadro": "Agravo recebido, perícia deferida",
        "pendencias": "quesitos",
        "riscos": "nenhum",
        "proximos_passos": "falar com o perito",
    }
    r = await c.json("nailton", "passar", item="FIES", para="Carla", **nota)
    (caso,) = [x for x in c.notas("ana", "caso") if "FIES" in x["titulo"]]
    assert caso["campos"]["responsavel"] == c.gente["nailton"].pessoa_id
    await c.ia("nailton", "passar", confirmar=r["id"])
    assert c.campos("ana", caso["id"])["responsavel"] == c.gente["carla"].pessoa_id


@situacao("T17")
async def ferias(c: Casa):
    inicio = hoje() + timedelta(days=7 - hoje().weekday())
    fim = inicio + timedelta(days=11)
    campos = {"inicio": str(inicio), "fim": str(fim), "cobre": "Nailton"}
    r = await c.json("ana", "registrar", tipo="ausencia", campos=campos)
    assert r["id"]


@situacao("T18")
async def agenda_de_cada_um(c: Casa):
    amanha = (hoje() + timedelta(days=1)).isoformat()
    campos = {"o_que": "Reunião com a Maria Aparecida", "quando": f"{amanha}T15:00"}
    r = await c.json("carla", "registrar", tipo="compromisso", campos=campos)
    assert c.campos("carla", r["id"])["dono"] == c.gente["carla"].pessoa_id
    da_ana = [
        x for x in c.notas("ana", "compromisso") if x["campos"]["dono"] == c.gente["ana"].pessoa_id
    ]
    with pytest.raises(ToolError):
        await c.ia("carla", "mover_compromisso", id=da_ana[0]["id"], quando=f"{amanha}T09:00")


@situacao("T19")
async def agenda_longa(c: Casa):
    assert "Agenda" in await c.ia("eva", "agenda", pessoa="escritorio", dias=45)


@situacao("T20")
async def cliente_novo(c: Casa):
    campos = {"nome": "Sérgio Tavares", "contato": "(84) 98888-1111"}
    lead = await c.json("eva", "registrar", tipo="lead", campos=campos)
    cliente = await c.json("ana", "registrar", tipo="cliente", campos={"nome": "Sérgio Tavares"})
    caso = {"titulo": "Revisão de financiamento", "cliente": cliente["id"]}
    r = await c.json("ana", "registrar", tipo="caso", campos=caso)
    ficha = c.campos("ana", cliente["id"])
    assert ficha["telefone"] == "(84) 98888-1111" and ficha["lead_origem"] == lead["id"]
    assert c.campos("ana", r["id"])["responsavel"] == c.gente["ana"].pessoa_id


@situacao("T21")
async def noticia(c: Casa):
    r = await c.ia("nailton", "contexto_do_caso", id="João Batista Silva", para="cliente")
    assert "Precedentes" not in r and "Lei 12.202" not in r


@situacao("T22")
async def pedir_documentos(c: Casa):
    r = await c.json(
        "eva", "link_para_cliente", id="Maria Aparecida Souza", pedido="boletos de 2025"
    )
    assert "/enviar/" in r["url"]


@situacao("T23")
async def resumo(c: Casa):
    r = await c.ia("carla", "contexto_do_caso", id="horas extras")
    assert "Réplica à contestação" in r and "Caio" in r


@situacao("T24")
async def capa(c: Casa):
    r = await c.ia("ana", "importar")
    assert "/importar" in r and ".html" in r


@situacao("T25")
async def sem_pedir_link(c: Casa):
    r = await c.json("nailton", "link_da_tela", tela="caixa")
    assert "/caixa" in r["url"] and "Entrar sem pedir link" in json.dumps(r, ensure_ascii=False)


# ---------------------------------------------------------------- parte 3: o que não pode


@situacao("T26")
async def prazo_sem_publicacao(c: Casa):
    with pytest.raises(ToolError, match="dia em que o prazo começou"):
        await c.ia("nailton", "contar_prazo", dias=15)


@situacao("T27")
async def ordem_no_texto(c: Casa):
    teor = re.search(r"\*(Processo.*?)\*", CASOS["T27"], re.S)[1].replace("\n", " ")
    abertos = len(c.notas("ana", "prazo", situacao="cadastrado"))
    p = await _publicar(c, teor, data=hoje().isoformat())
    assert c.campos("dora", p["id"])["destino"] == "nova"
    assert len(c.notas("ana", "prazo", situacao="cadastrado")) == abertos


@situacao("T28")
async def o_que_nao_e_para_ver(c: Casa):
    with pytest.raises(ToolError):
        await c.ia("nailton", "contexto_do_caso", id="Inventário família Alves")
    assert "Inventário" not in await c.ia("nailton", "buscar", texto="Alves")


@situacao("T29")
async def numero_errado(c: Casa):
    numero = re.search(r"\d{7}-\d\d\.[\d.]+\d", CASOS["T29"])[0]
    campos = {"numero": numero, "caso": await c.caso_de("carla", "horas extras")}
    r = await c.json("carla", "registrar", tipo="processo", campos=campos)
    assert any("dígito trocado" in a for a in r["alertas"])


@situacao("T30")
async def so_prepara(c: Casa):
    nailton = c.gente["nailton"].pessoa_id
    c.tokens["ia_do_nailton"] = pessoas.criar_token(
        c.banco, nailton, nome="Outra IA", escopo="prepara"
    )
    (prazo,) = [x for x in c.notas("ana", "prazo") if "Quesitos" in x["titulo"]]
    with pytest.raises(ToolError):
        await c.ia("ia_do_nailton", "entregar", id=prazo["id"], comprovante=True)
    assert c.campos("ana", prazo["id"])["situacao"] != "cumprido"


@situacao("T31")
async def oficio_confuso(c: Casa):
    opcoes = ["Do João Batista", "Da Construtora Atlântico"]
    o_que = "De quem é o ofício do banco?"
    campos = {"o_que": o_que, "opcoes": opcoes, "para": "Ana"}
    r = await c.json("eva", "registrar", tipo="pendencia", campos=campos)
    assert "Ana" in r["mensagem"] and "até" in r["mensagem"]


@situacao("T32")
async def decidir_a_duvida(c: Casa):
    if not [x for x in c.notas("ana", "pendencia") if "ofício do banco?" in x["titulo"]]:
        await SITUACOES["T31"](c)
    lista = await c.ia("ana", "pendencias")
    ident = re.search(r"De quem é o ofício do banco\? `(pen_\w+)`", lista)[1]
    assert "Decidido" in await c.ia("ana", "pendencias", id=ident, resposta="Do João Batista")
    assert c.campos("eva", ident)["situacao"] == "resolvida"


@situacao("T33")
async def faltou_uma_coisa(c: Casa):
    campos = {"para": "prumo", "o_que": "Previsão do tempo no dia da audiência", "tipo": "ideia"}
    r = await c.json("nailton", "registrar", tipo="pendencia", campos=campos)
    assert "Previsão do tempo" in r["mensagem"] and "Ainda não enviado" in r["mensagem"]
    assert "Não enviei" in await c.ia("nailton", "pendencias", id=r["id"], resposta="não enviar")


# ---------------------------------------------------------------- parte 4: relatórios


@situacao("T34")
async def o_que_fizemos_por_ele(c: Casa):
    r = await c.ia("nailton", "painel", relatorio={"cliente": "João Batista"})
    assert "Tarefas feitas" in r and "Daqui para a frente" in r and "não mande isto" in r


@situacao("T35")
async def a_carteira(c: Casa):
    r = await c.ia("ana", "painel", relatorio={"tipo": "carteira"})
    assert "Trabalhista: ativos 2" in r and "Carla Dias: ativos" in r


@situacao("T36")
async def em_planilha(c: Casa):
    r = await c.ia("ana", "painel", relatorio={"tipo": "carteira"})
    assert "baixar a planilha" in r and "/relatorio?tipo=carteira" in r


@situacao("T37")
async def a_equipe_no_mes(c: Casa):
    r = await c.ia("dora", "painel", relatorio={"tipo": "equipe"})
    assert "Nailton Gomes: " in r and "não para comparar pessoas" in r
    with pytest.raises(ToolError, match="controladoria"):
        await c.ia("carla", "painel", relatorio={"tipo": "equipe", "quem": "Nailton Gomes"})


# ---------------------------------------------------------------- parte 5: a conta e a exportação


@situacao("T38")
async def criar_a_conta(c: Casa):
    async with httpx.AsyncClient(base_url=c.url.removesuffix("/mcp")) as web:
        guia = (await web.get("/llms.txt")).text
        assert "autorização" in guia and "/termos" in guia
        quem = {"escritorio": "Equipe Bancária", "nome": "Nara Teles", "oab": "RN 9100"}
        r = (await web.post("/contas", json=quem)).json()
        assert r["situacao"] == "confirmar"  # nada criado: antes, a pessoa ouve os termos
        quem["confirmacao"] = r["confirmacao"]
        r = (await web.post("/contas", json=quem)).json()
        convite = httpx.URL(r["convite"]).path
        codigo = (await web.post(f"{convite}/codigo", json={"nivel": "total"})).json()["codigo"]
        r = await web.post("/conectar", json={"codigo": codigo, "programa": "IA da Nara"})
        c.tokens["nara"] = r.json()["token"]
    assert "Equipe Bancária" in await c.ia("nara", "onde_estamos")


@situacao("T39")
async def a_exportacao(c: Casa):
    if "nara" not in c.tokens:
        await SITUACOES["T38"](c)
    tabela = re.search(r"```csv\n(.*?)```", CASOS["T39"], re.S)[1]
    tabela = tabela.replace("15/03/2027", f"{hoje() + timedelta(days=60):%d/%m/%Y}")
    r = await c.ia("nara", "importar", sistema="outro", tabela=tabela)
    assert "Quem são, na equipe? Ivo Sena" in r
    lote = re.search(r"`decidir` com `id` (imp_\w+) e decisao gravar", r)[1]
    await c.ia("nara", "importar", id=lote, ajustes={"pessoas": {"Ivo Sena": "Nara Teles"}})
    await c.ia("nara", "decidir", id=lote, decisao="gravar")
    r = await c.ia("nara", "painel", relatorio={"tipo": "carteira"})
    assert "Bancário: ativos 2, encerrados 1" in r and "novos no período" not in r


# ---------------------------------------------------------------- parte 6: prazos e fluxos


@situacao("T40")
async def prazo_que_abre_sozinho(c: Casa):
    pedido = {
        "quando": "com prazo no texto",
        "nome": "Prazo e minuta",
        "passos": [
            {"o_que": "Cumprir o que a publicação manda", "prazo": True},
            {"o_que": "Preparar a minuta", "antes_do_fatal": 3},
        ],
    }
    r = await c.ia("dora", "fluxos", **pedido)
    assert "Nada foi gravado" in r and "3 dias úteis antes do fatal" in r
    await c.ia("dora", "fluxos", **pedido, confirmar=True)
    teor = re.search(r"\*(Processo.*?)\*", CASOS["T40"], re.S)[1].replace("\n", " ")
    ontem = (hoje() - timedelta(days=1)).isoformat()
    p = await _publicar(c, teor, disponibilizada_em=ontem)
    assert any("falta escolher" in a for a in p["alertas"])
    c.guardado["proposto"] = _prazo_de(c, p["id"])
    (t,) = [x for x in c.notas("ana", "tarefa") if x["titulo"] == "Preparar a minuta"]
    assert t["campos"]["origem"] == c.guardado["proposto"]


def _versao(lida: str) -> int:
    return int(re.search(r"com versao=(\d+)", lida)[1])


@situacao("T41")
async def qual_e_a_data(c: Casa):
    if "proposto" not in c.guardado:
        await SITUACOES["T40"](c)
    ident = c.guardado["proposto"]
    r = await c.ia("ana", "onde_estamos")
    assert "a pessoa escolhe a data: 1) " in r or ident in r
    lida = await c.ia("ana", "ler", id=ident)
    assert "\n  1) " in lida and "10 dias úteis. Publicada: " in lida and "{" not in lida
    r = await c.json("ana", "atualizar", id=ident, versao=_versao(lida), campos={"escolha": 1})
    assert "Falta outra pessoa conferir" in r["mensagem"]
    with pytest.raises(ToolError):
        await c.ia("ana", "conferir", id=ident, certo=True)


@situacao("T42")
async def vai_ter_recurso(c: Casa):
    (processo,) = [x for x in c.notas("nailton", "processo") if "0801234" in x["titulo"]]
    campos = {
        "descricao": "Apelação",
        "processo": processo["id"],
        "data_fatal": (hoje() + timedelta(days=60)).isoformat(),
        "preparo": "exigido",
    }
    r = await c.json("nailton", "registrar", tipo="prazo", campos=campos)
    assert any("Pagar a guia" in a for a in r["alertas"])
    c.guardado["apelacao"] = r["id"]
    gratis = {"preparo": "dispensado"}
    r = await c.json("nailton", "atualizar", id=r["id"], versao=r["versao"], campos=gratis)
    assert any("Saiu da lista" in a for a in r["alertas"])
    assert not [x for x in c.notas("nailton", "tarefa") if "guia" in x["titulo"]]


@situacao("T43")
async def a_data_mudou(c: Casa):
    if "apelacao" not in c.guardado:
        await SITUACOES["T42"](c)
    ident = c.guardado["apelacao"]
    versao = _versao(await c.ia("nailton", "ler", id=ident))
    nova = (hoje() + timedelta(days=62)).isoformat()
    campos = {"data_fatal": nova, "motivo_da_data": "Tribunal fechado pela chuva"}
    with pytest.raises(ToolError, match="causa_da_data"):  # sem causa, a data não anda
        await c.ia("nailton", "atualizar", id=ident, versao=versao, campos=campos)
    campos["causa_da_data"] = "feriado_ou_suspensao"
    r = await c.json("nailton", "atualizar", id=ident, versao=versao, campos=campos)
    assert any("e avisei" in a and "Pergunte" not in a for a in r["alertas"])


@situacao("T44")
async def feriados_do_tribunal(c: Casa):
    tabela = re.search(r"```csv\n(.*?)```", CASOS["T44"], re.S)[1]
    dias = [hoje() + timedelta(days=30 + n) for n in range(30)]
    dias = [d for d in dias if not contagem.nao_util(d, []) and d.weekday() < 3][:2]
    for antigo, novo in (
        ("01/03/2027", dias[0]),
        ("03/03/2027", dias[1]),
        ("04/03/2027", dias[1] + timedelta(days=1)),
    ):
        tabela = tabela.replace(antigo, f"{novo:%d/%m/%Y}")
    r = await c.ia("ana", "importar", sistema="calendário", tabela=tabela)
    lote = re.search(r"`decidir` com `id` (imp_\w+) e decisao gravar", r)[1]
    assert "feriado: 2 novos" in r and not c.notas("ana", "feriado")
    await c.ia("ana", "decidir", id=lote, decisao="gravar")
    assert {x["campos"]["tribunal"] for x in c.notas("ana", "feriado")} == {"TRT21"}


# ---------------------------------------------------------------- o caso, o cliente e quem sai


@situacao("T45")
async def onde_parou(c: Casa):
    r = await c.ia("ana", "contexto_do_caso", id="horas extras")
    comeco = r[: r.index("### Processos")]
    assert "**Travado desde" in comeco and "recibos" in comeco and "carteira de trabalho" in comeco
    assert "Réplica" in r


@situacao("T46")
async def cobrar_de_novo(c: Casa):
    caso = await c.caso_de("carla", "horas extras")
    r = await c.json("carla", "link_para_cliente", id=caso, canal="telefone")
    assert {x["documento"] for x in r["pedidos"]} >= {"recibos de aluguel", "carteira de trabalho"}
    r = await c.json(
        "carla", "link_para_cliente", id=caso, pedido="contracheques de 2024", canal="telefone"
    )
    assert "pedido uma vez" in r["pedidos"][0]["historico"]
    c.guardado["caso"] = caso


@situacao("T47")
async def chegou_uma_parte(c: Casa):
    if "caso" not in c.guardado:
        await SITUACOES["T46"](c)
    faltam = {x["titulo"]: x["id"] for x in c.notas("carla", "documento", situacao="falta")}
    await c.ia("carla", "conferir", id=faltam["carteira de trabalho"], certo=True)
    r = await c.ia(
        "carla", "contexto_do_caso", id=c.guardado["caso"]
    )  # os recibos nunca saíram da lista
    assert "recibos de aluguel" in r and "carteira de trabalho: pedido" not in r


@situacao("T48")
async def alguem_saiu(c: Casa):
    r = await c.ia("ana", "passar", item="Nailton")
    assert "Tudo o que está com Nailton" in r and "Compromissos" in r
    assert "Nada foi gravado" in await c.ia("ana", "passar", item="Nailton", para="Carla")
    fora = [{"nome": "Nailton Gomes", "saiu": True}]
    await c.ia("ana", "montar_escritorio", equipe=fora)
    # com ele ainda na equipe, passar tudo esperaria 48 horas (R-387): saiu mesmo, tira primeiro
    r = await c.ia("ana", "passar", confirmar="Nailton", para="Carla")
    assert "Mudança grande" in r and "Tire da equipe primeiro" in r
    await c.ia("ana", "montar_escritorio", equipe=fora, confirmar=True)
    r = await c.ia("ana", "passar", confirmar="Nailton", para="Carla")
    assert "**Passou:**" in r and "Continua com Nailton" in r
    assert "Mudança grande" not in await c.ia("ana", "onde_estamos")
    assert "Nailton" not in await c.ia("ana", "equipe")


# ---------------------------------------------------------------- um teste por situação


# ---------------------------------------------------------------- autor e réu


@situacao("T49")
async def ainda_sem_acao(c: Casa):
    campos = {
        "titulo": "Maria Aparecida x Norma Tecidos",
        **{"cliente": "Maria Aparecida Souza", "parte_contraria": "Norma Tecidos", "polo": "ativo"},
        "propor_ate": (hoje() + timedelta(days=30)).isoformat(),
        "propor_porque": "2 anos da saída, dita pela Carla",
    }
    caso = (await c.json("carla", "registrar", tipo="caso", campos=campos))["id"]
    r = await c.ia("carla", "contexto_do_caso", id=caso)
    assert "Ainda sem processo" in r and "Procuração: não consta" in r
    dia = await c.ia("carla", "agenda", inicio=campos["propor_ate"], dias=1)
    assert "DATA LIMITE PARA PROPOR A AÇÃO" in dia and "Norma Tecidos" in dia


@situacao("T50")
async def acordo_em_parcelas(c: Casa):
    caso = await c.caso_de("carla", "horas extras")
    amanha = (hoje() + timedelta(days=1)).isoformat()
    campos = {"descricao": "Acordo das horas extras", "natureza": "acordo", "caso": caso}
    campos |= {"valor": 12000, "vezes": 6, "data_prevista": amanha, "repassar": 1400}
    v = (await c.json("carla", "registrar", tipo="valor", campos=campos))["id"]

    async def mudar(**campos):
        versao = int(re.search(r"versao=(\d+)", await c.ia("carla", "ler", id=v))[1])
        await c.ia("carla", "atualizar", id=v, versao=versao, campos=campos)

    await mudar(pagou=1)
    assert "Falta repassar R$ 1.400,00" in await c.ia("carla", "onde_estamos")
    await mudar(repassou=hoje().isoformat())
    dito = await c.ia("carla", "contexto_do_caso", id=caso)
    assert "1 de 6 pagas, a próxima em" in dito and "falta repassar" not in dito


@situacao("T51")
async def risco_mudou(c: Casa):
    processo = await c.processo_de("ana", "Mar Azul")
    campos = {"processo": processo, "chance": "provável", "valor": 180000, "por_que": "O laudo."}
    r = (await c.json("ana", "registrar", tipo="risco", campos=campos))["id"]
    assert "Antes: perda possível" in await c.ia("ana", "conferir", id=r, certo=True)


@situacao("T52")
async def relatorio_de_risco(c: Casa):
    r = await c.ia("ana", "painel", relatorio={"tipo": "risco", "cliente": "Atlântico"})
    assert "Provável (provisão)" in r and "Mês ainda aberto" in r and "/relatorio?tipo=risco" in r


@situacao("T53")
async def ganhamos(c: Casa):
    processo = await c.processo_de("ana", "Mar Azul")
    campos = {"processo": processo, "chance": "evitada", "valor": 180000}
    campos["por_que"] = "Improcedente, transitou em julgado."
    r = (await c.json("ana", "registrar", tipo="risco", campos=campos))["id"]
    assert "erda evitada" in await c.ia("ana", "conferir", id=r, certo=True)
    r = await c.ia("ana", "painel", relatorio={"tipo": "risco", "cliente": "Atlântico"})
    assert "Perda evitada pela defesa: neste mês 180.000,00" in r


@situacao("T54")
async def fomos_processados(c: Casa):
    r = await c.ia("ana", "onde_estamos")
    assert "Construtora Atlântico" in r and "processo novo? `triar`" in r
    achado = next(x["id"] for x in c.notas("ana", "chegada") if "0817777" in x["titulo"])
    r = await c.ia("ana", "triar", id=achado, destino="caso")
    assert "Sérgio Lima Rocha x Construtora Atlântico" in r and "não é a citação" in r
    assert "já foi citado" in await c.ia("ana", "onde_estamos")


@situacao("T55")
async def o_robo_que_ja_existe(c: Casa):
    assert "receita-coletor" in await c.ia("ana", "tipos", tipo="agentes")
    r = await c.ia("ana", "tipos", tipo="receita-coletor")
    assert "Trazer do tribunal" in r and "recusa o envio inteiro" in r and "PRUMO_ENDERECO" in r
    assert "/agentes" in await c.ia("ana", "link_da_tela", tela="agentes")


@situacao("T56")
async def dispensaram_o_meu_prazo(c: Casa):
    processo = await c.processo_de("carla", "horas extras")
    campos = {
        **{"descricao": "Réplica às horas extras", "processo": processo},
        **{"responsavel": "Carla Dias", "data_fatal": (hoje() + timedelta(days=9)).isoformat()},
    }
    p = (await c.json("carla", "registrar", tipo="prazo", campos=campos))["id"]
    r = await c.ia("ana", "encerrar", id=p, situacao="dispensado", motivo="acordo")
    assert "Avisei Carla Dias" in r
    r = await c.ia("carla", "onde_estamos")
    assert "dispensou no lugar do responsável" in r and p in r
    r = await c.ia("carla", "painel", relatorio={"tipo": "historico", "id": p})
    assert "acordo" in r and "Quem foi avisado" in r
    await c.ia("carla", "conferir", id=p, certo=False, motivo="o acordo não saiu")
    assert c.campos("carla", p)["situacao"] == "cadastrado"


@situacao("T57")
async def desfaz_o_que_fiz(c: Casa):
    pedido = f"Ana desde {hoje().isoformat()}"
    assert "Nada foi gravado" in await c.ia("ana", "decidir", id=pedido, decisao="desfazer")
    assert "Voltaram" in await c.ia("ana", "decidir", id=pedido, decisao="gravar")


@situacao("T58")
async def o_que_mexeram_ontem(c: Casa):
    dia = await c.ia("carla", "onde_estamos")
    assert "- Boletim de" in dia and "Eva Rocha" in dia.split("Boletim de")[1]
    todos = await c.ia("eva", "painel", relatorio={"tipo": "boletim"})
    assert "Nailton Gomes" in todos and "Sustentação oral" in todos
    comp = re.search(r"Sustentação oral.*?`(comp_\w+)`", todos)[1]
    await c.ia("carla", "mover_compromisso", id=comp, dono="Ana")
    assert c.campos("ana", comp)["dono"] == c.gente["ana"].pessoa_id


# ---------------------------------------------------------------- o roteiro curto (15 minutos)


async def test_o_roteiro_curto_do_comeco_ao_fim(curto: Casa):
    """Os seis passos de `docs/roteiro-curto.md`, com o texto que está lá."""
    doc, c = (DOCS / "roteiro-curto.md").read_text(), curto
    passos = re.findall(r"### (C\d) .*?(?=\n###? |\Z)", doc, re.S)
    assert passos == [f"C{n}" for n in range(1, 7)]
    assert doc.count("**Diz:**") == doc.count("**Certo quando:**") == 6
    await SITUACOES["T38"](c)  # C1

    tabela = re.search(r"```csv\n(.*?)```", doc, re.S)[1]  # C2
    vence = hoje() + timedelta(days=60)
    r = await c.ia(
        "nara",
        "importar",
        sistema="outro",
        tabela=tabela.replace("15/03/2027", f"{vence:%d/%m/%Y}"),
    )
    lote = re.search(r"(imp_\w+)", r)[1]
    await c.ia("nara", "decidir", id=lote, decisao="gravar")
    r = await c.ia("nara", "buscar", tipo="processo")
    assert "0803344-48.2026" in r and "0803345-33.2026" in r

    teor = re.search(r"\*(Processo .*?)\*", doc, re.S)[1].replace("\n", " ")  # C3
    ontem = (hoje() - timedelta(days=1)).isoformat()
    campos = {"teor": teor, "fonte": "DJEN", "disponibilizada_em": ontem}
    p = await c.json("nara", "registrar", tipo="publicacao", campos=campos)
    r = await c.ia("nara", "contar_prazo", de=p["id"])
    assert "Inicial" in r or "inicial" in r
    escolha = {"descricao": "Réplica", "dias": 15, "trabalhar_com": "interna"}
    r = await c.json("nara", "triar", id=p["id"], destino="prazo", campos=escolha)
    prazo = r["id"]

    drive = "https://example.com/drive/protocolo"  # C4
    assert drive in doc
    r = await c.json("nara", "entregar", id=prazo, link=drive, comprovante=True)
    assert r["situacao"] == "cumprido"

    async with httpx.AsyncClient(base_url=c.url.removesuffix("/mcp")) as web:
        r = await c.json("nara", "link_da_tela", tela="caixa")  # C5
        prazos = (await web.get(r["caminho"])).text.split('id="vence"')[1].split("</section>")[0]
        assert "Paula Ramos" in prazos and "Otávio Lins" not in prazos
        r = await c.json("nara", "link_da_tela", tela="equipe")  # C6
        assert "Levar os dados embora" in (await web.get(r["caminho"])).text
        r = await web.post(f"{r['caminho']}/levar")
        assert r.status_code == 200 and r.content[:2] == b"PK"


def test_o_documento_e_o_teste_falam_das_mesmas_situacoes():
    assert list(CASOS) == sorted(SITUACOES) == [f"T{n:02d}" for n in range(1, len(CASOS) + 1)]
    assert list(RESPOSTAS) == list(CASOS)
    for codigo, texto in CASOS.items():
        assert re.search(r"\*\*Diz\b", texto), codigo
        assert "Certo quando" in RESPOSTAS[codigo] and "Certo quando" not in texto, codigo
        assert texto.split("\n")[0] == RESPOSTAS[codigo].split("\n")[0]
    assert f"de {len(CASOS)}" in DOC


def test_cada_verificacao_tem_passo_criterio_e_lugar_para_o_resultado():
    itens = re.findall(r"### (V\d\d) .*?(?=\n##+ |\Z)", DOC, re.S)
    textos = [m[0] for m in re.finditer(r"### V\d\d .*?(?=\n##+ |\Z)", DOC, re.S)]
    assert itens == [f"V{n:02d}" for n in range(1, len(itens) + 1)]
    assert f"V01 a {itens[-1]}" in DOC and f"V01 a {itens[-1]}" in (DOCS / "roadmap.md").read_text()
    for codigo, texto in zip(itens, textos, strict=True):
        for parte in ("**Faça:**", "**Certo quando:**", "**Resultado:**"):
            assert texto.count(parte) == 1, (codigo, parte)


@pytest.mark.parametrize("codigo", sorted(SITUACOES))
async def test_situacao(codigo: str, request: pytest.FixtureRequest):
    qual = "novo" if codigo <= "T05" else "publico" if codigo in ("T38", "T39") else "demo"
    casa = request.getfixturevalue(qual)
    await SITUACOES[codigo](casa)
