"""O celular (2.30.0): a frase do dia, os cartões que deslizam e o que nunca entra neles."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from prumo import caderno, comandos, db, dia, primeiros_dias, views
from prumo.config import Config
from prumo.main import criar_app
from prumo.relogio import hoje

CSS = Path(dia.__file__).parent / "estatico" / "prumo.css"


def _fio(data="", atrasado=False, **mais):
    return {"id": "x", "data": data, "atrasado": atrasado, "pede": "", **mais}


@pytest.mark.parametrize(
    ("vence", "espera", "frase"),
    [
        ([], 0, "Nada com data para hoje"),
        ([], 2, "Nada com data para hoje, 2 para decidir"),
        ([(-1, True)], 0, "1 atrasado"),
        ([(-1, True), (-2, True), (0, False)], 3, "2 atrasados, 1 para hoje e 3 para decidir"),
        ([(0, True)], 0, "1 atrasado"),
    ],
)
def test_o_alto_da_tela_diz_o_dia(vence, espera, frase):
    fios = [_fio((hoje() + timedelta(days=n)).isoformat(), a) for n, a in vence]
    d = {"vence": fios[:1], "vence_depois": fios[1:], "espera": [_fio()] * espera}
    assert dia.manchete(d) == frase


def test_sem_nada_hoje_diz_o_proximo():
    longe = (hoje() + timedelta(days=9)).isoformat()
    d = {"vence": [_fio(longe)], "vence_depois": [], "espera": []}
    assert dia.manchete(d).startswith("Nada com data para hoje, o próximo é ")


def _pagina(banco, ator, qual="caixa"):
    caminho = views.gerar(banco, ator, "caixa")["caminho"].replace("/caixa", f"/{qual}")
    r = TestClient(criar_app(Config(banco=banco, escritorio="Teste"))).get(caminho)
    assert r.status_code == 200
    return r.text


def test_os_primeiros_dias_deslizam_e_o_atrasado_nao(esc):
    with db.transacao(esc.banco) as con:
        primeiros_dias.criar(con, esc.ana)  # “Chamar a equipe” já nasce feito: há equipe
        passos = list(primeiros_dias.cartoes(con))
    cartoes = _pagina(esc.banco, esc.ana).split('id="primeiros"')[1].split("</section>")[0]
    assert cartoes.count("<article") == 4 and "1 de 5" in cartoes and "Já fiz" in cartoes
    ontem = (hoje() - timedelta(days=1)).isoformat()
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE nota SET campos_json = json_set(campos_json, '$.ate_quando', ?) WHERE id = ?",
            (ontem, passos[0]),
        )
    pagina = _pagina(esc.banco, esc.ana)
    cartoes = pagina.split('id="primeiros"')[1].split("</section>")[0]
    assert cartoes.count("<article") == 3 and "1 de 5" not in cartoes and "2 de 5" in cartoes
    assert "Ler o diário" in pagina.split('id="vence"')[1].split("</section>")[0]
    caderno.atualizar(esc.banco, esc.ana, passos[1], 1, {"situacao": "feito"})
    assert _pagina(esc.banco, esc.ana).count('class="meta posicao"') == 2


def test_ate_oito_cartoes_e_o_resto_em_lista(esc):
    for n in range(10):
        campos = {"resumo": f"Mensagem número {n}", "de": "Cliente"}
        caderno.registrar(esc.banco, esc.ana, "chegada", campos)
    outros = _pagina(esc.banco, esc.ana, "chegou").split('id="outros"')[1].split("</section>")[0]
    deslizam, resto = outros.split("Ver as outras 2")
    assert deslizam.count("<article") == 8 and resto.count("<article") == 2
    assert "8 de 10" in deslizam


def _luz(cor):
    partes = [int(cor[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in partes)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_o_estilo_segue_o_padrao():
    """docs/design.md: letra de 16 para cima, contraste de 7:1, cor só em traco.css."""
    pasta = CSS.parent
    traco = (pasta / "traco.css").read_text()
    cores = dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6})", traco))
    for texto in ("tinta", "grafite", "giz", "risco", "maquina"):
        for fundo in ("#ffffff", cores["bancada"]):
            claro, escuro = sorted((_luz(cores[texto]), _luz(fundo)), reverse=True)
            assert (claro + 0.05) / (escuro + 0.05) >= 7, (texto, fundo)
    for nome in ("prumo.css", "estacao.css"):
        css = (pasta / nome).read_text().split("@media print")[0]
        assert min(float(n) for n in re.findall(r"font-size: ([\d.]+)rem", css)) >= 1, nome
        assert not re.search(r"font-size: \d+px|999px", css), nome
    mesa = (pasta / "estacao.css").read_text()
    assert set(re.findall(r"#[0-9a-f]{6}\b", mesa)) <= {"#8c98a5"}  # a borda sobre a tinta
    assert "latao" not in re.sub(r"#fio[^}]*}|\.com-fio[^}]*}|\.retomada[^}]*}", "", mesa)


def test_a_letra_vai_junto_com_a_licenca():
    pasta = CSS.parent / "fontes"
    assert (pasta / "hyperlegible.woff2").stat().st_size < 60_000
    assert "SIL Open Font License" in (pasta / "LICENCA-OFL.txt").read_text()
    assert "http" not in (CSS.parent / "traco.css").read_text()


def test_o_comando_leva_o_codigo_do_item(esc):
    campos = {"o_que": "Ligar para o perito", "quem": "Ana", "ate_quando": hoje().isoformat()}
    r = caderno.registrar(esc.banco, esc.ana, "tarefa", campos)
    pagina = _pagina(esc.banco, esc.ana)
    pedido = re.search(r'data-comando="([^"]*Ligar para o perito[^"]*)"', pagina)[1]
    assert r["id"] in pedido and caderno.ler(esc.banco, esc.ana, r["id"])["titulo"] in pedido
    assert comandos.do_item("cliente", "cli_1") == "" and comandos.do_item("prazo", "") == ""


def test_a_pagina_de_comandos_muda_com_o_papel(esc):
    socia, estagiario = (_pagina(esc.banco, x, "comandos") for x in (esc.ana, esc.caio))
    assert "Procura nos meus e-mails" in socia and "Procura nos meus e-mails" in estagiario
    assert "quem está mais livre" in socia and "quem está mais livre" not in estagiario
    assert comandos.PUBLICACOES in socia and comandos.PUBLICACOES not in estagiario
    assert "Para um resultado melhor" in estagiario
    assert "Comandos prontos" in _pagina(esc.banco, esc.ana, "mais")


def test_comando_em_lote_mostra_antes_de_gravar():
    todos = [c for g in comandos.GRUPOS for c in g[2]] + list(comandos.PRIMEIROS.values())
    assert all("Prumo" in c for c in todos)
    em_lote = [c for c in todos if re.match(r"Procura|Lê o|Lê a|Traz", c)]
    assert len(em_lote) == 4 and all("me mostra a lista" in c for c in em_lote)
    assert set(comandos.PRIMEIROS) == set(primeiros_dias.CHAVES)
