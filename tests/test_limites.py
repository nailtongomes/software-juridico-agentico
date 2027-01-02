"""O uso de um escritório não derruba o servidor de todos (R-244 a R-253)."""

import json
from datetime import timedelta

import pytest
from conftest import soltar_historico
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import (
    caderno,
    cli,
    conexao,
    convites,
    copia,
    db,
    guarita,
    importacao,
    levar,
    limites,
    pessoas,
    trabalho,
    views,
    voltar,
)
from prumo.config import Config
from prumo.erros import Devagar, Invalido, SemEspaco
from prumo.main import criar_app
from prumo.relogio import hoje


def tese(esc, corpo="", titulo="Tese", quem=None):
    campos = {"titulo": titulo, "categoria": "tese"}
    return caderno.registrar(esc.banco, quem or esc.bruno, "conhecimento", campos, corpo_md=corpo)


def encher(esc, partes):
    """Põe a cota onde o banco já está: `partes` é quanto dela está usado."""
    with db.transacao(esc.banco) as con:
        con.execute("CREATE TABLE peso (x)")
        con.executemany("INSERT INTO peso VALUES (zeroblob(100000))", [()] * 60)
    with db.leitura(esc.banco) as con:
        mb = limites.usado(con) / limites.MB / partes
    limites.definir(esc.banco, "teste", banco_mb=round(mb))


# ---------------------------------------------------------------- plano (R-244)


def test_sem_plano_o_servidor_proprio_nao_tem_cota(esc):
    p = limites.plano(esc.banco)
    assert (p.nome, p.banco_mb, p.pessoas, p.por_dia) == ("proprio", 0, 0, 0)
    assert p.por_minuto  # IA em laço atrapalha também quem hospeda o próprio


def test_plano_muda_sem_reiniciar_e_o_ajuste_vale_no_lugar_do_padrao(esc):
    assert limites.definir(esc.banco, "teste", banco_mb=300).banco_mb == 300
    assert limites.plano(esc.banco) == limites.PLANOS["teste"]._replace(banco_mb=300)
    assert limites.definir(esc.banco, "assinatura") == limites.PLANOS["assinatura"]
    with pytest.raises(Invalido):
        limites.definir(esc.banco, "teste", pessoas=-1)
    with pytest.raises(Invalido):
        limites.definir(esc.banco, "ouro")


def test_o_plano_fica_no_servidor_quando_os_dados_vao_embora(esc, tmp_path):
    limites.definir(esc.banco, "teste")
    levar.pacote(esc.banco, tmp_path / "p.zip")
    levar.abrir(tmp_path / "volta.db", tmp_path / "p.zip")
    assert limites.plano(tmp_path / "volta.db").nome == "proprio"


def test_comando_plano_mostra_e_muda(esc, tmp_path, capsys):
    banco = ["--banco", str(esc.banco), "plano"]
    assert cli.main([*banco, "teste", "--por-dia", "50"]) == 0
    assert limites.plano(esc.banco).por_dia == 50
    assert "/200" in capsys.readouterr().out
    assert cli.main([*banco, "--pessoas", "3"]) == 1  # ajuste sem dizer o plano


# ---------------------------------------------------------------- espaço (R-245)


def test_perto_do_fim_avisa_quem_decide(esc):
    encher(esc, 0.9)
    assert any(
        "do espaço do plano" in x for x in conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    )
    assert not any("espaço" in x for x in conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    with db.leitura(esc.banco) as con:
        assert limites.no_limite(con)


def test_cota_estourada_o_prazo_ainda_entra(esc):
    _, _, processo = esc.caso_completo()
    n = tese(esc, "texto")
    encher(esc, 1.05)
    with pytest.raises(SemEspaco) as erro:
        tese(esc)
    assert erro.value.regra == "R-245"
    with pytest.raises(SemEspaco):
        importacao.colar(esc.banco, esc.ana, "0801234-56.2025.8.20.0001")
    with pytest.raises(SemEspaco):
        caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, corpo_md="x" * 20_000)
    caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, corpo_md="mais curto")
    prazo = {
        "processo": processo["id"],
        "descricao": "Réplica",
        "responsavel": "Bruno Costa",
        "data_fatal": hoje().isoformat(),
    }
    assert caderno.registrar(esc.banco, esc.bruno, "prazo", prazo)["id"]
    alertas = conexao.onde_estamos(esc.banco, esc.bruno)["alertas"]
    assert any("acabou" in x for x in alertas)  # aqui, todos precisam saber


