"""A capa salva do site do tribunal vira uma linha conferida, sem IA (R-281). Dados inventados."""

import io

import pytest

from pauta import caderno, importacao, planilha

N = "0801234-56.2025.8.20.0001"
PJE_CONSULTA = f"""<html><head><title>Consulta</title><script>var Classe="x";</script></head><body>
<div class="propertyView"><div class="name"><label>Número Processo</label></div>
<div class="value"><div class="col-sm-12">{N}</div></div></div>
<div class="propertyView"><div class="name"><label>Data da Distribuição</label></div>
<div class="value"><div>05/03/2025</div></div></div>
<div class="propertyView"><div class="name"><label>Classe Judicial</label></div>
<div class="value"><div>PROCEDIMENTO COMUM CÍVEL (7)</div></div></div>
<div class="propertyView"><div class="name"><label>Assunto</label></div>
<div class="value"><div>Dano Moral (10433); Práticas Abusivas (6220)</div></div></div>
<div class="propertyView"><div class="name"><label>Órgão Julgador</label></div>
<div class="value"><div>3ª Vara Cível da Comarca de Natal</div></div></div>
<table><thead><tr><th>Polo ativo</th></tr></thead><tbody><tr><td>
<span>MARIA DE TESTE - CPF: 000.000.001-91 (AUTOR)</span>
<ul><li>JOSE EXEMPLO - OAB RN1234 - CPF: 000.000.002-72 (ADVOGADO)</li></ul></td></tr>
</tbody></table>
<table><tbody><tr><td><span>EMPRESA EXEMPLO LTDA - CNPJ: 00.000.000/0001-91 (REU)</span></td></tr>
</tbody></table>
<table><tr><th>Movimento</th><th>Documento</th></tr>
<tr><td>10/03/2025 - Expedida intimação. Prazo de 15 dias.</td><td></td></tr>
<tr><td>08/03/2025 - Conclusos</td><td></td></tr></table></body></html>"""
PJE_AUTOS = f"""<html><body><a class="titulo-topo">{N}</a>
<dl><dt>Classe judicial</dt><dd>Procedimento comum (7)</dd>
<dt>Assunto</dt><dd><ul><li>Dano moral (7779)</li><li>Bancários (7752)</li></ul></dd>
<dt>Jurisdição</dt><dd>Natal</dd><dt>Autuação</dt><dd>15 jan 2025</dd>
<dt>Segredo de justiça?</dt><dd>NÃO</dd></dl>
<dl><dt>Órgão julgador</dt><dd>1ª Vara Cível</dd></dl>
<span class="texto-movimento">Publicado Intimação em 10/01/2025.</span></body></html>"""
EPROC = f"""<html><body><span id="txtNumProcesso">{N}</span><span id="txtClasse">Dívidas</span>
<span id="txtAutuacao">07/02/2025 11:36:53</span>
<span id="txtOrgaoJulgador">Vara Única de Vila Exemplo</span>
<fieldset id="fldAssuntos"><table><tr><th>Código</th><th>Descrição</th><th>Principal</th></tr>
<tr><td>1234</td><td>Superendividamento</td><td>Sim</td></tr></table></fieldset>
<table><tr><th>REQUERENTE</th><th>REQUERIDO</th></tr><tr>
<td><span class="infraNomeParte" data-parte="AUTOR"><span>FULANA DE TAL</span></span></td>
<td><span class="infraNomeParte" data-parte="REU">BANCO EXEMPLO S A</span></td></tr></table>
<table><tr><td>1000001-52.2026.8.19.0001/TJRJ</td><td>Conexão</td></tr>
<tr><td>1000002-37.2026.8.19.0001/TJRJ</td><td>Conexão</td></tr></table>
<span>Nível de Sigilo do Processo:</span><span>Segredo de Justiça (Nível 1)</span></body></html>"""
ESAJ = f"""<html><body><span id="numeroProcesso">{N}</span><span>Segredo de Justiça</span>
<span class="unj-label">Classe</span><div><span id="classeProcesso">Execução Fiscal</span></div>
<span class="unj-label">Foro</span><div><span id="foroProcesso">Foro Central</span></div>
<span class="unj-label">Vara</span><div><span id="varaProcesso">2ª Vara da Fazenda</span></div>
<table id="tablePartesPrincipais"><tr><td><span>Exeqte:</span></td><td>MUNICÍPIO DE EXEMPLO<br>
Advogado: BELTRANO</td></tr><tr><td><span>Exectdo:</span></td><td>SICRANO DE TAL</td></tr></table>
</body></html>"""


def ler(tmp_path, pagina: str) -> dict:
    arquivo = tmp_path / "capa.html"
    arquivo.write_text(pagina)
    d = planilha.ler(arquivo)
    return {**dict(zip(d["colunas"], d["linhas"][0][1], strict=True)), "_": d}


