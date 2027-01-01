"""DJEN: por OAB e por caderno, sem perder nem repetir, e com alerta quando falha (R-126 a R-129).

O CNJ é simulado: ele só atende endereços do Brasil. O formato segue o que o Datalake já lê.
"""

import io
import json
import zipfile
from datetime import date, datetime, timedelta

import httpx
import pytest
from conftest import Escritorio

from prumo import caderno, chegou, conexao, db, diario, diario_leitor, pessoas
from prumo.erros import Invalido, SemPermissao

HOJE = date(2026, 3, 12)  # quinta
NOSSO = "0801234-56.2025.8.20.0001"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", HOJE.isoformat())


def oab(esc: Escritorio, quem, numero: str) -> None:
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = ? WHERE id = ?", (numero, quem.pessoa_id))


def item(ident: int, texto: str = "Intime-se para réplica em 15 dias.", **extra) -> dict:
    numero = extra.pop("numero", "0809999-11.2025.8.20.0001")
    advogados = extra.pop("oabs", [("2002", "RN")])
    return {
        "id": ident,
        "data_disponibilizacao": "2026-03-11",
        "siglaTribunal": "TJRN",
        "tipoComunicacao": "Intimação",
        "nomeOrgao": "3ª Vara Cível",
        "texto": texto,
        "numero_processo": "".join(c for c in numero if c.isdigit()),
        "numeroprocessocommascara": numero,
        "link": "https://pje.exemplo.jus.br/1",
        "destinatarios": [{"nome": "MARIA DE TESTE", "polo": "A"}],
        "destinatarioadvogados": [
            {"advogado": {"nome": "X", "numero_oab": n, "uf_oab": uf}} for n, uf in advogados
        ],
        **extra,
    }


def zipado(*paginas: list[dict]) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for i, p in enumerate(paginas):
            z.writestr(f"p{i}.json", json.dumps({"status": "success", "items": p}))
    return b.getvalue()


class Falso:
    """O CNJ de mentira. `oabs`: {numero: itens}; `cadernos`: {(tribunal, dia): zip}."""

    def __init__(self, oabs=None, cadernos=None, status=200):
        self.oabs, self.cadernos, self.status = oabs or {}, cadernos or {}, status
        self.pedidos: list[httpx.Request] = []
        self.esperas: list[float] = []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.pedidos.append(r)
        status = self.status.pop(0) if isinstance(self.status, list) else self.status
        if status != 200:
            return httpx.Response(status, text="<html>não</html>")
        if r.url.host == "arquivos.exemplo":
            _, tribunal, d = r.url.path.split("/")
            return httpx.Response(200, content=self.cadernos[(tribunal, d)])
        if "/caderno/" in r.url.path:
            tribunal, d = r.url.path.split("/")[-3:-1]
            if (tribunal, d) not in self.cadernos:
                return httpx.Response(404, json={"message": "não há"})
            return httpx.Response(200, json={"url": f"https://arquivos.exemplo/{tribunal}/{d}"})
        q = r.url.params
        todos = self.oabs.get(q.get("numeroOab"), [])  # pelo número do processo: nada
        ini = (int(q["pagina"]) - 1) * int(q["itensPorPagina"])
        return httpx.Response(
            200,
            json={
                "status": "success",
                "count": len(todos),
                "items": todos[ini : ini + int(q["itensPorPagina"])],
            },
        )

    def cnj(self) -> diario.Cnj:
        return diario.Cnj("https://cnj.exemplo", httpx.MockTransport(self), self.esperas.append)


def publicacoes(esc: Escritorio) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return [
            {**json.loads(x["campos_json"]), "caso_id": x["caso_id"]}
            for x in con.execute(
                "SELECT campos_json, caso_id FROM nota WHERE tipo = 'publicacao' ORDER BY rowid"
            )
        ]


# ---------------------------------------------------------------- por OAB


