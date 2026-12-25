"""O aplicativo se apresenta pelo endereço de uma página dele, sem se cadastrar antes (D-147)."""

import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import Escritorio
from fastmcp.server.auth import cimd
from fastmcp.server.auth.ssrf import SSRFError, SSRFFetchError, SSRFFetchResponse
from joserfc import jwk, jwt
from test_primeiro_acesso import DESAFIO, VERIFICADOR, convite_de, site  # noqa: F401

from pauta import pessoas

APP = "https://agente.exemplo/mcp/cliente.json"
VOLTA = "https://agente.exemplo/volta"


@pytest.fixture
def ficha(monkeypatch):
    """O site do aplicativo: o que ele publica, e quantas vezes o Pauta foi lá."""
    publicado = {
        "client_id": APP,
        "client_name": "Agente Exemplo",
        "redirect_uris": [VOLTA, "http://localhost:*/volta"],
        "grant_types": ["authorization_code", "refresh_token"],
        "_erro": None,
        "_buscas": 0,
    }

    async def buscar(url, **_):
        publicado["_buscas"] += 1
        if publicado["_erro"]:
            raise publicado["_erro"]
        dados = {k: v for k, v in publicado.items() if not k.startswith("_")}
        return SSRFFetchResponse(json.dumps(dados).encode(), 200, {})

    monkeypatch.setattr(cimd, "ssrf_safe_fetch_response", buscar)
    return publicado


def pedir(site, volta=VOLTA, app=APP):  # noqa: F811
    return site.get(
        "/authorize",
        params={
            "client_id": app,
            "redirect_uri": volta,
            "response_type": "code",
            "code_challenge": DESAFIO,
            "code_challenge_method": "S256",
            "state": "abc",
        },
    )


def entrar(esc, site, volta=VOLTA, quem="Bruno", **extra):  # noqa: F811
    r = pedir(site, volta)
    assert r.status_code == 302, r.text
    tela = urlsplit(r.headers["location"]).path
    pagina = site.get(tela).text
    codigo = site.post(f"{convite_de(esc, quem)}/codigo", json={"nivel": "total"}).json()["codigo"]
    r = site.post(tela, data={"codigo": codigo})
    q = parse_qs(urlsplit(r.headers["location"]).query)
    assert r.headers["location"].startswith(volta)
    troca = {
        "grant_type": "authorization_code",
        "client_id": APP,
        "code": q["code"][0],
        "redirect_uri": volta,
        "code_verifier": VERIFICADOR,
        **extra,
    }
    return pagina, q, site.post("/token", data=troca)


def test_entra_sem_se_cadastrar(esc: Escritorio, site, ficha):  # noqa: F811
    meta = site.get("/.well-known/oauth-authorization-server").json()
    assert meta["client_id_metadata_document_supported"]
    assert meta["registration_endpoint"]  # o jeito de antes continua
    assert "private_key_jwt" in meta["token_endpoint_auth_methods_supported"]
    pagina, q, t = entrar(esc, site)
    # o nome é o que ele se deu: a pessoa confere o endereço
    assert "Agente Exemplo" in pagina and "agente.exemplo" in pagina
    assert q["iss"] == [meta["issuer"]]
    assert t.status_code == 200, t.text
    assert pessoas.autenticar(esc.banco, t.json()["access_token"], "ia").nome == "Bruno Costa"


def test_programa_no_computador_usa_qualquer_porta(esc: Escritorio, site, ficha):  # noqa: F811
    assert entrar(esc, site, "http://localhost:51234/volta")[2].status_code == 200


def test_volta_que_nao_esta_na_ficha_e_recusada(site, ficha):  # noqa: F811
    assert pedir(site, "https://ladrao.exemplo/volta").status_code == 400
    ficha["client_id"] = "https://outro.exemplo/cliente.json"  # ficha de outro
    assert pedir(site, app="https://agente.exemplo/mcp/falso.json").status_code == 400


def test_ficha_perigosa_ou_endereco_interno_nao_entra(site, ficha):  # noqa: F811
    ficha["redirect_uris"] = ["javascript:alert(1)"]
    assert pedir(site, "javascript:alert(1)").status_code == 400
    ficha["_erro"] = SSRFError("endereço interno")
    assert pedir(site, app="https://interno.exemplo/a.json").status_code == 400


def test_site_do_app_fora_do_ar_nao_derruba_quem_ja_entrou(
    esc: Escritorio,
    site,  # noqa: F811
    ficha,
    monkeypatch,
):
    c = entrar(esc, site)[2].json()
    ficha["_erro"] = SSRFFetchError("fora do ar")
    amanha = time.time() + 86_400
    monkeypatch.setattr(cimd.time, "time", lambda: amanha)
    antes = ficha["_buscas"]
    r = site.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "client_id": APP,
            "refresh_token": c["refresh_token"],
        },
    )
    assert r.status_code == 200, r.text
    assert ficha["_buscas"] > antes  # tentou, não conseguiu, usou a guardada


def test_app_que_assina_precisa_da_assinatura(esc: Escritorio, site, ficha):  # noqa: F811
    chave = jwk.ECKey.generate_key("P-256", {"kid": "1"})
    ficha["token_endpoint_auth_method"] = "private_key_jwt"
    ficha["jwks"] = {"keys": [chave.as_dict(private=False)]}
    assert entrar(esc, site)[2].status_code == 401

    agora = int(time.time())
    meta = site.get("/.well-known/oauth-authorization-server").json()
    prova = jwt.encode(
        {"alg": "ES256", "kid": "1"},
        {
            "iss": APP,
            "sub": APP,
            "aud": meta["token_endpoint"],
            "iat": agora,
            "exp": agora + 60,
            "jti": "a1",
        },
        chave,
    )
    tipo = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
    t = entrar(esc, site, quem="Carla", client_assertion=prova, client_assertion_type=tipo)[2]
    assert t.status_code == 200, t.text
