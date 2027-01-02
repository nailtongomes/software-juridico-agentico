"""Linha de comando do operador: banco, equipe, tokens e servidor.

prumo comecar --nome "Ana Lima" --oab "RN 1234"    # primeiro sócio e o convite dele
prumo migrar
prumo pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
prumo token criar --pessoa pes_xxxx [--escopo prepara|leitura] [--nome "Claude da Ana"]
prumo token revogar --prefixo prumo_AbCdEf
prumo equipe
prumo demo            # escritório fictício para testar com a IA
prumo diario [--desde AAAA-MM-DD] [--repetir]        # lê o DJEN (o CNJ recusa hospedagem)
prumo copiar [--repetir]            # cópia de segurança conferida, todo dia
prumo restaurar [--dia AAAA-MM-DD]  # só num lugar vazio, nunca por cima
prumo restaurar --de pacote.zip     # abre aqui o que saiu de outro Prumo
prumo exportar --para escritorio.zip                 # leva tudo embora, a qualquer momento
prumo novo --escritorio "N3W Advocacia" --socio "Ana Silva"   # com PRUMO_ESCRITORIOS: mais um
prumo novo --de pacote.zip          # mais um, com os dados que saíram de outro Prumo
prumo novo --laboratorio             # dados inventados, que as IAs de teste apagam e refazem
prumo escritorios                   # todos os daqui: plano, uso e o que falhou
prumo apagar k7pm --nome "N3W Advocacia"          # banco e cópias, sem volta
prumo --em k7pm equipe              # qualquer comando, no escritório com esse código
prumo servir [--tudo]               # --tudo: servidor, diário e cópia num processo só
prumo ensaiar                       # testa a volta da cópia, sem tocar no banco em uso
prumo conferir                      # o que falta para o escritório começar
prumo uso [--dias 30]               # em quais ferramentas as IAs erram
prumo plano [teste|assinatura|proprio] [--banco-mb 300]   # vê ou muda os limites do escritório
prumo avisar                        # testa o aviso de falhas (PRUMO_AVISO_URL)
"""

import argparse
import os
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, NoReturn
from zoneinfo import ZoneInfo

from prumo import (
    chaves,
    contas,
    convites,
    copia,
    db,
    escritorio,
    escritorios,
    levar,
    limites,
    pessoas,
    rede,
    rotinas,
    socorro,
    uso,
    vivo,
)
from prumo.acesso import NIVEIS, PAPEIS
from prumo.config import Config, config
from prumo.erros import ErroPrumo, Invalido


def _banco(args: argparse.Namespace) -> Path:
    return Path(args.banco) if args.banco else Path(config().banco)


def _demo(banco: Path) -> None:
    """Escritório fictício: seis papéis, um token para cada pessoa e uma semana de trabalho."""
    from prumo import demonstracao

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
                raise Invalido("O escritório já tem sócio.", "Use: prumo convite --pessoa NOME")
        oab = escritorio.ler_oab(args.oab)
        quem = pessoas.criar_pessoa(banco, args.nome, "socio", args.email, oab)["id"]
    cfg = config()
    c = convites.convidar(banco, None, quem, escritorio=cfg.escritorio, url_publica=cfg.url_publica)
    print(f"Convite de {c['nome']} (vale 7 dias, abra no navegador):\n\n{c['url']}\n")
    return 0


def _diario(banco: Path, args: argparse.Namespace) -> int:
    from prumo import diario

    cfg = config()
    dele = cfg.model_copy(update={"banco": banco})

    def ler() -> int:
        r = diario.coletar(banco, diario.do_servidor(dele), args.desde, cfg.diario_tribunais)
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
    _repetir([rotinas.leitor(dele)], cfg)


def _copia(banco: Path, args: argparse.Namespace) -> int:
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
        print("As conexões não viajam: convide um sócio com prumo convite --pessoa NOME, e ele")
        print("convida os outros na tela Equipe.")
        return 0
    if args.comando == "socorrer":
        print(socorro.como_texto(socorro.socorrer(banco, destino, forcar=True)))
        return 0
    if args.comando == "restaurar":
        r = copia.restaurar(banco, destino, args.dia)
        print(f"Voltou {r['copia']}: {r['notas']} notas.")
        print("Chave trocada ou acesso tirado depois desta cópia voltou a valer: refaça a troca.")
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
    _repetir(rotinas.passos_da_copia(cfg.model_copy(update={"banco": banco})), cfg)


def _repetir(passos: list[Any], cfg: Config) -> NoReturn:
    while True:
        for passo in passos:
            passo(datetime.now(ZoneInfo(cfg.fuso)))
        time.sleep(60)


