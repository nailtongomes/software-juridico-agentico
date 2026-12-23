"""O primeiro dia: possíveis clientes, links, lista de processos, a equipe inteira e o e-mail.

Issues 24, 25 e 33 (R-212 a R-217). Todos os dados são inventados.
"""

import json
from pathlib import Path

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_importacao import arq, cnj
from test_importacao import do_tipo as resumos
from test_mcp import servir, texto

from pauta import (
    achados,
    avisos,
    caderno,
    captura,
    chegou,
    conexao,
    contexto,
    convites,
    db,
    diario,
    documentos,
    guia,
    ias,
    importacao,
    markdown,
    remessas,
    views,
    wiki,
)
from pauta.config import Config
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from pauta.main import criar_app

CAIXA = "documentos@limaadvogados.com.br"
MARIA = "maria@exemplo.com"
DRIVE = "https://drive.google.com/drive/folders/"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-10")


@pytest.fixture
def fechado(esc: Escritorio) -> Escritorio:
    """Cada um vê só o que é seu, como num escritório novo."""
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0")
    return esc


@pytest.fixture
def web(esc: Escritorio):
    cfg = Config(banco=esc.banco, escritorio="Lima Advogados", url_publica="http://localhost:8000")
    with TestClient(criar_app(cfg), base_url="http://localhost:8000") as c:
        yield c


def ve(esc: Escritorio, quem, nota: str) -> bool:
    with db.leitura(esc.banco) as con:
        return avisos.enxerga(con, quem.pessoa_id, nota)


def campos(esc: Escritorio, nota: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota)["campos"]


def do_tipo(esc: Escritorio, tipo: str) -> dict[str, dict]:
    itens = resumos(esc, tipo).values()
    inteiros = [{**campos(esc, x["id"]), "titulo": x["titulo"]} for x in itens]
    return {x["titulo"]: x for x in inteiros}


def lead(esc: Escritorio, quem=None, **c) -> str:
    dados = {"nome": "Rita Alves", "contato": "84 99999-1111, rita@exemplo.com"}
    return conexao.registrar(esc.banco, quem or esc.eva, "lead", campos={**dados, **c})["id"]


def caso_da_maria(esc: Escritorio, titulo: str = "Pensão", quem=None, **c) -> tuple[str, str]:
    quem = quem or esc.bruno
    cli = caderno.registrar(esc.banco, quem, "cliente", {"nome": "Maria Souza", "email": MARIA})
    dados = {"titulo": titulo, "cliente": cli["id"], "responsavel": quem.pessoa_id}
    dados["controlador"] = esc.dora.pessoa_id
    return cli["id"], caderno.registrar(esc.banco, quem, "caso", {**dados, **c})["id"]


def codigo(esc: Escritorio, nota: str) -> str:
    return caderno.ler(esc.banco, esc.ana, nota)["codigo"]


def email(esc: Escritorio, quem=None, **c) -> dict:
    dados = {
        "resumo": "Manda o RG",
        "remetente": f"Maria Souza <{MARIA}>",
        "arquivos": [{"nome": "RG.pdf", "link": DRIVE + "rg"}],
    }
    return conexao.registrar(esc.banco, quem or esc.eva, "chegada", campos={**dados, **c})


# ---------------------------------------------------------------- 24: possíveis clientes


def test_cada_um_ve_os_possiveis_clientes_em_que_esta(fechado):
    esc = fechado
    i = lead(esc, responsavel="Bruno Costa", participantes=["Caio Nunes"])
    assert ve(esc, esc.bruno, i) and ve(esc, esc.caio, i)
    assert ve(esc, esc.ana, i) and ve(esc, esc.eva, i)
    assert not ve(esc, esc.carla, i) and not ve(esc, esc.robo, i)
    # quem entra na conversa passa a ver, e fica sabendo
    caderno.atualizar(esc.banco, esc.bruno, i, 1, {"participantes": ["Carla Dias"]})
    assert ve(esc, esc.carla, i) and not ve(esc, esc.caio, i)
    frases = [x["frase"] for x in conexao.onde_estamos(esc.banco, esc.carla)["novidades"]]
    assert any("possível cliente" in f for f in frases)
    # o arquivo e o comentário seguem a conversa
    doc = {"arquivo": "Proposta", "link": DRIVE + "p", "lead": i}
    d = caderno.registrar(esc.banco, esc.bruno, "documento", doc)["id"]
    com = {"sobre": i}
    c = caderno.registrar(esc.banco, esc.bruno, "comentario", com, corpo_md="ligar")["id"]
    for nota in (d, c):
        assert ve(esc, esc.carla, nota) and not ve(esc, esc.caio, nota)
    assert len(caderno.buscar(esc.banco, esc.caio, tipo="lead")["itens"]) == 0


