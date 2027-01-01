"""As receitas da wiki: cada script sugerido roda aqui, com dado inventado (R-263 a R-265)."""

import csv
import io
import json
import sys
import urllib.error
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import Escritorio
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, StreamObject

from prumo import caderno, chamados, colunas, conexao, markdown, wiki
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app


def ler(esc, quem, nome=None) -> str:
    return markdown.pagina(wiki.ler(esc.banco, quem, nome), "https://prumo.exemplo/")


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    """Roda o script da receita como a IA rodaria: numa pasta, com argumentos."""
    monkeypatch.chdir(tmp_path)

    def _rodar(nome: str, *args: str, abrir=None):
        def sem_rede(*_, **__):
            raise AssertionError("o teste não vai à internet")

        monkeypatch.setattr("urllib.request.urlopen", abrir or sem_rede)
        monkeypatch.setattr("time.sleep", lambda _: None)
        monkeypatch.setattr(sys, "argv", [f"{nome}.py", *args])
        codigo = compile(wiki.script(f"receita-{nome}"), f"{nome}.py", "exec")
        exec(codigo, {"__name__": "__main__"})

    return _rodar


def tabela(nome: str) -> list[list[str]]:
    with open(nome, encoding="utf-8-sig", newline="") as arq:
        return list(csv.reader(arq, delimiter=";"))


def resposta(dado) -> io.BytesIO:
    return io.BytesIO(dado if isinstance(dado, bytes) else json.dumps(dado).encode())


# ---------------------------------------------------------------- na wiki


def test_a_pagina_lista_as_receitas_e_as_da_casa(esc: Escritorio):
    campos = {"assunto": "receita-alvará", "texto": "Peça o alvará assim que sair o depósito."}
    conexao.registrar(esc.banco, esc.ana, "orientacao", campos=campos)
    lista = ler(esc, esc.caio, "receitas")
    for nome in wiki.receitas():
        primeira = wiki.quando(nome).split('", ')[0].strip('"')
        assert f'**{nome}**: "{primeira}"' in lista  # só as duas primeiras: a página não cresce
    assert "**receita-alvara**" in lista and "Peça o alvará" in ler(esc, esc.eva, "receita-alvara")
    # a lista geral não cresce com elas
    assert "receita-calculo" not in ler(esc, esc.caio)


COM_SCRIPT = [x for x in wiki.receitas() if wiki.tem_script(x)]


def test_as_que_vao_sem_script(esc: Escritorio):
    """Cada tribunal desenha a sua tela. E abrir intimação lá começa o prazo (R-278). As outras são
    passo a passo: quem faz é gente, ou a IA com o que já tem (R-427)."""
    so_passos = {"indisponivel", "audiencia", "ferramentas", "equipe-de-ias"}
    so_passos |= {"correspondente"}
    assert set(wiki.receitas()) - set(COM_SCRIPT) == {
        "receita-acervo",
        *(f"receita-{x}" for x in so_passos),
    }
    for x in so_passos:
        dito = ler(esc, esc.bruno, x)  # sem o "receita-": é assim que se pede
        assert dito.startswith("# ") and "/receitas/" not in dito and len(dito) < 6_000
    dito = ler(esc, esc.bruno, "receita-acervo")
    assert "não abra intimação" in dito and "11.419" in dito and "/receitas/" not in dito
    cabecalho = "Número do processo;Cliente;Parte contrária;Vara;Classe;Sistema;Sigiloso"
    assert cabecalho in dito  # o que ela manda copiar é o que o Prumo entende
    destinos = colunas.sugerir(cabecalho.split(";"), "processos")
    assert all(destinos.values()), destinos


@pytest.mark.parametrize("nome", COM_SCRIPT)
def test_receita_tem_caminho_cuidado_e_script(esc: Escritorio, nome):
    dito = ler(esc, esc.bruno, nome)
    curto = nome.removeprefix(wiki.RECEITA)
    assert dito.startswith("# ") and len(wiki.quando(nome)) > 20 and len(dito) < 6_000
    assert f"https://prumo.exemplo/receitas/{curto}.py" in dito and f"uv run {curto}.py" in dito
    script = wiki.script(nome)
    assert script in dito and script.startswith("# /// script")
    # nunca por cima do que existe, nem apaga, nem chama outro programa
    for perigo in ('"w"', '"wb"', "unlink", "rmtree", "os.remove", "subprocess", "rename"):
        assert perigo not in script, perigo


