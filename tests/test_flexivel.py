"""Nome no lugar do id e campo que a casa inventou (R-257, R-258)."""

import csv
import io
import json
import sqlite3
import zipfile
from importlib import resources

import pytest
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from pauta import (
    agenda,
    arrumacao,
    caderno,
    catalogo,
    conexao,
    contagem,
    contexto,
    db,
    levar,
    markdown,
    wiki,
)
from pauta.erros import Conflito, Invalido, NaoEncontrado


def reuniao(esc: Escritorio, o_que: str, dono: str = "Bruno", dia: str = "2026-03-12") -> str:
    campos = {"o_que": o_que, "quando": f"{dia}T10:00", "dono": dono}
    return caderno.registrar(esc.banco, esc.ana, "compromisso", campos)["id"]


def qual(esc: Escritorio, dito: str, *tipos: str, quem=None) -> tuple[str, str]:
    return caderno.qual_nota(esc.banco, quem or esc.bruno, dito, tipos)


# ---------------------------------------------------------------- nome no lugar do id


@pytest.mark.parametrize(
    "dito",
    [
        "ligação com o perito contábil",
        "ligacao_perito_contabil",
        "Ligação com o perito - Bruno",
        "ligações perito",
    ],
)
def test_nome_que_so_serve_a_uma_nota(esc: Escritorio, dito: str):
    certo = reuniao(esc, "Ligação com o perito contábil")
    reuniao(esc, "Reunião com a Construtora")
    ident, entendi = qual(esc, dito)
    assert ident == certo and "Ligação com o perito contábil" in entendi


def test_id_e_codigo_nao_passam_por_nome(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    assert qual(esc, caso["id"]) == (caso["id"], "")
    assert qual(esc, "CASO-1") == (caso["id"], "")


def test_na_duvida_ou_so_com_o_nome_da_pessoa_nao_escolhe(esc: Escritorio):
    reuniao(esc, "Reunião com a Construtora")
    reuniao(esc, "Reunião com a Construtora", dia="2026-04-02")
    with pytest.raises(NaoEncontrado) as erro:
        qual(esc, "reunião construtora", "compromisso")
    assert erro.value.como_texto().count("Reunião com a Construtora") == 2
    for vago in ("Bruno", "compromisso", "de", "reunião no fórum"):
        with pytest.raises(NaoEncontrado):
            qual(esc, vago)


def test_nome_nao_abre_o_que_a_pessoa_nao_ve(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    campos = {"o_que": "Laudo do contador", "quem": "Bruno", "caso": caso["id"]}
    caderno.registrar(esc.banco, esc.bruno, "tarefa", campos)
    assert qual(esc, "laudo do contador")[0]
    with pytest.raises(NaoEncontrado) as erro:
        qual(esc, "laudo do contador", quem=esc.carla)
    assert "Laudo" not in erro.value.como_texto()


async def test_pelo_mcp_remarca_pelo_nome_e_conta_qual_foi(esc: Escritorio):
    ident = reuniao(esc, "Ligação com o perito contábil")
    tarefa = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Montar os cálculos", "quem": "Bruno"}
    )["id"]
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            dados = {"id": "ligacao_perito_contabil", "quando": "2026-03-13T11:00"}
            r = (await c.call_tool("mover_compromisso", dados)).structured_content
            assert r["id"] == ident and "perito contábil" in r["entendi"]
            assert "Montar os cálculos" in texto(await c.call_tool("ler", {"id": "cálculos"}))
            # encerrar não adivinha: mostra qual é e espera o id
            with pytest.raises(ToolError, match=tarefa):
                await c.call_tool("encerrar", {"id": "montar cálculos", "situacao": "dispensado"})
    assert caderno.ler(esc.banco, esc.bruno, tarefa)["campos"]["situacao"] == "a_fazer"


# ---------------------------------------------------------------- campos da casa


def cliente(esc: Escritorio, **campos) -> dict:
    return caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Paula Ramos", **campos})


def test_campo_que_o_pauta_nao_conhece_fica_guardado_e_e_dito(esc: Escritorio):
    r = cliente(esc, indicado_por="Dr. Otávio", plano_de_saude="Unimed", filhos=["Lia", "Ravi"])
    assert "indicado_por, plano_de_saude, filhos" in r["alertas"][0]
    nota = caderno.ler(esc.banco, esc.bruno, r["id"])
    assert nota["campos"]["outros"]["filhos"] == "Lia, Ravi"
    assert "**indicado_por** (da casa): Dr. Otávio" in markdown.nota(nota)
    # a busca e o filtro acham
    achados = [
        caderno.buscar(esc.banco, esc.bruno, texto="Unimed"),
        caderno.buscar(esc.banco, esc.bruno, filtros={"plano_de_saude": "Unimed"}),
    ]
    assert [x["itens"][0]["id"] for x in achados] == [r["id"]] * 2
    # mudar um não apaga os outros; nulo tira
    mudar = {"plano_de_saude": "Hapvida", "indicado_por": None}
    caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, mudar)
    outros = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["outros"]
    assert outros == {"plano_de_saude": "Hapvida", "filhos": "Lia, Ravi"}
    caderno.desfazer(esc.banco, esc.bruno, r["id"])
    outros = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["outros"]
    assert outros["indicado_por"] == "Dr. Otávio"


