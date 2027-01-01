"""Importação de outro sistema: trazer, conferir, gravar, comparar e desfazer (R-114 a R-119).

A planilha fica numa área de espera. O ensaio (`conferir`) roda a gravação de verdade numa cópia
do banco em memória e mostra o que entraria: é o mesmo código, então o que se aprova é o que se
grava. Trazer o arquivo de novo atualiza em vez de duplicar, e serve de comparação enquanto os
dois sistemas convivem.
"""

import io
import json
import re
import sqlite3
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    achados,
    caderno,
    catalogo,
    chegou,
    colunas,
    contagem,
    cuidados,
    db,
    distribuicao,
    fluxos,
    limites,
    listas,
    medidas,
    pendencias,
    pessoas,
    planilha,
)
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.colunas import (
    DESTINOS,
    EXIGE,
    GUARDAR,
    IGNORAR,
    PRINCIPAL,
    SUGESTOES,
    Fora,
    digitos,
)
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.ids import novo_id
from prumo.pessoas import normalizar
from prumo.plural import conta
from prumo.relogio import agora, hoje

MAX_EXEMPLOS = 8
MAX_DIFERENCAS = 40
# a importação nunca troca o responsável nem muda a nota de lugar: isso é decisão, não dado
SO_COMPARA = (
    "responsavel",
    "controlador",
    "participantes",
    "quem",
    "dono",
    "caso",
    "processo",
    "cliente",
)
ENCERRADO = ("cumprido", "dispensado", "perdido", "feito")
TRANSCRITO = "transcrito-pela-ia.csv"
LISTA = "lista-colada.txt"
LADOS = {"ativo": "Autor", "passivo": "Réu", "terceiro": "Terceiro"}
RECUSOU = "recusou a sugestão"
MAX_LISTA = 2_000  # processos de uma vez
MAX_PERGUNTAS = 40
NUMEROS_A_PERGUNTAR = 10  # mais que isso é a coluna que veio ruim, e não o número
SEM_CLIENTE = "Falta dizer de quem é o processo"
MAX_CONTEUDO = 40_000  # letras de um texto de conhecimento
MAX_TRANSCRITO = 60_000  # letras: além disso, a IA erra mais do que ajuda
SEM_NUMERO = "Linha sem o número do processo"
COMO_SEM_NUMERO = (
    "Complete na planilha e envie de novo: o que já entrou não duplica. Caso só de consultoria, "
    "sem processo, cadastre à parte."
)
VELHO = timedelta(days=30)  # "próximo prazo" mais antigo que isto é planilha desatualizada
SEM_DESCRICAO = "Prazo sem descrição no sistema antigo"


PREPARAM = ("socio", "secretaria", "controladoria")
# do que o sócio gravou, quem preparou vê os totais: aqui poderia haver nome de caso sigiloso
COM_NOMES = (
    "diferencas",
    "ausentes_exemplos",
    "amostra",
    "prazos_a_mao",
    "alertas",
    "sem_cliente",
    "motivos",
)


def exigir_socio(ator: Ator) -> None:
    if ator.papel != "socio":
        raise SemPermissao(
            "Só um sócio dá o ok final na importação.",
            "Ela mexe na carteira inteira, sigilosos inclusive. Peça a um sócio.",
            regra="R-114",
        )
    exigir_decisao(ator)


def exigir_quem_prepara(ator: Ator) -> None:
    """Quem cuida do cadastro traz e confere; gravar e desfazer continuam com o sócio (R-514)."""
    if ator.papel not in PREPARAM:
        raise SemPermissao(
            "Quem traz dados é um sócio, a secretaria ou a controladoria.",
            "Peça a um deles.",
            regra="R-514",
        )
    exigir_decisao(ator)


def _igual(campo: str, a: Any, b: Any) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        if campo in ("numero", "cpf_cnpj", "telefone") and digitos(a) and digitos(b):
            return digitos(a) == digitos(b)
        return normalizar(a) == normalizar(b)
    return a == b


# ---------------------------------------------------------------- a gravação (e o ensaio)

# "15/01/2027 10h30 - audiência": a hora vai para o campo dela
_HORA_NA_FRENTE = re.compile(
    r"^(?:às )?\d{1,2}\s*(?::\d\d(?::\d\d)?|h\s*(?:\d\d)?)(?:min)?\W*", re.I
)


