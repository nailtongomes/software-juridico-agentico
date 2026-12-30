"""A lista do dia: uma só, em três blocos, igual na conversa, na tela e no e-mail (R-439).

`vence`: o que tem data. `espera`: o que pede um sim, um não ou uma correção. `mudou`: o que os
outros fizeram. Cada assunto é um fio, e aparece uma vez: a data a confirmar, a peça a conferir e a
novidade sobre um prazo ficam no fio dele, e não em outra lista (R-440).
"""

from datetime import timedelta
from typing import Any

from prumo import tempo
from prumo.relogio import dizer_dia, hoje

PERTO = 7  # dias: o que vence até aqui não se dobra
AO_MENOS = 3  # o que há mais adiante, para ninguém ser pego de surpresa
NO_BLOCO = 5
MUDANCAS = 3
# tem resposta própria, ou é forte demais para virar uma linha dentro de outro assunto
SOZINHAS = ("pedido_atendido", "passagem", "mencao", "mexeu_vencido")
PEDE = {
    "prazo": "falta você confirmar a data",
    "dispensa": "falta você dizer se não precisa mesmo",
    "documento": "falta você conferir a peça",
    "risco": "falta você confirmar o risco",
}


def montar(d: dict[str, Any]) -> dict[str, Any]:
    """Recebe o que `conexao.onde_estamos` juntou e devolve os três blocos, já sem repetição."""
    vence = _com_data(d)
    dos_fios = {f["id"]: f for f in vence}
    a_conferir = []
    for c in d["para_conferir"]:
        fio = dos_fios.get(c["trabalho_id"] if c["tipo"] == "documento" else c["id"])
        if fio:
            fio["confere"].append(c)
            fio["pede"] = PEDE[c["tipo"]]
        else:
            a_conferir.append(c)
    # tarefa sem pressa que já voltou pronta não fica escondida atrás da data
    prontas = [f for f in vence if f["tipo"] == "tarefa" and f["pede"] and not f["perto"]]
    vence = [f for f in vence if f not in prontas]
    espera = _esperando(d, a_conferir, prontas)
    dos_fios |= {f["id"]: f for f in espera}
    mudou = _mudou(d, dos_fios)
    na_frente, depois = _dobrar(vence)
    # prazo ocupa o dia em que precisa ficar pronto, e não só o da data fatal
    quando = [(f["x"].get("interna") or f["data"] or "9999", f["minutos"]) for f in vence]
    de_hoje = sum(quanto for dia, quanto in quando if dia[:10] <= str(hoje()))
    return {
        "vence": na_frente,
        "tempo_de_hoje": tempo.dizer(de_hoje) if de_hoje else "",
        "vence_depois": depois,
        "espera": espera,
        "mudou": mudou[:MUDANCAS],
        "mudou_depois": mudou[MUDANCAS:],
    }


def manchete(dia: dict[str, Any]) -> str:
    """O dia numa frase, no alto da tela do celular (R-529). Só conta o que a lista mostra."""
    fios, agora = [*dia["vence"], *dia["vence_depois"]], hoje().isoformat()
    vencidos = sum(f["atrasado"] for f in fios)
    de_hoje = sum(f["data"][:10] == agora and not f["atrasado"] for f in fios)
    decidir = len(dia["espera"])
    partes = [f"{vencidos} {'atrasado' if vencidos == 1 else 'atrasados'}"] if vencidos else []
    partes += [f"{de_hoje} para hoje"] if de_hoje else []
    partes += [f"{decidir} para decidir"] if decidir else []
    if vencidos or de_hoje:
        return ", ".join(partes[:-1]) + (" e " if partes[:-1] else "") + partes[-1]
    proximo = min((f["data"][:10] for f in fios if f["data"]), default="")
    if proximo:
        partes.append(f"o próximo é {dizer_dia(proximo)}")
    return ", ".join(["Nada com data para hoje", *partes])


