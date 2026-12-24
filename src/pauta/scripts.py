"""Scripts do escritório: guardar, ajustar, aprovar e entregar a quem vai rodar (R-151 a R-153).

O servidor guarda e nunca executa: o script roda no computador da pessoa, pela IA dela. Há os
recomendados, que vêm com o Pauta, e os da casa, escritos ou ajustados com a IA. Uma versão nova
vale só para quem a fez, até rodar sem falha e um sócio aprovar para todos.
"""

import ast
import difflib
import hashlib
import json
import re
import sqlite3
import tomllib
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from pauta import caderno, catalogo, colunas, db, limites, pessoas
from pauta.acesso import Ator, clausula_visivel
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from pauta.relogio import agora, hoje

PASTA = Path(__file__).parent / "recomendados"
MAX_CODIGO = 200_000
MAX_SCRIPTS = 100
MAX_VERSOES = 20  # por script; as aprovadas não contam
SEM_USO_DIAS = 90
_NOME = re.compile(r"[a-z][a-z0-9_]{1,39}")
# conversa entre pessoas não é dado para script
FORA_DOS_DADOS = ("comentario", "nota", "passagem", "pedido")


def liberado(con: sqlite3.Connection, ator: Ator) -> bool:
    """Script é para quem tem prática com tecnologia: um sócio libera, pessoa a pessoa."""
    if ator.papel == "agente" or ator.escopo != "total":
        return False
    x = con.execute("SELECT usa_scripts FROM pessoa WHERE id = ?", (ator.pessoa_id,)).fetchone()
    return bool(x and x["usa_scripts"])


def exigir_liberado(banco: Path, ator: Ator) -> None:
    with db.leitura(banco) as con:
        if not liberado(con, ator):
            raise SemPermissao(
                "Scripts são para quem tem prática com tecnologia, e não estão liberados aqui.",
                "Um sócio libera na tela Equipe.",
                regra="R-158",
            )


def liberar(banco: Path, ator: Ator, pessoa: str, sim: bool) -> dict[str, Any]:
    if ator.papel != "socio" or ator.escopo != "total":
        raise SemPermissao("Quem libera scripts é um sócio.", regra="R-158")
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT id, nome, papel FROM pessoa WHERE id = ? AND ativo = 1", (pessoa,)
        ).fetchone()
        if not x or x["papel"] == "agente":
            raise NaoEncontrado("Não encontrei esta pessoa na equipe.")
        con.execute("UPDATE pessoa SET usa_scripts = ? WHERE id = ?", (int(sim), x["id"]))
        acao = "liberou scripts" if sim else "tirou scripts"
        caderno.evento(con, ator, acao, None, depois={"pessoa": x["id"]})
        ha_socio = con.execute(
            "SELECT 1 FROM pessoa WHERE papel = 'socio' AND ativo = 1 AND usa_scripts = 1"
        ).fetchone()
    if not sim:
        return {"mensagem": f"{x['nome']} não usa mais scripts."}
    falta = "" if ha_socio else " Falta liberar um sócio: é quem aprova um script para todos."
    return {
        "mensagem": f"Scripts liberados para {x['nome']}. Vale na próxima conversa com a IA.{falta}"
    }


def recusar_na_demonstracao(demo: bool) -> None:
    if demo:
        raise SemPermissao("Isto não funciona na demonstração aberta.", regra="R-150")


# ---------------------------------------------------------------- os recomendados


@lru_cache
def recomendados() -> dict[str, dict[str, Any]]:
    r = {}
    for x in json.loads((PASTA / "catalogo.json").read_text(encoding="utf-8")):
        codigo = (PASTA / f"{x['nome']}.py").read_text(encoding="utf-8")
        r[x["nome"]] = {**x, "codigo": codigo, "hash": _hash(codigo)}
    return r


def _hash(codigo: str) -> str:
    return hashlib.sha256(codigo.encode()).hexdigest()[:16]


# ---------------------------------------------------------------- o que o código faz, sem rodar

