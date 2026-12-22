-- Scripts do escritório (rodam no computador das pessoas) e arrumação do cadastro.

CREATE TABLE script (
    nome         TEXT PRIMARY KEY,
    para_que     TEXT NOT NULL,
    aprovada     INTEGER,                    -- versão que vale para todos; vazio: a recomendada
    aposentado   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE script_versao (
    nome         TEXT NOT NULL REFERENCES script(nome),
    versao       INTEGER NOT NULL,
    codigo       TEXT NOT NULL,
    mudou        TEXT NOT NULL,              -- o que mudou, em uma frase
    base         TEXT,                       -- hash do recomendado de onde saiu
    situacao     TEXT NOT NULL DEFAULT 'teste'
                 CHECK (situacao IN ('teste', 'aprovada', 'retirada')),
    criada_por   TEXT NOT NULL REFERENCES pessoa(id),
    criada_em    TEXT NOT NULL,
    aprovada_por TEXT REFERENCES pessoa(id),
    PRIMARY KEY (nome, versao)
);

CREATE TABLE script_uso (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    nome       TEXT NOT NULL,
    versao     INTEGER NOT NULL,             -- 0: a recomendada
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    quando     TEXT NOT NULL,
    resultado  TEXT NOT NULL,
    falha      TEXT
);
CREATE INDEX script_uso_de ON script_uso (nome, versao, id);

-- Juntar repetidos e corrigir vários de uma vez: ensaio, ok da pessoa e volta.
CREATE TABLE arrumacao (
    id          TEXT PRIMARY KEY,
    origem      TEXT NOT NULL,               -- 'conversa' ou o nome do script
    pedido      TEXT NOT NULL,               -- JSON
    resultado   TEXT NOT NULL,               -- JSON: o ensaio; depois de feita, o que mudou
    situacao    TEXT NOT NULL DEFAULT 'espera'
                CHECK (situacao IN ('espera', 'feita', 'desfeita', 'descartada')),
    pessoa_id   TEXT NOT NULL REFERENCES pessoa(id),
    criada_em   TEXT NOT NULL,
    feita_em    TEXT
);

CREATE TABLE arrumacao_item (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    arrumacao_id TEXT NOT NULL REFERENCES arrumacao(id),
    nota_id      TEXT NOT NULL REFERENCES nota(id),
    antes        TEXT NOT NULL,              -- JSON, para desfazer
    depois       TEXT NOT NULL
);
CREATE INDEX arrumacao_item_de ON arrumacao_item (arrumacao_id);

CREATE TABLE nao_repetida (                  -- a pessoa olhou e disse: são diferentes
    a   TEXT NOT NULL,
    b   TEXT NOT NULL,
    por TEXT NOT NULL REFERENCES pessoa(id),
    em  TEXT NOT NULL,
    PRIMARY KEY (a, b)
);
