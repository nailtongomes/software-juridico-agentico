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
