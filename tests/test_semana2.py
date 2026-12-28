"""Semana 2: contexto, linha do tempo, proveniência, agenda (R-96), links (R-98), documentos."""

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import agenda, caderno, contexto, documentos, views
from prumo.config import Config
from prumo.erros import EstadoProtegido, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app

DIA = "2026-03-10"  # uma terça


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", DIA)


def compromisso(esc: Escritorio, quem, dono, quando, o_que="Reunião", **extra):
    return caderno.registrar(
        esc.banco,
        quem,
        "compromisso",
        {"o_que": o_que, "quando": quando, "dono": dono.pessoa_id, **extra},
    )


def preparar_caso(esc: Escritorio, sigiloso=False):
    cliente, caso, processo = esc.caso_completo(sigiloso=sigiloso)
    caderno.registrar(
        esc.banco,
        esc.bruno if sigiloso else esc.dora,  # controladoria não vê caso sigiloso (R-40)
        "prazo",
        {
            "descricao": "Contestação",
            "processo": processo["id"],
            "responsavel": esc.bruno.pessoa_id,
            "data_fatal": "2026-03-13",
            "data_interna": "2026-03-11",
        },
    )
    compromisso(
        esc,
        esc.bruno,
        esc.bruno,
        f"{DIA}T14:00",
        "Audiência de conciliação",
        caso=caso["id"],
        tipo="audiencia",
    )
    return cliente, caso, processo


# ---------------------------------------------------------------- contexto


def test_contexto_equipe_e_cliente(esc: Escritorio):
    cliente, caso, _ = preparar_caso(esc)
    equipe = contexto.contexto(esc.banco, esc.bruno, caso["id"])
    assert equipe["caso"]["responsavel"] == "Bruno Costa"
    assert equipe["prazos_abertos"]["itens"][0]["o_que"] == "Contestação"
    assert equipe["linha_do_tempo"]

    para_cliente = contexto.contexto(esc.banco, esc.bruno, caso["id"], para="cliente")
    assert "tarefas_abertas" not in para_cliente
    assert "linha_do_tempo" not in para_cliente
    # ninguém conferiu a data: ela não chega ao cliente (R-378)
    prazo = para_cliente["proximos_prazos"]["itens"][0]
    assert prazo["data"] is None and prazo["conferida"] is False
    assert [c["o_que"] for c in para_cliente["proximos_compromissos"]["itens"]] == [
        "Audiência de conciliação"
    ]
    compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T17:00", "Ligar para o perito", caso=caso["id"])
    de_novo = contexto.contexto(esc.banco, esc.bruno, caso["id"], para="cliente")
    assert len(de_novo["proximos_compromissos"]["itens"]) == 1  # tipo "outro" é interno
    assert para_cliente["caso"]["resumo"] == ""

    por_cliente = contexto.contexto(esc.banco, esc.bruno, cliente["id"], para="cliente")
    assert len(por_cliente["casos"]) == 1


def test_contexto_respeita_sigilo(esc: Escritorio):
    cliente, caso, _ = preparar_caso(esc, sigiloso=True)
    with pytest.raises(NaoEncontrado):
        contexto.contexto(esc.banco, esc.carla, caso["id"])
    with pytest.raises(NaoEncontrado):  # cliente só de caso sigiloso: nem o nome (R-450)
        contexto.contexto(esc.banco, esc.carla, cliente["id"])
    # R-95: com outro caso aberto, o sigiloso não aparece nem como contagem
    aberto = {"titulo": "Aluguel", "cliente": cliente["id"], "responsavel": "Carla"}
    caderno.registrar(esc.banco, esc.bruno, "caso", aberto)
    vistos = contexto.contexto(esc.banco, esc.carla, cliente["id"])["casos"]
    assert len(vistos) == 1 and "Aluguel" in str(vistos)
    assert contexto.contexto(esc.banco, esc.ana, caso["id"])["caso"]["sigiloso"] is True


