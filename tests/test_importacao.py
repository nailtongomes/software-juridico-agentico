"""Semana 6: importação assistida (R-114 a R-119). Todos os dados são inventados."""

import io
import json
from datetime import datetime

import openpyxl
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import agenda, caderno, colunas, db, importacao, planilha, trabalho, views
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app
from prumo.planilha import Planilha


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")


def cnj(n: int, ano: int = 2024, tribunal: str = "820", origem: str = "0001") -> str:
    dv = 98 - int(f"{n:07d}{ano}{tribunal}{origem}00") % 97
    return f"{n:07d}-{dv:02d}.{ano}.{tribunal[0]}.{tribunal[1:]}.{origem}"


PROCESSOS = f"""Código;Pasta;Nº do Processo;Cliente;CPF/CNPJ;Área;Vara;Status;Advogado;Réu;Nota
1;P1;{cnj(1)};Maria Souza;529.982.247-25;Família;1ª Vara;Andamento;Bruno Costa;José;combinar
2;P1;{cnj(2)};Maria Souza;529.982.247-25;Família;2ª Câmara;Ativo;Bruno Costa;José;
3;P2;{cnj(3)};Padaria Sol Ltda;11.222.333/0001-81;Trabalhista;1ª VT;Arquivado;CARLA DIAS;Ana;
4;P3;{cnj(4)};João da Silva;;Cível;3ª Vara;Ativo;DR. JOSÉ ANTIGO;Banco;
"""
PRAZOS = f"""Id;Descrição;Data Fatal;Processo;Responsável;Situação
10;Contestação;25/03/2026;{cnj(1)};Bruno Costa;Pendente
11;Réplica;02/02/2026;{cnj(1)};Bruno Costa;Concluído
12;Recurso;05/03/2026;{cnj(2)};Bruno Costa;Pendente
13;;30/03/2026;{cnj(3)};;Pendente
14;Manifestação;20/03/2026;{cnj(99)};Bruno Costa;Pendente
"""


def arq(conteudo: str, nome: str = "processos.csv") -> Planilha:
    return Planilha(nome, io.BytesIO(conteudo.encode("cp1252")))


def excel(linhas: list[list], nome: str = "processos.xlsx") -> Planilha:
    livro = openpyxl.Workbook()
    for x in linhas:
        livro.active.append(x)
    saida = io.BytesIO()
    livro.save(saida)
    saida.seek(0)
    return Planilha(nome, saida)


def trazer(esc: Escritorio, conteudo, nome="processos.csv", sistema="Sistema Velho", **k):
    a = conteudo if isinstance(conteudo, Planilha) else arq(conteudo, nome)
    return importacao.trazer(esc.banco, esc.ana, sistema, a, **k)