def test_no_fim_da_reserva_o_sqlite_segura_e_ninguem_fica_sem_saber(esc, tmp_path):
    n = tese(esc, "o que já está aqui continua legível")
    encher(esc, 1.3)
    with pytest.raises(SemEspaco) as erro, db.transacao(esc.banco) as con:
        con.executemany("INSERT INTO peso VALUES (zeroblob(100000))", [()] * 20)
    assert "Nada foi gravado" in erro.value.mensagem
    assert conexao.onde_estamos(esc.banco, esc.bruno)["alertas"][0].startswith("PAROU")
    assert "legível" in caderno.ler(esc.banco, esc.bruno, n["id"])["corpo_md"]
    levar.pacote(esc.banco, tmp_path / "saida.zip", esc.ana)  # sair, sempre
    assert views.gerar(esc.banco, esc.ana, "caixa")["caminho"]
    limites.definir(esc.banco, "assinatura")  # aumentar tem de funcionar com tudo cheio
    assert tese(esc)["id"]


def test_o_aviso_de_parada_vem_antes_da_primeira_recusa(esc):
    encher(esc, 1.02)
    entraram = 0
    with pytest.raises(SemEspaco):
        while entraram < 3_000:
            with db.transacao(esc.banco) as con:
                con.execute("INSERT INTO peso VALUES (zeroblob(9000))")
            entraram += 1
    assert entraram  # a reserva existe
    assert conexao.onde_estamos(esc.banco, esc.bruno)["alertas"][0].startswith("PAROU")


# ---------------------------------------------------------------- tamanho e histórico


@pytest.mark.parametrize(
    "pedido",
    [
        {"titulo": "t" * 501},
        {"corpo": "x" * 100_001},
    ],
)
def test_nota_grande_demais_e_recusada_inteira(esc, pedido):
    with pytest.raises(Invalido) as erro:
        tese(esc, **pedido)
    assert erro.value.regra == "R-246" and "Nada foi gravado" in erro.value.mensagem


def test_acrescentar_tambem_tem_teto_e_encurtar_sempre_pode(esc):
    n = tese(esc, "x" * 99_990)
    with pytest.raises(Invalido):
        caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, acrescentar_ao_corpo="y" * 50)
    with db.transacao(esc.banco) as con:  # nota de antes do limite
        con.execute("UPDATE nota SET corpo_md = ? WHERE id = ?", ("x" * 300_000, n["id"]))
    caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, corpo_md="x" * 200_000)


def test_o_historico_nao_guarda_a_nota_inteira_a_cada_linha(esc):
    n = tese(esc, "palavra " * 5_000)
    for v in range(1, 31):
        caderno.atualizar(esc.banco, esc.bruno, n["id"], v, acrescentar_ao_corpo=f"linha {v}")
    with db.leitura(esc.banco) as con:
        x = con.execute(
            "SELECT sum(length(coalesce(antes_json, '')) + length(coalesce(depois_json, ''))) "
            "FROM evento WHERE nota_id = ?",
            (n["id"],),
        ).fetchone()[0]
    assert x < 10_000  # eram 2,4 milhões
    assert (
        caderno.ler(esc.banco, esc.bruno, n["id"])["historico"][0]["mudou"][0]["campo"]
        == "corpo_md"
    )


def test_busca_com_texto_colado_nao_vira_consulta_gigante():
    assert caderno.consulta_fts("palavra " * 5_000).count("*") == 16


