-- Histórico do DJEN (até 5 anos): períodos a ler e processos que apareceram neles.

CREATE TABLE diario_historico (
    oab        TEXT NOT NULL,
    de         TEXT NOT NULL,
    ate        TEXT NOT NULL,
    achadas    INTEGER,
    estranhas  INTEGER NOT NULL DEFAULT 0,   -- vieram num formato que não deu para ler
    lida_em    TEXT,                         -- vazio: falta ler
    PRIMARY KEY (oab, de)
);

CREATE TABLE processo_achado (
    numero       TEXT PRIMARY KEY,           -- como o tribunal escreve
    tribunal     TEXT,
    orgao        TEXT,
    classe       TEXT,
    partes       TEXT,
    cliente      TEXT,                       -- só quando a publicação deixa claro quem é
    oab          TEXT NOT NULL,              -- de quem, na equipe, foi a última publicação
    sigiloso     INTEGER NOT NULL DEFAULT 0,
    primeira     TEXT NOT NULL,
    ultima       TEXT NOT NULL,
    publicacoes  INTEGER NOT NULL
);