def test_engano_de_digitacao_e_campo_que_falta_continuam_recusados(esc: Escritorio):
    with pytest.raises(Invalido, match=r"telefonee \(é telefone\?\)"):
        cliente(esc, telefonee="84")
    with pytest.raises(Invalido, match="descricao.*falta o campo obrigatório 'o_que'"):
        caderno.registrar(esc.banco, esc.bruno, "tarefa", {"descricao": "Ligar"})


def test_prazo_continua_rigido(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    campos = {
        "descricao": "Réplica",
        "processo": processo["id"],
        "responsavel": "Bruno",
        "data_fatal": "2026-03-20",
    }
    for errado in ({"observacao": "x"}, {"data_fatal": "2026-03-20T10:00"}):
        with pytest.raises(Invalido):
            caderno.registrar(esc.banco, esc.bruno, "prazo", {**campos, **errado})
    assert all("outros" not in catalogo.tipo(t).schema["properties"] for t in catalogo.RIGIDOS)


def test_data_com_hora_e_opcao_escrita_de_outro_jeito(esc: Escritorio):
    campos = {"o_que": "Ligar", "quem": "Bruno", "ate_quando": "2026-03-12T18:00:00"}
    r = caderno.registrar(esc.banco, esc.bruno, "tarefa", {**campos, "situacao": "A fazer"})
    lida = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]
    assert lida["ate_quando"] == "2026-03-12" and lida["situacao"] == "a_fazer"
    assert "guarda só o dia" in r["alertas"][0]


def test_ha_limite_para_os_campos_da_casa(esc: Escritorio):
    with pytest.raises(Invalido, match="até 30"):
        cliente(esc, **{f"x{i}": i for i in range(31)})
    with pytest.raises(Invalido, match="2000"):
        cliente(esc, historia="a" * 2_001)


def test_campo_da_casa_nao_vai_ao_cliente_e_sai_na_planilha(esc: Escritorio, tmp_path):
    _, caso, _ = esc.caso_completo(estrategia_interna="acordo até 40 mil")
    para = contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente")
    assert "40 mil" not in markdown.contexto(para)
    destino = tmp_path / "d.zip"
    levar.pacote(esc.banco, destino, esc.ana, "Lima")
    with zipfile.ZipFile(destino) as z:
        linhas = csv.DictReader(
            io.StringIO(z.read("planilhas/caso.csv").decode("utf-8-sig")), delimiter=";"
        )
        assert next(linhas)["estrategia_interna"] == "acordo até 40 mil"


def test_juntar_repetidos_nao_perde_campo_da_casa(esc: Escritorio):
    fica = cliente(esc, indicado_por="Otávio", convenio="A")["id"]
    sai = cliente(esc, convenio="B", grupo="Família Ramos")["id"]
    r = arrumacao.propor(esc.banco, esc.ana, juntar=[[fica, sai]])
    arrumacao.fazer(esc.banco, esc.ana, r["id"])
    nota = caderno.ler(esc.banco, esc.ana, fica)
    assert nota["campos"]["outros"] == {
        "indicado_por": "Otávio",
        "convenio": "A",
        "grupo": "Família Ramos",
    }
    assert "convenio: B" in nota["corpo_md"]


# ---------------------------------------------------------------- menos tipos, e pelo nome comum


def test_data_e_ligacao_nao_somem_em_outros(esc: Escritorio):
    campos = {"o_que": "Ligar", "quem": "Bruno", "limite": "2026-03-12"}
    with pytest.raises(Invalido, match="data vai em ate_quando"):
        caderno.registrar(esc.banco, esc.bruno, "tarefa", campos)
    with pytest.raises(Invalido, match="ligar_a"):
        cliente(esc, caso="Reclamatória")
    # com a data no lugar certo, outra data é anotação da casa
    caderno.registrar(esc.banco, esc.bruno, "tarefa", {**campos, "ate_quando": "2026-03-10"})