# ---------------------------------------------------------------- desfazer (R-253)


def test_desfazer_volta_uma_mudanca_por_vez(esc):
    n = tese(esc, "um", titulo="Juros")
    caderno.atualizar(esc.banco, esc.bruno, n["id"], 1, acrescentar_ao_corpo="dois")
    caderno.atualizar(esc.banco, esc.bruno, n["id"], 2, {"titulo": "Outra"}, corpo_md="apaguei")
    ler = lambda: caderno.ler(esc.banco, esc.bruno, n["id"])  # noqa: E731
    voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert (ler()["corpo_md"], ler()["titulo"]) == ("um\n\ndois", "Juros")
    voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert ler()["corpo_md"] == "um"
    with pytest.raises(Invalido) as erro:  # chegou no registro
        voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert erro.value.regra == "R-253"
    caderno.atualizar(esc.banco, esc.bruno, n["id"], 5, corpo_md="de novo")
    voltar.itens(esc.banco, esc.bruno, [n["id"]])
    assert ler()["corpo_md"] == "um"


CONTA_REFEITA = {"causa_da_data": "conta_refeita"}


def test_desfazer_nao_devolve_a_conferencia_do_prazo(esc):
    _, _, processo = esc.caso_completo()
    p = caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "processo": processo["id"],
            "descricao": "Réplica",
            "responsavel": "Bruno Costa",
            "data_fatal": "2038-03-10",
        },
    )
    trabalho.conferir(esc.banco, esc.dora, p["id"], True)
    v = caderno.ler(esc.banco, esc.bruno, p["id"])["versao"]
    muda = {**CONTA_REFEITA, "data_fatal": "2038-03-20"}
    caderno.atualizar(esc.banco, esc.bruno, p["id"], v, muda)
    voltar.itens(esc.banco, esc.bruno, [p["id"]])
    campos = caderno.ler(esc.banco, esc.bruno, p["id"])["campos"]
    assert campos["data_fatal"] == "2038-03-10" and campos["situacao"] == "cadastrado"


def test_so_desfaz_quem_poderia_mudar(esc):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(Exception, match="Não encontrei"):
        voltar.itens(esc.banco, esc.carla, [caso["id"]])


# ---------------------------------------------------------------- pessoas, ritmo e massa


def test_pessoas_do_plano(esc):
    with db.leitura(esc.banco) as con:
        ha = sum(p["papel"] != "agente" for p in pessoas.listar(con))
    limites.definir(esc.banco, "teste", pessoas=ha)
    with pytest.raises(Invalido) as erro:
        pessoas.criar_pessoa(esc.banco, "Mais Um", "advogado")
    assert erro.value.regra == "R-247"


def test_freio_por_minuto_e_por_dia():
    momento = [0.0]
    f = limites.Freio(lambda: momento[0])
    p = limites.PLANOS["teste"]._replace(por_minuto=3, por_dia=5)
    for _ in range(3):
        f.exigir("ana", p)
    f.exigir("bruno", p)  # o laço de um não para o outro
    with pytest.raises(Devagar) as um:
        f.exigir("ana", p)
    with pytest.raises(Devagar) as outro:
        f.exigir("ana", p)
    assert um.value.primeira and not outro.value.primeira
    momento[0] = 20
    f.exigir("ana", p)
    momento[0] = 200
    with pytest.raises(Devagar) as erro:
        f.exigir("bruno", p)
    assert "telas continuam" in erro.value.proximo_passo


def test_a_ia_que_muda_tudo_para_e_pergunta(esc, monkeypatch):
    monkeypatch.setattr(limites, "SEGUIDAS", 3)
    notas = [tese(esc, titulo=f"T{i}")["id"] for i in range(4)]
    for x in notas[:3]:
        conexao.atualizar(esc.banco, esc.bruno, x, 1, corpo_md="mudou")
    with pytest.raises(Devagar) as erro:
        conexao.atualizar(esc.banco, esc.bruno, notas[3], 1, corpo_md="mudou")
    assert erro.value.regra == "R-249" and "arrumar" in erro.value.proximo_passo
    conexao.atualizar(esc.banco, esc.carla, notas[3], 1, corpo_md="de outra pessoa")


