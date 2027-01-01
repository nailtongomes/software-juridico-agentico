"""O primeiro dia em cinco prazos, quem prepara a importação e a IA que perdeu a ligação
(R-512 a R-516)."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_contas import EU, cfg, mcp, pedido, site  # noqa: F401
from test_esteira import publicar
from test_importacao import PROCESSOS, arq
from test_mcp import servir, texto

import prumo
from prumo import (
    agentes,
    assentos,
    caderno,
    colunas,
    conexao,
    contas,
    convite_email,
    convites,
    db,
    diario,
    escritorio,
    escritorios,
    importacao,
    markdown,
    pessoas,
    planilha,
    primeiros_dias,
    recados,
    versao_vista,
    views,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import Conflito, NaoEncontrado, SemPermissao
from prumo.main import criar_app

DOCS = Path(__file__).parents[1] / "docs" / "primeiro-dia"


def passos(banco) -> dict[str, primeiros_dias.Passo]:
    with db.leitura(banco) as con:
        return primeiros_dias.ver(con)


def abertos(banco, quem: Ator) -> set[str]:
    conexao.onde_estamos(banco, quem)
    return {k for k, p in passos(banco).items() if not p.feito}


def comecar(esc: Escritorio) -> None:
    with db.transacao(esc.banco) as con:
        primeiros_dias.criar(con, esc.ana)


def soltar(banco) -> None:
    """Ninguém entrou ainda, a não ser a Ana."""
    with db.transacao(banco) as con:
        con.execute(
            "DELETE FROM token WHERE pessoa_id NOT IN (SELECT id FROM pessoa WHERE nome = ?)",
            ("Ana Lima",),
        )


def entrar(banco, pessoa_id: str) -> None:
    convite = convites.convidar(banco, None, pessoa_id)["url"].rsplit("/", 1)[1]
    convites.trocar_codigo(banco, convites.novo_codigo(banco, convite, "total"))


# ---------------------------------------------------------------- os cinco


def test_a_conta_nova_nasce_com_os_cinco(site, cfg):  # noqa: F811
    r = site.post("/conta", data={**EU, "termos": "1"})
    convite = urlsplit(r.headers["location"]).path
    (c,) = escritorios.codigos(cfg)
    banco = escritorios.config_de(cfg, c).banco
    assert not passos(banco)  # só quando a pessoa entra
    token = site.post(f"{convite}/token", json={}).json()["token"]
    dito = mcp(site, token, "onde_estamos").text
    assert "Passo de agora (1 de 5): Seus processos" in dito
    assert "Primeira conversa" in dito  # quem criou foi o Prumo, e não a pessoa
    eu = pessoas.autenticar(banco, token, "ia")
    d = conexao.onde_estamos(banco, eu)
    assert tuple(passos(banco)) == primeiros_dias.CHAVES
    datas = [t["data"] for t in d["minhas_tarefas"]]
    assert len(datas) == 5 and datas == sorted(datas) and all(datas)
    assert d["passo"]["prazo"]  # já está na lista: a tela não repete em cima
    # cada um leva ao seu lugar no passo a passo
    guia = (DOCS / "README.md").read_text()
    for chave, p in passos(banco).items():
        assert f"#{chave}" in caderno.ler(banco, eu, p.id)["corpo_md"]
        assert f'<a id="{chave}"></a>' in guia
    # trocar de aparelho não traz tudo de volta
    with db.transacao(banco) as con:
        primeiros_dias.criar(con, eu)
    assert len(conexao.onde_estamos(banco, eu)["minhas_tarefas"]) == 5


def test_cada_um_se_encerra_quando_acontece(esc: Escritorio):
    soltar(esc.banco)
    comecar(esc)
    todos = set(primeiros_dias.CHAVES)
    assert abertos(esc.banco, esc.ana) == todos

    escritorio.montar_equipe(esc.banco, esc.ana, [{"nome": "Ana Lima", "oab": "RN 1001"}], True)
    pub = publicar(esc, None)
    diario.marcar(esc.banco, "OAB RN 1001")
    assert "publicacoes" in abertos(esc.banco, esc.ana)  # leu, e há uma sem destino
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE nota SET campos_json = json_set(campos_json, '$.destino', 'ciencia') "
            "WHERE id = ?",
            (pub,),
        )
    assert abertos(esc.banco, esc.ana) == todos - {"publicacoes"}

    for sistema, chave in (("Astrea", "sistema"), ("Planilha da Ana", "planilha")):
        d = importacao.trazer(esc.banco, esc.ana, sistema, arq(PROCESSOS, "p.csv"))
        importacao.ajustar(
            esc.banco, esc.ana, d["id"], ajustes={"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
        )
        assert chave in abertos(esc.banco, esc.ana)  # preparar não é gravar
        if chave == "planilha":  # as mesmas linhas não entram de novo: muda uma
            d = importacao.trazer(
                esc.banco, esc.ana, sistema, arq("Cliente\nLia Reis\n", "c.csv"), "clientes"
            )
        importacao.gravar(esc.banco, esc.ana, d["id"])
        assert chave not in abertos(esc.banco, esc.ana)

    # cadastrado que não entrou não conta; uma IA que só lê outro sistema não é assento
    agentes.trazer_de(esc.banco, esc.ana, "Astrea")
    assert abertos(esc.banco, esc.ana) == {"equipe", "ias"}
    entrar(esc.banco, esc.eva.pessoa_id)
    assentos.ocupar(esc.banco, esc.ana, "cadastro", "Muse")
    assert abertos(esc.banco, esc.ana) == set()


def test_nao_uso_encerra_e_agora_nao_adia(esc: Escritorio):
    comecar(esc)
    p = passos(esc.banco)["sistema"]
    escritorio.pular(esc.banco, esc.ana, "sistema")
    depois = passos(esc.banco)["sistema"]
    assert depois.ate > p.ate and not depois.feito
    escritorio.pular(esc.banco, esc.ana, "sistema")
    assert passos(esc.banco)["sistema"].feito
    x = passos(esc.banco)["planilha"]
    versao = caderno.ler(esc.banco, esc.ana, x.id)["versao"]
    conexao.atualizar(esc.banco, esc.ana, x.id, versao, {"situacao": "feito"})
    assert passos(esc.banco)["planilha"].feito
    # quem não se aplica não volta como passo
    escritorio.pular(esc.banco, esc.ana, "publicacoes")
    assert conexao.onde_estamos(esc.banco, esc.ana)["passo"]["id"] == "ias"


# ---------------------------------------------------------------- passar a quem entrou


async def test_a_secretaria_entra_e_recebe_os_prazos(esc: Escritorio):
    soltar(esc.banco)
    comecar(esc)
    x = passos(esc.banco)["planilha"]
    with pytest.raises(Conflito, match="ainda não entrou"):
        conexao.passar(esc.banco, esc.ana, x.id, "Eva")
    entrar(esc.banco, esc.eva.pessoa_id)
    with db.leitura(esc.banco) as con:
        ditos = [r["texto"] for r in recados.novos(con, esc.ana)]
    assert any("entrou no Prumo e pode cuidar de" in t for t in ditos)
    assert "agora é com" in conexao.passar(esc.banco, esc.ana, x.id, "Eva")["mensagem"]
    assert passos(esc.banco)["planilha"].quem == esc.eva.pessoa_id
    # é o passo dela, e não mais o do sócio
    dela = conexao.onde_estamos(esc.banco, esc.eva)
    assert (dela["passo"]["id"], dela["passo"]["n"]) == ("planilha", 3)
    assert "modelo e um pedido pronto" in markdown.onde_estamos(dela, "Lima")
    for chave in ("publicacoes", "sistema"):
        escritorio.pular(esc.banco, esc.ana, chave)
    assert conexao.onde_estamos(esc.banco, esc.ana)["passo"]["id"] == "ias"
    assert "[com Eva" in markdown.montagem(escritorio.situacao(esc.banco, esc.ana))


async def test_passar_pela_ia(esc: Escritorio):
    comecar(esc)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            i = passos(esc.banco)["planilha"].id
            dito = texto(await ana.call_tool("passar", {"item": i, "para": "Eva"}))
            assert "agora é com" in dito


# ---------------------------------------------------------------- quem prepara e quem grava


def test_a_secretaria_prepara_e_o_socio_da_o_ok(esc: Escritorio):
    for quem in (esc.eva, esc.dora):
        d = importacao.trazer(esc.banco, quem, f"Planilha {quem.nome}", arq(PROCESSOS, "p.csv"))
        for f in (importacao.gravar, importacao.desfazer):
            with pytest.raises(SemPermissao, match="ok final"):
                f(esc.banco, quem, d["id"])
        with pytest.raises(SemPermissao):
            importacao.gravar_prontos(esc.banco, quem)
        importacao.ajustar(
            esc.banco, quem, d["id"], ajustes={"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
        )
        assert [x["id"] for x in importacao.listar(esc.banco, quem)] == [d["id"]]
    # uma não vê o que a outra trouxe; o sócio vê tudo, e de quem é
    with pytest.raises(NaoEncontrado):
        importacao.ver(esc.banco, esc.eva, d["id"])
    alertas = " ".join(conexao.onde_estamos(esc.banco, esc.ana)["alertas"])
    assert "falta o ok final de um sócio" in alertas
    assert importacao.ver(esc.banco, esc.ana, d["id"])["de"] == esc.dora.nome
    importacao.gravar(esc.banco, esc.ana, d["id"])
    with pytest.raises(SemPermissao):
        agentes.trazer_de(esc.banco, esc.eva, "Astrea")  # chave para uma IA de fora: só o sócio


def test_o_que_o_socio_conferiu_nao_mostra_o_sigiloso(esc: Escritorio):
    esc.caso_completo(quem=esc.ana, sigiloso=True)
    numero = "0801234-75.2025.8.20.0001"
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT campos_json FROM nota WHERE tipo = 'processo'").fetchone()
        numero = re.search(r"[\d.-]{20,25}", x["campos_json"])[0]
    tabela = f"Número do processo;Cliente;Vara\n{numero};Zeca Pires;9ª Vara de Natal\n"
    d = importacao.trazer(esc.banco, esc.eva, "Astrea", arq(tabela, "p.csv"))
    visto = importacao.ver(esc.banco, esc.ana, d["id"])  # confere com os olhos do sócio
    assert "João da Silva" in str(visto["resultado"])
    dela = importacao.ver(esc.banco, esc.eva, d["id"])
    assert "João da Silva" not in str(dela["resultado"])


def test_as_telas_de_quem_prepara(esc: Escritorio):
    d = importacao.trazer(esc.banco, esc.eva, "Astrea", arq(PROCESSOS, "p.csv"))
    importacao.ajustar(
        esc.banco, esc.eva, d["id"], ajustes={"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
    )
    app = criar_app(Config(banco=esc.banco, escritorio="Lima", _env_file=None))
    with TestClient(app) as c:
        base = views.gerar(esc.banco, esc.eva, "importacao")["caminho"]
        lista = c.get(base).text
        assert "Levar para outro sistema" not in lista and "Falta o ok de um sócio" in lista
        uma = c.get(f"{base}/{d['id']}").text
        assert 'data-acao="gravar"' not in uma and "Falta o ok de um sócio" in uma
        assert c.post(f"{base}/{d['id']}/gravar").status_code == 403
        do_socio = views.gerar(esc.banco, esc.ana, "importacao")["caminho"]
        assert 'data-acao="gravar"' in c.get(f"{do_socio}/{d['id']}").text


async def test_a_secretaria_pela_ia_nao_recebe_chave(esc: Escritorio):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["eva"]) as eva:
            dito = texto(await eva.call_tool("importar", {"sistema": "Astrea"}))
            assert "ok final é de um sócio" in dito and "/agente/" not in dito


def test_o_modelo_e_entendido_inteiro():
    with pytest.raises(Exception, match="Só achei o cabeçalho"):
        planilha.ler(DOCS / "modelo-prumo.xlsx")
    import openpyxl

    nomes = [c.value for c in openpyxl.load_workbook(DOCS / "modelo-prumo.xlsx").active[1]]
    linha = ["0801234-75.2025.8.20.0001", "Maria", "111.444.777-35", "ativo", "Banco", "1ª Vara"]
    linha += ["Procedimento Comum", "Cível", "Ana", "20/01/2027", "Réplica", "não"]
    linha += ["https://drive.example/x"]
    assert colunas.adivinhar_assunto(nomes, "modelo-prumo.xlsx") == "processos"
    destinos = colunas.sugerir(nomes, "processos", [linha])
    assert all("." in d for d in destinos.values()) and len(set(destinos.values())) == len(nomes)


# ---------------------------------------------------------------- a IA perdeu a ligação


def em_uso(cfg, **mais):  # noqa: F811
    um = contas.criar(cfg, pedido(email="iris@prado.example", **mais))
    banco = escritorios.config_de(cfg, um["codigo"]).banco
    codigo = convites.novo_codigo(banco, um["convite"].rsplit("/", 1)[1], "total")
    convites.trocar_codigo(banco, codigo)
    return um, banco


def test_o_link_novo_vai_so_ao_email_do_cadastro(cfg):  # noqa: F811
    com = cfg.model_copy(update={"email_servidor": "smtp.example"})
    _, banco = em_uso(cfg)
    foram: list = []
    enviar = lambda *a: foram.append(a[1:]) or ""  # noqa: E731
    # quem sabe a OAB, com outro nome e outro e-mail, não recebe nada: nem o link, nem o endereço
    r = contas.voltar(com, "RN 1234", "", enviar)
    ((para, _, texto_),) = foram
    assert para == "iris@prado.example" and "/convite/" in texto_
    assert "/convite/" not in str(r) and "iris@" not in str(r) and r["situacao"] == "no_email"
    # de novo, em seguida: não enche a caixa
    contas.criar(com, pedido(email="iris@prado.example"), enviar=enviar)
    assert len(foram) == 1
    # o link liga de verdade, e a pessoa fica sabendo que pediram
    codigo = convites.novo_codigo(banco, re.search(r"/convite/(\S+)", texto_)[1], "total")
    token = convites.trocar_codigo(banco, codigo)["token"]
    eu = pessoas.autenticar(banco, token, "ia")
    with db.leitura(banco) as con:
        assert "pediram um link novo" in " ".join(r["texto"] for r in recados.novos(con, eu))


def test_sem_email_ou_sem_conta_diz_o_que_fazer(cfg, site):  # noqa: F811
    com = cfg.model_copy(update={"email_servidor": "smtp.example"})
    em_uso(cfg)
    with pytest.raises(Conflito, match="a senha não vale"):  # não saiu: não finge que saiu
        contas.voltar(com, "RN 1234", "", lambda *_: "a senha não vale")
    r = site.post("/contas/voltar", json={"oab": "RN 1234"})  # este servidor não manda e-mail
    assert r.status_code == 409 and "não manda e-mail" in r.text and "fale@prumo" in r.text
    assert site.post("/contas/voltar", json={"oab": "RN 9999"}).status_code == 404
    assert site.post("/contas/voltar", json={}).status_code == 422
    assert "/contas/voltar" in site.get("/llms.txt").text


def test_pela_tela_diz_que_foi_ao_email(cfg, site, monkeypatch):  # noqa: F811
    em_uso(cfg)
    monkeypatch.setattr(convite_email, "de_novo", lambda *_: "")
    r = site.post("/conta", data={**EU, "email": "iris@prado.example", "termos": "1"})
    assert r.status_code == 200 and "Você já tem conta: veja o seu e-mail" in r.text


# ---------------------------------------------------------------- o que mudou


def test_a_frase_e_da_versao_de_agora():
    assert versao_vista.NOVO[0] == prumo.__version__
    assert len(versao_vista.NOVO[1]) < 300


def test_cada_ia_ouve_uma_vez(esc: Escritorio, monkeypatch):
    assert not conexao.onde_estamos(esc.banco, esc.bruno)["versao_nova"]  # acabou de chegar
    esc.caso_completo()
    monkeypatch.setattr(versao_vista, "__version__", "9.9.9")
    d = conexao.onde_estamos(esc.banco, esc.bruno)
    assert d["versao_nova"] == versao_vista.NOVO[1]
    assert "mudou desde a sua última vez" in markdown.onde_estamos(d, "Lima")
    assert not conexao.onde_estamos(esc.banco, esc.bruno)["versao_nova"]
    tela = Ator(esc.bruno.pessoa_id, esc.bruno.nome, "advogado", "total", "link")
    assert not conexao.onde_estamos(esc.banco, tela)["versao_nova"]


@pytest.mark.parametrize("identificacao", ["RN 1234", "IRIS@prado.example"])
def test_voltar_pelo_navegador(cfg, monkeypatch, identificacao):  # noqa: F811
    from prumo import correio, predio

    em_uso(cfg)
    enviados = []
    monkeypatch.setattr(correio, "por_smtp", lambda *args: enviados.append(args[1:]) or "")
    com = cfg.model_copy(update={"email_servidor": "smtp.example"})
    with TestClient(predio.criar(com), follow_redirects=False) as cliente:
        assert 'href="/entrar"' in cliente.get("/").text
        assert "Receber link" in cliente.get("/entrar").text
        ok = cliente.post("/entrar", data={"conta": identificacao})
        outro = cliente.post("/entrar", data={"conta": "outra@example.org"})
        assert ok.status_code == 200 and ok.text == outro.text
        assert "/convite/" not in ok.text and "iris@" not in ok.text
        ((para, _, mensagem),) = enviados
        assert para == "iris@prado.example"
        caminho = re.search(r"/convite/(\S+)", mensagem)[0]
        for _ in range(2):
            assert "Abrir meu escritório" in cliente.get(caminho).text
        abriu = cliente.post(caminho + "/abrir")
        assert abriu.status_code == 303
        destino = abriu.headers["location"]
        assert destino.endswith("/caixa") and cliente.get(destino).status_code == 200
        assert cliente.post(caminho + "/abrir").status_code == 404
        assert cliente.post(caminho + "/token", json={}).status_code == 404


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("escopo", "leitura"),
        ("escopo", "prepara"),
        ("expira_em", "2001-01-01T00:00:00+00:00"),
        ("papel", "agente"),
    ],
)
def test_convite_sem_acesso_pessoal(cfg, site, campo, valor):  # noqa: F811
    um = contas.criar(cfg, pedido())
    banco = escritorios.config_de(cfg, um["codigo"]).banco
    with db.transacao(banco) as con:
        if campo == "papel":
            con.execute("UPDATE pessoa SET papel = ?", (valor,))
        elif campo == "escopo":
            con.execute("UPDATE link SET escopo = ?", (valor,))
        else:
            con.execute("UPDATE link SET expira_em = ?", (valor,))
    caminho = urlsplit(um["convite"]).path
    assert "Abrir meu escritório" not in site.get(caminho).text
    assert site.post(caminho + "/abrir").status_code in (403, 404)


def test_convite_so_entra_uma_vez_entre_ia_e_web(cfg):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor

    from prumo.erros import NaoEncontrado

    um = contas.criar(cfg, pedido())
    banco = escritorios.config_de(cfg, um["codigo"]).banco
    chave = um["convite"].rsplit("/", 1)[1]
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados = [
            pool.submit(acao, banco, chave)
            for acao in (convites.entrar_na_web, convites.token_direto)
        ]
    erros = [r.exception() for r in resultados if r.exception()]
    assert len(erros) == 1 and isinstance(erros[0], NaoEncontrado)