def carteira(esc: Escritorio) -> str:
    """Os quatro processos gravados, com o Dr. José dado a Carla."""
    d = trazer(esc, PROCESSOS)
    d = importacao.ajustar(
        esc.banco, esc.ana, d["id"], ajustes={"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
    )
    importacao.gravar(esc.banco, esc.ana, d["id"])
    return d["id"]


def do_tipo(esc: Escritorio, tipo: str) -> dict[str, dict]:
    itens = caderno.buscar(esc.banco, esc.ana, tipo=tipo, limite=100)["itens"]
    return {x["titulo"]: x for x in itens}


def quantas(esc: Escritorio) -> int:
    with db.leitura(esc.banco) as con:
        return con.execute("SELECT COUNT(*) FROM nota WHERE arquivada = 0").fetchone()[0]


# ---------------------------------------------------------------- o critério da semana


def test_a_carteira_entra_e_os_totais_batem(esc: Escritorio):
    d = trazer(esc, PROCESSOS)
    r = d["resultado"]
    assert quantas(esc) == 0  # só ensaiou
    assert (r["linhas"], r["entram"], r["repetidas"], r["fora"]) == (4, 3, 0, 1)
    assert r["pessoas"] == [{"nome": "DR. JOSÉ ANTIGO", "linhas": 1}]

    d = importacao.ajustar(
        esc.banco, esc.ana, d["id"], ajustes={"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
    )
    novos = {t: n["novos"] for t, n in d["resultado"]["tipos"].items()}
    assert novos == {"cliente": 3, "caso": 3, "processo": 4}
    assert importacao.gravar(esc.banco, esc.ana, d["id"])["situacao"] == "gravada"
    assert {t: len(do_tipo(esc, t)) for t in novos} == novos

    casos = do_tipo(esc, "caso")
    maria = casos["Maria Souza x José"]["campos"]
    assert maria["responsavel"] == esc.bruno.pessoa_id
    assert maria["controlador"] == esc.dora.pessoa_id  # a única controladora
    assert casos["Padaria Sol Ltda x Ana"]["campos"]["situacao"] == "encerrado"
    assert casos["João da Silva x Banco"]["campos"]["responsavel"] == esc.carla.pessoa_id
    p = do_tipo(esc, "processo")
    assert p[cnj(1)]["caso_id"] == p[cnj(2)]["caso_id"]  # mesma pasta, mesmo caso
    assert maria["parte_contraria"] == "José"
    texto_da_nota = caderno.ler(esc.banco, esc.ana, p[cnj(1)]["id"])["corpo_md"]
    assert "Nota: combinar" in texto_da_nota  # coluna sem lugar próprio não se perde
    with db.leitura(esc.banco) as con:
        assert con.execute("SELECT COUNT(*) FROM importacao_linha").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM aviso").fetchone()[0] == 0  # sem enxurrada


def test_prazos_so_os_abertos_e_pedindo_conferencia(esc: Escritorio):
    carteira(esc)
    d = trazer(esc, PRAZOS, "prazos.csv")
    r = d["resultado"]
    assert (r["linhas"], r["entram"], r["fora"]) == (5, 3, 2)
    assert {m["motivo"]: m["linhas"] for m in r["motivos"]} == {
        "Já encerrado no sistema antigo": [3],
        "O processo ainda não está no Prumo": [6],
    }
    assert any("já vencida" in a["texto"] for a in r["alertas"])
    importacao.gravar(esc.banco, esc.ana, d["id"])
    prazos = do_tipo(esc, "prazo")
    c = prazos["Prazo: Contestação"]["campos"]
    assert (c["data_fatal"], c["situacao"]) == ("2026-03-25", "cadastrado")
    assert "sistema antigo" in c["memoria_calculo"]
    sem = prazos["Prazo: Prazo sem descrição no sistema antigo"]["campos"]
    assert sem["responsavel"] == esc.carla.pessoa_id  # herdou do caso
    # quem importou não confere a própria data; o responsável confere (R-03)
    with db.leitura(esc.banco) as con:
        assert trabalho.para_conferir(con, esc.ana) == []
        assert len(trabalho.para_conferir(con, esc.bruno)) == 2


# ---------------------------------------------------------------- trazer de novo


def test_trazer_de_novo_atualiza_sem_duplicar(esc: Escritorio):
    carteira(esc)
    antes = quantas(esc)
    d = trazer(esc, PROCESSOS.replace("1ª Vara", "5ª Vara"), sistema="SISTEMA velho")
    r = d["resultado"]
    assert r["pessoas"] == []  # lembrou quem é o Dr. José
    assert r["tipos"]["processo"] == {"novos": 0, "mudam": 1, "iguais": 3}
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert quantas(esc) == antes
    assert do_tipo(esc, "processo")[cnj(1)]["campos"]["orgao"] == "5ª Vara"


def test_o_que_a_equipe_mudou_no_prumo_fica(esc: Escritorio):
    carteira(esc)
    p = do_tipo(esc, "processo")[cnj(1)]
    caderno.atualizar(esc.banco, esc.bruno, p["id"], 1, {"orgao": "1ª Vara de Família"})
    d = trazer(esc, PROCESSOS.replace(";1ª Vara;", ";7ª Vara;").replace("CARLA DIAS", "Bruno"))
    dif = {(x["campo"], x["aqui"], x["la"]) for x in d["resultado"]["diferencas"]}
    assert dif == {
        ("orgao", "1ª Vara de Família", "7ª Vara"),
        ("responsavel", "Carla Dias", "Bruno Costa"),  # responsável só muda por `passar`
    }
    importacao.gravar(esc.banco, esc.ana, d["id"])
    assert do_tipo(esc, "processo")[cnj(1)]["campos"]["orgao"] == "1ª Vara de Família"


def test_data_que_muda_la_volta_a_pedir_conferencia(esc: Escritorio):
    carteira(esc)
    importacao.gravar(esc.banco, esc.ana, trazer(esc, PRAZOS, "prazos.csv")["id"])
    z = do_tipo(esc, "prazo")["Prazo: Contestação"]
    trabalho.conferir(esc.banco, esc.bruno, z["id"], True)
    novo = PRAZOS.replace("25/03/2026", "27/03/2026")
    d = trazer(esc, novo, "prazos.csv")
    assert d["resultado"]["tipos"]["prazo"] == {"novos": 0, "mudam": 1, "iguais": 2}
    importacao.gravar(esc.banco, esc.ana, d["id"])
    c = do_tipo(esc, "prazo")["Prazo: Contestação"]["campos"]
    assert (c["data_fatal"], c["situacao"]) == ("2026-03-27", "cadastrado")
    assert c["data_interna"] == "2026-03-25" and "memoria_calculo" not in c


def test_compara_o_que_fechou_la_e_o_que_sumiu(esc: Escritorio):
    carteira(esc)
    importacao.gravar(esc.banco, esc.ana, trazer(esc, PRAZOS, "prazos.csv")["id"])
    hoje = PRAZOS.replace("Bruno Costa;Pendente\n11", "Bruno Costa;Cumprido\n11")
    hoje = "\n".join(x for x in hoje.splitlines() if not x.startswith("12;"))
    r = trazer(esc, hoje, "prazos.csv")["resultado"]
    assert r["diferencas"] == [
        {"titulo": "Prazo: Contestação", "campo": "situação", "aqui": "aberto", "la": "encerrado"}
    ]
    assert (r["ausentes"], r["ausentes_exemplos"]) == (1, ["Prazo: Recurso"])


# ---------------------------------------------------------------- desfazer


def test_desfazer_volta_tudo_menos_o_que_ja_foi_usado(esc: Escritorio):
    i = carteira(esc)
    maria = do_tipo(esc, "caso")["Maria Souza x José"]["id"]
    caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Ligar", "quem": "Bruno", "caso": maria}
    )
    r = importacao.desfazer(esc.banco, esc.ana, i)
    assert (r["voltaram"], r["ficaram"]) == (8, 2)  # ficam o caso usado e a cliente dele
    assert set(do_tipo(esc, "cliente")) == {"Maria Souza"} and do_tipo(esc, "processo") == {}
    with pytest.raises(Conflito):
        importacao.desfazer(esc.banco, esc.ana, i)
    # dá para trazer outra vez, sem duplicar o que ficou
    d = trazer(esc, PROCESSOS)
    assert d["resultado"]["tipos"]["cliente"]["novos"] == 2


def test_desfazer_devolve_o_valor_de_antes(esc: Escritorio):
    carteira(esc)
    d = trazer(esc, PROCESSOS.replace("1ª Vara", "5ª Vara"))
    importacao.gravar(esc.banco, esc.ana, d["id"])
    importacao.desfazer(esc.banco, esc.ana, d["id"])
    assert do_tipo(esc, "processo")[cnj(1)]["campos"]["orgao"] == "1ª Vara"
    r = trazer(esc, PROCESSOS)["resultado"]
    assert r["tipos"]["processo"]["iguais"] == 4 and not r["total_diferencas"]


# ---------------------------------------------------------------- na dúvida, recusa


def test_mes_antes_do_dia_condena_a_coluna(esc: Escritorio):
    """05/03 entraria como 5 de março. Um 03/25 no arquivo mostra que é o contrário."""
    carteira(esc)
    r = trazer(esc, PRAZOS.replace("25/03/2026", "03/25/2026"), "prazos.csv")["resultado"]
    assert r["entram"] == 0 and any("mês/dia/ano" in m["motivo"] for m in r["motivos"])


def test_numero_arredondado_pelo_excel(esc: Escritorio):
    linhas = [["Processo", "Cliente", "Responsável"], [8.01234562025820e18, "Rui", "Bruno"]]
    r = trazer(esc, excel(linhas))["resultado"]
    assert "arredondou" in r["motivos"][0]["motivo"]


def test_xara_pede_cpf(esc: Escritorio):
    for quem in (esc.bruno, esc.ana):
        caderno.registrar(esc.banco, quem, "cliente", {"nome": "João da Silva"})
    r = trazer(esc, PROCESSOS.replace("DR. JOSÉ ANTIGO", "Bruno"))["resultado"]
    assert r["fora"] == 1 and "mais de um cliente" in r["motivos"][0]["motivo"]
    d = trazer(esc, "Nome;CPF\nJoão da Silva;\nJoão da Silva;529.982.247-25", "clientes.csv")
    assert d["resultado"]["fora"] == 2


def test_cliente_que_ja_estava_e_reconhecido(esc: Escritorio):
    c = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "MARIA SOUZA"})
    d = trazer(esc, "Nome;CPF;E-mail\nMaria Souza;52998224725;maria@exemplo.com", "clientes.csv")
    r = d["resultado"]
    assert r["tipos"]["cliente"] == {"novos": 0, "mudam": 1, "iguais": 0}
    assert "só pelo nome" in r["alertas"][0]["texto"]
    importacao.gravar(esc.banco, esc.ana, d["id"])
    campos = caderno.ler(esc.banco, esc.ana, c["id"])["campos"]
    assert campos["cpf_cnpj"] == "529.982.247-25" and campos["nome"] == "MARIA SOUZA"


