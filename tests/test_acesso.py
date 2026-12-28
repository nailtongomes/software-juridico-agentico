"""Cada pessoa vê só os casos em que está (R-190 a R-194)."""

import json
from datetime import timedelta

import pytest

from prumo import (
    agenda,
    arrumacao,
    caderno,
    chegou,
    conexao,
    contexto,
    db,
    painel,
    pessoas,
    precedentes,
)
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import hoje


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
def fechado(esc):
    """Como todo escritório novo nasce."""
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0")
    return esc


def ve(esc, quem, nota_id: str) -> bool:
    try:
        caderno.ler(esc.banco, quem, nota_id)
    except NaoEncontrado:
        return False
    return True


def tudo_no_caso(esc) -> dict[str, str]:
    """Um caso do Bruno com um item de cada tipo, dentro e fora do caso."""
    cliente, caso, processo = esc.caso_completo()

    def reg(quem, tipo, campos, **k):
        return caderno.registrar(esc.banco, quem, tipo, campos, **k)["id"]

    b = esc.bruno
    ids = {"cliente": cliente["id"], "caso": caso["id"], "processo": processo["id"]}
    ids["prazo"] = reg(
        esc.dora,
        "prazo",
        {
            "descricao": "Contestação",
            "processo": processo["id"],
            "responsavel": b.pessoa_id,
            "data_fatal": dia(10),
        },
    )
    ids["publicacao"] = reg(
        esc.dora,
        "publicacao",
        {"processo": processo["id"], "data": dia(-1), "teor": "Intime-se a parte autora"},
    )
    ids["tarefa"] = reg(b, "tarefa", {"o_que": "Ligar", "caso": caso["id"], "quem": b.pessoa_id})
    ids["compromisso"] = reg(
        b,
        "compromisso",
        {"o_que": "Audiência", "quando": f"{dia(1)}T14:00", "caso": caso["id"], "dono": "Bruno"},
    )
    ids["parecer"] = reg(
        b, "tarefa", {"o_que": "Parecer", "cliente": cliente["id"], "quem": b.pessoa_id}
    )
    return ids


def test_so_quem_esta_no_caso_ve(fechado):
    esc = fechado
    ids = tudo_no_caso(esc)
    for quem in (esc.bruno, esc.ana, esc.dora):
        assert [k for k, i in ids.items() if not ve(esc, quem, i)] == []
    for quem in (esc.carla, esc.eva, esc.caio):
        assert [k for k, i in ids.items() if ve(esc, quem, i)] == []
    # nem por nome, busca, painel do dia, contagem ou precedente
    assert caderno.buscar(esc.banco, esc.carla, "João")["itens"] == []
    assert conexao.quem_sabe(esc.banco, esc.carla, "FIES")["pessoas"] == []
    with pytest.raises(ErroPrumo):
        contexto.contexto(esc.banco, esc.carla, "Revisional FIES")
    d = json.dumps(conexao.onde_estamos(esc.banco, esc.carla), default=str, ensure_ascii=False)
    assert "João" not in d and "FIES" not in d
    with db.leitura(esc.banco) as con:
        assert chegou.pendentes(con, esc.carla) == []


def test_entrar_no_caso_abre_tudo_e_sair_fecha(fechado):
    esc = fechado
    ids = tudo_no_caso(esc)
    caderno.atualizar(esc.banco, esc.bruno, ids["caso"], 1, {"participantes": ["Carla Dias"]})
    assert [k for k, i in ids.items() if not ve(esc, esc.carla, i)] == []
    caderno.atualizar(esc.banco, esc.bruno, ids["caso"], 2, {"participantes": []})
    assert [k for k, i in ids.items() if ve(esc, esc.carla, i)] == []


def test_socio_abre_para_uma_pessoa_menos_o_sigiloso(fechado):
    esc = fechado
    ids = tudo_no_caso(esc)
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 1 WHERE id = ?", (esc.eva.pessoa_id,))
    assert [k for k, i in ids.items() if not ve(esc, esc.eva, i)] == []
    assert not ve(esc, esc.eva, segredo["id"])
    assert not ve(esc, esc.carla, ids["caso"])


