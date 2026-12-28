"""Gente que se desentende, ou um celular na mão errada: nada grave sem aviso, e tudo o que se pode
desfazer se desfaz (R-387 a R-396)."""

import json
import sqlite3
from datetime import datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import (
    a_decidir,
    agentes,
    caderno,
    chegou,
    conexao,
    contexto,
    convites,
    correio,
    db,
    escritorio,
    espera,
    levar,
    markdown,
    novidades,
    pessoas,
    recados,
    rotinas,
    saida,
    trabalho,
    views,
    voltar,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import (
    Conflito,
    EstadoProtegido,
    Invalido,
    NaoAutenticado,
    NaoEncontrado,
    SemPermissao,
)
from prumo.main import criar_app
from prumo.relogio import FUSO, agora, hoje


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
def nilo(esc: Escritorio) -> Ator:
    """O outro sócio, que já usa o Prumo."""
    p = pessoas.criar_pessoa(esc.banco, "Nilo Reis", "socio", "nilo@teste.adv.br")
    esc.tokens["nilo"] = pessoas.criar_token(esc.banco, p["id"])
    pessoas.autenticar(esc.banco, esc.tokens["nilo"], "ia")
    return Ator(p["id"], "Nilo Reis", "socio", "total", "ia")


def entrou(esc: Escritorio, *quem: str) -> None:
    for x in quem:
        pessoas.autenticar(esc.banco, esc.tokens[x], "ia")


def recados_de(esc: Escritorio, quem: Ator) -> list[str]:
    with db.leitura(esc.banco) as con:
        return [x["texto"] for x in recados.novos(con, quem)]


def contagens(esc: Escritorio, quem: Ator) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return espera.abertas(con, quem)


def papel(esc: Escritorio, quem: Ator) -> tuple[str, int]:
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT papel, ativo FROM pessoa WHERE id = ?", (quem.pessoa_id,))
        return tuple(x.fetchone())


def tirar(esc: Escritorio, quem: Ator, nome: str, **outros) -> dict:
    """Mexe no cadastro pela conversa; sem mais nada, tira da equipe."""
    item = {"nome": nome, **(outros or {"saiu": True})}
    return escritorio.montar_equipe(esc.banco, quem, [item], True)


def prazos(esc: Escritorio, n: int, quem: Ator | None = None) -> list[str]:
    _, _, processo = esc.caso_completo()
    quem = quem or esc.bruno
    return [
        caderno.registrar(
            esc.banco,
            quem,
            "prazo",
            {
                "descricao": f"Peça {i}",
                "processo": processo["id"],
                "responsavel": quem.pessoa_id,
                "data_fatal": dia(20 + i),
            },
        )["id"]
        for i in range(n)
    ]


def campos(esc: Escritorio, nota: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota)["campos"]


# ---------------------------------------------------------------- a contagem (R-387, R-388)


@pytest.mark.parametrize(
    ("pedido", "vale"),
    [
        ("2026-03-10T15:00", "2026-03-12T15:00"),  # terça: quinta, com a quarta inteira no meio
        ("2026-03-13T19:00", "2026-03-16T18:00"),  # sexta à noite: só depois da segunda inteira
        ("2026-03-14T08:00", "2026-03-16T18:00"),
        ("2026-03-12T10:00", "2026-03-16T18:00"),  # quinta: 48 horas cairiam no sábado
        ("2026-12-24T23:00", "2026-12-28T18:00"),  # véspera de Natal
    ],
)
def test_a_contagem_da_tempo_de_alguem_ver(esc: Escritorio, pedido, vale):
    momento = datetime.fromisoformat(pedido).replace(tzinfo=FUSO).isoformat()
    with db.leitura(esc.banco) as con:
        fim = datetime.fromisoformat(espera.ate(con, momento)).astimezone(FUSO)
    assert f"{fim:%Y-%m-%dT%H:%M}" == vale


def test_tirar_um_socio_espera_e_o_proprio_segura(esc: Escritorio, nilo: Ator):
    r = tirar(esc, esc.ana, "Nilo Reis")
    assert "Mudança grande: tirar Nilo Reis da equipe" in " ".join(r["alertas"])
    assert "[espera]" in markdown.equipe_montada(r)
    assert papel(esc, nilo) == ("socio", 1)
    [x] = contagens(esc, nilo)
    abertura = markdown.onde_estamos(conexao.onde_estamos(esc.banco, nilo), "Teste")
    assert abertura.index("Mudança grande contando") < abertura.index("Ana Lima pediu para tirar")
    assert x["id"] in abertura and "sabotagem" not in abertura
    # pedir de novo não abre outra contagem, nem reinicia a primeira
    assert "Já estava contando" in " ".join(tirar(esc, esc.ana, "Nilo Reis")["alertas"])
    assert len(contagens(esc, nilo)) == 1
    dito = a_decidir.responder(esc.banco, nilo, x["id"], "não pode, segura")["mensagem"]
    assert "Segurei" in dito
    assert papel(esc, nilo) == ("socio", 1)
    assert "Nilo Reis segurou" in recados_de(esc, esc.ana)[0]
    with pytest.raises(Conflito, match="Já se resolveu"):
        a_decidir.responder(esc.banco, nilo, x["id"], "pode seguir")


def test_ninguem_segurou_acontece_na_hora_marcada(esc: Escritorio, nilo: Ator, monkeypatch):
    tirar(esc, esc.ana, "Nilo Reis", papel="advogado")
    passo = rotinas.das_esperas(Config(banco=esc.banco))
    passo(datetime.now())
    assert papel(esc, nilo) == ("socio", 1)
    monkeypatch.setenv("PRUMO_HOJE", dia(8))
    passo(datetime.now())
    passo(datetime.now())
    assert papel(esc, nilo) == ("advogado", 1)
    assert any("A contagem acabou" in x for x in recados_de(esc, nilo))
    assert any("A contagem acabou" in x for x in recados_de(esc, esc.ana))


def test_quem_pediu_desiste_mas_nao_libera(esc: Escritorio, nilo: Ator):
    tirar(esc, esc.ana, "Nilo Reis")
    [x] = contagens(esc, esc.ana)
    assert x["minha"] and x["avisados"] == ["Nilo Reis"]
    with pytest.raises(SemPermissao, match="não libera o próprio pedido"):
        a_decidir.responder(esc.banco, esc.ana, x["id"], "pode seguir")
    assert "não vamos" in a_decidir.responder(esc.banco, esc.ana, x["id"], "desistir")["mensagem"]
    assert contagens(esc, nilo) == []


def test_convite_no_nome_do_outro_nao_serve_para_liberar(esc: Escritorio, nilo: Ator):
    """A sócia gera um convite no nome do Nilo, entra como ele e tenta liberar o próprio pedido."""
    convites.convidar(esc.banco, esc.ana, nilo.pessoa_id)
    tirar(esc, esc.ana, "Nilo Reis")
    [x] = contagens(esc, nilo)
    with pytest.raises(SemPermissao, match="refeito há pouco"):
        a_decidir.responder(esc.banco, nilo, x["id"], "pode seguir")
    assert "Segurei" in a_decidir.responder(esc.banco, nilo, x["id"], "segurar")["mensagem"]


def test_quem_perdeu_o_acesso_no_meio_nao_conclui(esc: Escritorio, nilo: Ator, monkeypatch):
    """O celular da sócia caiu na mão de outro: cortado o acesso, o que ele pediu cai junto."""
    tirar(esc, esc.ana, "Nilo Reis")
    convites.tirar_acesso(esc.banco, nilo, esc.ana.pessoa_id)
    monkeypatch.setenv("PRUMO_HOJE", dia(8))
    espera.vencer(esc.banco)
    assert papel(esc, nilo) == ("socio", 1)
    assert any("Não deu para tirar" in x for x in recados_de(esc, nilo))


def test_o_que_nao_espera(esc: Escritorio, nilo: Ator):
    entrou(esc, "bruno")
    tirar(esc, esc.ana, "Bruno Costa")  # uma demissão não espera
    assert papel(esc, esc.bruno) == ("advogado", 0)
    assert any("tirou Bruno Costa da equipe" in x for x in recados_de(esc, nilo))
    r = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    assert "espera" not in r


def test_enquanto_o_escritorio_se_monta_nada_conta(esc: Escritorio):
    """O outro sócio foi cadastrado e nunca entrou: não teria como segurar."""
    p = pessoas.criar_pessoa(esc.banco, "Nilo Reis", "socio", None)
    tirar(esc, esc.ana, "Nilo Reis")
    assert papel(esc, Ator(p["id"], "Nilo", "socio")) == ("socio", 0)


def test_passar_tudo_de_quem_esta_na_equipe(esc: Escritorio):
    entrou(esc, "bruno", "dora")
    [p] = prazos(esc, 1)
    r = saida.passar_tudo(esc.banco, esc.ana, esc.bruno.pessoa_id, "Carla", confirmar=True)
    assert "Mudança grande" in markdown.saida(r)
    assert campos(esc, p)["responsavel"] == esc.bruno.pessoa_id
    [x] = contagens(esc, esc.dora)  # a controladoria também segura ou libera
    dito = a_decidir.responder(esc.banco, esc.dora, x["id"], "pode")["mensagem"]
    assert "Dora Melo liberou" in dito
    assert campos(esc, p)["responsavel"] == esc.carla.pessoa_id
    assert any(
        "passou para Carla Dias o que estava com você" in x for x in recados_de(esc, esc.bruno)
    )


def test_sigilo_de_caso_de_outro(esc: Escritorio):
    entrou(esc, "bruno")
    _, caso, _ = esc.caso_completo(sigiloso=True)
    versao = caderno.ler(esc.banco, esc.ana, caso["id"])["versao"]
    r = caderno.atualizar(
        esc.banco, esc.ana, caso["id"], versao, {"sigiloso": False, "area": "Bancário"}
    )
    assert "tirar o sigilo de Revisional FIES" in " ".join(r["alertas"])
    assert campos(esc, caso["id"])["sigiloso"] is True
    assert campos(esc, caso["id"])["area"] == "Bancário"  # o resto do pedido não esperou
    [x] = contagens(esc, esc.bruno)
    a_decidir.responder(esc.banco, esc.bruno, x["id"], "pode seguir")
    assert not campos(esc, caso["id"]).get("sigiloso")
    # do próprio responsável, na hora
    _, dele, _ = esc.caso_completo(sigiloso=True)
    caderno.atualizar(esc.banco, esc.bruno, dele["id"], None, {"sigiloso": False})
    assert not campos(esc, dele["id"]).get("sigiloso")


def test_levar_tudo_conta_uma_vez_e_depois_vale_uma_semana(esc: Escritorio, nilo: Ator):
    cliente, _, _ = esc.caso_completo()
    for pedir in (
        lambda: levar.baixar(esc.banco, esc.ana, "Teste"),
        lambda: agentes.levar_para(esc.banco, esc.ana, "Projuris"),
        lambda: agentes.copiar_para(esc.banco, esc.ana),
    ):
        with pytest.raises(espera.Espera, match="levar todos os dados"):
            pedir()
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM link WHERE modelo = 'agente'").fetchall()
        assert not con.execute("SELECT 1 FROM pessoa WHERE nome LIKE 'Envio%'").fetchall()
    # o que é de um cliente só não espera
    assert agentes.levar_para(esc.banco, esc.ana, "Projuris", cliente["id"])["url"]
    [x] = contagens(esc, nilo)
    a_decidir.responder(esc.banco, nilo, x["id"], "pode seguir")
    levar.baixar(esc.banco, esc.ana, "Teste").close()
    assert agentes.copiar_para(esc.banco, esc.ana)["url"]


# ---------------------------------------------------------------- o freio (R-389)


@pytest.mark.parametrize("via", ["ia", "view"])
def test_o_decimo_primeiro_espera_o_ok_na_ia_e_na_tela(esc: Escritorio, nilo: Ator, via):
    todos = prazos(esc, 13)
    ana = Ator(esc.ana.pessoa_id, "Ana Lima", "socio", "total", via)
    for p in todos[:10]:
        trabalho.encerrar(esc.banco, ana, p, "dispensado", "acordo")
    with pytest.raises(espera.Espera, match="esperam o ok de .*Nilo Reis"):
        trabalho.encerrar(esc.banco, ana, todos[10], "dispensado", "acordo")
    assert campos(esc, todos[10])["situacao"] == "cadastrado"
    # o trabalho dela não para, e o de IA e tela contam juntos
    [meu] = prazos(esc, 1, ana)
    trabalho.encerrar(esc.banco, ana, meu, "dispensado", "acordo")
    [x] = contagens(esc, nilo)
    assert "10 itens de outras pessoas" in x["texto"]
    a_decidir.responder(esc.banco, nilo, x["id"], "pode seguir")
    trabalho.encerrar(esc.banco, ana, todos[10], "dispensado", "acordo")


def test_segurar_a_serie_mantem_o_freio(esc: Escritorio, nilo: Ator):
    todos = prazos(esc, 11)
    for p in todos[:10]:
        trabalho.encerrar(esc.banco, esc.ana, p, "dispensado", "acordo")
    with pytest.raises(espera.Espera):
        trabalho.encerrar(esc.banco, esc.ana, todos[10], "dispensado", "acordo")
    a_decidir.responder(esc.banco, nilo, contagens(esc, nilo)[0]["id"], "segura")
    with pytest.raises(espera.Espera):
        trabalho.encerrar(esc.banco, esc.ana, todos[10], "dispensado", "acordo")


def test_ciencia_em_serie_no_caso_do_colega(esc: Escritorio):
    entrou(esc, "bruno", "dora")
    _, _, processo = esc.caso_completo()
    pubs = [
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "publicacao",
            {"processo": processo["id"], "data": dia(-1), "teor": f"Ato {i} do juiz."},
        )["id"]
        for i in range(24)
    ]
    for p in pubs[:10]:
        chegou.triar(esc.banco, esc.carla, p, "ciencia", motivo="lida")
    with pytest.raises(espera.Espera):
        chegou.triar(esc.banco, esc.carla, pubs[10], "ciencia", motivo="lida")
    avisado = [x["frase"] for x in conexao.onde_estamos(esc.banco, esc.bruno)["novidades"]]
    assert sum("deu por lida" in x for x in avisado) == 10
    for p in pubs[10:22]:  # triar é o trabalho da controladoria
        chegou.triar(esc.banco, esc.dora, p, "ciencia", motivo="lida")


