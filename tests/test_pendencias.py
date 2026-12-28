"""Pendências: a dúvida vira pergunta com dono e data, e nada muda até alguém decidir (R-284)."""

from dataclasses import replace
from datetime import date, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from test_mcp import servir

from prumo import (
    a_decidir,
    caderno,
    catalogo,
    chegou,
    conexao,
    contexto,
    db,
    markdown,
    novidades,
    painel,
    pendencias,
    uso,
    views,
)
from prumo.config import Config
from prumo.erros import Conflito, EstadoProtegido, Invalido, JaExiste, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

NUMERO = "0801234-56.2025.8.20.0001"
CASA = {"repo": "casa/prumo", "escritorio": "Teste"}


def perguntar(esc: Escritorio, quem=None, o_que="De quem é isto?", **campos) -> dict:
    return conexao.registrar(
        esc.banco, quem or esc.bruno, "pendencia", campos={"o_que": o_que, **campos}
    )


def publicacao(esc: Escritorio, teor="Intime-se a parte autora.", **c) -> str:
    dados = {"teor": teor, "data": hoje().isoformat(), **c}
    return conexao.registrar(esc.banco, esc.dora, "publicacao", campos=dados)["id"]


def campos(esc, nota_id, quem=None) -> dict:
    return caderno.ler(esc.banco, quem or esc.ana, nota_id)["campos"]


def minhas(esc, quem) -> list[str]:
    with db.leitura(esc.banco) as con:
        return [x["id"] for x in pendencias.do_ator(con, quem)]


def passar_dias(monkeypatch, n: int) -> None:
    monkeypatch.setenv("PRUMO_HOJE", (hoje() + timedelta(days=n)).isoformat())


# ---------------------------------------------------------------- quem decide e até quando


def test_vai_a_quem_responde_pelo_caso_e_nada_muda(esc: Escritorio):
    esc.caso_completo(esc.carla)
    pub = publicacao(esc, processo=NUMERO)
    r = perguntar(esc, esc.dora, "Isto pede recurso?", sobre=pub, opcoes=["Sim", "Não"])
    assert "Carla Dias" in r["mensagem"] and "prazo continua contando" in r["mensagem"]
    c = campos(esc, r["id"])
    assert c["para"] == esc.carla.pessoa_id and c["situacao"] == "aberta"
    assert campos(esc, pub)["destino"] == "nova"  # a pergunta não dá destino
    assert minhas(esc, esc.carla) == [r["id"]] and minhas(esc, esc.dora) == []
    # quem for dar destino vê que há pergunta em aberto
    with db.leitura(esc.banco) as con:
        (x,) = chegou.pendentes(con, esc.dora)
    assert x["pergunta"]["id"] == r["id"]
    caixa = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.carla), "Teste")
    assert "Isto pede recurso?" in caixa and "(1) Sim (2) Não" in caixa


def test_sem_caso_fica_com_quem_conversa_e_a_ia_pergunta_a_quem_responde_por_ela(esc: Escritorio):
    assert campos(esc, perguntar(esc, esc.eva)["id"])["para"] == esc.eva.pessoa_id
    r = perguntar(esc, esc.robo, "Este cliente é o mesmo?")
    assert campos(esc, r["id"])["para"] == esc.bruno.pessoa_id
    assert "pendencia" in catalogo.tipos() and minhas(esc, esc.bruno) == [r["id"]]


def test_data_e_dois_dias_uteis_ou_a_do_prazo(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2027-03-05")  # sexta
    assert campos(esc, perguntar(esc)["id"])["ate_quando"] == "2027-03-09"
    _, _, processo = esc.caso_completo()
    prazo = caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "descricao": "Recurso",
            "processo": processo["id"],
            "data_fatal": "2027-03-08",
            "responsavel": "Bruno",
        },
    )["id"]
    r = perguntar(esc, o_que="Vamos recorrer?", sobre=prazo)
    assert campos(esc, r["id"])["ate_quando"] <= "2027-03-08"


def test_uma_pergunta_sobre_varios_itens(esc: Escritorio):
    pubs = [publicacao(esc, f"Texto {i}") for i in range(3)]
    r = perguntar(esc, esc.dora, "Não parecem nossas. Descarto?", sobre=pubs, para="Bruno")
    c = campos(esc, r["id"])
    assert [c["sobre"], *c["tambem"]] == pubs
    chegou.triar(esc.banco, esc.dora, pubs[0], "descartar", motivo="Não é nosso")
    dito = pendencias.resolver(esc.banco, esc.bruno, r["id"], "Descarta")["mensagem"]
    assert pubs[0] not in dito and pubs[1] in dito and pubs[2] in dito  # só o que falta fazer
    assert "regra da casa" in dito


