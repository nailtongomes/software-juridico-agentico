"""API HTTP (/v1): as mesmas regras do MCP, com códigos HTTP."""

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from pauta.config import Config
from pauta.main import criar_app


@pytest.fixture
def api(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco))) as cliente:
        yield cliente


def h(esc: Escritorio, quem: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {esc.tokens[quem]}"}


def test_saude_e_llms(api):
    assert api.get("/saude").json()["situacao"] == "ok"
    assert "/mcp" in api.get("/llms.txt").text


def test_sem_token(api):
    r = api.get("/v1/eu")
    assert r.status_code == 401 and r.json()["erro"] == "nao_autenticado"


def test_registrar_ler_e_conflito(api, esc: Escritorio):
    r = api.post(
        "/v1/notas", headers=h(esc, "eva"), json={"tipo": "cliente", "campos": {"nome": "Maria"}}
    )
    assert r.status_code == 201
    nota_id = r.json()["id"]
    assert api.get(f"/v1/notas/{nota_id}?formato=md", headers=h(esc, "ana")).text.startswith(
        "# Maria"
    )
    ok = api.patch(
        f"/v1/notas/{nota_id}",
        headers=h(esc, "eva"),
        json={"versao": 1, "campos": {"telefone": "1"}},
    )
    assert ok.status_code == 200
    velho = api.patch(
        f"/v1/notas/{nota_id}",
        headers=h(esc, "eva"),
        json={"versao": 1, "campos": {"telefone": "2"}},
    )
    assert velho.status_code == 409 and "proximo_passo" in velho.json()


def test_estado_protegido_e_permissao(api, esc: Escritorio):
    _, _, processo = esc.caso_completo()
    prazo = api.post(
        "/v1/notas",
        headers=h(esc, "dora"),
        json={
            "tipo": "prazo",
            "campos": {
                "descricao": "x",
                "processo": processo["id"],
                "responsavel": "Bruno",
                "data_fatal": "2027-01-01",
            },
        },
    ).json()
    r = api.patch(
        f"/v1/notas/{prazo['id']}",
        headers=h(esc, "dora"),
        json={"versao": 1, "campos": {"situacao": "cumprido"}},
    )
    assert r.status_code == 422 and r.json()["erro"] == "estado_protegido"
    r = api.post("/v1/notas", headers=h(esc, "eva"), json={"tipo": "caso", "campos": {}})
    assert r.status_code == 403


def test_busca_e_vinculo(api, esc: Escritorio):
    a = api.post(
        "/v1/notas",
        headers=h(esc, "ana"),
        json={"tipo": "conhecimento", "campos": {"titulo": "Tese de prescrição"}},
    ).json()
    b = api.post(
        "/v1/notas", headers=h(esc, "ana"), json={"tipo": "nota", "campos": {"titulo": "Ata"}}
    ).json()
    assert (
        api.post(
            "/v1/vinculos", headers=h(esc, "ana"), json={"origem": b["id"], "destino": a["id"]}
        ).status_code
        == 201
    )
    achado = api.get("/v1/notas?texto=prescricao", headers=h(esc, "bruno")).json()
    assert [i["id"] for i in achado["itens"]] == [a["id"]]