# ---------------------------------------------------------------- dispensado por outro (R-392)


def test_o_prazo_que_outro_dispensou_nao_some(esc: Escritorio):
    a, b = prazos(esc, 2)
    r = trabalho.encerrar(esc.banco, esc.ana, a, "dispensado", "acordo assinado")
    assert "Avisei Bruno Costa" in r["mensagem"]
    d = conexao.onde_estamos(esc.banco, esc.bruno)
    [x] = [x for x in d["para_conferir"] if x["tipo"] == "dispensa"]
    assert (x["id"], x["de"], x["motivo"]) == (a, "Ana Lima", "acordo assinado")
    dito = markdown.onde_estamos(d, "Teste")
    assert "Ana Lima dispensou no lugar do responsável" in dito
    assert not [n for n in d["novidades"] if n["motivo"] == "dispensou"]  # sem repetir
    # quem dispensou não confirma; quem não é do caso, também não
    for quem in (esc.ana, esc.carla):
        with pytest.raises(SemPermissao):
            trabalho.conferir(esc.banco, quem, a, True)
    trabalho.conferir(esc.banco, esc.bruno, a, True)
    assert campos(esc, a)["situacao"] == "dispensado" and "dispensado_por" not in campos(esc, a)
    assert not conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"]
    # não estava certo: volta a correr, e quem dispensou fica sabendo
    trabalho.encerrar(esc.banco, esc.ana, b, "dispensado", "acordo")
    trabalho.conferir(esc.banco, esc.bruno, b, False, "o acordo não foi homologado")
    assert campos(esc, b)["situacao"] == "cadastrado"
    frases = [x["frase"] for x in conexao.onde_estamos(esc.banco, esc.ana)["novidades"]]
    assert any("reabriu o prazo que você tinha dispensado" in x for x in frases)


