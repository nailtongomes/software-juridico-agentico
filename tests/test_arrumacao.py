"""Arrumação do cadastro: repetidos, correção em lote e desfazer (R-155, R-156)."""

import json
import re
import urllib.error
import urllib.request
from datetime import timedelta

import pytest
from conftest import Escritorio
from fastmcp import Client
from test_mcp import servir, texto

from prumo import arrumacao, caderno, conexao, db, painel, views
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import hoje

NUMERO = "0801234-56.2025.8.20.0001"  # o do caso_completo


def campos(esc: Escritorio, i: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, i)["campos"]


# ---------------------------------------------------------------- repetidos


def cliente(esc: Escritorio, nome: str, **c) -> str:
    return caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": nome, **c})["id"]


def caso_de(esc: Escritorio, cli: str, titulo="Cobrança", **c) -> str:
    base = {"titulo": titulo, "cliente": cli, "responsavel": "Bruno", "controlador": "Dora"}
    return caderno.registrar(esc.banco, esc.bruno, "caso", {**base, **c})["id"]


def test_acha_repetidos_e_respeita_prova_em_contrario(esc: Escritorio):
    a = cliente(esc, "Construtora Sol Ltda.", cpf_cnpj="11.222.333/0001-81")
    caso_de(esc, a)
    b = cliente(esc, "CONSTRUTORA SOL LTDA - ME")
    cliente(esc, "José Silva", cpf_cnpj="529.982.247-25")
    cliente(esc, "Jose Silva", cpf_cnpj="111.444.777-35")  # homônimo: CPF diferente
    c = cliente(esc, "J. Silva", cpf_cnpj="52998224725")  # mesmo CPF, outro nome
    d = arrumacao.ver(esc.banco, esc.eva)
    assert [g["motivo"] for g in d["repetidos"]] == ["mesmo CPF ou CNPJ", "mesmo nome"]
    assert d["repetidos"][0]["pares"][0][1] == c
    assert d["repetidos"][1]["pares"] == [[a, b]]  # fica o que já tem caso
    ditas = [x["dito"] for x in d["faltas"]]
    assert "1 cliente sem CPF ou CNPJ" in ditas and "1 caso sem área" in ditas
    assert any("1 cadastro repetido" in x for x in painel.ver(esc.banco, esc.ana)["alertas"])
    arrumacao.marcar_diferentes(esc.banco, esc.eva, [[b, a]])
    assert arrumacao.ver(esc.banco, esc.ana)["total_repetidos"] == 1
    assert arrumacao.ver(esc.banco, esc.caio)["repetidos"] == []


def test_avisa_na_hora_de_cadastrar(esc: Escritorio):
    cliente(esc, "Maria Alves", cpf_cnpj="529.982.247-25")
    novo = {"nome": "Maria A.", "cpf_cnpj": "52998224725"}
    r = conexao.registrar(esc.banco, esc.eva, "cliente", campos=novo)
    assert "Já existe Maria Alves" in r["alertas"][0]
    assert "alertas" not in conexao.registrar(esc.banco, esc.eva, "cliente", campos={"nome": "Zé"})


