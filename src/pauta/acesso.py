"""Quem é a pessoa, o que ela vê e o que pode registrar.

A IA usa o token da pessoa e vê exatamente o que a pessoa vê (R-41). As regras de
visibilidade (R-40) viram uma cláusula SQL aplicada em toda leitura: busca, leitura, vínculos,
contagens e histórico.
"""

from dataclasses import dataclass

from pauta.erros import SemPermissao

PAPEIS = ("socio", "advogado", "controladoria", "secretaria", "estagiario", "agente")
VIAS = ("ia", "tela", "api", "cli", "extensao", "link")

TODOS = "*"

# Tipos que cada papel pode registrar e atualizar.
PODE_ESCREVER: dict[str, frozenset[str] | str] = {
    "socio": TODOS,
    "advogado": TODOS,
    "controladoria": frozenset(
        {
            "publicacao",
            "chegada",
            "feriado",
            "termo",
            "ferramenta",
            "documento",
            "noticia",
            "contrato",
            "prazo",
            "compromisso",
            "tarefa",
            "processo",
            "nota",
            "comentario",
            "pedido",
            "passagem",
            "ausencia",
        }
    ),
    "secretaria": frozenset(
        {
            "chegada",
            "feriado",
            "termo",
            "ferramenta",
            "cliente",
            "lead",
            "parte",
            "parceiro",
            "compromisso",
            "tarefa",
            "nota",
            "noticia",
            "contrato",
            "comentario",
            "pedido",
            "documento",
            "passagem",
            "ausencia",
        }
    ),
    "estagiario": frozenset(
        {
            "chegada",
            "tarefa",
            "nota",
            "comentario",
            "conhecimento",
            "ferramenta",
            "documento",
            "noticia",
            "contrato",
            "pedido",
            "passagem",
            "ausencia",
        }
    ),
    "agente": frozenset(
        {
            "nota",
            "conhecimento",
            "tarefa",
            "comentario",
            "documento",
            "chegada",
            "noticia",
            "contrato",
        }
    ),
}

# Notas sem caso que o estagiário pode ver (ele só vê os casos em que foi incluído).
SEM_CASO_ESTAGIARIO = ("conhecimento", "nota", "comentario", "feriado", "termo", "ferramenta")


@dataclass(frozen=True)
class Ator:
    pessoa_id: str
    nome: str
    papel: str
    escopo: str = "total"  # total | leitura
    via: str = "ia"

    @property
    def rotulo(self) -> str:
        return f"{self.nome}, via {self.via}"


def pode_escrever(ator: Ator, tipo: str) -> bool:
    if ator.escopo != "total":
        return False
    permitidos = PODE_ESCREVER.get(ator.papel, frozenset())
    return permitidos == TODOS or tipo in permitidos


def exigir_escrita(ator: Ator, tipo: str) -> None:
    if ator.escopo != "total":
        raise SemPermissao(
            "Esta conexão é só de leitura.",
            "Peça ao sócio um token com escopo total, se precisar registrar ou alterar.",
        )
    if not pode_escrever(ator, tipo):
        permitidos = PODE_ESCREVER.get(ator.papel, frozenset())
        lista = ", ".join(sorted(permitidos)) if permitidos != TODOS else "todos"
        raise SemPermissao(
            f"O papel {ator.papel} não registra nem altera {tipo}.",
            f"Tipos que este papel pode registrar: {lista}. Para {tipo}, peça a quem tem o "
            "papel adequado (use `equipe` para ver quem é quem).",
        )


# Caso visível para quem não é sócio: não sigiloso, ou a pessoa é responsável ou participante.
_CASO_ABERTO_A_MIM = """EXISTS (
    SELECT 1 FROM nota c WHERE c.id = {a}.caso_id AND (
        c.sigiloso = 0
        OR json_extract(c.campos_json, '$.responsavel') = :eu
        OR EXISTS (SELECT 1 FROM participante p WHERE p.caso_id = c.id AND p.pessoa_id = :eu)
    ))"""