def test_o_responsavel_reabre_e_ninguem_marca_na_mao(esc: Escritorio):
    [p] = prazos(esc, 1)
    trabalho.encerrar(esc.banco, esc.ana, p, "dispensado", "acordo")
    trabalho.encerrar(esc.banco, esc.bruno, p, "reaberto", "o acordo caiu")
    assert campos(esc, p)["situacao"] == "cadastrado"
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.bruno, p, None, {"dispensado_por": esc.ana.pessoa_id})
    # o que ele mesmo dispensou continua com quem controla
    trabalho.encerrar(esc.banco, esc.bruno, p, "dispensado", "acordo")
    assert "dispensado_por" not in campos(esc, p)
    with pytest.raises(SemPermissao):
        trabalho.encerrar(esc.banco, esc.bruno, p, "reaberto", "o acordo caiu")


# ---------------------------------------------------------------- acesso e cadastro (R-390, R-391)


def entrar_como(esc: Escritorio, quem: Ator, convidou: Ator, programa: str = "Claude") -> str:
    url = convites.convidar(esc.banco, convidou, quem.pessoa_id)["url"]
    codigo = convites.novo_codigo(esc.banco, url.rsplit("/", 1)[1], "total")
    return convites.trocar_codigo(esc.banco, codigo, programa)["token"]


