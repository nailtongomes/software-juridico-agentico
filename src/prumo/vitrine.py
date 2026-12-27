"""Demonstração pública (R-150): escritório inventado, num banco que some a cada início.

Nunca abre o banco configurado: `PRUMO_DEMO=1` ligada por engano num servidor de verdade mostra
dados inventados, sem tocar nos reais.
"""

import tempfile
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from prumo import convites, db, demonstracao, limites, pessoas, views
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import NaoEncontrado

NOME = "N3W Advocacia · demonstração"
CORPO = 200_000  # bytes: ninguém hospeda arquivo numa demonstração aberta
SEM_ARQUIVO = "Na demonstração não dá para enviar arquivos."


def preparar(cfg: Config) -> Config:
    pasta = Path(tempfile.mkdtemp(prefix="prumo-demo-"))
    novo = cfg.model_copy(
        update={
            "banco": pasta / "demo.db",
            "arquivos": None,
            "copias": None,
            "escritorio": NOME,
            "djen_url": "",  # não consulta o CNJ em nome de visitantes
        }
    )
    db.migrar(novo.banco)
    gente, _ = demonstracao.criar_equipe(novo.banco)
    demonstracao.popular(novo.banco, gente)
    with db.transacao(novo.banco) as con:  # os tokens da equipe fictícia não servem a ninguém
        con.execute("DELETE FROM token")
    limites.definir(novo.banco, "teste")
    return novo


def equipe() -> list[dict[str, str]]:
    return [
        {"chave": chave, "nome": nome, "papel": papel}
        for chave, nome, papel, *_ in demonstracao.EQUIPE
    ]


def _quem(banco: Path, chave: str) -> Ator:
    email = next((e for c, _, _, e, _ in demonstracao.EQUIPE if c == chave), None)
    if not email:
        raise NaoEncontrado("Essa pessoa não está na demonstração.")
    with db.leitura(banco) as con:
        x = next(p for p in pessoas.listar(con) if p["email"] == email)
    return Ator(x["id"], x["nome"], x["papel"], "total", "link")


def rotas(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)

    @r.post("/demo/{chave}/tela")
    def tela(chave: str) -> RedirectResponse:
        banco = Path(cfg.banco)
        link = views.gerar(banco, _quem(banco, chave), "caixa")
        return RedirectResponse(link["caminho"], status_code=303)

    @r.post("/demo/{chave}/ia")
    def ia(chave: str) -> RedirectResponse:
        banco = Path(cfg.banco)
        url = convites.convidar(banco, None, _quem(banco, chave).pessoa_id)["url"]
        return RedirectResponse(url, status_code=303)

    return r