def test_o_nome_que_a_pessoa_usa_acha_o_tipo(esc: Escritorio):
    r = conexao.registrar(esc.banco, esc.bruno, "Testemunha", campos={"nome": "Rui Sá"})
    assert r["tipo"] == "contato"
    assert caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["papel"] == "testemunha"
    conexao.registrar(esc.banco, esc.bruno, "perito", campos={"nome": "Lia Reis"})
    achados = caderno.buscar(esc.banco, esc.bruno, tipo="testemunha")["itens"]
    assert [x["titulo"] for x in achados] == ["Rui Sá"]
    assert wiki.ler(esc.banco, esc.bruno, "férias")["tipo"] == "ausencia"
    assert [catalogo.qual(x)[0] for x in ("publicações", "Tarefas")] == ["publicacao", "tarefa"]
    with pytest.raises(Invalido, match="link"):
        conexao.registrar(esc.banco, esc.bruno, "petição", campos={"caso": "X"})


def test_todo_tipo_aparece_uma_vez_na_lista():
    nomes = [n for grupo in catalogo.GRUPOS.values() for n in grupo]
    assert sorted(nomes) == sorted(catalogo.tipos())
    assert all(t in catalogo.tipos() for t, _ in catalogo.APELIDOS.values())


def test_perito_serve_a_todos_e_a_parte_contraria_so_a_quem_ve_o_caso(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0")
    perito = {"nome": "Lia Reis", "papel": "perito"}
    contrario = {"nome": "Rui Sá", "papel": "parte_contraria"}
    a = caderno.registrar(esc.banco, esc.ana, "contato", perito)["id"]
    b = caderno.registrar(esc.banco, esc.ana, "contato", contrario)["id"]
    assert caderno.ler(esc.banco, esc.bruno, a)
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.bruno, b)
    caderno.vincular(esc.banco, esc.ana, b, caso["id"], "parte contrária")
    assert caderno.ler(esc.banco, esc.bruno, b)


def test_parte_e_parceiro_antigos_viram_contato(tmp_path):
    con = sqlite3.connect(tmp_path / "v.db")
    con.execute("CREATE TABLE nota (tipo TEXT, campos_json TEXT)")
    antigos = [
        ("parte", {"nome": "Rui", "qualificacao": "réu"}),
        ("parceiro", {"nome": "Lia", "especialidade": "perito", "contato": "lia@x.br"}),
        ("parceiro", {"nome": "Gil", "contato": "84 9999", "cidade": "Natal"}),
    ]
    con.executemany("INSERT INTO nota VALUES (?, ?)", [(t, json.dumps(c)) for t, c in antigos])
    con.executescript((resources.files("pauta") / "migracoes/0023_contato.sql").read_text())
    novos = [json.loads(x) for (x,) in con.execute("SELECT campos_json FROM nota")]
    for c in novos:
        catalogo.tipo("contato").validar(c)
    assert [c["papel"] for c in novos] == ["parte_contraria", "perito", "outro"]
    assert novos[1]["email"] == "lia@x.br" and novos[2]["telefone"] == "84 9999"


# ---------------------------------------------------------------- o que as IAs mandaram de verdade


def test_em_branco_nao_e_informado_e_eu_sou_eu(esc: Escritorio):
    c = {"nome": "Paula Ramos", "telefone": "84 98888", "cpf_cnpj": "", "pasta": "", "email": ""}
    r = conexao.registrar(esc.banco, esc.bruno, "cliente", campos=c)
    assert set(caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]) == {"nome", "telefone"}
    t = caderno.registrar(esc.banco, esc.bruno, "tarefa", {"o_que": "Ligar", "quem": "eu"})
    assert caderno.ler(esc.banco, esc.bruno, t["id"])["campos"]["quem"] == esc.bruno.pessoa_id
    ident = reuniao(esc, "Perícia")
    r = agenda.mover(esc.banco, esc.bruno, ident, "2026-03-13T11:00", "eu")
    assert r["id"] == ident


def test_mudar_o_telefone_do_cliente_nao_cria_contato(esc: Escritorio):
    ident = cliente(esc)["id"]
    novo = {"nome": "paula ramos", "telefone": "84 97777"}
    with pytest.raises(Conflito, match="já é cliente") as erro:
        conexao.registrar(esc.banco, esc.bruno, "contato", campos=novo)
    assert f"`atualizar` {ident}" in erro.value.como_texto()
    novo["papel"] = "testemunha"
    assert conexao.registrar(esc.banco, esc.bruno, "contato", campos=novo)["tipo"] == "contato"


def test_conta_do_prazo_aceita_o_dia_no_lugar_da_publicacao(esc: Escritorio):
    certo = contagem.simular(esc.banco, esc.bruno, 15, "2027-03-04")
    assert contagem.simular(esc.banco, esc.bruno, 15, de="2027-03-04") == certo
    assert contagem.simular(esc.banco, esc.bruno, 15, "2027-03-04T10:56:00") == certo
