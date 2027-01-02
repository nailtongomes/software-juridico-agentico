"""Regras do caderno: registro, visibilidade (R-40, R-41), estados protegidos (R-92) e versões."""

import dataclasses
import sqlite3

import pytest
from conftest import Escritorio

from prumo import caderno, conexao, db
from prumo.erros import Conflito, EstadoProtegido, Invalido, NaoEncontrado, SemPermissao


def ids(resultado):
    return {i["id"] for i in resultado["itens"]}


# ------------------------------------------------------------ critério de pronto da semana 1


def test_ia_do_advogado_registra_e_ia_da_socia_enxerga(esc: Escritorio):
    cliente, caso, processo = esc.caso_completo()

    achados = caderno.buscar(esc.banco, esc.ana, texto="joao silva")
    assert cliente["id"] in ids(achados)

    lido = caderno.ler(esc.banco, esc.ana, caso["id"])
    assert lido["campos"]["cliente"] == cliente["id"]
    assert {v["id"] for v in lido["vinculos"]} == {cliente["id"]}
    assert {v["id"] for v in lido["citada_por"]} == {processo["id"]}
    assert lido["historico"][0]["quem"] == "Bruno Costa"
    assert lido["historico"][0]["via"] == "ia"


def test_pessoa_por_nome_ou_email_vira_id(esc: Escritorio):
    cliente = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Maria"})
    caso = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {
            "titulo": "Caso Maria",
            "cliente": cliente["id"],
            "responsavel": "bruno costa",
            "controlador": "dora@teste.adv.br",
        },
    )
    campos = caderno.ler(esc.banco, esc.bruno, caso["id"])["campos"]
    assert campos["responsavel"] == esc.bruno.pessoa_id
    assert campos["controlador"] == esc.dora.pessoa_id


def test_caso_herdado_pelo_que_pende_do_processo(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    prazo = caderno.registrar(
        esc.banco,
        esc.dora,
        "prazo",
        {
            "descricao": "Contestação",
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": "2038-01-15",
        },
    )
    assert prazo["caso_id"] == caso["id"]
    assert prazo["titulo"] == "Prazo: Contestação"
    assert ids(caderno.buscar(esc.banco, esc.ana, caso=caso["id"], tipo="prazo")) == {prazo["id"]}


# ------------------------------------------------------------ visibilidade (R-40, R-41)


def test_caso_sigiloso_some_para_quem_nao_participa(esc: Escritorio):
    _, caso, processo = esc.caso_completo(sigiloso=True)

    for intruso in (esc.carla, esc.dora, esc.eva, esc.caio, esc.robo):
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, intruso, caso["id"])
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, intruso, processo["id"])
        assert not ids(caderno.buscar(esc.banco, intruso, texto="0801234"))
        assert caso["id"] not in str(conexao.onde_estamos(esc.banco, intruso))

    assert caderno.ler(esc.banco, esc.ana, processo["id"])  # sócia vê tudo
    assert caderno.ler(esc.banco, esc.bruno, processo["id"])  # responsável vê


def test_participante_ve_o_caso_sigiloso(esc: Escritorio):
    _, caso, processo = esc.caso_completo(sigiloso=True, participantes=["Carla Dias"])
    assert caderno.ler(esc.banco, esc.carla, processo["id"])
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.dora, processo["id"])


def test_estagiario_so_ve_casos_em_que_foi_incluido(esc: Escritorio):
    cliente, caso, _ = esc.caso_completo()
    tese = caderno.registrar(
        esc.banco, esc.ana, "conhecimento", {"titulo": "Tese FIES", "categoria": "tese"}
    )
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.caio, caso["id"])
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.caio, cliente["id"])  # cliente sem caso não é para ele
    assert caderno.ler(esc.banco, esc.caio, tese["id"])

    atual = caderno.ler(esc.banco, esc.bruno, caso["id"])
    caderno.atualizar(
        esc.banco, esc.bruno, caso["id"], atual["versao"], {"participantes": [esc.caio.pessoa_id]}
    )
    assert caderno.ler(esc.banco, esc.caio, caso["id"])