def test_entraram_no_seu_nome(esc: Escritorio, nilo: Ator):
    entrar_como(esc, esc.bruno, esc.ana)  # a primeira vez é dele: só o e-mail conta
    assert recados_de(esc, esc.bruno) == []
    dele = entrar_como(esc, esc.bruno, esc.ana, "ChatGPT")
    [texto] = recados_de(esc, esc.bruno)
    assert "por ChatGPT, com o convite que Ana Lima gerou" in texto and "Claude" in texto
    conexao.marcar_visto(esc.banco, esc.bruno)  # ler a lista não é responder
    with db.leitura(esc.banco) as con:
        [x] = recados.novos(con, esc.bruno)
    intruso = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].split("/")[2]
    r = a_decidir.responder(esc.banco, esc.bruno, x["id"], "não fui eu")
    assert "Cortei o acesso de ChatGPT" in r["mensagem"]
    with pytest.raises(NaoAutenticado):
        pessoas.autenticar(esc.banco, dele, "ia")
    with pytest.raises(NaoEncontrado):
        views.abrir(esc.banco, intruso, "caixa")
    pessoas.autenticar(esc.banco, esc.tokens["bruno"], "ia")  # o que ele reconhece continua
    assert any("Bruno Costa não reconheceu" in x for x in recados_de(esc, nilo))


