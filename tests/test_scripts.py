"""Scripts do escritório, coleta e arrumação do cadastro (R-151 a R-157)."""

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import timedelta

import pytest
from conftest import Escritorio
from fastmcp import Client
from test_mcp import servir, texto

from pauta import (
    arrumacao,
    caderno,
    coleta,
    conexao,
    contexto,
    db,
    diario,
    importacao,
    painel,
    scripts,
    views,
)
from pauta.config import Config
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from pauta.relogio import hoje

BOM = '''# /// script
# dependencies = ["httpx"]
# ///
"""Mostra os clientes sem telefone."""
import json
for c in json.load(open("cliente.json")):
    if not c["campos"].get("telefone"):
        print(json.dumps({"tipo": "aviso", "texto": c["titulo"]}))
'''
NUMERO = "0801234-56.2025.8.20.0001"  # o do caso_completo


@pytest.fixture
def esc(esc: Escritorio) -> Escritorio:
    """Aqui todos usam scripts: quem não usa tem o próprio teste (R-158)."""
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET usa_scripts = 1 WHERE papel != 'agente'")
    return esc


def linhas(*itens: dict) -> bytes:
    return "\n".join(json.dumps(x, ensure_ascii=False) for x in itens).encode()


def rodou(esc: Escritorio, quem, nome="sem_telefone", versao=1, *itens):
    itens = itens or ({"tipo": "aviso", "texto": "ok"},)
    return coleta.receber(esc.banco, quem, nome, versao, linhas(*itens))


def campos(esc: Escritorio, i: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, i)["campos"]


def datajud(numero=NUMERO, dia="2026-11-20T10:00:00.000Z", codigo=51, **fonte) -> dict:
    movimento = {
        "codigo": codigo,
        "nome": "Conclusão",
        "dataHora": dia,
        "complementosTabelados": [{"nome": "para decisão"}],
    }
    return {
        "fonte": "datajud",
        "entidade": numero,
        "tipo": "captura",
        "conteudo": {
            "hits": [
                {
                    "_source": {
                        "classe": {"nome": "Procedimento Comum Cível"},
                        "orgaoJulgador": {"nome": "15ª VARA CÍVEL"},
                        "sistema": {"nome": "Inválido"},
                        "assuntos": [[{"nome": "Dano Moral"}], {"nome": "Dano Material"}],
                        "dataAjuizamento": "20250110152943",
                        "movimentos": [movimento],
                        **fonte,
                    }
                }
            ]
        },
    }


def djen(codigo: int, dia=None, texto="Intime-se a parte autora para réplica.", numero=NUMERO):
    item = {
        "id": codigo,
        "data_disponibilizacao": (dia or hoje()).isoformat(),
        "siglaTribunal": "TJRN",
        "texto": texto,
        "numeroprocessocommascara": numero,
    }
    return {
        "fonte": "djen",
        "entidade": numero,
        "tipo": "publicacao",
        "conteudo": {"count": 1, "items": [item]},
    }


# ---------------------------------------------------------------- a biblioteca


def test_recomendados_vem_com_o_programa_e_rodam_sozinhos(esc: Escritorio):
    d = scripts.listar(esc.banco, esc.bruno)
    assert {x["nome"] for x in d["itens"]} == {"datajud", "djen", "djen_caderno"}
    for nome in scripts.recomendados():
        lido = scripts.examinar(scripts.obter(esc.banco, esc.bruno, nome)["codigo"])
        assert "jus.br" in lido["faz"][0] and "httpx" in " ".join(lido["faz"])
        r = subprocess.run(
            [sys.executable, str(scripts.PASTA / f"{nome}.py"), "--help"], capture_output=True
        )
        assert r.returncode == 0


