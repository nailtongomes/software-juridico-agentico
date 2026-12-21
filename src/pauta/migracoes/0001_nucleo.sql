-- Núcleo: pessoas, tokens, notas, vínculos, participantes, eventos e busca.

CREATE TABLE pessoa (
    id          TEXT PRIMARY KEY,
    nome        TEXT NOT NULL,
    email       TEXT UNIQUE,
    oab         TEXT,
    papel       TEXT NOT NULL CHECK (papel IN
                ('socio', 'advogado', 'controladoria', 'secretaria', 'estagiario', 'agente')),
    ativo       INTEGER NOT NULL DEFAULT 1,
    criada_em   TEXT NOT NULL
);

CREATE TABLE token (
    hash        TEXT PRIMARY KEY,            -- sha256 do token; o token em si nunca é guardado
    prefixo     TEXT NOT NULL,               -- primeiros caracteres, para identificar e revogar
    pessoa_id   TEXT NOT NULL REFERENCES pessoa(id),
    nome        TEXT NOT NULL DEFAULT '',
    escopo      TEXT NOT NULL CHECK (escopo IN ('total', 'leitura')),
    criado_em   TEXT NOT NULL,
    ultimo_uso  TEXT,
    revogado_em TEXT
);

CREATE TABLE nota (
    id            TEXT PRIMARY KEY,
    tipo          TEXT NOT NULL,
    titulo        TEXT NOT NULL,
    corpo_md      TEXT NOT NULL DEFAULT '',
    campos_json   TEXT NOT NULL DEFAULT '{}',
    dono_id       TEXT NOT NULL REFERENCES pessoa(id),
    visibilidade  TEXT NOT NULL DEFAULT 'escritorio' CHECK (visibilidade IN ('escritorio', 'privado')),
    caso_id       TEXT,                      -- caso a que a nota pertence (o próprio id, se for caso)
    sigiloso      INTEGER NOT NULL DEFAULT 0, -- só tem efeito em notas do tipo caso (R-40)
    origem        TEXT NOT NULL,             -- quem criou e por onde: "pessoa_x via ia"
    versao        INTEGER NOT NULL DEFAULT 1,
    arquivada     INTEGER NOT NULL DEFAULT 0,
    criada_em     TEXT NOT NULL,
    atualizada_em TEXT NOT NULL
);
CREATE INDEX nota_tipo ON nota (tipo, atualizada_em);
CREATE INDEX nota_caso ON nota (caso_id);

CREATE TABLE participante (
    caso_id   TEXT NOT NULL REFERENCES nota(id),
    pessoa_id TEXT NOT NULL REFERENCES pessoa(id),
    PRIMARY KEY (caso_id, pessoa_id)
);

CREATE TABLE vinculo (
    origem_id  TEXT NOT NULL,
    destino_id TEXT NOT NULL,
    rotulo     TEXT NOT NULL,
    automatico INTEGER NOT NULL DEFAULT 0,   -- 1: nasceu de um campo de referência
    criado_por TEXT NOT NULL,
    criado_em  TEXT NOT NULL,
    PRIMARY KEY (origem_id, destino_id, rotulo)
);
CREATE INDEX vinculo_destino ON vinculo (destino_id);

CREATE TABLE evento (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    quando      TEXT NOT NULL,
    pessoa_id   TEXT,
    via         TEXT NOT NULL,               -- ia, tela, api, cli, extensao
    acao        TEXT NOT NULL,
    nota_id     TEXT,
    antes_json  TEXT,
    depois_json TEXT
);
CREATE INDEX evento_nota ON evento (nota_id, id);

-- Busca sem acento e sem caixa: "joao" acha "João".
CREATE VIRTUAL TABLE nota_busca USING fts5(
    nota_id UNINDEXED, titulo, texto, tokenize = 'unicode61 remove_diacritics 2'
);