def test_a_mesma_pergunta_nao_se_repete(esc: Escritorio):
    esc.caso_completo()
    pub = publicacao(esc)
    r = perguntar(esc, esc.dora, "É nossa?", sobre=pub)
    assert perguntar(esc, esc.dora, "é nossa", sobre=pub)["id"] == r["id"]
    with pytest.raises(JaExiste, match=r["id"]):
        perguntar(esc, esc.carla, "É nossa?", sobre=pub)
    assert perguntar(esc, esc.carla, "Cabe agravo?", sobre=pub)["id"] != r["id"]


# ---------------------------------------------------------------- quem vê


def test_sigiloso_nao_vaza_numa_pergunta_de_varios_casos(esc: Escritorio):
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    outro = caderno.registrar(
        esc.banco, esc.carla, "caso", {"titulo": "Cobrança", "cliente": _cliente(esc, "Rita")}
    )["id"]
    with pytest.raises(Invalido, match="sigiloso"):
        perguntar(esc, esc.ana, sobre=[segredo["id"], outro])
    r = perguntar(esc, esc.ana, "Fazemos acordo?", sobre=segredo["id"])
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.carla, r["id"])
    assert "acordo" not in markdown.a_decidir(a_decidir.ver(esc.banco, esc.carla))


def _cliente(esc, nome) -> str:
    return caderno.registrar(esc.banco, esc.carla, "cliente", {"nome": nome})["id"]


def test_varios_casos_so_vai_a_quem_a_pergunta_e_dirigida(esc: Escritorio):
    """Quem só vê os seus casos leria, na pergunta, o que é do caso do colega."""
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0 WHERE papel = 'advogado'")
    dele = esc.caso_completo(esc.bruno)[1]["id"]
    dela = caderno.registrar(
        esc.banco, esc.carla, "caso", {"titulo": "Cobrança", "cliente": _cliente(esc, "Rita")}
    )["id"]
    r = perguntar(esc, esc.ana, "É o mesmo réu?", sobre=[dele, dela], para="Dora")
    assert minhas(esc, esc.dora) == [r["id"]]
    for quem in (esc.bruno, esc.carla, esc.caio):
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, quem, r["id"])


def test_o_item_que_a_pessoa_nao_ve_nao_aparece(esc: Escritorio):
    dele = esc.caso_completo(esc.bruno)[1]["id"]
    r = perguntar(esc, esc.bruno, "Fechamos?", sobre=dele, para="Bruno")
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET visibilidade = 'privado', dono_id = ? WHERE id = ?",
                    (esc.ana.pessoa_id, dele))  # fmt: skip
    with db.leitura(esc.banco) as con:
        vistos = [x for x in pendencias.abertas(con, esc.bruno) if x["id"] == r["id"]]
    assert all(x["itens"] == [] for x in vistos)


# ---------------------------------------------------------------- decidir


def test_responder_pelo_numero_pela_sugestao_ou_por_extenso(esc: Escritorio):
    a = perguntar(esc, o_que="Qual vara?", opcoes=["1ª Vara", "2ª Vara"])["id"]
    b = perguntar(esc, o_que="Descarto?", sugestao="Descartar: é de outro escritório")["id"]
    c = perguntar(esc, o_que="E agora?")["id"]
    with pytest.raises(Invalido, match="Falta"):
        pendencias.resolver(esc.banco, esc.bruno, a, "3")
    pendencias.resolver(esc.banco, esc.bruno, a, "2")
    pendencias.resolver(esc.banco, esc.bruno, b, "Concordo.")
    pendencias.resolver(esc.banco, esc.bruno, c, "Falar com o perito")
    assert campos(esc, a)["resposta"] == "2ª Vara"
    assert campos(esc, b)["resposta"] == "Descartar: é de outro escritório"
    d = campos(esc, c)
    assert (d["situacao"], d["decidida_por"]) == ("resolvida", esc.bruno.pessoa_id)
    assert minhas(esc, esc.bruno) == []


def test_decidida_uma_vez_e_quem_perguntou_fica_sabendo(esc: Escritorio):
    r = perguntar(esc, esc.dora, "Cobro o cliente?", para="Bruno")["id"]
    pendencias.resolver(esc.banco, esc.bruno, r, "Cobra")
    assert pendencias.resolver(esc.banco, esc.ana, r, "cobra")["repetida"]
    with pytest.raises(Conflito, match="Bruno Costa já decidiu"):
        pendencias.resolver(esc.banco, esc.ana, r, "Não cobra")
    novas = conexao.onde_estamos(esc.banco, esc.dora)["novidades"]
    assert any("decidiu" in n["frase"] for n in novas)


