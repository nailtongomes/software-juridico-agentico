"""Semana 3: caixa, pedidos (R-87), passagem (R-88), ausência (R-89), menções, quem sabe."""

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import agenda, caderno, conexao, contexto, markdown, pedidos, views
from prumo.config import Config
from prumo.erros import Conflito, EstadoProtegido, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app

DIA = "2026-03-10"
NOTA = {
    "quadro": "Contestação apresentada, aguardando réplica.",
    "pendencias": "Juntar extrato do banco.",
    "riscos": "Cliente demora a responder.",
    "proximos_passos": "Ligar para o João e pedir o extrato.",
}


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", DIA)


def reg(esc, autor, tipo, corpo_md="", /, **campos):
    return conexao.registrar(esc.banco, autor, tipo, campos=campos, corpo_md=corpo_md)


def caixa(esc, quem):
    return conexao.onde_estamos(esc.banco, quem)


def motivos(esc, quem):
    return [n["motivo"] for n in caixa(esc, quem)["novidades"]]


def campos(esc, quem, nota):
    return caderno.ler(esc.banco, quem, nota["id"])["campos"]


def caso_com_trabalho(esc, **kw):
    _, caso, processo = esc.caso_completo(**kw)
    prazo = reg(
        esc,
        esc.bruno,
        "prazo",
        descricao="Réplica",
        processo=processo["id"],
        responsavel="Bruno",
        data_fatal="2026-03-13",
    )
    tarefa = reg(esc, esc.bruno, "tarefa", o_que="Pedir extrato", quem="Bruno", caso=caso["id"])
    comp = reg(
        esc,
        esc.bruno,
        "compromisso",
        o_que="Audiência",
        quando="2026-03-12T10:00",
        dono="Bruno",
        caso=caso["id"],
    )
    return caso, prazo, tarefa, comp


# ------------------------------------------------------------ critério de pronto da semana 3


def test_carla_assume_o_caso_so_com_a_passagem(esc: Escritorio):
    caso, prazo, tarefa, comp = caso_com_trabalho(esc)
    rascunho = conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **NOTA)
    assert len(rascunho["vai_junto"]) == 3
    # rascunho não muda nada: continua com Bruno, e Carla não é avisada
    assert campos(esc, esc.ana, caso)["responsavel"] == esc.bruno.pessoa_id
    assert motivos(esc, esc.carla) == []
    assert len(caixa(esc, esc.bruno)["passagens_para_confirmar"]) == 1

    r = conexao.passar(esc.banco, esc.bruno, confirmar=rascunho["id"])
    assert r["foi_junto"] == 3
    assert campos(esc, esc.ana, caso)["responsavel"] == esc.carla.pessoa_id
    assert campos(esc, esc.ana, prazo)["responsavel"] == esc.carla.pessoa_id
    assert campos(esc, esc.ana, tarefa)["quem"] == esc.carla.pessoa_id
    assert campos(esc, esc.ana, comp)["dono"] == esc.carla.pessoa_id

    # uma novidade só (não quatro), e o contexto traz a nota de Bruno
    assert motivos(esc, esc.carla) == ["passagem"]
    texto = markdown.contexto(contexto.contexto(esc.banco, esc.carla, caso["id"]))
    assert "Passagem de Bruno Costa para Carla Dias" in texto
    assert all(v in texto for v in NOTA.values())
    # e nada disso vai para o cliente
    do_cliente = markdown.contexto(contexto.contexto(esc.banco, esc.carla, caso["id"], "cliente"))
    assert "Passagem" not in do_cliente and NOTA["riscos"] not in do_cliente


