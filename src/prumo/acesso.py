"""Quem é a pessoa, o que ela vê e o que pode registrar.

A IA usa o token da pessoa e vê exatamente o que a pessoa vê (R-41). As regras de
visibilidade (R-40) viram uma cláusula SQL aplicada em toda leitura: busca, leitura, vínculos,
contagens e histórico.
"""

from dataclasses import dataclass
from datetime import date

from prumo.erros import SemPermissao
from prumo.relogio import hoje

PAPEIS = ("socio", "advogado", "controladoria", "secretaria", "estagiario", "agente")
VIAS_DA_IA = ("ia", "api")
VIAS = ("ia", "tela", "api", "cli", "extensao", "link")

TODOS = "*"

# Tipos que cada papel pode registrar e atualizar.
PODE_ESCREVER: dict[str, frozenset[str] | str] = {
    "socio": TODOS,
    "advogado": TODOS,
    "controladoria": frozenset(
        {
            "pendencia",
            "publicacao",
            "chegada",
            "feriado",
            "termo",
            "orientacao",
            "ferramenta",
            "documento",
            "noticia",
            "prazo",
            "compromisso",
            "tarefa",
            "processo",
            "risco",
            "nota",
            "comentario",
            "pedido",
            "passagem",
            "ausencia",
        }
    ),
    "secretaria": frozenset(
        {
            "pendencia",
            "chegada",
            "feriado",
            "termo",
            "ferramenta",
            "cliente",
            "contato",
            "compromisso",
            "tarefa",
            "nota",
            "noticia",
            "comentario",
            "pedido",
            "documento",
            "passagem",
            "ausencia",
            "orientacao",  # só como sugestão de receita (R-266)
        }
    ),
    "estagiario": frozenset(
        {
            "pendencia",
            "chegada",
            "tarefa",
            "nota",
            "comentario",
            "conhecimento",
            "ferramenta",
            "documento",
            "noticia",
            "pedido",
            "passagem",
            "ausencia",
            "orientacao",  # só como sugestão de receita (R-266)
        }
    ),
    "agente": frozenset(
        {
            "pendencia",
            "nota",
            "conhecimento",
            "tarefa",
            "comentario",
            "documento",
            "chegada",
            "noticia",
            "risco",  # sugere; quem confirma é o advogado do caso (R-326)
        }
    ),
}

# O que a conexão que só prepara registra (R-271). Fora: prazo, pedido, ausência, caso e regra da
# casa, que decidem data, falam por alguém ou abrem acesso.
PREPARA = frozenset(PODE_ESCREVER["agente"]) | {
    "publicacao",
    "cliente",
    "contato",
    "processo",
    "compromisso",
    "passagem",
}

# Do mais solto ao mais preso: uma conexão nunca sai mais solta do que o convite.
NIVEIS = ("total", "prepara", "leitura")

# Notas sem caso que o estagiário pode ver (ele só vê os casos em que foi incluído).
SEM_CASO_ESTAGIARIO = (
    "conhecimento",
    "organizacao",
    "orientacao",
    "nota",
    "feriado",
    "termo",
    "ferramenta",
)


@dataclass(frozen=True)
class Ator:
    pessoa_id: str
    nome: str
    papel: str
    escopo: str = "total"  # total | prepara | leitura (R-271)
    via: str = "ia"
    agente: str = ""  # qual IA ou programa: a mesma pessoa pode ter mais de um (R-197)

    @property
    def sozinha(self) -> bool:
        """IA que trabalha sem ninguém olhando: deixa pronto, e uma pessoa decide."""
        return self.papel == "agente" or self.escopo == "prepara"

    @property
    def rotulo(self) -> str:
        return f"{self.nome}, via {por_onde(self.via, self.agente)}"