# ---------------------------------------------------------------- a porta (R-250)


@pytest.fixture
def web(esc):
    return TestClient(criar_app(Config(banco=esc.banco, _env_file=None)))


def test_corpo_enorme_nao_e_lido(esc, web):
    H = {"Authorization": f"Bearer {esc.tokens['bruno']}"}
    grande = b"x" * (guarita.CORPO + 1)
    assert web.post("/v1/notas", content=grande, headers=H).status_code == 413
    em_partes = (b"x" * 500_000 for _ in range(20))  # sem dizer o tamanho
    r = web.post("/v1/notas", content=em_partes, headers=H)
    assert r.status_code == 413 and "Nada foi gravado" in r.json()["mensagem"]


def test_api_e_ia_dividem_o_mesmo_ritmo(esc, web):
    limites.definir(esc.banco, "teste", por_minuto=2)
    H = {"Authorization": f"Bearer {esc.tokens['bruno']}"}
    assert [web.get("/v1/eu", headers=H).status_code for _ in range(3)] == [200, 200, 429]
    assert web.get("/v1/eu", headers=H).json()["regra"] == "R-248"
    outro = {"Authorization": f"Bearer {esc.tokens['carla']}"}
    assert web.get("/v1/eu", headers=outro).status_code == 200


def test_chutar_codigo_tem_limite_por_endereco(web, monkeypatch):
    monkeypatch.setattr(guarita, "ACESSO_POR_MINUTO", 5)
    ditos = [
        web.post("/conectar", json={"codigo": f"A{i}", "programa": "x"}).status_code
        for i in range(7)
    ]
    assert ditos[4] != 429 and ditos[5:] == [429, 429]
    assert web.get("/saude").status_code == 200


def test_atras_do_tunel_cada_visitante_e_um(esc, monkeypatch):
    """R-301: com o cabeçalho combinado, o limite é de quem visita, e não do proxy."""
    monkeypatch.setattr(guarita, "ACESSO_POR_MINUTO", 2)
    cfg = Config(banco=esc.banco, ip_do_visitante="CF-Connecting-IP", _env_file=None)
    com, sem = TestClient(criar_app(cfg)), TestClient(criar_app(Config(banco=esc.banco)))

    def bater(site, de):
        H = {"CF-Connecting-IP": de}
        return site.post("/conectar", json={"codigo": "A", "programa": "x"}, headers=H).status_code

    assert [bater(com, "189.6.1.1") for _ in range(3)][-1] == 429
    assert bater(com, "189.6.1.2") != 429
    # sem a configuração, o cabeçalho não vale: qualquer um escreveria nele
    assert [bater(sem, f"189.6.1.{i}") for i in range(3)][-1] == 429
    # sem cabeçalho e vindo da rede interna, é o proxy com todos atrás: teto maior
    interno = TestClient(criar_app(Config(banco=esc.banco)), client=("172.18.0.2", 1))
    assert 429 not in [bater(interno, "") for _ in range(15)]


# ---------------------------------------------------------------- ensaio e faxina (R-251)


def test_faxina_tira_so_a_chave_vencida(esc):
    n = tese(esc)
    with db.transacao(esc.banco) as con:
        for h, vence in (("velho", "2020-01-01T00:00:00+00:00"), ("novo", "2099-01-01T00:00:00")):
            con.execute(
                "INSERT INTO link (hash, prefixo, modelo, pessoa_id, escopo, criado_em, "
                "expira_em) VALUES (?, ?, 'caixa', ?, 'total', '2020-01-01', ?)",
                (h, h, esc.ana.pessoa_id, vence),
            )
    assert limites.faxina(esc.banco) == 1
    with db.leitura(esc.banco) as con:
        assert [x["hash"] for x in con.execute("SELECT hash FROM link")] == ["novo"]
        assert con.execute("SELECT count(*) FROM evento WHERE nota_id = ?", (n["id"],)).fetchone()[
            0
        ]


