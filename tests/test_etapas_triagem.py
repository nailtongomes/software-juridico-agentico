"""O plantão confirma um conjunto ou mantém o ato na fila."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_fluxos import do_tipo, ler, mudar, publicar, tarefas
from test_mcp import servir, texto
from test_permissoes_canais import auth

from prumo import chegou, db, fluxos, ias, trabalho
from prumo.config import Config
from prumo.erros import Conflito, Invalido
from prumo.main import criar_app
from prumo.relogio import hoje


def fluxo(esc):
    fluxos.salvar(
        esc.banco,
        esc.ana,
        "réplica",
        nome="Resposta",
        confirmar=True,
        quem_confere="Ana",
        passos=[
            {"prazo": True, "o_que": "Réplica"},
            {"o_que": "Documentos", "quem": "Dora"},
            {
                "o_que": "Minuta",
                "quem": "Agente do Escritório",
                "antes_do_fatal": 3,
                "depois": True,
            },
            {"o_que": "Protocolar", "antes_do_fatal": 1, "depois": True},
        ],
    )


async def test_simular_confirmar_e_retomar_em_outro_canal(esc):
    fluxo(esc)
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)["id"]
    rota = "/v1/triagem/" + pub
    dados = {
        "versao": ler(esc, pub)["versao"],
        "destino": "prazo",
        "campos": {"dias": 15, "descricao": "Réplica", "responsavel": "Carla"},
    }
    with TestClient(
        criar_app(Config(banco=esc.banco, _env_file=None)), headers=auth(esc.tokens["dora"])
    ) as api:
        previa = api.post(rota, json=dados).json()["resultado"]["etapas_fluxo"]
        assert len(previa) == 3 and all("id" not in e and "versao" not in e for e in previa)
        assert not tarefas(esc) and not do_tipo(esc, "prazo")
        r = api.post(rota, json={**dados, "simular": False}).json()["resultado"]
        prazo = r["id"]
        assert api.get("/v1/notas/" + prazo).json()["etapas_fluxo"] == r["etapas_fluxo"]
    feitas = tarefas(esc)
    assert {t["origem"] for t in feitas.values()} == {prazo}
    assert feitas["Protocolar"]["quem"] == esc.carla.pessoa_id
    assert feitas["Minuta"]["revisor_padrao"] == esc.ana.pessoa_id
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as mcp:
            assert "Etapas do fluxo" in texto(await mcp.call_tool("ler", {"id": prazo}))
            with pytest.raises(ToolError, match="mudou"):
                await mcp.call_tool("triar", {"id": pub, **dados})
    with pytest.raises(Conflito, match="providência"):
        chegou.triar(esc.banco, esc.ana, pub, "prazo", {"descricao": " RÉPLICA ", "dias": 15})
    assert len(tarefas(esc)) == 3 and len(do_tipo(esc, "prazo")) == 1
    with db.leitura(esc.banco) as con:
        assert not ias.na_fila(con, esc.robo.pessoa_id)
    mudar(esc, esc.dora, feitas["Documentos"]["id"], situacao="feito")
    with db.leitura(esc.banco) as con:
        assert feitas["Minuta"]["id"] in ias.na_fila(con, esc.robo.pessoa_id)
    trabalho.entregar(esc.banco, esc.robo, feitas["Minuta"]["id"], texto="Minuta para revisão")
    assert ler(esc, prazo)["campos"]["situacao"] != "cumprido"
    trabalho.entregar(
        esc.banco, esc.carla, prazo, comprovante=True, link="https://tribunal.example/123"
    )
    assert ler(esc, prazo)["campos"]["situacao"] == "cumprido"
    assert any("comprovante" in x["frase"] for x in ler(esc, prazo)["fio"])


@pytest.mark.parametrize("gatilho", ["réplica", "prazo novo"])
def test_falha_no_ultimo_passo_desfaz_todo_o_ato(esc, gatilho):
    _, _, proc = esc.caso_completo()
    passos = [{"o_que": "Conferir documentos"}, {"o_que": "Revisar", "quem": "Carla"}]
    if gatilho == "réplica":
        passos.insert(0, {"prazo": True, "o_que": "Réplica"})
    fluxos.salvar(esc.banco, esc.ana, gatilho, passos=passos, confirmar=True)
    pub = publicar(esc, proc)["id"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo=0 WHERE id=?", (esc.carla.pessoa_id,))
    with pytest.raises(Invalido, match="Publicação pendente"):
        chegou.triar(esc.banco, esc.dora, pub, "prazo", {"dias": 15})
    assert not tarefas(esc) and not do_tipo(esc, "prazo")
    assert ler(esc, pub)["campos"]["destino"] == "nova"
    assert chegou.fila_compacta(esc.banco, esc.dora)["total"] == 1


def test_avisa_se_falta_tempo(esc):
    fluxo(esc)
    _, _, proc = esc.caso_completo()
    pub = publicar(esc, proc)["id"]
    fatal = str(hoje() + timedelta(days=1))
    r = chegou.triar(esc.banco, esc.dora, pub, "prazo", {"data_fatal": fatal})
    assert "Ajuste" in r["mensagem"] and r["data_fatal"] == fatal


def test_sigilo_nao_desvia_minuta_para_ia(esc):
    fluxo(esc)
    _, _, proc = esc.caso_completo(quem=esc.ana, sigiloso=True)
    pub = chegou.registrar_publicacao(
        esc.banco,
        esc.ana,
        {"processo": proc["id"], "teor": "Intimação para réplica em 15 dias.", "data": str(hoje())},
    )["id"]
    with pytest.raises(Invalido, match="Publicação pendente"):
        chegou.triar(esc.banco, esc.ana, pub, "prazo", {"dias": 15})
    assert ler(esc, pub)["campos"]["destino"] == "nova"
    assert not tarefas(esc)
    with db.leitura(esc.banco) as con:
        assert not ias.na_fila(con, esc.robo.pessoa_id)