def test_passagem_exige_nota_completa_e_quem_pode(esc: Escritorio):
    caso, prazo, _, comp = caso_com_trabalho(esc)
    with pytest.raises(Invalido, match="riscos"):
        conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **{**NOTA, "riscos": " "})
    with pytest.raises(SemPermissao):  # Carla não toma o caso de Bruno
        conexao.passar(esc.banco, esc.carla, caso["id"], "Carla", **NOTA)
    with pytest.raises(Invalido):  # caso não vai para a secretaria
        conexao.passar(esc.banco, esc.bruno, caso["id"], "Eva", **NOTA)
    with pytest.raises(Invalido):
        conexao.passar(esc.banco, esc.bruno, comp["id"], "Carla", **NOTA)
    with pytest.raises(EstadoProtegido):  # não se contorna pelo registrar
        reg(esc, esc.bruno, "passagem", item=caso["id"], de="Bruno", para="Carla")
    # controladoria redistribui prazo, mas não caso
    r = conexao.passar(esc.banco, esc.dora, prazo["id"], "Carla", **NOTA)
    conexao.passar(esc.banco, esc.dora, confirmar=r["id"])
    with pytest.raises(SemPermissao):
        conexao.passar(esc.banco, esc.dora, caso["id"], "Carla", **NOTA)


def test_passagem_confirmada_uma_vez_por_quem_passa(esc: Escritorio):
    caso, *_ = caso_com_trabalho(esc)
    velho = conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **NOTA)
    novo = conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **NOTA)
    with pytest.raises(Conflito):  # o rascunho novo substitui o velho
        conexao.passar(esc.banco, esc.bruno, confirmar=velho["id"])
    with pytest.raises(SemPermissao):
        conexao.passar(esc.banco, esc.carla, confirmar=novo["id"])
    versao = caderno.ler(esc.banco, esc.bruno, novo["id"])["versao"]
    with pytest.raises(EstadoProtegido):  # a nota não se edita por fora
        caderno.atualizar(esc.banco, esc.bruno, novo["id"], versao, {"riscos": "nenhum"})
    conexao.passar(esc.banco, esc.bruno, confirmar=novo["id"])
    with pytest.raises(Conflito):
        conexao.passar(esc.banco, esc.bruno, confirmar=novo["id"])


def test_passar_caso_sigiloso(esc: Escritorio):
    caso, prazo, *_ = caso_com_trabalho(esc, sigiloso=True)
    with pytest.raises(SemPermissao):  # só o prazo, para quem não vê o caso
        conexao.passar(esc.banco, esc.bruno, prazo["id"], "Carla", **NOTA)
    r = conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **NOTA)
    with pytest.raises(NaoEncontrado):  # rascunho não abre o sigilo
        caderno.ler(esc.banco, esc.carla, caso["id"])
    conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])
    assert caderno.ler(esc.banco, esc.carla, caso["id"])
    assert caderno.ler(esc.banco, esc.bruno, caso["id"])  # segue como participante


# ------------------------------------------------------------ pedidos


def test_pedido_vai_e_volta(esc: Escritorio):
    p = reg(esc, esc.bruno, "pedido", o_que="Revisar minuta", para="Carla", ate_quando=DIA)
    recebido = caixa(esc, esc.carla)["pedidos_para_mim"][0]
    assert (recebido["de"], recebido["quando"]) == ("Bruno Costa", "hoje")

    with pytest.raises(SemPermissao):
        pedidos.responder(esc.banco, esc.dora, p["id"], "aceito")
    with pytest.raises(Invalido):  # atendido pede resposta
        pedidos.responder(esc.banco, esc.carla, p["id"], "atendido")
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.carla, p["id"], 1, {"resposta": "ok"})
    pedidos.responder(esc.banco, esc.carla, p["id"], "aceito")
    assert caixa(esc, esc.bruno)["pedidos_que_fiz"][0]["situacao"] == "aceito"
    pedidos.responder(esc.banco, esc.carla, p["id"], "atendido", "Está ótima.")

    assert caixa(esc, esc.carla)["pedidos_para_mim"] == []
    assert motivos(esc, esc.bruno) == ["pedido_atendido", "pedido_aceito"]
    with pytest.raises(Conflito):
        pedidos.responder(esc.banco, esc.carla, p["id"], "recusado", "mudei de ideia")
    conexao.marcar_visto(esc.banco, esc.bruno)
    assert motivos(esc, esc.bruno) == []