def _copiar_todos(cfg: Config) -> int:
    ruins = 0
    for codigo in escritorios.codigos(cfg):
        try:
            dele = escritorios.config_de(cfg, codigo)
            r = copia.fazer(dele.banco, dele.pasta_copias)
        except (ErroPrumo, sqlite3.Error) as erro:
            r = {"erro": str(erro)}
        ruins += "erro" in r
        print(f"{codigo}: {r.get('erro') or r['arquivo']}")
    if cfg.mestre.exists():
        print(f"banco mestre: {copia.do_mestre(cfg.mestre, cfg.pasta_do_mestre)}")
    return 1 if ruins else 0


def _novo(args: argparse.Namespace) -> int:
    r = escritorios.criar(
        config(),
        args.escritorio,
        args.socio,
        args.email,
        escritorio.ler_oab(args.oab),
        args.plano,
        args.de,
        args.laboratorio,
    )
    print(f"{r['mensagem']} Plano: {args.plano}.\n")
    if r["conexoes"]:
        print(f"Uma conexão por pessoa. Endereço: {config().url_publica.rstrip('/')}/mcp\n")
        for nome, chave in r["conexoes"].items():
            print(f"  {nome:14} {chave}")
        print(
            "\nGuarde agora: não aparecem de novo. Para limpar: ferramenta `recomecar`, como Ana."
        )
        return 0
    print(f"Convite de {r['socio']} (vale 7 dias; só para essa pessoa):\n\n  {r['convite']}\n")
    return 0


def _plano(banco: Path, args: argparse.Namespace) -> int:
    ajustes = {k: getattr(args, k) for k in limites.Plano._fields[1:]}
    if any(v is not None for v in ajustes.values()) and not args.nome:
        raise Invalido("Diga também o plano.", "Ex.: prumo plano teste --banco-mb 300")
    db.migrar(banco)
    if args.nome:
        limites.definir(banco, args.nome, **ajustes)
    print(limites.como_texto(config().escritorio, banco))
    return 0


def _entrar(codigo: str, comando: str) -> None:
    """Daqui em diante, este processo é de um escritório só."""
    cfg = config()
    if not cfg.escritorios:
        raise Invalido("Este servidor é de um escritório só.", "Rode o comando sem --em.")
    pasta = cfg.escritorios / codigo
    if comando in ("restaurar", "socorrer") and chaves.CODIGO.fullmatch(codigo) and pasta.is_dir():
        # o banco foi tirado do lugar, e é ele que a cópia vai repor
        nome, copias = codigo, cfg.copias / codigo if cfg.copias else pasta / "copias"
    else:
        dele = escritorios.config_de(cfg, codigo)
        nome, copias = dele.escritorio, dele.pasta_copias
    os.environ |= {
        "PRUMO_BANCO": str(pasta / escritorios.BANCO),
        "PRUMO_ESCRITORIO": nome,
        "PRUMO_COPIAS": str(copias),
        "PRUMO_ESCRITORIOS": "",
        "PRUMO_COMANDO": f"{os.environ.get('PRUMO_COMANDO') or 'prumo'} --em {codigo}",
    }
    config.cache_clear()


def _servir(args: argparse.Namespace) -> None:
    import uvicorn

    cfg = config()
    if not cfg.demo:
        for banco in _bancos(cfg):
            levar.varrer(banco.parent)
        abriu = bool(cfg.escritorios) or socorro.ao_subir(cfg, rotinas.dizer)
        socorro.ligar(cfg, rotinas.dizer)
        if not cfg.escritorios and abriu and (url := rotinas.primeiro_convite(cfg)):
            print(f"\nConvite do primeiro sócio (vale 7 dias, abra no navegador):\n\n{url}\n")
        if cfg.mestre and not _tem_chave_do_mestre(cfg.mestre):
            _mestre(cortar=False)
        if args.tudo or cfg.rotinas:
            rotinas.ligar(cfg)
        rotinas.ligar_vigia(cfg)
        rotinas.ligar_correio(cfg)
        rotinas.ligar_fluxos(cfg)
        if cfg.reiniciar:
            vivo.vigiar(args.porta, rotinas.dizer)
    uvicorn.run(
        "prumo.main:app",
        factory=True,
        host=args.host,
        port=args.porta,
        # contam as conexões paradas do proxy também; quem atende de verdade é limitado na guarita
        limit_concurrency=600,
        # o proxy reaproveita conexões por até 2 min. Fechar antes dele perde o pedido que vinha
        timeout_keep_alive=130,
    )