def separar(dia: dict[str, Any], passos: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Os primeiros dias viram cartões. O que atrasou continua na lista, à vista (R-530)."""
    fios = [*dia["vence"], *dia["vence_depois"]]
    saem = [f for f in fios if f["id"] in passos and not (f["atrasado"] or f["pede"])]
    for bloco in ("vence", "vence_depois"):
        dia[bloco] = [f for f in dia[bloco] if f not in saem]
    return sorted((f | passos[f["id"]] for f in saem), key=lambda f: f["n"])


def _fio(tipo: str, x: dict[str, Any], titulo: str, **extra: Any) -> dict[str, Any]:
    """`x` é o item como veio. `pede`: o que falta da pessoa; `novas`: o que mudou no assunto."""
    return {
        "id": x.get("id") or tipo,
        "tipo": tipo,
        "titulo": titulo.removeprefix("Prazo: "),
        "data": x.get("data") or "",
        "hora": x.get("hora") or "",
        "quando": x.get("quando") or "",
        "atrasado": bool(x.get("atrasado")),
        "para_hoje": bool(x.get("para_hoje")),
        "pede": "",
        "confere": [],
        "novas": [],
        "primeiro": False,
        "x": x,
        **extra,
    }


def _com_data(d: dict[str, Any]) -> list[dict[str, Any]]:
    fios = [_fio("prazo", x, x["titulo"]) for x in d["meus_prazos"]]
    fios += [_fio("tarefa", x, x["titulo"]) for x in d["minhas_tarefas"]]
    fios += [_fio("compromisso", x, x["titulo"]) for x in (*d["hoje"], *d["proximos"])]
    ja = {f["id"] for f in fios}
    fios += [
        _fio("cobertura", x, _coberto(x), de=c["pessoa"])
        for c in d["cobrindo"]
        for x in c["itens"]
        if x["id"] not in ja
    ]
    ate = (hoje() + timedelta(days=PERTO)).isoformat()
    for f in fios:
        f["perto"] = bool(f["data"]) and f["data"][:10] <= ate
        f["minutos"] = tempo.minutos(f["x"].get("tipo") or f["tipo"], f["x"])
        f["tempo"] = tempo.dizer(f["minutos"]) if f["minutos"] else ""
        if f["x"].get("voltou"):
            f["pede"] = "voltou pronto: falta você conferir"
    fios.sort(key=lambda f: (f["data"][:10] or "9999", f["tipo"] == "tarefa", f["hora"]))
    # no mesmo dia, o interno vem por último (R-506)
    # o próximo prazo abre a lista, ainda que haja reunião antes: é o que não se pode perder
    if proximo := next((f for f in fios if f["tipo"] == "prazo"), None):
        proximo["primeiro"] = True
        fios.remove(proximo)
        fios.insert(0, proximo)
    return fios


def _coberto(x: dict[str, Any]) -> str:
    """O processo entra pela data de revisão: só o número não diz o que fazer com ele."""
    return f"Rever o processo {x['titulo']}" if x.get("tipo") == "processo" else x["titulo"]


def _dobrar(fios: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """O que fica à vista e o que se dobra. Prazo perto e o que pede resposta nunca se dobram."""
    frente, depois = [], []
    for n, f in enumerate(fios):
        nunca = f["pede"] or (f["perto"] and "prazo" in (f["tipo"], f["x"].get("tipo")))
        cabe = n < AO_MENOS or (f["perto"] and n < NO_BLOCO)
        (frente if nunca or cabe else depois).append(f)
    return frente, depois


def _esperando(
    d: dict[str, Any], a_conferir: list[dict[str, Any]], prontas: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    fios = []
    if d["esperas"] or d["recados"]:
        fios.append(_fio("cuidado", {}, "Sobre o acesso e as mudanças grandes"))
    if d["alertas"]:
        fios.append(_fio("aviso", {"lista": d["alertas"]}, "Atenção"))
    if d["chegou"]:
        n, atrasados = len(d["chegou"]), sum(bool(x["atraso"]) for x in d["chegou"])
        x = {"lista": d["chegou"], "atrasado": atrasados, "atrasados": atrasados}
        fios.append(_fio("chegou", x, f"Dar destino ao que chegou: {n}"))
    fios += [_fio("conferir", c, c["titulo"], pede=PEDE[c["tipo"]]) for c in a_conferir]
    fios += [_fio("pedido", x, x["titulo"]) for x in d["pedidos_para_mim"]]
    fios += [_fio("decidir", x, x["o_que"]) for x in d["a_decidir"]]
    fios += [
        _fio("passagem", x, f"Passar “{x['item']['titulo']}” para {x['para']}")
        for x in d["passagens_para_confirmar"]
    ]
    fios += prontas
    fios += [_fio("cobrar", x, x["titulo"]) for x in d["pedidos_que_fiz"] if x["atrasado"]]
    if any(d["noticias"].values()):
        fios.append(_fio("noticia", {"lista": d["noticias"]}, "Notícias para clientes"))
    if d["fechar"]["itens"]:
        fios.append(_fio("fechar", {"lista": d["fechar"]["itens"]}, "Fechar o dia"))
    if parado := _parado(d):
        fios.append(_fio("escritorio", {"lista": parado}, "O que parou no escritório"))
    return fios


def _parado(d: dict[str, Any]) -> list[dict[str, Any]]:
    """Os grupos do escritório, sem contar o que já está nesta lista com o nome da pessoa."""
    meus = {
        x["id"]
        for k in ("meus_prazos", "minhas_tarefas", "chegou", "para_conferir", "a_decidir")
        for x in d[k]
    }
    meus |= {x["id"] for x in d["pedidos_para_mim"]}
    meus |= {x["id"] for x in d["pedidos_que_fiz"]}
    grupos = [
        {"titulo": g["titulo"], "itens": [i for i in g["itens"] if i["id"] not in meus]}
        for g in d["parado"]
    ]
    return [g for g in grupos if g["itens"]]


def _mudou(d: dict[str, Any], dos_fios: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    fios = [_fio("resposta", x, "Resposta de quem faz o Prumo") for x in d["do_prumo"]]
    for n in d["novidades"]:
        c = n["campos"]
        alvo = next(
            (dos_fios[i] for i in (n["id"], c.get("trabalho"), c.get("sobre")) if i in dos_fios),
            None,
        )
        if alvo and n["motivo"] not in SOZINHAS:
            alvo["novas"].append(n)
        else:
            fios.append(_fio("novidade", n, n["titulo"].removeprefix("Passagem: ")))
    if d["boletim"]:
        fios.append(_fio("boletim", d["boletim"], f"Boletim de {d['boletim']['titulo']}"))
    if d["semana_da_equipe"]:
        x = {"lista": d["semana_da_equipe"]}
        fios.append(_fio("equipe", x, "A equipe nesta semana"))
    return fios