def test_caso_sigiloso_entra_sigiloso(esc: Escritorio):
    texto_csv = f"Processo;Cliente;Responsável;Segredo de justiça\n{cnj(7)};Rita;Bruno;Sim"
    importacao.gravar(esc.banco, esc.ana, trazer(esc, texto_csv)["id"])
    assert caderno.buscar(esc.banco, esc.carla, tipo="processo")["itens"] == []
    assert len(caderno.buscar(esc.banco, esc.bruno, tipo="processo")["itens"]) == 1


def test_compromissos(esc: Escritorio):
    linhas = [
        ["Compromisso", "Data", "Hora", "Tipo", "Responsável"],
        ["Audiência da Maria", datetime(2026, 3, 20), "14:30", "Audiência", "Bruno"],
        ["Reunião antiga", datetime(2025, 3, 20), "09:00", "Reunião", "Bruno"],
        ["Sem hora", datetime(2026, 3, 21), None, "Reunião", "Bruno"],
    ]
    d = trazer(esc, excel(linhas, "agenda.xlsx"))
    assert d["assunto"] == "compromissos" and d["resultado"]["entram"] == 1
    importacao.gravar(esc.banco, esc.ana, d["id"])
    dias = agenda.listar(esc.banco, esc.bruno, pessoa="eu", inicio="2026-03-16", dias=7)
    assert "Audiência da Maria" in json.dumps(dias, ensure_ascii=False)


