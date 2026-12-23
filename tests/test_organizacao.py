"""Um padrão só para pastas e nomes: a IA aponta o que saiu dele e não mexe (R-195, R-196)."""

import pytest
from conftest import Escritorio

from pauta import (
    arrumacao,
    avisos,
    caderno,
    conexao,
    db,
    documentos,
    escritorio,
    markdown,
    organizacao,
    trabalho,
)
from pauta.erros import Conflito, Invalido, SemPermissao
from pauta.relogio import hoje

PADRAO = {
    "pasta": "{cliente}/{caso}",
    "subpastas": ["Peças", "Documentos"],
    "arquivo": "{data} {peca} - {cliente}",
}
LINK = "https://drive.example.com/peca"


def definir(esc: Escritorio, **campos):
    return caderno.registrar(esc.banco, esc.ana, "organizacao", {**PADRAO, **campos})


def test_o_exemplo_e_o_que_a_equipe_le(esc: Escritorio):
    r = definir(esc)
    assert r["titulo"] == (
        "Pastas e nomes: João da Silva/Revisional FIES/Peças/2026-03-10 Contestação - João da Silva"
    )
    r = caderno.atualizar(esc.banco, esc.ana, r["id"], 1, {"arquivo": "{cliente} - {peca}"})
    assert r["titulo"].endswith("João da Silva - Contestação")


def test_so_o_socio_decide_e_ha_um_so(esc: Escritorio):
    with pytest.raises(SemPermissao, match="é um sócio"):
        caderno.registrar(esc.banco, esc.bruno, "organizacao", PADRAO)
    r = definir(esc)
    with pytest.raises(Conflito, match="um só"):
        definir(esc)
    with pytest.raises(SemPermissao):
        caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, {"arquivo": "{peca}"})
    # mas todos veem e podem dizer o que não serve
    for quem in (esc.bruno, esc.caio, esc.eva):
        assert caderno.ler(esc.banco, quem, r["id"])
        caderno.registrar(
            esc.banco, quem, "comentario", {"sobre": r["id"]}, corpo_md="Falta o ano, @Ana Lima"
        )


@pytest.mark.parametrize(
    "campos", [{"arquivo": "{assunto}"}, {"arquivo": "peça"}, {"pasta": "{data}/{cliente}"}]
)
def test_padrao_que_nao_funcionaria_e_recusado(esc: Escritorio, campos):
    with pytest.raises(Invalido):
        definir(esc, **campos)


def test_a_equipe_e_avisada(esc: Escritorio):
    definir(esc)
    with db.leitura(esc.banco) as con:
        for quem in (esc.bruno, esc.dora, esc.eva, esc.caio):
            (a,) = avisos.novos(con, quem)
            assert a["frase"] == "Ana definiu como nomear pastas e arquivos"
        assert avisos.novos(con, esc.ana) == []


def test_o_que_falta_sai_com_o_traco():
    v = {"data": "2026-01-02", "peca": "Réplica/tréplica"}
    assert organizacao.preencher("{data} {peca} - {cliente}", v) == "2026-01-02 Réplica tréplica"
    assert organizacao.preencher("{cliente} - {peca}", v) == "Réplica tréplica"
    assert organizacao.preencher("{peca} ({caso})", v) == "Réplica tréplica"
    assert organizacao.preencher("Clientes/{cliente}/{caso}", {"caso": "X"}) == "Clientes/X"


def test_quem_pega_o_trabalho_ja_sabe_o_nome(esc: Escritorio):
    _, caso, _ = esc.caso_completo(participantes=["Caio Nunes"])
    t = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Réplica", "caso": caso["id"], "quem": "Bruno"}
    )
    assert trabalho.pegar(esc.banco, esc.bruno, t["id"])["padrao"] is None
    definir(esc)
    d = trabalho.pegar(esc.banco, esc.bruno, t["id"])
    nome = f"{hoje().isoformat()} Réplica - João da Silva"
    assert d["padrao"]["arquivo"] == nome
    texto = markdown.trabalho(d)
    assert nome in texto and "João da Silva/Revisional FIES”, com Peças, Documentos" in texto
    # o estagiário não vê o cadastro do cliente: o nome não chega a ele por aqui
    t = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Cópias", "caso": caso["id"], "quem": "Caio"}
    )
    p = trabalho.pegar(esc.banco, esc.caio, t["id"])["padrao"]
    assert p["arquivo"] == f"{hoje().isoformat()} Cópias" and p["pasta"] == "Revisional FIES"