def test_convite_proprio_nao_pergunta(esc: Escritorio):
    entrar_como(esc, esc.ana, esc.ana)
    entrar_como(esc, esc.ana, esc.ana, "ChatGPT")
    assert recados_de(esc, esc.ana) == []


def test_mexeram_em_voce_voce_sabe(esc: Escritorio, nilo: Ator):
    dele = {"id": esc.bruno.pessoa_id, "papel": "advogado", "email": "outro@teste.adv.br"}
    tirar(esc, esc.ana, "Bruno Costa", oab="RN 1", **dele)
    [texto] = recados_de(esc, esc.bruno)
    assert "OAB, de vazio para RN 1" in texto and "bruno@teste.adv.br para outro@" in texto
    escritorio.mudar_acesso(esc.banco, esc.ana, esc.bruno.pessoa_id, False)
    assert any("só os casos em que está" in x for x in recados_de(esc, esc.bruno))
    d = novidades.consultar(esc.banco, esc.bruno)
    assert [x for x in d["avisos"] if x["tipo"] == "recado"]
    assert not [
        x
        for x in novidades.consultar(esc.banco, esc.bruno, d["cursor"])["avisos"]
        if x["tipo"] == "recado"
    ]
    conexao.marcar_visto(esc.banco, esc.bruno)
    assert recados_de(esc, esc.bruno) == []
    tirar(esc, esc.ana, "Carla Dias", papel="socio")
    assert any("Carla Dias agora é sócio(a), por Ana Lima" in x for x in recados_de(esc, nilo))


@pytest.fixture
def cfg(esc: Escritorio) -> Config:
    return Config(
        banco=esc.banco,
        escritorio="Escritório Teste",
        url_publica="https://prumo.example",
        email_servidor="smtp.example",
        email_de="prumo@example.com",
    )


def cartas(esc: Escritorio, cfg: Config) -> list[tuple[str, str, str]]:
    """O que o carteiro manda num passo."""
    saiu = []
    c = correio.Carteiro(esc.banco, cfg, lambda m: None)
    c.enviar = lambda _cfg, para, assunto, corpo: saiu.append((para, assunto, corpo)) or ""
    c.passo(datetime.combine(hoje(), datetime.min.time()).replace(hour=22))  # nem à noite espera
    return saiu