_CASO_MEU = """EXISTS (
    SELECT 1 FROM nota c WHERE c.id = {a}.caso_id AND (
        json_extract(c.campos_json, '$.responsavel') = :eu
        OR EXISTS (SELECT 1 FROM participante p WHERE p.caso_id = c.id AND p.pessoa_id = :eu)
    ))"""

_SEM_SIGILO = (
    "({a}.caso_id IS NULL OR "
    "EXISTS (SELECT 1 FROM nota c WHERE c.id = {a}.caso_id AND c.sigiloso = 0))"
)

# Uma IA que trabalha sozinha vê o que as tarefas abertas dela pedem, e nada além (R-135). O
# acesso nasce com a tarefa e acaba quando uma pessoa aprova a entrega.
_TAREFAS_DA_IA = """FROM nota t WHERE t.tipo = 'tarefa' AND t.arquivada = 0
    AND json_extract(t.campos_json, '$.quem') = :eu
    AND json_extract(t.campos_json, '$.situacao') != 'feito'"""

_DA_IA = f"""({{a}}.tipo = 'tarefa' AND json_extract({{a}}.campos_json, '$.quem') = :eu
    OR {{a}}.caso_id IN (SELECT t.caso_id {_TAREFAS_DA_IA})
    OR {{a}}.id IN (SELECT json_extract(t.campos_json, '$.origem') {_TAREFAS_DA_IA})
    OR ({{a}}.tipo = 'cliente' AND {{a}}.id IN (
        SELECT json_extract(c.campos_json, '$.cliente') FROM nota c
        WHERE c.id IN (SELECT t.caso_id {_TAREFAS_DA_IA})))
    OR ({{a}}.tipo IN ('documento', 'comentario') AND coalesce(
        json_extract({{a}}.campos_json, '$.trabalho'), json_extract({{a}}.campos_json, '$.sobre')
        ) IN (SELECT t.id {_TAREFAS_DA_IA}))
    OR ({{a}}.caso_id IS NULL AND {{a}}.tipo IN ('conhecimento', 'feriado', 'termo'))
    OR (EXISTS (SELECT 1 FROM ia WHERE ia.pessoa_id = :eu AND ia.triagem = 1) AND (
        {{a}}.tipo IN ('caso', 'cliente', 'processo', 'contrato')
        OR ({{a}}.tipo IN ('publicacao', 'chegada') AND coalesce(
            json_extract({{a}}.campos_json, '$.destino'),
            json_extract({{a}}.campos_json, '$.situacao')) = 'nova'))))"""


def clausula_visivel(ator: Ator, a: str = "n") -> tuple[str, dict[str, str]]:
    """Cláusula SQL (com parâmetro :eu) que filtra as notas que o ator pode ver (R-40, R-41)."""
    if ator.papel == "socio":
        regra_caso = "1"
    elif ator.papel == "agente":
        regra_caso = f"({_SEM_SIGILO.format(a=a)} AND {_DA_IA.format(a=a)})"
    elif ator.papel == "estagiario":
        sem_caso = ", ".join(f"'{t}'" for t in SEM_CASO_ESTAGIARIO)
        # sem caso, vê também o que é dirigido a ele: tarefa, pedido, compromisso
        para_mim = ", ".join(
            f"json_extract({a}.campos_json, '$.{c}')" for c in ("quem", "para", "dono")
        )
        regra_caso = (
            f"(({a}.caso_id IS NULL AND ({a}.tipo IN ({sem_caso}) OR :eu IN ({para_mim}))) "
            f"OR {_CASO_MEU.format(a=a)})"
        )
    else:
        regra_caso = f"({a}.caso_id IS NULL OR {_CASO_ABERTO_A_MIM.format(a=a)})"
    sql = (
        f"({a}.arquivada = 0 AND ({a}.dono_id = :eu OR "
        f"({a}.visibilidade = 'escritorio' AND {regra_caso})))"
    )
    return sql, {"eu": ator.pessoa_id}
