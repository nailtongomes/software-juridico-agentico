"""Linha de comando do operador: banco, equipe, tokens e servidor.

pauta migrar
pauta pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
pauta token criar --pessoa pes_xxxx [--escopo leitura] [--nome "Claude da Ana"]
pauta token revogar --prefixo pauta_AbCdEf
pauta equipe
pauta demo            # escritório fictício para testar com a IA
pauta servir
"""

import argparse
import sys
from pathlib import Path

from pauta import db, pessoas
from pauta.acesso import PAPEIS
from pauta.config import config


def _banco(args: argparse.Namespace) -> Path:
    return Path(args.banco) if args.banco else Path(config().banco)


def _demo(banco: Path) -> None:
    """Escritório fictício com os cinco papéis e um token para cada pessoa."""
    equipe = [
        ("Ana Lima", "socio", "ana@demo.adv.br", "RN 1001"),
        ("Bruno Costa", "advogado", "bruno@demo.adv.br", "RN 2002"),
        ("Carla Dias", "advogado", "carla@demo.adv.br", "RN 3003"),
        ("Dora Melo", "controladoria", "dora@demo.adv.br", None),
        ("Eva Rocha", "secretaria", "eva@demo.adv.br", None),
        ("Caio Nunes", "estagiario", "caio@demo.adv.br", None),
    ]
    print("Equipe fictícia criada. Guarde os tokens: eles não aparecem de novo.\n")
    for nome, papel, email, oab in equipe:
        pessoa = pessoas.criar_pessoa(banco, nome, papel, email, oab)
        token = pessoas.criar_token(banco, pessoa["id"], nome=f"demo {nome}")
        print(f"{nome:12} {papel:14} {pessoa['id']}  {token}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pauta", description="Operação do Pauta")
    p.add_argument("--banco", help="caminho do banco (padrão: PAUTA_BANCO)")
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("migrar", help="cria ou atualiza o banco")
    sub.add_parser("equipe", help="lista a equipe")
    sub.add_parser("demo", help="cria uma equipe fictícia com tokens")
    servir = sub.add_parser("servir", help="sobe o servidor")
    servir.add_argument("--host", default="127.0.0.1")
    servir.add_argument("--porta", type=int, default=8000)

    pessoa = sub.add_parser("pessoa").add_subparsers(dest="acao", required=True)
    criar = pessoa.add_parser("criar")
    criar.add_argument("--nome", required=True)
    criar.add_argument("--papel", required=True, choices=PAPEIS)
    criar.add_argument("--email")
    criar.add_argument("--oab")

    token = sub.add_parser("token").add_subparsers(dest="acao", required=True)
    tcriar = token.add_parser("criar")
    tcriar.add_argument("--pessoa", required=True, help="id da pessoa")
    tcriar.add_argument("--escopo", default="total", choices=("total", "leitura"))
    tcriar.add_argument("--nome", default="", help="ex.: Claude da Ana")
    trevogar = token.add_parser("revogar")
    trevogar.add_argument("--prefixo", required=True, help="os 12 primeiros caracteres")

    args = p.parse_args(argv)
    banco = _banco(args)
    db.migrar(banco)

    if args.comando == "migrar":
        print(f"Banco pronto em {banco}.")
    elif args.comando == "equipe":
        with db.leitura(banco) as con:
            for x in pessoas.listar(con):
                print(f"{x['id']}  {x['papel']:14} {x['nome']}  {x['email'] or ''}")
    elif args.comando == "demo":
        _demo(banco)
    elif args.comando == "pessoa":
        x = pessoas.criar_pessoa(banco, args.nome, args.papel, args.email, args.oab)
        print(f"Pessoa criada: {x['id']} ({x['papel']}). Gere o token com 'pauta token criar'.")
    elif args.comando == "token" and args.acao == "criar":
        print(pessoas.criar_token(banco, args.pessoa, args.escopo, args.nome))
    elif args.comando == "token" and args.acao == "revogar":
        n = pessoas.revogar_token(banco, args.prefixo)
        print("Token revogado." if n else "Nenhum token ativo com esse prefixo.")
    elif args.comando == "servir":
        import uvicorn

        uvicorn.run("pauta.main:app", factory=True, host=args.host, port=args.porta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