def test_trocaram_o_email_e_o_antigo_traz_de_volta(esc: Escritorio, nilo: Ator, cfg: Config):
    tirar(esc, esc.ana, "Nilo Reis", id=nilo.pessoa_id, email="outro@golpe.example")
    [(para, assunto, corpo)] = cartas(esc, cfg)
    assert para == "nilo@teste.adv.br" and assunto == "Prumo: mexeram no seu acesso"
    assert cartas(esc, cfg) == []  # uma vez só
    link = corpo.split("https://prumo.example")[1].split()[0]
    convites.tirar_acesso(esc.banco, esc.ana, nilo.pessoa_id)  # nem cortando fecham a volta
    web = TestClient(criar_app(cfg), follow_redirects=False)
    assert "Não fui eu" in web.get(link).text
    with db.leitura(esc.banco) as con:  # abrir não muda nada: o leitor de e-mail abre sozinho
        assert recados.email_de(con, nilo.pessoa_id) == "outro@golpe.example"
    r = web.post(link)
    assert r.status_code == 303 and "/convite/" in r.headers["location"]
    with db.leitura(esc.banco) as con:
        assert recados.email_de(con, nilo.pessoa_id) == "nilo@teste.adv.br"
    assert web.post(link).status_code == 404
    assert any("voltou pelo próprio e-mail" in x for x in recados_de(esc, esc.ana))


def test_trocar_o_email_duas_vezes_nao_rouba_a_volta(esc: Escritorio, nilo: Ator, cfg: Config):
    """O segundo aviso vai ao endereço de quem trocou: dali não se libera nada, nem se fecha a
    volta do dono de verdade."""
    links = {}
    for novo in ("um@golpe.example", "dois@golpe.example"):
        tirar(esc, esc.ana, "Nilo Reis", id=nilo.pessoa_id, email=novo)
        for para, _, corpo in cartas(esc, cfg):
            links[para] = corpo.split("https://prumo.example")[1].split()[0]
    tirar(esc, esc.ana, "Nilo Reis")
    web = TestClient(criar_app(cfg), follow_redirects=False)
    assert web.post(links["um@golpe.example"]).status_code == 303
    [x] = contagens(esc, nilo)
    with pytest.raises(SemPermissao, match="refeito há pouco"):
        a_decidir.responder(esc.banco, nilo, x["id"], "pode seguir")
    assert web.post(links["nilo@teste.adv.br"]).status_code == 303
    with db.leitura(esc.banco) as con:
        assert recados.email_de(con, nilo.pessoa_id) == "nilo@teste.adv.br"
    assert papel(esc, nilo) == ("socio", 1)


def test_quem_saiu_nao_recebe_carta_nem_volta(esc: Escritorio, nilo: Ator, cfg: Config):
    entrou(esc, "bruno")
    convites.tirar_acesso(esc.banco, esc.ana, esc.bruno.pessoa_id)
    tirar(esc, esc.ana, "Bruno Costa")
    assert not [x for x in cartas(esc, cfg) if x[0].startswith("bruno")]


def test_a_carta_que_nao_sai_tenta_de_novo(esc: Escritorio, nilo: Ator, cfg: Config):
    tirar(esc, esc.ana, "Nilo Reis")
    c = correio.Carteiro(esc.banco, cfg, lambda m: None)
    c.enviar = lambda *_: "fora do ar"
    c.passo(datetime.now().replace(hour=10))
    with db.transacao(esc.banco) as con:
        [x] = con.execute("SELECT * FROM recado WHERE para_email IS NOT NULL").fetchall()
        assert x["falhas"] == 1 and x["tentar_em"] > agora() and not x["enviado_em"]
        con.execute("UPDATE recado SET tentar_em = NULL")
    [(para, assunto, corpo)] = cartas(esc, cfg)
    assert para == "nilo@teste.adv.br" and "uma mudança grande" in assunto and "segura" in corpo


# ---------------------------------------------------------------- a prova (R-393, R-395)


def test_o_historico_nao_se_altera(esc: Escritorio):
    esc.caso_completo()
    for sql in ("UPDATE evento SET pessoa_id = NULL", "DELETE FROM evento"):
        with pytest.raises(sqlite3.IntegrityError, match="histórico"), db.transacao(esc.banco) as c:
            c.execute(sql)