def test_quem_fechou_leva_a_origem_e_quem_acompanhava(fechado):
    esc = fechado
    i = lead(esc, responsavel="Bruno Costa", participantes=["Carla Dias"], canal="indicacao")
    doc = {"arquivo": "RG", "link": DRIVE + "rg", "lead": i}
    d = caderno.registrar(esc.banco, esc.bruno, "documento", doc)["id"]
    novo = {"nome": "Rita Alves", "lead_origem": "Rita Alves"}
    cli = conexao.registrar(esc.banco, esc.bruno, "cliente", campos=novo)["id"]
    c = campos(esc, cli)
    assert c["lead_origem"] == i and c["email"] == "rita@exemplo.com"
    assert c["telefone"] == "84 99999-1111" and c["responsavel"] == esc.bruno.pessoa_id
    assert campos(esc, i)["etapa"] == "virou_cliente" and campos(esc, d)["cliente"] == cli
    caso = conexao.registrar(
        esc.banco, esc.bruno, "caso", campos={"titulo": "Divórcio", "cliente": cli}
    )["id"]
    c = campos(esc, caso)
    assert c["lead_origem"] == i and c["participantes"] == [esc.carla.pessoa_id]
    assert ve(esc, esc.carla, caso) and not ve(esc, esc.caio, caso)
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso))
    assert "veio de: indicação" in dito and codigo(esc, caso) in dito
    # ao cliente, nada disso; e o segundo caso não herda a conversa do primeiro
    para = contexto.contexto(esc.banco, esc.bruno, caso, "cliente")
    assert "veio de" not in markdown.contexto(para)
    outro = {"titulo": "Inventário", "cliente": cli}
    assert "lead_origem" not in campos(
        esc, conexao.registrar(esc.banco, esc.bruno, "caso", campos=outro)["id"]
    )


def test_caso_sigiloso_nao_puxa_quem_acompanhava(fechado):
    esc = fechado
    i = lead(esc, responsavel="Bruno Costa", participantes=["Carla Dias"])
    cli = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Rita", "lead_origem": i})
    dados = {"titulo": "Sigilo", "cliente": cli["id"], "sigiloso": True}
    r = conexao.registrar(esc.banco, esc.bruno, "caso", campos=dados)
    assert not ve(esc, esc.carla, r["id"])
    assert any("sigiloso" in a for a in r["alertas"])


PROPOSTAS = """Nome;Telefone;E-mail;Origem;Etapa;Interesse;Responsável;Participantes
Rita Alves;84 99999-1111;rita@exemplo.com;Indicação do Dr. Paulo;Proposta enviada;;Bruno;Carla Dias
Otto Reis;84 98888-2222;;Instagram;Novo;Trabalhista;;
Rita Alves;84 99999-1111;;Site;Novo;;Bruno Costa;
;84 97777-0000;;Site;Novo;;;
"""


def test_planilha_de_possiveis_clientes(fechado):
    esc = fechado
    d = importacao.trazer(esc.banco, esc.ana, "Planilha da Eva", arq(PROPOSTAS, "propostas.csv"))
    assert d["assunto"] == "leads" and not d["faltam"]
    r = d["resultado"]
    assert (r["entram"], r["repetidas"], r["fora"]) == (2, 1, 1)
    assert any("Sem responsável" in a["texto"] for a in r["alertas"])
    assert "rita@exemplo" not in markdown.importacao(d)  # contato não vai para a conversa
    assert "possíveis clientes novos" in importacao.gravar(esc.banco, esc.ana, d["id"])["mensagem"]
    rita = do_tipo(esc, "lead")["Rita Alves"]
    assert rita["etapa"] == "proposta_enviada" and rita["canal"] == "indicacao"
    assert rita["contato"] == "84 99999-1111, rita@exemplo.com"
    achados_ = caderno.buscar(esc.banco, esc.carla, tipo="lead")["itens"]
    assert [x["titulo"] for x in achados_] == ["Rita Alves"]
    assert "Dr. Paulo" in caderno.ler(esc.banco, esc.ana, achados_[0]["id"])["corpo_md"]
    # de novo, não duplica; e dá para desfazer
    d2 = importacao.trazer(esc.banco, esc.ana, "Planilha da Eva", arq(PROPOSTAS, "propostas.csv"))
    assert d2["resultado"]["tipos"]["lead"]["novos"] == 0
    assert importacao.desfazer(esc.banco, esc.ana, d["id"])["voltaram"] == 2


def test_o_guia_lembra_dos_possiveis_clientes():
    dito = " ".join(guia.como("carteira").split())
    assert "possíveis clientes e propostas em aberto" in dito and "`lead_origem`" in dito
    assert "de cada advogado que divide a carteira" in " ".join(guia.como("publicacoes").split())


# ---------------------------------------------------------------- 25: links


