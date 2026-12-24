"""O ensaio das frases (D-127): a lista cobre as ferramentas e o placar não se engana."""

import importlib.util
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import Escritorio
from test_mcp import FERRAMENTAS

from pauta import demonstracao, servidor_mcp
from pauta.config import Config

RAIZ = Path(__file__).parent.parent
_spec = importlib.util.spec_from_file_location("frases", RAIZ / "scripts" / "frases.py")
frases = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(frases)
CASOS = json.loads(frases.FRASES.read_text(encoding="utf-8"))
# leitura de apoio, ou o que só aparece com algo ligado
DE_APOIO = {"tipos", "ler", "decidir", "scripts", "protocolar"}


def esperadas(caso: dict) -> list[str]:
    return caso["espera"] if isinstance(caso["espera"], list) else [caso["espera"]]


async def test_frases_pedem_o_que_existe_e_cobrem_as_ferramentas(esc: Escritorio):
    mcp = servidor_mcp.criar_mcp(esc.banco, Config(banco=esc.banco))
    todas = {f.name: f for f in await mcp.list_tools(run_middleware=False)}
    papeis = {chave: papel for chave, _, papel, *_ in demonstracao.EQUIPE}
    assert len({c["diga"] for c in CASOS}) == len(CASOS) == 40
    for caso in CASOS:
        for nome in esperadas(caso):
            papel = papeis[caso["quem"]]
            assert papel in servidor_mcp.SO_DE.get(nome, (papel,)), caso["diga"]
            assert set(caso.get("com", {})) <= set(todas[nome].parameters["properties"])
    assert {n for c in CASOS for n in esperadas(c)} == FERRAMENTAS - DE_APOIO


def ia_de_mentira(*respostas: dict | str) -> tuple[Callable, list]:
    """Responde sempre a mesma sequência: texto, ou {ferramenta: parâmetros}."""
    fila, viu = list(respostas), []

    async def responder(mensagens, ferramentas):
        viu.append((list(mensagens), ferramentas))
        r = fila.pop(0) if fila else "Pronto."
        if isinstance(r, str):
            return {"role": "assistant", "content": r}
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": f"c{n}", "function": {"name": nome, "arguments": json.dumps(dados)}}
                for n, (nome, dados) in enumerate(r.items())
            ],
        }

    return responder, viu


RECUSAR = {"diga": "Avisa a Carla que não dá.", "quem": "bruno", "espera": "encerrar"}


async def test_certo_so_quando_a_esperada_da_certo():
    recusar = RECUSAR | {"com": {"situacao": "recusado"}}
    modelo, viu = ia_de_mentira(
        "Quer mesmo recusar?",
        {"encerrar": {"id": "ped_naoexiste", "situacao": "recusado", "motivo": "Audiência."}},
        {"buscar": {"tipo": "pedido"}},
    )
    (r,) = await frases.ensaiar([recusar], modelo, avisar=lambda _: None)
    assert not r["acertou"] and r["recusas"] == 1  # chamou a certa, mas o Pauta recusou
    assert [c["ferramenta"] for c in r["caminho"]] == ["encerrar", "buscar"]
    mensagens, ferramentas = viu[1]
    assert mensagens[-1]["content"] == frases.SEGUE  # a pessoa confirma uma vez
    assert servidor_mcp.INSTRUCOES in mensagens[0]["content"]
    assert "importar" not in {f["function"]["name"] for f in ferramentas}  # só as do papel
    g = frases.placar([r])
    assert (g["certas"], g["chamadas"], g["recusadas"]) == (0, 2, 50.0)


async def test_acerta_e_para_na_ferramenta_certa(capsys):
    caso = {"diga": "O que tem para mim?", "quem": "ana", "espera": ["painel", "onde_estamos"]}
    modelo, viu = ia_de_mentira({"tipos": {}}, {"onde_estamos": {}}, {"chamado": {}})
    (r,) = await frases.ensaiar([caso], modelo)
    assert r["acertou"] and r["recusas"] == 0 and len(viu) == 2
    assert "tipos > onde_estamos" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("com", "dados", "certo"),
    [
        ({}, {}, True),
        ({"desde": True}, {"desde": ""}, False),
        ({"campos": "quando"}, {"campos": {"quando": "x", "local": "y"}}, True),
        ({"campos": "quando"}, {"campos": {"local": "y"}}, False),
        ({"tela": ["agenda", "calendario"]}, {"tela": "calendario"}, True),
        ({"tela": "agenda"}, {"tela": "caixa"}, False),
    ],
)
def test_o_que_conta_como_a_chamada_esperada(com, dados, certo):
    caso = {"espera": "x", "com": com}
    assert frases.serve(caso, "x", dados) is certo
    assert not frases.serve(caso, "y", dados)


async def test_parametro_que_nao_e_json_volta_como_erro():
    async def torto(mensagens, _):
        return {"tool_calls": [{"id": "1", "function": {"name": "ler", "arguments": "{id: "}}]}

    (r,) = await frases.ensaiar([RECUSAR], torto, avisar=lambda _: None)
    assert r["recusas"] == len(r["caminho"]) == frases.PASSOS


def test_modelo_fora_do_ar_diz_o_endereco(capsys):
    args = ["--url", "http://127.0.0.1:9/v1", "--modelo", "x"]
    assert frases.main(args) == 2
    assert "Não falei com o modelo em http://127.0.0.1:9/v1" in capsys.readouterr().err