_SEGREDO = re.compile(
    r"(?i)(?:senha|password|passwd|token|secret|segredo|api_?key|chave)\w*[\"']?\s*[:=]\s*"
    r"[\"'](?!https?:)[^\"'\s{}<>]{8,}[\"']"
)
_NOSSO = re.compile(r"pauta_[\w-]{16,}|/(?:v|scripts|arrumar|diario|trabalho|equipe)/[\w-]{32}")
_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_PEP723 = re.compile(r"(?m)^# /// script\s*$\n((?:^#(?:| .*)$\n)+?)^# ///\s*$")
_APAGA = {"remove", "unlink", "rmtree", "rmdir", "removedirs"}
_GRAVA = {"write_text", "write_bytes", "mkdir", "makedirs"}
_PROGRAMAS = {"subprocess", "ctypes", "pty", "multiprocessing"}
_NA_HORA = {"eval", "exec", "compile", "__import__"}


def examinar(codigo: str) -> dict[str, Any]:
    """Lê o script sem rodar e diz o que ele faz. Recusa segredo e dado de cliente no código.

    Ajuda a pessoa a decidir, mas não é garantia: código feito para enganar passa.
    """
    codigo = codigo or ""
    if not codigo.strip():
        raise Invalido("Falta o código do script.")
    if len(codigo.encode()) > MAX_CODIGO:
        raise Invalido("O script é grande demais.", f"O limite é {MAX_CODIGO // 1000} mil letras.")
    try:
        arvore = ast.parse(codigo)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as erro:
        linha = getattr(erro, "lineno", None)
        onde = f" na linha {linha}" if linha else ""
        raise Invalido(f"O Python não entende este script{onde}.", "Corrija e envie.") from None
    if _SEGREDO.search(codigo) or _NOSSO.search(codigo):
        raise Invalido(
            "Há uma senha, chave ou link pessoal dentro do script.",
            "Leia do ambiente (os.environ) ou receba como argumento: o código fica guardado.",
            regra="R-153",
        )
    if _dado_de_cliente(codigo):
        raise Invalido(
            "Há CPF, CNPJ ou número de processo de verdade dentro do script.",
            "Receba como argumento ou leia dos dados que o Pauta entrega.",
            regra="R-153",
        )
    modulos, nomes, textos = set(), set(), []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            modulos |= {a.name.split(".")[0] for a in no.names}
        elif isinstance(no, ast.ImportFrom):
            modulos.add((no.module or "").split(".")[0])
            nomes |= {a.name for a in no.names}
        elif isinstance(no, ast.Attribute):
            nomes.add(no.attr)
        elif isinstance(no, ast.Name):
            nomes.add(no.id)
        elif isinstance(no, ast.Constant) and isinstance(no.value, str):
            textos.append(no.value)
    sites = sorted({s for t in textos for s in re.findall(r"https?://([\w.-]+\w)", t)})
    chaves = sorted(
        {t for t in textos if re.fullmatch(r"[A-Z][A-Z0-9_]*(?:TOKEN|KEY|SENHA|URL|SECRET)", t)}
    )
    faz = [f"Conversa com: {', '.join(sites)}" if sites else "Não cita nenhum site"]
    if nomes & _GRAVA or re.search(r"open\([^)]*[\"'][wax]b?\+?[\"']", codigo):
        faz.append("Grava arquivos no computador")
    if bibliotecas := _bibliotecas(codigo):
        faz.append(f"Instala: {', '.join(bibliotecas)}")
    if chaves:
        faz.append(f"Lê do computador: {', '.join(chaves)}")
    cuidado = []
    if nomes & _APAGA:
        cuidado.append("Apaga arquivos")
    if modulos & _PROGRAMAS or nomes & {"system", "popen", "startfile"}:
        cuidado.append("Abre outros programas do computador")
    if nomes & _NA_HORA - {"compile"} or re.search(r"(?<![.\w])compile\(", codigo):
        cuidado.append("Monta código na hora: peça a alguém de TI para olhar")
    return {"faz": faz, "cuidado": cuidado}


def _dado_de_cliente(codigo: str) -> bool:
    if any(colunas.cpf_cnpj(x) for x in _CPF.findall(codigo)):
        return True
    numeros = {colunas.digitos(x) for x in colunas.CNJ.findall(codigo)}
    # número inventado quase nunca tem o dígito certo; os exemplos dos recomendados, sim
    return any(colunas.cnj_confere(d) for d in numeros - _de_exemplo())


