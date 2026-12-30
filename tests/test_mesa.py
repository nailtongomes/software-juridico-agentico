"""O painel do computador, um por perfil, e os ajustes do sócio para todos (R-522 a R-528)."""

import json

import pytest
from fastapi.testclient import TestClient

from prumo import caderno, consultas, db, demonstracao, mesa, meu_painel, primeiros_dias, views
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app


@pytest.fixture
def casa(tmp_path, monkeypatch):
    """O escritório da demonstração, com o dia fixo."""
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")
    banco = tmp_path / "p.db"
    db.migrar(banco)
    gente, _ = demonstracao.criar_equipe(banco)
    demonstracao.popular(banco, gente)
    return banco, gente


def _navegador(banco):
    return TestClient(criar_app(Config(banco=banco, escritorio="Teste")))


def _bloco(d, chave):
    return next(b for b in d["blocos"] if b["chave"] == chave)


@pytest.mark.parametrize(
    ("quem", "vista", "podem"),
    [
        ("ana", "semana", 4),
        ("dora", "publicacoes", 4),
        ("eva", "dia", 2),
        ("carla", "meu", 2),
        ("caio", "meu", 1),
    ],
)
def test_cada_perfil_abre_o_seu(casa, quem, vista, podem):
    banco, gente = casa
    d = mesa.ver(banco, gente[quem])
    assert d["vista"] == vista and len(d["vistas"]) == podem
    assert d["frase"] and 1 <= len(d["blocos"]) <= mesa.MAX_BLOCOS
    link = views.gerar(banco, gente[quem], "caixa")["caminho"].removesuffix("/caixa")
    r = _navegador(banco).get(f"{link}/painel")
    assert r.status_code == 200 and d["frase"].split(".")[0] in r.text


def test_quem_nao_pode_ver_a_equipe_nao_ve(casa):
    banco, gente = casa
    for quem, vista in (("caio", "semana"), ("carla", "semana"), ("caio", "publicacoes")):
        with pytest.raises(SemPermissao):
            mesa.ver(banco, gente[quem], vista)
    with pytest.raises(NaoEncontrado):
        mesa.ver(banco, gente["ana"], "outra")
    link = views.gerar(banco, gente["caio"], "caixa")["caminho"].removesuffix("/caixa")
    assert _navegador(banco).get(f"{link}/painel?ver=semana").status_code == 403


NUMEROS = iter(range(1, 9999))


def _processo(esc, caso, **mais):
    seq = f"{next(NUMEROS):07d}"
    dv = 98 - int(f"{seq}20268205001") * 100 % 97
    campos = {"numero": f"{seq}-{dv:02d}.2026.8.20.5001", "caso": caso, **mais}
    r = caderno.registrar(esc.banco, esc.ana, "processo", campos)
    return r["id"], campos["numero"]


def _prazo(esc, titulo, fatal, quem="bruno", caso=None):
    if not caso:
        cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": f"Cliente {titulo}"})
        c = {"titulo": f"Caso {titulo}", "cliente": cli["id"]}
        caso = caderno.registrar(esc.banco, esc.ana, "caso", c)["id"]
    campos = {
        "descricao": titulo,
        "data_fatal": fatal,
        "memoria_calculo": "conta feita à mão",
        "responsavel": quem,
        "processo": _processo(esc, caso)[0],
    }
    return caderno.registrar(esc.banco, esc.ana, "prazo", campos)["id"]


