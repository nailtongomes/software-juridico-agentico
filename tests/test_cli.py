"""Linha de comando: equipe, tokens e o escritório de demonstração."""

from pauta import cli, pessoas
from pauta.erros import NaoAutenticado


def test_demo_e_revogacao(tmp_path, capsys):
    banco = tmp_path / "demo.db"
    assert cli.main(["--banco", str(banco), "demo"]) == 0
    linhas = [x for x in capsys.readouterr().out.splitlines() if "pauta_" in x]
    assert len(linhas) == 6
    token = linhas[0].split()[-1]
    assert pessoas.autenticar(banco, token, "cli").papel == "socio"

    cli.main(["--banco", str(banco), "token", "revogar", "--prefixo", token[:12]])
    try:
        pessoas.autenticar(banco, token, "cli")
        raise AssertionError("token revogado ainda vale")
    except NaoAutenticado:
        pass


def test_pessoa_e_token(tmp_path, capsys):
    banco = tmp_path / "p.db"
    cli.main(["--banco", str(banco), "pessoa", "criar", "--nome", "Rui", "--papel", "advogado"])
    pessoa_id = capsys.readouterr().out.split()[2]
    cli.main(
        ["--banco", str(banco), "token", "criar", "--pessoa", pessoa_id, "--escopo", "leitura"]
    )
    token = capsys.readouterr().out.strip()
    assert pessoas.autenticar(banco, token, "cli").escopo == "leitura"


def test_token_pelo_nome_da_pessoa(tmp_path, capsys):
    banco = tmp_path / "pauta.db"
    cli.main(["--banco", str(banco), "comecar", "--nome", "Rita Prado", "--oab", "RN 9001"])
    capsys.readouterr()
    cli.main(["--banco", str(banco), "token", "criar", "--pessoa", "rita prado"])
    ator = pessoas.autenticar(banco, capsys.readouterr().out.strip(), "ia")
    assert ator.nome == "Rita Prado" and ator.papel == "socio"
