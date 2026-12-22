"""Palavras de outros sistemas e do foro → como o Pauta chama. Ajuda a IA a não perguntar o óbvio.

O que é próprio de um escritório não entra aqui: vira nota do tipo `termo` (R-124).
"""

import json
import sqlite3
from typing import Any

COMUNS = (
    ("push, andamento, movimentação", "o que o tribunal registrou; vira publicacao só se intima"),
    ("intimação, expediente, comunicação do DJEN, recorte", "publicacao"),
    ("disponibilização", "publicacao.disponibilizada_em; a publicação é o dia útil seguinte"),
    ("pasta, dossiê, ação, demanda", "caso (o processo no tribunal fica dentro dele)"),
    ("CNJ, NPU, número único", "processo.numero"),
    ("fatal, vencimento, data limite", "prazo.data_fatal"),
    ("prazo interno, data de segurança", "prazo.data_interna"),
    ("providência, atividade, pendência, to-do, workflow", "tarefa"),
    ("pauta de audiências, perícia, reunião", "compromisso"),
    ("contato, cliente em prospecção", "lead"),
    ("adverso, ex adverso, reclamada, réu", "parte"),
    ("correspondente, preposto", "parceiro"),
    ("baixar, dar baixa, cumprir prazo", "entregar o comprovante; é ele que encerra"),
    ("substabelecer, redistribuir", "passar"),
    ("GED, procuração, peça, anexo", "documento com o `link` do Drive"),
    ("vencimento, vigência, renovação, reajuste", "contrato, com o `link` do Drive e as datas"),
    ("tese, modelo, banco de petições, minutário", "conhecimento, com `link`"),
)
# Onde cada informação do processo está de verdade (docs/fontes-judiciais.md). Os prazos do
# Domicílio são os da Resolução CNJ 455/2022, arts. 18 e 20, com a redação da 569/2024.
FONTES = """\
# Onde está cada informação do processo

- **DJEN**, Diário de Justiça Eletrônico Nacional: despachos, decisões, sentenças, atos \
ordinatórios e pautas. É o que a advocacia privada acompanha todo dia útil, e é o que o Pauta lê \
(`diario`). Publicação é o dia útil seguinte à disponibilização; o prazo conta do próximo.
- **Domicílio Judicial Eletrônico**, que muitos chamam de **DJE**: citações e intimações \
pessoais. É a caixa da parte e, em geral, da advocacia pública; pede login. O Pauta não lê: \
registre o que a pessoa trouxer (`registrar` publicacao, com a `fonte`).
  - Intimação pessoal: vale no dia em que é aberta ou, se ninguém abrir, 10 dias corridos após \
o envio. Conte com contado_de="intimacao" a partir desse dia.
  - Citação: pessoa física ou empresa confirma em 3 dias úteis; se não, será citada por outro \
meio. Ente público: sem consulta em 10 dias corridos, considera-se citado. Confirmada a citação, \
o prazo de resposta começa no 5º dia útil seguinte.
- **“DJE” tem dois sentidos**: também é o antigo Diário da Justiça Eletrônico de cada tribunal. \
A contagem muda. Na dúvida, pergunte de onde veio ou peça o print.
- **Sistema do tribunal** (PJe, eproc, Projudi, e-SAJ e outros): o único em tempo real, quase \
sempre com login. O painel repete o que sai no DJEN ou no Domicílio; intimação só no painel é \
rara, mas existe. Confira aqui antes de protocolar, de audiência e de prazo duvidoso.
- **Jus.br / PDPJ**: portal do CNJ que junta as consultas. Pede login e pode estar atrasado.
- **DataJud**: base estatística do CNJ, histórica e atrasada. Serve para classe, órgão e \
assunto. Nunca para dizer o que há de novo, nem para prazo.

Pergunta → fonte: “saiu publicação?” DJEN; “fomos citados?” Domicílio; “o que houve hoje?” \
sistema do tribunal; “de que vara é este processo antigo?” DataJud.

Não achar não é não haver: diga onde procurou e até que dia. Prazo se confere no ato, no \
tribunal."""
MAX_TERMOS = 15  # vão na abertura da conversa de todos: cada um custa


def do_escritorio(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """Os termos da casa. São da equipe inteira, por isso só os visíveis a todos."""
    return [
        json.loads(x["campos_json"])
        for x in con.execute(
            "SELECT campos_json FROM nota WHERE tipo = 'termo' AND arquivada = 0 "
            "AND visibilidade = 'escritorio' AND caso_id IS NULL "
            "ORDER BY atualizada_em DESC, id LIMIT ?",
            (MAX_TERMOS,),
        )
    ]


def dizer(termos: list[dict[str, Any]]) -> list[str]:
    return [
        f"“{t['termo'][:60]}”: {t['significa'][:160]}"
        + (f" → {t['no_pauta'][:80]}" if t.get("no_pauta") else "")
        for t in termos
    ]