def test_a_semana_mostra_o_fatal_no_dia_e_o_vencido_em_hoje(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-09")
    amanha = _prazo(esc, "Contestação", "2026-03-11")
    velho = _prazo(esc, "Réplica", "2026-03-10", "carla")
    longe = _prazo(esc, "Recurso", "2026-05-20")
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-11")
    d = mesa.ver(esc.banco, esc.ana)
    achados = {
        i["id"]: (p["id"], z["data"], i["classe"])
        for p in d["meio"]["pessoas"]
        for z in p["celulas"]
        for i in (*z["itens"], *z["mais"])
    }
    assert achados[amanha] == (esc.bruno.pessoa_id, "2026-03-11", "ja")
    assert achados[velho] == (esc.carla.pessoa_id, "2026-03-11", "ja")
    assert longe not in achados
    assert d["frase"] == "Um prazo do tribunal venceu e segue aberto."


def test_no_sabado_o_vencido_vai_para_a_segunda(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-09")
    velho = _prazo(esc, "Réplica", "2026-03-12")
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-14")
    d = mesa.ver(esc.banco, esc.ana)
    dias = [
        z["data"]
        for p in d["meio"]["pessoas"]
        for z in p["celulas"]
        for i in z["itens"]
        if i["id"] == velho
    ]
    assert len(dias) == 1


def test_o_que_nao_cabe_na_celula_nao_some(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-09")
    ids = {_prazo(esc, f"Peça {n}", "2026-03-11") for n in range(6)}
    celulas = [z for p in mesa.ver(esc.banco, esc.ana)["meio"]["pessoas"] for z in p["celulas"]]
    cheia = next(z for z in celulas if z["mais"])
    assert {i["id"] for i in (*cheia["itens"], *cheia["mais"])} == ids


def test_caso_sigiloso_nao_aparece_no_painel_de_quem_nao_ve(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-09")
    cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Rita Alves"})["id"]
    caso = caderno.registrar(
        esc.banco,
        esc.ana,
        "caso",
        {"titulo": "Investigação Zulu", "cliente": cli, "sigiloso": True},
    )["id"]
    p = _prazo(esc, "Ouvir Zulu", "2026-03-11", "ana", caso)
    assert "Zulu" in str(mesa.ver(esc.banco, esc.ana))
    for quem in (esc.dora, esc.eva, esc.bruno, esc.caio):
        assert "Zulu" not in str(mesa.ver(esc.banco, quem))
        with pytest.raises(NaoEncontrado):
            mesa.ao_lado(esc.banco, quem, p)


def test_ao_lado_so_oferece_conferir_a_quem_pode(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-09")
    p = _prazo(esc, "Contestação", "2026-03-20")
    assert not mesa.ao_lado(esc.banco, esc.ana, p)["conferir"]  # foi ela que pôs a data
    assert not mesa.ao_lado(esc.banco, esc.carla, p)["conferir"]
    d = mesa.ao_lado(esc.banco, esc.bruno, p)
    assert d["conferir"] and d["conta"] and d["titulo"].startswith("Contestação")
    base = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    nav = _navegador(esc.banco)
    assert nav.get(f"{base}/item/{p}").json()["id"] == p
    assert nav.get(f"{base}/item/prz_naoexiste").status_code == 404


def test_validar_na_mesa_com_outro_advogado(casa):
    banco, gente = casa
    d = mesa.ver(banco, gente["dora"])
    clara = next(z for z in d["meio"]["linhas"] if z["monte"] == "com_voce")
    outro = next(a["id"] for a in d["meio"]["advogados"] if a["id"] != clara["responsavel"])
    base = views.gerar(banco, gente["dora"], "caixa")["caminho"].removesuffix("/caixa")
    nav = _navegador(banco)
    itens = [{"id": clara["id"], "data": clara["provavel"], "quem": outro}]
    r = nav.post(
        f"{base}/validar",
        json={"itens": itens, "destino": "prazo"},
        headers={"Origin": "http://testserver"},
    )
    assert r.status_code == 200, r.text
    with db.leitura(banco) as con:
        c = json.loads(
            con.execute(
                "SELECT campos_json FROM nota WHERE tipo = 'prazo' "
                "AND json_extract(campos_json, '$.publicacao') = ?",
                (clara["id"],),
            ).fetchone()["campos_json"]
        )
    assert c["responsavel"] == outro and c["data_fatal"] == clara["provavel"]


def test_o_dia_de_todos_poe_lado_a_lado_o_que_coincide(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")
    for hora in ("10:00", "10:30", "14:00"):
        campos = {"o_que": f"Reunião {hora}", "quando": f"2026-03-10T{hora}", "tipo": "reuniao"}
        caderno.registrar(esc.banco, esc.bruno, "compromisso", campos)
    m = mesa.ver(esc.banco, esc.eva)["meio"]
    itens = next(q for q in m["colunas"] if len(q["itens"]) == 3)["itens"]
    assert [i["largura"] for i in itens] == [50, 50, 100]
    assert itens[0]["esquerda"] != itens[1]["esquerda"]


def test_escritorio_vazio_diz_por_onde_comecar(tmp_path):
    banco = tmp_path / "v.db"
    db.migrar(banco)
    gente, _ = demonstracao.criar_equipe(banco)
    for ator in gente.values():
        if ator.papel != "agente":
            d = mesa.ver(banco, ator)
            assert d["frase"]
    with db.transacao(banco) as con:
        primeiros_dias.criar(con, gente["ana"])
    d = mesa.ver(banco, gente["ana"])
    assert d["meio"]["vazia"] and len(d["passos"]) == 4  # a equipe já entrou
    assert d["frase"] == mesa.VAZIO
    link = views.gerar(banco, gente["ana"], "painel")["caminho"]
    pagina = _navegador(banco).get(link).text
    assert "Comece por aqui" in pagina and "diário ainda não foi lido" in pagina


# ---------------------------------------------------------------- ajustes para todos


def _mudar(esc, ator=None, **pedido):
    return meu_painel.mudar(esc.banco, ator or esc.ana, pedido)


def test_socio_ajusta_e_vale_para_o_perfil_inteiro(esc):
    r = _mudar(esc, para="secretaria", tirar="Esperando o cliente", por="pedidos")
    assert "secretaria" in r["mensagem"] and any("Pedidos" in t for t in r["telas"])
    chaves = [b["chave"] for b in mesa.ver(esc.banco, esc.eva)["blocos"]]
    assert "cliente" not in chaves and "pedidos" in chaves
    _mudar(esc, para="secretaria", primeiro="pedidos")
    assert mesa.ver(esc.banco, esc.eva)["blocos"][0]["chave"] == "pedidos"
    _mudar(esc, para="secretaria", padrao=True)
    chaves = [b["chave"] for b in mesa.ver(esc.banco, esc.eva)["blocos"]]
    assert "cliente" in chaves and "pedidos" not in chaves


def test_lista_do_escritorio_aparece_no_painel_e_no_celular(esc):
    lista = {"titulo": "Audiências da semana", "tipo": "compromisso", "quando": 7, "quem": "eu"}
    _mudar(esc, para="estagiário", tirar="Pedidos entre colegas", fixar=lista)
    for quem in (esc.bruno, esc.caio):
        assert mesa.ver(esc.banco, quem)["blocos"][-1]["nome"] == "Audiências da semana"
        fixas = meu_painel.ver(esc.banco, quem)["fixadas"]
        assert [(b["nome"], b["da_casa"]) for b in fixas] == [("Audiências da semana", True)]
    assert not meu_painel.ver(esc.banco, esc.eva)["fixadas"]
    _mudar(esc, para="operacional", tirar="Audiências da semana")
    assert not meu_painel.ver(esc.banco, esc.bruno)["fixadas"]


def test_o_que_nao_se_pode_esquecer_nao_sai(esc):
    for bloco in ("decidir", "Datas sem conferência"):
        with pytest.raises(Invalido):
            _mudar(esc, para="todos", tirar=bloco)


@pytest.mark.parametrize(
    "pedido",
    [
        {"para": "todos"},
        {"para": "marciano", "tirar": "mudou"},
        {"para": "socio", "inventar": 1},
        {"para": "socio", "por": ["agenda", "pedidos"]},
        {"para": "socio", "fixar": "agenda"},
        {"para": "cliente", "fixar": {"tipo": "prazo"}},
        {"para": "secretaria", "primeiro": "agenda"},
    ],
)
def test_ajuste_que_nao_cabe_e_recusado_e_nada_muda(esc, pedido):
    with pytest.raises(Invalido):
        meu_painel.mudar(esc.banco, esc.ana, pedido)
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM nota WHERE tipo = 'organizacao'").fetchone()


def test_so_socio_ajusta_e_o_bloco_respeita_o_papel(esc):
    for quem in (esc.bruno, esc.dora, esc.eva, esc.robo):
        with pytest.raises(SemPermissao):
            _mudar(esc, quem, para="todos", tirar="mudou")
    with pytest.raises(SemPermissao):
        _mudar(esc, para="operacional", tirar="mudou", por="parado")


def test_ajuste_convive_com_o_padrao_de_pastas(esc):
    _mudar(esc, para="cliente", tirar="processos")
    with db.leitura(esc.banco) as con:
        nota = con.execute("SELECT * FROM nota WHERE tipo = 'organizacao'").fetchone()
    campos = {"email_documentos": "docs@exemplo.com"}
    caderno.atualizar(esc.banco, esc.ana, nota["id"], campos=campos, versao=nota["versao"])
    with db.leitura(esc.banco) as con:
        assert mesa.organizacao.telas(con) == {"cliente": {"tirar": ["processos"]}}
    with pytest.raises(Exception, match="telas"):
        with db.leitura(esc.banco) as con:
            v = con.execute("SELECT versao FROM nota WHERE id = ?", (nota["id"],)).fetchone()[0]
        caderno.atualizar(esc.banco, esc.ana, nota["id"], campos={"telas": {}}, versao=v)


# ---------------------------------------------------------------- a busca e a página do cliente


def test_a_busca_acha_o_caso_pelo_cliente_e_pelo_numero(esc):
    cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Zenilda Prates"})["id"]
    caso = caderno.registrar(esc.banco, esc.ana, "caso", {"titulo": "Horas", "cliente": cli})["id"]
    _, numero = _processo(esc, caso)
    with db.leitura(esc.banco) as con:
        for texto in ("zenilda", numero, "horas"):
            f = consultas.conferir(con, esc.bruno, {"tipo": "caso", "texto": texto})
            assert [i["id"] for i in consultas.rodar(con, esc.bruno, f)["itens"]] == [caso], texto


def _do_cliente(esc, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")
    cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Zenilda Prates"})["id"]
    casos = {}
    for titulo, sigilo in (("Horas extras", False), ("Assunto secreto", True)):
        c = {"titulo": titulo, "cliente": cli, "sigiloso": sigilo, "responsavel": "ana"}
        casos[titulo] = caderno.registrar(esc.banco, esc.ana, "caso", c)["id"]
    aberto = casos["Horas extras"]
    _, numero = _processo(esc, aberto, orgao="2ª Vara do Trabalho")
    for tipo, titulo in (("audiencia", "Pressionar por acordo"), ("reuniao", "Reunião interna")):
        quando = "2026-04-02T14:00" if tipo == "audiencia" else "2026-03-12T09:00"
        c = {"o_que": titulo, "quando": quando, "tipo": tipo, "caso": aberto, "local": "Fórum"}
        caderno.registrar(esc.banco, esc.ana, "compromisso", c)
    _prazo(esc, "Juntar prova", "2026-03-20", "ana", aberto)
    return cli, numero


def test_cliente_ve_os_processos_dele_e_nada_do_trabalho_interno(esc, monkeypatch):
    cli, numero = _do_cliente(esc, monkeypatch)
    link = views.gerar(esc.banco, esc.ana, "cliente", {"cliente": cli})
    r = _navegador(esc.banco).get(link["caminho"]).text
    for certo in ("Horas extras", numero, "2ª Vara", "02/04/2026, às 14:00"):
        assert certo in r
    for nunca in ("secreto", "acordo", "interna", "Juntar prova", "20/03"):
        assert nunca not in r
    _mudar(esc, para="cliente", tirar="audiencias")
    r = _navegador(esc.banco).get(link["caminho"]).text
    assert "Horas extras" in r and "02/04/2026" not in r
    _mudar(esc, para="cliente", tirar="processos")
    assert "Horas extras" not in _navegador(esc.banco).get(link["caminho"]).text