def test_nome_curto_e_regra_da_casa_na_receita(esc: Escritorio):
    campos = {"assunto": "receita-calculo", "texto": "Aqui a memória vai em PDF."}
    conexao.registrar(esc.banco, esc.dora, "orientacao", campos=campos)
    assert ler(esc, esc.bruno, "calculo") == ler(esc, esc.bruno, "receita-calculo")
    assert "> Aqui a memória vai em PDF." in ler(esc, esc.bruno, "calculo")
    with pytest.raises(Invalido):
        ler(esc, esc.bruno, "receita-planeta")


def test_endereco_publico_entrega_o_mesmo_script(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, url_publica="https://prumo.exemplo"))) as c:
        lista = c.get("/receitas")
        assert lista.status_code == 200 and "https://prumo.exemplo/receitas/NOME.md" in lista.text
        for nome in wiki.receitas():
            curto = nome.removeprefix(wiki.RECEITA)
            if nome in COM_SCRIPT:
                assert c.get(f"/receitas/{curto}.py").text == wiki.script(nome)
            assert c.get(f"/receitas/{curto}.md").text.startswith(wiki.texto(nome))
        for fora in ("planeta.py", "planeta.md", "..%2Fcasa.md"):
            assert c.get(f"/receitas/{fora}").status_code == 404


# ---------------------------------------------------------------- cálculo


def banco_central(series: dict[str, dict[str, str]]):
    def abrir(url, timeout):
        for numero, meses in series.items():
            if f"sgs.{numero}/" in url:
                if not meses:
                    raise urllib.error.HTTPError(url, 404, "nada", {}, None)
                return resposta([{"data": f"01/{m}", "valor": v} for m, v in meses.items()])
        raise AssertionError(url)

    return abrir


def test_calculo_corrige_e_soma_juros_por_dia(rodar, capsys):
    abrir = banco_central(
        {
            "433": {"07/2024": "1.00", "08/2024": "-0.50", "09/2024": "2.00"},
            "29543": {"08/2024": "0.62", "09/2024": "0.60"},
        }
    )
    args = ("1000", "2024-07-15", "2024-10-01", "--indice", "ipca")
    rodar("calculo", *args, "--juros", "2024-08-01:1", "--juros", "2024-08-30:legal", abrir=abrir)
    # 1000 × 1,01 × 0,995 × 1,02 = 1025,05; juros 29/31 de 1% + 2/31 de 0,62% + 0,60%
    pct = Decimal(29) / 31 + Decimal("0.62") * 2 / 31 + Decimal("0.60")
    em_juros = (Decimal("1025.05") * pct / 100).quantize(Decimal("0.01"))
    assert f"Corrigido: 1025.05  Juros ({pct:.4f}%): {em_juros}" in capsys.readouterr().out
    assert tabela("memoria-de-calculo.csv")[-1][-1] == str(Decimal("1025.05") + em_juros)


@pytest.mark.parametrize("meses", [{}, {"07/2024": "1.00"}])
def test_calculo_sem_indice_publicado_para_e_diz(rodar, meses):
    """Nunca devolve o valor sem corrigir como se estivesse certo."""
    args = ("1000", "2024-07-15", "2024-10-01", "--indice", "ipca")
    with pytest.raises(SystemExit, match="ainda não saiu"):
        rodar("calculo", *args, abrir=banco_central({"433": meses}))
    assert not Path("memoria-de-calculo.csv").exists()


def test_calculo_taxa_legal_so_depois_da_lei(rodar):
    args = ("1000", "2024-07-15", "2024-10-01", "--indice", "nenhum", "--juros")
    with pytest.raises(SystemExit, match="30/08/2024"):
        rodar("calculo", *args, "2024-07-15:legal", abrir=banco_central({}))
    with pytest.raises(SystemExit, match="ainda não saiu"):
        rodar("calculo", *args, "2024-08-30:legal", abrir=banco_central({"29543": {}}))


