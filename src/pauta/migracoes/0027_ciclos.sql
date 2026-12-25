-- Rotinas que não nascem de publicação: por data, por silêncio e ao abrir um caso (R-274 a R-277).
CREATE TABLE ciclo (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    quando       TEXT NOT NULL,             -- como a pessoa disse: "todo dia 5"
    instrucoes   TEXT NOT NULL,
    quem_id      TEXT REFERENCES pessoa(id),  -- vazio: o responsável pelo caso
    dias         INTEGER NOT NULL,
    ativo        INTEGER NOT NULL DEFAULT 1,
    desde        TEXT NOT NULL,             -- conta a partir daqui: religar não cobra o que passou
    criado_por   TEXT NOT NULL REFERENCES pessoa(id),
    criado_em    TEXT NOT NULL
);

CREATE TABLE ciclo_vez (                   -- cada vez acontece uma vez só, mesmo se o servidor reiniciar
    ciclo_id    TEXT NOT NULL REFERENCES ciclo(id),
    chave       TEXT NOT NULL,             -- o dia; ou cliente, processo ou caso, com o dia
    tarefa_id   TEXT NOT NULL REFERENCES nota(id),
    quando      TEXT NOT NULL,
    PRIMARY KEY (ciclo_id, chave)
);