def test_so_quem_pediu_cancela(esc: Escritorio):
    p = reg(esc, esc.bruno, "pedido", o_que="Revisar", para="Carla")
    with pytest.raises(SemPermissao):
        pedidos.responder(esc.banco, esc.carla, p["id"], "cancelado")
    pedidos.responder(esc.banco, esc.bruno, p["id"], "cancelado")
    assert motivos(esc, esc.carla) == ["pedido_cancelado"]


def test_pedido_vencido_aparece_para_o_socio(esc: Escritorio):
    reg(esc, esc.bruno, "pedido", o_que="Revisar", para="Carla", ate_quando="2026-03-08")
    assert caixa(esc, esc.bruno)["pedidos_que_fiz"][0]["quando"] == "venceu há 2 dias"
    for quem in (esc.ana, esc.dora):  # quem cuida do escritório vê uma vez só, com nome
        d = caixa(esc, quem)
        (parado,) = [f for f in d["dia"]["espera"] if f["tipo"] == "escritorio"]
        (g,) = parado["x"]["lista"]
        assert g["titulo"] == "Pedido sem resposta" and g["itens"][0]["quem"] == "Carla Dias"
        assert not [a for a in d["alertas"] if "Revisar" in a]


def test_pedido_nao_vaza_caso_sigiloso(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(SemPermissao):
        reg(esc, esc.bruno, "pedido", o_que="Olhar", para="Carla", caso=caso["id"])


# ------------------------------------------------------------ novidades e menções


def test_agenda_dos_outros_vira_novidade(esc: Escritorio):
    c = reg(esc, esc.eva, "compromisso", o_que="Visita", quando=f"{DIA}T09:00", dono="Bruno")
    reg(esc, esc.bruno, "tarefa", o_que="Minha", quem="Bruno")  # o que eu mesmo faço, não
    assert motivos(esc, esc.bruno) == ["agenda"]
    conexao.marcar_visto(esc.banco, esc.bruno)
    agenda.mover(esc.banco, esc.eva, c["id"], quando=f"{DIA}T11:00")
    agenda.mover(esc.banco, esc.eva, c["id"], quando=f"{DIA}T12:00")
    assert motivos(esc, esc.bruno) == ["remarcado"]  # duas mudanças, uma novidade
    agenda.mover(esc.banco, esc.eva, c["id"], dono="Carla")
    assert "saiu_da_agenda" in motivos(esc, esc.bruno)
    assert motivos(esc, esc.carla) == ["agenda"]


def test_mencao_avisa_so_quem_pode_ver(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    r = reg(esc, esc.bruno, "comentario", "@Carla Dias e @ana, vejam", sobre=caso["id"])
    assert motivos(esc, esc.ana) == ["mencao"]
    assert "vejam" in markdown.onde_estamos(caixa(esc, esc.ana), "X")
    assert motivos(esc, esc.carla) == []
    assert "Carla Dias foi citado" in r["alertas"][0]
    assert r["titulo"] == "Comentário sobre Revisional FIES"  # nome, não id

    r = reg(esc, esc.bruno, "nota", "Falar com joao@carla.com.br", titulo="Recado")
    assert "alertas" not in r and motivos(esc, esc.carla) == []


def test_visto_so_ate_o_que_a_tela_mostrou(esc: Escritorio):
    for o_que in ("A", "B"):
        reg(esc, esc.dora, "compromisso", o_que=o_que, quando=f"{DIA}T09:00", dono="Bruno")
        if o_que == "A":
            visto = caixa(esc, esc.bruno)["novidades"][0]["ordem"]
    conexao.marcar_visto(esc.banco, esc.bruno, visto)
    assert [n["titulo"] for n in caixa(esc, esc.bruno)["novidades"]] == ["B"]


def test_tarefa_nova_nao_aparece_duas_vezes(esc: Escritorio):
    t = reg(esc, esc.dora, "tarefa", o_que="Ligar", quem="Bruno")
    d = caixa(esc, esc.bruno)
    assert d["novidades"] == []
    assert d["minhas_tarefas"][0]["frase"] == "Dora deixou um prazo interno com você"
    conexao.concluir_tarefa(esc.banco, esc.bruno, t["id"])
    d = caixa(esc, esc.bruno)
    assert d["novidades"] == d["minhas_tarefas"] == []


def test_novidade_some_quando_o_item_vai_para_outro(esc: Escritorio):
    t = reg(esc, esc.dora, "tarefa", o_que="Ligar", quem="Bruno")
    r = conexao.passar(esc.banco, esc.bruno, t["id"], "Carla", **NOTA)
    conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])
    assert motivos(esc, esc.bruno) == []