# ---------------------------------------------------------------- processos e diário

NUMEROS = ["0800001-11.2024.8.20.5001", "0800002-22.2024.8.20.5001", "0800003-33.2024.8.20.5001"]


def datajud(respostas: list[dict]):
    pedidos = []

    def abrir(pedido, timeout):
        if "acesso" in pedido.full_url:
            return resposta(f"<code>APIKey {'x' * 50}==</code>".encode())
        assert pedido.get_header("Authorization") == f"APIKey {'x' * 50}=="
        pedidos.append((pedido.full_url, json.loads(pedido.data)))
        return resposta(respostas.pop(0))

    return abrir, pedidos


def achou(*numeros, failed=0) -> dict:
    fontes = [
        {
            "numeroProcesso": "".join(x for x in n if x.isdigit()),
            "classe": {"nome": classe},
            "assuntos": [[{"nome": "Dano moral"}], {"nome": "Contratos"}],
            "orgaoJulgador": {"nome": vara},
            "dataAjuizamento": dia,
            "movimentos": [{"dataHora": quando}],
        }
        for n in numeros
        for classe, vara, dia, quando in (
            ("Apelação", "Gabinete 3", "20250202000000", "2025-03-01"),
            ("Procedimento Comum", "2ª Vara Cível", "20240105103000", "2025-09-01"),
        )
    ]
    return {"_shards": {"failed": failed}, "hits": {"hits": [{"_source": x} for x in fontes]}}


def test_processos_pergunta_de_novo_e_diz_o_que_faltou(rodar, capsys):
    Path("numeros.txt").write_text("\n".join([*NUMEROS, "0000001-11.2020.1.00.0000"]))
    abrir, pedidos = datajud([achou(NUMEROS[0]), achou(NUMEROS[1])])
    rodar("processos", "numeros.txt", abrir=abrir)
    # um pedido só para os três; o segundo, só com os que faltaram
    assert [len(p["query"]["bool"]["should"]) for _, p in pedidos] == [3, 2]
    assert "api_publica_tjrn/" in pedidos[0][0]
    linhas = tabela("processos.csv")
    assert linhas[1][1:] == [
        "Procedimento Comum",
        "Dano moral; Contratos",
        "2ª Vara Cível",
        "2024-01-05",
    ]
    assert len(linhas) == 3
    dito = capsys.readouterr().out
    assert "4 números. Ficaram de fora 2" in dito
    assert "08000033320248205001: não achado" in dito and "tribunal fora desta consulta" in dito


def test_processos_resposta_pela_metade_nao_e_nao_achado(rodar, capsys):
    Path("numeros.txt").write_text(NUMEROS[0])
    abrir, _ = datajud([achou(failed=1)])
    rodar("processos", "numeros.txt", abrir=abrir)
    dito = capsys.readouterr().out
    assert "NÃO CONSULTADO" in dito and "não achado" not in dito


def test_coletor_ensaia_manda_em_partes_e_diz_o_que_ficou_fora(rodar, capsys, monkeypatch):
    monkeypatch.setenv("PRUMO_ENDERECO", "https://prumo.exemplo/agente/abc")
    pedidos = []

    def abrir(pedido, timeout):
        d = json.loads(pedido.data)
        pedidos.append((pedido.full_url, d))
        n = len(d["linhas"])
        fora = [{"quantos": 1, "motivo": "Falta `data`.", "como": "", "linhas": [2]}]
        return resposta({"itens": n, "novos": n - 1, "repetidos": 0, "fora": fora})

    linhas = ["processo;data;texto", *(f'n{i};2026-03-10;"a\nb"' for i in range(501))]
    Path("lidas.csv").write_text("\n".join(linhas))
    rodar("coletor", "movimentacoes", "lidas.csv", "--sistema", "PJe", abrir=abrir)
    ((url, d),) = pedidos
    assert url.endswith("/abc/dados") and d["ensaio"] is True and len(d["linhas"]) == 5
    assert d["linhas"][0] == {"processo": "n0", "data": "2026-03-10", "texto": "a\nb"}
    assert "nada foi gravado" in capsys.readouterr().out
    rodar("coletor", "movimentacoes", "lidas.csv", "--sistema", "PJe", "--gravar", abrir=abrir)
    assert [len(d["linhas"]) for _, d in pedidos[1:]] == [500, 1]
    assert not any("ensaio" in d for _, d in pedidos[1:])
    dito = capsys.readouterr().out
    assert "501 itens lidos, 2 de fora" in dito and "Itens: 502" in dito