def test_o_que_ninguem_gravou_avisa_e_sai_em_30_dias(esc):
    """Dado de cliente trazido por engano não fica no servidor para sempre (R-371)."""
    tabela = "Codigo;Nome\n7;Rita Alves\n;\n"
    esquecida = importacao.transcrever(esc.banco, esc.ana, "Astrea", tabela)["id"]
    gravada = importacao.transcrever(
        esc.banco, esc.ana, "Projuris", tabela.replace("Rita", "Caio")
    )["id"]
    importacao.gravar(esc.banco, esc.ana, gravada)

    def passaram(dias: int) -> list[str]:
        quando = convites.daqui_a(timedelta(days=-dias, minutes=5))  # a virada do segundo não conta
        with db.transacao(esc.banco) as con:
            con.execute("UPDATE importacao SET criada_em = ?", (quando,))
            con.execute(
                "UPDATE importacao SET gravada_em = ? WHERE gravada_em IS NOT NULL", (quando,)
            )
        limites.faxina(esc.banco)
        with db.leitura(esc.banco) as con:
            sql = "SELECT DISTINCT importacao_id FROM importacao_linha"
            assert not [x for x in con.execute(sql) if dias > 30]
            return importacao.a_sumir(con)

    assert passaram(20) == []
    (dito,) = passaram(28)
    assert "Astrea" in dito and "em 2 dias" in dito
    assert passaram(31) == []
    assert [x["id"] for x in importacao.listar(esc.banco, esc.ana)] == [gravada] != [esquecida]
    # a gravada ainda se vê e se desfaz: só as linhas do arquivo saíram
    assert importacao.ver(esc.banco, esc.ana, gravada)["situacao"] == "gravada"
    assert importacao.desfazer(esc.banco, esc.ana, gravada)["voltaram"] == 1


def test_ensaio_nao_deixa_arquivo_nem_mexe_no_banco(esc):
    antes = json.dumps(sorted(x.name for x in esc.banco.parent.iterdir()))
    with db.copia_descartavel(esc.banco) as con:
        soltar_historico(con)
        con.execute("DELETE FROM evento")
        assert json.dumps(sorted(x.name for x in esc.banco.parent.iterdir())) == antes
    with db.leitura(esc.banco) as con:
        assert con.execute("SELECT count(*) FROM pessoa").fetchone()[0] == 7


def test_copia_diaria_faz_a_faxina(esc, tmp_path, monkeypatch):
    from datetime import datetime

    feitas = []
    monkeypatch.setattr(limites, "faxina", feitas.append)
    copia.Robo(esc.banco, tmp_path / "c", "02:00", lambda _: None).passo(datetime(2026, 1, 1, 3))
    assert feitas == [esc.banco]


# ---------------------------------------------------------------- pela IA


async def test_a_ia_recebe_o_limite_em_portugues_e_a_conta_nao_vira_trabalho(esc):
    n = tese(esc, "um")["id"]
    limites.definir(esc.banco, "teste", por_minuto=4)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:
            await ia.call_tool("atualizar", {"id": n, "versao": 1, "corpo_md": "errei"})
            dito = texto(await ia.call_tool("decidir", {"id": n, "decisao": "desfazer"}))
            assert "voltou a como estava" in dito
            with pytest.raises(ToolError, match="só se desfaz ou se tira"):
                await ia.call_tool("decidir", {"id": n, "decisao": "gravar"})
            await ia.call_tool("ler", {"id": n})
            for _ in range(3):
                with pytest.raises(ToolError, match="Espere um minuto"):
                    await ia.call_tool("ler", {"id": n})
    assert caderno.ler(esc.banco, esc.bruno, n)["corpo_md"] == "um"
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT vezes FROM uso_mcp WHERE resultado = 'devagar'").fetchall()
    assert [y["vezes"] for y in x] == [1]