@lru_cache
def _de_exemplo() -> set[str]:
    return {
        colunas.digitos(n)
        for x in recomendados().values()
        for n in colunas.CNJ.findall(x["codigo"])
    }


def _bibliotecas(codigo: str) -> list[str]:
    achado = _PEP723.search(codigo)
    if not achado:
        return []
    texto = "\n".join(x[2:] if x.startswith("# ") else "" for x in achado[1].splitlines())
    try:
        return [str(x) for x in tomllib.loads(texto).get("dependencies", [])]
    except (tomllib.TOMLDecodeError, AttributeError):
        return []


# ---------------------------------------------------------------- qual versão vale para quem


def _versao(con: sqlite3.Connection, nome: str, versao: int) -> dict[str, Any] | None:
    x = con.execute(
        "SELECT v.*, p.nome AS quem FROM script_versao v JOIN pessoa p ON p.id = v.criada_por "
        "WHERE v.nome = ? AND v.versao = ?",
        (nome, versao),
    ).fetchone()
    return dict(x) if x else None


def _vale(con: sqlite3.Connection, ator: Ator, nome: str) -> dict[str, Any]:
    """A de teste da própria pessoa; senão a aprovada; senão a recomendada."""
    s = con.execute("SELECT * FROM script WHERE nome = ?", (nome,)).fetchone()
    rec = recomendados().get(nome)
    if s and not s["aposentado"]:
        aprovada = s["aprovada"] or 0
        teste = con.execute(
            "SELECT max(versao) AS v FROM script_versao WHERE nome = ? AND criada_por = ? "
            "AND situacao = 'teste' AND versao > ?",
            (nome, ator.pessoa_id, aprovada),
        ).fetchone()["v"]
        if teste or aprovada:
            v = _versao(con, nome, teste or aprovada)
            mudou = bool(rec and v["base"] and v["base"] != rec["hash"])
            return {**v, "para_que": s["para_que"], "recomendado_mudou": mudou}
    if not rec:
        raise NaoEncontrado(f"Não há script “{nome}” para você.", "Veja a lista em `scripts`.")
    return {
        "nome": nome,
        "versao": 0,
        "codigo": rec["codigo"],
        "situacao": "recomendada",
        "para_que": rec["para_que"],
        "quem": "Pauta",
        "recomendado_mudou": False,
    }


def obter(banco: Path, ator: Ator, nome: str) -> dict[str, Any]:
    exigir_liberado(banco, ator)
    with db.leitura(banco) as con:
        return _vale(con, ator, (nome or "").strip().removesuffix(".py").lower())


def para_rodar(banco: Path, ator: Ator, nome: str) -> dict[str, Any]:
    d = obter(banco, ator, nome)
    rec = recomendados().get(d["nome"], {})
    return {**d, "rodar": rec.get("rodar", ""), "dados": tuple(rec.get("dados", ()))}


def _uso(con: sqlite3.Connection, nome: str, versao: int) -> dict[str, Any]:
    x = con.execute(
        "SELECT u.quando, u.falha, u.resultado, p.nome AS quem FROM script_uso u "
        "JOIN pessoa p ON p.id = u.pessoa_id WHERE u.nome = ? AND u.versao = ? "
        "ORDER BY u.id DESC LIMIT 1",
        (nome, versao),
    ).fetchone()
    boas = con.execute(
        "SELECT count(*) AS n FROM script_uso WHERE nome = ? AND versao = ? AND falha IS NULL",
        (nome, versao),
    ).fetchone()["n"]
    return {"vezes": boas, "ultimo": dict(x) if x else None}


