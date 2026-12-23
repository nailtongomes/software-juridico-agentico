"""Avisos por e-mail e a lista para a IA da pessoa (R-199 a R-201), sem provedor de verdade."""

import re
from datetime import datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from pauta import caderno, conexao, correio, db, escritorio, trabalho, views
from pauta.config import Config
from pauta.erros import Invalido, NaoEncontrado, SemPermissao
from pauta.main import criar_app
from pauta.relogio import agora

QUARTA = "2026-03-11"
MANHA = datetime(2026, 3, 11, 9, 0)
AMANHA, SEGUNDA = "2026-03-12", "2026-03-16"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", QUARTA)


class Correio:
    """No lugar do provedor: guarda o que sairia; com `erro`, recusa como ele recusaria."""

    def __init__(self) -> None:
        self.saiu: list[tuple[str, str, str]] = []
        self.erro = ""

    def __call__(self, cfg: Config, para: str, assunto: str, dizeres: str) -> str:
        if not self.erro:
            self.saiu.append((para, assunto, dizeres))
        return self.erro

    def para(self, quem: str) -> list[str]:
        return [f"{a}\n{t}" for p, a, t in self.saiu if p.startswith(quem)]


@pytest.fixture
def caixa(monkeypatch) -> Correio:
    c = Correio()
    monkeypatch.setattr(correio, "por_smtp", c)
    return c


@pytest.fixture
def cfg(esc: Escritorio) -> Config:
    return Config(
        banco=esc.banco,
        escritorio="Lima Advogados",
        url_publica="https://pauta.exemplo",
        email_servidor="smtp.exemplo.com",
    )


def codigo_de(mensagem: str) -> str:
    return re.search(r"https://pauta\.exemplo/avisos/(\S+)", mensagem)[1]


def ligar(esc, cfg, caixa, *quem, quando="urgente"):
    for q in quem:
        correio.configurar(esc.banco, q, cfg, "", quando)
        correio.confirmar(esc.banco, codigo_de(caixa.saiu.pop()[2]))


def prazo(esc: Escritorio, fatal: str, quem=None, descricao="Contestação", **caso) -> tuple:
    _, c, p = esc.caso_completo(quem, **caso)
    dados = {"descricao": descricao, "processo": p["id"], "data_fatal": fatal}
    dados["responsavel"] = (quem or esc.bruno).pessoa_id
    return c, caderno.registrar(esc.banco, quem or esc.dora, "prazo", dados)["id"]


def alertas(esc, quem) -> str:
    return " ".join(conexao.onde_estamos(esc.banco, quem)["alertas"])


# ---------------------------------------------------------------- ligar e confirmar


