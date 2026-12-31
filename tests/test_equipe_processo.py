import pytest

from prumo import caderno, db, estacao, modelo
from prumo.erros import Conflito, Invalido, SemPermissao


def pedido(b, a, p, **campos):
    op = estacao.leitores(b, a, p["id"])["gestao"]
    dados = dict(
        versao=op["versao"],
        revisao=op["revisao"],
        participantes=[x["id"] for x in op["humanos"] if x["incluido"]],
        sigiloso=op["sigiloso"],
    )
    dados.update(campos)
    return estacao.Acao(acao="equipe", id=p["id"], versao=p["versao"], equipe=dados)


def test_equipe(esc):
    b, a = esc.banco, esc.ana
    with db.transacao(b) as con:
        con.execute("UPDATE pessoa SET ve_tudo=0")
    _, caso, p = esc.caso_completo()
    p = caderno.ler(b, a, p["id"])
    q = pedido(b, a, p, participantes=[esc.carla.pessoa_id])
    with pytest.raises(SemPermissao):
        estacao.agir(b, esc.bruno, q)
    previa = estacao.agir(b, a, q)
    assert esc.carla.nome in previa["leitores"]
    assert esc.carla.nome not in estacao.leitores(b, a, p["id"])["pessoas"]
    q.equipe.confirmar = previa["confirmar"]
    estacao.agir(b, a, q)
    assert esc.carla.nome in estacao.leitores(b, a, p["id"])["pessoas"]
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    q = pedido(b, a, p, participantes=[esc.robo.pessoa_id])
    with pytest.raises(Invalido):
        estacao.agir(b, a, q)


def test_ia(tmp_path):
    b = tmp_path / "teste.db"
    a = modelo.popular(b)["nailton"]
    p = next(
        x
        for x in estacao.ler(b, a)["itens"]
        if x["tipo"] == "processo" and "0801234" in x["titulo"]
    )
    op = estacao.leitores(b, a, p["id"])["gestao"]
    dot = next(x["id"] for x in op["agentes"] if x["nome"] == "Dot")
    t = op["tarefas"][0]["id"]
    q = pedido(b, a, p, tarefas={t: dot})
    previa = estacao.agir(b, a, q)
    assert "Dot" in previa["leitores"]
    assert "Dot" not in estacao.leitores(b, a, p["id"])["ias"]
    q.equipe.confirmar = previa["confirmar"]
    estacao.agir(b, a, q)
    assert "Dot" in estacao.leitores(b, a, p["id"])["ias"]


def test_sigilo_e_espera(esc):
    b, a = esc.banco, esc.ana
    _, _, p = esc.caso_completo()
    p = caderno.ler(b, a, p["id"])
    q = pedido(b, a, p, sigiloso=True)
    r = estacao.agir(b, a, q)
    assert esc.dora.nome not in r["leitores"]
    q.equipe.confirmar = r["confirmar"]
    estacao.agir(b, a, q)
    assert estacao.leitores(b, a, p["id"])["assunto"]["sigiloso"]
    q = pedido(b, a, p, sigiloso=False)
    r = estacao.agir(b, a, q)
    assert r["espera"] and esc.dora.nome in r["leitores"]
    q.equipe.confirmar = r["confirmar"]
    assert "espera" in estacao.agir(b, a, q)["mensagem"]
    assert estacao.leitores(b, a, p["id"])["assunto"]["sigiloso"]


def test_previa_vinculada_a_equipe_e_ao_assunto(esc):
    b, a = esc.banco, esc.ana
    _, caso, p = esc.caso_completo()
    p = caderno.ler(b, a, p["id"])
    q = pedido(b, a, p, participantes=[esc.carla.pessoa_id])
    q.equipe.confirmar = estacao.agir(b, a, q)["confirmar"]
    q.equipe.sigiloso = True
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    q.equipe.sigiloso = False
    caderno.registrar(b, a, "processo", {"numero": "0801235-00.2026.8.20.5001", "caso": caso["id"]})
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    op = estacao.leitores(b, a, p["id"])["gestao"]
    assert len(op["processos"]) == 2 and not any(h["incluido"] for h in op["humanos"])


