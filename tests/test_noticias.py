"""Notícias ao cliente (R-171 a R-174): rascunho, ok do advogado, página do cliente e atraso."""

import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from prumo import (
    acesso,
    caderno,
    conexao,
    contexto,
    db,
    markdown,
    noticias,
    painel,
    trabalho,
    views,
)
from prumo.config import Config
from prumo.erros import (
    Conflito,
    EstadoProtegido,
    Invalido,
    JaExiste,
    NaoEncontrado,
    SemPermissao,
)
from prumo.main import criar_app
from prumo.relogio import hoje

URL = "https://prumo.exemplo"


@pytest.fixture
def web(esc, tmp_path):
    cfg = Config(banco=esc.banco, url_publica=URL)
    return TestClient(criar_app(cfg))


def com_ritmo(esc, ritmo="mensal", **extra):
    cliente, caso, _ = esc.caso_completo(**extra)
    c = caderno.ler(esc.banco, esc.ana, cliente["id"])
    campos = {"noticias": ritmo, "telefone": "(84) 99999-0001"}
    caderno.atualizar(esc.banco, esc.ana, cliente["id"], c["versao"], campos=campos)
    return cliente, caso


def rascunho(esc, quem, texto="A perícia foi marcada.", **campos):
    return caderno.registrar(esc.banco, quem, "noticia", {"texto": texto, **campos})["id"]


def da_pagina(web, recado):
    return web.get(recado["link"].removeprefix(URL))


def mudar(esc, quem, i, **campos):
    versao = caderno.ler(esc.banco, quem, i)["versao"]
    return caderno.atualizar(esc.banco, quem, i, versao, campos=campos)


def test_cliente_so_ve_depois_do_ok(esc, web):
    cliente, caso = com_ritmo(esc)
    i = rascunho(esc, esc.eva, caso=caso["id"], falta="Mandar os boletos.")
    n = caderno.ler(esc.banco, esc.eva, i)
    assert n["campos"]["cliente"] == cliente["id"]  # sai do caso
    assert n["titulo"] == "Notícia para João da Silva"
    link = noticias.link_do_cliente(esc.banco, esc.eva, "João da Silva", URL)
    assert "perícia" not in da_pagina(web, link).text

    with pytest.raises(SemPermissao):  # secretaria escreve, não aprova
        trabalho.conferir(esc.banco, esc.eva, i, True)
    with pytest.raises(EstadoProtegido):
        mudar(esc, esc.bruno, i, situacao="aprovada")
    with pytest.raises(EstadoProtegido):
        rascunho(esc, esc.bruno, cliente=cliente["id"], situacao="aprovada")
    with pytest.raises(Invalido):  # não dá para mandar o que ninguém aprovou
        mudar(esc, esc.eva, i, enviada_em=hoje().isoformat())

    r = trabalho.conferir(esc.banco, esc.bruno, i, True, url_publica=URL)
    assert r["whatsapp"].startswith("https://wa.me/5584999990001?text=Ol%C3%A1%2C%20Jo%C3%A3o")
    assert r["link"] in r["recado"]
    pagina = da_pagina(web, r)
    assert "A perícia foi marcada." in pagina.text and "Mandar os boletos." in pagina.text
    assert pagina.headers["cache-control"] == "no-store"
    # a IA que não recebeu a resposta tenta de novo e recebe outro link
    assert trabalho.conferir(esc.banco, esc.bruno, i, True, url_publica=URL)["link"] != r["link"]


def test_texto_aprovado_nao_muda_e_da_para_retirar(esc, web):
    _, caso = com_ritmo(esc)
    i = rascunho(esc, esc.bruno, caso=caso["id"])
    r = trabalho.conferir(esc.banco, esc.bruno, i, True, url_publica=URL)
    with pytest.raises(Conflito):
        mudar(esc, esc.bruno, i, texto="Ganhamos!")
    trabalho.conferir(esc.banco, esc.bruno, i, False, "Data errada")
    assert "perícia" not in da_pagina(web, r).text
    with pytest.raises(Conflito):
        trabalho.conferir(esc.banco, esc.bruno, i, True)


def test_devolvida_volta_para_quem_escreveu_e_nao_some(esc):
    cliente, caso = com_ritmo(esc)
    i = rascunho(esc, esc.eva, caso=caso["id"])
    assert len(conexao.onde_estamos(esc.banco, esc.bruno)["noticias"]["rascunhos"]) == 1
    trabalho.conferir(esc.banco, esc.bruno, i, False, "Diga a data")
    novas = conexao.onde_estamos(esc.banco, esc.eva)["novidades"]
    assert [x["id"] for x in novas if x["motivo"] == "devolvida"] == [i]
    parada = conexao.onde_estamos(esc.banco, esc.bruno)["noticias"]["escrever"]
    assert parada[0]["rascunho"] == i and parada[0]["motivo"] == "Diga a data"
    with pytest.raises(Conflito, match=i):  # não nasce um segundo rascunho
        rascunho(esc, esc.eva, caso=caso["id"])
    mudar(esc, esc.eva, i, texto="A perícia será no dia 12.")
    n = caderno.ler(esc.banco, esc.eva, i)["campos"]
    assert n["situacao"] == "rascunho" and "motivo" not in n


