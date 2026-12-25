"""O que cada conexão faz: tudo o que a pessoa manda, só preparar ou só ler (R-271)."""

from dataclasses import dataclass, replace
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.client.auth import BearerAuth
from test_mcp import servir
from test_primeiro_acesso import convite_de, site  # noqa: F401

from pauta import (
    agenda,
    arrumacao,
    caderno,
    chamados,
    chegou,
    conexao,
    contratos,
    convites,
    correio,
    db,
    diario,
    documentos,
    escritorio,
    fechamento,
    importacao,
    markdown,
    meu_painel,
    noticias,
    pedidos,
    pessoas,
    regras,
    trabalho,
    triagem,
    views,
)
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import Invalido, SemPermissao
from pauta.main import criar_app
from pauta.relogio import hoje
from pauta.servidor_mcp import FORA_DO_NIVEL

DRIVE = "https://drive.google.com/file/d/1abc"


@dataclass
class Mesa:
    esc: Escritorio
    cliente: str
    caso: str
    prazo: str
    publicacao: str
    compromisso: str
    pedido: str
    passagem: str
    tarefa: str
    entrega: str
    contrato: str

    @property
    def banco(self):
        return self.esc.banco


@pytest.fixture
def mesa(esc: Escritorio) -> Mesa:
    """Um pouco de cada coisa que alguém decide, esperando decisão."""
    b, dia = esc.banco, (hoje() + timedelta(days=20)).isoformat()
    cliente, caso, processo = (x["id"] for x in esc.caso_completo())
    prazo = caderno.registrar(
        b,
        esc.dora,
        "prazo",
        {"descricao": "Réplica", "processo": processo, "data_fatal": dia, "responsavel": "Bruno"},
    )["id"]
    chegou.registrar_publicacao(
        b, esc.dora, campos={"processo": processo, "data": hoje().isoformat(), "teor": "Sentença."}
    )
    with db.leitura(b) as con:
        pub = con.execute("SELECT id FROM nota WHERE tipo = 'publicacao'").fetchone()["id"]
    tarefa = caderno.registrar(
        b, esc.bruno, "tarefa", {"o_que": "Minuta", "quem": "Carla", "caso": caso}
    )["id"]
    return Mesa(
        esc,
        cliente,
        caso,
        prazo,
        pub,
        caderno.registrar(
            b,
            esc.bruno,
            "compromisso",
            {"o_que": "Reunião", "quando": f"{dia}T10:00", "dono": "Bruno"},
        )["id"],
        caderno.registrar(b, esc.dora, "pedido", {"o_que": "Ligar", "para": "Bruno"})["id"],
        conexao.passar(b, esc.bruno, caso, "Carla", "bem", "nada", "nenhum", "ler")["id"],
        tarefa,
        trabalho.entregar(b, esc.carla, tarefa, texto="Minuta pronta.")["id"],
        caderno.registrar(
            b, esc.bruno, "contrato", {"o_que": "Honorários", "casos": [caso], "link": DRIVE + "c"}
        )["id"],
    )


