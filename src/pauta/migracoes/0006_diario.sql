-- Diário de Justiça Eletrônico Nacional (DJEN): o que já foi lido, o que falhou e o que se procura.

CREATE TABLE publicacao_externa (            -- o mesmo item, por qualquer caminho, entra uma vez
    codigo      TEXT PRIMARY KEY,            -- id no DJEN
    nota_id     TEXT REFERENCES nota(id),    -- vazio: já estava no Pauta, lançada à mão
    achada_por  TEXT NOT NULL,
    lida_em     TEXT NOT NULL
);

CREATE TABLE diario_fonte (                  -- 'OAB RN 1234' ou 'caderno TJRN'
    chave        TEXT PRIMARY KEY,
    coberta_ate  TEXT,                       -- último dia lido por inteiro
    lida_em      TEXT,
    aviso        TEXT,
    erro         TEXT
);

CREATE TABLE diario_padrao (                 -- o que procurar no texto do caderno, além da OAB
    nome        TEXT PRIMARY KEY,
    padrao      TEXT NOT NULL,
    exemplo     TEXT NOT NULL,               -- trecho que o padrão tem de achar
    criado_por  TEXT NOT NULL REFERENCES pessoa(id),
    criado_em   TEXT NOT NULL
);