def test_por_oab_acha_o_processo_e_nao_repete(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    _, caso, processo = esc.caso_completo()
    falso = Falso(
        {
            "2002": [
                item(1, "<p>Fica intimado.</p><p>Prazo: 15&nbsp;dias.</p>", numero=NOSSO),
                item(2),
            ]
        }
    )
    r = diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)
    assert (r["novas"], r["falhas"]) == (2, [])
    nossa, outra = publicacoes(esc)
    assert nossa["processo"] == processo["id"] and nossa["caso_id"] == caso["id"]
    assert nossa["disponibilizada_em"] == "2026-03-11" and nossa["data"] == "2026-03-12"
    assert nossa["teor"].endswith("Fica intimado.\nPrazo: 15 dias.")
    assert nossa["achada_por"] == "OAB RN 2002" and "processo" not in outra
    r = diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)
    assert (r["novas"], r["repetidas"]) == (0, 2)
    # e está na caixa de quem controla o caso
    with db.leitura(esc.banco) as con:
        assert sum(x["meu"] for x in chegou.pendentes(con, esc.dora)) == 2


def test_le_todas_as_paginas_e_desconfia_da_conta(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    muitas = [item(i, f"Intimação de número {i}, com texto próprio.") for i in range(230)]
    falso = Falso({"2002": muitas})
    assert diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)["novas"] == 230
    assert len(falso.pedidos) == 3 and falso.esperas == [1.0, 1.0]

    class Faltando(Falso):
        def __call__(self, r):
            resposta = super().__call__(r).json()
            return httpx.Response(200, json={**resposta, "count": 300})

    r = diario.coletar(esc.banco, Faltando({"2002": muitas}).cnj(), com_cadernos=False)
    assert "300" in r["falhas"][0]


def test_periodo_retoma_de_onde_parou(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    falso = Falso()
    diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)
    assert falso.pedidos[-1].url.params["dataDisponibilizacaoInicio"] == "2026-01-26"
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-20")
    diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)
    p = falso.pedidos[-1].url.params
    assert (p["dataDisponibilizacaoInicio"], p["dataDisponibilizacaoFim"]) == (
        "2026-03-10",
        "2026-03-20",
    )


# ---------------------------------------------------------------- pelo caderno