def test_planilha_de_processos_entra_no_prumo_sem_ajuste(rodar):
    Path("numeros.txt").write_text(NUMEROS[0])
    rodar("processos", "numeros.txt", abrir=datajud([achou(NUMEROS[0])])[0])
    cabecalho = tabela("processos.csv")[0]
    assert sorted(colunas.sugerir(cabecalho, "processos").values()) == sorted(
        ["processo.numero", "processo.classe", "processo.assunto", "processo.orgao"]
        + ["processo.ajuizado_em"]
    )


def test_diario_traz_todas_as_paginas_e_avisa_se_faltou(rodar, capsys):
    item = {
        "data_disponibilizacao": "2026-01-05",
        "numeroprocessocommascara": NUMEROS[0],
        "destinatarios": [{"nome": "EMPRESA EXEMPLO"}],
        "texto": "<style>p{}</style><p>Intime-se &amp; cumpra-se</p>",
    }
    paginas = [{"count": 105, "items": [item] * 100}, {"count": 105, "items": [item] * 3}]
    args = ("--nomeParte", "EMPRESA EXEMPLO", "--desde", "2026-01-01")
    rodar("diario", *args, abrir=lambda *_, **__: resposta(paginas.pop(0)))
    assert len(tabela("publicacoes.csv")) == 104
    assert tabela("publicacoes.csv")[1][-1] == "Intime-se & cumpra-se"
    assert "diz ter 105 e vieram 103" in capsys.readouterr().out


def test_diario_recusado_na_nuvem_e_dito(rodar):
    def recusa(pedido, timeout):
        raise urllib.error.HTTPError(pedido.full_url, 403, "não", {}, None)

    with pytest.raises(SystemExit, match="computador comum, no Brasil"):
        rodar("diario", "--numeroOab", "1", "--ufOab", "RN", "--desde", "2026-01-01", abrir=recusa)
    with pytest.raises(SystemExit, match="ao menos um nome"):
        rodar("diario", "--siglaTribunal", "TJRN", "--desde", "2026-01-01")


# ---------------------------------------------------------------- arquivos


def pdf(nome: str, paginas: int, peso: int = 100_000) -> None:
    w = PdfWriter()
    for i in range(paginas):
        conteudo = StreamObject()
        conteudo._data = b"%" + bytes([65 + i]) * peso
        folha = w.add_blank_page(595 + i, 842)
        folha[NameObject("/Contents")] = w._add_object(conteudo)
    w.write(nome)


def test_pdf_junta_divide_e_nao_perde_pagina(rodar, capsys):
    pdf("a.pdf", 4)
    pdf("b.pdf", 3)
    antes = Path("a.pdf").read_bytes()
    rodar("pdf", "--limite", "0.25", "--saida", "junto", "a.pdf", "b.pdf")
    partes = sorted(Path().glob("junto-*.pdf"))
    assert all(p.stat().st_size <= 250_000 for p in partes) and len(partes) == 4
    larguras = [int(f.mediabox.width) for p in partes for f in PdfReader(p).pages]
    assert larguras == [595, 596, 597, 598, 595, 596, 597]  # na ordem, sem faltar
    assert Path("a.pdf").read_bytes() == antes
    with pytest.raises(FileExistsError):
        rodar("pdf", "--limite", "0.25", "--saida", "junto", "a.pdf", "b.pdf")
    with pytest.raises(SystemExit, match="Uma página sozinha"):
        rodar("pdf", "--limite", "0.05", "--saida", "outro", "a.pdf")