def test_sigiloso_fica_fora(esc, web):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(Invalido, match="sigiloso"):
        rascunho(esc, esc.bruno, caso=caso["id"])
    with pytest.raises(NaoEncontrado):  # quem não vê o caso não fica sabendo dele
        rascunho(esc, esc.carla, caso=caso["id"])


def test_caso_que_vira_sigiloso_sai_da_pagina(esc, web):
    _, caso = com_ritmo(esc)
    i = rascunho(esc, esc.bruno, caso=caso["id"])
    r = trabalho.conferir(esc.banco, esc.bruno, i, True, url_publica=URL)
    mudar(esc, esc.bruno, caso["id"], sigiloso=True)
    assert "perícia" not in da_pagina(web, r).text


def test_o_caso_tem_que_ser_do_cliente(esc):
    _, caso = com_ritmo(esc)
    outro = caderno.registrar(esc.banco, esc.eva, "cliente", {"nome": "Rita Melo"})
    with pytest.raises(Invalido, match="outro cliente"):
        rascunho(esc, esc.bruno, caso=caso["id"], cliente=outro["id"])
    with pytest.raises(Invalido):
        rascunho(esc, esc.bruno)
    with pytest.raises(Invalido):
        caderno.registrar(
            esc.banco,
            esc.eva,
            "noticia",
            {"texto": "Oi", "cliente": outro["id"]},
            visibilidade="privado",
        )


def test_atraso_aparece_ate_ser_mandada(esc):
    cliente, caso = com_ritmo(esc, "quinzenal")

    def minhas(quem=esc.bruno):
        n = conexao.onde_estamos(esc.banco, quem)["noticias"]
        return {k: len(v) for k, v in n.items()}

    assert minhas() == {"rascunhos": 0, "mandar": 0, "escrever": 1}
    assert minhas(esc.carla)["escrever"] == 0  # cada um cuida dos seus
    socia = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("1 cliente sem a notícia combinada: João da Silva (Bruno" in a for a in socia)

    i = rascunho(esc, esc.bruno, caso=caso["id"])
    assert minhas() == {"rascunhos": 1, "mandar": 0, "escrever": 0}
    trabalho.conferir(esc.banco, esc.bruno, i, True)
    # aprovada e não mandada continua à vista, também para a secretaria, e o sócio segue avisado
    assert minhas()["mandar"] == 1 and minhas(esc.eva)["mandar"] == 1
    assert conexao.onde_estamos(esc.banco, esc.ana)["alertas"] == socia
    mudar(esc, esc.eva, i, enviada_em=hoje().isoformat())
    assert minhas() == {"rascunhos": 0, "mandar": 0, "escrever": 0}
    with db.leitura(esc.banco) as con:
        assert noticias.alertas(con, esc.ana) == []
    semana = {n["nome"]: n for n in painel.ver(esc.banco, esc.ana)["semana"]}
    assert semana["Clientes com a notícia em dia"]["valor"] == "1 de 1"

    def ultima_ha(dias):
        with db.transacao(esc.banco) as con:
            dia = (hoje() - timedelta(days=dias)).isoformat()
            caderno.regravar(con, esc.bruno, i, {"enviada_em": dia}, "teste")
        with db.leitura(esc.banco) as con:
            return len(noticias.alertas(con, esc.ana))

    assert ultima_ha(14) == 0 and minhas()["escrever"] == 0
    assert ultima_ha(15) == 0 and minhas()["escrever"] == 1
    assert ultima_ha(22) == 1  # sete dias depois, o sócio fica sabendo


def test_sem_advogado_definido_cabe_ao_socio(esc):
    c = {"nome": "Rita Melo", "noticias": "mensal", "responsavel": esc.eva.pessoa_id}
    caderno.registrar(esc.banco, esc.eva, "cliente", c)
    assert len(conexao.onde_estamos(esc.banco, esc.ana)["noticias"]["escrever"]) == 1


def test_caso_encerrado_nao_cobra_noticia(esc):
    _, caso = com_ritmo(esc)
    mudar(esc, esc.bruno, caso["id"], situacao="encerrado")
    assert conexao.onde_estamos(esc.banco, esc.bruno)["noticias"]["escrever"] == []


def test_ia_escreve_so_do_que_a_tarefa_pede_e_nao_aprova(esc):
    _, caso = com_ritmo(esc)
    with pytest.raises(NaoEncontrado):
        rascunho(esc, esc.robo, caso=caso["id"])
    caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"o_que": "Escrever a notícia", "quem": esc.robo.pessoa_id, "caso": caso["id"]},
    )
    i = rascunho(esc, esc.robo, caso=caso["id"])
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.robo, i, True)