def confirmou(ator: Ator, veio: bool | str, codigo: str) -> bool:
    """Na tela, o botão é o ok de quem leu. A IA precisa do código que a prévia trouxe (R-437)."""
    if ator.via not in VIAS_DA_IA:
        return veio is True
    return str(veio).strip().upper() == codigo


def por_onde(via: str, agente: str | None) -> str:
    """ "ia (Claude (claude.ai))" lê mal: o nome do programa basta quando há um."""
    return f"{via} · {agente}" if agente else via


def pode_escrever(ator: Ator, tipo: str) -> bool:
    if ator.escopo != "total" and not (ator.escopo == "prepara" and tipo in PREPARA):
        return False
    permitidos = PODE_ESCREVER.get(ator.papel, frozenset())
    return permitidos == TODOS or tipo in permitidos


def exigir_decisao(ator: Ator) -> None:
    """O ato é da pessoa: só a conexão que faz o que ela manda passa (R-271)."""
    if ator.escopo == "prepara":
        raise SemPermissao(
            "Esta conexão só prepara: decidir é com a pessoa.",
            "Deixe pronto e diga a ela o que falta. Ela decide pela IA com que conversa ou pelo "
            "link que chega no e-mail da manhã.",
            regra="R-271",
        )
    if ator.escopo != "total":
        raise SemPermissao(
            "Esta conexão é só de leitura.",
            "Para registrar ou decidir, a pessoa liga a IA de novo com um convite do sócio.",
            regra="R-271",
        )


def exigir_escrita(ator: Ator, tipo: str) -> None:
    if ator.escopo != "total" and not (ator.escopo == "prepara" and tipo in PREPARA):
        exigir_decisao(ator)
    if not pode_escrever(ator, tipo):
        permitidos = PODE_ESCREVER.get(ator.papel, frozenset())
        lista = ", ".join(sorted(permitidos)) if permitidos != TODOS else "todos"
        raise SemPermissao(
            f"O papel {ator.papel} não registra nem altera {tipo}.",
            f"Tipos que este papel pode registrar: {lista}. Para {tipo}, peça a quem tem o "
            "papel adequado (use `equipe` para ver quem é quem).",
        )


# Está na equipe do caso `c`: responde por ele ou foi incluído.
_NA_EQUIPE = """(c.responsavel = :eu
    OR EXISTS (SELECT 1 FROM participante p WHERE p.caso_id = c.id AND p.pessoa_id = :eu))"""

_CASO_MEU = f"EXISTS (SELECT 1 FROM politica_acesso c WHERE c.id = {{a}}.caso_id AND {_NA_EQUIPE})"

_RESPONDO = """EXISTS (SELECT 1 FROM politica_acesso r WHERE r.id = {a}.caso_id
    AND r.responsavel = :eu)"""

# Controladoria: todo caso não sigiloso, porque cuida dos prazos de todos.
_CASO_ABERTO = f"""EXISTS (SELECT 1 FROM politica_acesso c WHERE c.id = {{a}}.caso_id
    AND (c.sigiloso = 0 OR {_NA_EQUIPE}))"""

# ---- advogado e secretaria: só os casos em que estão, a menos que um sócio abra (R-190)

# O que não é de um cliente nem de um caso: serve a todos.
DA_CASA = (
    "conhecimento",
    "organizacao",
    "orientacao",
    "nota",
    "feriado",
    "termo",
    "ferramenta",
    "ausencia",
)
# perito e correspondente servem a todos; a parte contrária, a quem vê o caso dela (R-259)
CONTATO_DA_CASA = ("correspondente", "perito", "assistente_tecnico")
PODEM_VER_TUDO = ("advogado", "secretaria")

_VE_TUDO = "(SELECT ve_tudo FROM pessoa WHERE id = :eu) = 1"

