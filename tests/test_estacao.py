from datetime import timedelta

import pytest
from test_ias import SENTENCA, ia, publicar

from prumo import assentos, central_prazos, chegou, estacao
from prumo.erros import Conflito, Invalido
from prumo.relogio import hoje


def test_triagem_na_fila(esc):
    nota = publicar(esc)

    def fila():
        return [x["id"] for x in assentos.pegar(esc.banco, esc.robo)["fila"]]

    assert nota["id"] not in fila()
    ia(esc, triagem=True)
    assert nota["id"] in fila()
    assert SENTENCA in assentos.pegar(esc.banco, esc.robo, nota["id"])["teor"]
    chegou.triar(esc.banco, esc.robo, nota["id"], "prazo", {"descricao": "Recorrer", "dias": 10})
    assert nota["id"] not in fila()
    assert (
        next(x for x in estacao.ler(esc.banco, esc.ana)["itens"] if x["id"] == nota["id"])["estado"]
        == "nova"
    )


def test_etapas_e_etiquetas(esc):
    ia(esc)

    def mesa():
        return {x["id"]: x for x in estacao.ler(esc.banco, esc.ana)["itens"]}

    antes = mesa()
    dia = hoje().isoformat()
    amanha = (hoje() + timedelta(days=1)).isoformat()
    pedido = central_prazos.Pedido(
        tipo="tarefa",
        descricao="Inicial",
        quem=esc.ana.pessoa_id,
        data=dia,
        etapas=[
            dict(
                descricao="Pesquisar",
                quem=esc.robo.pessoa_id,
                data=amanha,
                revisor=esc.bruno.pessoa_id,
            )
        ],
    )
    with pytest.raises(Invalido):
        central_prazos.executar(esc.banco, esc.bruno, pedido)
    assert antes == mesa()
    pedido.data = amanha
    with pytest.raises(Invalido, match="sob sua responsabilidade"):
        central_prazos.executar(esc.banco, esc.ana, pedido)
    pai = central_prazos.executar(esc.banco, esc.bruno, pedido)["id"]
    filho = next(x for x in mesa().values() if x["origem"] == pai)
    assert filho["revisor"] == esc.bruno.nome
    estacao.agir(
        esc.banco,
        esc.ana,
        estacao.Acao(
            id=pai, versao=mesa()[pai]["versao"], acao="etiquetas", etiquetas=[" Fiscal ", "fiscal"]
        ),
    )
    assert mesa()[pai]["etiquetas"] == ["fiscal"]
    for acao in ("adiar", "feito"):
        estacao.agir(
            esc.banco,
            esc.ana,
            estacao.Acao(
                id=pai,
                versao=mesa()[pai]["versao"],
                acao=acao,
                data=(hoje() + timedelta(days=2)).isoformat(),
            ),
        )
    assert not mesa()[pai]["aberto"]


def test_modelo_pessoal_entre_aparelhos(esc):
    ia(esc)
    m = estacao.Modelo(
        nome="Contestação",
        quem=esc.bruno.pessoa_id,
        min=90,
        judicial=True,
        etapas=[
            estacao.Passo(
                nome="Pesquisar", quem=esc.robo.pessoa_id, min=30, revisor=esc.ana.pessoa_id
            )
        ],
    )
    salvar = estacao.Acao(acao="salvar_modelo", id=m.nome, versao=0, modelo=m)
    with pytest.raises(Invalido, match="responsáveis"):
        estacao.agir(esc.banco, esc.ana, salvar)
    esperado = estacao.agir(esc.banco, esc.bruno, salvar)
    assert esperado == {"versao": 1, "modelos": [m.model_dump()]}
    assert estacao.ler(esc.banco, esc.bruno)["colecao"] == esperado
    assert estacao.ler(esc.banco, esc.ana)["colecao"]["modelos"] == []
    with pytest.raises(Conflito):
        estacao.agir(esc.banco, esc.bruno, salvar)
    salvar.versao = 1
    m.min = 100
    assert estacao.agir(esc.banco, esc.bruno, salvar)["modelos"] == [m.model_dump()]
    apagar = estacao.Acao(acao="excluir_modelo", id=m.nome, versao=2)
    assert estacao.agir(esc.banco, esc.bruno, apagar) == {"versao": 3, "modelos": []}
    with pytest.raises(Conflito):
        estacao.agir(esc.banco, esc.bruno, salvar)


def test_modelo_nao_guarda_processos_ou_datas(esc):
    from pydantic import ValidationError

    for campo in ("processo", "cliente", "data", "origem"):
        with pytest.raises(ValidationError):
            estacao.Modelo(nome="Inicial", quem=esc.ana.pessoa_id, min=90, **{campo: "privado"})