def test_versao_vale_so_para_o_autor_ate_rodar_e_um_socio_aprovar(esc: Escritorio):
    b = esc.banco
    r = scripts.salvar(b, esc.bruno, "sem_telefone", BOM, "Lista clientes sem telefone")
    assert r["versao"] == 1 and "só para você" in r["mensagem"]
    assert scripts.obter(b, esc.bruno, "sem_telefone.py")["codigo"] == BOM
    with pytest.raises(NaoEncontrado):
        scripts.obter(b, esc.carla, "sem_telefone")
    with pytest.raises(Conflito, match="não rodou"):
        scripts.aprovar(b, esc.ana, "sem_telefone", 1)
    with db.leitura(b) as con:
        assert scripts.alertas(con, esc.ana) == []
    rodou(esc, esc.bruno, "sem_telefone", 1, {"tipo": "falha", "motivo": "faltou o arquivo"})
    with pytest.raises(Conflito, match="não rodou"):  # falhar não é ensaio
        scripts.aprovar(b, esc.ana, "sem_telefone", 1)
    rodou(esc, esc.bruno)
    assert any("sem_telefone espera" in a for a in conexao.onde_estamos(b, esc.ana)["alertas"])
    assert any("sem_telefone espera" in a for a in painel.ver(b, esc.ana)["alertas"])
    with pytest.raises(SemPermissao):
        scripts.aprovar(b, esc.bruno, "sem_telefone", 1)
    scripts.aprovar(b, esc.ana, "sem_telefone", 1)
    assert scripts.obter(b, esc.carla, "sem_telefone")["versao"] == 1

    # ajuste da Carla: só ela usa; os outros seguem na aprovada
    scripts.salvar(b, esc.carla, "sem_telefone", trocas=[['"telefone"', '"email"']], mudou="e-mail")
    assert scripts.obter(b, esc.carla, "sem_telefone")["versao"] == 2
    assert scripts.obter(b, esc.bruno, "sem_telefone")["versao"] == 1
    espera = scripts.listar(b, esc.ana)["esperam"][0]
    assert (
        espera["quem"] == "Carla Dias"
        and '+    if not c["campos"].get("email"):' in (espera["diferenca"])
    )
    rodou(esc, esc.carla, "sem_telefone", 2)
    scripts.aprovar(b, esc.ana, "sem_telefone", 2)
    assert scripts.obter(b, esc.bruno, "sem_telefone")["versao"] == 2
    # e voltar atrás: vale para todos, inclusive para quem fez a versão retirada
    scripts.aprovar(b, esc.ana, "sem_telefone", 1)
    assert {scripts.obter(b, q, "sem_telefone")["versao"] for q in (esc.bruno, esc.carla)} == {1}
    scripts.aposentar(b, esc.ana, "sem_telefone")
    with pytest.raises(NaoEncontrado):
        scripts.obter(b, esc.bruno, "sem_telefone")


def test_ajustar_um_recomendado_e_voltar_a_ele(esc: Escritorio):
    b = esc.banco
    r = scripts.salvar(b, esc.ana, "datajud", trocas=[["TENTATIVAS = 4", "TENTATIVAS = 6"]])
    assert r["versao"] == 1
    assert "TENTATIVAS = 4" in scripts.obter(b, esc.bruno, "datajud")["codigo"]
    rodou(esc, esc.ana, "datajud", 1)
    scripts.aprovar(b, esc.ana, "datajud", 1)
    assert "TENTATIVAS = 6" in scripts.obter(b, esc.bruno, "datajud")["codigo"]
    with db.transacao(b) as con:  # o Pauta foi atualizado e trouxe outro recomendado
        con.execute("UPDATE script_versao SET base = 'outro'")
    assert scripts.obter(b, esc.bruno, "datajud")["recomendado_mudou"]
    scripts.aprovar(b, esc.ana, "datajud", 0)
    assert scripts.obter(b, esc.bruno, "datajud")["situacao"] == "recomendada"


@pytest.mark.parametrize(
    ("codigo", "motivo"),
    [
        ("print(", "linha 1"),
        ("", "Falta o código"),
        ('TOKEN = "abcd1234efgh"', "senha"),
        ('h = {"api_key": "abcd1234efgh"}', "senha"),
        ('url = "https://x.br/scripts/' + "a" * 32 + '/entregar"', "link pessoal"),
        ('cpf = "529.982.247-25"', "CPF"),
        ('n = "0800001-14.2025.8.20.0001"', "número de processo"),
        ("(" * 5000, "não entende"),
    ],
)
def test_codigo_recusado(codigo: str, motivo: str):
    if "0800001" in codigo:  # acha o dígito certo para um número inventado
        base = "0800001" + "20258200001"
        codigo = f'n = "0800001-{98 - int(base) * 100 % 97:02d}.2025.8.20.0001"'
    with pytest.raises(Invalido, match=motivo):
        scripts.examinar(codigo)


def test_o_socio_le_o_que_o_script_faz():
    d = scripts.examinar(
        "import subprocess, os, shutil\n"
        'subprocess.run(["x"]); shutil.rmtree("a"); eval("1")\n'
        'os.environ["DATAJUD_API_KEY"]; open("a.csv", "w")\n'
        'u = "https://exemplo.gov.br/api"\n'
    )
    assert "exemplo.gov.br" in d["faz"][0]
    assert any("Grava" in x for x in d["faz"]) and any("DATAJUD_API_KEY" in x for x in d["faz"])
    assert len(d["cuidado"]) == 3
    # re.compile não é montar código
    assert scripts.examinar("import re\nre.compile('a')")["cuidado"] == []