def test_quem_nao_decide_comenta(esc: Escritorio):
    _, caso, _ = esc.caso_completo(esc.bruno)
    r = perguntar(esc, esc.dora, "Vale a pena recorrer?", sobre=caso["id"])["id"]
    for quem in (esc.carla, esc.eva):
        with pytest.raises(SemPermissao, match="Bruno Costa"):
            pendencias.resolver(esc.banco, quem, r, "Sim")
    conexao.registrar(
        esc.banco, esc.carla, "comentario", campos={"sobre": r}, corpo_md="A câmara nega."
    )
    pendencias.resolver(esc.banco, esc.ana, r, "Sim")  # o sócio decide qualquer uma


def test_ia_que_so_prepara_deixa_a_resposta_pronta(esc: Escritorio):
    preparo = replace(esc.bruno, escopo="prepara")
    r = perguntar(esc, preparo, "Qual das duas datas?")["id"]
    for quem in (preparo, esc.robo):
        with db.transacao(esc.banco) as con:  # a IA do escritório cuida do que é dela
            con.execute("UPDATE nota SET dono_id = ? WHERE id = ?", (quem.pessoa_id, r))
        dito = pendencias.resolver(esc.banco, quem, r, "A do diário")["mensagem"]
        assert "Quem decide é Bruno" in dito and campos(esc, r)["situacao"] == "aberta"
    assert campos(esc, r)["sugestao"] == "A do diário"
    with pytest.raises(SemPermissao):
        pendencias.resolver(esc.banco, replace(esc.bruno, escopo="leitura"), r, "x")
    pendencias.resolver(esc.banco, esc.bruno, r, "concordo")
    assert campos(esc, r)["resposta"] == "A do diário"


def test_a_ia_da_triagem_pega_a_duvida_da_publicacao(esc: Escritorio):
    pub = publicacao(esc)
    r = perguntar(esc, esc.dora, "De quem é?", sobre=pub)["id"]
    with db.leitura(esc.banco) as con:
        ve = [x["id"] for x in pendencias.abertas(con, esc.robo)]
    assert ve == []  # sem triagem, a IA do escritório não vê publicação nem a dúvida dela
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE ia SET triagem = 1")
    assert minhas(esc, esc.robo) == [r]
    pendencias.resolver(esc.banco, esc.robo, r, "Do Bruno: a OAB dele está no texto")
    assert minhas(esc, esc.robo) == [] and minhas(esc, esc.dora) == [r]


def test_ninguem_fecha_por_fora(esc: Escritorio):
    r = perguntar(esc)
    for c in ({"situacao": "resolvida"}, {"resposta": "Sim"}):
        with pytest.raises(EstadoProtegido):
            caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, c)


# ---------------------------------------------------------------- sem resposta


def test_sem_resposta_sobe_e_nao_some(esc: Escritorio, monkeypatch):
    r = perguntar(esc, esc.eva, "Marco com o perito?", para="Carla")["id"]
    assert minhas(esc, esc.ana) == minhas(esc, esc.dora) == []
    passar_dias(monkeypatch, 7)
    for quem in (esc.ana, esc.dora, esc.carla):
        assert minhas(esc, quem) == [r]
        with db.leitura(esc.banco) as con:
            todos = novidades.pendencias(con, quem)
        (aviso,) = [x for x in todos if x["id"] == r and "desde" in x["frase"]]
        assert aviso["urgente"] and "Carla Dias" in aviso["frase"]
    assert minhas(esc, esc.bruno) == []
    grupos = {g["titulo"]: g["itens"] for g in painel.ver(esc.banco, esc.ana)["atencao"]}
    assert grupos["Dúvida esperando decisão"][0]["quem"] == "Carla Dias"


def test_quem_cobre_as_ferias_decide(esc: Escritorio):
    r = perguntar(esc, esc.eva, "Marco com o perito?", para="Carla")["id"]
    dia = hoje()
    caderno.registrar(
        esc.banco,
        esc.carla,
        "ausencia",
        {"inicio": dia.isoformat(), "fim": (dia + timedelta(days=5)).isoformat(), "cobre": "Bruno"},
    )
    assert minhas(esc, esc.bruno) == [r]
    pendencias.resolver(esc.banco, esc.bruno, r, "Marca")


# ---------------------------------------------------------------- uma lista só


def test_o_que_o_sistema_achou_duvidoso_aparece_e_some_sozinho(esc: Escritorio):
    pub = publicacao(esc)
    d = a_decidir.ver(esc.banco, esc.dora)
    assert [x["id"] for x in d["duvidas"]] == [pub] and "de que caso" in d["duvidas"][0]["duvida"]
    assert "O Prumo ficou em dúvida" in markdown.a_decidir(d)
    chegou.triar(esc.banco, esc.dora, pub, "ciencia", motivo="Só andamento")
    assert a_decidir.ver(esc.banco, esc.dora)["duvidas"] == []


