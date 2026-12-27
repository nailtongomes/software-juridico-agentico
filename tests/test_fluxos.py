"""Fluxos: passos, prazo que espera escolha, preparo, ordem e aviso (R-302 a R-309)."""

import sqlite3
from dataclasses import replace
from datetime import date, timedelta

import pytest
from conftest import Escritorio, envelhecer_banco
from fastapi.testclient import TestClient

from prumo import (
    agenda,
    avisos,
    caderno,
    chegou,
    colunas,
    conexao,
    contagem,
    db,
    fluxos,
    gatilhos,
    ias,
    importacao,
    markdown,
    trabalho,
    views,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

MODELO = "Prazo da publicação"
TEOR = "DESPACHO. Intime-se a parte autora para, no prazo de 15 dias, apresentar réplica."


def ler(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)


def mudar(esc: Escritorio, quem, nota_id: str, **campos) -> dict:
    if "data_fatal" in campos:
        campos.setdefault("causa_da_data", "conta_refeita")
    return caderno.atualizar(esc.banco, quem, nota_id, ler(esc, nota_id)["versao"], campos)


def do_tipo(esc: Escritorio, tipo: str) -> list[dict]:
    return caderno.buscar(esc.banco, esc.ana, tipo=tipo, limite=100)["itens"]


def tarefas(esc: Escritorio) -> dict[str, dict]:
    return {x["titulo"]: x["campos"] | {"id": x["id"]} for x in do_tipo(esc, "tarefa")}


def publicar(esc: Escritorio, processo: dict, teor: str = TEOR, dia: date | None = None) -> dict:
    campos = {"teor": teor, "data": str(dia or hoje()), "processo": processo["id"]}
    return chegou.registrar_publicacao(esc.banco, esc.dora, campos)


def prazo(esc: Escritorio, processo: dict, descricao: str = "Apelação", **mais) -> dict:
    return caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "descricao": descricao,
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": f"{hoje().year + 1}-06-15",  # longe do recesso
            **mais,
        },
    )


def motivos(esc: Escritorio, quem) -> list[str]:
    with db.leitura(esc.banco) as con:
        return [x["motivo"] for x in avisos.novos(con, quem)]


# ---------------------------------------------------------------- o banco de antes


def test_regras_e_rotinas_de_antes_viram_fluxos(esc: Escritorio, tmp_path):
    _, caso, _ = esc.caso_completo()
    t = caderno.registrar(esc.banco, esc.ana, "tarefa", {"o_que": "Feita", "quem": "Bruno"})["id"]
    velho = [esc.ana.pessoa_id, "2026-01-02T10:00:00+00:00"]
    with db.transacao(esc.banco) as con:
        envelhecer_banco(con)
        for i, nome in (("r1", "Penhora"), ("r2", "PENHORA")):
            con.execute(
                "INSERT INTO regra VALUES (?, ?, 'sentença', 'Resuma.', ?, ?, 2, 1, ?, ?)",
                (i, nome, esc.robo.pessoa_id, esc.carla.pessoa_id, *velho),
            )
        con.execute("INSERT INTO regra_disparo VALUES ('r1', ?, ?, ?)", (caso["id"], t, velho[1]))
        for i, nome, quando, fazer, dias in (
            ("c1", "Penhora", "todo dia 5", "Penhora", 0),
            ("c2", "Lista", "caso novo de família", "- Procuração\n2. Pedir documentos\n", 5),
        ):
            con.execute(
                "INSERT INTO ciclo VALUES (?, ?, ?, ?, NULL, ?, 1, '2026-01-02', ?, ?)",
                (i, nome, quando, fazer, dias, *velho),
            )
        con.execute("INSERT INTO ciclo_vez VALUES ('c1', '2026-02-05', ?, ?)", (t, velho[1]))
        for n in (0, 1):
            con.execute(
                "INSERT INTO ciclo_vez VALUES ('c2', ?, ?, ?)", (f"{caso['id']}:{n}", t, velho[1])
            )
    assert db.migrar(esc.banco) == db.ultima_versao()
    lista = {x["nome"]: x for x in fluxos.listar(esc.banco, esc.ana)["fluxos"]}
    assert set(lista) == {
        *("Penhora", "PENHORA (2)", "Penhora (rotina)", "Lista"),
        *("Preparo do recurso", MODELO),
    }
    s = lista["Penhora"]
    assert (s["quem_confere"], s["vezes"]) == ("Carla Dias", 1)
    assert s["passos"][0]["instrucoes"] == "Resuma." and s["passos"][0]["ate"] == "em 2 dias"
    assert [p["o_que"] for p in lista["Lista"]["passos"]] == ["Procuração", "Pedir documentos"]
    assert (
        lista["Lista"]["vezes"] == 1 and lista["Penhora (rotina)"]["passos"][0]["instrucoes"] == ""
    )
    assert not lista[MODELO]["ativo"] and lista["Preparo do recurso"]["ativo"]