def test_a_proxima_sabe_o_que_ja_foi_dito(esc):
    _, caso = com_ritmo(esc)
    i = rascunho(esc, esc.bruno, caso=caso["id"])
    ler = lambda para: contexto.contexto(esc.banco, esc.bruno, caso["id"], para)  # noqa: E731
    assert ler("cliente")["noticias"] == []
    trabalho.conferir(esc.banco, esc.bruno, i, True)
    assert ler("cliente")["noticias"][0]["texto"] == "A perícia foi marcada."
    assert "noticias" not in ler("equipe")


def test_o_contexto_mostra_a_que_ja_esta_em_rascunho(esc):
    """Para mudar a que existe, em vez de tentar outra e ouvir não (issue 54)."""
    cliente, caso = com_ritmo(esc)
    i = rascunho(esc, esc.bruno, caso=caso["id"])
    for para in ("equipe", "cliente"):
        for alvo in (caso["id"], cliente["id"]):
            dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, alvo, para))
            assert f"`{i}` (versão 1, rascunho), de Bruno" in dito, (para, alvo)
            assert ("A perícia foi marcada." in dito) == (para == "equipe")  # falta o ok
    with pytest.raises(JaExiste, match=rf"{i} \(versão 1\)"):
        rascunho(esc, esc.bruno, caso=caso["id"])
    trabalho.conferir(esc.banco, esc.bruno, i, True)
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "rascunho)" not in dito and "não consta que foi mandada" in dito  # agora é notícia dada


def test_duvida_e_documento_do_cliente_viram_tarefa(esc, web):
    cliente, caso = com_ritmo(esc)
    url = noticias.link_do_cliente(esc.banco, esc.eva, cliente["id"], URL)["link"].removeprefix(URL)
    r = web.post(url, data={"recado": "Preciso ir à perícia?"}, follow_redirects=False)
    assert r.status_code == 303 and "Recebido" in web.get(r.headers["location"]).text
    web.post(url, data={"recado": "Meu RG", "mandou": "1"})
    assert web.post(url, data={"recado": " "}).status_code == 422
    minhas = conexao.onde_estamos(esc.banco, esc.bruno)["minhas_tarefas"]
    titulos = [t["titulo"] for t in minhas]
    assert "Responder João da Silva: “Preciso ir à perícia?”" in titulos
    assert "Conferir o que João da Silva mandou: “Meu RG”" in titulos
    for _ in range(18):  # link vazado não enche a caixa para sempre
        web.post(url, data={"recado": "oi"})
    assert web.get(url).status_code == 404


def test_pagina_nao_executa_o_que_vier_no_texto(esc, web):
    cliente, _ = com_ritmo(esc)
    i = rascunho(esc, esc.bruno, "<script>alert(1)</script>", cliente=cliente["id"])
    r = trabalho.conferir(esc.banco, esc.bruno, i, True, url_publica=URL)
    assert "<script>alert(1)" not in da_pagina(web, r).text


def test_tela_aprova_o_texto_que_estava_na_frente(esc, web):
    _, caso = com_ritmo(esc)
    i = rascunho(esc, esc.eva, caso=caso["id"])
    base = "/v/" + views.gerar(esc.banco, esc.bruno, "caixa")["url"].split("/")[2]
    caixa = web.get(base + "/caixa").text
    assert "1 espera o seu ok" in caixa and base + "/noticias" in caixa
    assert "A perícia foi marcada." in web.get(base + "/noticias").text
    r = web.post(
        base + "/noticia",
        json={"acao": "aprovar", "id": i, "texto": "Perícia dia 12.", "falta": ""},
    ).json()
    assert "Perícia dia 12." in da_pagina(web, r).text
    assert web.post(base + "/noticia", json={"acao": "mandei", "id": i}).status_code == 200
    assert caderno.ler(esc.banco, esc.bruno, i)["campos"]["enviada_em"] == hoje().isoformat()
    vazia = {"acao": "aprovar", "id": rascunho(esc, esc.eva, caso=caso["id"]), "texto": " "}
    assert web.post(base + "/noticia", json=vazia).status_code == 422


def test_so_leitura_nao_aprova(esc, web):
    _, caso = com_ritmo(esc)
    i = rascunho(esc, esc.eva, caso=caso["id"])
    b = esc.bruno
    so_le = acesso.Ator(b.pessoa_id, b.nome, b.papel, "leitura", "ia")
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, so_le, i, True)


def test_entrega_por_link_abre_em_vez_de_baixar(esc, web):
    """Regressão: na caixa de quem confere, o botão tentava baixar um arquivo que não existe."""
    _, caso, _ = esc.caso_completo(participantes=[esc.caio.pessoa_id])
    drive = "https://example.com/drive/minuta"
    t = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"o_que": "Minutar", "quem": esc.caio.pessoa_id, "caso": caso["id"]},
    )
    trabalho.entregar(esc.banco, esc.caio, t["id"], link=drive)
    url = views.gerar(esc.banco, esc.bruno, "caixa")["url"]
    assert re.search(rf'href="{drive}"[^>]*>Abrir', web.get(url).text)