def _bancos(cfg: Config) -> list[Path]:
    if cfg.escritorios:
        return [cfg.escritorios / c / escritorios.BANCO for c in escritorios.codigos(cfg)]
    return [Path(cfg.banco)]


def _tem_chave_do_mestre(caminho: Path) -> bool:
    from prumo import mestre

    try:
        mestre.migrar(caminho)
        return mestre.tem_chave(caminho)
    except sqlite3.Error:  # quebrado, não segura os escritórios (R-291); quem conta é o servidor
        return True


def _conferir(banco: Path) -> int:
    from prumo import conferencia

    cfg = config().model_copy(update={"banco": banco})
    if cfg.escritorios:
        itens = conferencia.dos_escritorios(cfg)
        print(conferencia.como_texto(itens))
        print("\n" + conferencia.resumo(itens))
        return any(x.situacao == "falha" for x in itens)
    itens = conferencia.conferir(cfg)
    print(conferencia.como_texto(itens))
    if falta := any(x.situacao == "falha" for x in itens):
        return falta
    print("\nAntes de começar com dados reais (docs/entrada-no-ar.md):")
    resto = conferencia.primeiro_dia(cfg)
    print(conferencia.como_texto(resto))
    print("\n" + conferencia.resumo([*itens, *resto]))
    return 0


def _mestre(cortar: bool) -> int:
    from prumo import mestre

    cfg = config()
    if not cfg.mestre:
        raise Invalido("PRUMO_MESTRE está vazio.", "Veja docs/entrada-no-ar.md, “Banco mestre”.")
    url = f"{cfg.url_publica.rstrip('/')}/mestre/{mestre.nova_chave(cfg.mestre, cortar)}"
    print(f"Os pedidos dos escritórios. Não encaminhe:\n\n{url}\n\nPara a sua IA: {url}/mcp")
    return 0


def _medidas(args: argparse.Namespace) -> int:
    from prumo import mestre, producao

    cfg = config()
    if args.ver:
        print(producao.como_texto(producao.de_todos(cfg)))
        return 0
    if not cfg.mestre:
        raise Invalido("PRUMO_MESTRE está vazio.", "Para ver aqui mesmo: prumo medidas --ver.")
    if args.cortar:
        mestre.codigo_do_dia(cfg.mestre, trocar=True)
        print("Cortado. O código de hoje deixou de valer; o novo sai em: prumo medidas")
        return 0
    print(
        "Código de hoje. Só lê os números deste servidor e os testes cegos, e muda sozinho "
        f"amanhã:\n\n{mestre.codigo_do_dia(cfg.mestre)}\n\n"
        f"Endereço: {cfg.url_publica.rstrip('/')}/medidas (e /medidas/testes)\n"
        "Cabeçalho: Authorization: Bearer CÓDIGO\nNo celular: na página dos pedidos "
        "(prumo mestre)\nPara cortar agora: prumo medidas --cortar"
    )
    return 0


def _rodada(args: argparse.Namespace) -> int:
    from prumo import rodada

    cfg = config()
    if args.limpar:
        print(rodada.limpar(cfg, args.sim))
    elif args.ias:
        for x in rodada.criar(cfg, args.ias.split(","), args.curta):
            print(f"--- {x['ia']}: cole numa conversa nova\n\n{rodada.como_colar(x)}\n")
    else:
        print(rodada.como_texto(rodada.listar(cfg)))
    return 0


def _maquina(args: argparse.Namespace) -> int:
    from prumo import maquina

    if args.nova_chave:
        print(f"PRUMO_MAQUINAS_CHAVE={chaves.avulsa()}")
        return 0
    maquina.servir(config().maquinas_chave.strip(), args.porta, args.host).serve_forever()
    return 0


def _avisar(texto: str = "") -> int:
    from prumo import vigia

    cfg = config()
    if not cfg.aviso_url:
        raise Invalido("PRUMO_AVISO_URL está vazio.", "Veja docs/entrada-no-ar.md, “Avisos”.")
    texto = texto or (
        f"Prumo, {cfg.escritorio}: teste. É por aqui que chega o aviso quando algo falhar."
    )
    if erro := vigia.enviar(vigia.conferir_url(cfg.aviso_url), texto):
        raise Invalido(f"O aviso não saiu: {erro}.", "Confira o endereço em PRUMO_AVISO_URL.")
    print("Aviso enviado. Confira se chegou no celular ou no grupo.")
    return 0


