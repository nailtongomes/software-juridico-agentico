"""Linha de comando do operador: banco, equipe, tokens e servidor.

pauta comecar --nome "Ana Lima" --oab "RN 1234"    # primeiro sócio e o convite dele
pauta migrar
pauta pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
pauta token criar --pessoa pes_xxxx [--escopo prepara|leitura] [--nome "Claude da Ana"]
pauta token revogar --prefixo pauta_AbCdEf
pauta equipe
pauta demo            # escritório fictício para testar com a IA
pauta diario [--desde AAAA-MM-DD] [--repetir]        # lê o DJEN (o CNJ recusa hospedagem)
pauta copiar [--repetir]            # cópia de segurança conferida, todo dia
pauta restaurar [--dia AAAA-MM-DD]  # só num lugar vazio, nunca por cima
pauta restaurar --de pacote.zip     # abre aqui o que saiu de outro Pauta
pauta exportar --para escritorio.zip                 # leva tudo embora, a qualquer momento
pauta novo silva --escritorio "Silva Advogados" --socio "Ana Silva"   # outro escritório, pronto
pauta novo silva --de pacote.zip                     # outro escritório, com os dados de um pacote
pauta --pasta dados/escritorios/silva servir         # qualquer comando, no escritório daquela pasta
pauta servir [--tudo]               # --tudo: servidor, diário e cópia num processo só
pauta ensaiar                       # testa a volta da cópia, sem tocar no banco em uso
pauta conferir                      # o que falta para o escritório começar
pauta uso [--dias 30]               # em quais ferramentas as IAs erram
pauta plano [teste|assinatura|proprio] [--banco-mb 300]   # vê ou muda os limites do escritório
pauta plano --todos dados/escritorios                # todos os hospedados aqui, com o uso
pauta avisar                        # testa o aviso de falhas (PAUTA_AVISO_URL)
"""

import argparse
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values

from pauta import convites, db, escritorio, levar, limites, pessoas, uso
from pauta.acesso import NIVEIS, PAPEIS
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
    from pauta import captura, diario

    cfg = config()

    def ler() -> int:
        r = diario.coletar(banco, diario.Cnj(cfg.djen_url), args.desde, cfg.diario_tribunais)
        print(
            f"{datetime.now():%d/%m %H:%M} {r['novas']} novas, {r['repetidas']} repetidas, "
            f"{r.get('conferir', 0)} para conferir, {r['lidos']} lidas em cadernos. "
            f"Fontes: {', '.join(r['fontes'])}",
            *r["falhas"],
            sep="\n",
            flush=True,
        )
        return 1 if r["falhas"] else 0

    if not args.repetir:
        return ler()
    robo = captura.Robo(
        banco,
        diario.Cnj(cfg.djen_url),
        cfg.diario_horas,
        cfg.diario_tribunais,
        lambda m: print(f"{datetime.now():%d/%m %H:%M} {m}", flush=True),
    )
    while True:
        robo.passo(datetime.now(ZoneInfo(cfg.fuso)))
        time.sleep(60)


