"""Ensaio reproduzível de um expediente. Bancos temporários, sem IA ou tribunal externos."""

from collections import Counter
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from prumo import caderno, conexao, db, estacao, modelo, pessoas, trabalho, views
from prumo.config import Config
from prumo.main import criar_app
from prumo.relogio import hoje


@pytest.mark.parametrize("solo", [True, False], ids=["solo", "equipe"])
@pytest.mark.parametrize("corrigir", [False, True], ids=["direto", "correcao"])
def test_expediente(tmp_path, solo, corrigir):
    banco = tmp_path / "ensaio.db"
    equipe = modelo.popular(banco, solo=solo)
    socio = equipe["nailton"]
    advogado = equipe.get("francisco", socio)
    controle = equipe.get("adelia", socio)
    mesa = estacao.ler(banco, socio)
    agentes = {p["nome"]: p["id"] for p in mesa["equipe"] if p["papel"] == "agente"}
    (pub,) = [n for n in mesa["itens"] if n["tipo"] == "publicacao" and n["sugestao"]]
    etapas = ["Atlas", "Lívia"]

    def dia(n):
        return (hoje() + timedelta(days=n)).isoformat()

    pedido = dict(
        tipo="prazo",
        descricao="Manifestar-se sobre os documentos",
        origem=pub["id"],
        processo=pub["processo"],
        quem=advogado.pessoa_id,
        data=dia(15),
        etapas=[
            dict(descricao=acao, quem=agentes[nome], data=dia(dias), revisor=advogado.pessoa_id)
            for nome, acao, dias in [
                ("Atlas", "Pesquisar fundamentos", 5),
                ("Lívia", "Preparar manifestação", 10),
            ]
        ],
    )

    def acesso(ident):
        return {"Authorization": "Bearer " + pessoas.criar_token(banco, ident)}

    def campos(i):
        return caderno.ler(banco, socio, i)["campos"]

    acoes = Counter()
    recibos = set()
    with TestClient(criar_app(Config(banco=banco))) as api:

        def enviar(rota, **kwargs):
            r = api.post(rota, **kwargs)
            assert r.status_code == 200, r.text
            return r.json()

        def conferir(pessoa, item, certo=True):
            base = views.gerar(banco, pessoa, "caixa")["caminho"].removesuffix("/caixa")
            enviar(
                base + "/conferir",
                json=dict(id=item, certo=certo, motivo="" if certo else "Identifique o anexo."),
            )
            acoes[pessoa.nome] += 1

        h = {**acesso(socio.pessoa_id), "Idempotency-Key": "expediente"}
        lote = enviar("/v1/prazos", headers=h, json=pedido)
        acoes[socio.nome] += 1
        repetido = enviar("/v1/prazos", headers=h, json=pedido)
        prazo = lote["id"]
        assert repetido == dict(id=prazo, etapas=lote["etapas"])
        antes = campos(prazo)
        assert antes["data_fatal"] == pedido["data"]
        assert "Data fatal informada no cadastro" in antes["a_validar"]
        assert "Contei 5 dias" not in antes["a_validar"]
        assert antes["situacao"] == "cadastrado"
        conferir(controle, prazo)
        for nome, item in zip(etapas, lote["etapas"], strict=True):
            token = acesso(agentes[nome])
            rota = f"/v1/trabalhos/{item}"

            def na_fila(token=token, item=item):
                fila = api.get("/v1/fila", headers=token).json()["fila"]
                return item in {x["id"] for x in fila}

            rodadas = 2 if corrigir and nome == "Lívia" else 1
            for rodada in range(1, rodadas + 1):
                assert na_fila()
                inicio = enviar(rota + "/assumir", headers=token)
                texto = "Analisar os documentos do contrato."
                if rodada == 2:
                    assert inicio["acao"] == "corrigir"
                    assert "Identifique o anexo" in inicio["passo"]
                    texto = "Analisar o contrato de fornecimento do anexo 1."
                dados = dict(versao=inicio["versao"], texto=f"# Trabalho de {nome}\n\n{texto}")
                headers = {**token, "Idempotency-Key": f"{nome[0]}-{rodada}"}
                r = enviar(rota + "/minutas", headers=headers, json=dados)
                assert enviar(rota + "/minutas", headers=headers, json=dados) == r
                assert not na_fila()
                revisoes = conexao.onde_estamos(banco, advogado)["para_conferir"]
                assert r["id"] in {doc["id"] for doc in revisoes}
                recibos.add(r["id"])
                conferir(advogado, r["id"], rodada == rodadas)
            assert campos(item)["situacao"] == "feito"
            with db.leitura(banco) as con:
                assert len(trabalho.entregas_de(con, socio, item, "entrega")) == rodadas
    itens = estacao.ler(banco, socio)["itens"]
    assert [x["id"] for x in itens if x["origem"] == pub["id"] and x["tipo"] == "prazo"] == [prazo]
    assert {x["id"] for x in itens if x["origem"] == prazo and x["tipo"] == "tarefa"} == set(
        lote["etapas"]
    )
    assert campos(prazo)["situacao"] == "conferido"
    assert len(recibos) == 2 + int(corrigir)
    esperado = (
        {socio.nome: 4 + int(corrigir)}
        if solo
        else {socio.nome: 1, controle.nome: 1, advogado.nome: 2 + int(corrigir)}
    )
    assert dict(acoes) == esperado
    print("Ações por perfil", dict(acoes), "Documentos", len(recibos))
