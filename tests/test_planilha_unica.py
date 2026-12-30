"""A planilha do escritório pequeno: processo, parte contrária e próximo prazo na mesma linha."""

from datetime import timedelta

import pytest
from conftest import Escritorio
from test_importacao import arq, cnj, do_tipo

from prumo import caderno, colunas, importacao, markdown, pessoas
from prumo.acesso import Ator
from prumo.relogio import hoje


def em(dias: int) -> str:
    return f"{hoje() + timedelta(days=dias):%d/%m/%Y}"


UNICA = f"""Cliente;Contrário;Nº do processo;Vara;Tipo de ação;Próximo prazo;O que fazer;Resp.
Maria Aparecida;Banco Sol S/A;{cnj(1)};1ª VT Natal;Trabalhista;{em(20)};Réplica;Bruno
Construtora Mar;João da Silva;;;Cobrança;{em(30)};Propor a ação;Ana
José Pereira;INSS;{cnj(2)};4ª Federal;Previdenciário;depois do laudo;Manifestação;Carla
Rita Alves;Município;{cnj(3)};Fazenda;Tributário;10/03/2023;Recurso;Bruno
"""


def trazer(esc, texto=UNICA, sistema="Planilha da Ana"):
    d = importacao.trazer(esc.banco, esc.ana, sistema, arq(texto, "geral.csv"))
    return d


def gravar(esc, d):
    return importacao.gravar(esc.banco, esc.ana, d["id"])


def test_uma_linha_vira_cliente_caso_processo_e_prazo(esc: Escritorio):
    d = trazer(esc)
    assert d["assunto"] == "processos" and d["faltam"] == []
    assert {c["nome"]: c["destino"] for c in d["colunas"]} == {
        "Cliente": "cliente.nome",
        "Contrário": "caso.parte_contraria",
        "Nº do processo": "processo.numero",
        "Vara": "processo.orgao",
        "Tipo de ação": "caso.area",
        "Próximo prazo": "prazo.data_fatal",
        "O que fazer": "prazo.descricao",
        "Resp.": "caso.responsavel",
    }
    r = gravar(esc, d)["resultado"]
    assert (r["entram"], r["fora"], r["repetidas"]) == (4, 0, 0)
    casos = do_tipo(esc, "caso")
    assert set(casos) >= {"Maria Aparecida x Banco Sol S/A", "Construtora Mar x João da Silva"}
    z = do_tipo(esc, "prazo processual")
    assert list(z) == ["Prazo: Réplica"]
    replica = z["Prazo: Réplica"]["campos"]
    assert (
        replica["data_fatal"] == str(hoje() + timedelta(days=20))
        and replica["responsavel"] == esc.bruno.pessoa_id
    )
    assert replica["situacao"] == "cadastrado"  # alguém ainda confere a data
    t = do_tipo(esc, "tarefa")["Propor a ação"]
    assert t["campos"]["ate_quando"] == str(hoje() + timedelta(days=30))
    assert t["caso_id"] == casos["Construtora Mar x João da Silva"]["id"]


def test_prazo_que_nao_entra_e_dito_um_por_um(esc: Escritorio):
    d = trazer(esc)
    ditos = {(x["linha"], x["motivo"]) for x in d["resultado"]["prazos_a_mao"]}
    assert ditos == {
        (4, "não entendi a data"),
        (5, "já venceu há mais de 30 dias"),
    }
    texto = markdown.importacao(d)
    assert "“depois do laudo · Manifestação”" in texto and "10/03/2023 Recurso" in texto


def test_mandar_de_novo_nao_duplica_e_o_numero_que_chega_entra_no_caso(esc: Escritorio):
    gravar(esc, trazer(esc))
    antes = {t: len(do_tipo(esc, t)) for t in ("cliente", "caso", "processo", "prazo", "tarefa")}
    r = trazer(esc)["resultado"]
    assert all(x["novos"] == 0 for x in r["tipos"].values()), r["tipos"]
    agora_com = UNICA.replace("João da Silva;;;", f"João da Silva;{cnj(9)};2ª Cível;")
    gravar(esc, trazer(esc, agora_com))
    depois = {t: len(do_tipo(esc, t)) for t in antes}
    assert depois["caso"] == antes["caso"] and depois["processo"] == antes["processo"] + 1
    dono = do_tipo(esc, "processo")[cnj(9)]["caso_id"]
    assert dono == do_tipo(esc, "caso")["Construtora Mar x João da Silva"]["id"]