def modelo() -> None:
    doc = Document()
    p = doc.add_paragraph("Outorgante: {{no")
    p.add_run("me}}").bold = True  # o Word parte o campo em pedaços
    p.add_run(", CPF {{ cpf }}, de novo {{nome}}.")
    doc.add_table(1, 1).cell(0, 0).text = "{{nome}}"
    doc.sections[0].header.paragraphs[0].text = "Lima, {{cidade}}"
    doc.save("modelo.docx")


def test_documento_preenche_corpo_tabela_e_timbre(rodar):
    modelo()
    maria = {"arquivo": "proc-maria", "nome": "Maria Exemplo", "cpf": "000", "cidade": "Natal"}
    Path("dados.json").write_text(json.dumps([maria]))
    rodar("documento", "modelo.docx", "dados.json")
    doc = Document("proc-maria.docx")
    assert doc.paragraphs[0].text == "Outorgante: Maria Exemplo, CPF 000, de novo Maria Exemplo."
    assert doc.tables[0].cell(0, 0).text == "Maria Exemplo"
    assert doc.sections[0].header.paragraphs[0].text == "Lima, Natal"


def test_documento_com_dado_faltando_nao_gera_nenhum(rodar):
    modelo()
    inteiro = {"arquivo": "um", "nome": "Um", "cpf": "1", "cidade": "Natal"}
    Path("dados.json").write_text(json.dumps([inteiro, {"arquivo": "dois", "nome": "Dois"}]))
    with pytest.raises(SystemExit, match="dois: falta cidade, cpf"):
        rodar("documento", "modelo.docx", "dados.json")
    assert not Path("um.docx").exists()


def test_pasta_lista_tudo_ate_o_que_nao_abre(rodar, capsys):
    Path("doc").mkdir()
    Path("doc/ruim.pdf").write_bytes(b"nada")
    Path("doc/foto.jpg").write_bytes(b"x")
    Path("doc/nota.txt").write_text(f"Processo {NUMEROS[0]}", encoding="utf-8")
    pdf("doc/papel.pdf", 1, 1)
    rodar("pasta", "doc")
    achado = {x[0]: x[1:] for x in tabela("pasta.csv")[1:]}
    assert achado["nota.txt"][:2] == ["lido", NUMEROS[0]]
    assert achado["papel.pdf"][0] == "imagem" and achado["foto.jpg"][0] == "não abro este tipo"
    assert achado["ruim.pdf"][0].startswith("NÃO ABRIU")
    assert "NÃO ABRIU" in capsys.readouterr().out


# ---------------------------------------------------------------- a wiki cresce (R-266 a R-268)

ALVARA = "Quando a pessoa diz: cadê o alvará?\n1. Confira o depósito.\n2. Peça a expedição."


def sugerir(esc, quem, assunto="receita-alvara", texto=ALVARA, **mais):
    campos = {"assunto": assunto, "texto": texto, **mais}
    return conexao.registrar(esc.banco, quem, "orientacao", campos=campos)


def motivos(esc, quem) -> list[str]:
    return [x["motivo"] for x in conexao.onde_estamos(esc.banco, quem)["novidades"]]


def test_colega_sugere_e_todos_veem_que_ninguem_conferiu(esc: Escritorio):
    # nem dizendo que já vale: quem decide isso é sócio ou controladoria
    sugerir(esc, esc.caio, situacao="valendo")
    for quem in (esc.ana, esc.bruno, esc.eva, esc.caio):
        dito = ler(esc, quem, "alvara")
        assert "Sugestão de Caio" in dito and "Ninguém conferiu" in dito and "> 1. Confira" in dito
        assert "Regra da casa" not in dito
        assert ("Consolidar" in dito) == (quem is esc.ana)
    lista = ler(esc, esc.bruno, "receitas")
    assert "Sugeridas por colegas" in lista and "(de Caio" in lista and "cadê o alvará?" in lista
    # não conta como regra da casa, e a IA de fora não recebe o que ninguém conferiu
    assert conexao.onde_estamos(esc.banco, esc.bruno)["regras_da_casa"] == []
    assert "alvara" not in ler(esc, esc.robo, "receitas")
    with pytest.raises(Invalido):
        ler(esc, esc.robo, "receita-alvara")
    # quem decide fica sabendo, e continua vendo até decidir
    assert "receita_sugerida" in motivos(esc, esc.ana) and "receita_sugerida" in motivos(
        esc, esc.dora
    )
    assert "receita_sugerida" not in motivos(esc, esc.bruno)
    conexao.marcar_visto(esc.banco, esc.ana)
    assert any("receita-alvara" in x for x in conexao.onde_estamos(esc.banco, esc.ana)["alertas"])