def planilha_com_links() -> str:
    return f"""Pasta;Nº do Processo;Cliente;Pasta do cliente;Contrato;Advogado
{DRIVE}caso1;{cnj(1)};Maria Souza;{DRIVE}maria;https://drive.google.com/c1;Bruno Costa
{DRIVE}caso2;{cnj(2)};Maria Souza;{DRIVE}maria;https://drive.google.com/c1;Bruno Costa
P-33;{cnj(3)};Otto Reis;na gaveta;;Carla Dias
"""


def test_link_na_coluna_pasta_e_link_e_nao_codigo(esc: Escritorio):
    d = importacao.trazer(esc.banco, esc.ana, "Velho", arq(planilha_com_links()))
    mapa = {c["nome"]: c["destino"] for c in d["colunas"]}
    assert mapa["Pasta"] == "caso.pasta" and mapa["Pasta do cliente"] == "cliente.pasta"
    assert mapa["Contrato"] == "contrato.link"
    r = d["resultado"]
    assert r["entram"] == 3 and r["tipos"]["contrato"]["novos"] == 1
    assert any("a assinar" in a["texto"] for a in r["alertas"])
    importacao.ajustar(esc.banco, esc.ana, d["id"], ajustes={"contratos_assinados": "sim"})
    importacao.gravar(esc.banco, esc.ana, d["id"])
    casos = do_tipo(esc, "caso").values()
    assert {c.get("pasta") for c in casos} == {f"{DRIVE}caso1", f"{DRIVE}caso2", None}
    assert do_tipo(esc, "cliente")["Maria Souza"]["pasta"] == f"{DRIVE}maria"
    (contrato,) = do_tipo(esc, "contrato").values()
    assert contrato["link"] == "https://drive.google.com/c1" and len(contrato["casos"]) == 2
    assert contrato["situacao"] == "assinado"
    otto = next(
        x
        for x in caderno.buscar(esc.banco, esc.ana, tipo="processo")["itens"]
        if x["titulo"] == cnj(3)
    )
    # "P-33" não é endereço: fica anotado, não some
    assert "P-33" in caderno.ler(esc.banco, esc.ana, otto["id"])["corpo_md"]
    # o mesmo arquivo de novo não duplica o contrato
    d2 = importacao.trazer(esc.banco, esc.ana, "Velho", arq(planilha_com_links()))
    assert d2["resultado"]["tipos"]["contrato"] == {"novos": 0, "mudam": 0, "iguais": 1}
    # e desfazer leva junto o contrato que cobria os dois casos
    r = importacao.desfazer(esc.banco, esc.ana, d["id"])
    assert r["ficaram"] == 0 and not do_tipo(esc, "contrato")


def test_coluna_de_codigo_com_um_link_no_meio(esc: Escritorio):
    linhas = "Pasta;Processo;Cliente;Advogado\n" + "".join(
        f"{p};{cnj(n)};Cliente {n};Bruno Costa\n"
        for n, p in ((1, "P1"), (2, "P2"), (3, DRIVE + "x"))
    )
    d = importacao.trazer(esc.banco, esc.ana, "Velho", arq(linhas))
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert [c["pasta"] for c in do_tipo(esc, "caso").values() if "pasta" in c] == [DRIVE + "x"]
    with db.leitura(esc.banco) as con:
        externos = [x["externo"] for x in con.execute("SELECT externo FROM nota_externa")]
    assert not any("https" in (x or "") for x in externos)


def test_link_do_cliente_na_planilha_de_clientes(esc: Escritorio):
    linhas = f"Nome;Link do contrato;Drive\nMaria Souza;https://x.com/c;{DRIVE}m\n"
    d = importacao.trazer(esc.banco, esc.ana, "Velho", arq(linhas, "clientes.csv"))
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert do_tipo(esc, "cliente")["Maria Souza"]["pasta"] == f"{DRIVE}m"
    (contrato,) = do_tipo(esc, "contrato").values()
    assert contrato["abrange"] == "carteira" and contrato["situacao"] == "a_assinar"


# ---------------------------------------------------------------- 25: lista colada


def test_lista_de_processos_aponta_os_errados_e_so_grava_com_ok(esc: Escritorio):
    errado = cnj(5)[:8] + ("11" if cnj(5)[8:10] != "11" else "12") + cnj(5)[10:]
    sem_mascara = "".join(c for c in cnj(2) if c.isdigit())
    lista = f"{cnj(1)}\n{sem_mascara} - Otto Reis\n\n{errado}\n{cnj(1)}\n12345\n"
    d = importacao.transcrever(esc.banco, esc.ana, "", lista)
    r = d["resultado"]
    assert do_tipo(esc, "processo") == {}
    motivos = {m["motivo"]: m for m in r["motivos"]}
    assert motivos["Número de processo errado"]["linhas"] == [4]
    assert motivos["Número de processo errado"]["quais"] == [errado]
    assert motivos["Não parece número de processo"]["quais"] == ["12345"]
    assert [x["numero"] for x in r["sem_cliente"]] == [cnj(1)] and r["entram"] == 0
    assert r["linhas_repetidas"] == [5]  # o repetido não vira a mesma pergunta duas vezes
    d = importacao.ajustar(
        esc.banco, esc.ana, d["id"], ajustes={"clientes": {cnj(1): "Maria"}, "responsavel": "Bruno"}
    )
    r = d["resultado"]
    assert (r["entram"], r["repetidas"], r["linhas_repetidas"]) == (2, 1, [5])
    assert do_tipo(esc, "processo") == {}  # ainda é só a conferência
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert set(do_tipo(esc, "processo")) == {cnj(1), cnj(2)}
    assert set(do_tipo(esc, "cliente")) == {"Maria", "Otto Reis"}
    with db.leitura(esc.banco) as con:  # o nome do cliente não sobra na área de espera
        assert "Maria" not in con.execute("SELECT ajustes FROM importacao").fetchone()[0]


