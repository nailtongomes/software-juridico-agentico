"""Linha de comando do operador: banco, equipe, tokens e servidor.

pauta comecar --nome "Ana Lima" --oab "RN 1234"    # primeiro sócio e o convite dele
pauta migrar
pauta pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
pauta token criar --pessoa pes_xxxx [--escopo leitura] [--nome "Claude da Ana"]
pauta token revogar --prefixo pauta_AbCdEf
pauta equipe
pauta demo            # escritório fictício para testar com a IA
pauta diario [--desde AAAA-MM-DD] [--repetir]        # lê o DJEN (só funciona no Brasil)
pauta servir
"""

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pauta import convites, db, escritorio, pessoas
from pauta.acesso import PAPEIS
from pauta.config import config
from pauta.erros import ErroPauta, Invalido


def _banco(args: argparse.Namespace) -> Path:
    return Path(args.banco) if args.banco else Path(config().banco)


def _demo(banco: Path) -> None:
    """Escritório fictício: seis papéis, um token para cada pessoa e uma semana de trabalho."""
    from pauta import demonstracao

    gente, tokens = demonstracao.criar_equipe(banco)
    demonstracao.popular(banco, gente)
    print("Escritório fictício criado. Guarde os tokens: eles não aparecem de novo.\n")
    for chave, nome, papel, *_ in demonstracao.EQUIPE:
        print(f"{nome:12} {papel:14} {gente[chave].pessoa_id}  {tokens[chave]}")


def _convite(banco: Path, args: argparse.Namespace) -> int:
    quem = getattr(args, "pessoa", None)
    if args.comando == "comecar":
        with db.leitura(banco) as con:
            if any(p["papel"] == "socio" for p in pessoas.listar(con)):
                raise Invalido("O escritório já tem sócio.", "Use: pauta convite --pessoa NOME")
        oab = escritorio.ler_oab(args.oab)
        quem = pessoas.criar_pessoa(banco, args.nome, "socio", args.email, oab)["id"]
    cfg = config()
    c = convites.convidar(banco, None, quem, escritorio=cfg.escritorio, url_publica=cfg.url_publica)
    print(f"Convite de {c['nome']} (vale 7 dias, abra no navegador):\n\n{c['url']}\n")
    return 0


def _diario(banco: Path, args: argparse.Namespace) -> int:
    from pauta import diario

    cfg = config()

    def ler() -> int:
        r = diario.coletar(banco, diario.Cnj(cfg.djen_url), args.desde, cfg.diario_tribunais)
        print(
            f"{datetime.now():%d/%m %H:%M} {r['novas']} novas, {r['repetidas']} repetidas, "
            f"{r['lidos']} lidas em cadernos. Fontes: {', '.join(r['fontes'])}",
            *r["falhas"],
            sep="\n",
            flush=True,
        )
        return 1 if r["falhas"] else 0

    if not args.repetir:
        return ler()
    for espera in diario.esperas(cfg.diario_horas, lambda: datetime.now(ZoneInfo(cfg.fuso))):
        time.sleep(espera)
        try:
            ler()
        except Exception as erro:  # o próximo horário tenta de novo; o atraso vira alerta (R-127)
            print(f"diário: {erro}", file=sys.stderr, flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pauta", description="Operação do Pauta")
    p.add_argument("--banco", help="caminho do banco (padrão: PAUTA_BANCO)")
    sub = p.add_subparsers(dest="comando", required=True)

    comecar = sub.add_parser("comecar", help="cadastra o primeiro sócio e mostra o convite dele")
    comecar.add_argument("--nome", required=True)
    comecar.add_argument("--email")
    comecar.add_argument("--oab")
    convite = sub.add_parser("convite", help="convite novo para alguém da equipe")
    convite.add_argument("--pessoa", required=True, help="nome, e-mail ou id")

    ler = sub.add_parser("diario", help="busca as publicações no DJEN")
    ler.add_argument("--desde", type=date.fromisoformat, help="AAAA-MM-DD")
    ler.add_argument("--repetir", action="store_true", help="roda todo dia, em PAUTA_DIARIO_HORAS")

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

    if args.comando in ("comecar", "convite"):
        try:
            return _convite(banco, args)
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
    if args.comando == "diario":
        try:
            return _diario(banco, args)
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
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