def test_estagiario_ve_o_que_e_dirigido_a_ele(esc: Escritorio):
    minha = reg(esc, esc.bruno, "tarefa", o_que="Tirar cópias", quem="Caio")
    outra = reg(esc, esc.bruno, "tarefa", o_que="Outra", quem="Carla")
    assert [t["id"] for t in caixa(esc, esc.caio)["minhas_tarefas"]] == [minha["id"]]
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.caio, outra["id"])


# ------------------------------------------------------------ ausência


def test_ausencia_sem_cobertura_alerta(esc: Escritorio):
    caso_com_trabalho(esc)
    r = reg(esc, esc.bruno, "ausencia", pessoa="Bruno", inicio="2026-03-11", fim="2026-03-20")
    assert "sem ninguém cobrindo" in r["alertas"][0]
    for quem in (esc.bruno, esc.dora, esc.ana):
        assert "sem ninguém" in caixa(esc, quem)["alertas"][0]
    assert caixa(esc, esc.carla)["alertas"] == []

    caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, {"cobre": "Carla"})
    assert caixa(esc, esc.dora)["alertas"] == []
    cobre = caixa(esc, esc.carla)["cobrindo"][0]
    assert cobre["pessoa"] == "Bruno Costa" and len(cobre["itens"]) == 2
    assert motivos(esc, esc.carla) == ["cobertura"]
    dia = agenda.listar(esc.banco, esc.bruno, inicio="2026-03-11")["dias"][0]
    assert dia["ausencias"][0]["texto"] == "Bruno Costa fora · Carla Dias cobre"


def test_cobertura_que_nao_enxerga_sigiloso(esc: Escritorio):
    caso_com_trabalho(esc, sigiloso=True)
    r = reg(esc, esc.bruno, "ausencia", pessoa="Bruno", inicio=DIA, fim="2026-03-20", cobre="Carla")
    assert "não tem acesso a 2 item(ns)" in r["alertas"][0]
    assert caixa(esc, esc.carla)["cobrindo"][0]["itens"] == []


def test_ausencia_tem_regras(esc: Escritorio):
    with pytest.raises(SemPermissao):
        reg(esc, esc.bruno, "ausencia", pessoa="Carla", inicio=DIA, fim=DIA)
    with pytest.raises(Invalido):
        reg(esc, esc.bruno, "ausencia", pessoa="Bruno", inicio=DIA, fim="2026-03-01")
    with pytest.raises(Invalido):
        reg(esc, esc.bruno, "ausencia", pessoa="Bruno", inicio=DIA, fim=DIA, cobre="Bruno")


# ------------------------------------------------------------ quem sabe e feed


def test_quem_sabe_respeita_sigilo(esc: Escritorio):
    esc.caso_completo(sigiloso=True)
    caderno.registrar(esc.banco, esc.carla, "conhecimento", {"titulo": "Teses de FIES"})
    nomes = lambda q: [p["nome"] for p in conexao.quem_sabe(esc.banco, q, "sobre FIES")["pessoas"]]  # noqa: E731
    assert nomes(esc.dora) == ["Carla Dias"]  # Bruno não aparece: o caso dele é sigiloso
    assert set(nomes(esc.ana)) == {"Carla Dias", "Bruno Costa"}
    assert conexao.quem_sabe(esc.banco, esc.ana, "usucapião")["pessoas"] == []