def listar(banco: Path, ator: Ator) -> dict[str, Any]:
    exigir_liberado(banco, ator)
    limite = (hoje() - timedelta(days=SEM_USO_DIAS)).isoformat()
    itens, esperam = [], []
    with db.leitura(banco) as con:
        da_casa = {x["nome"]: dict(x) for x in con.execute("SELECT * FROM script ORDER BY nome")}
        for nome in sorted({*recomendados(), *da_casa}):
            try:
                v = _vale(con, ator, nome)
            except NaoEncontrado:
                continue
            uso = _uso(con, nome, v["versao"])
            ultimo = uso["ultimo"]
            usado = ultimo["quando"] if ultimo else v.get("criada_em", "")
            itens.append(
                {
                    **{k: v[k] for k in ("nome", "versao", "para_que", "situacao", "quem")},
                    "recomendado_mudou": v["recomendado_mudou"],
                    "cuidado": recomendados().get(nome, {}).get("cuidado", ""),
                    "sem_uso": v["situacao"] == "aprovada" and usado < limite,
                    **uso,
                }
            )
        if ator.papel == "socio":
            esperam = [_para_aprovar(con, x["nome"], x["versao"]) for x in _em_teste(con)]
            for x in itens:
                x["voltar"] = _anteriores(con, x["nome"], da_casa.get(x["nome"]))
    return {"itens": itens, "esperam": esperam}


def _anteriores(
    con: sqlite3.Connection, nome: str, s: dict[str, Any] | None
) -> list[dict[str, Any]]:
    if not s or s["aprovada"] is None:
        return []
    r = [
        {"versao": x["versao"], "mudou": x["mudou"]}
        for x in con.execute(
            "SELECT versao, mudou FROM script_versao WHERE nome = ? AND aprovada_por IS NOT NULL "
            "AND versao != ? ORDER BY versao DESC LIMIT 3",
            (nome, s["aprovada"]),
        )
    ]
    if nome in recomendados():
        r.append({"versao": 0, "mudou": "a recomendada"})
    return r


def _em_teste(con: sqlite3.Connection) -> list[sqlite3.Row]:
    """A versão de teste mais nova de cada pessoa, se passa da aprovada."""
    return con.execute(
        "SELECT v.nome, max(v.versao) AS versao FROM script_versao v JOIN script s "
        "ON s.nome = v.nome WHERE v.situacao = 'teste' AND s.aposentado = 0 "
        "AND v.versao > coalesce(s.aprovada, 0) GROUP BY v.nome, v.criada_por ORDER BY v.nome"
    ).fetchall()


