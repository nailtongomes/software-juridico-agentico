-- Falha nunca calada (R-161 a R-164) e chamados (R-166).

CREATE TABLE rotina (                        -- o último erro de cada robô, até ele voltar a dar certo
    nome   TEXT PRIMARY KEY,
    erro   TEXT NOT NULL,
    desde  TEXT NOT NULL
);

CREATE TABLE aviso_fora (                    -- o que já foi avisado fora do Pauta (celular, grupo)
    chave       TEXT PRIMARY KEY,            -- diario, copia…; '_canal' guarda a falha do próprio aviso
    avisado_em  TEXT NOT NULL,
    erro        TEXT
);

CREATE TABLE chamado (
    id         TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa (id),
    tipo       TEXT NOT NULL,                -- erro, ideia
    titulo     TEXT NOT NULL,
    texto      TEXT NOT NULL,
    criado_em  TEXT NOT NULL,
    enviado_em TEXT,
    url        TEXT,
    erro       TEXT
);