def test_quem_controla_o_caso_ve(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo(controlador="Carla Dias")
    assert ve(esc, esc.carla, caso["id"])
    _, segredo, _ = esc.caso_completo(controlador="Carla Dias", sigiloso=True)
    assert not ve(esc, esc.carla, segredo["id"])


def test_teses_e_modelos_sao_de_todos(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo()
    tese = caderno.registrar(
        esc.banco, esc.bruno, "conhecimento", {"titulo": "Juros no FIES", "caso": caso["id"]}
    )
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    reservada = caderno.registrar(
        esc.banco, esc.bruno, "conhecimento", {"titulo": "Reservada", "caso": segredo["id"]}
    )
    for quem in (esc.carla, esc.eva, esc.caio):
        # quem sabe: Bruno, pela tese; o caso de onde ela saiu não aparece
        achou = conexao.quem_sabe(esc.banco, quem, "juros FIES")["pessoas"]
        assert [p["nome"] for p in achou] == ["Bruno Costa"] and "Revisional" not in str(achou)
        assert ve(esc, quem, tese["id"]) and not ve(esc, quem, reservada["id"])
        assert "Revisional" not in str(caderno.ler(esc.banco, quem, tese["id"]))


def test_tese_com_nome_de_cliente_e_avisada(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo()
    r = caderno.registrar(
        esc.banco,
        esc.bruno,
        "conhecimento",
        {"titulo": "Juros no FIES", "caso": caso["id"]},
        corpo_md="No caso do joao da silva, deu certo.",
    )
    assert "João da Silva" in r["alertas"][0] and "todos" in r["alertas"][0]


def test_receber_trabalho_abre_o_caso_a_vista_de_todos(fechado):
    esc = fechado
    ids = tudo_no_caso(esc)
    r = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Cálculo", "caso": ids["caso"], "quem": "Carla"}
    )
    assert "Carla Dias entrou na equipe do caso Revisional FIES" in r["alertas"][0]
    assert ve(esc, esc.carla, ids["caso"])
    caso = caderno.ler(esc.banco, esc.bruno, ids["caso"])
    assert caso["campos"]["participantes"] == [esc.carla.pessoa_id]
    eventos = contexto.linha_do_tempo(esc.banco, esc.ana, ids["caso"])["eventos"]
    acoes = [e["acao"] for e in eventos]
    assert "incluiu no caso" in acoes
    # de novo, não repete o aviso
    r = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Outra", "caso": ids["caso"], "quem": "Carla"}
    )
    assert "alertas" not in r


@pytest.mark.parametrize("como", ["pedido", "compromisso", "prazo"])
def test_pedir_transferir_e_passar_tambem_abrem(fechado, como):
    esc = fechado
    ids = tudo_no_caso(esc)
    if como == "pedido":
        caderno.registrar(
            esc.banco,
            esc.bruno,
            "pedido",
            {"o_que": "Opinar", "para": "Carla", "caso": ids["caso"], "ate_quando": dia(2)},
        )
    elif como == "compromisso":
        r = agenda.mover(esc.banco, esc.bruno, ids["compromisso"], dono="Carla")
        assert any("entrou na equipe" in a for a in r["alertas"])
    else:
        nota = {k: "Tudo certo, sem novidade." for k in conexao.PARTES_DA_NOTA}
        r = conexao.passar(esc.banco, esc.bruno, item=ids["prazo"], para="Carla", **nota)
        assert not ve(esc, esc.carla, ids["caso"])  # rascunho ainda não abre nada
        conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])
    assert ve(esc, esc.carla, ids["caso"])


def test_sigiloso_nao_abre_sozinho(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo(sigiloso=True)
    for tipo, campos in (
        ("tarefa", {"o_que": "Cálculo", "quem": "Carla"}),
        ("pedido", {"o_que": "Opinar", "para": "Carla", "ate_quando": dia(2)}),
    ):
        with pytest.raises(ErroPrumo, match="não enxergaria|não tem acesso"):
            caderno.registrar(esc.banco, esc.bruno, tipo, {**campos, "caso": caso["id"]})
    assert not ve(esc, esc.carla, caso["id"])


def test_estagiario_entra_so_quando_alguem_inclui(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo()
    with pytest.raises(Invalido, match="não enxergaria"):
        caderno.registrar(
            esc.banco, esc.bruno, "tarefa", {"o_que": "Copiar", "caso": caso["id"], "quem": "Caio"}
        )


def test_estagiario_nao_abre_caso_para_ninguem(fechado):
    esc = fechado
    _, caso, _ = esc.caso_completo(participantes=["Caio Nunes"])
    with pytest.raises(Invalido, match="não enxergaria"):
        caderno.registrar(
            esc.banco, esc.caio, "tarefa", {"o_que": "Ver", "caso": caso["id"], "quem": "Carla"}
        )


def test_quem_passa_o_caso_continua_vendo(fechado):
    esc = fechado
    ids = tudo_no_caso(esc)
    nota = {k: "Tudo certo, sem novidade." for k in conexao.PARTES_DA_NOTA}
    r = conexao.passar(esc.banco, esc.bruno, item=ids["caso"], para="Carla", **nota)
    conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])
    assert [k for k, i in ids.items() if not ve(esc, esc.carla, i)] == []
    assert ve(esc, esc.bruno, ids["prazo"])


