"""O ensaio da primeira manhã: 30 publicações inventadas, do diário à agenda, só pela IA.

Todo erro de leitura visto num escritório de verdade vira um caso a mais em `ensaio.json`, reescrito
com nome e número inventados. Texto real não entra no repositório.
"""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import Escritorio
from test_diario import Falso, item

from prumo import caderno, captura, chegou, db, diario, markdown, minimo, voltar
from prumo.relogio import hoje

ENSAIO = json.loads((Path(__file__).parent / "ensaio.json").read_text("utf-8"))
CLIENTES = ("ANA TELES", "CLÍNICA BOA VISTA LTDA", "ROSA DANTAS", "CONSTRUTORA POTENGI S.A.")
OUTROS = ("BANCO HORIZONTE S.A.", "SEGURADORA ATLÂNTICO S.A.", "CONDOMÍNIO SOLAR")
ONDE = {
    "tjrn": ("8.20", "TJRN", "3ª Vara Cível de Natal"),
    "trt": ("5.21", "TRT21", "3ª Vara do Trabalho de Natal"),
    "trf": ("4.05", "TRF5", "7ª Vara Federal"),
}
AUDIENCIA = hoje() + timedelta(days=40)


def publicacoes() -> list[dict]:
    r = []
    for i, x in enumerate(ENSAIO["casos"]):
        ramo, tribunal, orgao = ONDE[x["onde"]]
        numero = f"08001{i:02d}-11.2025.{ramo}.0001"
        nosso, outro = CLIENTES[i % len(CLIENTES)], OUTROS[i % len(OUTROS)]
        a, r_ = (nosso, outro) if x["lado"] == "A" else (outro, nosso)
        texto = ENSAIO["topos"].get(x["topo"], "") + x["texto"] + ENSAIO["fim"] * x["fim"]
        # a primeira do dia não serve de exemplo: nenhuma diz de quem é cada advogado
        texto = texto.format(
            numero=numero, a=a, r=r_, vara=orgao, adva="FULANO", advr="SICRANO", dia=AUDIENCIA
        )
        partes = [{"nome": a, "polo": "A"}, {"nome": r_, "polo": "P"}]
        dia = hoje() - timedelta(days=1 + i % 9)
        r.append(
            item(
                100 + i,
                texto,
                numero=numero,
                siglaTribunal=tribunal,
                nomeOrgao=orgao,
                destinatarios=partes,
                data_disponibilizacao=str(dia),
            )
        )
    return r


@pytest.fixture
def lido(esc: Escritorio) -> Escritorio:
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 2002' WHERE id = ?", (esc.bruno.pessoa_id,))
    r = diario.coletar(esc.banco, Falso({"2002": publicacoes()}).cnj())
    assert r["novas"] == len(ENSAIO["casos"])
    return esc


def na_esteira(esc: Escritorio) -> dict[str, dict]:
    """Por nome do caso do ensaio, como está na esteira agora."""
    montes = chegou.ver_esteira(esc.banco, esc.ana)["montes"]
    itens = [x for m in montes.values() for x in m]
    de = {}
    for x in itens:
        teor = caderno.ler(esc.banco, esc.ana, x["id"])["campos"]["teor"]
        i = int(teor.split("08001", 1)[1][:2])
        de[ENSAIO["casos"][i]["nome"]] = x
    return de


def tudo_para_a_agenda(esc: Escritorio) -> None:
    ids = [x["id"] for x in na_esteira(esc).values()]
    for i in range(0, len(ids), 20):
        assert not chegou.validar(esc.banco, esc.ana, ids[i : i + 20], "prazo")["ficaram"]


def conferir_a_agenda(esc: Escritorio) -> None:
    """Nenhuma fica sem destino, e a audiência está no dia e na hora dela."""
    assert not na_esteira(esc)
    comps = caderno.buscar(esc.banco, esc.ana, tipo="compromisso")["itens"]
    horas = sorted(x["hora"] for x in ENSAIO["casos"] if x.get("hora"))
    assert sorted(c["campos"]["quando"] for c in comps) == [f"{AUDIENCIA}T{h}" for h in horas]
    prazos = caderno.buscar(esc.banco, esc.ana, tipo="prazo", limite=100)["itens"]
    assert len(prazos) == len(ENSAIO["casos"]) - len(horas)
    assert all(p["campos"]["responsavel"] == esc.bruno.pessoa_id for p in prazos)


def test_com_a_carteira_cada_uma_cai_no_seu_monte(lido: Escritorio):
    esc = lido
    r = captura.trazer(esc.banco, esc.ana, {"clientes": [], "contrarias": list(OUTROS)})
    assert r["situacao"] == "gravada"
    de = na_esteira(esc)
    errou = {}
    for x in ENSAIO["casos"]:
        veio = de[x["nome"]]
        dias = {o["dias"] for o in veio["opcoes"]}
        if veio["monte"] != x["monte"] or (x["dias"] and x["dias"] not in dias):
            errou[x["nome"]] = (veio["monte"], veio["porque"], dias)
        assert "Poder Judiciário" not in veio["trecho"], x["nome"]
    assert not errou
    tudo_para_a_agenda(esc)
    conferir_a_agenda(esc)


def test_sem_a_carteira_tudo_entra_do_mesmo_jeito_e_a_resposta_conserta(lido: Escritorio):
    esc = lido
    tudo_para_a_agenda(esc)
    conferir_a_agenda(esc)
    r = captura.trazer(esc.banco, esc.ana, {"clientes": [], "contrarias": list(OUTROS)})
    assert "ganharam o cliente certo" in markdown.trazidos(r)
    casos = caderno.buscar(esc.banco, esc.ana, tipo="caso", limite=100)["itens"]
    assert len(casos) == len(ENSAIO["casos"]) and all(c["campos"].get("polo") for c in casos)
    with db.leitura(esc.banco) as con:
        assert not minimo.a_identificar(con)


def test_tudo_se_desfaz(lido: Escritorio):
    esc = lido
    tudo_para_a_agenda(esc)
    quais = [
        x["id"]
        for tipo in ("prazo", "compromisso")
        for x in caderno.buscar(esc.banco, esc.ana, tipo=tipo, limite=100)["itens"]
    ]
    for i in range(0, len(quais), 20):
        voltar.itens(esc.banco, esc.ana, quais[i : i + 20])
    assert len(na_esteira(esc)) == len(ENSAIO["casos"])