# ---------------------------------------------------------------- o prazo que abre sozinho


def test_prazo_abre_pela_data_mais_proxima_e_espera_a_escolha(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    r = publicar(esc, processo)
    assert any("falta escolher" in a for a in r["alertas"])
    (p,) = do_tipo(esc, "prazo")
    opcoes = p["campos"]["opcoes"]
    assert p["campos"]["data_fatal"] == min(x["data_fatal"] for x in opcoes)
    assert p["campos"]["situacao"] == "cadastrado"
    # está na agenda e na entrada de quem responde; a publicação continua à espera
    (meu,) = conexao.onde_estamos(esc.banco, esc.bruno)["meus_prazos"]
    inicio = conexao.onde_estamos(esc.banco, esc.dora)
    assert "a pessoa escolhe a data: 1) " in meu["passo"]
    assert inicio["chegou"][0]["proposto"]["id"] == p["id"]
    # ninguém confere uma data que ninguém escolheu
    with pytest.raises(Conflito, match="não foi escolhida"):
        trabalho.conferir(esc.banco, esc.dora, p["id"], True)
    with pytest.raises(SemPermissao):
        mudar(esc, replace(esc.bruno, escopo="prepara"), p["id"], escolha=1)
    with pytest.raises(Invalido, match="vai de 1 a"):
        mudar(esc, esc.bruno, p["id"], escolha=99)
    n = len(opcoes)
    r = mudar(esc, esc.bruno, p["id"], escolha=n)
    assert "Falta outra pessoa conferir" in r["mensagem"]
    c = ler(esc, p["id"])["campos"]
    assert "opcoes" not in c and c["data_fatal"] == opcoes[-1]["data_fatal"]
    assert ler(esc, inicio["chegou"][0]["id"])["campos"]["destino"] == "virou_prazo"
    # quem escolheu não confere a própria escolha
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.bruno, p["id"], True)
    trabalho.conferir(esc.banco, esc.dora, p["id"], True)
    # escolher não é "mudar a data": ninguém é avisado de mudança
    assert "data_mudou" not in motivos(esc, esc.dora) + motivos(esc, esc.ana)


def test_escolher_a_que_ja_estava_na_agenda_tambem_e_por_a_data(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    mudar(esc, esc.dora, p["id"], escolha=1)
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.dora, p["id"], True)
    trabalho.conferir(esc.banco, esc.bruno, p["id"], True)


