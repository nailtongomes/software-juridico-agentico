import pytest
from fastapi.testclient import TestClient
from test_acesso import tudo_no_caso, ve
from test_ias import publicar

from prumo import captura, chegou, db, diario, estacao, markdown
from prumo.config import Config
from prumo.erros import Conflito, SemPermissao
from prumo.main import criar_app


def designar(esc, quem, ativa=True, versao=0, autor=None):
    return estacao.agir(
        esc.banco,
        autor or esc.ana,
        estacao.Acao(acao="plantao", id=quem.pessoa_id, versao=versao, ativa=ativa),
    )


def test_plantao_em_dupla_sem_abrir_caso_de_colega(esc):
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo=0")
    caso = tudo_no_caso(esc)
    solta = publicar(esc, "Aviso sem processo ou vínculo.")["id"]
    assert not ve(esc, esc.carla, solta)
    for pessoa in (esc.carla, esc.bruno):
        designar(esc, pessoa)
        d = estacao.ler(esc.banco, pessoa)
        assert d["plantao"]
        assert solta in {x["id"] for x in d["itens"] if x.get("plantao")}
        with db.leitura(esc.banco) as con:
            assert solta in {x["id"] for x in chegou.pendentes(con, pessoa) if x["meu"]}
    assert not ve(esc, esc.carla, caso["publicacao"])
    assert not ve(esc, esc.carla, caso["processo"])
    assert caso["publicacao"] not in str(estacao.ler(esc.banco, esc.carla))
    designar(esc, esc.carla, False, 1)
    assert not ve(esc, esc.carla, solta)
    assert ve(esc, esc.bruno, solta)
    chegou.triar(esc.banco, esc.bruno, solta, "ciencia", motivo="Sem providência")
    assert not ve(esc, esc.bruno, solta)


def test_plantao_nao_concede_coleta_nem_radar(esc):
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab='RN 1001' WHERE id=?", (esc.bruno.pessoa_id,))
    designar(esc, esc.bruno)
    diario.marcar(esc.banco, "OAB RN 1001", erro="detalhe reservado")
    with pytest.raises(SemPermissao):
        diario.situacao(esc.banco, esc.bruno)
    texto = markdown.diario(captura.situacao(esc.banco, esc.bruno, "TJRN"))
    assert "RN 1001" in texto and "falha" in texto
    assert "TJRN" not in texto and "detalhe reservado" not in texto
    with TestClient(
        criar_app(Config(banco=esc.banco, diario_tribunais="TJRN", _env_file=None))
    ) as client:

        def ler():
            return client.get(
                "/v1/diario/cobertura", headers={"Authorization": "Bearer " + esc.tokens["bruno"]}
            )

        dados = ler().json()
        assert dados["escopo"] == "oabs" and len(dados["fontes"]) == 1
        assert dados == estacao.ler(esc.banco, esc.bruno, "TJRN")["supervisao"]["cobertura"]
        designar(esc, esc.bruno, False, 1)
        assert ler().status_code == 403
        with pytest.raises(SemPermissao):
            captura.situacao(esc.banco, esc.bruno)


def test_plantao_exige_socio_e_nao_retorna_ao_reativar(esc):
    for autor in (esc.dora, esc.bruno):
        with pytest.raises(SemPermissao):
            designar(esc, esc.bruno, autor=autor)
    with pytest.raises(SemPermissao):
        designar(esc, esc.robo)
    designar(esc, esc.bruno)
    with pytest.raises(Conflito):
        designar(esc, esc.bruno, False)
    with db.transacao(esc.banco) as con:
        for ativo in (0, 1):
            con.execute("UPDATE pessoa SET ativo=? WHERE id=?", (ativo, esc.bruno.pessoa_id))
    assert not estacao.ler(esc.banco, esc.bruno)["plantao"]


def test_plantao_respeita_sigilo_e_mesa_separa_meta_de_fatal(esc):
    from datetime import timedelta

    from prumo import caderno
    from prumo.relogio import hoje

    _, _, processo = esc.caso_completo(sigiloso=True)
    designar(esc, esc.carla)
    pub = chegou.registrar_publicacao(
        esc.banco,
        esc.ana,
        {"processo": processo["id"], "teor": "Ato da família", "data": hoje().isoformat()},
    )
    assert not ve(esc, esc.carla, pub["id"])
    assert "Ato da família" not in str(estacao.ler(esc.banco, esc.carla))
    fatal = (hoje() + timedelta(days=7)).isoformat()
    prazo = caderno.registrar(
        esc.banco,
        esc.ana,
        "prazo",
        {
            "descricao": "Manifestação",
            "processo": processo["id"],
            "responsavel": esc.bruno.pessoa_id,
            "data_fatal": fatal,
            "data_interna": hoje().isoformat(),
        },
    )
    item = next(x for x in estacao.ler(esc.banco, esc.bruno)["itens"] if x["id"] == prazo["id"])
    assert item["trabalhar_em"] == hoje().isoformat()
    assert item["data"] == fatal
