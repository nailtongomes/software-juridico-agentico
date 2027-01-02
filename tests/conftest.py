"""Escritório de teste: um sócio, dois advogados, controladoria, secretaria, estagiário e agente."""

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from prumo import caderno, db, pessoas
from prumo.acesso import Ator


@dataclass
class Escritorio:
    banco: Path
    ana: Ator  # sócia
    bruno: Ator  # advogado
    carla: Ator  # advogada
    dora: Ator  # controladoria
    eva: Ator  # secretaria
    caio: Ator  # estagiário
    robo: Ator  # agente do escritório
    tokens: dict[str, str]

    def caso_completo(self, quem: Ator | None = None, sigiloso: bool = False, **extra):
        """Cliente + caso + processo, registrados por Bruno (ou por quem for indicado)."""
        quem = quem or self.bruno
        # um caso por chamada: sem o texto diferente, seria a mesma nota repetida (R-270)
        self.casos = getattr(self, "casos", 0) + 1
        texto = f"Caso {self.casos} do teste." if self.casos > 1 else ""
        cliente = caderno.registrar(
            self.banco, quem, "cliente", {"nome": "João da Silva"}, corpo_md=texto
        )
        caso = caderno.registrar(
            self.banco,
            quem,
            "caso",
            {
                "titulo": "Revisional FIES",
                "cliente": cliente["id"],
                "responsavel": quem.pessoa_id,
                "controlador": self.dora.pessoa_id,
                "sigiloso": sigiloso,
                **extra,
            },
        )
        processo = caderno.registrar(
            self.banco,
            quem,
            "processo",
            {"numero": "0801234-56.2025.8.20.0001", "caso": caso["id"]},
        )
        return cliente, caso, processo


@pytest.fixture(scope="session")
def molde(tmp_path_factory) -> Path:
    """Banco vazio já migrado: cada teste recebe uma cópia, sem repetir as migrações."""
    caminho = tmp_path_factory.mktemp("molde") / "prumo.db"
    db.migrar(caminho)
    assert not caminho.with_name("prumo.db-wal").exists()  # tudo está no arquivo principal
    return caminho


@pytest.fixture
def banco(tmp_path: Path, molde: Path) -> Path:
    return Path(shutil.copy(molde, tmp_path / "prumo.db"))


@pytest.fixture
def esc(banco: Path) -> Escritorio:
    gente = {
        "ana": ("Ana Lima", "socio"),
        "bruno": ("Bruno Costa", "advogado"),
        "carla": ("Carla Dias", "advogado"),
        "dora": ("Dora Melo", "controladoria"),
        "eva": ("Eva Rocha", "secretaria"),
        "caio": ("Caio Nunes", "estagiario"),
        "robo": ("Agente do Escritório", "agente"),
    }
    atores, tokens = {}, {}
    for chave, (nome, papel) in gente.items():
        p = pessoas.criar_pessoa(banco, nome, papel, f"{chave}@teste.adv.br")
        tokens[chave] = pessoas.criar_token(banco, p["id"])
        atores[chave] = Ator(p["id"], nome, papel, "total", "ia")
    esc = Escritorio(banco=banco, tokens=tokens, **atores)
    with db.transacao(banco) as con:
        # aqui o escritório trabalha aberto; o acesso só aos próprios casos está em test_acesso
        con.execute("UPDATE pessoa SET ve_tudo = 1 WHERE papel IN ('advogado', 'secretaria')")
        con.execute(  # quem responde pela IA (R-134)
            "INSERT INTO ia (pessoa_id, responsavel_id, faz, criada_em) "
            "VALUES (?, ?, 'Minutas', ?)",
            (esc.robo.pessoa_id, esc.bruno.pessoa_id, "2026-01-01T00:00:00+00:00"),
        )
    return esc


ANTIGA = 30  # a versão de antes dos fluxos


def soltar_historico(con) -> None:
    """Só em teste: o banco de verdade não deixa mudar nem apagar o histórico (R-393)."""
    for trava in ("evento_nao_muda", "evento_nao_sai"):
        con.execute(f"DROP TRIGGER IF EXISTS {trava}")


def voltar_a_41(con) -> None:
    con.execute("DROP TABLE decisao_plantao")
    con.execute("DROP TABLE regra_plantao")
    con.execute("DROP TABLE origem_djen")
    con.execute("ALTER TABLE publicacao_externa DROP COLUMN conteudo")
    for nome in ("politica_criada", "politica_atualizada", "politica_removida"):
        con.execute(f"DROP TRIGGER {nome}")
    con.execute("DROP TABLE politica_acesso")
    con.execute("DROP TABLE recibo_minuta")
    con.execute("DROP TABLE recibo_prazo")
    con.execute("DROP TRIGGER retirar_triagem")
    con.execute("ALTER TABLE pessoa DROP COLUMN triagem_humana")
    con.execute("ALTER TABLE pessoa DROP COLUMN versao_triagem")
    con.execute("PRAGMA user_version = 41")


def envelhecer_banco(con) -> None:
    """Volta o banco à versão `ANTIGA`, com as tabelas que ela tinha."""
    soltar_historico(con)
    voltar_a_41(con)
    for tabela in ("recado", "espera", "socorro"):
        con.execute(f"DROP TABLE {tabela}")
    base = "".join(sql for n, sql in db._migracoes() if n <= ANTIGA)
    for tabela in ("andamento", "radar", "fotografia", "mes_fechado", "fluxo_item", "fluxo"):
        con.execute(f"DROP TABLE {tabela}")
    for tabela in ("regra", "regra_disparo", "ciclo", "ciclo_vez"):
        achado = re.search(rf"CREATE TABLE {tabela} \(.*?\n\);", base, re.S)
        con.execute(achado[0])
    con.execute("ALTER TABLE ia_uso DROP COLUMN recado")
    for x in ("publicacao_externa_dia", "publicacao_externa_nota"):
        con.execute(f"DROP INDEX {x}")
    for coluna in ("dia", "porque"):
        con.execute(f"ALTER TABLE publicacao_externa DROP COLUMN {coluna}")
    for tabela in ("texto_guardado", "medida", "modelos_prazo"):
        con.execute(f"DROP TABLE {tabela}")
    con.execute(f"PRAGMA user_version = {ANTIGA}")


def trazer(banco: Path, ator: Ator, tipo: str, campos: dict) -> dict:
    """Como a importação: aceita a data que já passou, que a tela e a IA não digitam (R-580)."""
    with db.transacao(banco) as con:
        return caderno.registrar_em(con, ator, tipo, campos, servico=False)