# Quem cobre uma ausência vê os casos não sigilosos de quem está fora, só naqueles dias (R-192).
_QUEM_COBRO = """(SELECT json_extract(f.campos_json, '$.pessoa') FROM nota f
    WHERE f.tipo = 'ausencia' AND f.arquivada = 0
    AND json_extract(f.campos_json, '$.cobre') = :eu
    AND '{dia}' BETWEEN json_extract(f.campos_json, '$.inicio')
        AND json_extract(f.campos_json, '$.fim'))"""

_CASO_C = f"""({_NA_EQUIPE} OR (c.sigiloso = 0 AND ({_VE_TUDO}
    OR c.controlador = :eu
    OR c.responsavel IN {_QUEM_COBRO}
    OR EXISTS (SELECT 1 FROM participante p WHERE p.caso_id = c.id
        AND p.pessoa_id IN {_QUEM_COBRO}))))"""


def _e_comigo(a: str) -> str:
    """A nota `a` é dirigida à pessoa, ou a quem ela está cobrindo."""
    campos = [
        f"json_extract({a}.campos_json, '$.{c}')"
        for c in ("quem", "para", "dono", "responsavel", "revisor", "de")
    ]
    cobertos = " OR ".join(f"{c} IN {_QUEM_COBRO}" for c in campos[:4])
    return f"(:eu IN ({', '.join(campos)}) OR {cobertos})"


def _cliente(k: str) -> str:
    """O cliente `k` é meu, ou está num caso que vejo, ou num trabalho que é meu."""
    return f"""({k}.arquivada = 0 AND ({k}.dono_id = :eu OR ({k}.visibilidade = 'escritorio' AND (
        {_e_comigo(k)} OR EXISTS (
            SELECT 1 FROM vinculo v JOIN nota origem ON origem.id = v.origem_id
            LEFT JOIN politica_acesso c ON c.id = origem.id
            WHERE v.destino_id = {k}.id AND v.rotulo = 'cliente' AND origem.arquivada = 0
            AND ((origem.tipo = 'caso' AND c.id IS NOT NULL AND {_CASO_C})
                OR (origem.tipo = 'tarefa' AND {_e_comigo("origem")})))))))"""


def _sem_caso(a: str) -> str:
    """O que vejo entre as notas sem caso: da casa, dirigidas a mim ou de cliente meu."""
    da_casa = ", ".join(f"'{t}'" for t in DA_CASA)
    externos = ", ".join(f"'{p}'" for p in CONTATO_DA_CASA)
    return f"""({a}.tipo IN ({da_casa})
        OR ({a}.tipo = 'contato' AND json_extract({a}.campos_json, '$.papel') IN ({externos}))
        OR {_e_comigo(a)}
        OR ({a}.tipo = 'cliente' AND {_cliente(a)})
        OR EXISTS (SELECT 1 FROM nota k WHERE k.tipo = 'cliente' AND {_cliente("k")}
            AND k.id = json_extract({a}.campos_json, '$.cliente')))"""


# A pergunta sobre vários itens soltos só vai a quem ela é dirigida: quem vê um pode não ver outro.
# Fora de caso, mais três: a conversa e o arquivo seguem aquilo de que tratam; a publicação achada
# pela minha OAB é minha; a secretaria recebe o que chega.
_SOLTA = f"""({_sem_caso("{a}")}
    OR ({{a}}.tipo IN ('comentario', 'documento', 'chegada', 'pendencia')
        AND json_extract({{a}}.campos_json, '$.tambem') IS NULL AND EXISTS (SELECT 1 FROM nota s
        WHERE s.id = coalesce(json_extract({{a}}.campos_json, '$.sobre'),
            json_extract({{a}}.campos_json, '$.trabalho'))
        AND s.caso_id IS NULL AND s.arquivada = 0
        AND (s.dono_id = :eu OR (s.visibilidade = 'escritorio' AND {_sem_caso("s")}))))
    OR ({{a}}.tipo = 'contato' AND EXISTS (SELECT 1 FROM vinculo v JOIN nota x
        ON x.id IN (v.origem_id, v.destino_id) JOIN politica_acesso c ON c.id = x.caso_id
        WHERE {{a}}.id IN (v.origem_id, v.destino_id) AND {_CASO_C}))
    OR ({{a}}.tipo = 'publicacao' AND instr(
        json_extract({{a}}.campos_json, '$.achada_por') || ' ',
        'OAB ' || (SELECT oab FROM pessoa WHERE id = :eu) || ' ') > 0)
    OR ({{a}}.tipo = 'chegada' AND EXISTS (SELECT 1 FROM politica_acesso c
        WHERE c.id = json_extract({{a}}.campos_json, '$.caso_sugerido') AND {_CASO_C}))
    OR ({{a}}.tipo = 'chegada'
        AND (SELECT papel FROM pessoa WHERE id = :eu) = 'secretaria'))"""