B, S = "bruno", "ana"
# (nome, quem pode, o ato): cada um funciona com a conexão completa e é recusado nas outras duas
DECISOES = [
    ("conferir a data", B, lambda m, a: trabalho.conferir(m.banco, a, m.prazo, True)),
    ("devolver a data", B, lambda m, a: trabalho.conferir(m.banco, a, m.prazo, False, "erro")),
    ("conferir a peça", B, lambda m, a: trabalho.conferir(m.banco, a, m.entrega, True)),
    ("dispensar", S, lambda m, a: trabalho.encerrar(m.banco, a, m.prazo, "dispensado", "acordo")),
    (
        "comprovante",
        B,
        lambda m, a: trabalho.entregar(m.banco, a, m.prazo, link=DRIVE, comprovante=True),
    ),
    ("atender pedido", B, lambda m, a: trabalho.entregar(m.banco, a, m.pedido, texto="Liguei.")),
    ("recusar pedido", B, lambda m, a: pedidos.responder(m.banco, a, m.pedido, "recusado", "não")),
    (
        "pedir a um colega",
        B,
        lambda m, a: caderno.registrar(m.banco, a, "pedido", {"o_que": "x", "para": "Carla"}),
    ),
    (
        "dar tarefa a um colega",
        B,
        lambda m, a: caderno.registrar(m.banco, a, "tarefa", {"o_que": "x", "quem": "Carla"}),
    ),
    ("concluir tarefa", "carla", lambda m, a: conexao.concluir_tarefa(m.banco, a, m.tarefa)),
    ("confirmar passagem", B, lambda m, a: conexao.passar(m.banco, a, confirmar=m.passagem)),
    (
        "remarcar",
        B,
        lambda m, a: agenda.mover(m.banco, a, m.compromisso, f"{hoje().year + 1}-02-02T10:00"),
    ),
    (
        "agenda de um colega",
        S,
        lambda m, a: caderno.registrar(
            m.banco,
            a,
            "compromisso",
            {"o_que": "x", "quando": f"{hoje().year + 1}-02-02T10:00", "dono": "Bruno"},
        ),
    ),
    (
        "ausência",
        B,
        lambda m, a: caderno.registrar(
            m.banco,
            a,
            "ausencia",
            {
                "inicio": f"{hoje().year + 1}-03-01",
                "fim": f"{hoje().year + 1}-03-02",
                "pessoa": "Bruno",
            },
        ),
    ),
    (
        "abrir caso",
        B,
        lambda m, a: caderno.registrar(m.banco, a, "caso", {"titulo": "X", "cliente": m.cliente}),
    ),
    ("limpar as novidades", B, lambda m, a: conexao.marcar_visto(m.banco, a)),
    ("fechar o dia", B, lambda m, a: fechamento.responder(m.banco, a, m.prazo, "travou", "falta")),
    ("contrato assinado", B, lambda m, a: contratos.agir(m.banco, a, m.contrato, "assinado")),
    ("contrato do caso", B, lambda m, a: contratos.ligar(m.banco, a, [m.caso], "", "parente")),
    (
        "equipe",
        S,
        lambda m, a: escritorio.montar_equipe(
            m.banco, a, [{"nome": "Zé", "papel": "advogado"}], True
        ),
    ),
    ("convite", S, lambda m, a: convites.convidar(m.banco, a, "Bruno")),
    ("link ao cliente", B, lambda m, a: documentos.link_de_envio(m.banco, a, m.cliente, "RG", 24)),
    ("notícias ao cliente", B, lambda m, a: noticias.link_do_cliente(m.banco, a, m.cliente, "")),
    ("regra", S, lambda m, a: _regra(m, a)),
    ("triagem", S, lambda m, a: triagem.mudar_leitura(m.banco, a, {"apelidos": {}}, True)),
    ("nome a vigiar", S, lambda m, a: diario.vigiar(m.banco, a, "nome", "silva", "joao silva")),
    ("planilha", S, lambda m, a: importacao.transcrever(m.banco, a, "x", "Nome\nRita")),
    ("painel", B, lambda m, a: meu_painel.mudar(m.banco, a, {})),
    ("arrumar", S, lambda m, a: arrumacao.fazer(m.banco, a, "nada")),
    (
        "enviar o pedido ao Pauta",
        B,
        lambda m, a: chamados.enviar(m.banco, a, _rascunho(m), token="", **_casa(m)),
    ),
    ("aviso por e-mail", B, lambda m, a: correio.configurar(m.banco, a, Config(), quando="não")),
]


def _casa(m: Mesa) -> dict:
    return {"repo": "", "escritorio": "", "destino": m.banco.with_name("mestre.db")}


def _rascunho(m: Mesa) -> str:
    return chamados.pedir(m.banco, m.esc.bruno, {"o_que": "Tema escuro"}, **_casa(m))["id"]


def _regra(m: Mesa, a: Ator):
    return regras.salvar(m.banco, a, "sentença", "Leia", "Bruno", "Carla", 2, True, "Sentença")