def _de_todos(args: argparse.Namespace) -> int:
    """Num endereço de vários escritórios, o que vale sem dizer qual."""
    cfg = config()
    if args.comando == "servir":
        _servir(args)
    elif args.comando == "escritorios":
        print(escritorios.como_texto(escritorios.listar(cfg)))
        if cfg.contas:
            print(f"\n{contas.frase(contas.listar(cfg))}")
        print(f"\n{rede.frase(cfg.mestre)}")
    elif args.comando == "migrar":
        falhas = escritorios.preparar(cfg)
        print(f"{len(escritorios.codigos(cfg)) - len(falhas)} bancos prontos.")
        for codigo, erro in falhas.items():
            print(f"{codigo}: {erro}", file=sys.stderr)
        return 1 if falhas else 0
    elif args.comando == "conferir":
        return _conferir(Path(cfg.banco))
    elif args.comando == "mestre":
        return _mestre(args.cortar)
    elif args.comando == "medidas":
        return _medidas(args)
    elif args.comando == "avisar":
        return _avisar(args.texto)
    elif args.comando == "copiar" and not args.repetir:
        return _copiar_todos(cfg)
    elif args.comando == "copiar":
        _repetir(rotinas.passos_da_copia(cfg), cfg)
    elif args.comando == "diario" and args.repetir:
        _repetir([rotinas.para_todos(cfg, rotinas.leitor)], cfg)
    else:
        raise Invalido(
            "Aqui há vários escritórios: falta dizer em qual.",
            f"prumo --em CÓDIGO {args.comando} … Os códigos: prumo escritorios",
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="prumo", description="Operação do Prumo")
    p.add_argument("--banco", help="caminho do banco (padrão: PRUMO_BANCO)")
    p.add_argument("--em", metavar="CÓDIGO", help="em qual escritório, onde há vários")
    sub = p.add_subparsers(dest="comando", required=True)

    comecar = sub.add_parser("comecar", help="cadastra o primeiro sócio e mostra o convite dele")
    comecar.add_argument("--nome", required=True)
    comecar.add_argument("--email")
    comecar.add_argument("--oab")
    convite = sub.add_parser("convite", help="convite novo para alguém da equipe")
    convite.add_argument("--pessoa", required=True, help="nome, e-mail ou id")

    ler = sub.add_parser("diario", help="busca as publicações no DJEN")
    ler.add_argument("--desde", type=date.fromisoformat, help="AAAA-MM-DD")
    ler.add_argument("--repetir", action="store_true", help="roda todo dia, em PRUMO_DIARIO_HORAS")

    copiar = sub.add_parser("copiar", help="cópia de segurança do banco")
    copiar.add_argument("--repetir", action="store_true", help="todo dia, em PRUMO_COPIA_HORA")
    restaurar = sub.add_parser("restaurar", help="volta uma cópia, num lugar vazio")
    restaurar.add_argument("--dia", help="AAAA-MM-DD (padrão: a mais recente)")
    restaurar.add_argument("--de", type=Path, help="pacote.zip vindo de outro Prumo")
    sub.add_parser("escritorios", help="todos os daqui: plano, uso e o que falhou")
    novo = sub.add_parser("novo", help="mais um escritório neste endereço, já com o convite")
    novo.add_argument("--escritorio", default="", help="nome que aparece nas telas")
    novo.add_argument("--socio", default="", help="nome completo do primeiro sócio")
    novo.add_argument("--email")
    novo.add_argument("--oab", help="RN 1234")
    novo.add_argument("--de", type=Path, help="pacote.zip: começa com os dados dele")
    novo.add_argument(
        "--laboratorio", action="store_true", help="equipe inventada, para IAs testarem e limparem"
    )
    novo.add_argument("--plano", default="teste", choices=limites.PLANOS)
    fim = sub.add_parser("apagar", help="apaga um escritório suspenso: banco, cópias e cadastro")
    fim.add_argument("codigo", metavar="CÓDIGO")
    fim.add_argument("--nome", default="", help="o nome do escritório, por extenso, para confirmar")
    plano = sub.add_parser("plano", help="limites deste escritório")
    plano.add_argument("nome", nargs="?", choices=limites.PLANOS)
    plano.add_argument("--banco-mb", type=int, help="0: sem limite; vale para os demais")
    plano.add_argument("--pessoas", type=int)
    plano.add_argument("--por-minuto", type=int, help="chamadas da IA de cada pessoa")
    plano.add_argument("--por-dia", type=int, help="chamadas de todas as IAs do escritório")
    sub.add_parser("ensaiar", help="testa a volta da cópia, sem tocar no banco em uso")
    exportar = sub.add_parser("exportar", help="tudo num .zip: planilhas, JSON e o banco")
    exportar.add_argument("--para", type=Path, required=True)

    sub.add_parser("socorrer", help="banco com defeito: conserta, ou volta a última cópia boa")
    sub.add_parser("migrar", help="cria ou atualiza o banco")
    sub.add_parser("equipe", help="lista a equipe")
    sub.add_parser("demo", help="cria uma equipe fictícia com tokens")
    servir = sub.add_parser("servir", help="sobe o servidor")
    servir.add_argument("--host", default="127.0.0.1")
    servir.add_argument("--porta", type=int, default=int(os.environ.get("PORT") or 8000))
    servir.add_argument("--tudo", action="store_true", help="com o diário e a cópia de segurança")
    sub.add_parser("conferir", help="diz se está tudo pronto para abrir, e o que falta")

    dele = sub.add_parser("mestre", help="o endereço dos pedidos de todos os escritórios")
    dele.add_argument("--cortar", action="store_true", help="os endereços anteriores param")

    numeros = sub.add_parser("medidas", help="o código de hoje, que lê de fora só os números")
    numeros.add_argument("--ver", action="store_true", help="mostra os números aqui mesmo")
    numeros.add_argument("--cortar", action="store_true", help="o código de hoje deixa de valer")

    cego = sub.add_parser("rodada", help="teste cego: um link por IA, com nomes sorteados")
    cego.add_argument("--ias", default="", help='nomes, separados por vírgula: "Grok, Muse"')
    cego.add_argument("--curta", action="store_true", help="só os pedidos principais")
    cego.add_argument("--limpar", action="store_true", help="mostra o que dá para apagar")
    cego.add_argument("--sim", action="store_true", help="com --limpar: apaga os inventados")
    fora = sub.add_parser("maquina", help="este computador consulta o DJEN para o Prumo")
    fora.add_argument("--porta", type=int, default=8200)
    fora.add_argument("--host", default="127.0.0.1")
    fora.add_argument("--nova-chave", action="store_true", help="cria a chave e termina")

    medir = sub.add_parser("uso", help="em quais ferramentas as IAs erram")
    medir.add_argument("--dias", type=int, default=30)
    dizer = sub.add_parser("avisar", help="manda um aviso de teste para PRUMO_AVISO_URL")
    dizer.add_argument("--texto", default="", help="outra frase; sem cliente nem processo")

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
        return _rodar(args)
    except ErroPrumo as erro:
        print(erro.como_texto(), file=sys.stderr)
        return 1