def test_nota_privada_so_o_dono_ve(esc: Escritorio):
    nota = caderno.registrar(
        esc.banco, esc.bruno, "nota", {"titulo": "Rascunho"}, visibilidade="privado"
    )
    assert caderno.ler(esc.banco, esc.bruno, nota["id"])
    for outro in (esc.ana, esc.carla):
        with pytest.raises(NaoEncontrado):
            caderno.ler(esc.banco, outro, nota["id"])


def test_referencia_a_nota_invisivel_nao_vaza(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with pytest.raises(NaoEncontrado):
        caderno.registrar(esc.banco, esc.carla, "nota", {"titulo": "x", "caso": caso["id"]})


def test_vinculo_de_nota_sigilosa_nao_aparece_para_quem_nao_ve(esc: Escritorio):
    tese = caderno.registrar(esc.banco, esc.ana, "conhecimento", {"titulo": "Tese pública"})
    _, caso, _ = esc.caso_completo(sigiloso=True)
    caderno.vincular(esc.banco, esc.bruno, caso["id"], tese["id"], "usa a tese")
    assert caderno.ler(esc.banco, esc.ana, tese["id"])["citada_por"]
    assert caderno.ler(esc.banco, esc.carla, tese["id"])["citada_por"] == []


# ------------------------------------------------------------ estados protegidos (R-92)


def test_prazo_nasce_cadastrado_e_nao_aceita_outro_estado(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    base = {
        "descricao": "Recurso",
        "processo": processo["id"],
        "responsavel": "Bruno",
        "data_fatal": "2038-02-01",
    }
    with pytest.raises(EstadoProtegido) as erro:
        caderno.registrar(esc.banco, esc.bruno, "prazo", {**base, "situacao": "conferido"})
    assert "R-92" in erro.value.regra
    prazo = caderno.registrar(esc.banco, esc.bruno, "prazo", base)
    assert caderno.ler(esc.banco, esc.bruno, prazo["id"])["campos"]["situacao"] == "cadastrado"


def test_atualizar_nao_muda_estado_protegido(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    prazo = caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "descricao": "Recurso",
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": "2038-02-01",
        },
    )
    with pytest.raises(EstadoProtegido) as erro:
        caderno.atualizar(esc.banco, esc.bruno, prazo["id"], 1, {"situacao": "cumprido"})
    assert "conferir" in erro.value.proximo_passo
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.bruno, caso["id"], 1, {"responsavel": "Carla"})
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.bruno, prazo["id"], 1, {"situacao": None})

    # O mesmo responsável dito pelo nome não é mudança; os outros campos mudam normalmente.
    r = caderno.atualizar(
        esc.banco,
        esc.bruno,
        prazo["id"],
        1,
        {"responsavel": "Bruno Costa", "data_interna": "2038-01-27"},
    )
    assert r["versao"] == 2 and r["mudou"] == ["data_interna"]


def test_publicacao_nasce_nova(esc: Escritorio):
    pub = caderno.registrar(
        esc.banco, esc.dora, "publicacao", {"data": "2026-12-20", "teor": "Intime-se."}
    )
    assert caderno.ler(esc.banco, esc.dora, pub["id"])["campos"]["destino"] == "nova"


# ------------------------------------------------------------ permissões e validação


