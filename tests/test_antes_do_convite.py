"""O que os testes de fora mostraram antes de abrir ao público (R-338 a R-343)."""

import hashlib
import json
import shutil
import subprocess
import threading
from datetime import datetime
from importlib import resources
from pathlib import Path

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from prumo import (
    caderno,
    cli,
    cobrancas,
    contas,
    convites,
    db,
    escritorio,
    escritorios,
    mestre,
    pessoas,
    predio,
    trabalho,
    uso,
    views,
    wiki,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, NaoAutenticado, NaoEncontrado
from prumo.main import criar_app
from prumo.porta_mestre import renderizar_escritorios
from prumo.relogio import do_brasil


def campos(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


# ---------------------------------------------------------------- data e campo com outro nome


@pytest.mark.parametrize(
    ("veio", "fica"),
    [
        ("10/02/2027", "2027-02-10"),
        ("1/2/2027", "2027-02-01"),
        ("10/02/2027 15:30", "2027-02-10T15:30"),
        ("10/02/2027 às 15h", "2027-02-10T15:00"),
        ("10/02/2027, 9h05", "2027-02-10T09:05"),
        ("2027-02-10", "2027-02-10"),
        ("sexta", "sexta"),
        ("10/02/27", "10/02/27"),
    ],
)
def test_data_do_brasil(veio, fica):
    assert do_brasil(veio) == fica


def test_tarefa_e_compromisso_entendem_a_data_brasileira(esc: Escritorio):
    t = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Ligar", "ate_quando": "10/02/2027"}
    )
    assert campos(esc, t["id"])["ate_quando"] == "2027-02-10"
    assert "Li 10/02/2027 como 10 de fevereiro de 2027." in t["alertas"]
    c = caderno.registrar(
        esc.banco, esc.bruno, "compromisso", {"o_que": "Reunião", "quando": "28/12/2026 às 15h"}
    )
    assert campos(esc, c["id"])["quando"] == "2026-12-28T15:00"
    assert "Li 28/12" not in str(c)  # dia 28 só se lê de um jeito
    with pytest.raises(Invalido, match="ate_quando"):
        caderno.registrar(
            esc.banco, esc.bruno, "tarefa", {"o_que": "Ligar", "ate_quando": "31/02/2027"}
        )


def test_prazo_continua_exigindo_o_formato_do_sistema(esc: Escritorio):
    """Data fatal não se adivinha: 02/10 pode ser fevereiro ou outubro."""
    _, _, p = esc.caso_completo()
    with pytest.raises(Invalido, match="AAAA-MM-DD"):
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "prazo",
            {"descricao": "Réplica", "processo": p["id"], "data_fatal": "10/02/2027"},
        )


@pytest.mark.parametrize(
    ("tipo", "extra", "diz"),
    [
        ("tarefa", {"ate": "10/02/2027"}, r"ate \(é ate_quando\)"),
        ("tarefa", {"prazo": "sexta"}, r"prazo \(é ate_quando\)"),
        ("tarefa", {"responsavel": "Caio Nunes"}, r"responsavel \(é quem\)"),
        ("tarefa", {"entregar_em": "10/02/2027"}, "data vai em ate_quando"),
        ("tarefa", {"publicacao": "pub_12345678"}, "o id vai em origem"),
        ("compromisso", {"quando": "2027-03-10T10:00", "pessoa": "Ana"}, r"pessoa \(é dono\)"),
    ],
)
def test_campo_com_outro_nome_e_recusado_com_o_nome_certo(esc: Escritorio, tipo, extra, diz):
    """Antes, a tarefa era gravada sem dono ou sem data, e só um alerta contava."""
    with pytest.raises(Invalido, match=diz):
        caderno.registrar(esc.banco, esc.bruno, tipo, {"o_que": "Ligar", **extra})


