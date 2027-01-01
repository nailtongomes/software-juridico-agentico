"""Entrada aberta: o que um coletor de fora traz do tribunal (R-334 a R-337).

Publicação vai para “Chegou”, processo novo vira pergunta e movimentação vira histórico do caso.
Mandar de novo não repete. Nada daqui vira prazo sem uma pessoa, e senha de tribunal não entra.
"""

import hashlib
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from prumo import (
    avisos,
    chegou,
    colunas,
    contagem,
    diario,
    diario_leitor,
    origens_djen,
    pessoas,
    radar,
    vigiados,
)
from prumo.acesso import Ator
from prumo.erros import ErroPrumo, Invalido, JaExiste
from prumo.relogio import agora, do_brasil, hoje, local

CAMPOS = {
    "publicacoes": {
        "processo": "número CNJ",
        "disponibilizada_em": "dia em que saiu no diário",
        "teor": "o texto inteiro",
        "codigo": "identificador na origem",
        "link": "endereço do ato",
    },
    "movimentacoes": {
        "processo": "número CNJ",
        "data": "dia, com hora se houver",
        "texto": "como está no tribunal",
        "codigo": "identificador na origem",
    },
    "processos_novos": {
        "numero": "número CNJ",
        "cliente": "nome ou CPF/CNPJ de quem é réu, como no cadastro do Prumo",
        "classe": "classe processual",
        "orgao": "vara ou órgão",
        "partes": "nomes, com o lado",
        "ajuizado_em": "dia",
        "sigiloso": "true, se corre em segredo de justiça",
    },
}
NOMES = {
    "movimentacoes": "andamentos",
    "publicacoes": "publicações já abertas",
}  # na página de quem acompanha
EXIGE = {
    "publicacoes": ("processo", "disponibilizada_em", "teor"),
    "movimentacoes": ("processo", "data", "texto"),
    "processos_novos": ("numero", "cliente"),
}
# como os sistemas costumam chamar a coluna; o que não está aqui é recusado com o nome certo
COLUNAS = {
    "processo": ("numero", "numero do processo", "n do processo", "cnj"),
    "data": ("data hora", "data da movimentacao", "data do andamento", "dia"),
    "texto": ("andamento", "movimentacao", "movimento", "descricao", "evento"),
    "disponibilizada_em": ("data", "disponibilizacao", "data da disponibilizacao"),
    "teor": ("texto", "publicacao", "conteudo", "inteiro teor"),
    "numero": ("processo", "numero do processo", "n do processo", "cnj"),
    "cliente": ("reu",),
    "orgao": ("vara",),
    "ajuizado_em": ("ajuizamento", "distribuicao", "data da distribuicao"),
    "codigo": ("id",),
}
MAX_ITENS = {"publicacoes": 500, "movimentacoes": 5_000, "processos_novos": 500}
MAX_TEOR = 100_000
MAX_TEXTO = 2_000
MAX_CURTO = 1_000
RECENTE = 10  # dias: movimentação que fala em citação ou intimação vira pergunta
_ATO = re.compile(r"\b(citacao|citad[oa]|intimacao|intimad[oa]|cite-se|intime-se|mandado)\b")
_NO_DIARIO = re.compile(r"\b(diario|dje|djen|publicad[oa]|disponibilizad[oa])\b")


# ---------------------------------------------------------------- a porta


def recusar_segredo(dados: Any) -> None:
    """Credencial de tribunal não entra nem por engano, em nenhum lugar do que veio."""
    if isinstance(dados, dict):
        for k, v in dados.items():
            if colunas.e_segredo(str(k)):
                raise Invalido(
                    f"Veio um campo “{str(k)[:40]}”, e nada foi guardado.",
                    "Senha, certificado e sessão de tribunal ficam no computador da pessoa. Tire o "
                    "campo do coletor e mande de novo.",
                    regra="R-336",
                )
            recusar_segredo(v)
    elif isinstance(dados, list):
        for v in dados:
            recusar_segredo(v)


