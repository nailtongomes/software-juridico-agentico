-- Piloto: protocolo por uma extensão e cópias de segurança.

CREATE TABLE extensao (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL,
    porta        TEXT NOT NULL,               -- executor_tribunal/v1
    hash         TEXT NOT NULL UNIQUE,        -- do token dela
    ligada_por   TEXT NOT NULL REFERENCES pessoa(id),
    ligada_em    TEXT NOT NULL,
    vista_em     TEXT,
    desligada_em TEXT
);
CREATE UNIQUE INDEX extensao_porta ON extensao (porta) WHERE desligada_em IS NULL;

CREATE TABLE protocolo (
    id           TEXT PRIMARY KEY,
    trabalho_id  TEXT NOT NULL REFERENCES nota(id),
    processo_id  TEXT NOT NULL REFERENCES nota(id),
    arquivos     TEXT NOT NULL,               -- ids dos documentos, a peça primeiro
    pedido_por   TEXT NOT NULL REFERENCES pessoa(id),   -- quem mandou e assina
    situacao     TEXT NOT NULL CHECK (situacao IN
        ('aguardando', 'em_andamento', 'conferir', 'protocolado', 'falhou', 'cancelado')),
    extensao_id  TEXT REFERENCES extensao(id),
    andamento    TEXT,
    criado_em    TEXT NOT NULL,
    mudou_em     TEXT NOT NULL
);
-- um pedido vivo por trabalho: dois protocolos da mesma peça é erro caro
CREATE UNIQUE INDEX protocolo_vivo ON protocolo (trabalho_id)
    WHERE situacao IN ('aguardando', 'em_andamento', 'conferir');

CREATE TABLE copia (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    quando    TEXT NOT NULL,
    arquivo   TEXT,
    tamanho   INTEGER,
    erro      TEXT,
    fora_em   TEXT                            -- última vez que a cópia saiu deste servidor
);