def _copia(banco: Path, args: argparse.Namespace) -> int:
    from pauta import copia

    cfg = config()
    # com --banco, as pastas são as que ficam ao lado dele
    destino = cfg.copias or banco.parent / "copias"
    if args.comando == "ensaiar":
        r = copia.ensaiar(banco, destino)
        contas = ", ".join(f"{n} {t}" for t, n in sorted(r["tipos"].items())) or "banco vazio"
        print(f"A cópia {r['copia']} volta inteira: {contas}.")
        return 0
    if args.comando == "restaurar" and args.de:
        ficha = levar.abrir(banco, args.de)
        print(f"Voltou o pacote de {ficha.get('escritorio')}, gerado em {ficha.get('gerado_em')}.")
        print("As conexões não viajam: convide um sócio com pauta convite --pessoa NOME, e ele")
        print("convida os outros na tela Equipe.")
        return 0
    if args.comando == "restaurar":
        r = copia.restaurar(banco, destino, args.dia)
        print(f"Voltou {r['copia']}: {r['notas']} notas.")
        return 0
    db.migrar(banco)
    if args.comando == "exportar":
        contas = levar.pacote(banco, args.para, escritorio=cfg.escritorio)["contas"]
        print(f"{args.para}:", ", ".join(f"{n} {t}" for t, n in contas.items()))
        print("O arquivo tem tudo, inclusive casos sigilosos e notas particulares. Guarde com")
        print("cuidado. Os sócios são avisados.")
        return 0
    if not args.repetir:
        r = copia.fazer(banco, destino)
        print(r.get("erro") or f"Cópia pronta e conferida: {destino / r['arquivo']}")
        if cfg.mestre and cfg.mestre.exists():
            print(f"E a do banco mestre: {destino / copia.do_mestre(cfg.mestre, destino)}")
        return 1 if "erro" in r else 0
    robo = copia.Robo(
        banco,
        destino,
        cfg.copia_hora,
        lambda m: print(f"{datetime.now():%d/%m %H:%M} {m}", flush=True),
        cfg.mestre,
    )
    robo.rodar(lambda: datetime.now(ZoneInfo(cfg.fuso)))
    return 0


def _novo(args: argparse.Namespace) -> int:
    onde = args.em or Path(config().banco).parent / "escritorios"
    r = levar.novo(
        onde,
        args.curto,
        escritorio=args.escritorio,
        socio=args.socio,
        email=args.email,
        oab=escritorio.ler_oab(args.oab),
        endereco=args.endereco,
        pacote=args.de,
        plano=args.plano,
    )
    print(f"{r['escritorio']} está pronto em {r['pasta']}.\n")
    if args.plano == "proprio":
        print("Sem limite de espaço nem de uso. É hóspede no seu servidor? Limite com:\n")
        print(f"  {levar.comando(r['pasta'])} plano teste\n")
    print(f"Para ligar:\n\n  {levar.comando(r['pasta'])} servir --tudo\n")
    print(f"Convite de {r['socio']} (vale 7 dias, abra depois de ligar):\n\n  {r['convite']}\n")
    return 0


def _plano(banco: Path, args: argparse.Namespace) -> int:
    if args.todos:
        achados = {x.parent.parent.name: x for x in sorted(args.todos.glob("*/dados/pauta.db"))}
        if not achados:
            raise Invalido(f"Não há escritórios em {args.todos}.")
        print(limites.como_texto(achados))
        return 0
    ajustes = {k: getattr(args, k) for k in limites.Plano._fields[1:]}
    if any(v is not None for v in ajustes.values()) and not args.nome:
        raise Invalido("Diga também o plano.", "Ex.: pauta plano teste --banco-mb 300")
    db.migrar(banco)
    if args.nome:
        limites.definir(banco, args.nome, **ajustes)
    print(limites.como_texto({config().escritorio: banco}))
    return 0


def _entrar(pasta: Path) -> None:
    """As configurações do escritório daquela pasta valem mais que as do ambiente: num contêiner, o
    ambiente aponta para outro banco."""
    arquivo = pasta / ".env"
    if not arquivo.is_file():
        raise Invalido(f"Não há escritório em {pasta}.", "Crie com: pauta novo NOME-CURTO")
    for nome, valor in dotenv_values(arquivo).items():
        if nome.startswith("PAUTA_") and valor is not None:
            os.environ[nome] = valor
    config.cache_clear()


def _servir(args: argparse.Namespace) -> None:
    import uvicorn

    from pauta import rotinas

    cfg = config()
    if not cfg.demo:
        levar.varrer(Path(cfg.banco).parent)
        if url := rotinas.primeiro_convite(cfg):
            print(f"\nConvite do primeiro sócio (vale 7 dias, abra no navegador):\n\n{url}\n")
        if cfg.mestre and not _tem_chave_do_mestre(cfg.mestre):
            _mestre(cortar=False)
        if args.tudo or cfg.rotinas:
            rotinas.ligar(cfg)
        rotinas.ligar_vigia(cfg)
        rotinas.ligar_correio(cfg)
        rotinas.ligar_ciclos(cfg)
    uvicorn.run(
        "pauta.main:app",
        factory=True,
        host=args.host,
        port=args.porta,
        limit_concurrency=200,  # além disso, responde 503 na hora em vez de travar todos
    )