def _rodar(args: argparse.Namespace) -> int:
    if args.em:
        _entrar(args.em, args.comando)
    if args.comando == "novo":
        return _novo(args)
    if args.comando == "rodada":
        return _rodada(args)
    if args.comando == "maquina":
        return _maquina(args)
    if args.comando == "apagar":
        r = escritorios.apagar(config(), args.codigo, args.nome)
        print(r["mensagem"], r["falta"], sep="\n")
        return 0
    if args.comando == "servir" and config().demo:  # não encosta no banco configurado
        _servir(args)
        return 0
    if config().escritorios and not args.banco:
        return _de_todos(args)
    banco = _banco(args)
    if args.comando in ("copiar", "ensaiar", "restaurar", "exportar", "socorrer"):
        return _copia(banco, args)
    if args.comando == "conferir":
        return _conferir(banco)
    if args.comando == "plano":
        return _plano(banco, args)
    if args.comando == "avisar":
        return _avisar(args.texto)
    if args.comando == "mestre":
        return _mestre(args.cortar)
    if args.comando == "medidas":
        return _medidas(args)
    if args.comando == "escritorios":
        raise Invalido(
            "Este servidor é de um escritório só.",
            "Para ter vários, veja docs/varios-escritorios.md.",
        )

    if args.comando == "servir":  # sobe até com defeito: é de pé que ele se conserta e avisa
        _servir(args)
        return 0
    copia.atualizar(banco, config().pasta_copias)
    if args.comando in ("comecar", "convite"):
        return _convite(banco, args)
    if args.comando == "diario":
        return _diario(banco, args)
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
        print(f"Pessoa criada: {x['id']} ({x['papel']}). Gere o token com 'prumo token criar'.")
    elif args.comando == "token" and args.acao == "criar":
        with db.leitura(banco) as con:
            quem = pessoas.resolver(con, args.pessoa)
        print(pessoas.criar_token(banco, quem, args.escopo, args.nome))
    elif args.comando == "token" and args.acao == "revogar":
        n = pessoas.revogar_token(banco, args.prefixo)
        print("Token revogado." if n else "Nenhum token ativo com esse prefixo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