def test_troca_exige_trecho_unico(esc: Escritorio):
    with pytest.raises(Conflito, match="0 vezes"):
        scripts.salvar(esc.banco, esc.ana, "datajud", trocas=[["não existe", "x"]])
    with pytest.raises(Conflito, match="igual"):
        scripts.salvar(esc.banco, esc.ana, "datajud", scripts.recomendados()["datajud"]["codigo"])
    with pytest.raises(SemPermissao):
        scripts.salvar(esc.banco, esc.robo, "x_y", BOM, "teste")


def test_dados_para_script_sem_sigiloso_nem_particular(esc: Escritorio):
    b = esc.banco
    _, _, processo = esc.caso_completo()
    _, _, oculto = esc.caso_completo(sigiloso=True)
    caderno.registrar(b, esc.bruno, "cliente", {"nome": "Só meu"}, visibilidade="privado")
    ids = {x["id"] for x in scripts.dados(b, esc.bruno, "processo")}
    assert processo["id"] in ids and oculto["id"] not in ids  # nem para quem cuida dele
    assert "Só meu" not in str(scripts.dados(b, esc.bruno, "cliente"))
    assert {p["nome"] for p in scripts.dados(b, esc.bruno, "equipe")} >= {"Ana Lima"}
    assert scripts.dados(b, esc.caio, "processo") == []
    for tipo in ("comentario", "pedido", "nota"):
        with pytest.raises(SemPermissao):
            scripts.dados(b, esc.ana, tipo)


# ---------------------------------------------------------------- o que o script traz


def test_publicacao_de_script_nao_esconde_a_do_diario(esc: Escritorio):
    b = esc.banco
    esc.caso_completo()
    r = rodou(esc, esc.bruno, "djen", 0, djen(77), djen(78, hoje() - timedelta(days=200)))
    assert "1 publicação nova" in r["mensagem"] and "ficaram fora" in r["mensagem"]
    assert "0 publicações novas" in rodou(esc, esc.bruno, "djen", 0, djen(77))["mensagem"]
    with db.leitura(b) as con:  # não conta como leitura do diário
        assert not con.execute("SELECT 1 FROM diario_fonte").fetchone()
        quem = diario.quem_registra(con)
    # a leitura oficial traz a mesma: não repete. Se o texto for outro, vale a oficial, e entra
    conta = {"novas": 0, "repetidas": 0}
    certa = djen(77)["conteudo"]["items"][0]
    diario.guardar(b, quem, [(certa, "OAB RN 1")], conta)
    assert conta == {"novas": 0, "repetidas": 1}
    trocado = djen(79, texto="Texto errado pelo script.")
    rodou(esc, esc.bruno, "meu", 1, trocado)
    certa = djen(79, texto="Sentença de improcedência. Intimem-se as partes.")["conteudo"]["items"]
    diario.guardar(b, quem, [(certa[0], "OAB RN 1")], conta)
    assert conta["novas"] == 1