def ausencia(esc, quem, de: int, ate: int, **campos):
    dados = {"pessoa": "Bruno", "inicio": dia(de), "fim": dia(ate), "cobre": "Carla", **campos}
    return conexao.registrar(esc.banco, quem, "ausencia", campos=dados)


def test_quem_cobre_ve_so_no_periodo(fechado, monkeypatch):
    esc = fechado
    ids = tudo_no_caso(esc)
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    r = ausencia(esc, esc.bruno, 5, 15)
    assert any("Carla Dias vê os casos de Bruno Costa" in a for a in r["alertas"])
    assert not any("não tem acesso" in a for a in r["alertas"])
    assert not ve(esc, esc.carla, ids["caso"])  # ainda não começou
    # mas já sabe o que vai vencer; e a caixa de todo dia não repete o aviso do registro
    d = conexao.onde_estamos(esc.banco, esc.carla)
    assert ids["prazo"] in [i["id"] for i in d["cobrindo"][0]["itens"]]
    assert "vê os casos de" not in str(conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    for n, abre in ((5, True), (15, True), (16, False)):
        monkeypatch.setattr("prumo.acesso.hoje", lambda n=n: hoje() + timedelta(days=n))
        assert [k for k, i in ids.items() if ve(esc, esc.carla, i) != abre] == [], n
        assert not ve(esc, esc.carla, segredo["id"])


def test_ninguem_se_indica_para_ver_os_casos_de_outro(fechado):
    esc = fechado
    with pytest.raises(SemPermissao, match="ninguém se indica"):
        ausencia(esc, esc.eva, 0, 5, cobre="Eva Rocha")
    # nem trocando a pessoa da própria ausência
    minha = ausencia(esc, esc.carla, 0, 5, pessoa="Carla Dias", cobre="Bruno")
    with pytest.raises(SemPermissao, match="própria ausência"):
        caderno.atualizar(
            esc.banco, esc.carla, minha["id"], 1, {"pessoa": "Bruno Costa", "cobre": "Carla Dias"}
        )


def test_agenda_mostra_ocupado_sem_dizer_com_o_que(fechado):
    esc = fechado
    tudo_no_caso(esc)
    _, segredo, _ = esc.caso_completo(sigiloso=True)
    caderno.registrar(
        esc.banco,
        esc.bruno,
        "compromisso",
        {"o_que": "Reservado", "quando": f"{dia(1)}T16:00", "caso": segredo["id"], "dono": "Bruno"},
    )
    d = agenda.listar(esc.banco, esc.carla, pessoa="todos")
    (c,) = [c for x in d["dias"] for c in x["compromissos"]]
    assert (c["hora"], c["o_que"], c["dono_nome"]) == ("14:00", "Ocupado", "Bruno Costa")
    assert "Audiência" not in str(d) and "FIES" not in str(d)
    (c, _) = [c for x in agenda.listar(esc.banco, esc.bruno)["dias"] for c in x["compromissos"]]
    assert c["o_que"] == "Audiência"


def test_cliente_repetido_de_um_caso_que_nao_ve(fechado):
    esc = fechado

    def novo(quem, **campos):
        campos = {"nome": "Maria Souza", "cpf_cnpj": "529.982.247-25", **campos}
        return conexao.registrar(esc.banco, quem, "cliente", campos=campos)

    antigo = novo(esc.bruno)
    r = novo(esc.carla, nome="M. Souza")
    assert "já tem este cadastro" in r["alertas"][0]
    assert antigo["id"] not in str(r) and "Maria Souza" not in str(r)
    # só o nome igual não conta: seria um jeito de descobrir clientes
    r = conexao.registrar(esc.banco, esc.carla, "cliente", campos={"nome": "Maria Souza"})
    assert "já tem" not in str(r.get("alertas"))
    # o de caso sigiloso não se revela a ela; o sócio vê os dois em `arrumar`
    caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {
            "titulo": "Reservado",
            "cliente": antigo["id"],
            "responsavel": "Bruno",
            "controlador": "Dora",
            "sigiloso": True,
        },
    )
    assert "já tem" not in str(novo(esc.carla, nome="Dona Maria").get("alertas"))
    assert arrumacao.ver(esc.banco, esc.ana)["total_repetidos"] >= 1