def test_anotacao_da_casa_continua_indo_para_outros(esc: Escritorio):
    dados = {"o_que": "Ligar", "ate_quando": "2027-02-10", "prazo": "o do juiz", "sala": "3"}
    t = caderno.registrar(esc.banco, esc.bruno, "tarefa", dados)
    assert campos(esc, t["id"])["outros"] == {"prazo": "o do juiz", "sala": "3"}


# ---------------------------------------------------------------- documento que não serve


@pytest.mark.parametrize("ja_pedido", [True, False])
def test_documento_que_chegou_e_nao_serve_continua_no_mesmo_pedido(esc: Escritorio, ja_pedido):
    _, caso, _ = esc.caso_completo()
    if ja_pedido:
        with db.transacao(esc.banco) as con:
            alvo = caderno.nota_visivel(con, esc.bruno, caso["id"])
            lugar = {"caso": caso["id"]}
            d = cobrancas.cobrar(con, esc.bruno, alvo, lugar, ["Recibos"], "WhatsApp")[0]
    else:
        d = caderno.registrar(
            esc.banco,
            esc.bruno,
            "documento",
            {"arquivo": "Recibos", "caso": caso["id"], "situacao": "falta"},
        )
    r = trabalho.conferir(esc.banco, esc.bruno, d["id"], False, "vieram rasgados")
    assert r["situacao"] == "falta" and "lista do que falta" in r["mensagem"]
    ficou = campos(esc, d["id"])
    assert (ficou["situacao"], ficou["motivo"]) == ("falta", "vieram rasgados")
    with db.leitura(esc.banco) as con:
        [x] = cobrancas.pendentes(con, esc.bruno)
        assert x["voltou"] == "vieram rasgados"
        n = con.execute("SELECT count(*) AS n FROM nota WHERE tipo = 'documento'").fetchone()["n"]
    assert n == 1
    assert trabalho.conferir(esc.banco, esc.bruno, d["id"], True)["situacao"] == "conferido"


