from datetime import timedelta

import pytest
from test_acesso import ausencia, tudo_no_caso
from test_ias import dar_tarefa, ia

from prumo import db, estacao, trabalho
from prumo.comparar_acesso import comparar
from prumo.erros import SemPermissao
from prumo.relogio import hoje


def equivalente(esc):
    resultado = comparar(esc.banco)
    assert resultado["perfis"] == 7 and resultado["registros"] > 0
    assert not any(
        resultado[k]
        for k in (
            "ambiguos",
            "vinculos_distintos",
            "acessos_novos",
            "acessos_perdidos",
            "politicas_distintas",
            "leituras_distintas",
        )
    ), resultado


def test_acesso_durante_substituicao(esc, monkeypatch):
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo=0")
    ids = tudo_no_caso(esc)
    _, _, restrito = esc.caso_completo(sigiloso=True)
    ausencia(esc, esc.bruno, 1, 3)
    base = hoje()
    for dias in (0, 1, 3, 4):
        with monkeypatch.context() as m:
            m.setenv("PRUMO_HOJE", (base + timedelta(days=dias)).isoformat())
            equivalente(esc)
            for chave in ("processo", "publicacao", "prazo", "tarefa", "cliente"):
                pessoas = estacao.leitores(esc.banco, esc.ana, ids[chave])["pessoas"]
                assert (esc.carla.nome in pessoas) == (1 <= dias <= 3), chave
            assert (
                esc.carla.nome
                not in estacao.leitores(esc.banco, esc.ana, restrito["id"])["pessoas"]
            )


def test_somente_socio_e_fim_da_delegacao(esc):
    ids = tudo_no_caso(esc)
    with pytest.raises(SemPermissao):
        estacao.leitores(esc.banco, esc.bruno, ids["processo"])

    def ve(chave):
        return esc.robo.nome in estacao.leitores(esc.banco, esc.ana, ids[chave])["ias"]

    assert not ve("processo")
    t = dar_tarefa(esc, ids["caso"])
    equivalente(esc)
    assert ve("processo")
    r = trabalho.entregar(esc.banco, esc.robo, t["id"], texto="Minuta.")
    assert ve("processo")
    trabalho.conferir(esc.banco, esc.bruno, r["id"], True)
    equivalente(esc)
    assert not ve("processo")
    ia(esc, triagem=True)
    equivalente(esc)
    assert ve("publicacao") and not ve("prazo")


def test_referencia_ausente_detectada_sem_mudar_o_original(esc):
    _, caso, proc = esc.caso_completo(sigiloso=True)
    with db.transacao(esc.banco) as con:
        con.execute("DELETE FROM vinculo WHERE origem_id=? AND rotulo='caso'", (proc["id"],))
    r = comparar(esc.banco)
    assert r["vinculos_distintos"] == 1 and r["acessos_novos"] > 0
    with db.leitura(esc.banco) as con:
        assert (
            con.execute("SELECT caso_id FROM nota WHERE id=?", (proc["id"],)).fetchone()[0]
            == caso["id"]
        )


def test_conflito_nao_escolhe_um_assunto_arbitrario(esc):
    ids = tudo_no_caso(esc)
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    with db.transacao(esc.banco) as con:
        con.execute(
            """INSERT INTO vinculo (origem_id,destino_id,rotulo,automatico,criado_por,criado_em)
                       VALUES (?,?,'caso',1,?,?)""",
            (ids["tarefa"], segredo["id"], esc.bruno.pessoa_id, hoje().isoformat()),
        )
    r = comparar(esc.banco)
    assert r["ambiguos"] == 1
    assert not r["acessos_novos"] and not r["acessos_perdidos"]


def test_migrar_base_com_sigilo_e_participante(esc):
    from prumo import caderno

    _, caso, proc = esc.caso_completo(sigiloso=True, participantes=[esc.carla.pessoa_id])

    def leitores():
        return estacao.leitores(esc.banco, esc.ana, proc["id"])

    antes = leitores()
    assert antes["assunto"]["sigiloso"] and esc.carla.nome in antes["pessoas"]
    with db.transacao(esc.banco) as con:
        for nome in ("politica_criada", "politica_atualizada", "politica_removida"):
            con.execute(f"DROP TRIGGER {nome}")
        con.execute("DROP TABLE politica_acesso")
        con.execute("DROP TABLE recibo_minuta")
        con.execute("DROP TABLE recibo_prazo")
        con.execute("DROP TRIGGER retirar_triagem")
        con.execute("ALTER TABLE pessoa DROP COLUMN triagem_humana")
        con.execute("ALTER TABLE pessoa DROP COLUMN versao_triagem")
        con.execute("PRAGMA user_version = 41")
    equivalente(esc)
    assert db.versao_escrita(esc.banco) == 41
    db.migrar(esc.banco)
    assert leitores() == antes
    caderno.atualizar(esc.banco, esc.bruno, caso["id"], 1, {"participantes": []})
    assert esc.carla.nome not in leitores()["pessoas"]
    equivalente(esc)


def test_mudanca_de_sigilo_e_divergencia(esc):
    from prumo import caderno

    _, caso, proc = esc.caso_completo()
    caderno.atualizar(esc.banco, esc.bruno, caso["id"], 1, {"sigiloso": True})
    assert estacao.leitores(esc.banco, esc.ana, proc["id"])["assunto"]["sigiloso"]
    equivalente(esc)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE politica_acesso SET sigiloso=0 WHERE id=?", (caso["id"],))
    r = comparar(esc.banco)
    assert r["politicas_distintas"] == 1 and r["leituras_distintas"] > 0