def test_lista_toda_do_mesmo_cliente_e_o_que_ja_esta_no_pauta(esc: Escritorio):
    d = importacao.colar(esc.banco, esc.ana, f"{cnj(1)}\n{cnj(2)}")
    ajustes = {"cliente": "Padaria Sol", "responsavel": "Bruno"}
    d = importacao.ajustar(esc.banco, esc.ana, d["id"], ajustes=ajustes)
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert list(do_tipo(esc, "cliente")) == ["Padaria Sol"]
    de_novo = importacao.colar(esc.banco, esc.ana, f"{cnj(1)}\n{cnj(3)}")
    r = de_novo["resultado"]
    assert r["tipos"]["processo"]["iguais"] == 1
    assert "cliente" not in de_novo["ajustes"]  # o cliente de uma lista não vaza para a outra
    assert [x["numero"] for x in r["sem_cliente"]] == [cnj(3)]


def test_tabela_com_cabecalho_nao_vira_lista(esc: Escritorio):
    d = importacao.transcrever(
        esc.banco, esc.ana, "Print", f"Processo;Cliente;Advogado\n{cnj(1)};Maria;Bruno Costa\n"
    )
    assert d["arquivo"] == importacao.TRANSCRITO and d["resultado"]["entram"] == 1


def test_lista_pela_tela(esc: Escritorio, web: TestClient):
    link = views.gerar(esc.banco, esc.ana, "importacao")["caminho"].rsplit("/importar", 1)[0]
    r = web.post(f"{link}/importar/lista", json={"texto": f"{cnj(1)}\nabc"})
    assert r.status_code == 200, r.text
    html = web.get(r.json()["ir"]).text
    assert "De quem é este processo?" in html and "Não parece número de processo" in html
    assert 'name="' + cnj(1) in html
    r = web.post(r.json()["ir"] + "/ajustar", json={"ajustes": {"clientes": {cnj(1): "Maria"}}})
    assert r.status_code == 200
    assert web.post(f"{link}/importar/lista", json={"texto": " "}).status_code == 422
    with pytest.raises(SemPermissao):
        importacao.colar(esc.banco, esc.bruno, cnj(1))


# ---------------------------------------------------------------- 25: várias OABs numa carteira


def publicado(numero: str, oabs: list[tuple[str, str]], dia: str = "2026-03-02", n: int = 1):
    return {
        "id": n,
        "data_disponibilizacao": dia,
        "siglaTribunal": "TJRN",
        "nomeOrgao": "1ª Vara de Família",
        "nomeClasse": "Alimentos",
        "numero_processo": "".join(c for c in numero if c.isdigit()),
        "numeroprocessocommascara": numero,
        "texto": "Intime-se.",
        "destinatarios": [{"nome": "MARIA SOUZA", "polo": "A"}],
        "destinatarioadvogados": [
            {"advogado": {"nome": "X", "numero_oab": num, "uf_oab": uf}} for uf, num in oabs
        ],
    }


def test_duas_oabs_uma_carteira_so(fechado):
    esc = fechado
    with db.transacao(esc.banco) as con:
        for quem, oab in ((esc.bruno, "RN 2002"), (esc.carla, "RN 3003")):
            con.execute("UPDATE pessoa SET oab = ? WHERE id = ?", (oab, quem.pessoa_id))
    r = captura.pedir_historico(esc.banco, esc.ana)
    assert sorted(r["novas"]) == ["RN 2002", "RN 3003"]
    ambos = [("RN", "2002"), ("RN", "3003")]
    # o mesmo processo sai no histórico de um e no do outro
    captura._guardar_historico(
        esc.banco,
        "RN 2002",
        "2026-01-01",
        [publicado(cnj(1), ambos[:1]), publicado(cnj(2), ambos[:1], n=2)],
    )
    captura._guardar_historico(
        esc.banco, "RN 3003", "2026-01-01", [publicado(cnj(1), ambos[1:], "2026-03-05", n=3)]
    )
    d = captura.trazer_processos(esc.banco, esc.ana)
    assert d["resultado"]["linhas"] == 2
    assert any("mais de um advogado da equipe" in a for a in d["avisos"])
    importacao.gravar(esc.banco, esc.ana, d["id"])
    casos = {c["titulo"]: c for c in do_tipo(esc, "caso").values()}
    juntos = [c for c in casos.values() if c.get("participantes")]
    assert len(casos) == 2 and len(juntos) == 1
    assert juntos[0]["responsavel"] == esc.carla.pessoa_id  # teve a publicação mais recente
    assert juntos[0]["participantes"] == [esc.bruno.pessoa_id]
    assert len(caderno.buscar(esc.banco, esc.bruno, tipo="caso")["itens"]) == 2
    assert len(caderno.buscar(esc.banco, esc.carla, tipo="caso")["itens"]) == 1


