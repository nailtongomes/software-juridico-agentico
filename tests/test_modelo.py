import pytest
from fastapi.testclient import TestClient

from prumo import __version__, db, predio
from prumo.config import Config
from prumo.main import criar_app
from prumo.porta_modelo import COOKIE


@pytest.fixture
def app_modelo(tmp_path):
    banco = tmp_path / "real.db"
    db.migrar(banco)
    app = criar_app(Config(banco=banco))
    yield app
    with db.leitura(banco) as con:
        assert con.execute("SELECT count(*) FROM pessoa").fetchone()[0] == 0


def test_dois_enderecos_e_quatro_visoes(app_modelo):
    with TestClient(app_modelo) as c:
        assert c.get("/demonstracao/nailton/caixa").status_code == 404
        pagina = c.get("/escritorio-modelo")
        assert pagina.status_code == 200 and pagina.text == c.get("/demonstracao").text
        assert "Nailton Gomes - Controladoria Jurídica" in pagina.text
        assert "OAB-RN 13092" in pagina.text and __version__ in pagina.text
        for perfil, nome in [
            ("nailton", "Nailton"),
            ("francisco", "Francisco"),
            ("adelia", "Adélia"),
            ("solo", "Nailton"),
        ]:
            base = f"/demonstracao/{perfil}"
            caixa = c.get(base + "/caixa").text
            assert f"Olá, {nome}" in caixa
            painel = c.get(base + "/painel")
            assert painel.status_code == 200
            if perfil == "solo":
                assert "Francisco" not in painel.text and "Adélia" not in painel.text
            if perfil == "nailton":
                assert "Entrega interna atrasada" in caixa and "Lívia" in caixa
                assert "Adélia" in painel.text and "Francisco" in painel.text
            if perfil == "francisco":
                assert "Apresentar defesa" in caixa
        assert c.get("/demonstracao/inventado/caixa").status_code == 404
        assert c.post("/demonstracao/nailton/importar").status_code == 403


def test_visitas_independentes_e_reinicio(app_modelo):
    with TestClient(app_modelo) as c:
        c.get("/demonstracao")
        original = c.cookies[COOKIE]
        base = "/demonstracao/nailton"
        pedido = {"mudar": {"dias_revisao": 9}}
        assert c.post(base + "/painel", json=pedido).json()["dias_revisao"] == 9
        assert 'value="9"' in c.get(base + "/caixa").text
        assert 'value="9"' not in c.get("/demonstracao/solo/caixa").text
        c.cookies.clear()
        c.get("/escritorio-modelo")
        assert c.cookies[COOKIE] != original
        assert 'value="9"' not in c.get(base + "/caixa").text
        c.cookies.clear()
        c.cookies.set(COOKIE, original, domain="testserver.local")
        assert 'value="9"' in c.get(base + "/caixa").text
        assert c.post("/demonstracao/reiniciar").status_code == 200
        assert 'value="9"' not in c.get(base + "/caixa").text


def test_modelo_na_entrada_publica(tmp_path):
    cfg = Config(escritorios=tmp_path / "casas", url_publica="https://exemplo.test", _env_file=None)
    with TestClient(predio.criar(cfg), base_url=cfg.url_publica) as c:
        assert c.get("/demonstracao").status_code == 200
        assert "Olá, Nailton" in c.get("/demonstracao/nailton/caixa").text
        assert "Olá, Adélia" in c.get("/demonstracao/adelia/caixa").text