def test_nada_sai_antes_de_confirmar(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    r = correio.configurar(esc.banco, esc.bruno, cfg, "", "urgente")
    assert r["email"] == "bruno@teste.adv.br" and "confirmar" in r["mensagem"]
    assert "Falta confirmar o e-mail" in alertas(esc, esc.bruno)
    para, _, dizeres = caixa.saiu.pop()
    assert para == "bruno@teste.adv.br"
    carteiro = correio.Carteiro(esc.banco, cfg, lambda m: None)
    carteiro.passo(MANHA)
    assert caixa.saiu == []

    with TestClient(criar_app(cfg)) as web:
        pagina = f"/avisos/{codigo_de(dizeres)}"
        assert "Sim, receber aqui" in web.get(pagina).text  # o antivírus que abre não confirma
        carteiro.passo(MANHA)
        assert caixa.saiu == []
        assert "Pronto" in web.post(pagina).text
        assert "Pronto" in web.get(pagina).text  # tocar de novo não assusta
        assert web.get("/avisos/inventado").status_code == 404
    carteiro.passo(MANHA)
    assert len(caixa.para("bruno")) == 1 and "confirmar" not in alertas(esc, esc.bruno)
    with db.leitura(esc.banco) as con:
        assert codigo_de(dizeres) not in str(tuple(con.execute("SELECT * FROM canal").fetchone()))


def test_codigo_vence_e_nao_se_pede_em_rajada(esc: Escritorio, cfg, caixa):
    correio.configurar(esc.banco, esc.bruno, cfg, "b@exemplo.com", "urgente")
    with pytest.raises(Invalido, match="Acabei de mandar"):  # não vira máquina de mandar e-mail
        correio.configurar(esc.banco, esc.bruno, cfg, "outra@exemplo.com", "urgente")
    velho = (datetime.fromisoformat(agora()) - timedelta(hours=49)).isoformat()
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE canal SET pedido_em = ?", (velho,))
    with pytest.raises(NaoEncontrado, match="não vale mais"):
        correio.confirmar(esc.banco, codigo_de(caixa.saiu[0][2]))


def test_so_a_propria_pessoa_e_so_com_endereco_valido(esc: Escritorio, cfg, caixa):
    with pytest.raises(SemPermissao):
        correio.configurar(esc.banco, esc.robo, cfg, "x@y.com", "urgente")
    for ruim in ("bruno", "a@b", "a@b.com\nBcc: c@d.com", "a@b.com, c@d.com"):
        with pytest.raises(Invalido, match="e-mail válido"):
            correio.configurar(esc.banco, esc.bruno, cfg, ruim, "urgente")
    sem = cfg.model_copy(update={"email_servidor": ""})
    with pytest.raises(Invalido, match="sem e-mail configurado"):
        correio.configurar(esc.banco, esc.bruno, sem, "", "urgente")
    caixa.erro = "o servidor de e-mail recusou o destinatário"
    with pytest.raises(Invalido, match="não saiu"):
        correio.configurar(esc.banco, esc.bruno, cfg, "", "urgente")
    assert not correio.situacao(esc.banco, esc.bruno)["ligado"]  # nada pela metade


# ---------------------------------------------------------------- o que chega, e a quem


def test_vespera_dia_e_vencido_a_quem_faz_e_a_quem_controla(
    esc: Escritorio, cfg, caixa, monkeypatch
):
    _, p = prazo(esc, SEGUNDA)
    ligar(esc, cfg, caixa, esc.bruno, esc.dora, esc.carla)
    carteiro = correio.Carteiro(esc.banco, cfg, lambda m: None)
    carteiro.passo(MANHA)
    assert caixa.saiu == []  # quarta: segunda ainda está longe

    esperado = {
        "2026-03-13": "Vence no próximo dia útil, 16/03: Contestação",  # sexta
        SEGUNDA: "Vence hoje, 16/03: Contestação",
        "2026-03-17": "Venceu em 16/03 e está sem comprovante: Contestação",
        "2026-03-18": "Venceu em 16/03 e está sem comprovante: Contestação",
    }  # fmt: skip
    for quando, frase in esperado.items():
        monkeypatch.setenv("PAUTA_HOJE", quando)
        caixa.saiu.clear()
        for _ in range(3):  # um passo por minuto não repete o aviso
            carteiro.passo(MANHA)
        for quem in ("bruno", "dora"):
            [m] = caixa.para(quem)  # vencido, um por dia, até alguém resolver
            assert m.startswith("Pauta: 1 aviso urgente") and f"- {frase}" in m
        assert caixa.para("carla") == []
    trabalho.encerrar_prazo(esc.banco, esc.bruno, p, "dispensado", "Acordo.")
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-19")
    caixa.saiu.clear()
    carteiro.passo(MANHA)
    assert caixa.para("bruno") == []


def test_quem_cobre_ferias_recebe(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    ferias = {"pessoa": esc.bruno.pessoa_id, "cobre": esc.carla.pessoa_id}
    ferias |= {"inicio": "2026-03-09", "fim": "2026-03-20"}
    caderno.registrar(esc.banco, esc.bruno, "ausencia", ferias)
    ligar(esc, cfg, caixa, esc.carla)
    correio.Carteiro(esc.banco, cfg, lambda m: None).passo(MANHA)
    assert "Vence hoje" in caixa.para("carla")[0]


def test_email_nao_leva_cliente_caso_nem_sigilo(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    prazo(esc, QUARTA, esc.bruno, "Oitiva da Fulana", sigiloso=True)
    ligar(esc, cfg, caixa, esc.bruno, esc.ana)
    correio.Carteiro(esc.banco, cfg, lambda m: None).passo(MANHA)
    [m] = caixa.para("bruno")
    assert "2 avisos urgentes" in m and m.count("Vence hoje, 11/03") == 2
    for fora in ("Fulana", "João", "Revisional", "0801234", "http"):
        assert fora not in m
    assert caixa.para("ana") == []  # vê os casos, mas o prazo não é dela


def test_urgente_ou_tudo(esc: Escritorio, cfg, caixa, monkeypatch):
    ligar(esc, cfg, caixa, esc.bruno)
    ligar(esc, cfg, caixa, esc.carla, quando="tudo")
    for quem in ("Bruno", "Carla"):
        t = {"o_que": f"Ligar ao perito ({quem})", "quem": quem}
        caderno.registrar(esc.banco, esc.dora, "tarefa", t)
    carteiro = correio.Carteiro(esc.banco, cfg, lambda m: None)
    carteiro.passo(MANHA)
    [m] = caixa.para("carla")
    assert caixa.para("bruno") == [] and "novidades" in m and "Ligar ao perito (Carla)" in m
    # o que não é urgente vai junto, no máximo de hora em hora
    caderno.registrar(esc.banco, esc.dora, "tarefa", {"o_que": "Outra", "quem": "Carla"})
    carteiro.passo(MANHA)
    assert len(caixa.para("carla")) == 1
    depois = datetime.fromisoformat(agora()) + timedelta(hours=2)
    monkeypatch.setattr(correio, "agora", lambda: depois.isoformat(timespec="seconds"))
    carteiro.passo(MANHA)
    assert len(caixa.para("carla")) == 2
    r = correio.configurar(esc.banco, esc.carla, cfg, "", "nunca")
    assert r["ligado"] is False
    caderno.registrar(esc.banco, esc.dora, "tarefa", {"o_que": "Mais uma", "quem": "Carla"})
    monkeypatch.setattr(correio, "agora", lambda: (depois + timedelta(hours=2)).isoformat())
    carteiro.passo(MANHA)
    assert len(caixa.para("carla")) == 2


def test_de_madrugada_espera_a_manha(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    ligar(esc, cfg, caixa, esc.bruno)
    carteiro = correio.Carteiro(esc.banco, cfg, lambda m: None)
    for hora in (0, 6, 21, 23):
        carteiro.passo(MANHA.replace(hour=hora))
    assert caixa.saiu == []
    carteiro.passo(MANHA.replace(hour=7))
    assert len(caixa.saiu) == 1


# ---------------------------------------------------------------- quando não sai (R-200)


def test_falha_aparece_e_tenta_de_novo(esc: Escritorio, cfg, caixa, monkeypatch):
    prazo(esc, QUARTA)
    ligar(esc, cfg, caixa, esc.bruno)
    caixa.erro, ditos = "o servidor de e-mail não respondeu (TimeoutError)", []
    carteiro = correio.Carteiro(esc.banco, cfg, ditos.append)
    carteiro.passo(MANHA)
    carteiro.passo(MANHA)  # espera antes de insistir
    assert len(ditos) == 1
    assert "Seus avisos por e-mail não estão saindo" in alertas(esc, esc.bruno)
    assert "Os avisos de Bruno Costa" in alertas(esc, esc.ana)
    assert "e-mail" not in alertas(esc, esc.carla)
    with db.leitura(esc.banco) as con:
        assert correio.parados(con) == (1, 1)
    # voltou: o aviso não se perdeu
    caixa.erro = ""
    depois = datetime.fromisoformat(agora()) + timedelta(minutes=6)
    monkeypatch.setattr(correio, "agora", lambda: depois.isoformat(timespec="seconds"))
    carteiro.passo(MANHA)
    assert "Vence hoje" in caixa.para("bruno")[0]
    assert "e-mail" not in alertas(esc, esc.bruno)


def test_tiraram_o_servidor_de_email(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    ligar(esc, cfg, caixa, esc.bruno)
    sem = cfg.model_copy(update={"email_servidor": ""})
    correio.Carteiro(esc.banco, sem, lambda m: None).passo(MANHA)
    assert correio.SEM_SERVIDOR in alertas(esc, esc.bruno)


def test_o_problema_de_um_nao_cala_os_outros(esc: Escritorio, cfg, caixa, monkeypatch):
    prazo(esc, QUARTA)
    ligar(esc, cfg, caixa, esc.bruno, esc.dora)

    def estoura(cfg, para, *_):
        if para.startswith("bruno"):
            raise RuntimeError("senha=segredo")
        return caixa(cfg, para, *_)

    ditos: list[str] = []
    correio.Carteiro(esc.banco, cfg, ditos.append, estoura).passo(MANHA)
    assert len(caixa.para("dora")) == 1
    assert "segredo" not in " ".join(ditos) + alertas(esc, esc.bruno)


def test_quem_saiu_nao_recebe(esc: Escritorio, cfg, caixa):
    prazo(esc, QUARTA)
    ligar(esc, cfg, caixa, esc.bruno)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (esc.bruno.pessoa_id,))
    correio.Carteiro(esc.banco, cfg, lambda m: None).passo(MANHA)
    assert caixa.saiu == []


def test_senha_so_vai_por_conexao_segura(esc: Escritorio, cfg, monkeypatch):
    passos: list[str] = []

    class Falso:
        def __init__(self, casa, porta, timeout):
            passos.append(f"abriu {casa}:{porta}")

        def starttls(self, context):
            assert context.check_hostname
            passos.append("tls")

        def login(self, usuario, senha):
            passos.append("entrou")
            raise correio.smtplib.SMTPAuthenticationError(535, b"senha segredo errada")

        def close(self):
            passos.append("fechou")

    monkeypatch.setattr(correio.smtplib, "SMTP", Falso)
    com_senha = cfg.model_copy(update={"email_usuario": "p@exemplo.com", "email_senha": "segredo"})
    erro = correio.testar(com_senha)
    assert passos == ["abriu smtp.exemplo.com:587", "tls", "entrou", "fechou"]
    assert "usuário ou a senha" in erro and "segredo" not in erro


# ---------------------------------------------------------------- conversa, tela e IA


async def test_pela_conversa_e_pela_tela(esc: Escritorio, cfg, caixa):
    with servir(esc) as url:
        async with (
            Client(url, auth=esc.tokens["bruno"]) as bruno,
            Client(url, auth=esc.tokens["robo"]) as robo,
        ):
            assert '"ligado":false' in texto(await bruno.call_tool("avisos")).replace(" ", "")
            assert "avisos" not in {f.name for f in await robo.list_tools()}
    lista = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    with TestClient(criar_app(cfg)) as web:
        assert "Avisos por e-mail" in web.get(lista).text
        r = web.post(lista.removesuffix("/caixa") + "/avisos", json={"email": "b@exemplo.com"})
        assert r.status_code == 200 and caixa.saiu[0][0] == "b@exemplo.com"


def test_lista_para_a_ia_nao_muda_de_chave(esc: Escritorio, cfg):
    """A IA de cada pessoa consulta e age só no que é novo: sem endereço de fora no meio."""
    _, p = prazo(esc, QUARTA)
    with TestClient(criar_app(cfg)) as web:
        ler = lambda q: web.get(  # noqa: E731
            "/v1/avisos", headers={"Authorization": f"Bearer {esc.tokens[q]}"}
        ).json()["avisos"]
        antes = ler("bruno")
        assert {"prazo", "aviso"} == {x["chave"].split(":")[0] for x in antes}
        assert next(x for x in antes if x["id"] == p and x["urgente"])["frase"] == (
            "Vence hoje, 11/03"
        )
        assert [x["chave"] for x in ler("bruno")] == [x["chave"] for x in antes]
        assert not any(k.startswith("_") for x in antes for k in x)
        assert ler("carla") == []
        assert web.get("/v1/avisos").status_code == 401


def test_equipe_montada_com_email_ja_sugere_o_endereco(esc: Escritorio, cfg, caixa):
    gente = [{"nome": "Rui Alves", "papel": "advogado", "email": "rui@teste.adv.br"}]
    escritorio.montar_equipe(esc.banco, esc.ana, gente, confirmar=True)
    with db.leitura(esc.banco) as con:
        i = con.execute("SELECT id FROM pessoa WHERE nome = 'Rui Alves'").fetchone()["id"]
        rui = correio.avisos.como_ator(con, i)
    assert correio.configurar(esc.banco, rui, cfg, "", "urgente")["email"] == "rui@teste.adv.br"