def test_consolidar_vira_da_casa_com_o_credito(esc: Escritorio):
    r = sugerir(esc, esc.bruno)
    with pytest.raises(SemPermissao):
        caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, {"situacao": "valendo"})
    with pytest.raises(SemPermissao):  # cada um muda a sua
        caderno.atualizar(esc.banco, esc.eva, r["id"], 1, {"texto": "Outra coisa."})
    caderno.atualizar(esc.banco, esc.bruno, r["id"], 1, {"texto": ALVARA + "\n3. Avise."})
    novo = {"situacao": "valendo", "texto": ALVARA + "\n3. Avise o cliente."}
    caderno.atualizar(esc.banco, esc.dora, r["id"], 2, novo)
    dito = ler(esc, esc.eva, "receita-alvara")
    assert "Regra da casa" in dito and "3. Avise o cliente." in dito and "Sugestão" not in dito
    assert "**receita-alvara** (de Bruno" in ler(esc, esc.robo, "receitas")
    assert "receita_aceita" in motivos(esc, esc.bruno) and "orientacao" in motivos(esc, esc.eva)
    assert conexao.onde_estamos(esc.banco, esc.ana)["alertas"] == []
    with pytest.raises(SemPermissao):  # valendo, já não é só dele
        caderno.atualizar(esc.banco, esc.bruno, r["id"], 3, {"texto": "x"})
    with pytest.raises(Invalido, match="não volta a ser sugestão"):
        caderno.atualizar(esc.banco, esc.ana, r["id"], 3, {"situacao": "sugestao"})


def test_varias_sugestoes_da_mesma_receita_se_juntam_numa(esc: Escritorio):
    """Melhorar a que vem pronta, ou a da casa, também é sugestão."""
    da_casa = sugerir(esc, esc.ana, "receita-pdf", "O nosso limite é 5 MB.")
    a, b = (sugerir(esc, q, "receita-pdf", f"Dica {q.nome}.") for q in (esc.bruno, esc.eva))
    with pytest.raises(Conflito, match="já sugeriu"):
        sugerir(esc, esc.bruno, "receita-pdf", "Mais uma.")
    dito = ler(esc, esc.dora, "pdf")
    assert wiki.script("receita-pdf") in dito and "5 MB" in dito
    assert "Dica Bruno" in dito and "Dica Eva" in dito and "junte ao texto da casa" in dito
    with pytest.raises(Conflito) as erro:
        caderno.atualizar(esc.banco, esc.dora, a["id"], 1, {"situacao": "valendo"})
    assert (
        da_casa["id"] in erro.value.como_texto() and "feche a sugestão" in erro.value.como_texto()
    )
    caderno.atualizar(esc.banco, esc.dora, da_casa["id"], 1, {"texto": "5 MB. Dica dos dois."})
    for x in (a, b):
        caderno.atualizar(esc.banco, esc.dora, x["id"], 1, {"texto": None})
    assert "Sugestão de" not in ler(esc, esc.dora, "pdf")
    assert "receita_fechada" in motivos(esc, esc.bruno)


def test_receita_nao_leva_dado_de_cliente(esc: Escritorio):
    esc.caso_completo()
    cliente = "João da Silva"
    for ruim in (f"Como fiz para {cliente}.", f"Processo {NUMEROS[0]}.", "CPF 123.456.789-09"):
        with pytest.raises(Invalido, match="dado de cliente"):
            sugerir(esc, esc.ana, texto=ruim)
    sugerir(esc, esc.bruno, texto="Balcão virtual: https://www.tjrn.jus.br, peça para a Eva.")