# Tese e modelo servem a todos, mesmo nascidos num caso que a pessoa não vê; do sigiloso, não.
_TESE = """({a}.tipo = 'conhecimento' AND EXISTS (
    SELECT 1 FROM politica_acesso c WHERE c.id = {a}.caso_id AND c.sigiloso = 0))"""

_SO_OS_MEUS = f"""(({{a}}.caso_id IS NULL AND ({_VE_TUDO} OR {_SOLTA}))
    OR EXISTS (SELECT 1 FROM politica_acesso c WHERE c.id = {{a}}.caso_id AND {_CASO_C})
    OR {_TESE})"""

_SEM_SIGILO = (
    "({a}.caso_id IS NULL OR "
    "EXISTS (SELECT 1 FROM politica_acesso c WHERE c.id = {a}.caso_id AND c.sigiloso = 0))"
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
    OR ({{a}}.tipo IN ('documento', 'comentario', 'pendencia') AND coalesce(
        json_extract({{a}}.campos_json, '$.trabalho'), json_extract({{a}}.campos_json, '$.sobre')
        ) IN (SELECT t.id {_TAREFAS_DA_IA}))
    OR ({{a}}.caso_id IS NULL AND {{a}}.tipo IN (
        'conhecimento', 'organizacao', 'orientacao', 'feriado', 'termo')
        AND coalesce(json_extract({{a}}.campos_json, '$.situacao'), '') <> 'sugestao')
    OR (EXISTS (SELECT 1 FROM ia WHERE ia.pessoa_id = :eu AND ia.triagem = 1) AND (
        {{a}}.tipo IN ('caso', 'cliente', 'processo')
        OR ({{a}}.tipo IN ('publicacao', 'chegada') AND coalesce(
            json_extract({{a}}.campos_json, '$.destino'),
            json_extract({{a}}.campos_json, '$.situacao')) = 'nova')
        OR ({{a}}.tipo = 'pendencia' AND EXISTS (SELECT 1 FROM nota s
            WHERE s.id = json_extract({{a}}.campos_json, '$.sobre')
            AND s.tipo IN ('publicacao', 'chegada'))))))"""


# O nome do cliente cujos casos são todos sigilosos já é o segredo: só quem está neles o vê (R-450).
_SO_SIGILOSO = f"""({{a}}.tipo = 'cliente' AND EXISTS (SELECT 1 FROM vinculo v JOIN nota assunto
    ON assunto.id = v.origem_id LEFT JOIN politica_acesso c ON c.id=assunto.id
    WHERE v.destino_id = {{a}}.id AND v.rotulo = 'cliente'
        AND assunto.tipo = 'caso' AND (c.id IS NULL OR (c.sigiloso = 1 AND NOT {_NA_EQUIPE})))
    AND NOT EXISTS (SELECT 1 FROM vinculo v JOIN nota assunto
    ON assunto.id = v.origem_id LEFT JOIN politica_acesso c ON c.id=assunto.id
    WHERE v.destino_id = {{a}}.id AND v.rotulo = 'cliente'
        AND assunto.tipo = 'caso' AND (c.sigiloso = 0 OR {_NA_EQUIPE})))"""


def sem_sigilo(a: str = "n") -> str:
    """Cláusula SQL: a nota não é de caso sigiloso, para quem quer que leia."""
    return _SEM_SIGILO.format(a=a)


def clausula_visivel(
    ator: Ator, a: str = "n", dia: date | None = None, tirada: bool = False
) -> tuple[str, dict[str, str]]:
    """Cláusula SQL (com parâmetro :eu) que filtra as notas que o ator pode ver (R-40, R-41).

    `dia`: em que dia, porque a cobertura de uma ausência só vale no período. Padrão: hoje.
    `tirada`: em vez das que estão à vista, as que alguém tirou (R-385)."""
    if ator.papel == "socio":
        regra_caso = "1"
    elif ator.papel == "agente":
        regra_caso = f"({_SEM_SIGILO.format(a=a)} AND {_DA_IA.format(a=a)})"
    elif ator.papel == "estagiario":
        sem_caso = ", ".join(f"'{t}'" for t in SEM_CASO_ESTAGIARIO)

        # sem caso, vê também o que é dirigido a ele: tarefa, pedido, compromisso
        def solta(x: str) -> str:
            para_mim = ", ".join(
                f"json_extract({x}.campos_json, '$.{c}')" for c in ("quem", "para", "dono")
            )
            return f"({x}.caso_id IS NULL AND ({x}.tipo IN ({sem_caso}) OR :eu IN ({para_mim})))"

        # o comentário segue a nota comentada: o que se diz de um cliente não é para todos
        regra_caso = (
            f"({solta(a)} OR ({a}.tipo IN ('comentario', 'documento', 'chegada', 'pendencia') "
            f"AND json_extract({a}.campos_json, '$.tambem') IS NULL "
            f"AND {a}.caso_id IS NULL AND EXISTS (SELECT 1 FROM nota s WHERE s.id = "
            f"json_extract({a}.campos_json, '$.sobre') "
            f"AND (s.dono_id = :eu OR (s.visibilidade = 'escritorio' AND {solta('s')})))) "
            f"OR {_CASO_MEU.format(a=a)} OR {_TESE.format(a=a)})"
        )
    elif ator.papel == "controladoria":
        regra_caso = f"({a}.caso_id IS NULL OR {_CASO_ABERTO.format(a=a)})"
    else:
        regra_caso = _SO_OS_MEUS.format(a=a, dia=(dia or hoje()).isoformat())
    if ator.papel == "advogado" and not tirada:
        # Só entradas comuns ainda sem vínculo. Casos continuam sob a política normal.
        regra_caso = f"""({regra_caso} OR ({a}.tipo='publicacao' AND {a}.caso_id IS NULL
            AND {a}.sigiloso=0 AND json_extract({a}.campos_json,'$.destino')='nova'
            AND json_extract({a}.campos_json,'$.caso_sugerido') IS NULL
            AND json_extract({a}.campos_json,'$.cliente') IS NULL
            AND json_extract({a}.campos_json,'$.processo') IS NULL
            AND EXISTS (SELECT 1 FROM pessoa plantao WHERE plantao.id=:eu
              AND plantao.ativo=1 AND plantao.papel='advogado' AND plantao.triagem_humana=1)))"""
    if ator.papel != "socio":
        regra_caso = f"({regra_caso} AND NOT {_SO_SIGILOSO.format(a=a)})"
    if ator.papel not in ("socio", "controladoria"):  # risco: do responsável pelo caso (R-325)
        regra_caso = f"({regra_caso} AND ({a}.tipo <> 'risco' OR {_RESPONDO.format(a=a)}))"
    sql = (
        f"({a}.arquivada = {int(tirada)} AND ({a}.dono_id = :eu OR "
        f"({a}.visibilidade = 'escritorio' AND {regra_caso})))"
    )
    return sql, {"eu": ator.pessoa_id}