def test_uma_linha_por_prazo_do_mesmo_processo(esc: Escritorio):
    texto = f"""Cliente;Processo;Vara;Prazo;Responsável
Maria;{cnj(1)};1ª Vara;{em(20)} - réplica;Bruno
Maria;{cnj(1)};1ª Vara;{em(30)} - rol de testemunhas;Bruno
"""
    gravar(esc, trazer(esc, texto))
    assert set(do_tipo(esc, "prazo processual")) == {"Prazo: réplica", "Prazo: rol de testemunhas"}
    assert len(do_tipo(esc, "processo")) == 1


def test_desfazer_leva_o_prazo_junto(esc: Escritorio):
    d = trazer(esc)
    gravar(esc, d)
    importacao.desfazer(esc.banco, esc.ana, d["id"])
    for tipo in ("cliente", "caso", "processo", "prazo", "tarefa"):
        assert do_tipo(esc, tipo) == {}, tipo


@pytest.mark.parametrize(
    ("cabecalho", "linha", "destino"),
    [
        (["Cliente", "Processo", "Réu"], ["Ana", cnj(1), "Beto"], "caso.parte_contraria"),
        (["Autor", "Processo", "Réu"], ["Ana", cnj(1), "Beto"], "guardar"),
        (["Cliente", "Processo", "Adv. contrário"], ["Ana", cnj(1), "Beto"], "guardar"),
        (["Cliente", "Processo", "Advogado da parte contrária"], ["Ana", "1", "B"], "guardar"),
        (["Cliente", "Processo", "Prazo"], ["Ana", cnj(1), "15/03/2026"], "prazo.data_fatal"),
        (["Cliente", "Processo", "Prazo"], ["Ana", cnj(1), "Réplica"], "prazo.descricao"),
    ],
)
def test_o_conteudo_desempata_o_nome(cabecalho, linha, destino):
    assert colunas.sugerir(cabecalho, "processos", [linha])[cabecalho[-1]] == destino


def test_reu_que_e_o_proprio_cliente(esc: Escritorio):
    texto = f"Cliente;Processo;Vara;Réu;Resp\nBanco Sol;{cnj(1)};1ª;Banco Sol;Bruno\n"
    gravar(esc, trazer(esc, texto))
    (caso,) = do_tipo(esc, "caso").values()
    assert "parte_contraria" not in caso["campos"]


@pytest.mark.parametrize(
    ("cabecalho", "assunto"),
    [
        ("Cliente;Contrário", "processos"),
        ("Cliente;Tipo de ação;Próximo prazo;O que fazer", "processos"),
        ("Cliente;Telefone;E-mail", "clientes"),
        ("Processo;Data fatal;Descrição", "prazos"),
    ],
)
def test_planilha_de_casos_sem_numero_nao_vira_lista_de_clientes(cabecalho, assunto):
    assert colunas.adivinhar_assunto(cabecalho.split(";"), "geral.csv") == assunto


def test_sem_dizer_o_sistema(esc: Escritorio):
    d = importacao.transcrever(esc.banco, esc.ana, "", UNICA)
    assert d["sistema"] == "Planilha" and d["resultado"]["entram"] == 4


def test_quem_esta_so_nao_responde_quem_cuida(banco):
    """A carteira vem antes da equipe: sem coluna de responsável, os casos são de quem está ali."""
    p = pessoas.criar_pessoa(banco, "Ana Lima", "socio", "ana@teste.adv.br")
    ana = Ator(p["id"], "Ana Lima", "socio", "total", "ia")
    d = importacao.transcrever(banco, ana, "", "Cliente;Contrário\nMaria Souza;Banco Sol\n")
    importacao.gravar(banco, ana, d["id"])
    (caso,) = caderno.buscar(banco, ana, tipo="caso")["itens"]
    assert caso["campos"]["responsavel"] == caso["campos"]["controlador"] == p["id"]