def test_enxurrada_de_publicacoes_e_papel(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(coleta, "MAX_PUBLICACOES", 2)
    r = rodou(esc, esc.bruno, "djen", 0, *(djen(i, texto=f"Edital {i}") for i in range(3)))
    assert "ampla demais" in r["falhas"][0] and "Chegou" not in r["mensagem"]
    r = rodou(esc, esc.eva, "djen", 0, djen(9))
    assert "secretaria não registra" in r["falhas"][0]


def test_datajud_completa_o_processo_sem_apagar_o_que_a_pessoa_escreveu(esc: Escritorio):
    b = esc.banco
    _, caso, p = esc.caso_completo()
    r = rodou(esc, esc.bruno, "datajud", 0, datajud(), datajud("0800000-00.2020.8.20.0001"))
    assert "1 processo atualizado" in r["mensagem"] and "1 sem processo" in r["mensagem"]
    c = campos(esc, p["id"])
    assert c["classe"] == "Procedimento Comum Cível" and c["assunto"] == "Dano Moral; Dano Material"
    assert c["andamento"] == "Conclusão (para decisão)" and c["andamento_em"] == "2026-11-20"
    assert c["ajuizado_em"] == "2025-01-10" and "sistema" not in c
    dossie = contexto.contexto(b, esc.bruno, caso["id"])
    assert dossie["processos"][0]["andamento"] == "Conclusão (para decisão)"
    assert not contexto.contexto(b, esc.bruno, caso["id"], "cliente")["processos"][0]["andamento"]
    # andamento ninguém digita
    with pytest.raises(Exception, match="andamento"):
        caderno.atualizar(b, esc.bruno, p["id"], 2, {"andamento": "x"})

    # nada novo, nada muda; o que veio de lá se renova; o que alguém escreveu fica
    assert "0 processos" in rodou(esc, esc.bruno, "datajud", 0, datajud())["mensagem"]
    caderno.atualizar(b, esc.bruno, p["id"], 2, {"orgao": "15ª Vara Cível de Natal"})
    nova = datajud(
        dia="2026-12-01T09:00:00.000Z",
        codigo=22,
        classe={"nome": "Cumprimento de Sentença"},
        orgaoJulgador={"nome": "2ª VARA CÍVEL"},
    )
    r = rodou(esc, esc.bruno, "datajud", 0, nova)
    c = campos(esc, p["id"])
    assert c["classe"] == "Cumprimento de Sentença" and c["orgao"] == "15ª Vara Cível de Natal"
    assert any("2ª VARA" in a and "Não mudei" in a for a in r["avisos"])
    assert any("arquivamento definitivo" in a for a in r["avisos"])
    # e tem volta
    arrumacao.desfazer(b, esc.bruno, r["arrumacao"])
    c = campos(esc, p["id"])
    assert c["classe"] == "Procedimento Comum Cível" and c["andamento_em"] == "2026-11-20"


@pytest.mark.parametrize("codificacao", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_saida_do_windows(esc: Escritorio, codificacao: str):
    bruto = json.dumps({"tipo": "aviso", "texto": "Ação"}, ensure_ascii=False).encode(codificacao)
    assert coleta.receber(esc.banco, esc.bruno, "x", 1, bruto)["avisos"] == ["Ação"]


def test_formato_estranho_e_dito(esc: Escritorio):
    r = rodou(esc, esc.bruno, "x", 1, {"tipo": "aviso", "texto": "a"}, {"tipo": "planilha"})
    assert "1 linha num formato" in r["falhas"][0]
    for bruto in (b"nada disso", b"[1, 2]", b"[" * 100_000):
        with pytest.raises(Invalido):
            coleta.receber(esc.banco, esc.bruno, "x", 1, bruto)
    for torto in (datajud(), djen(1)):
        for conteudo in (None, [], {"hits": 3}, {"items": 3}, {"items": [3, {}]}):
            coleta.receber(esc.banco, esc.bruno, "x", 1, linhas({**torto, "conteudo": conteudo}))
    ultimo = scripts.listar(esc.banco, esc.bruno)
    assert ultimo["itens"]  # a lista segue de pé
    # vazio é resposta: rodou e não achou nada
    assert "nada novo" in coleta.receber(esc.banco, esc.bruno, "x", 1, b"")["mensagem"]


def test_tabela_vira_importacao_para_o_socio(esc: Escritorio):
    t = {"tipo": "tabela", "assunto": "clientes", "linhas": [{"Nome": "Rita", "CPF": None}]}
    assert "sócio" in rodou(esc, esc.bruno, "x", 1, t)["falhas"][0]
    rodou(esc, esc.ana, "x", 1, t)
    assert importacao.listar(esc.banco, esc.ana)[0]["entram"] == 1
    assert not scripts.dados(esc.banco, esc.ana, "cliente")  # nada entrou antes do ok


# ---------------------------------------------------------------- repetidos


def cliente(esc: Escritorio, nome: str, **c) -> str:
    return caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": nome, **c})["id"]


def caso_de(esc: Escritorio, cli: str, titulo="Cobrança", **c) -> str:
    base = {"titulo": titulo, "cliente": cli, "responsavel": "Bruno", "controlador": "Dora"}
    return caderno.registrar(esc.banco, esc.bruno, "caso", {**base, **c})["id"]


def test_acha_repetidos_e_respeita_prova_em_contrario(esc: Escritorio):
    a = cliente(esc, "Construtora Sol Ltda.", cpf_cnpj="11.222.333/0001-81")
    caso_de(esc, a)
    b = cliente(esc, "CONSTRUTORA SOL LTDA - ME")
    cliente(esc, "José Silva", cpf_cnpj="529.982.247-25")
    cliente(esc, "Jose Silva", cpf_cnpj="111.444.777-35")  # homônimo: CPF diferente
    c = cliente(esc, "J. Silva", cpf_cnpj="52998224725")  # mesmo CPF, outro nome
    d = arrumacao.ver(esc.banco, esc.eva)
    assert [g["motivo"] for g in d["repetidos"]] == ["mesmo CPF ou CNPJ", "mesmo nome"]
    assert d["repetidos"][0]["pares"][0][1] == c
    assert d["repetidos"][1]["pares"] == [[a, b]]  # fica o que já tem caso
    assert d["vazios"] == ["1 cliente sem CPF ou CNPJ", "1 caso sem área"]
    assert any("1 cadastro repetido" in x for x in painel.ver(esc.banco, esc.ana)["alertas"])
    arrumacao.marcar_diferentes(esc.banco, esc.eva, [[b, a]])
    assert arrumacao.ver(esc.banco, esc.ana)["total_repetidos"] == 1
    assert arrumacao.ver(esc.banco, esc.caio)["repetidos"] == []


def test_avisa_na_hora_de_cadastrar(esc: Escritorio):
    cliente(esc, "Maria Alves", cpf_cnpj="529.982.247-25")
    novo = {"nome": "Maria A.", "cpf_cnpj": "52998224725"}
    r = conexao.registrar(esc.banco, esc.eva, "cliente", campos=novo)
    assert "Já existe Maria Alves" in r["alertas"][0]
    assert "alertas" not in conexao.registrar(esc.banco, esc.eva, "cliente", campos={"nome": "Zé"})


def test_juntar_leva_tudo_e_desfazer_devolve(esc: Escritorio):
    b = esc.banco
    a = cliente(esc, "João da Silva", telefone="84 1111")
    outro = cliente(esc, "Joao da Silva", telefone="84 2222", email="joao@x.br")
    aberto = caso_de(esc, outro)
    # um caso sigiloso do mesmo cliente, que a secretaria não vê
    secreto = caso_de(esc, outro, "Divórcio", sigiloso=True)
    link = views.gerar(b, esc.eva, "envio_documentos", {"cliente": outro})["caminho"]
    antes = {i: campos(esc, i) for i in (a, outro, aberto, secreto)}

    d = arrumacao.propor(b, esc.eva, juntar=[[a, outro]])
    assert campos(esc, aberto)["cliente"] == outro  # ensaio não muda nada
    (j,) = d["juntar"]
    assert j["completa"] == ["email"] and j["ligacoes"] == 1  # o sigiloso não é contado
    assert "Divórcio" not in json.dumps(d, ensure_ascii=False)
    r = arrumacao.fazer(b, esc.eva, d["id"])
    assert "1 repetido a menos" in r["mensagem"]
    assert campos(esc, aberto)["cliente"] == a and campos(esc, secreto)["cliente"] == a
    fica = caderno.ler(b, esc.ana, a)
    assert fica["campos"]["telefone"] == "84 1111" and fica["campos"]["email"] == "joao@x.br"
    assert "84 2222" in fica["corpo_md"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(b, esc.ana, outro)
    _, p = views.abrir(b, link.rsplit("/", 1)[1], "envio_documentos")
    assert p["cliente"] == a  # o link que o cliente já tem continua valendo
    with pytest.raises(Conflito):
        arrumacao.fazer(b, esc.eva, d["id"])

    with pytest.raises(NaoEncontrado):
        arrumacao.desfazer(b, esc.carla, d["id"])
    caderno.atualizar(b, esc.bruno, a, fica["versao"], {"email": "novo@x.br"})
    r = arrumacao.desfazer(b, esc.ana, d["id"])
    assert "menos o que alguém já mudou" in r["mensagem"]
    assert campos(esc, a)["email"] == "novo@x.br"
    assert {i: campos(esc, i) for i in (outro, aberto, secreto)} == {
        i: antes[i] for i in (outro, aberto, secreto)
    }
    assert "84 2222" not in caderno.ler(b, esc.ana, a)["corpo_md"]
    _, p = views.abrir(b, link.rsplit("/", 1)[1], "envio_documentos")
    assert p["cliente"] == outro


def test_tres_iguais_numa_vez_so(esc: Escritorio):
    ids = [cliente(esc, "Rita Melo", telefone=str(n)) for n in range(3)]
    casos = [caso_de(esc, i, f"Caso {i}") for i in ids]
    d = arrumacao.propor(
        esc.banco, esc.ana, juntar=arrumacao.ver(esc.banco, esc.ana)["repetidos"][0]["pares"]
    )
    arrumacao.fazer(esc.banco, esc.ana, d["id"])
    assert len({campos(esc, c)["cliente"] for c in casos}) == 1
    arrumacao.desfazer(esc.banco, esc.ana, d["id"])
    assert [campos(esc, c)["cliente"] for c in casos] == ids
    assert [campos(esc, i)["telefone"] for i in ids] == ["0", "1", "2"]


def test_mesmo_processo_em_dois_casos(esc: Escritorio):
    b = esc.banco
    cli = cliente(esc, "Ana Reis")
    um = caso_de(esc, cli, "Ação de cobrança", participantes=["Caio"])
    dois = caso_de(esc, cli, "Cobrança 2025", responsavel="Carla")
    proc = [
        caderno.registrar(b, esc.bruno, "processo", {"numero": n, "caso": c})["id"]
        for n, c in ((NUMERO, um), (NUMERO.replace("-", "").replace(".", ""), dois))
    ]
    fatal = (hoje() + timedelta(days=20)).isoformat()
    prazo = caderno.registrar(
        b,
        esc.dora,
        "prazo",
        {
            "descricao": "Réplica",
            "processo": proc[1],
            "data_fatal": fatal,
            "data_interna": fatal,
            "responsavel": "Carla",
        },
    )["id"]
    with pytest.raises(NaoEncontrado):
        caderno.ler(b, esc.caio, prazo)
    with pytest.raises(Invalido):
        arrumacao.fazer(b, esc.ana, arrumacao.propor(b, esc.ana, juntar=[proc])["id"])
    (g,) = arrumacao.ver(b, esc.bruno)["repetidos"]
    d = arrumacao.propor(b, esc.bruno, juntar=g["pares"])
    assert [x["tipo"] for x in d["juntar"]] == ["caso", "processo"] and not d["fora"]
    arrumacao.fazer(b, esc.bruno, d["id"])
    fica = g["pares"][0][0]
    lido = caderno.ler(b, esc.ana, prazo)
    assert lido["caso_id"] == fica and lido["campos"]["processo"] == g["pares"][1][0]
    assert lido["campos"]["responsavel"] == esc.carla.pessoa_id  # quem cuida não muda
    gente = {*campos(esc, fica)["participantes"], campos(esc, fica)["responsavel"]}
    assert {esc.bruno.pessoa_id, esc.carla.pessoa_id, esc.caio.pessoa_id} <= gente
    assert caderno.ler(b, esc.caio, prazo)  # quem participava de um vê o caso inteiro
    arrumacao.desfazer(b, esc.bruno, d["id"])
    lido = caderno.ler(b, esc.ana, prazo)
    assert lido["caso_id"] == dois and lido["campos"]["processo"] == proc[1]


def test_o_que_nao_se_junta(esc: Escritorio):
    b = esc.banco
    x = cliente(esc, "A", cpf_cnpj="529.982.247-25")
    y = cliente(esc, "A", cpf_cnpj="111.444.777-35")
    p = caderno.registrar(b, esc.bruno, "cliente", {"nome": "A"}, visibilidade="privado")["id"]
    aberto, secreto = caso_de(esc, x), caso_de(esc, x, sigiloso=True)
    pares = [[x, y], [x, p], [x, aberto], [aberto, secreto], [x, x], [x, "cli_00000000"]]
    d = arrumacao.propor(b, esc.bruno, juntar=pares)
    assert len(d["fora"]) == 6 and not d["juntar"]
    assert "CPF" in d["fora"][1]["motivo"] or "CPF" in str(d["fora"])
    with pytest.raises(Invalido, match="Nada disto"):
        arrumacao.fazer(b, esc.bruno, d["id"])
    # dois clientes com o mesmo processo (litisconsortes): não sugere juntar
    outro = caso_de(esc, y)
    for c in (aberto, outro):
        caderno.registrar(b, esc.bruno, "processo", {"numero": NUMERO, "caso": c})
    g = next(g for g in arrumacao.ver(b, esc.ana)["repetidos"] if g["tipo"] == "processo")
    assert g["pares"] == [] and "clientes diferentes" in g["aviso"]


# ---------------------------------------------------------------- padronizar


def test_padronizar_areas_de_uma_vez(esc: Escritorio):
    b = esc.banco
    cli = cliente(esc, "X")
    casos = [
        caso_de(esc, cli, f"C{i}", area=a)
        for i, a in enumerate(["Trabalhista", "trabalho", "TRT", "Cível"])
    ]
    v = arrumacao.ver(b, esc.ana)["valores"][0]
    assert v["campo"] == "caso.area" and len(v["valores"]) == 4
    troca = {"caso.area": {"trabalho": "Trabalhista", "TRT": "Trabalhista"}}
    d = arrumacao.propor(b, esc.ana, trocar=troca)
    assert len(d["mudar"]) == 2 and d["mudar"][0]["campos"][0]["campo"] == "área"
    # o cadastro mudou entre o ensaio e o ok: ensaia de novo em vez de gravar outra coisa
    caderno.atualizar(b, esc.bruno, casos[1], 1, {"area": "Previdenciário"})
    with pytest.raises(Conflito, match="mudou desde o ensaio"):
        arrumacao.fazer(b, esc.ana, d["id"])
    arrumacao.fazer(b, esc.ana, d["id"])
    assert [campos(esc, c)["area"] for c in casos] == ["Trabalhista"] * 3 + ["Cível"]
    arrumacao.desfazer(b, esc.ana, d["id"])
    assert campos(esc, casos[2])["area"] == "TRT"
    for ruim in ({"prazo.descricao": {"a": "b"}}, {"caso.nada": {"a": "b"}}, {"caso.area": 1}):
        with pytest.raises(Invalido):
            arrumacao.propor(b, esc.ana, trocar=ruim)


def test_script_propoe_e_nao_mexe_em_trabalho_nem_em_quem_ve(esc: Escritorio):
    b = esc.banco
    cli, caso, _ = esc.caso_completo()
    tarefa = caderno.registrar(b, esc.bruno, "tarefa", {"o_que": "x", "caso": caso["id"]})["id"]
    r = rodou(
        esc,
        esc.bruno,
        "limpa",
        1,
        {"tipo": "mudar", "id": cli["id"], "campos": {"telefone": "84 9"}},
        {"tipo": "mudar", "id": tarefa, "campos": {"o_que": "y"}},
        {"tipo": "mudar", "id": caso["id"], "campos": {"sigiloso": True}},
        {"tipo": "mudar", "id": caso["id"], "campos": {"responsavel": "Carla"}},
    )
    assert "Espera o seu ok" in r["mensagem"] and "telefone" not in campos(esc, cli["id"])
    (d,) = arrumacao.ver(b, esc.bruno)["arrumacoes"]
    assert len(d["fora"]) == 3 and d["origem"] == "limpa"
    arrumacao.fazer(b, esc.bruno, d["id"])
    assert campos(esc, cli["id"])["telefone"] == "84 9"
    with pytest.raises(SemPermissao):
        arrumacao.propor(b, esc.robo, trocar={"caso.area": {"a": "b"}})


# ---------------------------------------------------------------- pelas pontas: MCP, link e tela


@pytest.fixture
def no_ar(esc: Escritorio):
    with servir(esc) as endereco:
        yield endereco


def pedir(url: str, corpo: bytes | None = None) -> tuple[int, str]:
    try:
        cabecalho = {"Content-Type": "application/json"}
        with urllib.request.urlopen(urllib.request.Request(url, corpo, cabecalho)) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()


async def test_ia_ajusta_roda_e_a_pessoa_aprova(esc: Escritorio, no_ar: str):
    esc.caso_completo()
    async with Client(no_ar, auth=esc.tokens["bruno"]) as ia:
        lista = texto(await ia.call_tool("scripts"))
        assert "**datajud** (recomendado)" in lista and '{"tipo": "juntar"' in lista
        troca = {
            "acao": "salvar",
            "nome": "datajud",
            "trocas": [["TENTATIVAS = 4", "TENTATIVAS = 5"]],
        }
        r = texto(await ia.call_tool("scripts", {**troca, "mudou": "insiste mais"}))
        assert "versão 1" in r and "api-publica.datajud.cnj.jus.br" in r
        assert "TENTATIVAS = 5" in texto(
            await ia.call_tool("scripts", {"acao": "ler", "nome": "datajud"})
        )
        guia = texto(await ia.call_tool("scripts", {"acao": "rodar", "nome": "datajud"}))
    assert "script=datajud&versao=1" in guia and "processo.json" in guia
    base = no_ar.removesuffix("/mcp")
    maquina = base + "/scripts/" + guia.split("/scripts/")[1].split("/")[0]
    assert "TENTATIVAS = 5" in pedir(f"{maquina}/datajud.py")[1]
    assert NUMERO in pedir(f"{maquina}/dados/processo.json")[1]
    codigo, r = pedir(f"{maquina}/entregar?script=datajud&versao=1", linhas(datajud()))
    assert codigo == 200 and "1 processo atualizado" in json.loads(r)["mensagem"]
    assert "Rodar no computador" in pedir(maquina)[1]
    codigo, r = pedir(f"{maquina}/guardar?nome=novo&para_que=Teste", b"print(1)")
    assert codigo == 200 and json.loads(r)["versao"] == 1

    # o link da máquina não aprova nem abre a tela, mesmo o de um sócio
    da_ana = views.gerar(esc.banco, esc.ana, "scripts")["caminho"].rsplit("/", 1)[1]
    pedido = json.dumps({"nome": "datajud", "versao": 1}).encode()
    assert pedir(f"{base}/arrumar/{da_ana}/aprovar", pedido)[0] == 404
    assert pedir(f"{base}/arrumar/{da_ana}")[0] == 404
    tela = base + views.gerar(esc.banco, esc.ana, "caixa")["caminho"].removesuffix("/caixa")
    tela = tela.replace("/v/", "/arrumar/")  # o link pessoal também abre
    pagina = pedir(tela)[1]
    assert "Aprovar para todos" in pagina and "Bruno Costa" in pagina and "insiste mais" in pagina
    assert "Ainda não rodou sem falha" in pagina  # o "novo" não tem botão
    assert "para todos" in pedir(f"{tela}/aprovar", pedido)[1]
    assert scripts.obter(esc.banco, esc.carla, "datajud")["versao"] == 1


async def test_arrumar_pela_conversa_e_pela_tela(esc: Escritorio, no_ar: str):
    a, b = cliente(esc, "Rita Melo"), cliente(esc, "Rita  Melo")
    async with Client(no_ar, auth=esc.tokens["ana"]) as ia:
        r = texto(await ia.call_tool("arrumar"))
        assert "Rita Melo" in r and f'juntar=[["{a}", "{b}"]]' in r
        r = texto(await ia.call_tool("propor_arrumacao", {"juntar": [[a, b]]}))
        assert "Nada mudou ainda" in r
        i = re.search(r"`(arr_\w+)`", r)[1]
        assert "Pronto" in texto(await ia.call_tool("decidir", {"id": i, "decisao": "gravar"}))
        assert "Desfeito" in texto(await ia.call_tool("decidir", {"id": i, "decisao": "desfazer"}))
        assert "diferentes" in texto(
            await ia.call_tool("propor_arrumacao", {"diferentes": [[a, b]]})
        )
    c = cliente(esc, "Rita Melo", telefone="1")
    tela = no_ar.removesuffix("/mcp") + views.gerar(esc.banco, esc.ana, "arrumar")["caminho"]
    assert "É o mesmo: juntar" in pedir(tela)[1]
    r = json.loads(pedir(f"{tela}/propor", json.dumps({"pares": [[c, a]]}).encode())[1])
    assert "Esperando o seu ok" in pedir(tela)[1]
    assert pedir(f"{tela}/fazer", json.dumps({"id": r["id"]}).encode())[0] == 200
    assert "Feito há pouco" in pedir(tela)[1]


def test_demonstracao_nao_hospeda_codigo(tmp_path):
    from fastapi.testclient import TestClient

    from pauta.main import criar_app

    app = criar_app(Config(demo=True))
    with TestClient(app) as c:
        banco = app.state.banco
        with db.leitura(banco) as con:
            quem = diario.quem_registra(con)
        with db.transacao(banco) as con:
            con.execute("UPDATE pessoa SET usa_scripts = 1")
        maquina = views.gerar(banco, quem, "scripts")["caminho"]
        assert (
            c.post(f"{maquina}/guardar?nome=x1&para_que=y", content="print(1)").status_code == 403
        )
        tela = views.gerar(banco, quem, "arrumar")["caminho"]
        corpo = {"nome": "x1", "codigo": "print(1)", "para_que": "y"}
        assert c.post(f"{tela}/guardar", json=corpo).status_code == 403


async def test_quem_nao_usa_scripts_nem_ve(esc: Escritorio, no_ar: str):
    """R-158: a maioria dos advogados não precisa saber que isto existe."""
    b, base = esc.banco, no_ar.removesuffix("/mcp")
    with db.transacao(b) as con:
        con.execute("UPDATE pessoa SET usa_scripts = 0")
    async with Client(no_ar, auth=esc.tokens["ana"]) as ia:
        assert "scripts" not in {f.name for f in await ia.list_tools()}
        with pytest.raises(Exception, match="R-158"):
            await ia.call_tool("scripts")
    tela = base + views.gerar(b, esc.ana, "arrumar")["caminho"]
    assert "cript" not in pedir(tela)[1].split("<main")[1].split("</main>")[0]
    link = base + views.gerar(b, esc.ana, "painel")["caminho"]
    assert "Cadastros repetidos</a>" in pedir(link)[1]
    for f, *a in (
        (scripts.listar,),
        (scripts.obter, "datajud"),
        (scripts.dados, "cliente"),
        (scripts.aprovar, "datajud", 0),
        (coleta.receber, "datajud", 0, b""),
        (views.gerar, "scripts"),
    ):
        with pytest.raises(SemPermissao, match="prática com tecnologia"):
            f(b, esc.ana, *a)

    equipe = base + views.gerar(b, esc.ana, "equipe")["caminho"]
    libera = json.dumps({"id": esc.bruno.pessoa_id, "sim": True}).encode()
    assert "Falta liberar um sócio" in pedir(f"{equipe}/scripts", libera)[1]
    assert "Usa scripts" in pedir(equipe)[1]
    async with Client(no_ar, auth=esc.tokens["bruno"]) as ia:
        assert "scripts" in {f.name for f in await ia.list_tools()}
    # tirou: o link que já existia para de funcionar
    maquina = base + views.gerar(b, esc.bruno, "scripts")["caminho"]
    assert pedir(f"{maquina}/datajud.py")[0] == 200
    scripts.liberar(b, esc.ana, esc.bruno.pessoa_id, False)
    assert pedir(f"{maquina}/datajud.py")[0] == 403
    with pytest.raises(SemPermissao):
        scripts.liberar(b, esc.bruno, esc.bruno.pessoa_id, True)
    with pytest.raises(NaoEncontrado):
        scripts.liberar(b, esc.ana, esc.robo.pessoa_id, True)