def test_dar_destino_a_publicacao_usa_o_mesmo_prazo(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    pub = publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    r = chegou.triar(esc.banco, esc.bruno, pub["id"], "prazo", {"descricao": "Réplica", "dias": 15})
    (unico,) = do_tipo(esc, "prazo")
    assert r["id"] == p["id"] == unico["id"] and "Réplica" in unico["titulo"]
    assert "opcoes" not in unico["campos"]


@pytest.mark.parametrize("destino", ["ciencia", "descartar"])
def test_sem_prazo_a_correr_o_proposto_sai(esc: Escritorio, destino):
    _, _, processo = esc.caso_completo()
    passos = [
        {"o_que": "Contestar", "prazo": True},
        {"o_que": "Minutar", "quem": "Agente do Escritório", "antes_do_fatal": 3},
    ]
    fluxos.salvar(esc.banco, esc.dora, "réplica", passos=passos, confirmar=True)
    pub = publicar(esc, processo)
    t = tarefas(esc)["Minutar"]
    (p,) = do_tipo(esc, "prazo")
    assert t["ate_quando"] < p["campos"]["data_fatal"] and t["origem"] == p["id"]
    chegou.triar(esc.banco, esc.dora, pub["id"], destino, {}, "Nada a fazer.")
    assert do_tipo(esc, "prazo") == [] and tarefas(esc) == {}


def test_sem_dias_no_texto_nao_inventa_prazo(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.salvar(
        esc.banco,
        esc.dora,
        "réplica",
        passos=[{"o_que": "Réplica", "prazo": True}, {"o_que": "Minutar", "antes_do_fatal": 2}],
        confirmar=True,
    )
    publicar(esc, processo, "Diga a parte autora em réplica.")
    if not do_tipo(esc, "prazo"):
        nomes = tarefas(esc)
        assert nomes["Definir o prazo: Réplica"]["ate_quando"] >= str(hoje())
        assert nomes["Minutar"]["ate_quando"] >= str(hoje())  # o passo seguinte não some


def test_dias_do_fluxo_entram_entre_as_opcoes_sem_esconder_as_do_texto(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.salvar(
        esc.banco,
        esc.dora,
        "réplica",
        passos=[{"o_que": "Réplica", "prazo": True, "dias": 5}],
        confirmar=True,
    )
    publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    ditas = [x["leitura"] for x in p["campos"]["opcoes"]]
    assert "pelo fluxo do escritório" in ditas[0] and any("15" in x for x in ditas)


# ---------------------------------------------------------------- passos


def test_dois_fluxos_na_mesma_publicacao_dividem_um_prazo(esc: Escritorio):
    """O geral e o específico ligados: um prazo só, com as datas dos dois, e as tarefas dele."""
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    passos = [
        {"o_que": "Replicar", "prazo": True, "dias": 10},
        {"o_que": "Minuta", "antes_do_fatal": 3},
    ]
    fluxos.salvar(esc.banco, esc.dora, "réplica", passos=passos, confirmar=True)
    r = publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    assert [x["dias"] for x in p["campos"]["opcoes"]] == [10, 15]
    assert p["campos"]["data_fatal"] == p["campos"]["opcoes"][0]["data_fatal"]
    assert tarefas(esc)["Minuta"]["origem"] == p["id"]
    with db.transacao(esc.banco) as con:
        fluxos.recontar(con, esc.dora, r["id"])
    assert [x["dias"] for x in ler(esc, p["id"])["campos"]["opcoes"]] == [10, 15]


def test_passo_que_nao_faz_sentido_e_recusado(esc: Escritorio):
    ruins = [
        ("todo dia 5", [{"o_que": "x", "prazo": True}], "só nasce de publicação"),
        ("todo dia 5", [{"o_que": "x", "antes_do_fatal": 2}], "antes de qual prazo"),
        ("todo dia 5", [{"o_que": "x", "quem": "controlador"}], "não há caso"),
        ("caso novo", [{"o_que": "x", "depois": True}], "que venha antes"),
        ("caso novo", [{"o_que": "x", "cor": "azul"}], "não conheço cor"),
        ("caso novo", [{"quem": "Bruno"}], "falta `o_que`"),
        ("caso novo", [{"o_que": "x"}] * 13, "mais de 12"),
        ("sentença", [{"o_que": "x", "prazo": True, "quem": "Agente do Escritório"}], "pessoa"),
        ("prazo novo", [{"o_que": "x", "antes_do_fatal": 99}], "vai de 0 a 30"),
    ]
    for quando, passos, dito in ruins:
        with pytest.raises(Invalido, match=dito):
            fluxos.salvar(esc.banco, esc.ana, quando, passos=passos)


def test_um_passo_espera_o_outro_e_a_ia_so_ve_na_sua_vez(esc: Escritorio):
    fluxos.salvar(
        esc.banco,
        esc.ana,
        "caso novo",
        passos=[
            {"o_que": "Pedir documentos", "quem": "controlador"},
            {"o_que": "Minutar a inicial", "quem": "Agente do Escritório", "depois": True},
        ],
        confirmar=True,
    )
    esc.caso_completo()
    t = tarefas(esc)
    assert t["Pedir documentos"]["quem"] == esc.dora.pessoa_id
    ia = esc.robo.pessoa_id
    with db.leitura(esc.banco) as con:
        assert ias.na_fila(con, ia) == set()
    mudar(esc, esc.dora, t["Pedir documentos"]["id"], situacao="feito")
    with db.leitura(esc.banco) as con:
        assert ias.na_fila(con, ia) == {t["Minutar a inicial"]["id"]}
    with pytest.raises(Invalido, match="por ela mesma"):
        i, j = t["Pedir documentos"]["id"], t["Minutar a inicial"]["id"]
        mudar(esc, esc.dora, i, depois_de=j)


def test_ia_recebe_por_data_e_nunca_de_caso_sigiloso(esc: Escritorio):
    fluxos.salvar(
        esc.banco, esc.ana, "caso novo", "Resumir", "Agente do Escritório", confirmar=True
    )
    fluxos.salvar(
        esc.banco, esc.ana, "a cada 7 dias", "Conferir", "Agente do Escritório", confirmar=True
    )
    cliente = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Rita"})["id"]
    dados = {"titulo": "Guarda", "cliente": cliente, "responsavel": "Bruno", "controlador": "Dora"}
    caderno.registrar(esc.banco, esc.ana, "caso", {**dados, "sigiloso": True})
    assert tarefas(esc)["Resumir"]["quem"] == esc.bruno.pessoa_id
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE fluxo SET desde = ?", (str(hoje() - timedelta(days=8)),))
    assert fluxos.rodar(esc.banco) == 1
    assert tarefas(esc)["Conferir"]["quem"] == esc.robo.pessoa_id


# ---------------------------------------------------------------- preparo


def test_recurso_pergunta_do_preparo_e_abre_as_guias(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo)
    assert any("tem preparo?" in a for a in p["alertas"])
    r = mudar(esc, esc.bruno, p["id"], preparo="exigido")
    assert any("Preparo do recurso" in a for a in r["alertas"])
    t = tarefas(esc)
    gerar, pagar = t["Gerar a guia do preparo"], t["Pagar a guia do preparo"]
    fatal = ler(esc, p["id"])["campos"]["data_fatal"]
    assert gerar["ate_quando"] < pagar["ate_quando"] < fatal
    assert pagar["depois_de"] == gerar["id"]
    # a data do prazo muda, a das guias acompanha
    nova = str(date.fromisoformat(fatal) + timedelta(days=14))
    r = mudar(esc, esc.bruno, p["id"], data_fatal=nova, motivo_da_data="Prazo em dobro")
    assert any("Mudou junto" in a for a in r["alertas"])
    assert tarefas(esc)["Pagar a guia do preparo"]["ate_quando"] > pagar["ate_quando"]
    # quem escolhe outro dia para a tarefa a solta do prazo
    mudar(esc, esc.bruno, gerar["id"], ate_quando=str(hoje() + timedelta(days=1)))
    assert "antes_do_fatal" not in tarefas(esc)["Gerar a guia do preparo"]
    # gratuidade deferida: saem as duas; se voltar, abre de novo
    r = mudar(esc, esc.bruno, p["id"], preparo="dispensado")
    assert any("Saiu da lista" in a for a in r["alertas"]) and tarefas(esc) == {}
    mudar(esc, esc.bruno, p["id"], preparo="exigido")
    assert len(tarefas(esc)) == 2


def test_fluxo_de_preparo_mais_especifico_substitui_o_geral(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.salvar(
        esc.banco,
        esc.ana,
        "prazo com preparo de recurso inominado",
        passos=[{"o_que": "Pagar em 48 horas", "antes_do_fatal": 0}],
        confirmar=True,
    )
    prazo(esc, processo, "Recurso inominado", preparo="exigido")
    assert set(tarefas(esc)) == {"Pagar em 48 horas"}
    prazo(esc, processo, "Apelação", preparo="exigido")
    assert len(tarefas(esc)) == 3


def test_protocolar_com_a_guia_em_aberto_alerta_sem_travar(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, preparo="exigido")
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        p["id"],
        comprovante=True,
        link="https://drive.google.com/file/d/abc/view",
    )
    assert any("deserto" in a for a in r["alertas"])
    assert ler(esc, p["id"])["campos"]["situacao"] == "cumprido"


@pytest.mark.parametrize(
    ("dito", "e"),
    [
        ("Apelação", True),
        ("Recurso ordinário", True),
        ("Agravo de instrumento", True),
        ("Contrarrazões de apelação", False),
        ("Contraminuta ao agravo", False),
        ("Embargos de declaração", False),
        ("Réplica", False),
    ],
)
def test_o_que_e_recurso(dito, e):
    assert gatilhos.recurso(dito) is e


# ---------------------------------------------------------------- data que muda e comprovante


def test_mudar_a_data_fatal_avisa_quem_controla(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, "Réplica")
    ano = hoje().year + 1
    fatal = f"{ano}-06-21"
    r = mudar(esc, esc.bruno, p["id"], data_fatal=fatal)
    assert any("Pergunte por que mudou" in a for a in r["alertas"])
    assert "data_mudou" in motivos(esc, esc.dora)
    with db.leitura(esc.banco) as con:
        (x,) = [a for a in avisos.novos(con, esc.dora) if a["motivo"] == "data_mudou"]
    assert f"{fatal[8:10]}/{fatal[5:7]}" in str(x)
    # quem controla foi quem mudou: sabem os sócios e o responsável
    outra = f"{ano}-06-28"
    r = mudar(esc, esc.dora, p["id"], data_fatal=outra, motivo_da_data="Feriado local")
    assert not any("Pergunte por que mudou" in a for a in r["alertas"])
    assert "data_mudou" in motivos(esc, esc.bruno) and "data_mudou" in motivos(esc, esc.ana)
    # o motivo é daquela mudança, e não vale para a seguinte
    mudar(esc, esc.bruno, p["id"], data_fatal=f"{ano}-07-05")
    assert "motivo_da_data" not in ler(esc, p["id"])["campos"]


@pytest.mark.parametrize(
    ("recado", "alerta"),
    [
        ("Protocolado sem anexo, sistema instável", True),
        ("O sistema estava indisponível", True),
        ("Pagamento agendado", True),
        ("Não foi protocolado", True),
        ("Protocolo 123, tudo certo", False),
        ("Segue o comprovante, com todos os anexos", False),
    ],
)
def test_comprovante_com_cara_de_problema_alerta(esc: Escritorio, recado, alerta):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, "Réplica")
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        p["id"],
        comprovante=True,
        link="https://drive.google.com/file/d/abc/view",
        recado=recado,
    )
    assert any("saiu inteiro" in a for a in r.get("alertas", [])) is alerta


# ---------------------------------------------------------------- janeiro


def test_suspensao_da_justica_do_trabalho(esc: Escritorio):
    trt, tst, tj = (contagem.suspensoes(x) for x in ("TRT2", "TST", None))
    assert len(trt) == len(tst) == 1 and tj == []
    pub = date(2027, 1, 18)
    feita = contagem.contar(pub, 5, feriados=trt)
    assert feita.fatal == date(2027, 1, 29) and "TST.CSJT" in feita.memoria
    comum = contagem.contar(pub, 5)
    assert comum.fatal == date(2027, 1, 27)
    # em outro ano ninguém confirmou: conta, e avisa
    outro = contagem.contar(date(2028, 1, 14), 5)
    assert "TRT" in contagem.do_tribunal("TRT4", outro, [])[0]
    assert contagem.do_tribunal(None, outro, []) == []
    assert "fevereiro" in contagem.do_tribunal("STJ", outro, [])[0]


def test_dois_processos_nao_reaplicam_a_migracao(tmp_path):
    banco = tmp_path / "prumo.db"
    ultima = db.migrar(banco)
    con = sqlite3.connect(banco, isolation_level=None)
    db._aplicar(con, 25, "CREATE TABLE x (y);")
    assert con.execute("PRAGMA user_version").fetchone()[0] == ultima
    assert not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'x'").fetchone()
    con.close()


def test_agenda_mostra_o_que_espera_escolha(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    dia = p["campos"]["data_fatal"]
    r = agenda.listar(esc.banco, esc.bruno, None, dia, 1)
    assert "falta escolher a data" in markdown.agenda(r)


def test_escolher_pela_tela(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    publicar(esc, processo)
    (p,) = do_tipo(esc, "prazo")
    site = TestClient(criar_app(Config(banco=esc.banco, _env_file=None)))
    raiz = views.gerar(esc.banco, esc.bruno, "caixa", {})["caminho"].removesuffix("/caixa")
    assert f"{raiz}/trabalho/{p['id']}" in site.get(f"{raiz}/chegou").text
    pagina = site.get(f"{raiz}/trabalho/{p['id']}").text
    assert "Usar esta data" in pagina and "Como contei" in pagina
    r = site.post(f"{raiz}/trabalho/{p['id']}/data", json={"escolha": 1})
    assert r.status_code == 200 and "escolhida a data" in r.json()["mensagem"]
    assert "Usar esta data" not in site.get(f"{raiz}/trabalho/{p['id']}").text
    link = views.gerar(esc.banco, esc.bruno, "trabalho", {"trabalho": p["id"]})["caminho"]
    assert site.post(f"{link}/data", json={"escolha": 1}).status_code == 422


def test_volta_do_recesso_aparece_na_agenda(esc: Escritorio):
    dias = {d: contagem.voltam_a_correr(date(2027, 1, d)) for d in range(1, 32)}
    assert {d for d, x in dias.items() if x} == {21, 25}
    assert "Trabalho" in dias[25] and contagem.voltam_a_correr(date(2028, 1, 21))
    r = agenda.listar(esc.banco, esc.bruno, None, "2027-01-21", 1)
    assert "Voltam a correr" in markdown.agenda(r)


# ---------------------------------------------------------------- feriados em lista


def test_feriados_por_planilha_sem_repetir_e_com_os_prazos_que_mudam(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.ligar(esc.banco, esc.dora, MODELO, True)
    ano = hoje().year + 1
    pub = publicar(esc, processo)
    (proposto,) = do_tipo(esc, "prazo")
    fatal = proposto["campos"]["data_fatal"]
    p = prazo(esc, processo, "Réplica")
    dia = date(ano, 6, 7)
    while contagem.nao_util(dia, []):
        dia += timedelta(days=1)
    tabela = (
        "Feriado;Dia;Até;Tribunal\n"
        f"Suspensão da chuva;{dia:%d/%m/%Y};;TJRN\n"
        f"Obra no fórum;{date.fromisoformat(fatal):%d/%m/%Y};;tj-rn\n"
        f"Natal;25/12/{ano};;\n"
        f"Outro lugar;{dia:%d/%m/%Y};;TRT da 21ª Região\n"
        "Antigo;02/03/2020;;TJRN\n"
        f"Sem tribunal que exista;{dia:%d/%m/%Y};;Junta\n"
    ).replace("tj-rn", "TJRN")
    r = importacao.transcrever(esc.banco, esc.ana, "calendário", tabela)
    assert r["assunto"] == "feriados", r
    assert r["resultado"]["entram"] == 3 and r["resultado"]["fora"] == 3
    assert any("Réplica" in a["texto"] for a in r["resultado"]["alertas"])
    assert do_tipo(esc, "feriado") == []  # ainda é prévia
    importacao.gravar(esc.banco, esc.ana, r["id"])
    assert len(do_tipo(esc, "feriado")) == 3
    # a data ainda não escolhida foi contada de novo; a escolhida, ninguém mexeu
    assert ler(esc, proposto["id"])["campos"]["data_fatal"] > fatal
    assert ler(esc, p["id"])["campos"]["data_fatal"] == f"{ano}-06-15"
    assert pub["id"]
    # a mesma lista outra vez não repete
    r = importacao.transcrever(esc.banco, esc.ana, "calendário", tabela)
    assert r["resultado"]["tipos"]["feriado"]["novos"] == 0


@pytest.mark.parametrize(
    ("dito", "sigla"),
    [
        ("TRT da 21ª Região", "TRT21"),
        ("trt-02", "TRT2"),
        ("Tribunal de Justiça (TJSP)", "TJSP"),
        ("TRE-RN", "TRERN"),
        ("Junta", None),
    ],
)
def test_sigla_do_tribunal(dito, sigla):
    assert colunas.tribunal(dito) == sigla