def test_o_pacote_leva_a_trava_junto(esc: Escritorio, tmp_path):
    esc.caso_completo()
    caderno.registrar(
        esc.banco, esc.bruno, "conhecimento", {"titulo": "Meu"}, "Meu", "x", visibilidade="privado"
    )
    levar.pacote(esc.banco, tmp_path / "p.zip", esc.ana)
    import zipfile

    zipfile.ZipFile(tmp_path / "p.zip").extract("prumo.db", tmp_path / "fora")
    con = sqlite3.connect(tmp_path / "fora" / "prumo.db")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM evento")
    con.close()


def test_a_publicacao_nao_muda(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    dados = {"processo": processo["id"], "data": dia(-1), "teor": "Réplica em 15 dias."}
    pub = caderno.registrar(esc.banco, esc.bruno, "publicacao", dados)["id"]
    caderno.atualizar(esc.banco, esc.bruno, pub, None, {"teor": "Réplica em 15 dias úteis."})
    for quem, muda in ((esc.ana, {"teor": "Nada a fazer."}), (esc.dora, {"data": dia(-9)})):
        with pytest.raises(Conflito, match="são a prova"):
            caderno.atualizar(esc.banco, quem, pub, None, muda)
    chegou.triar(esc.banco, esc.bruno, pub, "ciencia", motivo="lida")
    with pytest.raises(Conflito, match="são a prova"):  # já tratada, nem quem registrou
        caderno.atualizar(esc.banco, esc.bruno, pub, None, {"teor": "Outra coisa."})


def test_o_que_houve_com_este_prazo(esc: Escritorio):
    [p] = prazos(esc, 1)
    trabalho.encerrar(esc.banco, esc.ana, p, "dispensado", "acordo assinado")
    dito = markdown.linha_do_tempo(contexto.linha_do_tempo(esc.banco, esc.bruno, p))
    for x in (
        "Ana Lima via",
        "situacao de cadastrado para dispensado",
        "acordo assinado",
        "Bruno Costa: Ana Lima dispensou um prazo seu",
        "**não viu**",
    ):
        assert x in dito, dito
    conexao.marcar_visto(esc.banco, esc.bruno)
    dito = markdown.linha_do_tempo(contexto.linha_do_tempo(esc.banco, esc.ana, p))
    assert "Bruno Costa: Ana Lima dispensou um prazo seu: está certo? · visto em" in dito


# ---------------------------------------------------------------- desfazer em bloco (R-394)


def test_desfaz_o_que_uma_pessoa_fez(esc: Escritorio):
    a, b, c = prazos(esc, 3)
    _, caso, _ = esc.caso_completo()
    tarefa = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"o_que": "Ligar", "quem": esc.bruno.pessoa_id},
        corpo_md="x",
    )["id"]
    antes = {x: campos(esc, x) for x in (a, b, c, caso["id"])}
    ontem = agora()
    trabalho.encerrar(esc.banco, esc.ana, a, "dispensado", "x")
    r = trabalho.encerrar(esc.banco, esc.ana, b, "perdido", "x")
    sim = r["mensagem"].split("confirmar='")[1][:6]
    trabalho.encerrar(esc.banco, esc.ana, b, "perdido", "x", confirmar=sim)
    caderno.atualizar(esc.banco, esc.ana, caso["id"], None, {"area": "outra"}, corpo_md="apagado")
    caderno.atualizar(esc.banco, esc.ana, caso["id"], None, {"area": "mais outra"})
    caderno.tirar(esc.banco, esc.ana, tarefa)
    nova = caderno.registrar(
        esc.banco, esc.ana, "tarefa", {"o_que": "Lixo", "quem": esc.bruno.pessoa_id}
    )["id"]
    trabalho.encerrar(esc.banco, esc.ana, c, "dispensado", "x")
    trabalho.conferir(esc.banco, esc.bruno, c, True)  # o Bruno mexeu depois: fica como está
    pedido = f"Ana desde {_local(ontem)}"
    with pytest.raises(SemPermissao):
        voltar.desfazer(esc.banco, esc.carla, pedido)
    ensaio = voltar.desfazer(esc.banco, esc.dora, pedido)
    dito = markdown.voltar(ensaio)
    assert "Nada foi gravado" in dito and "Bruno Costa mexeu depois" in dito
    assert {x["id"] for x in ensaio["voltam"]} == {a, b, caso["id"], tarefa, nova}
    assert campos(esc, a)["situacao"] == "dispensado"
    r = voltar.desfazer(esc.banco, esc.dora, pedido, gravar=True)
    assert len(r["voltam"]) == 5 and [x["id"] for x in r["ficam"]] == [c]
    for x in (a, b, caso["id"]):
        assert campos(esc, x) == antes[x]
    assert caderno.ler(esc.banco, esc.ana, tarefa)["corpo_md"] == "x"
    with pytest.raises(Exception, match="(?i)não encontr|saiu"):
        caderno.ler(esc.banco, esc.bruno, nova)
    [texto] = recados_de(esc, esc.ana)
    assert "Dora Melo voltou a como estavam 5" in texto


