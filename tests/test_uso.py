"""As ferramentas que se juntaram (R-238, R-239, R-241) e a contagem de erros da IA (R-240)."""

import sqlite3

import pytest
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import caderno, cli, conexao, db, markdown, trabalho, uso
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import hoje

DIA = "2027-03-10"


def campos(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


def reuniao(esc: Escritorio, quem, dono, **mais):
    dados = {"o_que": "Reunião", "quando": f"{DIA}T10:00", "dono": dono.pessoa_id, **mais}
    return conexao.registrar(esc.banco, quem, "compromisso", campos=dados)["id"]


# ---------------------------------------------------------------- atualizar (R-238, R-96)


def test_atualizar_remarca_e_anota_numa_vez(esc: Escritorio):
    c = reuniao(esc, esc.bruno, esc.bruno)
    muda = {"quando": f"{DIA}T15:00", "local": "Fórum"}
    r = conexao.atualizar(esc.banco, esc.bruno, c, 1, muda, acrescentar_ao_corpo="Levar RG.")
    assert {"quando", "local", "corpo_md"} <= set(r["mudou"])
    assert (campos(esc, c)["quando"], campos(esc, c)["local"]) == (f"{DIA}T15:00", "Fórum")
    assert caderno.ler(esc.banco, esc.ana, c)["versao"] == r["versao"]


def test_so_remarcar_dispensa_a_versao(esc: Escritorio):
    c = reuniao(esc, esc.bruno, esc.bruno)
    conexao.atualizar(esc.banco, esc.bruno, c, campos={"quando": f"{DIA}T15:00"})
    assert campos(esc, c)["quando"] == f"{DIA}T15:00"
    with pytest.raises(Invalido, match="versao"):
        conexao.atualizar(esc.banco, esc.bruno, c, campos={"quando": f"{DIA}T16:00", "local": "A"})


def test_quem_nao_manda_na_agenda_nao_remarca_pelo_atualizar(esc: Escritorio):
    _, caso, _ = esc.caso_completo(participantes=[esc.carla.pessoa_id])
    c = reuniao(esc, esc.bruno, esc.bruno, caso=caso["id"])
    for muda in ({"quando": f"{DIA}T18:00"}, {"dono": "Carla"}, {"local": "Sala 2"}):
        with pytest.raises(SemPermissao):
            conexao.atualizar(esc.banco, esc.carla, c, 1, muda)
    assert campos(esc, c)["quando"] == f"{DIA}T10:00" and "local" not in campos(esc, c)


def test_transferir_junto_com_o_caso_confere_o_caso_novo(esc: Escritorio):
    _, sigiloso, _ = esc.caso_completo(sigiloso=True)
    c = reuniao(esc, esc.bruno, esc.bruno)
    with pytest.raises(SemPermissao):
        conexao.atualizar(esc.banco, esc.bruno, c, 1, {"caso": sigiloso["id"], "dono": "Carla"})
    assert campos(esc, c)["dono"] == esc.bruno.pessoa_id and "caso" not in campos(esc, c)


def test_atualizar_liga_e_muda_ou_nao_faz_nada(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    tese = caderno.registrar(esc.banco, esc.bruno, "nota", {"titulo": "Tese do FIES"})["id"]
    r = conexao.atualizar(
        esc.banco, esc.bruno, tese, ligar_a="Revisional FIES", rotulo="fundamenta"
    )
    assert r["mensagem"] == "Vínculo criado."
    with pytest.raises(Invalido, match="pode ser"):  # parte do nome sugere, não grava
        conexao.atualizar(esc.banco, esc.bruno, tese, ligar_a="Revisional")
    with pytest.raises(Conflito):  # versão velha: nem muda, nem liga
        conexao.atualizar(esc.banco, esc.bruno, tese, 9, titulo="Outra", ligar_a=caso["id"])
    with pytest.raises(Invalido, match="versao"):
        conexao.atualizar(esc.banco, esc.bruno, tese, titulo="Outra")
    with pytest.raises(Invalido, match="nada para mudar"):
        conexao.atualizar(esc.banco, esc.bruno, tese, 1)
    with pytest.raises(Invalido):  # ligar a si mesma desfaz o título também
        conexao.atualizar(esc.banco, esc.bruno, tese, 1, titulo="Outra", ligar_a=tese)
    assert caderno.ler(esc.banco, esc.bruno, tese)["titulo"] == "Tese do FIES"


# ---------------------------------------------------------------- caso, como se fala (R-242)


def test_acha_o_caso_como_a_pessoa_fala(esc: Escritorio):
    def achar(quem, como):
        with db.leitura(esc.banco) as con:
            tipos = ("caso", "cliente", "processo")
            return caderno.achar(con, quem, como, tipos, parecido=True)["id"]

    _, caso, _ = esc.caso_completo()
    for como in ("o caso do FIES do João da Silva", "João - FIES", "revisional do João"):
        assert achar(esc.bruno, como) == caso["id"]
    with pytest.raises(NaoEncontrado) as erro:  # uma palavra não bate: mostra de quem é o parecido
        achar(esc.bruno, "FIES da Maria")
    assert f"Revisional FIES, de João da Silva (caso {caso['id']})" in erro.value.proximo_passo
    with pytest.raises(NaoEncontrado) as erro:  # só palavras vazias
        achar(esc.bruno, "o caso do cliente")
    assert "`buscar`" in erro.value.proximo_passo
    with pytest.raises(NaoEncontrado):  # quem não vê o caso não fica sabendo dele
        achar(esc.caio, "FIES do João")
    esc.caso_completo(titulo="Execução FIES")
    with pytest.raises(Invalido, match="pode ser"):
        achar(esc.bruno, "caso do FIES do João")


def test_nome_no_lugar_do_id_traz_as_candidatas(esc: Escritorio):
    c = reuniao(esc, esc.bruno, esc.bruno, o_que="Reunião com a Construtora Sol")
    with pytest.raises(NaoEncontrado) as erro:
        conexao.atualizar(esc.banco, esc.bruno, "a reunião da Construtora", 1, {"local": "A"})
    assert c in erro.value.proximo_passo and "local" not in campos(esc, c)  # sugere, não escolhe
    with pytest.raises(NaoEncontrado) as erro:  # nome com cara de id
        caderno.ler(esc.banco, esc.bruno, "reuniao_construtora_sol")
    assert c in erro.value.proximo_passo
    segredo = {"titulo": "Construtora Lua: acordo"}
    n = conexao.registrar(esc.banco, esc.ana, "nota", campos=segredo, visibilidade="privado")["id"]
    for dito in (
        "acordo da Lua",
        "not_naoexiste",
        "perito_contabil",
    ):  # privada de outro não aparece
        with pytest.raises(NaoEncontrado) as erro:
            caderno.ler(esc.banco, esc.bruno, dito)
        assert erro.value.proximo_passo == "Use `buscar` para achar o id certo."
    assert n in str(caderno.buscar(esc.banco, esc.ana, "acordo Lua"))


def test_busca_sem_resultado_mostra_o_mais_proximo(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    dados = {"o_que": "Conseguir a matrícula do imóvel", "para": esc.eva.pessoa_id}
    p = conexao.registrar(esc.banco, esc.bruno, "pedido", campos=dados)["id"]
    # o nome de quem faz também acha, sem estar escrito no pedido (R-409)
    r = caderno.buscar(esc.banco, esc.bruno, "matrícula do imóvel da Eva")
    assert [x["id"] for x in r["itens"]] == [p]
    for texto_, tipo in (("matrícula do imóvel rural", None), ("matrícula imóvel", "tarefa")):
        r = caderno.buscar(esc.banco, esc.bruno, texto_, tipo)
        assert not r["itens"] and r["parecidas"][0]["id"] == p
        t = markdown.busca(r)
        assert "Nada com todas essas palavras" in t and p in t
    assert "parecidas" not in caderno.buscar(esc.banco, esc.bruno, "matrícula")
    assert "parecidas" not in caderno.buscar(esc.banco, esc.caio, "imóvel xyz", pagina=2)
    # o caso, pelo nome
    r = caderno.buscar(esc.banco, esc.bruno, tipo="processo", caso="caso do FIES do João")
    assert [i["id"] for i in r["itens"]] == [processo["id"]]
    assert caderno.buscar(esc.banco, esc.bruno, tipo="processo", caso=caso["id"])["itens"]


# ---------------------------------------------------------------- encerrar (R-239)


def test_encerrar_sabe_se_e_prazo_ou_pedido(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    dados = {
        "descricao": "Réplica",
        "processo": processo["id"],
        "responsavel": esc.bruno.pessoa_id,
        "data_fatal": DIA,
    }
    prazo = caderno.registrar(esc.banco, esc.bruno, "prazo", dados)["id"]
    dados = {"o_que": "Revisar", "para": esc.carla.pessoa_id}
    pedido = conexao.registrar(esc.banco, esc.bruno, "pedido", campos=dados)["id"]

    with pytest.raises(Invalido) as erro:
        trabalho.encerrar(esc.banco, esc.carla, pedido, "dispensado", "Não dá.")
    assert "recusado" in erro.value.proximo_passo
    with pytest.raises(Invalido) as erro:
        trabalho.encerrar(esc.banco, esc.bruno, prazo, "cancelado", "Acordo.")
    assert "dispensado" in erro.value.proximo_passo
    with pytest.raises(Invalido, match="motivo"):
        trabalho.encerrar(esc.banco, esc.carla, pedido, "recusado")
    with pytest.raises(Invalido, match="justificativa"):
        trabalho.encerrar(esc.banco, esc.bruno, prazo, "dispensado")

    trabalho.encerrar(esc.banco, esc.carla, pedido, "recusado", "Estou em audiência.")
    trabalho.encerrar(esc.banco, esc.bruno, prazo, "dispensado", "Acordo.")
    assert campos(esc, pedido)["situacao"] == "recusado"
    assert campos(esc, prazo)["situacao"] == "dispensado"


# ---------------------------------------------------------------- pela IA (R-240, R-241)


async def test_as_que_se_juntaram_pela_ia(esc: Escritorio):
    esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            t = texto(
                await ana.call_tool(
                    "painel",
                    {
                        "relatorio": {
                            "tipo": "historico",
                            "caso": "caso do FIES do João",
                            "limite": 1,
                        }
                    },
                )
            )
            assert "Linha do tempo: Revisional FIES" in t and "Há mais" in t
            t = texto(
                await ana.call_tool("painel", {"relatorio": {"tipo": "historico", "quem": "Bruno"}})
            )
            assert "Linha do tempo: o escritório" in t and "Há mais" not in t
            t = texto(await ana.call_tool("diario", {"processos": True}))
            assert "Processos que o diário mostrou" in t
            busca = {
                "nome": "Construtora Sol",
                "padrao": r"\bconstrutora sol\b",
                "exemplo": "Réu: Construtora Sol Ltda",
            }
            await ana.call_tool("diario", {"vigiar": busca})
            assert "Construtora Sol" in texto(await ana.call_tool("diario"))
            await ana.call_tool("diario", {"parar": "Construtora Sol"})
            assert "Construtora Sol" not in texto(await ana.call_tool("diario"))
            for nome, dados in (
                ("diario", {"processos": True, "parar": "x"}),
                ("diario", {"ler": "agora", "vigiar": busca}),
            ):
                with pytest.raises(ToolError, match="não vão juntos: nada foi feito"):
                    await ana.call_tool(nome, dados)


async def test_conta_onde_a_ia_erra_sem_guardar_o_pedido(esc: Escritorio, capsys):
    esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            await bruno.call_tool("onde_estamos")
            await bruno.call_tool("onde_estamos")
            for nome, dados in (
                ("ler", {"numero": "segredo do João"}),  # parâmetro errado
                ("vincular", {"origem": "segredo do João"}),  # não existe
                ("ler", {"id": "not_naoexiste"}),
                ("registrar", {"tipo": "tarefa", "campos": {"segredo do João": 1}}),
            ):
                with pytest.raises(ToolError):
                    await bruno.call_tool(nome, dados)
    with db.leitura(esc.banco) as con:
        linhas = [tuple(x) for x in con.execute("SELECT * FROM uso_mcp")]
    assert {(x[2], x[3], x[4]) for x in linhas} == {
        ("onde_estamos", "certa", 2),
        ("ler", "parametro", 1),
        ("(outra)", "desconhecida", 1),
        ("ler", "nao_encontrado", 1),
        ("registrar", "invalido", 1),
    }
    assert "segredo" not in str(linhas) and "Bruno" not in str(linhas)
    d = uso.resumo(esc.banco)
    assert (d["geral"]["chamadas"], d["geral"]["erros"], d["geral"]["taxa"]) == (6, 3, 50.0)
    assert cli.main(["--banco", str(esc.banco), "uso"]) == 0
    saida = capsys.readouterr().out
    assert "50,0% com erro da IA" in saida and "ferramenta que não existe: 1" in saida
    # e o que serve ou não serve: só quantidade (R-422)
    assert "caso 1" in saida and "risco" in d["serve"]["sem_uso"]
    assert (d["serve"]["planilhas"], d["serve"]["levados"], d["serve"]["voltaram"]) == (0, 0, 0)


def test_nome_da_pessoa_sai_do_nome_da_conexao(esc: Escritorio):
    from dataclasses import replace

    for nome in ("Claude da Ana", "Claude - Bruno Costa", "Claude"):
        uso.contar(esc.banco, replace(esc.ana, agente=nome), "ler", uso.CERTA)
    d = uso.resumo(esc.banco)
    assert [p["nome"] for p in d["programas"]] == ["Claude"] and d["geral"]["chamadas"] == 3
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE uso_mcp SET dia = '2020-01-01'")
    assert uso.como_texto(uso.resumo(esc.banco)).startswith("Nenhuma IA usou")
    assert uso.resumo(esc.banco, 1)["desde"] == hoje().isoformat()


async def test_contagem_que_falha_nao_derruba_a_chamada(esc: Escritorio, monkeypatch, caplog):
    def quebra(*_):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(uso, "contar", quebra)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            assert "Bruno" in texto(await bruno.call_tool("onde_estamos"))
    assert "não entrou na contagem" in caplog.text