def test_a_lista_colada_usa_o_que_o_diario_ja_disse(esc: Escritorio):
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 2002' WHERE id = ?", (esc.bruno.pessoa_id,))
        p = diario.processo_do_item(publicado(cnj(1), [("RN", "2002")]), {"RN 2002"})
        achados.anotar(con, {**p, "oab": "RN 2002"})
    d = importacao.colar(esc.banco, esc.ana, cnj(1))
    assert d["resultado"]["entram"] == 1
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert list(do_tipo(esc, "cliente")) == ["MARIA SOUZA"]
    (caso,) = do_tipo(esc, "caso").values()
    assert caso["responsavel"] == esc.bruno.pessoa_id


# ---------------------------------------------------------------- 25: convites de uma vez


def test_convites_de_uma_vez_um_link_para_cada_pessoa(esc: Escritorio, web: TestClient):
    with db.transacao(esc.banco) as con:
        con.execute("DELETE FROM token WHERE pessoa_id != ?", (esc.dora.pessoa_id,))
    antes = convites.convidar(esc.banco, esc.ana, "Caio")["url"].rsplit("/", 1)[1]
    equipe = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    assert "convites de uma vez" in web.get(equipe).text
    r = web.post(f"{equipe}/convidar-todos").json()
    nomes = [c["nome"] for c in r["convites"]]
    # a sócia que convida, quem já conectou, quem já tem convite e a IA ficam de fora
    assert sorted(nomes) == ["Bruno Costa", "Carla Dias", "Eva Rocha"]
    for c in r["convites"]:
        ator, _ = views.abrir(esc.banco, c["url"].rsplit("/", 1)[1], "convite")
        assert ator.nome == c["nome"]
        assert ator.papel == ("secretaria" if c["nome"] == "Eva Rocha" else "advogado")
    assert views.abrir(esc.banco, antes, "convite")[0].nome == "Caio Nunes"  # segue valendo
    assert web.post(f"{equipe}/convidar-todos").json()["convites"] == []
    with pytest.raises(SemPermissao):
        convites.convidar_todos(esc.banco, esc.bruno)


# ---------------------------------------------------------------- 33: código e pedido ao cliente


def test_codigo_curto_unico_e_que_nao_volta(esc: Escritorio):
    _, um = caso_da_maria(esc)
    outro = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {"titulo": "Outro", "cliente": "Maria Souza", "controlador": "Dora"},
    )["id"]
    assert (codigo(esc, um), codigo(esc, outro)) == ("CASO-1", "CASO-2")
    assert codigo(esc, lead(esc)) == "LEAD-1"
    # serve como nome em qualquer lugar
    assert contexto.contexto(esc.banco, esc.bruno, "caso 2")["caso"]["titulo"] == "Outro"
    # juntou os dois: o código do que saiu responde pelo que ficou
    from pauta import arrumacao

    r = arrumacao.propor(esc.banco, esc.ana, juntar=[[um, outro]])
    arrumacao.fazer(esc.banco, esc.ana, r["id"])
    ok = email(esc, assunto="Re: CASO-2")
    assert ok["situacao"] == "guardada" and campos(esc, ok["id"])["caso"] == um


def test_quem_ja_usava_ganha_codigo(tmp_path: Path, monkeypatch):
    banco = tmp_path / "antigo.db"
    todas = db._migracoes()
    monkeypatch.setattr(db, "_migracoes", lambda: [m for m in todas if m[0] < 18])
    db.migrar(banco)
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES ('p', 'P', 'socio', '')"
        )
        for i, tipo in enumerate(("caso", "cliente", "caso", "lead")):
            con.execute(
                "INSERT INTO nota (id, tipo, titulo, corpo_md, campos_json, dono_id, visibilidade, "
                "origem, versao, criada_em, atualizada_em) VALUES (?, ?, 't', '', '{}', 'p', "
                "'escritorio', '', 1, ?, '')",
                (f"n{i}", tipo, f"2026-01-0{i + 1}"),
            )
    monkeypatch.undo()
    db.migrar(banco)
    with db.leitura(banco) as con:
        x = con.execute("SELECT tipo, numero, nota_id FROM codigo_curto ORDER BY 1, 2").fetchall()
    assert [tuple(y) for y in x] == [("caso", 1, "n0"), ("caso", 2, "n2"), ("lead", 1, "n3")]