def test_papel_limita_o_que_se_registra(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    with pytest.raises(SemPermissao):
        caderno.registrar(
            esc.banco,
            esc.eva,
            "prazo",
            {
                "descricao": "x",
                "processo": processo["id"],
                "responsavel": "Bruno",
                "data_fatal": "2038-01-01",
            },
        )
    with pytest.raises(SemPermissao):
        caderno.registrar(esc.banco, esc.robo, "caso", {"titulo": "x"})
    assert caderno.registrar(esc.banco, esc.eva, "cliente", {"nome": "Pedro"})


def test_token_de_leitura_nao_escreve(esc: Escritorio):
    leitor = dataclasses.replace(esc.ana, escopo="leitura")
    with pytest.raises(SemPermissao):
        caderno.registrar(esc.banco, leitor, "nota", {"titulo": "x"})


def test_validacao_explica_em_portugues(esc: Escritorio):
    with pytest.raises(Invalido) as erro:
        caderno.registrar(esc.banco, esc.bruno, "caso", {"titulo": "x", "cor": "azul"})
    texto = erro.value.mensagem
    assert "falta o campo obrigatório 'cliente'" in texto
    assert "cor" in texto
    assert "Campos de caso" in erro.value.proximo_passo

    with pytest.raises(Invalido) as erro:
        caderno.registrar(esc.banco, esc.dora, "publicacao", {"data": "20/12/2026", "teor": "x"})
    assert "AAAA-MM-DD" in erro.value.mensagem

    with pytest.raises(Invalido):
        caderno.registrar(esc.banco, esc.bruno, "planeta", {})


def test_referencia_do_tipo_errado(esc: Escritorio):
    cliente, _, _ = esc.caso_completo()
    with pytest.raises(Invalido) as erro:
        caderno.registrar(esc.banco, esc.bruno, "processo", {"numero": "1", "caso": cliente["id"]})
    assert "espera um caso" in erro.value.mensagem


# ------------------------------------------------------------ versões, títulos, histórico


def test_conflito_de_versao(esc: Escritorio):
    cliente, _, _ = esc.caso_completo()
    caderno.atualizar(esc.banco, esc.bruno, cliente["id"], 1, {"telefone": "84 99999-0000"})
    with pytest.raises(Conflito):
        caderno.atualizar(esc.banco, esc.eva, cliente["id"], 1, {"email": "j@x.com"})


def test_titulo_acompanha_os_campos_e_respeita_titulo_manual(esc: Escritorio):
    cliente, _, _ = esc.caso_completo()
    r = caderno.atualizar(esc.banco, esc.bruno, cliente["id"], 1, {"nome": "João S. Filho"})
    assert r["titulo"] == "João S. Filho"
    r = caderno.atualizar(esc.banco, esc.bruno, cliente["id"], 2, titulo="Joãozinho")
    r = caderno.atualizar(esc.banco, esc.bruno, cliente["id"], 3, {"nome": "Outro"})
    assert r["titulo"] == "Joãozinho"


def test_texto_acrescentado_e_historico(esc: Escritorio):
    nota = caderno.registrar(esc.banco, esc.bruno, "nota", {"titulo": "Ata"}, corpo_md="Item 1")
    caderno.atualizar(esc.banco, esc.ana, nota["id"], 1, acrescentar_ao_corpo="Item 2")
    lido = caderno.ler(esc.banco, esc.bruno, nota["id"])
    assert lido["corpo_md"] == "Item 1\n\nItem 2"
    assert [h["acao"] for h in lido["historico"]] == ["atualizou", "registrou"]
    assert lido["historico"][0]["quem"] == "Ana Lima"
    assert lido["historico"][0]["mudou"][0]["campo"] == "corpo_md"


def test_atualizar_sem_mudanca_nao_cria_versao(esc: Escritorio):
    nota = caderno.registrar(esc.banco, esc.bruno, "nota", {"titulo": "Ata"})
    r = caderno.atualizar(esc.banco, esc.bruno, nota["id"], 1, {"titulo": "Ata"})
    assert r["versao"] == 1 and r["mensagem"] == "Nada mudou."


def test_processo_que_muda_de_caso_leva_os_prazos(esc: Escritorio):
    cliente, caso_a, processo = esc.caso_completo()
    caso_b = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {
            "titulo": "Outro",
            "cliente": cliente["id"],
            "responsavel": "Bruno",
            "controlador": "Dora",
        },
    )
    prazo = caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "descricao": "x",
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": "2038-01-01",
        },
    )
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], 1, {"caso": caso_b["id"]})
    assert caderno.ler(esc.banco, esc.bruno, prazo["id"])["caso_id"] == caso_b["id"]
    assert caso_a["id"] != caso_b["id"]