def _tem_chave_do_mestre(caminho: Path) -> bool:
    from pauta import mestre

    mestre.migrar(caminho)
    return mestre.tem_chave(caminho)


def _conferir(banco: Path) -> int:
    from pauta import conferencia

    cfg = config().model_copy(update={"banco": banco})
    itens = conferencia.conferir(cfg)
    print(conferencia.como_texto(itens))
    if falta := any(x.situacao == "falha" for x in itens):
        return falta
    print("\nAntes de começar com dados reais (docs/entrada-no-ar.md):")
    print(conferencia.como_texto(conferencia.primeiro_dia(cfg)))
    return 0


def _mestre(cortar: bool) -> int:
    from pauta import mestre

    cfg = config()
    if not cfg.mestre:
        raise Invalido("PAUTA_MESTRE está vazio.", "Veja docs/entrada-no-ar.md, “Banco mestre”.")
    url = f"{cfg.url_publica.rstrip('/')}/mestre/{mestre.nova_chave(cfg.mestre, cortar)}"
    print(f"Os pedidos dos escritórios. Não encaminhe:\n\n{url}\n\nPara a sua IA: {url}/mcp")
    return 0


def _avisar() -> int:
    from pauta import vigia

    cfg = config()
    if not cfg.aviso_url:
        raise Invalido("PAUTA_AVISO_URL está vazio.", "Veja docs/entrada-no-ar.md, “Avisos”.")
    texto = f"Pauta, {cfg.escritorio}: teste. É por aqui que chega o aviso quando algo falhar."
    if erro := vigia.enviar(vigia.conferir_url(cfg.aviso_url), texto):
        raise Invalido(f"O aviso não saiu: {erro}.", "Confira o endereço em PAUTA_AVISO_URL.")
    print("Aviso enviado. Confira se chegou no celular ou no grupo.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pauta", description="Operação do Pauta")
    p.add_argument("--banco", help="caminho do banco (padrão: PAUTA_BANCO)")
    p.add_argument("--pasta", type=Path, help="escritório criado com `pauta novo`")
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

    copiar = sub.add_parser("copiar", help="cópia de segurança do banco")
    copiar.add_argument("--repetir", action="store_true", help="todo dia, em PAUTA_COPIA_HORA")
    restaurar = sub.add_parser("restaurar", help="volta uma cópia, num lugar vazio")
    restaurar.add_argument("--dia", help="AAAA-MM-DD (padrão: a mais recente)")
    restaurar.add_argument("--de", type=Path, help="pacote.zip vindo de outro Pauta")
    novo = sub.add_parser("novo", help="cria um escritório, já com o convite do sócio")
    novo.add_argument("curto", help="nome curto, sem espaço nem acento: silva-advogados")
    novo.add_argument("--escritorio", default="", help="nome que aparece nas telas")
    novo.add_argument("--socio", default="", help="nome completo do primeiro sócio")
    novo.add_argument("--email")
    novo.add_argument("--oab", help="RN 1234")
    novo.add_argument("--endereco", default="http://localhost:8000", help="https://…")
    novo.add_argument("--de", type=Path, help="pacote.zip: começa com os dados dele")
    novo.add_argument("--em", type=Path, help="onde criar (padrão: escritorios, ao lado do banco)")
    novo.add_argument("--plano", default="proprio", choices=limites.PLANOS)
    plano = sub.add_parser("plano", help="limites deste escritório, ou de todos os daqui")
    plano.add_argument("nome", nargs="?", choices=limites.PLANOS)
    plano.add_argument("--banco-mb", type=int, help="0: sem limite; vale para os demais")
    plano.add_argument("--pessoas", type=int)
    plano.add_argument("--por-minuto", type=int, help="chamadas da IA de cada pessoa")
    plano.add_argument("--por-dia", type=int, help="chamadas de todas as IAs do escritório")
    plano.add_argument("--todos", type=Path, metavar="PASTA", help="a pasta dos escritórios")
    sub.add_parser("ensaiar", help="testa a volta da cópia, sem tocar no banco em uso")
    exportar = sub.add_parser("exportar", help="tudo num .zip: planilhas, JSON e o banco")
    exportar.add_argument("--para", type=Path, required=True)

    sub.add_parser("migrar", help="cria ou atualiza o banco")
    sub.add_parser("equipe", help="lista a equipe")
    sub.add_parser("demo", help="cria uma equipe fictícia com tokens")
    servir = sub.add_parser("servir", help="sobe o servidor")
    servir.add_argument("--host", default="127.0.0.1")
    servir.add_argument("--porta", type=int, default=int(os.environ.get("PORT") or 8000))
    servir.add_argument("--tudo", action="store_true", help="com o diário e a cópia de segurança")
    sub.add_parser("conferir", help="mostra o que falta para o escritório começar")

    dele = sub.add_parser("mestre", help="o endereço dos pedidos de todos os escritórios")
    dele.add_argument("--cortar", action="store_true", help="os endereços anteriores param")

    medir = sub.add_parser("uso", help="em quais ferramentas as IAs erram")
    medir.add_argument("--dias", type=int, default=30)
    sub.add_parser("avisar", help="manda um aviso de teste para PAUTA_AVISO_URL")

    pessoa = sub.add_parser("pessoa").add_subparsers(dest="acao", required=True)
    criar = pessoa.add_parser("criar")
    criar.add_argument("--nome", required=True)
    criar.add_argument("--papel", required=True, choices=PAPEIS)
    criar.add_argument("--email")
    criar.add_argument("--oab")

    token = sub.add_parser("token").add_subparsers(dest="acao", required=True)
    tcriar = token.add_parser("criar")
    tcriar.add_argument("--pessoa", required=True, help="nome, e-mail ou id")
    tcriar.add_argument("--escopo", default="total", choices=NIVEIS)
    tcriar.add_argument("--nome", default="", help="ex.: Claude da Ana")
    trevogar = token.add_parser("revogar")
    trevogar.add_argument("--prefixo", required=True, help="os 12 primeiros caracteres")

    args = p.parse_args(argv)
    try:
        if args.pasta:
            _entrar(args.pasta)
        if args.comando == "novo":
            return _novo(args)
    except ErroPauta as erro:
        print(erro.como_texto(), file=sys.stderr)
        return 1
    banco = _banco(args)
    if args.comando in ("copiar", "ensaiar", "restaurar", "exportar"):
        try:
            return _copia(banco, args)
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
    if args.comando == "conferir":
        return _conferir(banco)
    if args.comando == "plano":
        try:
            return _plano(banco, args)
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
    if args.comando == "avisar":
        try:
            return _avisar()
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
    if args.comando == "mestre":
        try:
            return _mestre(args.cortar)
        except ErroPauta as erro:
            print(erro.como_texto(), file=sys.stderr)
            return 1
    if args.comando == "servir" and config().demo:  # não encosta no banco configurado
        _servir(args)
        return 0
    try:
        db.migrar(banco)
    except ErroPauta as erro:
        print(erro.como_texto(), file=sys.stderr)
        return 1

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
    elif args.comando == "uso":
        print(uso.como_texto(uso.resumo(banco, args.dias)))
    elif args.comando == "demo":
        _demo(banco)
    elif args.comando == "pessoa":
        x = pessoas.criar_pessoa(banco, args.nome, args.papel, args.email, args.oab)
        print(f"Pessoa criada: {x['id']} ({x['papel']}). Gere o token com 'pauta token criar'.")
    elif args.comando == "token" and args.acao == "criar":
        with db.leitura(banco) as con:
            quem = pessoas.resolver(con, args.pessoa)
        print(pessoas.criar_token(banco, quem, args.escopo, args.nome))
    elif args.comando == "token" and args.acao == "revogar":
        n = pessoas.revogar_token(banco, args.prefixo)
        print("Token revogado." if n else "Nenhum token ativo com esse prefixo.")
    elif args.comando == "servir":
        _servir(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