def test_resolvido_na_origem_avisa_em_vez_de_sumir(esc: Escritorio):
    esc.caso_completo()
    pub = publicacao(esc, processo=NUMERO)
    r = perguntar(esc, esc.dora, "É só ciência?", sobre=pub)["id"]
    chegou.triar(esc.banco, esc.dora, pub, "ciencia", motivo="Só andamento")
    (x,) = a_decidir.ver(esc.banco, esc.bruno)["minhas"]
    assert x["id"] == r and x["resolvida_na_origem"]


def test_contexto_do_caso_mostra_o_que_falta_decidir(esc: Escritorio):
    cliente, caso, _ = esc.caso_completo()
    perguntar(esc, o_que="Aceita o acordo de 60%?", sobre=caso["id"])
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "Falta decidir" in dito and "acordo de 60%" in dito
    ao_cliente = contexto.contexto(esc.banco, esc.bruno, cliente["id"], "cliente")
    assert "60%" not in markdown.contexto(ao_cliente)


def test_medida(esc: Escritorio, monkeypatch):
    esc.caso_completo()
    a = perguntar(esc, o_que="Um?", sobre=publicacao(esc), sugestao="Sim")["id"]
    perguntar(esc, o_que="Dois?")
    assert "2 em aberto" in " ".join(uso._das_perguntas(uso.resumo(esc.banco)["perguntas"]))
    passar_dias(monkeypatch, 1)
    pendencias.resolver(esc.banco, esc.bruno, a, "sim")
    p = uso.resumo(esc.banco)["perguntas"]
    assert (p["abertas"], p["decididas"], p["dias"], p["como_sugerido"]) == (1, 1, 1, 1)
    assert p["sobre"] == {"publicacao": 1, "sem item": 1}


# ---------------------------------------------------------------- pela IA e pela tela


async def test_pela_ia(esc: Escritorio):
    from fastmcp import Client

    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:

            async def pedir(ferramenta="pendencias", **p):
                return (await bruno.call_tool(ferramenta, p)).content[0].text

            assert "Nada esperando" in await pedir()
            c = {"o_que": "Recorremos?", "opcoes": ["Sim", "Não"], "detalhes": "Valor baixo."}
            assert "Bruno Costa" in await pedir("registrar", tipo="dúvida", campos=c)
            lista = await pedir()
            assert "Recorremos?" in lista and "Valor baixo." in lista
            ident = lista.split("`pen_")[1].split("`")[0]
            assert "Decidido: Não" in await pedir(id=f"pen_{ident}", resposta="2")
            assert "Recorremos? → Não (Bruno Costa)" in await pedir()


def test_tela(esc: Escritorio, tmp_path):
    app = criar_app(Config(banco=esc.banco, escritorio="Teste", mestre=tmp_path / "mestre.db"))
    r = perguntar(esc, esc.dora, "Descarto <b>esta</b>?", para="Bruno", opcoes=["Sim", "Não"])
    token = views.gerar(esc.banco, esc.bruno, "pendencias")["url"].split("/")[2]
    so_ve = views.gerar(esc.banco, replace(esc.bruno, escopo="leitura"), "caixa")["url"]
    with TestClient(app) as web:
        html = web.get(f"/v/{token}/pendencias").text
        assert "Uma pergunta espera a sua decisão" in html and "&lt;b&gt;esta" in html
        assert "precisa que você decida" in web.get(f"/v/{token}/caixa").text
        leitura = web.get(f"/v/{so_ve.split('/')[2]}/pendencias").text
        assert "data-resposta" not in leitura and 'id="pedido"' not in leitura
        corpo = {"id": r["id"], "resposta": "Sim"}
        assert "Decidido" in web.post(f"/v/{token}/pendencias", json=corpo).json()["mensagem"]
        # pedido a quem faz o Prumo: rascunho com o texto exato, depois o ok
        texto = "Queria ver prazos por comarca. Hoje rolo a lista toda."
        d = web.post(f"/v/{token}/pedir", json={"tipo": "ideia", "texto": texto}).json()
        html = web.get(f"/v/{token}/pendencias").text
        assert "[Ideia] Queria ver prazos por comarca" in html and 'data-pedido="enviar"' in html
        dito = web.post(f"/v/{token}/pendencias", json={"id": d["id"], "resposta": "enviar"}).json()
        assert "Enviado" in dito["mensagem"]
        html = web.get(f"/v/{token}/pendencias").text
        assert "Enviado, esperando resposta" in html and "data-pedido" not in html
        assert web.get("/v/nada/pendencias").status_code == 404
    assert date.fromisoformat(campos(esc, r["id"])["decidida_em"]) == hoje()