def test_primeira_proposta_preservada(esc):
    from prumo.relogio import registrando_em

    ia(esc, triagem=True)
    with registrando_em(hoje() - timedelta(days=2)):
        nota = publicar(esc)

    def item():
        return next(n for n in estacao.ler(esc.banco, esc.ana)["itens"] if n["id"] == nota["id"])

    with registrando_em(hoje() - timedelta(days=1)):
        assert item()["espera_min"] == 1440
        assert item()["resposta_min"] is None
        fila = assentos.pegar(esc.banco, esc.robo)["fila"]
        assert next(n for n in fila if n["id"] == nota["id"])["desde_entrada_min"] == 1440
        chegou.triar(
            esc.banco, esc.robo, nota["id"], "prazo", {"descricao": "Recorrer", "dias": 10}
        )
    with registrando_em(hoje()):
        chegou.triar(
            esc.banco, esc.robo, nota["id"], "prazo", {"descricao": "Recorrer", "dias": 15}
        )
        assert item()["resposta_min"] == 1440
        assert item()["primeira_ia"] == esc.robo.nome
        assert item()["espera_min"] is None
        chegou.triar(esc.banco, esc.ana, nota["id"], "ciencia", {}, "Ciente.")
        assert item()["resposta_min"] == 1440


def test_prazo_de_processo_e_etapas_no_historico(esc):
    cliente, caso, processo = esc.caso_completo()
    dia = hoje().isoformat()
    pedido = central_prazos.Pedido(
        tipo="tarefa",
        descricao="Organizar",
        quem=esc.bruno.pessoa_id,
        data=dia,
        processo=processo["id"],
        etapas=[dict(descricao="Pesquisar", quem=esc.robo.pessoa_id, data=dia)],
    )
    pai = central_prazos.executar(esc.banco, esc.bruno, pedido)["id"]
    itens = estacao.ler(esc.banco, esc.bruno)["itens"]
    ligados = [n for n in itens if n["id"] == pai or n["origem"] == pai]
    assert len(ligados) == 2
    for n in ligados:
        assert n["processo"] == processo["id"]
        assert n["cliente"] == cliente["id"]
        assert n["caso"] == caso["id"]
    pedido.cliente = cliente["id"]
    with pytest.raises(Invalido, match="um vínculo"):
        central_prazos.executar(esc.banco, esc.bruno, pedido)


def test_cliente_sem_processo(esc):
    from prumo import caderno

    cliente = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Clara da Silva"})
    dia = hoje().isoformat()
    pedido = central_prazos.Pedido(
        tipo="tarefa",
        descricao="Consulta",
        quem=esc.bruno.pessoa_id,
        data=dia,
        cliente=cliente["id"],
        etapas=[dict(descricao="Reunir documentos", quem=esc.bruno.pessoa_id, data=dia)],
    )
    central_prazos.executar(esc.banco, esc.bruno, pedido)
    tarefas = [x for x in estacao.ler(esc.banco, esc.ana)["itens"] if x["tipo"] == "tarefa"]
    assert len(tarefas) == 2
    assert all(n["cliente"] == cliente["id"] and not n["caso"] for n in tarefas)


def test_sigilo_nao_se_perde_ao_escolher_cliente(esc):
    cliente, _, processo = esc.caso_completo(sigiloso=True)
    pedido = central_prazos.Pedido(
        tipo="tarefa",
        descricao="Pesquisar",
        quem=esc.robo.pessoa_id,
        data=hoje().isoformat(),
        cliente=cliente["id"],
    )
    with pytest.raises(Invalido, match="assunto ou processo"):
        central_prazos.executar(esc.banco, esc.bruno, pedido)
    pedido.cliente = ""
    pedido.processo = processo["id"]
    with pytest.raises(Invalido, match="não enxergaria"):
        central_prazos.executar(esc.banco, esc.bruno, pedido)


def test_previsao_do_cadastro(esc):
    from prumo import caderno

    b, a = esc.banco, esc.ana
    for dias in (0, 6, 7):
        caderno.registrar(
            b,
            a,
            "tarefa",
            dict(
                o_que=f"Conferir {dias}",
                quem=esc.bruno.pessoa_id,
                ate_quando=(hoje() + timedelta(days=dias)).isoformat(),
                duracao_min=45,
            ),
        )
    mesa = estacao.ler(b, a)
    assert mesa["fim_carga"] == (hoje() + timedelta(days=6)).isoformat()
    equipe = {p["id"]: p for p in mesa["equipe"]}
    assert equipe[esc.bruno.pessoa_id]["carga"] == dict(hoje=45, semana=90, fora="")
    assert all("carga" not in p for p in equipe.values() if p["papel"] == "agente")


def test_decisoes_pessoais_acompanham_caixa(tmp_path):
    from prumo import db, modelo, trabalho

    banco = tmp_path / "modelo.db"
    equipe = modelo.popular(banco)
    for nome in ("nailton", "francisco", "adelia"):
        pessoa = equipe[nome]
        with db.leitura(banco) as con:
            caixa = trabalho.para_conferir(con, pessoa, 100)
        esperado = {
            x.get("trabalho_id", x["id"]) for x in caixa if x["tipo"] in ("documento", "prazo")
        }
        decisoes = {n["id"] for n in estacao.ler(banco, pessoa)["itens"] if n["decisao"]}
        assert decisoes == esperado
        if nome == "nailton":
            assert decisoes