def test_na_entrega_aponta_o_nome_certo_e_nao_renomeia(esc: Escritorio, tmp_path):
    guarda = documentos.GuardaLocal(tmp_path)
    _, caso, _ = esc.caso_completo()
    definir(esc)
    r = trabalho.entregar(
        esc.banco, esc.bruno, guarda, caso["id"], link=LINK, nome="Petição inicial"
    )
    dia = hoje().isoformat()
    assert f"“{dia} Petição inicial - João da Silva”" in r["no_drive"]
    assert "não renomeie" in r["no_drive"]
    # o Word que o próprio Pauta monta já nasce com o nome certo; a correção leva a versão
    t = caderno.registrar(
        esc.banco, esc.ana, "tarefa", {"o_que": "Réplica", "caso": caso["id"], "quem": "Bruno"}
    )
    r = trabalho.entregar(esc.banco, esc.bruno, guarda, t["id"], texto="# Réplica")
    assert r["arquivo"].endswith(f"{dia} Réplica - João da Silva.docx")
    trabalho.conferir(esc.banco, esc.ana, r["id"], False, "Falta o pedido")
    r = trabalho.entregar(esc.banco, esc.bruno, guarda, t["id"], texto="# Réplica corrigida")
    assert r["arquivo"].endswith(f"{dia} Réplica - João da Silva v2.docx")
    assert "no_drive" not in r


def test_arrumar_mostra_caso_sem_pasta(esc: Escritorio):
    cliente, caso, _ = esc.caso_completo()
    assert not any("pasta" in v for v in arrumacao.ver(esc.banco, esc.ana)["vazios"])
    definir(esc)
    assert any("Revisional FIES" in v for v in arrumacao.ver(esc.banco, esc.ana)["vazios"])
    caderno.atualizar(esc.banco, esc.ana, cliente["id"], 1, {"pasta": LINK})
    assert not any("pasta" in v for v in arrumacao.ver(esc.banco, esc.ana)["vazios"])


def test_etapa_da_montagem(esc: Escritorio):
    def etapa():
        d = escritorio.situacao(esc.banco, esc.ana)
        return next(e for e in d["etapas"] if e["id"] == "pastas"), markdown.montagem(d)

    e, texto = etapa()
    assert not e["pronta"] and "{data} {peca} - {cliente}" in texto
    definir(esc)
    e, _ = etapa()
    assert e["pronta"] and "Contestação" in e["detalhe"]


# ---------------------------------------------------------------- acesso, pela equipe (R-190)


def ve_tudo(esc: Escritorio) -> dict[str, int]:
    with db.leitura(esc.banco) as con:
        return {x["nome"].split()[0]: x["ve_tudo"] for x in con.execute("SELECT * FROM pessoa")}


def test_o_socio_diz_quem_ve_tudo_na_conversa(banco, esc: Escritorio):
    def montar(**campos):
        return escritorio.montar_equipe(esc.banco, esc.ana, [campos], confirmar=True)

    # onde todos já veem tudo, quem chega também vê; a prévia diz
    d = montar(nome="Rui Paz", papel="advogado")
    assert ve_tudo(esc)["Rui"] == 1 and "Vê todos os casos" in markdown.equipe_montada(d)
    d = montar(nome="Carla Dias", acesso="dele")
    assert ve_tudo(esc)["Carla"] == 0 and "Vê só os casos em que está" in markdown.equipe_montada(d)
    # com alguém fechado, quem chega entra fechado
    montar(nome="Lia Reis", papel="advogado")
    assert ve_tudo(esc)["Lia"] == 0
    montar(nome="Lia Reis", oab="RN 77")
    assert ve_tudo(esc)["Lia"] == 0
    with pytest.raises(Invalido, match="vem do papel"):
        montar(nome="Caio Nunes", acesso="todos")
    with pytest.raises(Invalido, match="Não entendi o acesso"):
        montar(nome="Carla Dias", acesso="alguns")


def test_escritorio_novo_comeca_fechado(banco):
    from pauta import pessoas

    for nome, papel in (("Ana", "socio"), ("Bruno", "advogado"), ("Eva", "secretaria")):
        pessoas.criar_pessoa(banco, nome, papel)
    with db.leitura(banco) as con:
        assert [x["ve_tudo"] for x in con.execute("SELECT ve_tudo FROM pessoa")] == [0, 0, 0]


def test_so_o_socio_muda_o_acesso(esc: Escritorio):
    with pytest.raises(SemPermissao):
        escritorio.mudar_acesso(esc.banco, esc.bruno, esc.bruno.pessoa_id, True)
    r = escritorio.mudar_acesso(esc.banco, esc.ana, esc.bruno.pessoa_id, False)
    assert "só os casos em que está" in r["mensagem"] and ve_tudo(esc)["Bruno"] == 0
    d = conexao.onde_estamos(esc.banco, esc.bruno)
    assert "Vê só os casos em que está" in markdown.onde_estamos({**d, "primeira_vez": True}, "X")