# ---------------------------------------------------------------- quem e quando


def test_quem_nao_cuida_do_cadastro_nao_importa(esc: Escritorio):
    i = trazer(esc, PROCESSOS)["id"]
    for quem in (esc.bruno, esc.caio, esc.robo):
        for f in (importacao.ver, importacao.gravar, importacao.desfazer, importacao.descartar):
            with pytest.raises(SemPermissao):
                f(esc.banco, quem, i)
        with pytest.raises(SemPermissao):
            importacao.listar(esc.banco, quem)


def test_so_grava_o_que_foi_visto(esc: Escritorio):
    d = trazer(esc, PROCESSOS)
    caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Padaria Sol Ltda"})
    with pytest.raises(Conflito, match="não seria o que você viu"):
        importacao.gravar(esc.banco, esc.ana, d["id"])
    assert do_tipo(esc, "processo") == {}
    importacao.gravar(esc.banco, esc.ana, d["id"])  # conferiu de novo; agora o ok vale
    assert len(do_tipo(esc, "processo")) == 3


def test_ajustes_recusam_engano(esc: Escritorio):
    d = trazer(esc, PROCESSOS)
    for k in (
        {"mapa": {"Não existe": "guardar"}},
        {"mapa": {"Vara": "tarefa.o_que"}},
        {"mapa": {"Vara": "caso.area", "Área": "caso.area"}},
        {"ajustes": {"cor": "azul"}},
        {"ajustes": {"assunto": "boletos"}},
    ):
        with pytest.raises(Invalido):
            importacao.ajustar(esc.banco, esc.ana, d["id"], **k)
    d = importacao.ajustar(esc.banco, esc.ana, d["id"], mapa={"Réu": "caso.titulo"})
    assert d["resultado"]["amostra"]
    d = importacao.ajustar(esc.banco, esc.ana, d["id"], mapa={"Nº do Processo": ""})
    assert "Número do processo" in d["faltam"][0]
    with pytest.raises(Invalido):
        importacao.gravar(esc.banco, esc.ana, d["id"])