def test_pedido_ao_cliente_com_mailto(esc: Escritorio, web: TestClient):
    _, caso = caso_da_maria(esc)
    r = documentos.link_de_envio(
        esc.banco, esc.bruno, caso, "RG", url_publica="http://localhost:8000"
    )
    assert "email" not in r and "e-mail" in r["alertas"][0]
    equipe = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    assert web.post(f"{equipe}/email", json={"email": "sem arroba"}).status_code == 422
    assert web.post(f"{equipe}/email", json={"email": CAIXA}).status_code == 200
    assert CAIXA in web.get(equipe).text
    # o link que já foi enviado passa a mostrar o e-mail
    html = web.get(r["caminho"]).text
    assert f"mailto:{CAIXA}?subject=CASO-1%20-%20Documentos" in html
    r = documentos.link_de_envio(esc.banco, esc.bruno, "Maria Souza", "RG")
    assert r["email"]["assunto"] == "CASO-1 - Documentos" and "CASO-1" in r["mensagem"]
    i = lead(esc, responsavel="Bruno")
    r = documentos.link_de_envio(esc.banco, esc.eva, "Rita Alves", "procuração")
    assert r["email"]["codigo"] == "LEAD-1"
    assert "Rita Alves" in web.get(r["caminho"]).text
    web.post(r["caminho"], data={"nome": "Rita", "o_que": "RG"})
    (d,) = caderno.buscar(esc.banco, esc.bruno, tipo="documento")["itens"]
    assert campos(esc, d["id"])["lead"] == i
    # a página de notícias é só de quem já é cliente
    with pytest.raises(NaoEncontrado):
        views.gerar(esc.banco, esc.eva, "cliente", {"cliente": "Rita Alves"})


def test_email_da_casa_nao_e_o_padrao_de_pastas(esc: Escritorio):
    remessas.guardar_email(esc.banco, esc.ana, CAIXA)
    from pauta import escritorio, organizacao

    with db.leitura(esc.banco) as con:
        assert organizacao.da_casa(con, esc.bruno) is None
        pastas = next(e for e in escritorio.etapas(con, esc.ana) if e["id"] == "pastas")
        assert not pastas["pronta"]
        assert not avisos.novos(con, esc.bruno)
        casa = con.execute("SELECT id, versao FROM nota WHERE tipo = 'organizacao'").fetchone()
    padrao = {"pasta": "{cliente}", "arquivo": "{data} {peca}"}
    caderno.atualizar(esc.banco, esc.ana, casa["id"], casa["versao"], padrao)
    with db.leitura(esc.banco) as con:
        assert organizacao.da_casa(con, esc.bruno) and avisos.novos(con, esc.bruno)
        assert organizacao.email_documentos(con) == CAIXA
    with pytest.raises(SemPermissao):
        remessas.guardar_email(esc.banco, esc.eva, CAIXA)
    with pytest.raises(Invalido):
        caderno.atualizar(esc.banco, esc.ana, casa["id"], casa["versao"] + 1, {"pasta": None})


# ---------------------------------------------------------------- 33: receber


def test_codigo_e_endereco_conferem_vai_direto(esc: Escritorio):
    cli, caso = caso_da_maria(esc)
    r = email(esc, assunto="Re: [CASO-1] Documentos", id_externo="msg-1")
    assert r["situacao"] == "guardada"
    c = campos(esc, r["id"])
    assert c["caso"] == caso and c["cliente"] == cli
    (d,) = c["arquivos"]
    doc = campos(esc, d)
    assert doc["caso"] == caso and doc["situacao"] == "recebido" and doc["link"] == DRIVE + "rg"
    t = campos(esc, r["tarefa"])
    assert t["quem"] == esc.bruno.pessoa_id and t["caso"] == caso
    with db.leitura(esc.banco) as con:
        assert any(x["motivo"] == "tarefa" for x in avisos.novos(con, esc.bruno))
        assert not chegou.pendentes(con, esc.eva)
    with pytest.raises(Conflito):  # a IA que lê a caixa de novo não repete
        email(esc, assunto="Re: [CASO-1] Documentos", id_externo="msg-1")
    assert len(caderno.buscar(esc.banco, esc.ana, tipo="documento")["itens"]) == 1