class _Carga:
    """Passa as linhas para o caderno, uma a uma. Cada linha entra inteira ou não entra."""

    def __init__(self, con: sqlite3.Connection, ator: Ator, imp: sqlite3.Row) -> None:
        self.con, self.ator, self.imp = con, ator, imp
        self.colunas: list[str] = json.loads(imp["colunas"])
        self.mapa: dict[str, str] = json.loads(imp["mapa"])
        self.ajustes: dict[str, Any] = json.loads(imp["ajustes"])
        self.origem = f"importação {imp['id']} ({imp['rotulo']})"
        self.situacao: dict[str, tuple[str, str]] = {}  # nota → (tipo, novos|mudam|iguais)
        self.fora: dict[str, dict[str, Any]] = {}
        self.pessoas_novas: Counter[str] = Counter()
        self.perguntas = 0  # número de processo com dígito errado
        self.alertas: Counter[str] = Counter()
        self.sem_expediente: Counter[str] = Counter()
        self.vencidos: list[str] = []  # entraram abertos, com a data fatal já passada
        self.diferencas: list[dict[str, str]] = []
        self.amostra: list[str] = []
        self.entraram: list[int] = []
        self.repetidas: list[int] = []
        self.perguntados: set[tuple[str, str]] = set()
        self.prazos_a_mao: list[dict[str, Any]] = []  # o processo entrou; o prazo dele, não
        self.sem_cliente: dict[str, str] = {}  # número do processo → as partes, se o diário disse
        self.partes: dict[str, str] = {}
        self.casos_novos: dict[str, set[str]] = {}
        self.vistos_fechados: set[str] = set()
        self._quem: dict[str, str | None] = {}
        self._feriados: dict[str, list[Any]] = {}
        self._indexar()

    def _indexar(self) -> None:
        clausula, p = clausula_visivel(self.ator)
        self.notas: dict[str, dict[str, Any]] = {}
        self.por_cpf: dict[str, str] = {}
        self.por_nome: dict[str, list[str]] = {}
        self.por_numero: dict[str, str] = {}
        self.por_chave: dict[tuple, str] = {}
        self.titulos: set[str] = set()
        for x in self.con.execute(
            f"SELECT n.id, n.tipo, n.titulo, n.caso_id, n.campos_json FROM nota n WHERE {clausula} "
            "AND n.tipo IN ('cliente', 'caso', 'processo', 'prazo', 'tarefa', 'compromisso', "
            "'conhecimento', 'feriado')",
            p,
        ):
            self._lembrar(
                x["id"], x["tipo"], x["titulo"], x["caso_id"], json.loads(x["campos_json"])
            )
        self.ja_existiam = set(self.notas)
        self.partes = {
            digitos(x["numero"]): x["partes"] or ""
            for x in self.con.execute("SELECT numero, partes FROM processo_achado")
        }
        self.veio: dict[str, dict[str, Any]] = {}
        self.por_codigo: dict[tuple[str, str], str] = {}
        for x in self.con.execute(
            "SELECT * FROM nota_externa WHERE sistema = ?", (self.imp["sistema"],)
        ):
            if x["nota_id"] in self.notas:
                self.veio[x["nota_id"]] = json.loads(x["campos"])
                if x["externo"]:
                    self.por_codigo[(x["tipo"], x["externo"])] = x["nota_id"]

    def _lembrar(self, i: str, tipo: str, titulo: str, caso: str | None, c: dict[str, Any]) -> None:
        self.notas[i] = {"id": i, "tipo": tipo, "titulo": titulo, "caso_id": caso, "campos": c}
        if tipo == "cliente":
            if c.get("cpf_cnpj"):
                self.por_cpf[digitos(c["cpf_cnpj"])] = i
            nomes = self.por_nome.setdefault(normalizar(c["nome"]), [])
            if i not in nomes:
                nomes.append(i)
        elif tipo == "caso":
            self.titulos.add(normalizar(titulo))
        elif tipo == "processo":
            self.por_numero[self._numero(c["numero"])] = i
        else:
            self.por_chave[self._chave(tipo, c)] = i

    @staticmethod
    def _numero(texto: str) -> str:
        d = digitos(texto)
        return d if len(d) == 20 else normalizar(texto)

    @staticmethod
    def _chave(tipo: str, c: dict[str, Any]) -> tuple:
        if tipo == "prazo":
            return (tipo, c["processo"], c["data_fatal"], normalizar(c["descricao"]))
        if tipo == "tarefa":
            onde = c.get("processo") or c.get("caso")
            return (tipo, normalizar(c["o_que"]), c.get("quem"), c.get("ate_quando"), onde)
        if tipo == "conhecimento":
            return (tipo, normalizar(c["titulo"]), c.get("categoria"))
        if tipo == "feriado":
            onde = (c.get("tribunal"), normalizar(c.get("comarca") or ""))
            return (tipo, c["data"], c.get("ate") or c["data"], *onde)
        return (tipo, c["quando"][:16], c["dono"], normalizar(c["o_que"]))

    # ---- o laço

    def rodar(self, linhas: list[tuple[int, list[str]]]) -> dict[str, Any]:
        self.total = len(linhas)
        self.em_mes_dia = {
            c
            for i, c in enumerate(self.colunas)
            if self.mapa.get(c, "").endswith(
                (".data_fatal", ".data_interna", ".ate_quando", ".quando", ".data", ".ate")
            )
            and colunas.mes_antes_do_dia([v[i] for _, v in linhas])
        }
        fazer = getattr(self, f"_{PRINCIPAL[self.imp['assunto']]}")
        for numero, valores in linhas:
            self.linha = numero
            self._na_linha: list[Callable[[], None]] = []
            self.con.execute("SAVEPOINT linha")
            try:
                v, resto = self._limpar(valores)
                nota_id = fazer(v, resto)
            except (Fora, ErroPrumo) as erro:
                self.con.execute("ROLLBACK TO linha")
                self._ficou_de_fora(numero, erro, valores)
            else:
                for f in self._na_linha:
                    f()
                if nota_id is None:
                    self.repetidas.append(numero)
                else:
                    self.entraram.append(numero)
                    if len(self.amostra) < MAX_EXEMPLOS:
                        self.amostra.append(self.notas[nota_id]["titulo"])
            self.con.execute("RELEASE linha")
        self._encerrar_casos()
        return self._resultado()

    def _ficou_de_fora(self, numero: int, erro: Fora | ErroPrumo, valores: list[str]) -> None:
        motivo = erro.motivo if isinstance(erro, Fora) else erro.mensagem
        como = erro.como if isinstance(erro, Fora) else erro.proximo_passo
        if self.imp["arquivo"] == LISTA:  # o mesmo número duas vezes é uma pergunta só
            chave = (motivo, self._numero(valores[0]))
            if chave in self.perguntados:
                self.repetidas.append(numero)
                return
            self.perguntados.add(chave)
        x = self.fora.setdefault(motivo, {"motivo": motivo, "como": como, "linhas": []})
        x["linhas"].append(numero)
        if self.imp["arquivo"] == LISTA:  # na lista colada não há linha numerada para achar
            x.setdefault("quais", []).append(valores[0][:40])

    def _depois(self, f: Callable[..., None], *args: Any) -> None:
        """Só vale se a linha inteira entrar."""
        self._na_linha.append(lambda: f(*args))

    def _alertar(self, texto: str) -> None:
        self._depois(lambda: self.alertas.update([texto]))

    def _ver_a_data(self, campos: dict[str, Any]) -> None:
        if cuidados.da_data(self.con, campos, ("data_fatal",)):
            self._depois(lambda: self.sem_expediente.update([campos["data_fatal"]]))

    def _ver_se_venceu(self, z: dict[str, Any], caso: dict[str, Any]) -> None:
        if z["data_fatal"] < hoje().isoformat():
            dito = f"{z['descricao']}, {contagem.dizer(z['data_fatal'])}"
            dito += f" ({caso['titulo']})" if caso.get("titulo") else ""
            self._depois(lambda: self.vencidos.append(dito))

    def _dizer_os_vencidos(self) -> list[dict[str, Any]]:
        """Pelo nome e em primeiro lugar: numa linha genérica no fim, ninguém repassa (R-434)."""
        if not self.vencidos:
            return []
        n, quais = len(self.vencidos), self.vencidos[:MAX_EXEMPLOS]
        if n > MAX_EXEMPLOS:
            quais.append(f"e mais {n - MAX_EXEMPLOS}")
        texto = (
            f"{n} prazo{'s' * (n > 1)} com a data fatal já vencida, e em aberto: "
            f"{'; '.join(quais)}. Pergunte se foi cumprido, e veja um por um"
        )
        return [{"texto": texto, "linhas": n, "urgente": True}]

    def _dizer_as_datas(self) -> list[dict[str, Any]]:
        """Um alerta só, com cada data: numa planilha velha seriam dezenas de linhas (R-346)."""
        if not (datas := sorted(self.sem_expediente.items())):
            return []
        quais = [
            contagem.dizer(d) + (f" ({n} linhas)" if n > 1 else "") for d, n in datas[:MAX_EXEMPLOS]
        ]
        if len(datas) > MAX_EXEMPLOS:
            quais.append(f"e mais {len(datas) - MAX_EXEMPLOS} datas")
        texto = (
            "Data fatal em fim de semana, feriado ou recesso, que entrou como veio. Confira: "
            + "; ".join(quais)
        )
        return [{"texto": texto, "linhas": sum(self.sem_expediente.values())}]

    # ---- limpeza

    def _limpar(self, valores: list[str]) -> tuple[dict[str, dict[str, Any]], list[str]]:
        self.na_mao = dict(zip(self.colunas, valores, strict=True))
        v: dict[str, dict[str, Any]] = {}
        resto = []
        for coluna, bruto in zip(self.colunas, valores, strict=True):
            destino = self.mapa.get(coluna, IGNORAR)
            if not bruto or destino == IGNORAR:
                continue
            if destino == GUARDAR:
                resto.append(f"- {coluna}: {bruto}")
                continue
            tipo, campo = destino.split(".")
            if destino == "caso.codigo" and (link := colunas.endereco(bruto)):
                v.setdefault("caso", {}).setdefault("pasta", link)  # "pasta" que é o Drive
                continue
            if destino in colunas.DE_LINK and not colunas.endereco(bruto):
                self._alertar(f"“{coluna}” sem endereço de internet: ficou como observação")
                resto.append(f"- {coluna}: {bruto}")
                continue
            if self.imp["assunto"] == "processos" and destino == "prazo.data_fatal":
                self._data_do_prazo(coluna, bruto, v, resto)
                continue
            limpo = self._valor(coluna, tipo, campo, bruto)
            if limpo is None:
                resto.append(f"- {coluna}: {bruto}")  # não entendi, mas não some
            elif limpo != "":
                v.setdefault(tipo, {})[campo] = limpo
        outro = v.get("caso", {}).get("parte_contraria")
        if outro and _igual("nome", outro, v.get("cliente", {}).get("nome")):
            del v["caso"]["parte_contraria"]  # "Réu" era o próprio cliente
            resto.append(f"- Do outro lado, na planilha: {outro}")
            v["caso"]["polo"] = "passivo"
        elif outro and v.get("cliente", {}).get("nome") and self._coluna_do_reu():
            v["caso"]["polo"] = "ativo"  # o réu é outro
        return v, resto

    def _coluna_do_reu(self) -> bool:
        """A parte contrária veio de uma coluna “Réu” ou “Reclamado”: diz de que lado está."""
        colunas_ = [c for c, d in self.mapa.items() if d == "caso.parte_contraria"]
        return any(normalizar(c).strip() in colunas.DO_OUTRO_LADO for c in colunas_)

    def _data_do_prazo(self, coluna: str, bruto: str, v: dict, resto: list[str]) -> None:
        """Na linha do processo, prazo ilegível não derruba o processo, mas também não some."""
        z = v.setdefault("prazo", {})
        m = re.match(r"\S+", bruto)
        try:
            if coluna in self.em_mes_dia:
                raise Fora("a coluna parece estar em mês/dia/ano")
            z["data_fatal"], _ = colunas.data_e_hora(m[0] if m else "")
        except Fora as erro:
            z["ilegivel"] = bruto
            z["por_que"] = erro.motivo if coluna in self.em_mes_dia else "não entendi a data"
            resto.append(f"- {coluna}: {bruto}")
            return
        sobra = bruto[m.end() :].strip(" -–—:;,.()")  # "15/01/2027 - réplica"
        if re.search(r"\d\s*[:h]", sobra):
            z["hora"] = sobra
            sobra = _HORA_NA_FRENTE.sub("", sobra)
        if sobra and re.search(r"[^\W\d_]{3}", sobra):
            z["junto"] = sobra

    def _prazo_a_mao(self, texto: str, motivo: str) -> None:
        self._depois(
            self.prazos_a_mao.append, {"linha": self.linha, "texto": texto[:80], "motivo": motivo}
        )

    def _valor(self, coluna: str, tipo: str, campo: str, bruto: str) -> Any:
        if f"{tipo}.{campo}" in colunas.DE_LINK:
            return colunas.endereco(bruto)
        if campo == "participantes":
            return self._varias_pessoas(bruto)
        if campo == "polo":
            if not (lado := colunas.polo(bruto)):
                self._alertar(f"Lado “{bruto[:40]}” não reconhecido: ficou como observação")
            return lado
        if campo == "numero" and self.imp["arquivo"] == LISTA:
            return self._numero_da_lista(bruto)
        if campo == "numero":
            numero, confere = colunas.numero_do_processo(bruto)
            if not confere:  # o prazo da linha vale mais que o número certo: entra e se pergunta
                self._alertar(
                    "Número de processo com um dígito que não confere: entra, e abre uma pergunta "
                    "a quem responde pelo caso. Dá para reler o original? Corrija e traga de novo"
                )
            return numero
        if campo == "cpf_cnpj":
            certo = colunas.cpf_cnpj(bruto)
            if not certo and digitos(bruto).strip("0"):
                self._alertar("CPF ou CNPJ inválido: ficou como observação no cadastro")
            return certo if certo or digitos(bruto).strip("0") else ""
        if campo == "tribunal":
            if not (sigla := colunas.tribunal(bruto)):  # vazio valeria para todos
                raise Fora("Tribunal que não reconheci", "Use a sigla: TJRN, TRT21, TRF5.")
            return sigla
        if campo in ("data_fatal", "data_interna", "ate_quando", "quando", "data", "ate"):
            if coluna in self.em_mes_dia:
                raise Fora(
                    f"As datas da coluna “{coluna}” parecem estar em mês/dia/ano",
                    "Exporte de novo com dia/mês/ano. Assim, dia e mês entrariam trocados.",
                )
            dia, hora = colunas.data_e_hora(bruto)
            return f"{dia}T{hora}" if campo == "quando" and hora else dia
        if campo == "valor_da_causa":
            return catalogo.valor_em_reais(bruto)
        if campo == "ajuizado_em":  # é informação, não prazo: data ruim não derruba a linha
            try:
                do_cnj = re.sub(r"^(\d{4})(\d\d)(\d\d)\d{6}$", r"\1-\2-\3", bruto)
                return colunas.data_e_hora(do_cnj)[0]
            except Fora:
                self._alertar("Data do ajuizamento que não entendi: não entrou")
                return ""
        if campo == "hora":
            return colunas.hora_do_dia(bruto)
        if campo in ("responsavel", "quem", "dono"):
            return self._pessoa(bruto)
        if campo == "sigiloso":
            return colunas.sim(bruto) or ""
        if campo == "situacao" and tipo == "processo":
            situacao = colunas.situacao_do_processo(bruto)
            if not situacao:
                self._alertar(f"Situação “{bruto[:40]}” não reconhecida: entrou como ativo")
            return situacao
        if campo == "situacao":
            fechado = colunas.ja_encerrado(bruto)
            if fechado is None:
                self._alertar(f"Situação “{bruto[:40]}” não reconhecida: entrou como aberto")
            return "encerrado" if fechado else ""
        if campo == "tipo":
            return colunas.tipo_de_compromisso(bruto)
        if campo == "texto":
            return bruto.strip()  # os parágrafos ficam
        if campo == "categoria":
            dita = normalizar(bruto).strip()
            if dita not in colunas.CATEGORIAS:
                self._alertar(f"Categoria “{bruto[:40]}” não reconhecida: ficou como observação")
                return None
            return dita
        return " ".join(bruto.split())

    def _pessoa(self, nome: str) -> str:
        chave = normalizar(nome)
        if chave not in self._quem:
            escolhida = {normalizar(k): x for k, x in self.ajustes.get("pessoas", {}).items()}
            try:
                self._quem[chave] = pessoas.resolver(self.con, escolhida.get(chave) or nome)
            except ErroPrumo:
                self._quem[chave] = None
        if not self._quem[chave]:
            self.pessoas_novas[nome] += 1
            raise Fora(
                "Pessoa do sistema antigo que não reconheci na equipe",
                "Diga quem é cada uma. É da equipe e ainda não entrou? Cadastre antes e confira "
                "de novo.",
            )
        return self._quem[chave]

    def _numero_da_lista(self, bruto: str) -> str:
        if not colunas.CNJ.search(bruto):
            raise Fora(
                "Não parece número de processo",
                "O número do CNJ tem 20 dígitos, como 0801234-75.2025.8.20.0001. Confira e cole "
                "de novo.",
            )
        numero, confere = colunas.numero_do_processo(bruto)
        if not confere:
            raise Fora(
                "Número de processo errado",
                "O dígito verificador não bate: algum número foi trocado. Confira no processo e "
                "cole de novo.",
            )
        return numero

    def _varias_pessoas(self, bruto: str) -> list[str] | None:
        """Quem acompanha. Um nome que não reconheço não derruba a linha: fica anotado."""
        achadas = []
        for nome in filter(None, (x.strip() for x in re.split(r"[;,/\n]", bruto))):
            try:
                achadas.append(pessoas.resolver(self.con, nome))
            except ErroPrumo:
                self._alertar("Quem acompanha não está na equipe: ficou como observação")
                return None
        return list(dict.fromkeys(achadas))

    # ---- cada tipo

    def _cliente(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        return self._gravar_principal("cliente", *self._achar_cliente(v), resto)

    def _achar_cliente(self, v: dict[str, dict[str, Any]]) -> tuple[str | None, dict[str, Any]]:
        c = dict(v.get("cliente", {}))
        if not c.get("nome"):
            c["nome"] = self._de_quem(v.get("processo", {}).get("numero"))
        cpf = digitos(c.get("cpf_cnpj"))
        if c.get("cpf_cnpj"):
            c["tipo_pessoa"] = "juridica" if len(c["cpf_cnpj"]) > 14 else "fisica"
        if achado := self._por_codigo("cliente", c) or self.por_cpf.get(cpf):
            return achado, c
        xara = []
        for i in self.por_nome.get(normalizar(c["nome"]), []):
            outro = digitos(self.notas[i]["campos"].get("cpf_cnpj"))
            if not cpf or not outro or cpf == outro:
                xara.append(i)
        if len(xara) > 1:
            raise Fora(
                "Há mais de um cliente com este nome",
                "Inclua a coluna do CPF ou CNPJ para eu saber qual é.",
            )
        if xara and xara[0] in self.ja_existiam and xara[0] not in self.veio:
            self._alertar("Cliente reconhecido só pelo nome: confira se é a mesma pessoa")
        return (xara[0] if xara else None), c

    def _de_quem(self, numero: str | None) -> str:
        """O cliente de um processo que veio sem ele: o que a pessoa disse, ou a pergunta."""
        if not numero:
            raise Fora("Linha sem o nome do cliente")
        ditos = {self._numero(k): x for k, x in self.ajustes.get("clientes", {}).items()}
        nome = ditos.get(self._numero(numero)) or self.ajustes.get("cliente")
        if nome:
            return nome
        self.sem_cliente.setdefault(numero, self.partes.get(self._numero(numero), ""))
        raise Fora(SEM_CLIENTE, "Escreva o nome de cada um, ou diga que são todos do mesmo.")

    def _processo(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        p = dict(v.get("processo", {}))
        do_caso = dict(v.get("caso", {}))
        if not p.get("numero"):
            return self._sem_processo(v, do_caso, resto)
        achado = self._por_codigo("processo", p) or self.por_numero.get(self._numero(p["numero"]))
        if achado:
            if achado in self.situacao:  # uma linha por prazo, com o processo repetido
                return self._proximo_prazo(v, self.notas[achado]["campos"]["caso"], achado, resto)
            caso = self.notas[self.notas[achado]["campos"]["caso"]]
            do_caso.pop("codigo", None)
            c = caso["campos"]
            ja_estao = {c["responsavel"], c.get("controlador"), *c.get("participantes", [])}
            if ja_estao >= set(do_caso.get("participantes", [])):
                do_caso.pop("participantes", None)
            self._atualizar(caso["id"], do_caso, None)
            if nome := v.get("cliente", {}).get("nome"):
                atual = self.notas[caso["campos"]["cliente"]]["titulo"]
                if not _igual("nome", atual, nome):
                    self._diferenca(caso["titulo"], "cliente", atual, nome)
                elif pasta := v["cliente"].get("pasta"):
                    self._atualizar(caso["campos"]["cliente"], {"pasta": pasta}, None)
            i = self._gravar_principal("processo", achado, p, resto)
            self._proximo_prazo(v, caso["id"], achado, resto)
            return i

        caso_id = self._por_codigo("caso", do_caso) or self._caso_sem_numero(v, do_caso)
        if not caso_id:
            caso_id = self._novo_caso(v, do_caso, p)
        elif caso_id in self.ja_existiam and "responsavel" in do_caso:
            self._atualizar(caso_id, {"responsavel": do_caso["responsavel"]}, None)
        if caso_id not in self.ja_existiam:
            sit = p.get("situacao", "ativo")
            self._depois(lambda: self.casos_novos.setdefault(caso_id, set()).add(sit))
        i = self._gravar_principal("processo", None, {**p, "caso": caso_id}, resto)
        self._proximo_prazo(v, caso_id, i, resto)
        return i

    def _conferir_numero(self, numero: str, caso_id: str, processo_id: str) -> None:
        """Com o número errado, o processo fica sem publicação: alguém precisa ver (R-403)."""
        if colunas.numero_do_processo(numero)[1] or self._numero(numero) in self.partes:
            return  # o que veio do diário é o número oficial
        if self.perguntas >= NUMEROS_A_PERGUNTAR:
            self._alertar(
                f"Só os {NUMEROS_A_PERGUNTAR} primeiros números errados viram pergunta: os outros, "
                "confira pela lista de processos"
            )
            return
        self._depois(self._contar_pergunta)
        caso = self.notas[caso_id]
        campos = {
            "o_que": f"Qual é o número certo do processo {numero}? O dígito não confere.",
            "sobre": processo_id,
            "para": caso["campos"]["responsavel"],
            "ate_quando": pendencias.ate_quando({}),
            "sugestao": "Confira nos autos e corrija o número no processo. Até lá, publicação dele "
            "pode não chegar.",
        }
        r = caderno.registrar_em(
            self.con,
            self.ator,
            pendencias.TIPO,
            campos,
            origem=self.origem,
            avisar=False,
            servico=False,
        )
        self.con.execute(
            "INSERT INTO importacao_item (importacao_id, nota_id, criou, versao) "
            "VALUES (?, ?, 1, 1)",
            (self.imp["id"], r["id"]),
        )

    def _contar_pergunta(self) -> None:
        self.perguntas += 1

    def _titulo(self, nome: str, do_caso: dict[str, Any], numero: str = "") -> str:
        """Como o advogado chama o caso: "Fulano x Beltrano"."""
        if do_caso.get("titulo"):
            return do_caso["titulo"]
        if do_caso.get("parte_contraria"):
            return f"{nome} x {do_caso['parte_contraria']}"
        return f"{nome} — {do_caso.get('area') or numero}"

    def _caso_sem_numero(self, v: dict, do_caso: dict[str, Any]) -> str | None:
        """O caso que veio antes sem processo e ainda não tem nenhum: agora a ação foi proposta."""
        nome = v.get("cliente", {}).get("nome")
        if not nome:
            return None
        titulo = normalizar(self._titulo(nome, do_caso))
        com_processo = {
            n["campos"].get("caso") for n in self.notas.values() if n["tipo"] == "processo"
        }
        return next(
            (
                i
                for i in self.veio
                if self.notas[i]["tipo"] == "caso"
                and i not in com_processo
                and normalizar(self.notas[i]["titulo"]) == titulo
                and _igual("nome", self._cliente_de(i), nome)
            ),
            None,
        )

    def _cliente_de(self, caso_id: str) -> str:
        return self.notas[self.notas[caso_id]["campos"]["cliente"]]["titulo"]

    def _sem_processo(self, v: dict, do_caso: dict[str, Any], resto: list[str]) -> str | None:
        """Ação ainda não proposta, ou só consultoria: entra o caso, sem processo (R-273)."""
        nome = v.get("cliente", {}).get("nome")
        diz = any(do_caso.get(k) for k in ("titulo", "parte_contraria", "area"))
        if self.imp["assunto"] != "processos" or not nome or not diz:
            raise Fora(SEM_NUMERO, COMO_SEM_NUMERO)
        resto += [
            f"- {DESTINOS['processos'][f'processo.{k}'].rotulo}: {x}"
            for k, x in v.get("processo", {}).items()
            if k != "codigo"
        ]
        titulo = normalizar(self._titulo(nome, do_caso))
        achado = self._por_codigo("caso", do_caso) or next(
            (
                i
                for i, n in self.notas.items()
                if n["tipo"] == "caso"
                and normalizar(n["titulo"]) == titulo
                and _igual("nome", self._cliente_de(i), nome)
            ),
            None,
        )
        if achado:
            novo = achado not in self.situacao
            if novo:
                self._atualizar(achado, do_caso, do_caso.get("codigo"))
            prazo = self._proximo_prazo(v, achado, None, resto)
            return achado if novo else prazo
        caso_id = self._novo_caso(v, do_caso, {}, resto)
        self._alertar("Caso sem número de processo: entrou só o caso")
        self._proximo_prazo(v, caso_id, None, resto)
        return caso_id

    def _proximo_prazo(
        self, v: dict, caso_id: str, processo_id: str | None, resto: list[str]
    ) -> str | None:
        """O prazo que veio na linha do processo. Sem processo, é tarefa do caso."""
        z = dict(v.get("prazo", {}))
        junto, dia, hora = z.pop("junto", None), z.get("data_fatal"), z.pop("hora", "")
        z["descricao"] = " · ".join(filter(None, (z.get("descricao"), junto)))
        if not dia:
            dito = " · ".join(filter(None, (z.get("ilegivel"), z["descricao"])))
            if dito:
                self._prazo_a_mao(dito, z.get("por_que") or "veio sem data")
            return None
        dito = f"{dia[8:]}/{dia[5:7]}/{dia[:4]} {z['descricao']}".strip()
        if v.get("processo", {}).get("situacao") in ("arquivado", "encerrado"):
            self._prazo_a_mao(dito, "o processo está encerrado")
            return None
        if date.fromisoformat(dia) < hoje() - VELHO:
            self._prazo_a_mao(dito, "já venceu há mais de 30 dias")
            return None
        if not z["descricao"]:
            z["descricao"] = SEM_DESCRICAO
            self._alertar("Prazo sem descrição: entrou assim mesmo, para não se perder")
        caso = self.notas[caso_id]["campos"]
        if marcado := self._hora_marcada(z, hora):
            if dia < hoje().isoformat():
                self._prazo_a_mao(dito, "já passou")
                return None
            marcado |= {"dono": caso["responsavel"], "caso": caso_id, "processo": processo_id}
            if self.por_chave.get(self._chave("compromisso", marcado)):
                return None
            return self._criar("compromisso", marcado, [])
        if not processo_id:
            t = {
                "o_que": z["descricao"],
                "quem": caso["responsavel"],
                "ate_quando": dia,
                "caso": caso_id,
            }
            if self.por_chave.get(self._chave("tarefa", t)):
                return None
            self._alertar("Prazo de caso sem processo: entrou como prazo interno, com a mesma data")
            return self._criar("tarefa", t, [])
        z["processo"] = processo_id
        if self.por_chave.get(self._chave("prazo", z)):
            return None
        z["responsavel"] = caso["responsavel"]
        z["memoria_calculo"] = self._veio_de_la()
        self._ver_se_venceu(z, caso)
        return self._criar("prazo", z, [])

    def _hora_marcada(self, z: dict[str, Any], hora: str = "") -> dict[str, Any] | None:
        """Audiência ou perícia na coluna de prazo vai para a agenda, com a hora (R-381)."""
        dito = z["descricao"]
        if not colunas.e_compromisso(dito):
            return None
        try:
            h = colunas.hora_do_dia(f"{dito} {hora}")
        except Fora:
            self._alertar(
                "Audiência sem a hora: entrou como prazo, para não se perder. Marque na agenda"
            )
            return None
        self._alertar("Audiência ou perícia na coluna de prazo: entrou na agenda, com a hora")
        return {
            "o_que": dito,
            "quando": f"{z['data_fatal']}T{h}",
            "tipo": colunas.tipo_de_compromisso(dito),
        }

    def _veio_de_la(self) -> str:
        return f"Data trazida do sistema antigo ({self.imp['rotulo']}). A conta não foi refeita."

    def _novo_caso(
        self, v: dict, do_caso: dict[str, Any], p: dict[str, Any], resto: list[str] = ()
    ) -> str:
        cliente_id, c = self._achar_cliente(v)
        if cliente_id:
            self._atualizar(cliente_id, c, c.get("codigo"))
        else:
            cliente_id = self._criar("cliente", c, [])
        nome = self.notas[cliente_id]["campos"]["nome"]
        titulo = self._titulo(nome, do_caso, p.get("numero", ""))
        if p.get("numero") and normalizar(titulo) in self.titulos:
            titulo = f"{titulo} ({p['numero']})"
        lados = {"A": "ativo", "P": "passivo"}
        for parte in self.partes.get(self._numero(p.get("numero", "")), "").split("; "):
            quem, _, letra = parte.rpartition(" (")  # o diário disse de que lado cada um está
            if letra[:1] in lados and normalizar(quem) == normalizar(nome):
                do_caso.setdefault("polo", lados[letra[:1]])
        responde = self._responsavel(
            do_caso.get("responsavel"), distribuicao.do_cliente(self.con, cliente_id)
        )
        if outros := [x for x in do_caso.pop("participantes", []) if x != responde]:
            do_caso["participantes"] = outros
        return self._criar(
            "caso",
            {
                **do_caso,
                "titulo": titulo,
                "cliente": cliente_id,
                "responsavel": responde,
                "controlador": self.ajustes.get("controlador"),
            },
            resto,
        )

    def _responsavel(self, *candidatos: str | None) -> str:
        for x in (*candidatos, self.ajustes.get("responsavel")):
            if x:
                return x
        raise Fora("Linha sem responsável", "Escolha quem fica com o que veio sem responsável.")

    def _achar_processo(self, v: dict, resto: list[str], obrigatorio: bool) -> str | None:
        p = v.get("processo", {})
        if not p.get("numero"):
            if obrigatorio:
                raise Fora(SEM_NUMERO, COMO_SEM_NUMERO)
            return None
        if achado := self.por_numero.get(self._numero(p["numero"])):
            return achado
        if v.get("cliente", {}).get("nome"):
            quem = v.get("prazo", {}).get("responsavel")
            caso = self._novo_caso(v, {"responsavel": quem} if quem else {}, p)
            return self._criar("processo", {"numero": p["numero"], "caso": caso}, [])
        raise Fora("O processo ainda não está no Prumo", "Importe os processos antes.")

    def _prazo(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        z = dict(v.get("prazo", {}))
        z.pop("hora", None)
        fechado = z.pop("situacao", None)
        if fechado:
            self._encerrado_la("prazo", v, z)
        if not z.get("data_fatal"):
            raise Fora("Prazo sem data")
        z["processo"] = self._achar_processo(v, resto, True)
        caso_do = self.notas[z["processo"]]["campos"]["caso"]
        caso = self.notas[caso_do]["campos"]
        if not z.get("descricao"):
            z["descricao"] = SEM_DESCRICAO
            self._alertar("Prazo sem descrição: entrou assim mesmo, para não se perder")
        if marcado := self._hora_marcada(z):
            if z["data_fatal"] < hoje().isoformat():
                raise Fora("Compromisso que já passou", "Não precisa fazer nada.")
            marcado["dono"] = self._responsavel(z.get("responsavel"), caso.get("responsavel"))
            marcado |= {"caso": caso_do, "processo": z["processo"], "codigo": z.get("codigo")}
            achado = self._por_codigo("compromisso", marcado) or self.por_chave.get(
                self._chave("compromisso", marcado)
            )
            return self._gravar_principal("compromisso", achado, marcado, resto)
        if z.get("data_interna", "") > z["data_fatal"]:
            del z["data_interna"]
        achado = self._por_codigo("prazo", z) or self.por_chave.get(self._chave("prazo", z))
        if not achado:
            z["responsavel"] = self._responsavel(z.get("responsavel"), caso.get("responsavel"))
            z["memoria_calculo"] = self._veio_de_la()
            self._ver_se_venceu(z, caso)
        return self._gravar_principal("prazo", achado, z, resto)

    def _tarefa(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        t = dict(v.get("tarefa", {}))
        if not t.get("o_que"):
            raise Fora("Tarefa sem descrição")
        if t.pop("situacao", None):
            self._encerrado_la("tarefa", v, t)
        t["quem"] = self._responsavel(t.get("quem"))
        self._ligar_ao_processo(t, v, resto)
        achado = self._por_codigo("tarefa", t) or self.por_chave.get(self._chave("tarefa", t))
        return self._gravar_principal("tarefa", achado, t, resto)

    def _compromisso(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        c = dict(v.get("compromisso", {}))
        hora = c.pop("hora", None)
        if not c.get("o_que") or not c.get("quando"):
            raise Fora("Compromisso sem descrição ou sem data")
        if c["quando"][:10] < hoje().isoformat():
            raise Fora("Compromisso que já passou", "Não precisa fazer nada.")
        if len(c["quando"]) == 10:
            if not hora:
                raise Fora("Compromisso sem hora", "Preencha a hora na planilha.")
            c["quando"] = f"{c['quando']}T{hora}"
        c["dono"] = self._responsavel(c.get("dono"))
        self._ligar_ao_processo(c, v, resto)
        achado = self._por_codigo("compromisso", c) or self.por_chave.get(
            self._chave("compromisso", c)
        )
        return self._gravar_principal("compromisso", achado, c, resto)

    def _conhecimento(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        """Tese, modelo, pasta. O texto só entra ao criar: corrigir o que já está aqui é decisão."""
        c = dict(v.get("conhecimento", {}))
        texto = c.pop("texto", "")
        if not c.get("titulo"):
            raise Fora("Linha sem o título")
        if not (texto or c.get("link") or resto):
            raise Fora("Conhecimento sem texto e sem link", "Mande um dos dois.")
        achado = self._por_codigo("conhecimento", c) or self.por_chave.get(
            self._chave("conhecimento", c)
        )
        if not achado or self.situacao.get(achado, ("", ""))[0] == "conhecimento":
            return self._gravar_principal("conhecimento", achado, c, resto, texto)
        if texto:
            linha = caderno.nota_visivel(self.con, self.ator, achado)
            if normalizar(texto) not in normalizar(linha["corpo_md"]):
                self._diferenca(linha["titulo"], "texto", "o que já estava", "outro texto")
        return self._gravar_principal("conhecimento", achado, c, resto)

    def _feriado(self, v: dict[str, dict[str, Any]], resto: list[str]) -> str | None:
        """O mesmo dia, no mesmo lugar, é o mesmo feriado. O nacional já está no Prumo (R-310)."""
        c = dict(v.get("feriado", {}))
        if not (c.get("nome") and c.get("data")):
            raise Fora("Linha sem o nome ou sem o dia")
        fim = c.get("ate") or c["data"]
        if fim < c["data"]:
            raise Fora("O último dia vem antes do primeiro")
        if fim == c["data"]:
            c.pop("ate", None)
        if fim < hoje().isoformat():
            raise Fora("Já passou", "Não muda nenhum prazo aberto daqui em diante.")
        dia = date.fromisoformat(c["data"])
        if "ate" not in c and contagem.nao_util(dia, []):
            raise Fora("Já é dia sem expediente", "Fim de semana ou feriado nacional: já conta.")
        achado = self.por_chave.get(self._chave("feriado", c))
        novo = achado not in self.situacao
        nota_id = self._gravar_principal("feriado", achado, c, resto)
        if nota_id and novo:
            for dito in fluxos.dia_sem_expediente(self.con, self.ator, nota_id):
                self._alertar(dito)
        return nota_id

    def _ligar_ao_processo(self, c: dict[str, Any], v: dict, resto: list[str]) -> None:
        numero = v.get("processo", {}).get("numero")
        if not numero:
            return
        if p := self.por_numero.get(self._numero(numero)):
            c["processo"] = p
            c["caso"] = self.notas[p]["campos"]["caso"]
        else:
            resto.append(f"- Processo: {numero}")
            self._alertar("O processo ainda não está no Prumo: ficou anotado no texto")

    def _encerrado_la(self, tipo: str, v: dict, c: dict[str, Any]) -> None:
        """Encerrado no sistema antigo. Se está aberto aqui, a pessoa precisa saber."""
        achado = self.por_codigo.get((tipo, c.get("codigo", "")))
        if not achado and tipo == "prazo" and c.get("data_fatal"):
            p = self.por_numero.get(self._numero(v.get("processo", {}).get("numero", "")))
            alvo = {"descricao": SEM_DESCRICAO, **c, "processo": p}
            achado = self.por_chave.get(self._chave("prazo", alvo)) if p else None
        if achado:
            self.vistos_fechados.add(achado)
            n = self.notas[achado]
            if n["campos"].get("situacao") not in ENCERRADO:
                self._diferenca(n["titulo"], "situação", "aberto", "encerrado", ja=True)
        raise Fora("Já encerrado no sistema antigo", "Não precisa fazer nada.")

    # ---- escrita

    def _por_codigo(self, tipo: str, c: dict[str, Any]) -> str | None:
        return self.por_codigo.get((tipo, c["codigo"])) if c.get("codigo") else None

    def _gravar_principal(
        self,
        tipo: str,
        achado: str | None,
        c: dict[str, Any],
        resto: list[str],
        texto: str = "",
    ) -> str | None:
        """Cria ou atualiza a nota da linha. None: a mesma já apareceu neste arquivo."""
        if not achado:
            return self._criar(tipo, c, resto, texto)
        if self.situacao.get(achado, ("", ""))[0] == tipo:
            return None
        self._atualizar(achado, c, c.get("codigo"))
        return achado

    def _criar(self, tipo: str, c: dict[str, Any], resto: list[str], texto: str = "") -> str:
        campos = {k: x for k, x in c.items() if k != "codigo" and x is not None}
        campos, _ = listas.encaixar(self.con, self.ator, tipo, campos, fechada=False)
        corpo = texto
        if resto:
            corpo += "\n\n" if texto else ""
            corpo += f"Do sistema antigo ({self.imp['rotulo']}):\n" + "\n".join(resto)
        r = caderno.registrar_em(
            self.con, self.ator, tipo, campos, corpo_md=corpo, origem=self.origem, avisar=False
        )
        i = r["id"]
        if tipo == "prazo":
            self._ver_a_data(campos)
        if tipo == "conhecimento" and any("cita" in a for a in r.get("alertas") or ()):
            self._alertar("O texto cita um cliente, e o conhecimento fica à vista de todos")
        self.con.execute(
            "INSERT INTO importacao_item (importacao_id, nota_id, criou, versao) "
            "VALUES (?, ?, 1, 1)",
            (self.imp["id"], i),
        )
        self._lembrar_externo(i, tipo, c.get("codigo"), campos)
        self.notas[i] = {
            "id": i,
            "tipo": tipo,
            "titulo": r["titulo"],
            "caso_id": r["caso_id"],
            "campos": campos,
        }
        self._depois(self._lembrar, i, tipo, r["titulo"], r["caso_id"], campos)
        self._depois(self._contar, i, tipo, "novos")
        if c.get("codigo"):
            self._depois(self.por_codigo.__setitem__, (tipo, c["codigo"]), i)
        if tipo == "processo" and campos.get("situacao") not in ("arquivado", "encerrado"):
            self._conferir_numero(campos["numero"], campos["caso"], i)
        return i

    def _lembrar_externo(
        self, nota_id: str, tipo: str, codigo: str | None, campos: dict[str, Any]
    ) -> None:
        self.con.execute(
            "INSERT INTO nota_externa (sistema, nota_id, tipo, externo, campos) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (sistema, nota_id) DO UPDATE SET "
            "externo = COALESCE(excluded.externo, externo), campos = excluded.campos",
            (
                self.imp["sistema"],
                nota_id,
                tipo,
                codigo,
                json.dumps(campos, ensure_ascii=False),
            ),
        )

    def _contar(self, nota_id: str, tipo: str, como: str) -> None:
        if self.situacao.get(nota_id, ("", ""))[1] not in ("novos", "mudam"):
            self.situacao[nota_id] = (tipo, como)

    def _diferenca(self, titulo: str, campo: str, aqui: Any, la: Any, ja: bool = False) -> None:
        x = {"titulo": titulo, "campo": campo, "aqui": str(aqui or "vazio"), "la": str(la)}
        if ja:
            self.diferencas.append(x)
        else:
            self._depois(self.diferencas.append, x)

    def _atualizar(self, nota_id: str, novos: dict[str, Any], codigo: str | None) -> None:
        """Muda só o que ninguém mexeu no Prumo desde a última importação (R-117)."""
        n = self.notas[nota_id]
        atuais, veio = n["campos"], self.veio.get(nota_id, {})
        novos = {k: x for k, x in novos.items() if k not in ("codigo", "memoria_calculo")}
        # “Família”, no sistema antigo, é a opção da lista: reimportar não vê diferença (R-520)
        novos, _ = listas.encaixar(self.con, self.ator, n["tipo"], novos, fechada=False)
        fechada = atuais.get("situacao") in ENCERRADO
        mudar: dict[str, Any] = {}
        for campo, valor in novos.items():
            atual = atuais.get(campo)
            if _igual(campo, atual, valor):
                continue
            intocado = atual is None or _igual(campo, atual, veio.get(campo))
            if campo in SO_COMPARA or not intocado or fechada:
                self._diferenca(n["titulo"], campo, self._legivel(atual), self._legivel(valor))
            else:
                mudar[campo] = valor
        if n["tipo"] == "prazo" and "data_fatal" in mudar:
            mudar |= {"situacao": "cadastrado", "memoria_calculo": None}  # R-03
            if "data_interna" not in mudar:
                mudar["data_interna"] = self._interna(atuais["processo"], mudar["data_fatal"])
        linha = caderno.nota_visivel(self.con, self.ator, nota_id)
        if mudar:
            antigo = self.con.execute(
                "SELECT externo, campos FROM nota_externa WHERE sistema = ? AND nota_id = ?",
                (self.imp["sistema"], nota_id),
            ).fetchone()
            r = caderno.aplicar_mudanca(
                self.con,
                self.ator,
                linha,
                mudar,
                liberar=("situacao", "quando"),
                acao="importou",
                avisar=n["tipo"] == "compromisso",  # mudança de horário a pessoa precisa saber
            )
            if n["tipo"] == "prazo" and "data_fatal" in mudar:
                self._ver_a_data({**atuais, **mudar})
            # a nota que muda a cada linha se desfaz de uma vez (o maior id sai primeiro)
            ja_aqui = self.con.execute(
                "UPDATE importacao_item SET versao = ?, id = (SELECT max(id) + 1 FROM "
                "importacao_item) WHERE importacao_id = ? AND nota_id = ?",
                (r["versao"], self.imp["id"], nota_id),
            ).rowcount
            if not ja_aqui:
                self.con.execute(
                    "INSERT INTO importacao_item (importacao_id, nota_id, criou, versao, antes, "
                    "veio_antes) VALUES (?, ?, 0, ?, ?, ?)",
                    (
                        self.imp["id"],
                        nota_id,
                        r["versao"],
                        json.dumps({k: atuais.get(k) for k in mudar}, ensure_ascii=False),
                        json.dumps(dict(antigo), ensure_ascii=False) if antigo else None,
                    ),
                )
            campos = {k: x for k, x in {**atuais, **mudar}.items() if x is not None}
            self._depois(self._lembrar, nota_id, n["tipo"], r["titulo"], n["caso_id"], campos)
        # o que ficou diferente também é lembrado: vale o que o sistema antigo diz agora
        self._lembrar_externo(nota_id, n["tipo"], codigo, {**veio, **novos})
        self._depois(self._contar, nota_id, n["tipo"], "mudam" if mudar else "iguais")

    def _legivel(self, valor: Any) -> Any:
        if isinstance(valor, list):
            return ", ".join(str(self._legivel(x)) for x in valor)
        if isinstance(valor, str) and valor.startswith("pes_"):
            return pessoas.nomes(self.con).get(valor, valor)
        if isinstance(valor, str) and re.match(r"^\d{4}-\d{2}-\d{2}", valor):
            return f"{valor[8:10]}/{valor[5:7]}/{valor[:4]}{valor[10:].replace('T', ' ')}"
        return self.notas[valor]["titulo"] if valor in self.notas else valor

    def _interna(self, processo: str, fatal: str) -> str:
        if processo not in self._feriados:
            campos = self.notas[processo]["campos"]
            self._feriados[processo] = contagem.feriados_de(self.con, campos)
        return contagem.interna(date.fromisoformat(fatal), self._feriados[processo]).isoformat()

    def _encerrar_casos(self) -> None:
        """Caso novo em que nenhum processo está vivo entra encerrado."""
        for caso_id, situacoes in self.casos_novos.items():
            if situacoes <= {"arquivado", "encerrado"}:
                linha = caderno.nota_visivel(self.con, self.ator, caso_id)
                r = caderno.aplicar_mudanca(
                    self.con, self.ator, linha, {"situacao": "encerrado"}, avisar=False
                )
                self.con.execute(
                    "UPDATE importacao_item SET versao = ? WHERE importacao_id = ? AND nota_id = ?",
                    (r["versao"], self.imp["id"], caso_id),
                )

    # ---- o relatório

    def _resultado(self) -> dict[str, Any]:
        tipos: dict[str, dict[str, int]] = {}
        for tipo, como in self.situacao.values():
            t = tipos.setdefault(tipo, {"novos": 0, "mudam": 0, "iguais": 0})
            t[como] += 1
        principal = PRINCIPAL[self.imp["assunto"]]
        vistos = {*self.situacao, *self.vistos_fechados}
        fechadas = (*ENCERRADO, "arquivado", "encerrado")
        ausentes = [
            self.notas[i]["titulo"]
            for i in self.veio
            if i not in vistos
            and self.notas[i]["tipo"] == principal
            and self.notas[i]["campos"].get("situacao") not in fechadas
        ]
        fora = sorted(self.fora.values(), key=lambda x: -len(x["linhas"]))
        return {
            "linhas": self.total,
            "entram": len(self.entraram),
            "repetidas": len(self.repetidas),
            "linhas_repetidas": self.repetidas[:MAX_EXEMPLOS],
            "sem_cliente": [
                {"numero": n, "partes": achados.nomes_de(p)}
                for n, p in list(self.sem_cliente.items())[:MAX_PERGUNTAS]
            ],
            "total_sem_cliente": len(self.sem_cliente),
            "fora": sum(len(x["linhas"]) for x in fora),
            "motivos": [
                {**x, "quantas": len(x["linhas"]), "linhas": x["linhas"][:MAX_EXEMPLOS]}
                for x in fora
            ],
            "tipos": {t: tipos[t] for t in _ORDEM if t in tipos},
            "pessoas": [{"nome": n, "linhas": q} for n, q in self.pessoas_novas.most_common(40)],
            "alertas": [
                *self._dizer_os_vencidos(),
                *self._dizer_as_datas(),
                *({"texto": t, "linhas": q} for t, q in self.alertas.most_common(MAX_EXEMPLOS)),
            ],
            "diferencas": self.diferencas[:MAX_DIFERENCAS],
            "total_diferencas": len(self.diferencas),
            "prazos_a_mao": self.prazos_a_mao[:MAX_DIFERENCAS],
            "total_prazos_a_mao": len(self.prazos_a_mao),
            "ausentes": len(ausentes),
            "ausentes_exemplos": ausentes[:MAX_EXEMPLOS],
            "amostra": self.amostra,
        }


_ORDEM = (
    *("cliente", "caso", "processo", "prazo", "tarefa", "compromisso"),
    *("conhecimento", "feriado"),
)


# ---------------------------------------------------------------- serviço


def _ler(
    con: sqlite3.Connection,
    importacao_id: str,
    situacao: str | None = None,
    ator: Ator | None = None,
) -> sqlite3.Row:
    """Com `ator`, quem não é sócio só alcança o que ele mesmo trouxe (R-514)."""
    imp = con.execute("SELECT * FROM importacao WHERE id = ?", (importacao_id,)).fetchone()
    alheia = imp and ator and ator.papel != "socio" and imp["criada_por"] != ator.pessoa_id
    if not imp or alheia:
        raise NaoEncontrado("Não encontrei esta importação.", "Veja a lista com `importar`.")
    if situacao and imp["situacao"] != situacao:
        dizer = {
            "espera": "ainda não foi gravada",
            "gravada": "já foi gravada",
            "desfeita": "foi desfeita",
            "descartada": "foi descartada",
        }
        raise Conflito(f"Esta importação {dizer[imp['situacao']]}.", "Traga o arquivo de novo.")
    return imp


def _linhas(con: sqlite3.Connection, importacao_id: str) -> list[tuple[int, list[str]]]:
    return [
        (x["numero"], json.loads(x["dados"]))
        for x in con.execute(
            "SELECT numero, dados FROM importacao_linha WHERE importacao_id = ? ORDER BY numero",
            (importacao_id,),
        )
    ]


def _faltam(imp: sqlite3.Row, linhas: list[tuple[int, list[str]]]) -> list[str]:
    """O que impede qualquer linha de entrar."""
    tem = set(json.loads(imp["mapa"]).values())
    destinos = DESTINOS[imp["assunto"]]
    # planilha sem número nenhum: entram os casos. Se há número e a coluna ficou de fora, é engano,
    # e o caso entraria sem o processo sem ninguém notar (R-273)
    ha_numero = any(colunas.CNJ.search(str(c or "")) for _, linha in linhas for c in linha)
    if imp["assunto"] == "processos" and "cliente.nome" in tem and not ha_numero:
        tem.add("processo.numero")
    faltam = [
        f"Diga qual coluna é “{destinos[x].rotulo}”." for x in EXIGE[imp["assunto"]] if x not in tem
    ]
    cria_caso = imp["assunto"] in ("processos", "prazos")
    if (
        cria_caso
        and imp["arquivo"] != SUGESTOES
        and not json.loads(imp["ajustes"]).get("controlador")
    ):
        faltam.append("Escolha quem controla os prazos dos casos novos.")
    return faltam


def _sem_o_que_nao_ve(
    con: sqlite3.Connection, ator: Ator, resultado: dict[str, Any]
) -> dict[str, Any]:
    """Quem prepara não fica sabendo do caso sigiloso porque uma linha bateu com ele (R-514)."""
    clausula, p = clausula_visivel(ator)
    escondidos = [
        x["titulo"]
        for x in con.execute(
            "SELECT DISTINCT n.titulo FROM nota n WHERE n.titulo != '' "
            f"AND n.id NOT IN (SELECT n.id FROM nota n WHERE {clausula})",
            p,
        )
    ]
    limpo, tirados = dict(resultado), 0
    for campo in COM_NOMES:
        itens = resultado.get(campo) or []
        ficam = [x for x in itens if not any(t in str(x) for t in escondidos)]
        tirados += len(itens) - len(ficam)
        limpo[campo] = ficam
    if tirados:
        aviso = "Parte do arquivo bate com algo que só um sócio vê: ele confere no ok final"
        limpo["alertas"] = [*limpo["alertas"], {"texto": aviso, "linhas": tirados}]
    return limpo


def conferir_lote(banco: Path, ator: Ator, importacao_id: str) -> None:
    with db.copia_descartavel(banco) as copia:
        imp = _ler(copia, importacao_id, "espera")
        linhas = _linhas(copia, importacao_id)
        faltam = _faltam(imp, linhas)
        # o ensaio é o do ok final: com o alcance da secretaria, nem o caso novo entraria
        do_ok = replace(ator, papel="socio")
        resultado = {"faltam": faltam} if faltam else _Carga(copia, do_ok, imp).rodar(linhas)
    if ator.papel != "socio" and not faltam:
        with db.leitura(banco) as con:
            resultado = _sem_o_que_nao_ve(con, ator, resultado)
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE importacao SET conferencia = ? WHERE id = ? AND mapa = ? AND ajustes = ?",
            (
                json.dumps({**resultado, "por": ator.pessoa_id}, ensure_ascii=False),
                importacao_id,
                imp["mapa"],
                imp["ajustes"],
            ),
        )


def _ensaiado_por_outro(banco: Path, ator: Ator, importacao_id: str) -> bool:
    with db.leitura(banco) as con:
        imp = _ler(con, importacao_id, ator=ator)
        por = json.loads(imp["conferencia"] or "{}").get("por")
        if imp["situacao"] != "espera" or por in (None, ator.pessoa_id):
            return False
        papel = {p["id"]: p["papel"] for p in pessoas.listar(con)}
    return ator.papel != "socio" or papel.get(por) != "socio"


def trazer(
    banco: Path,
    ator: Ator,
    sistema: str,
    arquivo: planilha.Planilha,
    assunto: str | None = None,
    avisos: tuple[str, ...] = (),
    ia_id: str | None = None,
) -> dict[str, Any]:
    """Lê a planilha, propõe o mapa das colunas e ensaia. Nada entra no caderno."""
    exigir_quem_prepara(ator)
    rotulo = _de_onde(sistema, assunto)
    tabela = planilha.abrir(arquivo)
    nome = Path(arquivo.nome).name[-120:]
    return _por_na_espera(banco, ator, rotulo, nome, tabela, assunto, avisos, ia_id)


def _de_onde(sistema: str, assunto: str | None) -> str:
    rotulo = " ".join((sistema or "").split())[:60]
    if not rotulo:
        raise Invalido("De qual sistema veio este arquivo?", "Ex.: Astrea, ou “planilha da Ana”.")
    if assunto and assunto not in PRINCIPAL:
        raise Invalido(f"Não importo '{assunto}'.", f"Assuntos: {', '.join(PRINCIPAL)}.")
    return rotulo


def receber(
    banco: Path,
    ator: Ator,
    sistema: str,
    assunto: str,
    linhas: list[dict[str, Any]],
    ia_id: str,
    arquivo: str = "",
) -> dict[str, Any]:
    """Os mesmos dados, em lista de campos, de uma IA que leu uma pasta ou outro sistema (R-230).

    O que não cabe é recusado com a linha: cortar um texto calado seria pior."""
    rotulo, tabela = preparar_linhas(ator, sistema, assunto, linhas)
    return _por_na_espera(
        banco,
        ator,
        rotulo,
        arquivo or f"{assunto}, enviado por uma IA",
        tabela,
        assunto,
        ia_id=ia_id,
    )


def preparar_linhas(
    ator: Ator, sistema: str, assunto: str, linhas: list[dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    exigir_socio(ator)
    rotulo = _de_onde(sistema, assunto)
    if not linhas:
        raise Invalido("A lista veio vazia.", "Mande em `linhas` um objeto por item.")
    if len(linhas) > planilha.MAX_LINHAS:
        raise Invalido(f"São mais de {planilha.MAX_LINHAS} linhas.", "Mande em partes.")
    nomes = list(dict.fromkeys(" ".join(str(k).split())[:80] for x in linhas for k in x))
    if not nomes or len(nomes) > planilha.MAX_COLUNAS:
        raise Invalido(f"Use de 1 a {planilha.MAX_COLUNAS} campos por item.")
    tabela = []
    for n, x in enumerate(linhas, 1):
        limpa = {" ".join(str(k).split())[:80]: _celula(y) for k, y in x.items()}
        for campo, valor in limpa.items():
            longo = assunto == "conhecimento"
            if len(valor) > (MAX_CONTEUDO if longo else planilha.MAX_CELULA):
                raise Invalido(
                    f"Linha {n}: “{campo}” é longo demais.",
                    "Divida em dois itens, ou mande um resumo e o link do arquivo.",
                )
        if any(limpa.values()):
            tabela.append([n, [limpa.get(c, "") for c in nomes]])
    if not tabela:
        raise Invalido("As linhas vieram todas vazias.")
    return rotulo, {"colunas": nomes, "linhas": tabela, "avisos": []}


def _celula(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, (list, tuple)):
        return "; ".join(filter(None, map(_celula, valor)))
    if isinstance(valor, dict):
        raise Invalido("Cada campo é um texto, um número ou uma lista.", "Não aninhe objetos.")
    return str(valor).strip()


def _por_na_espera(
    banco: Path,
    ator: Ator,
    rotulo: str,
    arquivo: str,
    tabela: dict[str, Any],
    assunto: str | None,
    avisos: tuple[str, ...] = (),
    ia_id: str | None = None,
) -> dict[str, Any]:
    with db.transacao(banco) as con:
        importacao_id = inserir_em(con, ator, rotulo, arquivo, tabela, assunto, avisos, ia_id)
    conferir_lote(banco, ator, importacao_id)
    return ver(banco, ator, importacao_id)


def inserir_em(
    con: sqlite3.Connection,
    ator: Ator,
    rotulo: str,
    arquivo: str,
    tabela: dict[str, Any],
    assunto: str | None,
    avisos: tuple[str, ...] = (),
    ia_id: str | None = None,
) -> str:
    tabela, das_senhas = _sem_senhas(tabela)
    nomes = tabela["colunas"]
    assunto = assunto or colunas.adivinhar_assunto(nomes, arquivo)
    chave = normalizar(rotulo)
    importacao_id = novo_id("imp")
    limites.exigir_espaco(con)
    antes = con.execute(
        "SELECT mapa, ajustes, assunto FROM importacao WHERE sistema = ? "
        "AND situacao IN ('espera', 'gravada', 'desfeita') ORDER BY criada_em DESC, rowid DESC",
        (chave,),
    ).fetchall()
    mapa = colunas.sugerir(nomes, assunto, [v for _, v in tabela["linhas"]])
    for x in antes:  # o mesmo relatório de novo: vale o que a pessoa já ensinou
        aprendido = json.loads(x["mapa"])
        if x["assunto"] == assunto and set(nomes) & set(aprendido):
            usados = {d for c, d in aprendido.items() if c in nomes and "." in d}
            mapa = {c: aprendido.get(c, GUARDAR if d in usados else d) for c, d in mapa.items()}
            break
    ajustes = json.loads(antes[0]["ajustes"]) if antes else {}
    # quem é o cliente vale só para o arquivo em que foi dito
    for so_deste in ("cliente", "clientes"):
        ajustes.pop(so_deste, None)
    gente = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
    controladoria = [p["id"] for p in gente if p["papel"] == "controladoria" or len(gente) == 1]
    if "controlador" not in ajustes and len(controladoria) == 1:
        ajustes["controlador"] = controladoria[0]
    if "responsavel" not in ajustes and len(gente) == 1:  # quem está só cuida de tudo
        ajustes["responsavel"] = gente[0]["id"]
    con.execute(
        "INSERT INTO importacao (id, sistema, rotulo, arquivo, assunto, colunas, mapa, "
        "ajustes, avisos, criada_por, criada_em, ia_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            importacao_id,
            chave,
            rotulo,
            arquivo,
            assunto,
            json.dumps(nomes, ensure_ascii=False),
            json.dumps(mapa, ensure_ascii=False),
            json.dumps(ajustes, ensure_ascii=False),
            json.dumps([*das_senhas, *avisos, *tabela["avisos"]], ensure_ascii=False),
            ator.pessoa_id,
            agora(),
            ia_id,
        ),
    )
    con.executemany(
        "INSERT INTO importacao_linha (importacao_id, numero, dados) VALUES (?, ?, ?)",
        [(importacao_id, n, json.dumps(v, ensure_ascii=False)) for n, v in tabela["linhas"]],
    )
    return importacao_id


def _sem_senhas(tabela: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Senha de portal aparece em cadastro antigo: não fica nem na área de espera (R-336)."""
    nomes = tabela["colunas"]
    fora = [i for i, c in enumerate(nomes) if colunas.e_segredo(c)]
    if not fora:
        return tabela, []
    fica = [i for i in range(len(nomes)) if i not in fora]
    if not fica:
        raise Invalido("Só vieram senhas, e o Prumo não guarda senha.", regra="R-336")
    quais = ", ".join(f"“{nomes[i]}”" for i in fora)
    return {
        **tabela,
        "colunas": [nomes[i] for i in fica],
        "linhas": [[n, [v[i] for i in fica]] for n, v in tabela["linhas"]],
    }, [f"Não guardei {quais}: senha não entra no Prumo. Use um cofre de senhas."]


def transcrever(banco: Path, ator: Ator, sistema: str, tabela: str) -> dict[str, Any]:
    """O que a IA leu de um print, foto ou página. Passa pelas mesmas conferências (R-125)."""
    if not (tabela or "").strip():
        raise Invalido("Falta a tabela.", "Envie em `tabela`, em CSV, com o cabeçalho na 1ª linha.")
    if _e_lista(tabela):
        return colar(banco, ator, tabela, sistema)
    if len(tabela) > MAX_TRANSCRITO:
        raise Invalido("É muito para transcrever.", "Peça o arquivo pelo link, ou envie em partes.")
    return trazer(
        banco,
        ator,
        sistema or "Planilha",
        planilha.Planilha(TRANSCRITO, io.BytesIO(tabela.encode())),
        avisos=(
            "Lido de imagem ou texto pela IA: confira números, nomes e datas com o original antes "
            "de gravar.",
        ),
    )


def _e_lista(texto: str) -> bool:
    """Só números de processo, um por linha: não há cabeçalho que diga o que é cada coluna."""
    linhas = [x for x in texto.splitlines() if x.strip()]
    com_numero = [x for x in linhas if colunas.CNJ.match(x.strip())]
    return bool(com_numero) and linhas[0] in com_numero and len(com_numero) * 2 > len(linhas)


_SEPARA = re.compile(r"^[\s;,:|\t–—-]+")


def colar(banco: Path, ator: Ator, texto: str, sistema: str = "") -> dict[str, Any]:
    """Uma lista de números de processo, um por linha; ao lado, se quiser, o nome do cliente.

    O diário completa o que já sabe: quem é o cliente, a vara e o advogado (R-214)."""
    exigir_quem_prepara(ator)
    linhas = [(n, x.strip()) for n, x in enumerate(texto.splitlines(), 1) if x.strip()]
    if not linhas:
        raise Invalido("Cole os números dos processos.", "Um por linha.")
    if len(linhas) > MAX_LISTA:
        raise Invalido(f"São mais de {MAX_LISTA} linhas.", "Cole em partes.")
    with db.leitura(banco) as con:
        do_diario = {digitos(x["numero"]): x for x in achados.resolver(con, "")}
        de_quem = {p["oab"]: p["nome"] for p in pessoas.listar(con) if p["oab"]}
    tabela = []
    for n, linha in linhas:
        m = colunas.CNJ.search(linha)
        numero, resto = (m[0], linha[m.end() :]) if m else (linha, "")
        nome = " ".join(_SEPARA.sub("", resto).split())[:200]
        x = do_diario.get(digitos(numero), {})
        orgao = " · ".join(filter(None, (x.get("tribunal"), x.get("orgao"))))
        outros = [de_quem[o] for o in (x.get("oabs") or "").split(";") if o in de_quem]
        dono = de_quem.get(x.get("oab"), "")
        tabela.append(
            [
                n,
                [
                    numero,
                    nome or x.get("cliente") or "",
                    dono,
                    "; ".join(o for o in outros if o != dono),
                    orgao or (contagem.tribunal_do(digitos(numero)) or "" if m else ""),
                    x.get("area") or "",
                    "Sim" if x.get("sigiloso") else "",
                ],
            ]
        )
    nomes = ["Número do processo", "Nome do cliente", "Advogado responsável", "Quem acompanha"]
    nomes += ["Órgão julgador", "Área", "Segredo de justiça"]
    return _por_na_espera(
        banco,
        ator,
        " ".join(sistema.split())[:60] or "Lista de processos",
        LISTA,
        {"colunas": nomes, "linhas": tabela, "avisos": []},
        "processos",
    )


def ver(banco: Path, ator: Ator, importacao_id: str) -> dict[str, Any]:
    """O ensaio compara com o que existe, e cada um só vê o que pode: o que a secretaria preparou se
    confere de novo com os olhos do sócio, e o do sócio não mostra a ela o caso sigiloso (R-514)."""
    exigir_quem_prepara(ator)
    if _ensaiado_por_outro(banco, ator, importacao_id):
        conferir_lote(banco, ator, importacao_id)
    with db.leitura(banco) as con:
        imp = _ler(con, importacao_id, ator=ator)
        mapa = json.loads(imp["mapa"])
        nomes = json.loads(imp["colunas"])
        amostra = [
            json.loads(x["dados"])
            for x in con.execute(
                "SELECT dados FROM importacao_linha WHERE importacao_id = ? "
                "ORDER BY numero LIMIT 40",
                (importacao_id,),
            )
        ]
        equipe = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
        enviou = pessoas.nomes(con).get(imp["ia_id"], "")
        de = "" if imp["criada_por"] == ator.pessoa_id else pessoas.nomes(con)[imp["criada_por"]]
        sugestoes = _sugestoes(con, ator, imp) if imp["arquivo"] == SUGESTOES else []
    destinos = DESTINOS[imp["assunto"]]
    resultado = json.loads(imp["conferencia"] or "{}")
    if ator.papel != "socio" and resultado.get("por") != ator.pessoa_id:
        resultado |= {k: [] for k in COM_NOMES if k in resultado}
    return {
        "id": imp["id"],
        "sistema": imp["rotulo"],
        "arquivo": imp["arquivo"],
        "assunto": imp["assunto"],
        "situacao": imp["situacao"],
        "pode_gravar": ator.papel == "socio",
        "criada_em": imp["criada_em"],
        "gravada_em": imp["gravada_em"],
        "avisos": json.loads(imp["avisos"]),
        "ajustes": {"pessoas": {}, **json.loads(imp["ajustes"])},
        "colunas": [
            {
                "nome": c,
                "destino": mapa.get(c, IGNORAR),
                "rotulo": destinos[mapa[c]].rotulo if mapa.get(c) in destinos else None,
                "exemplos": list(dict.fromkeys(x[i][:60] for x in amostra if x[i]))[:3],
            }
            for i, c in enumerate(nomes)
        ],
        "destinos": {k: d.rotulo for k, d in destinos.items()},
        "assuntos": colunas.ASSUNTOS,
        "da_ia": enviou,
        "de": de,
        "da_lista": imp["arquivo"] == LISTA,
        "sugestoes": sugestoes,
        "equipe": equipe,
        "faltam": resultado.get("faltam", []),
        "resultado": None if resultado.get("faltam") or not resultado else resultado,
    }


def _sugestoes(con: sqlite3.Connection, ator: Ator, imp: sqlite3.Row) -> list[dict[str, Any]]:
    """O lote, processo a processo: o que mudaria e a frase que prova."""
    nomes, destinos, r = json.loads(imp["colunas"]), DESTINOS["processos"], []
    clausula, p = clausula_visivel(ator)
    casos = {
        digitos(x["numero"]): x["caso"]
        for x in con.execute(
            "SELECT json_extract(n.campos_json, '$.numero') AS numero, c.titulo AS caso "
            "FROM nota n JOIN nota c ON c.id = n.caso_id "
            f"WHERE n.tipo = 'processo' AND {clausula}",
            p,
        )
    }
    for n, valores in _linhas(con, imp["id"]):
        linha = dict(zip(nomes, valores, strict=True))
        numero = linha.pop("processo.numero")
        r.append(
            {
                "linha": n,
                "numero": numero,
                "caso": casos.get(digitos(numero), ""),
                "trecho": linha.pop("trecho", ""),
                "campos": [(destinos[k].rotulo, LADOS.get(x, x)) for k, x in linha.items() if x],
            }
        )
    return r


def _recusar(
    con: sqlite3.Connection, ator: Ator, imp: sqlite3.Row, linhas: list[int] | None = None
) -> int:
    """Quem tira uma sugestão diz que ela não serviu: conta para o assento, e o processo só volta
    à fila depois de um tempo (R-493)."""
    tiradas = [x for x in _linhas(con, imp["id"]) if linhas is None or x[0] in linhas]
    clausula, p = clausula_visivel(ator)
    ids = {
        digitos(x["numero"]): x["id"]
        for x in con.execute(
            "SELECT n.id, json_extract(n.campos_json, '$.numero') AS numero FROM nota n "
            f"WHERE n.tipo = 'processo' AND {clausula}",
            p,
        )
    }
    qual = json.loads(imp["colunas"]).index("processo.numero")
    for n, valores in tiradas:
        dito = {
            "ia": imp["ia_id"],
            "processo": ids.get(digitos(valores[qual])),
            "enviada_em": imp["criada_em"],
        }
        caderno.evento(con, ator, RECUSOU, None, None, dito)
        medidas.contar(con, "sugestão: recusada")
        con.execute(
            "DELETE FROM importacao_linha WHERE importacao_id = ? AND numero = ?", (imp["id"], n)
        )
    return len(tiradas)


def ajustar(
    banco: Path,
    ator: Ator,
    importacao_id: str,
    mapa: dict[str, str] | None = None,
    ajustes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Corrige o mapa das colunas, o assunto e quem é quem, e ensaia de novo."""
    exigir_quem_prepara(ator)
    ajustes = dict(ajustes or {})
    with db.transacao(banco) as con:
        imp = _ler(con, importacao_id, "espera", ator)
        if tirar := ajustes.pop("tirar", None):
            if imp["arquivo"] != SUGESTOES or not isinstance(tirar, list):
                raise Invalido("Só dá para tirar linha das sugestões de cadastro.")
            _recusar(con, ator, imp, tirar)
        nomes = json.loads(imp["colunas"])
        assunto = ajustes.pop("assunto", None) or imp["assunto"]
        if assunto not in PRINCIPAL:
            raise Invalido(f"Não importo '{assunto}'.", f"Assuntos: {', '.join(PRINCIPAL)}.")
        atual = json.loads(imp["mapa"])
        if assunto != imp["assunto"]:
            linhas = [v for _, v in _linhas(con, importacao_id)]
            atual = colunas.sugerir(nomes, assunto, linhas)
        for coluna, destino in (mapa or {}).items():
            if coluna not in nomes:
                raise Invalido(f"O arquivo não tem a coluna “{coluna}”.")
            if destino not in (GUARDAR, IGNORAR, *DESTINOS[assunto]):
                raise Invalido(
                    f"'{destino}' não é um destino para {assunto}.",
                    f"Destinos: {', '.join(DESTINOS[assunto])}, guardar ou vazio (deixar de fora).",
                )
            if "." in destino:  # o destino muda de coluna; a antiga vira observação
                for c, d in atual.items():
                    if d == destino and c not in mapa:
                        atual[c] = GUARDAR
            atual[coluna] = destino
        em_uso = Counter(d for d in atual.values() if "." in d)
        for destino, vezes in em_uso.items():
            if vezes > 1:
                raise Invalido(
                    f"Duas colunas estão como “{DESTINOS[assunto][destino].rotulo}”.",
                    "Deixe só uma; a outra pode ficar como observação.",
                )
        novos = json.loads(imp["ajustes"])
        for papel in ("responsavel", "controlador"):
            if papel in ajustes:
                quem = ajustes.pop(papel)
                novos[papel] = pessoas.resolver(con, quem, ator.pessoa_id) if quem else None
        for nome, quem in (ajustes.pop("pessoas", None) or {}).items():
            de_para = novos.setdefault("pessoas", {})
            if quem:
                de_para[nome] = pessoas.resolver(con, quem, ator.pessoa_id)
            else:
                de_para.pop(nome, None)
        if "cliente" in ajustes:
            novos["cliente"] = " ".join(str(ajustes.pop("cliente") or "").split())[:200]
        for numero, nome in (ajustes.pop("clientes", None) or {}).items():
            novos.setdefault("clientes", {})[numero] = " ".join(str(nome or "").split())[:200]
        if ajustes:
            raise Invalido(
                f"Não conheço o ajuste '{next(iter(ajustes))}'.",
                "Ajustes: assunto, responsavel, controlador, pessoas (nome antigo → pessoa), "
                "cliente (de todos os processos sem cliente) e clientes (número → nome).",
            )
        con.execute(
            "UPDATE importacao SET assunto = ?, mapa = ?, ajustes = ?, conferencia = NULL "
            "WHERE id = ?",
            (
                assunto,
                json.dumps(atual, ensure_ascii=False),
                json.dumps(novos, ensure_ascii=False),
                importacao_id,
            ),
        )
    conferir_lote(banco, ator, importacao_id)
    return ver(banco, ator, importacao_id)


def gravar(banco: Path, ator: Ator, importacao_id: str) -> dict[str, Any]:
    """Grava o que foi conferido. Se o resultado não seria o mesmo, confere de novo e pede o ok."""
    exigir_socio(ator)
    try:
        with db.transacao(banco) as con:
            imp = _ler(con, importacao_id, "espera")
            visto = json.loads(imp["conferencia"] or "{}")
            if not visto or visto.get("faltam"):
                raise Invalido("Ainda falta definir algo antes de gravar.", "Veja a conferência.")
            if not visto["entram"]:
                raise Invalido("Nenhuma linha entraria.", "Veja os motivos na conferência.")
            carga = _Carga(con, ator, imp)
            r = carga.rodar(_linhas(con, importacao_id))
            if any(r[k] != visto[k] for k in ("tipos", "entram", "fora", "total_diferencas")):
                raise _Mudou
            con.execute(
                "UPDATE importacao SET situacao = 'gravada', gravada_em = ?, conferencia = ?, "
                "ajustes = json_remove(ajustes, '$.cliente', '$.clientes') WHERE id = ?",
                (agora(), json.dumps(r, ensure_ascii=False), importacao_id),
            )
            # dado pessoal não fica sobrando na área de espera
            con.executemany(
                "DELETE FROM importacao_linha WHERE importacao_id = ? AND numero = ?",
                [(importacao_id, n) for n in (*carga.entraram, *carga.repetidas)],
            )
            if imp["arquivo"] == SUGESTOES:
                for _ in range(r["entram"]):
                    medidas.contar(con, "sugestão: aceita")
            caderno.evento(con, ator, "importou_arquivo", None, depois=_do_evento(imp, r))
            ligadas = chegou.ligar_ao_processo(con, ator)
    except _Mudou:
        conferir_lote(banco, ator, importacao_id)
        raise Conflito(
            "O Prumo mudou desde a conferência, e o resultado não seria o que você viu.",
            "Nada foi gravado. Já conferi de novo: veja os números e confirme outra vez.",
            regra="R-115",
        ) from None
    mensagem = f"Pronto: {dizer_tipos(r)}."
    if ligadas:
        mensagem += (
            f" {conta(ligadas, 'publicação que esperava', 'publicações que esperavam')} destino já "
            f"{'está' if ligadas == 1 else 'estão'} no caso certo."
        )
    return {**ver(banco, ator, importacao_id), "mensagem": mensagem}


def _sem_duvida(situacao: str, r: dict[str, Any]) -> bool:
    """Nada falta, nada fica de fora e nada contraria o que alguém escreveu aqui."""
    return bool(
        situacao == "espera"
        and r.get("entram")
        and not r.get("faltam")
        and not r.get("fora")
        and not r.get("total_diferencas")
        and not r.get("alertas")
    )


def gravar_prontos(banco: Path, ator: Ator) -> dict[str, Any]:
    """De uma vez, só o que não tem dúvida nenhuma. O resto continua esperando (R-362)."""
    exigir_socio(ator)
    prontos = [x["id"] for x in reversed(listar(banco, ator)) if x["pronto"]]
    feitos, ficaram = 0, 0
    for i in prontos:  # do mais antigo ao mais novo: o cliente entra antes do processo dele
        try:
            gravar(banco, ator, i)
            feitos += 1
        except (Conflito, Invalido):  # mudou com o que acabou de entrar: a pessoa olha
            ficaram += 1
    mensagem = f"Pronto: {feitos} {'envio gravado' if feitos == 1 else 'envios gravados'}."
    if ficaram:
        mensagem += f" {ficaram} mudaram com isso e continuam esperando você conferir."
    return {"mensagem": mensagem, "gravados": feitos, "ficaram": ficaram}


class _Mudou(Exception):
    pass


def _do_evento(imp: sqlite3.Row, r: dict[str, Any]) -> dict[str, Any]:
    return {"importacao": imp["id"], "sistema": imp["rotulo"], "tipos": r["tipos"]}


PLURAL = {
    "cliente": ("cliente novo", "clientes novos"),
    "caso": ("caso novo", "casos novos"),
    "processo": ("processo novo", "processos novos"),
    "prazo": ("prazo novo", "prazos novos"),
    "tarefa": ("prazo interno novo", "prazos internos novos"),
    "compromisso": ("compromisso novo", "compromissos novos"),
    "conhecimento": ("item de conhecimento novo", "itens de conhecimento novos"),
    "feriado": ("feriado novo", "feriados novos"),
}


def dizer_tipos(r: dict[str, Any]) -> str:
    partes = [
        f"{n['novos']} {PLURAL[tipo][n['novos'] != 1]}"
        for tipo, n in r["tipos"].items()
        if n["novos"]
    ]
    if mudam := sum(n["mudam"] for n in r["tipos"].values()):
        partes.append(f"{mudam} {'item atualizado' if mudam == 1 else 'itens atualizados'}")
    return ", ".join(partes) or "nada mudou, os dois sistemas estão iguais"


def desfazer(banco: Path, ator: Ator, importacao_id: str) -> dict[str, Any]:
    """Arquiva o que a importação criou e devolve o que ela mudou.

    O que alguém já usou ou alterou no Prumo fica, com o que depende disso: trabalho não se perde.
    """
    exigir_socio(ator)
    ficou: list[str] = []
    voltou = 0
    with db.transacao(banco) as con:
        imp = _ler(con, importacao_id, "gravada")
        chegou.soltar_do_processo(con, importacao_id)
        for item in con.execute(
            "SELECT * FROM importacao_item WHERE importacao_id = ? ORDER BY id DESC",
            (importacao_id,),
        ).fetchall():
            nota = con.execute(
                "SELECT * FROM nota WHERE id = ? AND arquivada = 0", (item["nota_id"],)
            ).fetchone()
            if not nota:
                continue
            citada = (
                item["criou"]
                and con.execute(
                    "SELECT 1 FROM vinculo v JOIN nota n ON n.id = v.origem_id "
                    "WHERE v.destino_id = ? AND n.arquivada = 0 LIMIT 1",
                    (nota["id"],),
                ).fetchone()
            )
            if nota["versao"] != item["versao"] or citada:
                ficou.append(nota["titulo"])
                continue
            _voltar(con, ator, imp, item, nota)
            voltou += 1
        con.execute(
            "UPDATE importacao SET situacao = 'desfeita' WHERE id = ?",
            (importacao_id,),
        )
        con.execute("DELETE FROM importacao_linha WHERE importacao_id = ?", (importacao_id,))
        caderno.evento(
            con, ator, "desfez_importacao", None, depois={"importacao": imp["id"], "voltou": voltou}
        )
    mensagem = f"Desfeito: {voltou} {'item voltou' if voltou == 1 else 'itens voltaram'} atrás."
    if ficou:
        mensagem += f" {len(ficou)} já em uso no Prumo {'ficou' if len(ficou) == 1 else 'ficaram'}."
    return {
        "id": importacao_id,
        "situacao": "desfeita",
        "voltaram": voltou,
        "ficaram": len(ficou),
        "ficaram_exemplos": ficou[:MAX_EXEMPLOS],
        "mensagem": mensagem,
    }


def _voltar(
    con: sqlite3.Connection, ator: Ator, imp: sqlite3.Row, item: sqlite3.Row, nota: sqlite3.Row
) -> None:
    chave = (imp["sistema"], nota["id"])
    if item["criou"]:
        con.execute(
            "UPDATE nota SET arquivada = 1, atualizada_em = ? WHERE id = ?", (agora(), nota["id"])
        )
        con.execute("DELETE FROM nota_externa WHERE sistema = ? AND nota_id = ?", chave)
        caderno.evento(con, ator, "arquivou", nota["id"], depois={"importacao": imp["id"]})
        return
    caderno.aplicar_mudanca(
        con,
        ator,
        nota,
        json.loads(item["antes"]),
        liberar=tuple(catalogo.tipo(nota["tipo"]).protegidos),
        acao="desfez_importacao",
        avisar=nota["tipo"] == "compromisso",
    )
    if item["veio_antes"]:
        x = json.loads(item["veio_antes"])
        con.execute(
            "UPDATE nota_externa SET externo = ?, campos = ? WHERE sistema = ? AND nota_id = ?",
            (x["externo"], x["campos"], *chave),
        )
    else:
        con.execute("DELETE FROM nota_externa WHERE sistema = ? AND nota_id = ?", chave)


def descartar(banco: Path, ator: Ator, importacao_id: str) -> dict[str, Any]:
    """Apaga da área de espera um arquivo que não vai ser usado."""
    exigir_quem_prepara(ator)
    with db.transacao(banco) as con:
        imp = _ler(con, importacao_id, "espera", ator)
        if imp["arquivo"] == SUGESTOES:
            _recusar(con, ator, imp)
        con.execute("DELETE FROM importacao_linha WHERE importacao_id = ?", (importacao_id,))
        con.execute(
            "UPDATE importacao SET situacao = 'descartada', conferencia = NULL WHERE id = ?",
            (importacao_id,),
        )
    return {
        "id": importacao_id,
        "situacao": "descartada",
        "mensagem": "Arquivo descartado. Nada entrou no Prumo.",
    }


def a_sumir(con: sqlite3.Connection) -> list[str]:
    """Antes de a faxina levar o que ninguém gravou, a casa fica sabendo (R-371)."""
    agora_ = datetime.fromisoformat(agora())
    r = []
    for x in con.execute(
        "SELECT rotulo, criada_em FROM importacao WHERE situacao = 'espera' AND criada_em < ? "
        "ORDER BY criada_em",
        ((agora_ - limites.ESPERA + limites.AVISO).isoformat(timespec="seconds"),),
    ):
        faltam = max(1, (datetime.fromisoformat(x["criada_em"]) + limites.ESPERA - agora_).days)
        r.append(
            f"O que veio de {x['rotulo']} ainda não foi gravado e sai do Prumo em "
            f"{faltam} {'dia' if faltam == 1 else 'dias'}. Ainda quer? Abra “Trazer ou levar "
            "dados”."
        )
    return r


def listar(banco: Path, ator: Ator) -> list[dict[str, Any]]:
    exigir_quem_prepara(ator)
    with db.leitura(banco) as con:
        linhas = con.execute(
            "SELECT id, rotulo, arquivo, assunto, situacao, criada_em, conferencia, ia_id, "
            "criada_por FROM importacao WHERE situacao != 'descartada' "
            "AND (:todas OR criada_por = :eu) ORDER BY criada_em DESC, rowid DESC LIMIT 30",
            {"todas": ator.papel == "socio", "eu": ator.pessoa_id},
        ).fetchall()
        quem = pessoas.nomes(con)
    itens = []
    for x in linhas:
        r = json.loads(x["conferencia"] or "{}")
        itens.append(
            {
                "id": x["id"],
                "sistema": x["rotulo"],
                "arquivo": x["arquivo"],
                "assunto": x["assunto"],
                "situacao": x["situacao"],
                "criada_em": x["criada_em"],
                "linhas": r.get("linhas"),
                "entram": r.get("entram"),
                "fora": r.get("fora"),
                "da_ia": quem.get(x["ia_id"], ""),
                "de": "" if x["criada_por"] == ator.pessoa_id else quem.get(x["criada_por"], ""),
                "pronto": _sem_duvida(x["situacao"], r),
            }
        )
    return itens