def test_feed_do_escritorio(esc: Escritorio):
    esc.caso_completo(sigiloso=True)
    reg(esc, esc.dora, "nota", "aviso geral", titulo="Aviso")
    vistos = lambda q, **k: {  # noqa: E731
        e["quem"] for e in contexto.linha_do_tempo(esc.banco, q, **k)["eventos"]
    }
    assert vistos(esc.ana) == {"Bruno Costa", "Dora Melo"}
    assert vistos(esc.ana, pessoa="Dora") == {"Dora Melo"}
    titulos = [e["titulo"] for e in contexto.linha_do_tempo(esc.banco, esc.carla)["eventos"]]
    assert "Revisional FIES" not in titulos


# ------------------------------------------------------------ tela "Para você"


@pytest.fixture
def app(esc: Escritorio, tmp_path):
    cfg = Config(banco=esc.banco, arquivos=tmp_path / "arquivos", escritorio="Lima & Costa")
    with TestClient(criar_app(cfg)) as cliente:
        yield cliente


def test_tela_para_voce(esc: Escritorio, app):
    caso, *_ = caso_com_trabalho(esc)
    p = reg(esc, esc.carla, "pedido", o_que="Revisar <b>minuta</b>", para="Bruno", ate_quando=DIA)
    t = reg(esc, esc.dora, "tarefa", o_que="Ligar", quem="Bruno", ate_quando=DIA)
    r = conexao.passar(esc.banco, esc.bruno, caso["id"], "Carla", **NOTA)
    url = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    raiz = url.removesuffix("/caixa")
    pagina = app.get(url).text
    assert "Olá, Bruno" in pagina and ">Decidir agora<" in pagina
    assert "&lt;b&gt;minuta" in pagina and "Passar para Carla" in pagina
    assert '/caixa"' in app.get(raiz).text  # abas na agenda

    corpo = {"id": p["id"], "situacao": "atendido", "resposta": "Feito."}
    assert app.post(raiz + "/responder", json=corpo).status_code == 200
    assert app.post(raiz + "/tarefa", json={"id": t["id"]}).status_code == 200
    assert app.post(raiz + "/passagem", json={"id": r["id"], "confirmar": True}).status_code == 200
    assert "Nada esperando por você" in app.get(url).text
    assert caderno.ler(esc.banco, esc.ana, p["id"])["historico"][0]["via"] == "link"
    # desfazer
    app.post(raiz + "/tarefa", json={"id": t["id"], "feito": False})
    assert campos(esc, esc.bruno, t)["situacao"] == "a_fazer"


def test_link_de_agenda_nao_abre_a_caixa(esc: Escritorio, app):
    """A sócia pode mandar a agenda a alguém sem expor os próprios pedidos (R-98)."""
    raiz = views.gerar(esc.banco, esc.ana, "agenda")["caminho"]
    assert app.get(raiz + "/caixa").status_code == 404
    assert '/caixa"' not in app.get(raiz).text
    assert app.post(raiz + "/visto", json={"ate": 9}).status_code == 404


def test_mover_pela_tela_pode_ser_desfeito(esc: Escritorio, app):
    reg(esc, esc.bruno, "compromisso", o_que="B", quando=f"{DIA}T11:00", dono="Bruno")
    a = reg(esc, esc.bruno, "compromisso", o_que="A", quando=f"{DIA}T09:00", dono="Bruno")
    ids = [c["id"] for c in agenda.listar(esc.banco, esc.bruno, dias=1)["dias"][0]["compromissos"]]
    raiz = views.gerar(esc.banco, esc.bruno, "agenda")["caminho"]
    r = app.post(raiz + "/reorganizar", json={"data": DIA, "ordem": ids[::-1]}).json()
    assert campos(esc, esc.bruno, a)["quando"] == f"{DIA}T11:00"
    for antes in r["antes"]:
        assert app.post(raiz + "/mover", json=antes).status_code == 200
    assert campos(esc, esc.bruno, a)["quando"] == f"{DIA}T09:00"