# ------------------------------------------------------------ busca, vínculos, onde estamos


def test_busca_sem_acento_por_campo_e_paginada(esc: Escritorio):
    for i in range(5):
        caderno.registrar(esc.banco, esc.eva, "contato", {"nome": f"Lúcia {i}", "papel": "perito"})
    caderno.registrar(esc.banco, esc.eva, "contato", {"nome": "Lúcia X", "papel": "testemunha"})
    assert len(ids(caderno.buscar(esc.banco, esc.ana, texto="lucia"))) == 6
    assert len(ids(caderno.buscar(esc.banco, esc.ana, filtros={"papel": "testemunha"}))) == 1
    pagina = caderno.buscar(esc.banco, esc.ana, tipo="contato", limite=4)
    assert len(pagina["itens"]) == 4 and pagina["tem_mais"]
    with pytest.raises(Invalido):
        caderno.buscar(esc.banco, esc.ana, filtros={"x') OR 1=1 --": 1})


def test_vinculo_manual_idempotente(esc: Escritorio):
    a = caderno.registrar(esc.banco, esc.bruno, "conhecimento", {"titulo": "Tese A"})
    b = caderno.registrar(esc.banco, esc.bruno, "conhecimento", {"titulo": "Tese B"})
    assert caderno.vincular(esc.banco, esc.bruno, a["id"], b["id"], "Complementa")["rotulo"] == (
        "complementa"
    )
    assert (
        "já existia"
        in caderno.vincular(esc.banco, esc.bruno, a["id"], b["id"], "complementa")["mensagem"]
    )
    with pytest.raises(Invalido):
        caderno.vincular(esc.banco, esc.bruno, a["id"], a["id"])


def test_onde_estamos_mostra_o_que_e_meu(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    caderno.registrar(
        esc.banco,
        esc.dora,
        "prazo",
        {
            "descricao": "Réplica",
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": "2038-03-01",
        },
    )
    caderno.registrar(esc.banco, esc.carla, "pedido", {"o_que": "Revisar minuta", "para": "Bruno"})
    dados = conexao.onde_estamos(esc.banco, esc.bruno)
    assert [p["titulo"] for p in dados["meus_prazos"]] == ["Prazo: Réplica"]
    assert [p["titulo"] for p in dados["pedidos_para_mim"]] == ["Revisar minuta"]
    assert [n["motivo"] for n in dados["novidades"]] == ["prazo"]


def test_toda_escrita_vira_evento(esc: Escritorio):
    esc.caso_completo()
    with db.leitura(esc.banco) as con:
        acoes = [r[0] for r in con.execute("SELECT acao FROM evento ORDER BY id")]
    assert acoes == ["registrou"] * 3


def test_banco_recusa_papel_inexistente(banco):
    with db.transacao(banco) as con, pytest.raises(sqlite3.IntegrityError):
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES ('x', 'x', 'rei', 'agora')"
        )


def test_tarefa_sem_dono_fica_com_alguem(esc: Escritorio):
    """Sem `quem`, a tarefa não aparecia na lista de ninguém (R-283)."""
    _, caso, _ = esc.caso_completo()
    r = caderno.registrar(esc.banco, esc.carla, "tarefa", {"o_que": "Levantar o alvará"})
    assert "Ficou com Carla Dias" in str(r["alertas"])
    # quem cadastra pelos outros não fica com o trabalho: vai a quem responde pelo caso
    dados = {"o_que": "Pedir a certidão", "caso": caso["id"]}
    r = caderno.registrar(esc.banco, esc.eva, "tarefa", dados)
    assert "Ficou com Bruno Costa" in str(r["alertas"])
    r = caderno.registrar(esc.banco, esc.robo, "tarefa", {"o_que": "Solta"})
    assert "Ninguém vai ver" in str(r["alertas"])