def test_linha_do_tempo_e_proveniencia(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    lido = caderno.ler(esc.banco, esc.bruno, processo["id"])
    caderno.atualizar(esc.banco, esc.dora, processo["id"], lido["versao"], {"com_quem": "juizo"})
    linha = contexto.linha_do_tempo(esc.banco, esc.ana, caso["id"])
    acoes = [(e["quem"], e["acao"]) for e in linha["eventos"]]
    assert ("Dora Melo", "atualizou") in acoes and ("Bruno Costa", "registrou") in acoes

    origem = caderno.ler(esc.banco, esc.ana, processo["id"])["origem_campos"]
    assert origem["com_quem"]["quem"] == "Dora Melo"
    assert origem["numero"]["quem"] == "Bruno Costa"


# ---------------------------------------------------------------- agenda


def test_agenda_tem_dono(esc: Escritorio):
    # advogado não registra na agenda de outro; controladoria e secretaria sim (R-30, R-96)
    with pytest.raises(SemPermissao):
        compromisso(esc, esc.bruno, esc.carla, f"{DIA}T09:00")
    compromisso(esc, esc.dora, esc.carla, f"{DIA}T09:00")
    compromisso(esc, esc.eva, esc.carla, f"{DIA}T10:00")


def test_quando_e_dono_sao_protegidos(esc: Escritorio):
    c = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T09:00")
    with pytest.raises(EstadoProtegido) as erro:
        caderno.atualizar(esc.banco, esc.bruno, c["id"], 1, {"quando": f"{DIA}T10:00"})
    assert "mover_compromisso" in erro.value.proximo_passo
    # o resto continua editável pelo atualizar
    caderno.atualizar(esc.banco, esc.bruno, c["id"], 1, {"local": "Fórum"})


def test_listar_semana_com_prazos(esc: Escritorio):
    preparar_caso(esc)
    compromisso(esc, esc.carla, esc.carla, "2026-03-12T11:00", "Atendimento")
    meu = agenda.listar(esc.banco, esc.bruno)
    assert [d["data"] for d in meu["dias"]][0] == DIA and len(meu["dias"]) == 7
    terca = meu["dias"][0]
    assert terca["hoje"] and terca["compromissos"][0]["hora"] == "14:00"
    assert "Audiência de conciliação" in terca["compromissos"][0]["texto"]
    marcas = {p["marca"] for d in meu["dias"] for p in d["prazos"]}
    assert marcas == {"fatal", "interna"}
    assert all(c["dono"] == esc.bruno.pessoa_id for d in meu["dias"] for c in d["compromissos"])

    todos = agenda.listar(esc.banco, esc.ana, pessoa="escritorio")
    assert sum(len(d["compromissos"]) for d in todos["dias"]) == 2


def test_mover_e_transferir(esc: Escritorio):
    c = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T09:00")
    agenda.mover(esc.banco, esc.bruno, c["id"], quando="2026-03-11T09:00")
    lido = caderno.ler(esc.banco, esc.bruno, c["id"])
    assert lido["campos"]["quando"] == "2026-03-11T09:00"

    # sócia transfere; o evento diz "transferiu"
    agenda.mover(esc.banco, esc.ana, c["id"], dono="Carla")
    lido = caderno.ler(esc.banco, esc.ana, c["id"])
    assert lido["campos"]["dono"] == esc.carla.pessoa_id
    assert lido["historico"][0]["acao"] == "transferiu"

    # Bruno não é mais dono: não mexe
    with pytest.raises(SemPermissao):
        agenda.mover(esc.banco, esc.bruno, c["id"], quando="2026-03-12T09:00")
    # não se transfere para a secretaria
    with pytest.raises(Invalido):
        agenda.mover(esc.banco, esc.ana, c["id"], dono="Eva")


def test_transferir_caso_sigiloso_exige_acesso(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    c = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T09:00", caso=caso["id"])
    with pytest.raises(SemPermissao):
        agenda.mover(esc.banco, esc.bruno, c["id"], dono="Carla")
    agenda.mover(esc.banco, esc.bruno, c["id"], dono="Ana")  # sócia vê sigilosos


def test_reorganizar_troca_horarios(esc: Escritorio):
    a = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T09:00", "A")
    b = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T11:00", "B")
    c = compromisso(esc, esc.bruno, esc.bruno, "2026-03-11T15:00", "C")
    # C vem de quarta para terça e fica no topo: horários 09, 11 e 15 se redistribuem
    r = agenda.reorganizar(esc.banco, esc.bruno, DIA, [c["id"], a["id"], b["id"]])
    assert set(r["mudados"]) >= {c["id"]}
    dia = agenda.listar(esc.banco, esc.bruno, dias=1)["dias"][0]
    assert [(x["o_que"], x["hora"]) for x in dia["compromissos"]] == [
        ("C", "09:00"),
        ("A", "11:00"),
        ("B", "15:00"),
    ]


# ---------------------------------------------------------------- links e telas


@pytest.fixture
def app(esc: Escritorio, tmp_path):
    cfg = Config(banco=esc.banco, arquivos=tmp_path / "arquivos", escritorio="Lima & Costa")
    with TestClient(criar_app(cfg)) as cliente:
        yield cliente


def test_view_da_agenda_no_celular(esc: Escritorio, app):
    preparar_caso(esc)
    link = views.gerar(esc.banco, esc.bruno, "agenda", {"pessoa": "eu"})
    pagina = app.get(link["caminho"])
    assert pagina.status_code == 200
    assert "Audiência de conciliação" in pagina.text and "Prazo fatal" in pagina.text
    assert pagina.headers["cache-control"] == "no-store"
    assert app.get("/estatico/sortable.min.js").status_code == 200

    cid = agenda.listar(esc.banco, esc.bruno)["dias"][0]["compromissos"][0]["id"]
    r = app.post(link["caminho"] + "/mover", json={"id": cid, "quando": "2026-03-12T14:00"})
    assert r.status_code == 200
    ultimo = caderno.ler(esc.banco, esc.bruno, cid)["historico"][0]
    assert ultimo["acao"] == "remarcou" and ultimo["via"] == "link"

    r = app.post(link["caminho"] + "/mover", json={"id": cid, "dono": "Eva"})
    assert r.status_code == 422


def test_link_invalido_expirado_ou_revogado(esc: Escritorio, app):
    assert app.get("/v/nao-existe").status_code == 404
    link = views.gerar(esc.banco, esc.bruno, "agenda", {})
    assert views.revogar(esc.banco, esc.bruno, link["prefixo"]) == 1
    assert app.get(link["caminho"]).status_code == 404
    # link de agenda não abre a tela de envio
    outro = views.gerar(esc.banco, esc.bruno, "agenda", {})
    token = outro["caminho"].rsplit("/", 1)[1]
    assert app.get(f"/enviar/{token}").status_code == 404


def test_link_somente_leitura_nao_move(esc: Escritorio, app):
    from dataclasses import replace

    leitor = replace(esc.bruno, escopo="leitura")
    c = compromisso(esc, esc.bruno, esc.bruno, f"{DIA}T09:00")
    link = views.gerar(esc.banco, leitor, "agenda", {})
    assert app.get(link["caminho"]).status_code == 200
    r = app.post(link["caminho"] + "/mover", json={"id": c["id"], "quando": f"{DIA}T10:00"})
    assert r.status_code == 403


def test_cliente_manda_pela_pasta_do_escritorio(esc: Escritorio, app, tmp_path):
    """O arquivo vai para o Drive; o Prumo anota o que chegou e chama quem confere (R-82, R-198)."""
    cliente, caso, _ = esc.caso_completo()
    r = documentos.link_de_envio(esc.banco, esc.eva, caso["id"], "RG e CPF")
    assert "pasta_envio" in r["alertas"][0]  # quem gerou sabe que falta a pasta, e o que fazer
    t = app.get(r["caminho"]).text
    assert "Revisional FIES" in t and "RG e CPF" in t and "WhatsApp" in t

    pasta = "https://drive.google.com/drive/folders/so-dele"
    caderno.atualizar(esc.banco, esc.bruno, caso["id"], 1, {"pasta_envio": pasta})
    assert pasta in app.get(r["caminho"]).text  # o link já mandado passa a mostrar a pasta
    assert "alertas" not in documentos.link_de_envio(esc.banco, esc.eva, caso["id"])

    e = app.post(r["caminho"], data={"nome": "João", "o_que": "RG, frente e verso"})
    assert e.status_code == 200 and "O escritório foi avisado" in e.text
    achados = caderno.buscar(esc.banco, esc.bruno, tipo="documento")["itens"]
    [achado] = [x for x in achados if "verso" in x["titulo"]]  # o que se pediu continua à parte
    doc = caderno.ler(esc.banco, esc.bruno, achado["id"])
    assert doc["campos"]["situacao"] == "recebido" and doc["caso_id"] == caso["id"]
    assert doc["campos"]["cliente"] == cliente["id"] and doc["campos"]["link"] == pasta
    assert {x.name.split("-")[0] for x in tmp_path.iterdir()} <= {"prumo.db"}  # nada no servidor

    # a conferência vai para o responsável do caso (Bruno), não para quem gerou o link
    tarefas = caderno.buscar(esc.banco, esc.bruno, tipo="tarefa")["itens"]
    tarefa = caderno.ler(esc.banco, esc.bruno, tarefas[0]["id"])
    assert tarefa["campos"]["quem"] == esc.bruno.pessoa_id
    assert "João" in tarefa["titulo"] and pasta in tarefa["corpo_md"]


def test_envio_recusa_vazio_e_link_perigoso(esc: Escritorio, app):
    cliente, _, _ = esc.caso_completo()
    link = views.gerar(esc.banco, esc.eva, "envio_documentos", {"cliente": cliente["id"]})
    for ruim in ({"o_que": " "}, {"o_que": "RG", "link": "javascript:alert(1)"}):
        assert app.post(link["caminho"], data={"nome": "João", **ruim}).status_code == 422
    assert not caderno.buscar(esc.banco, esc.bruno, tipo="documento")["itens"]


def test_envio_exige_cliente_ou_caso_visivel(esc: Escritorio):
    with pytest.raises(Invalido):
        views.gerar(esc.banco, esc.eva, "envio_documentos", {})
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(NaoEncontrado):
        views.gerar(esc.banco, esc.eva, "envio_documentos", {"caso": caso["id"]})
    with pytest.raises(SemPermissao):  # estagiário não registra documento
        views.gerar(esc.banco, esc.caio, "envio_documentos", {"caso": caso["id"]})


def test_documento_nasce_recebido(esc: Escritorio):
    with pytest.raises(EstadoProtegido):
        caderno.registrar(
            esc.banco, esc.bruno, "documento", {"arquivo": "a.pdf", "situacao": "conferido"}
        )