@pytest.mark.parametrize(
    ("assunto", "remetente", "motivo", "sugere"),
    [
        ("CASO-1", "golpe@exemplo.com", "não é o e-mail do cadastro", True),
        ("CASO-1", f'"{MARIA}" <golpe@exemplo.com>', "não é o e-mail do cadastro", True),
        ("CASO-1", "", "não é o e-mail do cadastro", True),
        ("CASO-1 e CASO-2", MARIA, "mais de um código", False),
        ("CASO-99", "outro@exemplo.com", "não existe", False),
        ("documentos", MARIA, "Só o endereço confere", True),
        ("documentos", "outro@exemplo.com", "Não conheço", False),
        ("MEUCASO-1", MARIA, "Só o endereço confere", True),
    ],
)
def test_na_duvida_uma_pessoa_confere(esc: Escritorio, assunto, remetente, motivo, sugere):
    _, caso = caso_da_maria(esc)
    otto = caderno.registrar(esc.banco, esc.carla, "cliente", {"nome": "Otto"})
    caderno.registrar(
        esc.banco,
        esc.carla,
        "caso",
        {"titulo": "Do Otto", "cliente": otto["id"], "controlador": "Dora"},
    )
    r = email(esc, assunto=assunto, remetente=remetente)
    assert r["situacao"] == "nova" and motivo in r["mensagem"]
    c = campos(esc, r["id"])
    assert c.get("caso_sugerido") == (caso if sugere else None) and "caso" not in c
    assert "caso" not in campos(esc, c["arquivos"][0])  # nada entra no caso sem alguém dizer
    with db.leitura(esc.banco) as con:
        (x,) = chegou.pendentes(con, esc.eva)
    assert motivo in x["conferir"] and x["links"][0]["nome"] == "RG.pdf"


def test_cliente_com_dois_casos_e_sem_codigo(esc: Escritorio):
    caso_da_maria(esc)
    dados = {"titulo": "Dois", "cliente": "Maria Souza", "controlador": "Dora"}
    caderno.registrar(esc.banco, esc.bruno, "caso", dados)
    assert "2 casos: qual deles?" in email(esc, assunto="oi")["mensagem"]


def test_o_responsavel_ve_abre_e_da_o_destino(fechado):
    esc = fechado
    _, caso = caso_da_maria(esc)
    r = email(esc, assunto="CASO-1", remetente="filha@exemplo.com")
    assert ve(esc, esc.bruno, r["id"]) and not ve(esc, esc.carla, r["id"])
    with db.leitura(esc.banco) as con:
        assert any(x["motivo"] == "documento" for x in avisos.novos(con, esc.bruno))
        (x,) = chegou.pendentes(con, esc.bruno)
        assert x["meu"] and x["links"] == [{"nome": "RG.pdf", "url": DRIVE + "rg"}]
    r = chegou.triar(esc.banco, esc.bruno, r["id"], "guardar", {"caso": caso})
    assert "filha@exemplo.com" in r["alertas"][0]  # o próximo pode ir direto
    (d,) = caderno.buscar(esc.banco, esc.bruno, tipo="documento")["itens"]
    c = campos(esc, d["id"])
    assert c["caso"] == caso and c["situacao"] == "conferido"


def test_de_caso_que_quem_trouxe_nao_ve(fechado):
    esc = fechado
    _, caso = caso_da_maria(esc, quem=esc.carla, sigiloso=True)
    r = email(esc, quem=esc.bruno, assunto="CASO-1", remetente="x@y.com", id_externo="m9")
    assert r["situacao"] == "encaminhada"
    assert "Pensão" not in json.dumps(r) and "CASO-1" not in json.dumps(r)
    assert not ve(esc, esc.bruno, r["id"]) and not ve(esc, esc.eva, r["id"])
    assert ve(esc, esc.carla, r["id"])
    (d,) = campos(esc, r["id"])["arquivos"]
    assert ve(esc, esc.carla, d) and not ve(esc, esc.bruno, d) and not ve(esc, esc.dora, d)
    with db.leitura(esc.banco) as con:
        assert any(x["motivo"] == "documento" for x in avisos.novos(con, esc.carla))
    with pytest.raises(Conflito) as e:
        email(esc, quem=esc.bruno, assunto="CASO-1", id_externo="m9")
    assert r["id"] not in e.value.mensagem
    chegou.triar(esc.banco, esc.carla, r["id"], "guardar", {"caso": caso})
    assert campos(esc, d)["caso"] == caso


def test_quem_le_a_caixa_nao_precisa_ver_o_caso(fechado):
    """A secretaria lê o e-mail de um caso sigiloso: vai direto, e ela não sabe de quem é."""
    esc = fechado
    cli, caso = caso_da_maria(esc, quem=esc.carla, sigiloso=True)
    r = email(esc, assunto="CASO-1")
    assert r["situacao"] == "guardada" and "Pensão" not in json.dumps(r, ensure_ascii=False)
    c = campos(esc, r["id"])
    assert c["caso"] == caso and not ve(esc, esc.eva, r["id"])
    assert ve(esc, esc.carla, c["arquivos"][0]) and not ve(esc, esc.eva, c["arquivos"][0])
    (t,) = caderno.buscar(esc.banco, esc.carla, tipo="tarefa")["itens"]
    assert campos(esc, t["id"])["caso"] == caso and "Pensão" in t["titulo"]
    assert not caderno.buscar(esc.banco, esc.eva, tipo="tarefa")["itens"]


