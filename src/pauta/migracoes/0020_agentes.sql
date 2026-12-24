-- IAs de fora, ligadas por um endereço em vez do MCP (R-227 a R-233). O endereço é um `link` de
-- modelo 'agente', no nome da própria IA; aqui ficam o que ela fez e os nomes que não viu.

CREATE TABLE ia_uso (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    pessoa_id     TEXT NOT NULL REFERENCES pessoa (id),
    quando        TEXT NOT NULL,
    dia           TEXT NOT NULL,              -- dia do escritório: o limite é por dia
    acao          TEXT NOT NULL,              -- leu | entregou | perguntou | enviou
    nota_id       TEXT REFERENCES nota (id),
    importacao_id TEXT REFERENCES importacao (id)
);
CREATE INDEX ia_uso_do_dia ON ia_uso (pessoa_id, dia);

-- "[Cliente 1]" é quem, nesta tarefa. Fica guardado para a entrega voltar com o nome certo.
CREATE TABLE ia_nomes (
    pessoa_id TEXT NOT NULL REFERENCES pessoa (id),
    nota_id   TEXT NOT NULL REFERENCES nota (id),
    trocas    TEXT NOT NULL,                  -- JSON: rótulo → valor
    PRIMARY KEY (pessoa_id, nota_id)
);

-- Dados que uma IA mandou: um sócio confere e grava.
ALTER TABLE importacao ADD COLUMN ia_id TEXT REFERENCES pessoa (id);