def rastro(banco) -> list[tuple]:
    """Tudo o que uma decisão mudaria."""
    with db.leitura(banco) as con:
        tabelas = ("nota", "vinculo", "aviso", "link", "evento", "regra", "importacao")
        return [tuple(x) for t in tabelas for x in con.execute(f"SELECT * FROM {t} ORDER BY rowid")]


@pytest.mark.parametrize("nome,quem,ato", DECISOES, ids=[d[0] for d in DECISOES])
def test_decidir_e_da_pessoa(mesa: Mesa, nome, quem, ato):
    pessoa = getattr(mesa.esc, quem)
    antes = rastro(mesa.banco)
    for escopo in ("leitura", "prepara"):
        with pytest.raises(SemPermissao) as e:
            ato(mesa, replace(pessoa, escopo=escopo))
        assert e.value.regra == "R-271", e.value
        assert rastro(mesa.banco) == antes
    try:
        ato(mesa, pessoa)
    except Exception as erro:  # o ato de teste pode faltar dado; o que não pode é faltar acesso
        assert not isinstance(erro, SemPermissao), erro
        assert nome in {"arrumar", "painel", "triagem", "nome a vigiar", "aviso por e-mail"}, erro


def test_o_que_prepara(mesa: Mesa):
    b, bruno = mesa.banco, replace(mesa.esc.bruno, escopo="prepara")
    nota = conexao.registrar(
        b, bruno, "nota", campos={"titulo": "Ata"}, corpo_md="Falamos do acordo."
    )
    caderno.atualizar(b, bruno, nota["id"], 1, corpo_md="Falamos do acordo e do valor.")
    minha = conexao.registrar(b, bruno, "tarefa", campos={"o_que": "Pesquisar", "quem": "Bruno"})
    r = trabalho.entregar(b, bruno, minha["id"], texto="A pesquisa.")
    # sem quem confira, a pessoa é que conclui
    assert r["situacao"] == "fazendo" and "a pessoa lê e conclui" in r["mensagem"]
    assert trabalho.entregar(b, bruno, minha["id"], texto="A pesquisa.")["repetida"]
    feita = trabalho.entregar(b, mesa.esc.bruno, minha["id"], texto="A pesquisa.")
    assert feita["situacao"] == "feito"
    # a peça do prazo vai a quem confere, e o prazo continua aberto
    trabalho.conferir(b, mesa.esc.bruno, mesa.prazo, True)
    assert "id" in trabalho.entregar(b, bruno, mesa.prazo, texto="Réplica.")
    # sugere o destino; não decide
    assert "Sugestão guardada" in chegou.triar(b, bruno, mesa.publicacao, "ciencia")["mensagem"]
    assert caderno.ler(b, bruno, mesa.publicacao)["campos"]["destino"] == "nova"
    # olhar o pedido não é aceitar em nome da pessoa
    d = trabalho.pegar(b, bruno, mesa.pedido)
    assert "ainda não sabe que você viu" in markdown.trabalho(d)
    assert caderno.ler(b, bruno, mesa.pedido)["campos"]["situacao"] == "aberto"
    assert "Esta conexão prepara" in markdown.onde_estamos(conexao.onde_estamos(b, bruno), "X")


async def test_cada_nivel_ve_so_as_suas_ferramentas(mesa: Mesa):
    """A que não aparece também é recusada: esconder é só para não oferecer."""
    esc, listas = mesa.esc, {}
    tokens = {e: pessoas.criar_token(esc.banco, esc.ana.pessoa_id, e) for e in FORA_DO_NIVEL}
    with servir(esc) as url:
        for escopo, token in {**tokens, "total": esc.tokens["ana"]}.items():
            async with Client(url, auth=BearerAuth(token)) as c:
                listas[escopo] = {t.name for t in await c.list_tools()}
        # uma ferramenta nova precisa de alguém dizer em que nível ela fica
        leem = {t for t in listas["total"] if t not in FORA_DO_NIVEL["leitura"]}
        assert leem == listas["leitura"] == LEEM
        assert listas["prepara"] == LEEM | PREPARAM
        async with Client(url, auth=BearerAuth(tokens["prepara"])) as c:
            r = await c.call_tool(
                "conferir", {"id": mesa.prazo, "certo": True}, raise_on_error=False
            )
            assert r.is_error