# ---------------------------------------------------------------- arquivo


def test_planilha_com_titulo_abas_e_zeros(tmp_path):
    livro = openpyxl.Workbook()
    f = livro.active
    f.append(["Relatório de clientes"])
    f.append([])
    f.append(["Nome", "Nome", None, "Desde"])
    f.append(["Rui", "R.", 7, datetime(2020, 1, 2)])
    livro.create_sheet("Outra").append(["x"])
    caminho = tmp_path / "a.xlsx"
    livro.save(caminho)
    t = planilha.ler(caminho)
    assert t["colunas"] == ["Nome", "Nome (2)", "Coluna 3", "Desde"]
    assert t["linhas"] == [[4, ["Rui", "R.", "7", "2020-01-02"]]]
    assert "Outra" in t["avisos"][0]


def test_arquivo_que_nao_serve(tmp_path):
    for nome, conteudo in (
        ("a.xls", b"x"),
        ("a.pdf", b"x"),
        ("a.xlsx", b"isto nao e um excel"),
        ("a.csv", b""),
        ("a.csv", b"Nome;CPF\n"),
    ):
        caminho = tmp_path / nome
        caminho.write_bytes(conteudo)
        with pytest.raises(Invalido):
            planilha.ler(caminho)


def test_datas_como_a_pessoa_escreve():
    for escrito in ("25/03/2026", "25/3/26", "25.03.2026", "2026-03-25", "25-03-2026 00:00"):
        assert colunas.data_e_hora(escrito)[0] == "2026-03-25"
    assert colunas.data_e_hora("25/03/2026 às 14h30") == ("2026-03-25", "14:30")
    for estranho in ("31/02/2026", "25/03", "25/03/202", "25/03/20266", "amanhã", "46106"):
        with pytest.raises(colunas.Fora):
            colunas.data_e_hora(estranho)