def test_comentario_de_quem_usou_aparece_na_receita(esc: Escritorio):
    r = sugerir(esc, esc.bruno)
    conexao.registrar(
        esc.banco, esc.caio, "comentario", campos={"sobre": r["id"]}, corpo_md="Serviu."
    )
    for quem in (esc.ana, esc.bruno, esc.dora):
        dito = ler(esc, quem, "alvara")
        assert "Caio" in dito and "comentou: Serviu." in dito


def test_receita_para_todos_os_escritorios_vai_por_chamado(esc: Escritorio):
    casa = {"repo": "x/y", "escritorio": "Lima Advocacia"}
    texto = 'Consulta: urlopen("https://api.bcb.gov.br/dados/serie/11/dados")'
    r = chamados.abrir(esc.banco, esc.bruno, "receita", "Correção pela Selic", texto, **casa)
    assert r["titulo"] == "[Receita] Correção pela Selic" and "api.bcb.gov.br" in r["corpo"]
    for ruim in (
        "https://drive.google.com/abc",
        "https://api.tjrn.jus.br/busca?nome=Fulano",
        "https://tjrn.jus.br.golpe.com/x",
        "https://tjrn.jus.br/08000011120248205001",
    ):
        with pytest.raises(Invalido, match="link|número de processo"):
            chamados.abrir(esc.banco, esc.bruno, "receita", "Consulta", ruim, **casa)
    with pytest.raises(Invalido, match="link"):  # erro e ideia seguem sem link nenhum
        chamados.abrir(esc.banco, esc.bruno, "ideia", "Consulta", texto, **casa)


def test_miniapp_demo_sem_chave(rodar, monkeypatch):
    monkeypatch.delenv("PRUMO_TOKEN", raising=False)
    rodar("miniapp", "--demo")
    arquivo = Path("custo.html")
    assert "90 minutos" in arquivo.read_text()
    with pytest.raises(SystemExit, match="outra pasta"):
        rodar("miniapp", "--demo")


def test_miniapp_le_uma_ficha(esc, rodar, monkeypatch):
    from prumo import chaves, pessoas

    nota = conexao.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        campos={
            "o_que": "Conteúdo protegido",
            "quem": "Bruno",
            "ate_quando": "2099-01-01",
            "duracao_min": 45,
        },
    )
    chave = pessoas.criar_token(esc.banco, esc.bruno.pessoa_id, "leitura", "Custos")
    monkeypatch.setenv("PRUMO_URL", "https://prumo.exemplo")
    monkeypatch.setenv("PRUMO_TOKEN", chave)
    with TestClient(criar_app(Config(banco=esc.banco))) as api:

        class Conexao:
            def __init__(self, host, porta, timeout):
                assert host == "prumo.exemplo"

            def request(self, metodo, caminho, headers):
                assert metodo == "GET" and caminho == "/v1/notas/" + nota["id"]
                self.r = api.get(caminho, headers=headers)

            def getresponse(self):
                self.r.status = self.r.status_code
                return self.r

            def close(self):
                pass

        monkeypatch.setattr("http.client.HTTPSConnection", Conexao)
        rodar("miniapp", nota["id"])
        html = Path("custo.html").read_text()
        assert "45 minutos" in html and chave not in html and "Conteúdo protegido" not in html
        assert pessoas.revogar_token(esc.banco, chaves.comeco(chave)) == 1
        with pytest.raises(SystemExit, match="401"):
            rodar("miniapp", nota["id"])


def test_miniapp_recusa_http(rodar, monkeypatch):
    monkeypatch.setenv("PRUMO_URL", "http://prumo.exemplo")
    monkeypatch.setenv("PRUMO_TOKEN", "exemplo")
    with pytest.raises(SystemExit, match="HTTPS"):
        rodar("miniapp", "item")
    assert not Path("custo.html").exists()