def test_publicacao_sem_caso_e_de_quem_tem_a_oab(fechado):
    esc = fechado
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 123' WHERE id = ?", (esc.carla.pessoa_id,))
        con.execute("UPDATE pessoa SET oab = 'RN 1234' WHERE id = ?", (esc.bruno.pessoa_id,))
    p = caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"data": dia(-1), "teor": "Intime-se", "achada_por": "OAB RN 1234"},
    )
    assert ve(esc, esc.bruno, p["id"]) and not ve(esc, esc.carla, p["id"])
    assert not ve(esc, esc.eva, p["id"])


def test_o_que_chega_a_secretaria_ve(fechado):
    esc = fechado
    c = caderno.registrar(esc.banco, esc.ana, "chegada", {"resumo": "Recado de um cliente"})
    assert ve(esc, esc.eva, c["id"]) and not ve(esc, esc.carla, c["id"])


def test_painel_e_precedentes_so_do_que_se_ve(fechado):
    esc = fechado
    teor = "Sentença de improcedência do pedido de revisão contratual com condenação em honorários"
    _, _, processo = esc.caso_completo()
    caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"processo": processo["id"], "data": dia(-9), "teor": teor},
    )
    nova = caderno.registrar(esc.banco, esc.carla, "publicacao", {"data": dia(-1), "teor": teor})
    assert precedentes.parecidas(esc.banco, esc.carla, nova["id"])["itens"] == []
    assert painel.ver(esc.banco, esc.ana)


def test_em_escritorio_todo_aberto_quem_chega_ve_como_os_outros(tmp_path):
    banco = tmp_path / "aberto.db"
    db.migrar(banco)
    db.migrar(banco)  # subir de novo não muda nada
    pessoas.criar_pessoa(banco, "Ana Sócia", "socio", "ana@demo.adv.br")
    pessoas.criar_pessoa(banco, "Rui Antigo", "advogado", "rui@demo.adv.br")
    with db.transacao(banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 1 WHERE papel = 'advogado'")
    p = pessoas.criar_pessoa(banco, "Nova Pessoa", "advogado", "nova@demo.adv.br")
    with db.leitura(banco) as con:
        x = con.execute("SELECT ve_tudo FROM pessoa WHERE id = ?", (p["id"],)).fetchone()
    assert x["ve_tudo"] == 1


def test_o_nome_do_cliente_so_de_caso_sigiloso_nao_aparece(esc):
    """Achar "Célia" na busca já conta que ela procurou o escritório (R-450)."""
    c = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Célia Prado"})
    dados = {"titulo": "Divórcio", "cliente": c["id"], "sigiloso": True, "responsavel": "Bruno"}
    caderno.registrar(esc.banco, esc.bruno, "caso", dados)

    def acha(quem):
        return bool(caderno.buscar(esc.banco, quem, texto="Célia")["itens"])

    assert acha(esc.bruno) and acha(esc.ana)
    for quem in (esc.dora, esc.eva, esc.carla, esc.caio):
        assert not acha(quem) and not ve(esc, quem, c["id"]), quem.nome
    # com um caso aberto, o cliente volta a ser de todos; o sigiloso, não
    aberto = {"titulo": "Aluguel", "cliente": c["id"], "responsavel": "Bruno"}
    caderno.registrar(esc.banco, esc.bruno, "caso", aberto)
    assert acha(esc.dora) and "Divórcio" not in str(caderno.buscar(esc.banco, esc.dora, "Divórcio"))