def da_tabela(assunto: str, tabela: dict[str, Any]) -> list[dict[str, Any]]:
    """Planilha ou tabela colada, para a IA que só mexe no navegador (R-360)."""
    destino = {}
    for campo in CAMPOS[assunto]:
        for nome in (campo, *COLUNAS.get(campo, ())):
            destino.setdefault(_nome(nome), campo)
    nomes = [destino.get(_nome(c), c) for c in tabela["colunas"]]
    return [dict(zip(nomes, valores, strict=True)) for _, valores in tabela["linhas"]]


def _nome(coluna: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", pessoas.normalizar(coluna)).split())


def receber(
    con: sqlite3.Connection,
    ator: Ator,
    sistema: str,
    assunto: str,
    linhas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Cada item por si: um torto não leva os outros, e volta dito com a linha e o motivo."""
    sistema = " ".join(sistema.split())[:60]
    if not sistema:
        raise Invalido("Falta o `sistema`.", "Diga de onde veio, sempre igual. Ex.: PJe TJRN.")
    if not linhas:
        raise Invalido("A lista veio vazia.", "Mande em `linhas` um objeto por item.")
    if len(linhas) > MAX_ITENS[assunto]:
        raise Invalido(f"São mais de {MAX_ITENS[assunto]} itens.", "Mande em partes.")
    fazer = {
        "publicacoes": _Publicacoes,
        "movimentacoes": _Movimentacoes,
        "processos_novos": _ProcessosNovos,
    }[assunto]
    conta: Counter[str] = Counter()
    fora: dict[tuple[str, str], list[int]] = {}
    fim = fazer(con, ator, sistema, conta)
    for n, bruto in enumerate(linhas, 1):
        con.execute("SAVEPOINT item")
        try:
            conta[fim.um(_limpar(assunto, bruto))] += 1
        except ErroPrumo as erro:
            con.execute("ROLLBACK TO item")
            fora.setdefault((erro.mensagem, erro.proximo_passo or ""), []).append(n)
        con.execute("RELEASE item")
    fim.no_fim()
    return {
        "assunto": assunto,
        "itens": len(linhas),
        "novos": conta["novo"],
        "repetidos": conta["repetido"],
        "para_conferir": conta["pergunta"],
        "onde": _onde_caiu(assunto, conta),
        "fora": [
            {"quantos": len(ns), "motivo": m, "como": como, "linhas": ns[:20]}
            for (m, como), ns in fora.items()
        ],
    }


def _onde_caiu(assunto: str, conta: Counter[str]) -> str:
    """Onde a pessoa vai achar: só o que aconteceu de verdade (R-441)."""
    if not conta["novo"]:
        ja = "Nada de novo: o que veio já estava no Prumo."
        return ja if conta["repetido"] else "Nada entrou: veja o motivo em `fora`."
    if assunto == "publicacoes":
        return "Está em “Chegou”, à espera de destino."
    if assunto == "processos_novos":
        return "Virou pergunta em “Chegou”: é nosso?"
    partes = []
    if n := conta["avisado"]:
        dito = "de 1 processo está" if n == 1 else f"de {n} processos está"
        partes.append(f"O andamento {dito} em “Mudou”, na lista de quem responde pelo caso.")
    if conta["pergunta"]:
        partes.append("Citação ou intimação virou pergunta em “Chegou”.")
    if not partes:
        partes.append(f"São de mais de {RECENTE} dias: ficaram só no histórico de cada caso.")
    return " ".join(partes)


def _limpar(assunto: str, bruto: dict[str, Any]) -> dict[str, Any]:
    if estranhos := set(bruto) - set(CAMPOS[assunto]):
        raise Invalido(
            f"Não conheço o campo {', '.join(sorted(map(str, estranhos)))[:120]}.",
            f"Campos: {', '.join(CAMPOS[assunto])}.",
        )
    x: dict[str, Any] = {}
    for campo, valor in bruto.items():
        if campo == "sigiloso":
            x[campo] = valor is True or pessoas.normalizar(str(valor)) in ("sim", "true", "1")
            continue
        if campo == "partes" and isinstance(valor, list):
            valor = "; ".join(map(_parte, valor))
        if isinstance(valor, dict | list):
            raise Invalido(f"`{campo}` é um texto.", "Não aninhe objetos.")
        texto = str(valor if valor is not None else "").strip()
        teto = {"teor": MAX_TEOR, "texto": MAX_TEXTO}.get(campo, MAX_CURTO)
        if len(texto) > teto:
            raise Invalido(f"`{campo}` passa de {teto} letras.")
        if texto:
            x[campo] = texto
    if falta := [c for c in EXIGE[assunto] if c not in x]:
        raise Invalido(f"Falta {', '.join(f'`{c}`' for c in falta)}.")
    for campo in ("teor", "texto"):
        if campo in x:
            x[campo] = diario_leitor.limpar(x[campo])
            if not x[campo]:
                raise Invalido(f"`{campo}` veio sem texto.")
    return x


def _parte(p: Any) -> str:
    if not isinstance(p, dict):
        return str(p).strip()
    lado = {"A": " (autor)", "P": " (réu)"}.get(str(p.get("polo") or "").strip().upper()[:1], "")
    return f"{str(p.get('nome') or '').strip()}{lado}"


def _dia(texto: str, campo: str, hora: bool = False) -> str:
    """AAAA-MM-DD ou DD/MM/AAAA, com a hora se houver. Outro formato ninguém adivinha."""
    iso = do_brasil(texto)
    try:
        quando = datetime.fromisoformat(iso)
    except ValueError:
        raise Invalido(f"Não entendi a data em `{campo}`.", "Use AAAA-MM-DD.") from None
    if quando.tzinfo:  # o navegador escreve em UTC: 1h da manhã de lá é ontem aqui
        quando = datetime.fromisoformat(local(quando.isoformat()))
    if quando.date() > hoje():
        raise Invalido(f"A data em `{campo}` ainda não chegou.", "Confira na origem.")
    com_hora = hora and len(iso) > 10
    return quando.strftime("%Y-%m-%dT%H:%M" if com_hora else "%Y-%m-%d")


def _numero(texto: str) -> str:
    n = re.sub(r"\D", "", texto)
    if len(n) != 20:
        raise Invalido("O número do processo não tem os 20 dígitos do CNJ.")
    return n


def _marca(*partes: str) -> str:
    return hashlib.sha256("\n".join(partes).encode()).hexdigest()[:24]


class _Lote:
    """Um assunto: o que fazer com cada item e no fim."""

    def __init__(
        self, con: sqlite3.Connection, ator: Ator, sistema: str, conta: Counter[str]
    ) -> None:
        self.con, self.ator, self.sistema, self.conta = con, ator, sistema, conta
        self.preparar()

    def preparar(self) -> None: ...

    def um(self, x: dict[str, Any]) -> str:
        raise NotImplementedError

    def no_fim(self) -> None: ...


# ---------------------------------------------------------------- publicações


class _Publicacoes(_Lote):
    def um(self, x: dict[str, Any]) -> str:
        numero, dia = _numero(x["processo"]), _dia(x["disponibilizada_em"], "disponibilizada_em")
        if dia < (hoje() - timedelta(days=diario.DIAS_DO_COMECO)).isoformat():
            raise Invalido(
                f"Publicação de mais de {diario.DIAS_DO_COMECO} dias não entra na fila.",
                "O histórico vai em `movimentacoes`.",
            )
        link = x.get("link")
        if link and not link.startswith(("https://", "http://")):
            link = None
        # o código do DJEN é o mesmo que o Prumo guarda quando lê sozinho
        do_diario = pessoas.normalizar(self.sistema).split()[0] == "djen"
        codigo = x.get("codigo") or _marca(numero, dia, x["teor"])
        codigo = codigo if do_diario else f"{pessoas.normalizar(self.sistema)}:{codigo}"
        ja = "SELECT 1 FROM publicacao_externa WHERE codigo = ?"
        oficial = do_diario and bool(x.get("codigo"))
        if self.con.execute(ja, (codigo,)).fetchone():
            if oficial:
                origens_djen.registrar(self.con, codigo, ["Coletor externo"], None)
            return "repetido"
        nota, r = None, "novo"
        try:
            feita = chegou.registrar_publicacao_em(
                self.con,
                self.ator,
                {
                    "disponibilizada_em": dia,
                    "teor": x["teor"],
                    "fonte": self.sistema,
                    "link": link,
                    "achada_por": f"trazida por {self.ator.agente or self.ator.nome}",
                },
                numero,
                codigo_djen=codigo if oficial else "",
            )
            nota, r = feita["id"], "repetido" if feita.get("juntou") else "novo"
        except JaExiste as ja_estava:
            nota, r = ja_estava.nota_id, "repetido"
        self.con.execute(
            "INSERT INTO publicacao_externa (codigo, nota_id, achada_por, lida_em, dia, porque) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                codigo,
                nota,
                f"entrada: {self.sistema}",
                agora(),
                dia,
                "repetida" if r != "novo" else None,
            ),
        )
        if oficial:
            origens_djen.registrar(self.con, codigo, ["Coletor externo"], None)
        return r


# ---------------------------------------------------------------- movimentações


class _Movimentacoes(_Lote):
    """Histórico do tribunal, ao lado do caso. O prazo conta de publicação ou intimação, e não
    daqui (R-335)."""

    def preparar(self) -> None:
        self.processos = {
            colunas.digitos(x["numero"]): x
            for x in self.con.execute(
                "SELECT id, caso_id, json_extract(campos_json, '$.numero') AS numero FROM nota "
                "WHERE tipo = 'processo' AND arquivada = 0 AND visibilidade = 'escritorio'"
            )
        }
        self.atos: dict[str, list[tuple[str, str]]] = {}
        self.recentes: set[str] = set()

    def um(self, x: dict[str, Any]) -> str:
        processo = self.processos.get(_numero(x["processo"]))
        if not processo:
            raise Invalido(
                "Este processo não está no Prumo.",
                "Mande antes em `processos`, para um sócio conferir, ou deixe de fora.",
            )
        data = _dia(x["data"], "data", hora=True)
        texto = " ".join(x["texto"].split())
        # a mesma movimentação pode vir com código hoje e sem código amanhã: o texto decide
        nova = self.con.execute(
            "INSERT OR IGNORE INTO andamento (processo_id, chave, data, texto, fonte, trazido_em) "
            "SELECT ?, ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM andamento WHERE "
            "processo_id = ? AND substr(data, 1, 10) = ? AND texto = ? AND chave NOT LIKE ?)",
            (
                processo["id"],
                f"{pessoas.normalizar(self.sistema)}:{x['codigo']}"
                if x.get("codigo")
                else _marca(data[:10], texto),
                data,
                texto,
                self.sistema,
                agora(),
                processo["id"],
                data[:10],
                texto,
                # dois códigos diferentes na mesma origem são dois atos, ainda que iguais
                f"{pessoas.normalizar(self.sistema)}:%" if x.get("codigo") else "",
            ),
        ).rowcount
        if not nova:
            return "repetido"
        dito = pessoas.normalizar(texto)
        recente = data[:10] >= (hoje() - timedelta(days=RECENTE)).isoformat()
        if recente:
            self.recentes.add(processo["id"])
        if recente and _ATO.search(dito) and not _NO_DIARIO.search(dito):
            self.atos.setdefault(processo["id"], []).append((data, texto))
        return "novo"

    def no_fim(self) -> None:
        """Andamento recente vai à lista de quem responde pelo caso (R-441). Citação ou intimação
        que não veio pelo diário: alguém precisa olhar no tribunal."""
        for processo_id in sorted(self.recentes - set(self.atos)):
            if self._avisar(processo_id):
                self.conta["avisado"] += 1
        for processo_id, atos in self.atos.items():
            processo = next(x for x in self.processos.values() if x["id"] == processo_id)
            linhas = "\n".join(f"{contagem.dizer(d[:10])}: {t}" for d, t in sorted(atos)[-10:])
            resumo = (
                f"O tribunal registrou citação ou intimação no processo {processo['numero']}:\n"
                f"{linhas}\n\nVeja no sistema do tribunal de quando conta o prazo."
            )
            chegou.registrar_do_caso(self.con, self.ator, resumo, self.sistema, processo)
            self.conta["pergunta"] += 1

    def _avisar(self, processo_id: str) -> bool:
        """O responsável; se não há, ou não vê, quem controla; por fim, os sócios."""
        c = self.con.execute(
            "SELECT json_extract(c.campos_json, '$.responsavel') AS r, "
            "json_extract(c.campos_json, '$.controlador') AS k FROM nota n "
            "JOIN nota c ON c.id = n.caso_id WHERE n.id = ?",
            (processo_id,),
        ).fetchone()
        socios = [p["id"] for p in pessoas.listar(self.con) if p["papel"] == "socio"]
        for grupo in ([c["r"]] if c else [], [c["k"]] if c else [], socios):
            foi = [
                avisos.avisar(self.con, self.ator, p, "andamento", processo_id)
                for p in grupo
                if p and avisos.como_ator(self.con, p)
            ]
            if any(foi):
                return True
        return False


# ---------------------------------------------------------------- processos novos


class _ProcessosNovos(_Lote):
    """A mesma pergunta do radar, para quem consulta por CNPJ onde o Prumo não consulta."""

    def preparar(self) -> None:
        self.por_documento: dict[str, set[str]] = {}
        self.por_nome: dict[str, set[str]] = {}
        for x in self.con.execute(
            "SELECT id, campos_json FROM nota WHERE tipo = 'cliente' AND arquivada = 0 "
            "AND visibilidade = 'escritorio'"
        ):
            c = json.loads(x["campos_json"])
            if doc := re.sub(r"\W", "", c.get("cpf_cnpj") or "").upper():
                self.por_documento.setdefault(doc, set()).add(x["id"])
            for nome in (c["nome"], *(c.get("radar") or [])):
                self.por_nome.setdefault(vigiados.nome_de_busca(nome), set()).add(x["id"])

    def um(self, x: dict[str, Any]) -> str:
        numero = _numero(x["numero"])
        documento = self.por_documento.get(re.sub(r"\W", "", x["cliente"]).upper())
        achados = documento or self.por_nome.get(vigiados.nome_de_busca(x["cliente"])) or set()
        if len(achados) != 1:
            raise Invalido(
                "Há mais de um cliente assim."
                if achados
                else "Não achei este cliente no Prumo, nem pelo nome, nem pelo CPF ou CNPJ.",
                "Mande o CPF ou CNPJ em `cliente`." if achados else "Confira com a pessoa.",
            )
        achado = {k: v for k, v in x.items() if k not in ("cliente", "numero")}
        if "ajuizado_em" in achado:
            achado["ajuizado_em"] = _dia(achado["ajuizado_em"], "ajuizado_em")
        (cliente_id,) = achados
        r = radar.descobrir(
            self.con,
            self.ator,
            cliente_id,
            [{**achado, "numero": numero}],
            self.sistema,
            pelo_nome=not documento,
        )
        return "repetido" if r["repetidos"] else "novo"