def test_possivel_cliente_por_email_antes_e_depois_de_fechar(fechado):
    esc = fechado
    i = lead(esc, responsavel="Bruno Costa")
    r = email(esc, assunto="LEAD-1", remetente="rita@exemplo.com")
    assert r["situacao"] == "guardada" and campos(esc, r["id"])["lead"] == i
    assert campos(esc, r["tarefa"])["quem"] == esc.bruno.pessoa_id
    assert ve(esc, esc.bruno, campos(esc, r["id"])["arquivos"][0])
    novo = {"nome": "Rita Alves", "lead_origem": i}
    cli = conexao.registrar(esc.banco, esc.bruno, "cliente", campos=novo)["id"]
    r = email(esc, assunto="LEAD-1", remetente="rita@exemplo.com")
    # o código antigo continua valendo; a secretaria, que não vê o cliente, não lê qual é
    c = campos(esc, r["id"])
    assert "cliente" not in c and campos(esc, c["arquivos"][0])["cliente"] == cli
    assert ve(esc, esc.bruno, c["arquivos"][0])


def test_sem_anexo_ou_encerrado_alguem_le(esc: Escritorio):
    _, caso = caso_da_maria(esc)
    r = email(esc, assunto="CASO-1", arquivos=[])
    assert r["situacao"] == "nova" and "sem anexo" in r["mensagem"]
    caderno.atualizar(esc.banco, esc.bruno, caso, 1, {"situacao": "encerrado"})
    assert "encerrado" in email(esc, assunto="CASO-1")["mensagem"]


def test_anexo_e_sempre_novo_nao_o_documento_de_outro_caso(esc: Escritorio):
    _, caso = caso_da_maria(esc)
    doc = {"arquivo": "Laudo", "link": DRIVE + "l", "caso": caso}
    d = caderno.registrar(esc.banco, esc.bruno, "documento", doc)["id"]
    with pytest.raises(Invalido):
        email(esc, quem=esc.bruno, assunto="CASO-1", arquivos=[d])


def test_so_link_nunca_arquivo(esc: Escritorio):
    for ruim in ({"nome": "RG.pdf"}, {"nome": "RG.pdf", "link": "data:application/pdf;base64,AAA"}):
        with pytest.raises(Invalido):
            email(esc, assunto="oi", arquivos=[ruim])
    assert len(caderno.buscar(esc.banco, esc.ana, tipo="chegada")["itens"]) == 0


def test_ia_do_escritorio_traz_o_email_e_a_tarefa_vai_a_uma_pessoa(esc: Escritorio):
    caso_da_maria(esc)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE ia SET triagem = 1")
    r = email(esc, quem=esc.robo, assunto="CASO-1")
    assert r["situacao"] == "guardada"
    assert campos(esc, r["tarefa"])["quem"] == esc.bruno.pessoa_id
    lead(esc)  # sem responsável: vai a quem responde pela IA
    with db.leitura(esc.banco) as con:
        assert (
            remessas._uma_pessoa(con, esc.robo)
            == ias.ficha(con, esc.robo.pessoa_id)["responsavel_id"]
        )


async def test_tudo_isso_pela_ia(esc: Escritorio):
    """O caminho inteiro com as ferramentas que já existiam."""
    caso_da_maria(esc)
    remessas.guardar_email(esc.banco, esc.ana, CAIXA)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            dito = texto(await ana.call_tool("importar", {"tabela": f"{cnj(1)}\n{cnj(2)}"}))
            assert "De quem são?" in dito and "clientes: {número: nome}" in dito
            assert "id_externo" in texto(await ana.call_tool("tipos", {"tipo": "email"}))
            r = await ana.call_tool("link_para_cliente", {"id": "CASO-1", "pedido": "RG"})
            assert r.structured_content["email"]["para"] == CAIXA
            c = {
                "assunto": "CASO-1",
                "remetente": MARIA,
                "resumo": "RG",
                "arquivos": [{"nome": "RG.pdf", "link": DRIVE + "rg"}],
            }
            r = await ana.call_tool("registrar", {"tipo": "chegada", "campos": c})
            assert r.structured_content["situacao"] == "guardada"
            assert "código: CASO-1" in texto(await ana.call_tool("ler", {"id": "CASO-1"}))


def test_o_roteiro_esta_na_documentacao():
    doc = Path("docs/documentos-por-email.md").read_text(encoding="utf-8")
    passos = [
        x for x in wiki.texto("email").splitlines() if x[:2] in ("1.", "2.", "3.", "4.", "5.")
    ]
    assert len(passos) == 5
    for p in passos:
        assert " ".join(p.split()) in " ".join(doc.split())