def test_o_bloco_tambem_se_desfaz(esc: Escritorio, monkeypatch):
    [a] = prazos(esc, 1)
    instante = f"{agora()[:17]}00+00:00"  # tudo no segundo zero do minuto: período não é vazio
    monkeypatch.setattr(voltar, "agora", lambda: instante)
    monkeypatch.setattr(caderno, "agora", lambda: instante)
    inicio = _local(instante)
    trabalho.encerrar(esc.banco, esc.ana, a, "dispensado", "x")
    voltar.desfazer(esc.banco, esc.dora, f"Ana desde {inicio}", gravar=True)
    assert campos(esc, a)["situacao"] == "cadastrado"
    voltar.desfazer(esc.banco, esc.dora, f"Dora desde {inicio}", gravar=True)
    assert campos(esc, a)["situacao"] == "dispensado"


def test_desfaz_o_proprio_e_recusa_o_que_nao_entende(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    caderno.atualizar(esc.banco, esc.carla, caso["id"], None, {"area": "outra"})
    r = voltar.desfazer(esc.banco, esc.carla, f"Carla desde {dia(0)}", gravar=True)
    assert [x["id"] for x in r["voltam"]] == [caso["id"]]
    for pedido in ("Carla desde ontem", f"Carla desde {dia(-90)}", f"Carla desde {dia(3)}"):
        with pytest.raises(Invalido):
            voltar.desfazer(esc.banco, esc.carla, pedido)
    assert voltar.e_pedido("Ana desde 2026-12-26T18:00 até 2026-12-27")
    assert not voltar.e_pedido("caso_12345678") and not voltar.e_pedido("arr_12345678")


def _local(quando: str) -> str:
    return f"{datetime.fromisoformat(quando).astimezone(FUSO):%Y-%m-%dT%H:%M}"


# ---------------------------------------------------------------- na tela


def test_a_lista_mostra_e_responde(esc: Escritorio, nilo: Ator, cfg: Config):
    web = TestClient(criar_app(cfg))
    [p] = prazos(esc, 1)
    tirar(esc, esc.ana, "Nilo Reis")
    entrar_como(esc, nilo, esc.ana, "ChatGPT")
    lista = views.gerar(esc.banco, nilo, "caixa")["caminho"]
    html = web.get(lista).text
    assert "Ana Lima pediu para tirar Nilo Reis da equipe" in html and "Segurar" in html
    assert "Não fui eu" in html and "coisas esperam por você" in html
    base = lista.rsplit("/", 1)[0]
    [x] = contagens(esc, nilo)
    r = web.post(f"{base}/pendencias", json={"id": x["id"], "resposta": "segurar"})
    assert "Segurei" in r.json()["mensagem"]
    with db.leitura(esc.banco) as con:
        [y] = [y for y in recados.novos(con, nilo) if y["nao_fui_eu"]]
    r = web.post(f"{base}/pendencias", json={"id": y["id"], "resposta": "não fui eu"})
    assert "Cortei" in r.json()["mensagem"]
    assert web.get(lista).status_code == 200  # o link por onde respondeu continua
    trabalho.encerrar(esc.banco, esc.ana, p, "dispensado", "acordo")
    dele = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    assert "Ana dispensou um prazo seu" in web.get(dele).text
    minha = web.get(views.gerar(esc.banco, esc.ana, "caixa")["caminho"]).text
    assert "Nilo Reis segurou" in minha
    assert json.dumps("sabotagem") not in html