async def test_o_contexto_conta_por_que_o_documento_nao_serviu(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    d = caderno.registrar(
        esc.banco,
        esc.bruno,
        "documento",
        {"arquivo": "Recibos", "caso": caso["id"], "situacao": "falta"},
    )
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            await bruno.call_tool(
                "conferir", {"id": d["id"], "certo": False, "motivo": "vieram rasgados"}
            )
            lido = texto(await bruno.call_tool("contexto_do_caso", {"id": caso["id"]}))
    assert "Recibos" in lido and "o que veio não serviu: vieram rasgados" in lido


# ---------------------------------------------------------------- trocar a própria chave


@pytest.fixture
def site(esc: Escritorio):
    cfg = Config(
        banco=esc.banco, escritorio="Escritório Teste", url_publica="https://prumo.example"
    )
    return TestClient(criar_app(cfg))


def test_socio_sozinho_troca_a_propria_chave_e_volta(esc: Escritorio, site: TestClient):
    tela = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    caixa = views.gerar(esc.banco, esc.ana, "caixa")["caminho"]
    assert "Trocar a minha chave" in site.get(tela).text
    r = site.post(f"{tela}/minha-chave").json()
    with pytest.raises(NaoAutenticado):
        pessoas.autenticar(esc.banco, esc.tokens["ana"], "ia")
    assert site.get(tela).status_code == site.get(caixa).status_code == 404
    pessoas.autenticar(esc.banco, esc.tokens["bruno"], "ia")  # a dos outros continua
    convite = r["url"].removeprefix("https://prumo.example")
    assert "Uma chave por pessoa" in site.get(convite).text
    novo = site.post(f"{convite}/token", json={"nivel": "total"}).json()["token"]
    assert pessoas.autenticar(esc.banco, novo, "ia").pessoa_id == esc.ana.pessoa_id
    with db.leitura(esc.banco) as con:
        feitos = [
            x["acao"] for x in con.execute("SELECT acao FROM evento ORDER BY id DESC LIMIT 4")
        ]
    assert "tirou o acesso" in feitos and esc.tokens["ana"] not in str(r)


def test_trocar_a_chave_so_na_tela_de_socio(esc: Escritorio):
    with pytest.raises(Exception, match="sócio"):
        convites.trocar_a_minha(esc.banco, esc.bruno)
    with pytest.raises(Invalido) as erro:
        convites.tirar_acesso(esc.banco, esc.ana, "Ana")
    assert "Trocar a minha chave" in erro.value.como_texto()


JS = sorted((Path(__file__).parents[1] / "src" / "prumo" / "estatico").glob("*.js"))


@pytest.mark.skipif(not shutil.which("node"), reason="sem Node aqui; no GitHub há")
@pytest.mark.parametrize("arquivo", JS, ids=lambda x: x.name)
def test_o_javascript_abre(arquivo):
    """Um nome repetido derruba todos os botões da página, e nenhum teste do servidor vê."""
    r = subprocess.run(["node", "--check", str(arquivo)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- prumo uso


def test_uso_sem_trecho_de_chave_com_destaque_e_paginas(esc: Escritorio):
    from dataclasses import replace

    sem_nome = replace(esc.ana, agente="conexão prumo_AbCdEf")
    for _ in range(18):
        uso.contar(esc.banco, sem_nome, "ler", uso.CERTA)
    uso.contar(esc.banco, sem_nome, uso.WIKI, uso.CERTA, "reu")
    uso.contar(esc.banco, sem_nome, uso.WIKI, uso.CERTA, "reu")
    antes = uso.como_texto(uso.resumo(esc.banco))
    assert "prumo_" not in antes and "ATENÇÃO" not in antes
    for _ in range(3):
        uso.contar(esc.banco, sem_nome, "registrar", "invalido")
    outra = replace(esc.ana, agente="Pouco uso")
    uso.contar(esc.banco, outra, "ler", uso.PARAMETRO)  # um erro em uma chamada não é tendência
    d = uso.resumo(esc.banco)
    dito = uso.como_texto(d)
    assert (
        "ATENÇÃO: sem nome erra 13,0% das chamadas, acima da meta. Mais em: registrar (3)" in dito
    )
    assert "Pouco uso erra" not in dito
    assert "Páginas da wiki mais lidas: reu 2." in dito
    assert {f["nome"]: f["chamadas"] for f in d["ferramentas"]}["tipos"] == 2


@pytest.mark.parametrize(
    ("pedido", "conta"),
    [
        (None, "(lista)"),
        ("Publicações", "publicacoes"),
        ("relatório", "painel"),
        ("tarefa", "campos:tarefa"),
        ("coletor", "receita-coletor"),
        ("inventário da família Alves", "(outro)"),
    ],
)
def test_so_nome_do_prumo_entra_na_contagem(pedido, conta):
    assert wiki.para_contar(pedido) == conta


async def test_a_pagina_lida_e_contada_pelo_mcp(esc: Escritorio):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            await bruno.call_tool("tipos", {"tipo": "autor"})
            with pytest.raises(Exception, match="Não há tipo"):
                await bruno.call_tool("tipos", {"tipo": "segredo do cliente"})
    d = uso.resumo(esc.banco)
    assert d["paginas"] == [("(outro)", 1), ("autor", 1)] and "segredo" not in json.dumps(d)


# ---------------------------------------------------------------- duas IAs no mesmo item


async def test_duas_ias_ao_mesmo_tempo_uma_grava_e_a_outra_fica_sabendo(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    v = caderno.ler(esc.banco, esc.ana, caso["id"])["versao"]
    ditos: list[str] = []
    largada = threading.Barrier(4)

    def mudar(url: str, quem: str) -> None:
        import anyio

        async def um() -> None:
            async with Client(url, auth=esc.tokens[quem]) as c:
                await anyio.to_thread.run_sync(largada.wait)
                pedido = {"id": caso["id"], "versao": v, "campos": {"titulo": f"De {n}"}}
                try:
                    ditos.append("ok" if await c.call_tool("atualizar", pedido) else "")
                except Exception as erro:
                    ditos.append(str(erro))

        n = threading.current_thread().name
        anyio.run(um)

    with servir(esc) as url:
        todos = [
            threading.Thread(target=mudar, args=(url, q)) for q in ("ana", "bruno", "ana", "bruno")
        ]
        for t in todos:
            t.start()
        for t in todos:
            t.join()
    assert ditos.count("ok") == 1, ditos
    assert all("A nota mudou desde que você leu" in x for x in ditos if x != "ok")
    assert caderno.ler(esc.banco, esc.ana, caso["id"])["versao"] == v + 1


# ---------------------------------------------------------------- termos e aceite

TEXTO_DOS_TERMOS = {
    "2026-12-26": "6eaef6fccd594185",
    "2026-12-27": "739375da84ffe0a9",
    "2026-12-29": "cbb98ad8d81284bc",
}


def test_mudou_o_texto_dos_termos_muda_a_data():
    """O aceite guarda a data: com o texto trocado e a mesma data, ele provaria outra coisa."""
    html = (resources.files("prumo") / "telas" / "termos.html").read_text("utf-8")
    soma = hashlib.sha256(html.encode()).hexdigest()[:16]
    assert TEXTO_DOS_TERMOS.get(contas.TERMOS) == soma, f"Mude TERMOS e registre a soma: {soma}"


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(
        _env_file=None,
        escritorios=tmp_path / "todos",
        url_publica="https://prumo.example",
        contas=5,
        responsavel="Silva Ltda.",
        contato="fale@prumo.example",
        onde="São Paulo, Brasil",
    )


def conta(cfg: Config, nome="Nara Teles", oab="RN 9100", escritorio="Moura e Leal") -> str:
    p = contas.Pedido(escritorio, nome, oab, "", True)
    contas.criar(cfg, p)
    [codigo] = [
        c
        for c in escritorios.codigos(cfg)
        if escritorios.config_de(cfg, c).escritorio == escritorio
    ]
    return codigo


def test_quem_hospeda_ve_quem_aceitou_qual_versao(cfg: Config):
    codigo = conta(cfg)
    dele = escritorios.criar(cfg, "Feito por mim", "Ana Lima")["codigo"]
    a = contas.aceites(cfg)
    assert a[codigo]["nome"] == "Nara Teles" and a[codigo]["atual"] and dele not in a
    d = escritorios.listar(cfg) | {"contas": contas.listar(cfg), "aceites": a}
    html = renderizar_escritorios(d, "/mestre/x")
    assert "Termos aceitos por Nara Teles em" in html and "Sem aceite dos termos" in html
    with db.transacao(cfg.mestre) as con:
        con.execute("UPDATE conta SET termos = '2026-12-25'")
    d["aceites"] = contas.aceites(cfg)
    assert "já há outra" in renderizar_escritorios(d, "/mestre/x")


def test_termos_dizem_onde_ficam_os_dados(cfg: Config):
    with TestClient(predio.criar(cfg)) as c:
        assert "O servidor fica em São Paulo, Brasil." in c.get("/termos").text
    with TestClient(predio.criar(cfg.model_copy(update={"onde": ""}))) as c:
        assert "ainda não disse onde fica" in c.get("/termos").text


# ---------------------------------------------------------------- apagar um escritório


@pytest.mark.parametrize("fora", [True, False])
def test_apagar_so_suspenso_e_com_o_nome_por_extenso(cfg: Config, tmp_path, fora, capsys):
    from prumo import copia

    if fora:
        cfg = cfg.model_copy(update={"copias": tmp_path / "copias"})
    codigo, vizinho = conta(cfg), conta(cfg, "Ivo Reis", "RN 9200", "Reis Advogados")
    dele = escritorios.config_de(cfg, codigo)
    copia.fazer(dele.banco, dele.pasta_copias)
    do_vizinho = escritorios.config_de(cfg, vizinho)
    copia.fazer(do_vizinho.banco, do_vizinho.pasta_copias)
    mestre.receber(
        cfg.mestre,
        dele.banco,
        "Moura e Leal",
        {
            **{"chamado": "c1", "pessoa": "Nara Teles", "papel": "socio", "tipo": "ideia"},
            **{"titulo": "Mais cores", "texto": "Queria azul.", "versao": "1.0.0"},
        },
    )
    with pytest.raises(Conflito, match="em uso"):
        escritorios.apagar(cfg, codigo, "Moura e Leal")
    escritorios.suspender(cfg, codigo, "a pedido")
    for errado in ("", "moura", "Reis Advogados"):
        with pytest.raises(Invalido, match="para sempre") as erro:
            escritorios.apagar(cfg, codigo, errado)
    assert f'prumo apagar {codigo} --nome "Moura e Leal"' in erro.value.como_texto()
    assert dele.banco.exists()
    r = escritorios.apagar(cfg, codigo, "Moura e Leal")
    assert "foi apagado" in r["mensagem"] and codigo in r["falta"]
    assert escritorios.codigos(cfg) == [vizinho] and not dele.pasta_copias.exists()
    assert not [x for x in cfg.escritorios.iterdir() if codigo in x.name]
    assert any(do_vizinho.pasta_copias.iterdir())
    assert set(contas.aceites(cfg)) == {vizinho}
    ditos = json.dumps(mestre.ver(cfg.mestre), default=str)
    assert "Mais cores" in ditos and "Nara" not in ditos and "Moura" not in ditos
    with pytest.raises(NaoEncontrado):
        escritorios.apagar(cfg, codigo, "Moura e Leal")
    assert conta(cfg) in escritorios.codigos(cfg)  # a OAB ficou livre para outra conta


def test_apagar_pelo_terminal(cfg: Config, monkeypatch, capsys):
    from prumo import config

    codigo = conta(cfg)
    escritorios.suspender(cfg, codigo, "a pedido")
    monkeypatch.setenv("PRUMO_ESCRITORIOS", str(cfg.escritorios))
    config.config.cache_clear()
    try:
        assert cli.main(["apagar", codigo]) == 1
        assert "para sempre" in capsys.readouterr().err
        assert cli.main(["apagar", codigo, "--nome", "Moura e Leal"]) == 0
        assert "cópia fora do servidor" in capsys.readouterr().out
        assert cli.main(["apagar", "../fora", "--nome", "x"]) == 1
    finally:
        config.config.cache_clear()
    assert not escritorios.codigos(cfg)


def test_ia_por_quem_o_socio_responde_para_junto(esc: Escritorio):
    robo = {"nome": "Robô da Ana", "responsavel": "Ana Lima", "faz": "minutas", "papel": "ia"}
    escritorio.montar_equipe(esc.banco, esc.ana, [robo], confirmar=True)
    assert "Robô da Ana" in convites.trocar_a_minha(esc.banco, esc.ana)["mensagem"]


def test_a_rotina_da_madrugada_esquece_o_escritorio_apagado(cfg: Config):
    """Ela roda noutro processo, que já conhecia o escritório: não pode recriar a pasta dele."""
    from prumo.rotinas import para_todos

    codigo, vizinho = conta(cfg), conta(cfg, "Ivo Reis", "RN 9200", "Reis Advogados")
    feitos: list[str] = []
    passo = para_todos(
        cfg, lambda c: lambda momento: feitos.append(c.banco.parent.name), ate_suspensos=True
    )
    passo(datetime(2026, 12, 26, 2))
    assert sorted(feitos) == sorted([codigo, vizinho])
    escritorios.suspender(cfg, codigo, "a pedido")
    escritorios.apagar(cfg, codigo, "Moura e Leal")
    feitos.clear()
    passo(datetime(2026, 12, 27, 2))
    assert feitos == [vizinho] and escritorios.codigos(cfg) == [vizinho]