def test_sigilo_com_repasses(tmp_path):
    b = tmp_path / "modelo.db"
    equipe = modelo.popular(b)
    a = equipe["nailton"]
    p = next(
        x
        for x in estacao.ler(b, a)["itens"]
        if x["tipo"] == "processo" and "0801234" in x["titulo"]
    )
    q = pedido(b, a, p, sigiloso=True, participantes=[equipe["francisco"].pessoa_id])
    previa = estacao.agir(b, a, q)
    assert len(previa["repasses"]) == 5
    assert {x["para"] for x in previa["repasses"]} == {a.pessoa_id, equipe["francisco"].pessoa_id}
    t = previa["repasses"][0]
    q.equipe.confirmar = previa["confirmar"]
    q.equipe.redistribuir[t["id"]] = next(x["id"] for x in t["destinos"] if x["id"] != t["para"])
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    assert not estacao.leitores(b, a, p["id"])["assunto"]["sigiloso"]
    q.equipe.confirmar = ""
    previa = estacao.agir(b, a, q)
    q.equipe.confirmar = previa["confirmar"]
    q.equipe.notas[t["id"]] = {**t["nota"], "pendencias": "Conferir índices."}
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    q.equipe.confirmar = ""
    previa = estacao.agir(b, a, q)
    q.equipe.confirmar = previa["confirmar"]
    estacao.agir(b, a, q)
    with db.leitura(b) as con:
        assert con.execute(
            "SELECT 1 FROM nota WHERE tipo='passagem' AND "
            "json_extract(campos_json,'$.pendencias')='Conferir índices.'"
        ).fetchone()
    assert estacao.leitores(b, a, p["id"])["assunto"]["sigiloso"]
    for t in previa["repasses"]:
        assert caderno.ler(b, a, t["id"])["campos"]["quem"] == t["para"]


def test_judicial_somente_advogado_com_acesso(esc):
    from prumo.relogio import hoje

    b, a = esc.banco, esc.ana
    _, _, p = esc.caso_completo()
    p = caderno.ler(b, a, p["id"])
    prazo = caderno.registrar(
        b,
        a,
        "prazo",
        dict(
            descricao="Contestar",
            processo=p["id"],
            responsavel=esc.carla.pessoa_id,
            data_fatal=hoje().isoformat(),
        ),
    )
    q = pedido(b, a, p, sigiloso=True, participantes=[esc.dora.pessoa_id])
    previa = estacao.agir(b, a, q)
    (t,) = previa["repasses"]
    assert t["judicial"] and {x["id"] for x in t["destinos"]} == {a.pessoa_id, esc.bruno.pessoa_id}
    q.equipe.redistribuir[t["id"]] = esc.dora.pessoa_id
    with pytest.raises(Invalido):
        estacao.agir(b, a, q)
    q.equipe.redistribuir = {}
    q.equipe.confirmar = previa["confirmar"]
    estacao.agir(b, a, q)
    campos = caderno.ler(b, a, prazo["id"])["campos"]
    assert campos["responsavel"] == esc.bruno.pessoa_id
    assert campos["data_fatal"] == hoje().isoformat()


def test_erro_no_segundo_repasse_desfaz_tudo(tmp_path, monkeypatch):
    from prumo import conexao

    b = tmp_path / "falha.db"
    a = modelo.popular(b)["nailton"]
    p = next(
        x
        for x in estacao.ler(b, a)["itens"]
        if x["tipo"] == "processo" and "0801234" in x["titulo"]
    )
    q = pedido(b, a, p, sigiloso=True)
    previa = estacao.agir(b, a, q)
    q.equipe.confirmar = previa["confirmar"]
    original = conexao._concluir_passagem
    chamadas = []

    def falhar(*args):
        chamadas.append(args[2])
        if len(chamadas) == 2:
            raise Conflito("Falha simulada")
        return original(*args)

    monkeypatch.setattr(conexao, "_concluir_passagem", falhar)
    with pytest.raises(Conflito, match="Falha simulada"):
        estacao.agir(b, a, q)
    assert not estacao.leitores(b, a, p["id"])["assunto"]["sigiloso"]
    for t in previa["repasses"]:
        assert caderno.ler(b, a, t["id"])["campos"]["quem"] == t["executor"]
    with db.leitura(b) as con:
        assert not con.execute("SELECT 1 FROM nota WHERE id IN (?,?)", chamadas).fetchone()


def test_carga_de_hoje_e_revisao(esc):
    from datetime import timedelta

    from prumo.relogio import hoje

    b, a = esc.banco, esc.ana
    _, caso, p = esc.caso_completo()
    p = caderno.ler(b, a, p["id"])

    def incluir(quem, minutos, dias=0, **extra):
        caderno.registrar(
            b,
            a,
            "tarefa",
            dict(
                o_que=f"Conferir {minutos}",
                quem=quem.pessoa_id,
                duracao_min=minutos,
                ate_quando=(hoje() + timedelta(days=dias)).isoformat(),
                **extra,
            ),
        )

    incluir(esc.dora, 45, caso=caso["id"])
    incluir(esc.bruno, 60)
    incluir(a, 120, 1)
    q = pedido(b, a, p, sigiloso=True)
    r = estacao.agir(b, a, q)
    (t,) = r["repasses"]
    assert t["para"] == a.pessoa_id
    assert t["destinos"][0]["projecao"] == 165
    q.equipe.confirmar = r["confirmar"]
    incluir(a, 90)
    with pytest.raises(Conflito):
        estacao.agir(b, a, q)
    q.equipe.confirmar = ""
    assert estacao.agir(b, a, q)["repasses"][0]["para"] == esc.bruno.pessoa_id