@pytest.mark.parametrize(
    ("pagina", "certo"),
    [
        (
            PJE_CONSULTA,
            {
                "Órgão julgador": "3ª Vara Cível da Comarca de Natal",
                "Classe": "PROCEDIMENTO COMUM CÍVEL",
                "Assunto": "Dano Moral; Práticas Abusivas",
                "Data da distribuição": "2025-03-05",
                "Sistema": "PJe",
                "Partes": "MARIA DE TESTE (autor); EMPRESA EXEMPLO LTDA (reu)",
            },
        ),
        (
            PJE_AUTOS,
            {
                "Órgão julgador": "1ª Vara Cível, Natal",
                "Assunto": "Dano moral; Bancários",
                "Data da distribuição": "2025-01-15",
                "Segredo de justiça": "Não",
            },
        ),
        (
            EPROC,
            {
                "Órgão julgador": "Vara Única de Vila Exemplo",
                "Classe": "Dívidas",
                "Assunto": "Superendividamento",
                "Data da distribuição": "2025-02-07",
                "Segredo de justiça": "Sim",
                "Sistema": "eproc",
                "Partes": "FULANA DE TAL (autor); BANCO EXEMPLO S A (reu)",
            },
        ),
        (
            ESAJ,
            {
                "Órgão julgador": "2ª Vara da Fazenda, Foro Central",
                "Classe": "Execução Fiscal",
                "Segredo de justiça": "Sim",
                "Sistema": "e-SAJ",
                "Partes": "MUNICÍPIO DE EXEMPLO (exeqte); SICRANO DE TAL (exectdo)",
            },
        ),
    ],
)
def test_capa_de_cada_sistema(tmp_path, pagina, certo):
    d = ler(tmp_path, pagina)
    assert d["Número do processo"] == N and d["Nome do cliente"] == ""
    assert {k: d[k] for k in certo} == certo
    assert len(d["_"]["linhas"]) == 1 and "000.000" not in str(d["_"])


def test_etiqueta_de_segredo_sem_dizer_mais_entra_como_sigiloso_e_avisa(tmp_path):
    assert any("dúvida" in a for a in ler(tmp_path, ESAJ)["_"]["avisos"])
    assert not any("dúvida" in a for a in ler(tmp_path, EPROC)["_"]["avisos"])


def test_lista_em_cartoes_vira_uma_linha_por_processo(tmp_path):
    outro = "0801235-60.2025.8.20.0001"
    cartao = "<div><p>Processo: {}</p><p>Classe: Monitória</p><p>Vara: {}ª Vara</p></div>"
    d = ler(tmp_path, cartao.format(N, 1) + cartao.format(outro, 2))["_"]
    assert [x[1][0] for x in d["linhas"]] == [N, outro]
    assert [x[1][2] for x in d["linhas"]] == ["1ª Vara", "2ª Vara"]


def test_a_lista_em_tabela_continua_sendo_lida_como_tabela(tmp_path):
    linhas = "".join(
        f"<tr><td>080123{i}-56.2025.8.20.0001</td><td>Monitória</td><td>1ª Vara</td></tr>"
        for i in range(4)
    )
    cabeca = "<tr><th>Número do processo</th><th>Classe</th><th>Vara</th></tr>"
    d = ler(tmp_path, f"<div>Processo:</div><table>{cabeca}{linhas}</table>")["_"]
    assert d["colunas"] == ["Número do processo", "Classe", "Vara"] and len(d["linhas"]) == 4


def test_pagina_sem_nada_diz_o_que_fazer(tmp_path):
    from pauta.erros import Invalido

    with pytest.raises(Invalido, match="nem a capa"):
        ler(tmp_path, "<html><body><p>Entrar no sistema</p></body></html>")


def test_da_pagina_ao_processo_sem_criar_prazo(esc):
    arquivo = planilha.Planilha("capa.html", io.BytesIO(PJE_CONSULTA.encode()))
    d = importacao.trazer(esc.banco, esc.ana, "PJe", arquivo)
    assert d["assunto"] == "processos"
    respostas = {"cliente": "Maria de Teste", "responsavel": "Bruno"}
    importacao.ajustar(esc.banco, esc.ana, d["id"], None, respostas)
    importacao.gravar(esc.banco, esc.ana, d["id"])
    (p,) = caderno.buscar(esc.banco, esc.ana, tipo="processo")["itens"]
    c = p["campos"]
    assert c["numero"] == N and c["ajuizado_em"] == "2025-03-05" and "3ª Vara" in c["orgao"]
    assert not caderno.buscar(esc.banco, esc.ana, tipo="prazo")["itens"]