LEEM = {
    *("onde_estamos", "novidades", "buscar", "ler", "tipos", "equipe", "contexto_do_caso"),
    *("contar_prazo", "link_da_tela", "agenda", "painel"),
}
PREPARAM = {
    *("registrar", "atualizar", "passar", "triar", "pegar_trabalho", "entregar", "pendencias"),
}


def test_quem_ja_estava_ligado_continua(tmp_path, monkeypatch):
    """A tabela dos acessos é refeita para caber o nível novo: ninguém liga a IA de novo."""
    banco, todas = tmp_path / "p.db", db._migracoes()
    monkeypatch.setattr(db, "_migracoes", lambda: todas[:1])
    assert db.migrar(banco) == 25
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES ('pes_1', 'Ana', 'socio', 'x')"
        )
        antigos = {e: f"pauta_antigo_{e}" for e in ("total", "leitura")}
        for e, token in antigos.items():
            con.execute(
                "INSERT INTO token (hash, prefixo, pessoa_id, nome, escopo, criado_em) "
                "VALUES (?, 'x', 'pes_1', 'Claude', ?, 'x')",
                (pessoas._hash(token), e),
            )
    monkeypatch.undo()
    db.migrar(banco)
    for escopo, token in antigos.items():
        assert pessoas.autenticar(banco, token, "ia").escopo == escopo
    assert pessoas.autenticar(
        banco, pessoas.criar_token(banco, "pes_1", "prepara"), "ia"
    ).escopo == ("prepara")
    with db.leitura(banco) as con:
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []


# ---------------------------------------------------------------- a escolha, no convite


def test_a_pessoa_escolhe_antes_do_codigo(esc: Escritorio, site: TestClient):  # noqa: F811
    caminho = convite_de(esc, "Bruno")
    pagina = site.get(caminho).text
    assert "como esta IA vai trabalhar?" in pagina
    assert "checked" not in pagina  # nada vem marcado: a escolha é dela
    for errado in ({}, {"nivel": "tudo"}):
        assert site.post(f"{caminho}/codigo", json=errado).status_code == 422
    codigo = site.post(f"{caminho}/codigo", json={"nivel": "prepara"}).json()["codigo"]
    token = site.post("/conectar", json={"codigo": codigo, "programa": "Agente"}).json()["token"]
    assert pessoas.autenticar(esc.banco, token, "ia").escopo == "prepara"
    bruno = next(p for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa")
    assert any("(só prepara)" in app for app in bruno["apps"])


def test_o_convite_e_o_teto(esc: Escritorio, site: TestClient):  # noqa: F811
    c = convites.convidar(esc.banco, esc.ana, "Bruno", escopo="leitura", url_publica="http://x")
    caminho = urlsplit(c["url"]).path
    assert "como esta IA vai trabalhar?" not in site.get(caminho).text
    assert site.post(f"{caminho}/codigo", json={"nivel": "total"}).status_code == 422
    codigo = site.post(f"{caminho}/codigo").json()["codigo"]
    token = site.post("/conectar", json={"codigo": codigo}).json()["token"]
    assert pessoas.autenticar(esc.banco, token, "ia").escopo == "leitura"
    with pytest.raises(Invalido):
        convites.convidar(esc.banco, esc.ana, "Carla", escopo="tudo")


def test_a_tela_que_a_ia_abre_tem_o_nivel_dela(mesa: Mesa):
    prepara = replace(mesa.esc.bruno, escopo="prepara")
    link = views.gerar(mesa.banco, prepara, "caixa")["caminho"]
    with TestClient(criar_app(Config(banco=mesa.banco))) as web:
        assert "Este link só mostra" in web.get(link).text
        r = web.post(
            link.removesuffix("/caixa") + "/conferir", json={"id": mesa.prazo, "certo": True}
        )
        assert r.status_code == 403
        da_pessoa = views.gerar(mesa.banco, mesa.esc.bruno, "caixa")["caminho"]
        assert "Este link só mostra" not in web.get(da_pessoa).text