def test_caderno_acha_por_processo_oab_no_texto_e_padrao(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    diario.vigiar(
        esc.banco, esc.dora, "Construtora Sol", r"construtora\s+sol\b", "Réu: CONSTRUTORA SOL LTDA"
    )
    ninguem = [("9", "SP")]
    paginas = (
        [item(1, numero=NOSSO, oabs=ninguem), item(2, "Nada nosso.", oabs=ninguem)],
        [
            item(3, "Advogado: Bruno (OAB/RN nº 2.002). Vista.", oabs=[]),
            item(4, "Cite-se a Construtóra  Sol S/A.", oabs=ninguem),
            item(5, "Construtora Solar.", oabs=ninguem),
            item(6),
        ],
    )
    falso = Falso(cadernos={("TJRN", "2026-03-11"): zipado(*paginas)})
    r = diario.coletar(esc.banco, falso.cnj())
    assert (r["lidos"], r["novas"], r["falhas"]) == (6, 4, [])
    assert [p["achada_por"] for p in publicacoes(esc)] == [
        "processo da carteira",
        "OAB RN 2002 no texto",
        "busca “Construtora Sol”",
        "OAB RN 2002",
    ]
    # o de hoje ainda não saiu: não conta como lido, e a próxima leitura tenta de novo
    fontes = {f["chave"]: f for f in diario.situacao(esc.banco, esc.ana)["fontes"]}
    assert fontes["caderno TJRN"]["coberta_ate"] == "2026-03-11"
    falso.cadernos[("TJRN", "2026-03-12")] = zipado([item(7, "Nova.")])
    assert diario.coletar(esc.banco, falso.cnj())["novas"] == 1


def test_o_mesmo_item_pelos_dois_caminhos_entra_uma_vez(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    falso = Falso(
        {"2002": [item(1, numero=NOSSO)]},
        {("TJRN", "2026-03-11"): zipado([item(1, numero=NOSSO)])},
    )
    r = diario.coletar(esc.banco, falso.cnj())
    assert (r["novas"], r["repetidas"]) == (1, 1)


def test_tribunais_saem_da_carteira_ou_da_configuracao(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    assert diario.situacao(esc.banco, esc.ana)["tribunais"] == ["TJRN"]
    assert diario.situacao(esc.banco, esc.ana, "tjrn, TRT21")["tribunais"] == ["TJRN", "TRT21"]
    assert diario.situacao(esc.banco, esc.ana, "nenhum")["tribunais"] == []


def test_caderno_quebrado_vira_falha(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    falso = Falso(cadernos={("TJRN", "2026-03-11"): b"isto nao e zip"})
    r = diario.coletar(esc.banco, falso.cnj())
    assert len(r["falhas"]) == 1 and "caderno TJRN" in r["falhas"][0]


# ---------------------------------------------------------------- falhou: aparece


def test_fora_do_brasil_explica_e_alerta(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    oab(esc, esc.carla, "RN 3003")
    falso = Falso(status=403)
    r = diario.coletar(esc.banco, falso.cnj())
    assert "Brasil" in r["falhas"][0] and len(falso.pedidos) == 1  # não insiste
    for quem in (esc.ana, esc.dora):
        d = conexao.onde_estamos(esc.banco, quem)
        assert "Diário não lido" in d["alertas"][0] and "site do DJEN" in d["alertas"][0]
    assert not conexao.onde_estamos(esc.banco, esc.eva)["alertas"]


def test_excesso_de_pedidos_espera_um_minuto(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    falso = Falso(status=[429, 200])
    r = diario.coletar(esc.banco, falso.cnj(), com_cadernos=False)
    assert r["falhas"] == [] and falso.esperas == [61.0]


def test_robo_parado_tambem_alerta(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso().cnj(), com_cadernos=False)
    with db.leitura(esc.banco) as con:
        assert diario.alertas(con) == []
        monkeypatch.setenv("PRUMO_HOJE", "2026-03-13")
        assert diario.alertas(con) == []
        monkeypatch.setenv("PRUMO_HOJE", "2026-03-18")
        assert "12/03" in diario.alertas(con)[0]


def test_falha_de_hoje_aparece_hoje(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso().cnj(), com_cadernos=False)
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-13")
    diario.coletar(esc.banco, Falso(status=500).cnj(), com_cadernos=False)
    with db.leitura(esc.banco) as con:
        assert "de hoje ainda não foi lido" in diario.alertas(con)[0]
        monkeypatch.setenv("PRUMO_HOJE", "2026-03-14")  # sábado: a sexta é que faltou
        assert "desde 12/03" in diario.alertas(con)[0]


def test_formato_novo_do_cnj_nao_passa_em_silencio(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    estranho = {k: v for k, v in item(1).items() if k != "data_disponibilizacao"}
    r = diario.coletar(esc.banco, Falso({"2002": [estranho, item(2)]}).cnj(), com_cadernos=False)
    assert r["novas"] == 1 and r["conferir"] == 1 and not r["falhas"]
    with db.leitura(esc.banco) as con:
        assert not diario.alertas(con)  # o resto foi lido: não fica alertando para sempre
        (x,) = [x for x in chegou.pendentes(con, esc.dora) if x["tipo"] == "chegada"]
    assert "não conseguiu ler" in x["texto"] and "0809999-11" in x["texto"] and x["meu"]
    outra = diario.coletar(esc.banco, Falso({"2002": [estranho]}).cnj(), com_cadernos=False)
    assert "conferir" not in outra and outra["repetidas"] == 1  # a mesma não volta todo dia


def test_quase_tudo_ilegivel_e_o_formato_que_mudou(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    ruins = [{**item(i), "data_disponibilizacao": "ontem"} for i in range(1, 6)]
    r = diario.coletar(esc.banco, Falso({"2002": ruins}).cnj(), com_cadernos=False)
    assert "formato" in r["falhas"][0] and "conferir" not in r
    with db.leitura(esc.banco) as con:
        assert diario.alertas(con) and not chegou.pendentes(con, esc.dora)


def test_data_brasileira_vale_e_data_futura_nao(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    itens = [
        {**item(1), "data_disponibilizacao": "11/03/2026"},
        {**item(2, "Cite-se o réu."), "data_disponibilizacao": "2027-03-11"},
    ]
    r = diario.coletar(esc.banco, Falso({"2002": itens}).cnj(), com_cadernos=False)
    assert (r["novas"], r["conferir"]) == (1, 1)
    (p,) = caderno.buscar(esc.banco, esc.ana, tipo="publicacao")["itens"]
    assert p["campos"]["disponibilizada_em"] == "2026-03-11"


def test_ilegivel_de_caso_restrito_so_a_equipe_ve(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    oab(esc, esc.bruno, "RN 2002")
    ruim = {**item(1, numero=NOSSO), "data_disponibilizacao": None}
    diario.coletar(esc.banco, Falso({"2002": [ruim]}).cnj(), com_cadernos=False)
    with db.leitura(esc.banco) as con:
        assert not chegou.pendentes(con, esc.dora)
        (x,) = chegou.pendentes(con, esc.bruno)
    assert x["caso_id"] == caso["id"]


def test_igual_no_fim_de_semana_preserva_os_tres_codigos(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-14")
    esc.caso_completo()
    oab(esc, esc.bruno, "RN 2002")
    itens = [
        item(1, numero=NOSSO, data_disponibilizacao="2026-03-13"),
        item(2, numero=NOSSO, data_disponibilizacao="2026-03-14"),
        item(3, numero=NOSSO, data_disponibilizacao="2026-03-14"),
    ]
    r = diario.coletar(esc.banco, Falso({"2002": itens}).cnj(), com_cadernos=False)
    assert (r["novas"], r["repetidas"]) == (3, 0)
    with db.leitura(esc.banco) as con:
        a, b, c = chegou.pendentes(con, esc.dora)
    assert c["possivel_igual"] == b["id"]
    assert a["data"] == b["data"] == c["data"] == "2026-03-16"
    assert sorted([a["igual_a_de"] or "", b["igual_a_de"] or ""]) == ["", "2026-03-13"]


def test_igual_em_outro_dia_sao_duas_com_o_recado(esc: Escritorio):
    """Cada publicação tem o seu prazo: a segunda não junta, não substitui, só avisa (R-280)."""
    esc.caso_completo()
    oab(esc, esc.bruno, "RN 2002")
    itens = [
        item(1, numero=NOSSO),
        item(2, numero=NOSSO, data_disponibilizacao="2026-03-12"),
    ]
    r = diario.coletar(esc.banco, Falso({"2002": itens}).cnj(), com_cadernos=False)
    assert r["novas"] == 2
    with db.leitura(esc.banco) as con:
        a, b = sorted(chegou.pendentes(con, esc.dora), key=lambda x: x["data"])
    assert (a["igual_a_de"], b["igual_a_de"]) == (None, "2026-03-11")
    assert not b["possivel_igual"]


def test_oab_corrigida_deixa_de_alertar(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso(status=[500] * 3).cnj(), com_cadernos=False)
    oab(esc, esc.bruno, "RN 2020")
    diario.coletar(esc.banco, Falso().cnj(), com_cadernos=False)
    d = diario.situacao(esc.banco, esc.ana)
    assert [f["chave"] for f in d["fontes"]] == ["OAB RN 2020"] and d["alertas"] == []


# ---------------------------------------------------------------- padrões


@pytest.mark.parametrize(
    ("padrao", "exemplo", "diz"),
    [
        ("sol", "chuva", "nem o exemplo"),
        ("intim", "Fica intimado", "amplo"),
        (".*", "qualquer", "amplo"),
        ("(sol", "sol", "inválido"),
        (r"(?=sol)sol", "sol", "inválido"),
        ("", "sol", "Falta"),
    ],
)
def test_padrao_ruim_nao_entra(esc: Escritorio, padrao, exemplo, diz):
    with pytest.raises(Invalido, match=diz):
        diario.vigiar(esc.banco, esc.ana, "Sol", padrao, exemplo)
    assert diario.situacao(esc.banco, esc.ana)["padroes"] == []


def test_padrao_lento_nao_trava():
    p = diario_leitor.compilar(r"(a+)+$")
    inicio = datetime.now()
    p.search("a" * 20_000 + "b")
    assert datetime.now() - inicio < timedelta(seconds=2)


def test_padrao_amplo_e_contido(esc: Escritorio):
    alvos = {"oabs": [], "processos": [], "padroes": [{"nome": "Sol", "padrao": "sol"}]}
    peneira = diario_leitor.Peneira(alvos)
    achados = [peneira.motivo(item(i, "sol", oabs=[])) for i in range(60)]
    assert sum(1 for a in achados if a) == diario_leitor.MAX_POR_PADRAO


def test_so_controladoria_e_socio(esc: Escritorio):
    for quem in (esc.bruno, esc.eva, esc.robo):
        with pytest.raises(SemPermissao):
            diario.situacao(esc.banco, quem)
        with pytest.raises(SemPermissao):
            diario.vigiar(esc.banco, quem, "Sol", "construtora sol", "construtora sol")
    with pytest.raises(Invalido, match="OAB"):
        diario.coletar(esc.banco, Falso().cnj())


def test_a_oab_da_demonstracao_nunca_e_procurada(tmp_path):
    """R-345: o número é de um advogado de verdade, e a busca traria os processos dele."""
    from prumo import demonstracao

    banco = tmp_path / "demo.db"
    db.migrar(banco)
    demonstracao.criar_equipe(banco)
    with db.leitura(banco) as con:
        assert any(p["oab"] == "RN 13092" for p in pessoas.listar(con))
        assert diario.alvos(con)["oabs"] == []


def test_cobertura_por_oab_preserva_sucesso_e_restringe_acesso(esc, dia):
    from fastapi.testclient import TestClient

    from prumo import captura, estacao, markdown, mesa
    from prumo.config import Config
    from prumo.main import criar_app

    oab(esc, esc.ana, "RN 1001")
    oab(esc, esc.bruno, "RN 2002")
    diario.cobrir(esc.banco, "OAB RN 9999", HOJE)
    diario.cobrir(esc.banco, "OAB RN 1001", HOJE)
    diario.marcar(esc.banco, "OAB RN 1001")

    def ler():
        return diario.situacao(esc.banco, esc.ana, "nenhum")["cobertura"]

    def resumo():
        blocos = mesa.ver(esc.banco, esc.ana)["blocos"]
        return next(
            i["nota"] for b in blocos for i in b["itens"] if i["titulo"] == "Diário de Justiça"
        )

    assert resumo() == "OAB sem cobertura"
    bruno, ana = ler()["fontes"]
    assert bruno["estado"] == "sem cobertura"
    assert bruno["conferente_sugerido"] == "Bruno Costa"
    assert ana["estado"] == "em dia"
    chave = "OAB RN 2002"
    diario.cobrir(esc.banco, chave, HOJE - timedelta(days=5))
    diario.marcar(esc.banco, chave)
    assert resumo() == "OABs lidas até 07/03"
    anterior = ler()["fontes"][0]
    assert anterior["estado"] == "atrasada"
    assert anterior["ultima_leitura"]
    diario.marcar(esc.banco, chave, erro="indisponível")
    dados = ler()
    assert dados["pendentes"] == 1
    assert dados["fontes"][0] == {**anterior, "estado": "falha"}
    assert estacao.ler(esc.banco, esc.bruno)["supervisao"]["cobertura"] is None
    assert estacao.ler(esc.banco, esc.dora, "nenhum")["supervisao"]["cobertura"] == dados
    assert "OAB RN 2002 · falha" in markdown.diario(captura.situacao(esc.banco, esc.ana, "nenhum"))
    with TestClient(
        criar_app(Config(banco=esc.banco, diario_tribunais="nenhum", _env_file=None))
    ) as client:

        def consultar(pessoa):
            return client.get(
                "/v1/diario/cobertura", headers={"Authorization": "Bearer " + esc.tokens[pessoa]}
            )

        assert consultar("bruno").status_code == 403
        assert consultar("ana").json() == dados
    diario.cobrir(esc.banco, chave, HOJE)
    diario.marcar(esc.banco, chave)
    assert ler()["pendentes"] == 0


def test_cobertura_de_cadernos_sem_tolerancia_e_sem_fontes(esc, dia):
    def consultar(tribunais):
        return diario.situacao(esc.banco, esc.dora, tribunais)["cobertura"]

    assert consultar("nenhum") == {"fontes": [], "pendentes": 0}
    chave = "caderno TJRN"
    diario.cobrir(esc.banco, chave, HOJE - timedelta(days=2))
    diario.marcar(esc.banco, chave)
    (fonte,) = consultar("TJRN,TJRN")["fontes"]
    assert fonte["estado"] == "atrasada"
    assert fonte["conferente_sugerido"] == "Dora Melo"
    diario.cobrir(esc.banco, chave, HOJE)
    diario.marcar(esc.banco, chave, aviso="conferir")
    assert consultar("TJRN")["fontes"][0]["estado"] == "aviso"