def test_limpeza_dos_valores():
    n = cnj(801234)
    assert colunas.numero_do_processo(f"Proc. {n} (principal)") == (n, True)
    assert colunas.numero_do_processo(colunas.digitos(n).lstrip("0")) == (n, True)
    assert colunas.numero_do_processo("PA 123/2025") == ("PA 123/2025", True)
    assert colunas.cpf_cnpj("12ABC34501DE35") == "12.ABC.345/01DE-35"  # CNPJ com letras
    assert colunas.cpf_cnpj("111.111.111-11") is None
    assert [colunas.ja_encerrado(x) for x in ("Não cumprido", "Concluída", "", "???")] == [
        False,
        True,
        False,
        None,
    ]
    segredos = ("Senha do portal", "senha_pje", "accessToken", "PASSWORD", "Cookie", "minhasenha")
    assert all(map(colunas.e_segredo, segredos))
    comuns = ("Segredo de justiça", "Código", "Chave do caso", "Tokio", "Pasta", "Certificado")
    assert not any(map(colunas.e_segredo, comuns))


# ---------------------------------------------------------------- MCP e tela


async def test_pela_ia_do_socio(esc: Escritorio):
    with servir(esc) as url:
        async with (
            Client(url, auth=esc.tokens["ana"]) as ana,
            Client(url, auth=esc.tokens["bruno"]) as bruno,
        ):
            assert "/importar" in texto(await ana.call_tool("importar"))
            i = trazer(esc, PROCESSOS)["id"]
            r = texto(await ana.call_tool("importar", {"id": i}))
            assert "4 linhas = 3 entram + 0 repetidas + 1 fora" in r
            assert "529" not in r and "DR. JOSÉ ANTIGO (1)" in r
            ajustes = {"pessoas": {"DR. JOSÉ ANTIGO": "Carla"}}
            r = await ana.call_tool("importar", {"id": i, "ajustes": ajustes})
            assert "4 entram" in texto(r)
            r = await ana.call_tool("decidir", {"id": i, "decisao": "gravar"})
            assert "4 entraram" in texto(r)
            assert "Desfeito" in texto(
                await ana.call_tool("decidir", {"id": i, "decisao": "desfazer"})
            )
            with pytest.raises(ToolError, match="sócio"):
                await bruno.call_tool("importar", {"id": i})


def test_pela_tela(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as web:
        link = views.gerar(esc.banco, esc.ana, "importacao")["url"]
        caixa = link.replace("/importar", "/mais")
        assert "Trazer ou levar dados" in web.get(caixa).text
        ruim = PROCESSOS.replace("Padaria", "<script>x</script>")
        r = web.post(
            link,
            data={"sistema": "Velho"},
            files={"arquivo": ("processos.csv", ruim.encode("cp1252"))},
        ).json()
        html = web.get(r["ir"]).text
        assert "3 de 4 linhas entram" in html and "<script>x" not in html
        ajuste = {"ajustes": {"pessoas": {"DR. JOSÉ ANTIGO": esc.carla.pessoa_id}}}
        assert web.post(r["ir"] + "/ajustar", json=ajuste).status_code == 200
        r2 = web.post(r["ir"] + "/gravar", json={})
        assert "4 processos novos" in r2.json()["mensagem"]
        assert "4 de 4 linhas entraram" in web.get(r["ir"]).text
        assert web.post(r["ir"] + "/apagar", json={}).status_code == 422
        assert "Desfeito" in web.post(r["ir"] + "/desfazer", json={}).json()["mensagem"]
        # advogado não vê o botão nem abre a tela
        dele = views.gerar(esc.banco, esc.bruno, "caixa")["url"]
        assert "Trazer dados" not in web.get(dele).text
        assert web.get(dele.replace("/caixa", "/importar")).status_code == 403


def test_nome_ao_lado_do_cpf_e_o_cliente():
    mapa = colunas.sugerir(["NOME", "CPF/CNPJ", "PROCESSO", "CONTRA"], "processos")
    assert mapa["NOME"] == "cliente.nome" and mapa["CONTRA"] == "caso.parte_contraria"
    # sem o CPF, "nome" pode ser de qualquer um: pergunta
    assert colunas.sugerir(["NOME", "PROCESSO"], "processos")["NOME"] == colunas.GUARDAR
