-- IAs que trabalham para o escritório e roteiros que criam trabalho a partir das publicações.

CREATE TABLE ia (
    pessoa_id      TEXT PRIMARY KEY REFERENCES pessoa(id),
    responsavel_id TEXT NOT NULL REFERENCES pessoa(id),   -- quem responde por ela (R-134)
    faz            TEXT NOT NULL,
    triagem        INTEGER NOT NULL DEFAULT 0,            -- sugere destino para o que chega
    criada_em      TEXT NOT NULL
);

CREATE TABLE roteiro (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL UNIQUE,
    padrao       TEXT NOT NULL,             -- o que a publicação tem de conter
    instrucoes   TEXT NOT NULL,
    quem_id      TEXT REFERENCES pessoa(id),      -- vazio: o responsável pelo caso
    revisor_id   TEXT REFERENCES pessoa(id),      -- vazio: o responsável pelo caso
    dias         INTEGER NOT NULL,
    ativo        INTEGER NOT NULL DEFAULT 1,
    criado_por   TEXT NOT NULL REFERENCES pessoa(id),
    criado_em    TEXT NOT NULL
);

CREATE TABLE roteiro_disparo (              -- a mesma publicação dispara cada roteiro uma vez
    roteiro_id  TEXT NOT NULL REFERENCES roteiro(id),
    nota_id     TEXT NOT NULL REFERENCES nota(id),
    tarefa_id   TEXT NOT NULL REFERENCES nota(id),
    quando      TEXT NOT NULL,
    PRIMARY KEY (roteiro_id, nota_id)
);
CREATE INDEX roteiro_disparo_tarefa ON roteiro_disparo (tarefa_id);

-- a cada leitura de uma IA, o acesso sai das tarefas abertas dela
CREATE INDEX nota_quem ON nota (json_extract(campos_json, '$.quem')) WHERE tipo = 'tarefa';