def test_juntar_leva_tudo_e_desfazer_devolve(esc: Escritorio):
    b = esc.banco
    a = cliente(esc, "João da Silva", telefone="84 1111")
    outro = cliente(esc, "Joao da Silva", telefone="84 2222", email="joao@x.br")
    aberto = caso_de(esc, outro)
    # um caso sigiloso do mesmo cliente, que a secretaria não vê
    secreto = caso_de(esc, outro, "Divórcio", sigiloso=True)
    link = views.gerar(b, esc.eva, "envio_documentos", {"cliente": outro})["caminho"]
    antes = {i: campos(esc, i) for i in (a, outro, aberto, secreto)}

    d = arrumacao.propor(b, esc.eva, juntar=[[a, outro]])
    assert campos(esc, aberto)["cliente"] == outro  # ensaio não muda nada
    (j,) = d["juntar"]
    assert j["completa"] == ["email"] and j["ligacoes"] == 1  # o sigiloso não é contado
    assert "Divórcio" not in json.dumps(d, ensure_ascii=False)
    r = arrumacao.fazer(b, esc.eva, d["id"])
    assert "1 repetido a menos" in r["mensagem"]
    assert campos(esc, aberto)["cliente"] == a and campos(esc, secreto)["cliente"] == a
    fica = caderno.ler(b, esc.ana, a)
    assert fica["campos"]["telefone"] == "84 1111" and fica["campos"]["email"] == "joao@x.br"
    assert "84 2222" in fica["corpo_md"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(b, esc.ana, outro)
    _, p = views.abrir(b, link.rsplit("/", 1)[1], "envio_documentos")
    assert p["cliente"] == a  # o link que o cliente já tem continua valendo
    with pytest.raises(Conflito):
        arrumacao.fazer(b, esc.eva, d["id"])

    with pytest.raises(NaoEncontrado):
        arrumacao.desfazer(b, esc.carla, d["id"])
    caderno.atualizar(b, esc.bruno, a, fica["versao"], {"email": "novo@x.br"})
    r = arrumacao.desfazer(b, esc.ana, d["id"])
    assert "menos o que alguém já mudou" in r["mensagem"]
    assert campos(esc, a)["email"] == "novo@x.br"
    assert {i: campos(esc, i) for i in (outro, aberto, secreto)} == {
        i: antes[i] for i in (outro, aberto, secreto)
    }
    assert "84 2222" not in caderno.ler(b, esc.ana, a)["corpo_md"]
    _, p = views.abrir(b, link.rsplit("/", 1)[1], "envio_documentos")
    assert p["cliente"] == outro


def test_tres_iguais_numa_vez_so(esc: Escritorio):
    ids = [cliente(esc, "Rita Melo", telefone=str(n)) for n in range(3)]
    casos = [caso_de(esc, i, f"Caso {i}") for i in ids]
    d = arrumacao.propor(
        esc.banco, esc.ana, juntar=arrumacao.ver(esc.banco, esc.ana)["repetidos"][0]["pares"]
    )
    arrumacao.fazer(esc.banco, esc.ana, d["id"])
    assert len({campos(esc, c)["cliente"] for c in casos}) == 1
    arrumacao.desfazer(esc.banco, esc.ana, d["id"])
    assert [campos(esc, c)["cliente"] for c in casos] == ids
    assert [campos(esc, i)["telefone"] for i in ids] == ["0", "1", "2"]


def test_mesmo_processo_em_dois_casos(esc: Escritorio):
    b = esc.banco
    cli = cliente(esc, "Ana Reis")
    um = caso_de(esc, cli, "Ação de cobrança", participantes=["Caio"])
    dois = caso_de(esc, cli, "Cobrança 2025", responsavel="Carla")
    proc = [
        caderno.registrar(b, esc.bruno, "processo", {"numero": n, "caso": c})["id"]
        for n, c in ((NUMERO, um), (NUMERO.replace("-", "").replace(".", ""), dois))
    ]
    fatal = (hoje() + timedelta(days=20)).isoformat()
    prazo = caderno.registrar(
        b,
        esc.dora,
        "prazo",
        {
            "descricao": "Réplica",
            "processo": proc[1],
            "data_fatal": fatal,
            "data_interna": fatal,
            "responsavel": "Carla",
        },
    )["id"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(b, esc.caio, prazo)
    with pytest.raises(Invalido):
        arrumacao.fazer(b, esc.ana, arrumacao.propor(b, esc.ana, juntar=[proc])["id"])
    (g,) = arrumacao.ver(b, esc.bruno)["repetidos"]
    d = arrumacao.propor(b, esc.bruno, juntar=g["pares"])
    assert [x["tipo"] for x in d["juntar"]] == ["caso", "processo"] and not d["fora"]
    arrumacao.fazer(b, esc.bruno, d["id"])
    fica = g["pares"][0][0]
    lido = caderno.ler(b, esc.ana, prazo)
    assert lido["caso_id"] == fica and lido["campos"]["processo"] == g["pares"][1][0]
    assert lido["campos"]["responsavel"] == esc.carla.pessoa_id  # quem cuida não muda
    gente = {*campos(esc, fica)["participantes"], campos(esc, fica)["responsavel"]}
    assert {esc.bruno.pessoa_id, esc.carla.pessoa_id, esc.caio.pessoa_id} <= gente
    assert caderno.ler(b, esc.caio, prazo)  # quem participava de um vê o caso inteiro
    arrumacao.desfazer(b, esc.bruno, d["id"])
    lido = caderno.ler(b, esc.ana, prazo)
    assert lido["caso_id"] == dois and lido["campos"]["processo"] == proc[1]


def test_o_que_nao_se_junta(esc: Escritorio):
    b = esc.banco
    x = cliente(esc, "A", cpf_cnpj="529.982.247-25")
    y = cliente(esc, "A", cpf_cnpj="111.444.777-35")
    p = caderno.registrar(b, esc.bruno, "cliente", {"nome": "A"}, visibilidade="privado")["id"]
    aberto, secreto = caso_de(esc, x), caso_de(esc, x, sigiloso=True)
    pares = [[x, y], [x, p], [x, aberto], [aberto, secreto], [x, x], [x, "cli_00000000"]]
    d = arrumacao.propor(b, esc.bruno, juntar=pares)
    assert len(d["fora"]) == 6 and not d["juntar"]
    assert "CPF" in d["fora"][1]["motivo"] or "CPF" in str(d["fora"])
    with pytest.raises(Invalido, match="Nada disto"):
        arrumacao.fazer(b, esc.bruno, d["id"])
    # dois clientes com o mesmo processo (litisconsortes): não sugere juntar
    outro = caso_de(esc, y)
    for c in (aberto, outro):
        caderno.registrar(b, esc.bruno, "processo", {"numero": NUMERO, "caso": c})
    g = next(g for g in arrumacao.ver(b, esc.ana)["repetidos"] if g["tipo"] == "processo")
    assert g["pares"] == [] and "clientes diferentes" in g["aviso"]


# ---------------------------------------------------------------- padronizar


def test_padronizar_areas_de_uma_vez(esc: Escritorio):
    b = esc.banco
    cli = cliente(esc, "X")
    eu, casos = esc.bruno.pessoa_id, []
    with db.transacao(b) as con:  # como a importação grava: o que não está na lista entra (R-520)
        for i, a in enumerate(["Trabalhista", "Just. Trab.", "TRT", "Cível"]):
            quem = {"cliente": cli, "responsavel": eu, "controlador": eu}
            c = caderno.registrar_em(con, esc.bruno, "caso", {"titulo": f"C{i}", "area": a, **quem})
            casos.append(c["id"])
    v = arrumacao.ver(b, esc.ana)["fora"][0]
    assert v["campo"] == "caso.area" and len(v["valores"]) == 2
    troca = {"caso.area": {"Just. Trab.": "Trabalhista", "TRT": "Trabalhista"}}
    d = arrumacao.propor(b, esc.ana, trocar=troca)
    assert len(d["mudar"]) == 2 and d["mudar"][0]["campos"][0]["campo"] == "área"
    # o cadastro mudou entre o ensaio e o ok: ensaia de novo em vez de gravar outra coisa
    caderno.atualizar(b, esc.bruno, casos[1], 1, {"area": "Previdenciário"})
    with pytest.raises(Conflito, match="mudou desde o ensaio"):
        arrumacao.fazer(b, esc.ana, d["id"])
    arrumacao.fazer(b, esc.ana, d["id"])
    assert [campos(esc, c)["area"] for c in casos] == ["Trabalhista"] * 3 + ["Cível"]
    arrumacao.desfazer(b, esc.ana, d["id"])
    assert campos(esc, casos[2])["area"] == "TRT"
    for ruim in ({"prazo.descricao": {"a": "b"}}, {"caso.nada": {"a": "b"}}, {"caso.area": 1}):
        with pytest.raises(Invalido):
            arrumacao.propor(b, esc.ana, trocar=ruim)


def test_correcao_em_lote_nao_mexe_em_trabalho_nem_em_quem_ve(esc: Escritorio):
    b = esc.banco
    cli, caso, _ = esc.caso_completo()
    tarefa = caderno.registrar(b, esc.bruno, "tarefa", {"o_que": "x", "caso": caso["id"]})["id"]
    d = arrumacao.propor(
        b,
        esc.bruno,
        mudar=[
            {"id": cli["id"], "campos": {"telefone": "84 9"}},
            {"id": tarefa, "campos": {"o_que": "y"}},
            {"id": caso["id"], "campos": {"sigiloso": True}},
            {"id": caso["id"], "campos": {"responsavel": "Carla"}},
        ],
    )
    assert "telefone" not in campos(esc, cli["id"]) and len(d["fora"]) == 3
    arrumacao.fazer(b, esc.bruno, d["id"])
    assert campos(esc, cli["id"])["telefone"] == "84 9"
    with pytest.raises(SemPermissao):
        arrumacao.propor(b, esc.robo, trocar={"caso.area": {"a": "b"}})


# ---------------------------------------------------------------- pelas pontas: MCP, link e tela


@pytest.fixture
def no_ar(esc: Escritorio):
    with servir(esc) as endereco:
        yield endereco


def pedir(url: str, corpo: bytes | None = None) -> tuple[int, str]:
    try:
        cabecalho = {"Content-Type": "application/json"}
        with urllib.request.urlopen(urllib.request.Request(url, corpo, cabecalho)) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()


async def test_arrumar_pela_conversa_e_pela_tela(esc: Escritorio, no_ar: str):
    a, b = cliente(esc, "Rita Melo"), cliente(esc, "Rita  Melo")
    async with Client(no_ar, auth=esc.tokens["ana"]) as ia:
        r = texto(await ia.call_tool("arrumar"))
        assert "Rita Melo" in r and f'juntar=[["{a}", "{b}"]]' in r
        r = texto(await ia.call_tool("arrumar", {"juntar": [[a, b]]}))
        assert "Nada mudou ainda" in r
        i = re.search(r"(arr_\w+) e decisao gravar", r)[1]
        assert "Pronto" in texto(await ia.call_tool("decidir", {"id": i, "decisao": "gravar"}))
        assert "Desfeito" in texto(await ia.call_tool("decidir", {"id": i, "decisao": "desfazer"}))
        assert "diferentes" in texto(await ia.call_tool("arrumar", {"diferentes": [[a, b]]}))
    c = cliente(esc, "Rita Melo", telefone="1")
    tela = no_ar.removesuffix("/mcp") + views.gerar(esc.banco, esc.ana, "arrumar")["caminho"]
    assert "É o mesmo: juntar" in pedir(tela)[1]
    r = json.loads(pedir(f"{tela}/propor", json.dumps({"pares": [[c, a]]}).encode())[1])
    assert "Esperando o seu ok" in pedir(tela)[1]
    assert pedir(f"{tela}/fazer", json.dumps({"id": r["id"]}).encode())[0] == 200
    assert "Feito há pouco" in pedir(tela)[1]