def _para_aprovar(con: sqlite3.Connection, nome: str, versao: int) -> dict[str, Any]:
    v = _versao(con, nome, versao)
    s = con.execute("SELECT * FROM script WHERE nome = ?", (nome,)).fetchone()
    antes = _versao(con, nome, s["aprovada"]) if s["aprovada"] else recomendados().get(nome)
    diferenca = ""
    if antes:
        linhas = difflib.unified_diff(
            antes["codigo"].splitlines(), v["codigo"].splitlines(), "hoje", "nova", lineterm=""
        )
        diferenca = "\n".join(linhas)
    return {
        "nome": nome,
        "versao": versao,
        "para_que": s["para_que"],
        "mudou": v["mudou"],
        "quem": v["quem"],
        "criada_em": v["criada_em"][:10],
        "codigo": v["codigo"],
        "diferenca": diferenca,
        **examinar(v["codigo"]),
        **_uso(con, nome, versao),
    }


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Só o que a pessoa pode resolver: já rodou bem e espera a aprovação dela."""
    if ator.papel != "socio" or not liberado(con, ator):
        return []
    prontos = [x["nome"] for x in _em_teste(con) if _uso(con, x["nome"], x["versao"])["vezes"]]
    if not prontos:
        return []
    qual = (
        f"O script {prontos[0]} espera" if len(prontos) == 1 else f"{len(prontos)} scripts esperam"
    )
    return [f"{qual} a sua aprovação para valer para todos: peça à IA o link dos scripts."]


# ---------------------------------------------------------------- guardar, aprovar, aposentar


def salvar(
    banco: Path,
    ator: Ator,
    nome: str,
    codigo: str = "",
    para_que: str = "",
    mudou: str = "",
    trocas: list[list[str]] | None = None,
) -> dict[str, Any]:
    """Guarda uma versão nova. `trocas` ajusta trechos da atual, sem reenviar o script inteiro."""
    exigir_liberado(banco, ator)
    nome = (nome or "").strip().removesuffix(".py").lower()
    if not _NOME.fullmatch(nome):
        raise Invalido(
            "O nome do script tem letras minúsculas, números e “_”.", "Ex.: processos_parados."
        )
    para_que, mudou = (" ".join((x or "").split())[:200] for x in (para_que, mudou))
    with db.transacao(banco) as con:
        limites.exigir_espaco(con)
        s = con.execute("SELECT * FROM script WHERE nome = ?", (nome,)).fetchone()
        rec = recomendados().get(nome)
        if trocas:
            if codigo:
                raise Invalido("Mande o código inteiro ou as trocas, não os dois.")
            codigo = _trocar(_vale(con, ator, nome)["codigo"], trocas)
        lido = examinar(codigo)
        para_que = para_que or (s["para_que"] if s else rec["para_que"] if rec else "")
        if not para_que:
            raise Invalido("Diga em uma frase para que serve o script.", regra="R-152")
        if s is None:
            n = con.execute("SELECT count(*) AS n FROM script").fetchone()["n"]
            if n >= MAX_SCRIPTS:
                raise Invalido(f"Já há {MAX_SCRIPTS} scripts.", "Aposente os que não usa.")
        if not (s and s["aposentado"]) and _igual_ao_atual(con, ator, nome, codigo):
            raise Conflito("Este código é igual ao que já vale para você.")
        con.execute(
            "INSERT INTO script (nome, para_que) VALUES (?, ?) ON CONFLICT (nome) DO UPDATE SET "
            "aposentado = 0, para_que = CASE WHEN aprovada IS NULL OR aposentado THEN "
            "excluded.para_que ELSE para_que END",
            (nome, para_que),
        )
        versao = con.execute(
            "SELECT coalesce(max(versao), 0) + 1 AS v FROM script_versao WHERE nome = ?", (nome,)
        ).fetchone()["v"]
        con.execute(
            "INSERT INTO script_versao (nome, versao, codigo, mudou, base, criada_por, criada_em) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                nome,
                versao,
                codigo,
                mudou or "primeira versão",
                rec["hash"] if rec else None,
                ator.pessoa_id,
                agora(),
            ),
        )
        con.execute(  # 5S: rascunho velho não se acumula
            "DELETE FROM script_versao WHERE nome = ? AND aprovada_por IS NULL AND versao <= ?",
            (nome, versao - MAX_VERSOES),
        )
        caderno.evento(con, ator, "guardou script", None, depois={"nome": nome, "versao": versao})
    return {
        "nome": nome,
        "versao": versao,
        **lido,
        "mensagem": f"Guardado: {nome}, versão {versao}. Por enquanto vale só para você.",
    }


def _igual_ao_atual(con: sqlite3.Connection, ator: Ator, nome: str, codigo: str) -> bool:
    try:
        return _vale(con, ator, nome)["codigo"] == codigo
    except NaoEncontrado:
        return False


def _trocar(codigo: str, trocas: Any) -> str:
    if not isinstance(trocas, list) or not all(
        isinstance(t, list | tuple) and len(t) == 2 and all(isinstance(x, str) for x in t)
        for t in trocas
    ):
        raise Invalido("Cada troca tem dois textos: o trecho atual e o novo.")
    for de, para in trocas:
        vezes = codigo.count(de) if de else 0
        if vezes != 1:
            raise Conflito(
                f"O trecho “{de[:60]}” aparece {vezes} vezes no script.",
                "Leia o script e copie um trecho que apareça uma vez só.",
            )
        codigo = codigo.replace(de, para)
    return codigo


def _exigir_socio(ator: Ator) -> None:
    if ator.papel != "socio" or ator.escopo != "total":
        raise SemPermissao(
            "Quem aprova um script para todos é um sócio.", "Peça a um sócio.", regra="R-152"
        )


def aprovar(banco: Path, ator: Ator, nome: str, versao: int) -> dict[str, Any]:
    """Passa a valer para todos. Serve também para voltar a uma versão anterior (0: recomendada)."""
    exigir_liberado(banco, ator)
    _exigir_socio(ator)
    with db.transacao(banco) as con:
        s = con.execute("SELECT * FROM script WHERE nome = ?", (nome,)).fetchone()
        v = _versao(con, nome, versao) if versao else recomendados().get(nome)
        if not s or not v:
            raise NaoEncontrado("Não encontrei esta versão.")
        if versao and not v["aprovada_por"] and not _uso(con, nome, versao)["vezes"]:
            raise Conflito(
                "Esta versão ainda não rodou nenhuma vez sem falha.",
                f"Peça a {v['quem']} para rodar uma vez pela IA.",
                regra="R-152, R-71",
            )
        con.execute(
            "UPDATE script_versao SET situacao = 'retirada' WHERE nome = ? AND situacao = "
            "'aprovada' AND versao != ?",
            (nome, versao),
        )
        con.execute(
            "UPDATE script_versao SET situacao = 'aprovada', aprovada_por = "
            "coalesce(aprovada_por, ?) WHERE nome = ? AND versao = ?",
            (ator.pessoa_id, nome, versao),
        )
        con.execute(
            "UPDATE script SET aprovada = ?, aposentado = 0 WHERE nome = ?", (versao or None, nome)
        )
        caderno.evento(con, ator, "aprovou script", None, depois={"nome": nome, "versao": versao})
    qual = f"a versão {versao}" if versao else "a versão recomendada"
    return {"mensagem": f"Pronto: {nome} usa {qual}, para todos."}


def aposentar(banco: Path, ator: Ator, nome: str) -> dict[str, Any]:
    exigir_liberado(banco, ator)
    _exigir_socio(ator)
    with db.transacao(banco) as con:
        if not con.execute("SELECT 1 FROM script WHERE nome = ?", (nome,)).fetchone():
            raise NaoEncontrado("Só dá para aposentar um script da casa.")
        con.execute("UPDATE script SET aposentado = 1, aprovada = NULL WHERE nome = ?", (nome,))
        con.execute("UPDATE script_versao SET situacao = 'retirada' WHERE nome = ?", (nome,))
        caderno.evento(con, ator, "aposentou script", None, depois={"nome": nome})
    fica = " Volta a valer o recomendado." if nome in recomendados() else ""
    return {"mensagem": f"{nome} foi aposentado.{fica}"}


def registrar_uso(
    banco: Path, ator: Ator, nome: str, versao: int, resultado: str, falha: str | None
) -> None:
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO script_uso (nome, versao, pessoa_id, quando, resultado, falha) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (nome, versao, ator.pessoa_id, agora(), resultado[:500], falha and falha[:500]),
        )


# ---------------------------------------------------------------- dados para o script trabalhar


def dados(banco: Path, ator: Ator, tipo: str) -> list[dict[str, Any]]:
    """Os campos do que a pessoa vê. Sigiloso, particular e texto livre não saem (R-157)."""
    exigir_liberado(banco, ator)
    if tipo == "equipe":
        with db.leitura(banco) as con:
            return [{k: p[k] for k in ("id", "nome", "papel")} for p in pessoas.listar(con)]
    t = catalogo.tipo(tipo)
    if t.nome in FORA_DOS_DADOS:
        raise SemPermissao(
            "Conversa entre pessoas do escritório não vai para script.", regra="R-157"
        )
    clausula, p = clausula_visivel(ator)
    with db.transacao(banco) as con:
        r = [
            {
                "id": x["id"],
                "titulo": x["titulo"],
                "caso": x["caso_id"],
                "criada_em": x["criada_em"],
                "campos": json.loads(x["campos_json"]),
            }
            for x in con.execute(
                "SELECT n.id, n.titulo, n.caso_id, n.criada_em, n.campos_json FROM nota n "
                "LEFT JOIN nota k ON k.id = n.caso_id WHERE n.tipo = :tipo "
                f"AND n.visibilidade = 'escritorio' AND coalesce(k.sigiloso, 0) = 0 AND {clausula} "
                "ORDER BY n.criada_em, n.rowid",
                {**p, "tipo": t.nome},
            )
        ]
        caderno.evento(
            con, ator, "baixou dados para script", None, depois={"tipo": t.nome, "quantos": len(r)}
        )
    return r
