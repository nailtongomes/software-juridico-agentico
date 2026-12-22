-- Importação de outro sistema: área de espera, o que entrou e de onde veio cada nota.
-- Nada daqui vai para o caderno antes de um sócio aprovar.

CREATE TABLE importacao (
    id           TEXT PRIMARY KEY,
    sistema      TEXT NOT NULL,              -- nome do sistema antigo, normalizado
    rotulo       TEXT NOT NULL,              -- como a pessoa escreveu
    arquivo      TEXT NOT NULL,
    assunto      TEXT NOT NULL,              -- clientes | processos | prazos | tarefas | compromissos
    colunas      TEXT NOT NULL,              -- JSON: cabeçalhos, na ordem
    mapa         TEXT NOT NULL,              -- JSON: coluna → destino
    ajustes      TEXT NOT NULL DEFAULT '{}', -- JSON: responsável e controlador padrão, pessoas
    avisos       TEXT NOT NULL DEFAULT '[]', -- JSON: o que a leitura do arquivo estranhou
    conferencia  TEXT,                       -- JSON: último ensaio; vira o resultado ao gravar
    situacao     TEXT NOT NULL DEFAULT 'espera'
                 CHECK (situacao IN ('espera', 'gravada', 'desfeita', 'descartada')),
    criada_por   TEXT NOT NULL REFERENCES pessoa(id),
    criada_em    TEXT NOT NULL,
    gravada_em   TEXT
);

-- As linhas do arquivo. Depois de gravar, ficam só as que não entraram.
CREATE TABLE importacao_linha (
    importacao_id TEXT NOT NULL REFERENCES importacao(id),
    numero        INTEGER NOT NULL,          -- linha no arquivo, como a pessoa vê na planilha
    dados         TEXT NOT NULL,             -- JSON: valores, na ordem das colunas
    PRIMARY KEY (importacao_id, numero)
);

-- O que a importação fez, para poder desfazer.
CREATE TABLE importacao_item (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    importacao_id TEXT NOT NULL REFERENCES importacao(id),
    nota_id       TEXT NOT NULL REFERENCES nota(id),
    criou         INTEGER NOT NULL,
    versao        INTEGER NOT NULL,          -- versão da nota logo depois
    antes         TEXT,                      -- JSON: campos de antes, se só atualizou
    veio_antes    TEXT                       -- JSON: linha de nota_externa de antes
);
CREATE INDEX importacao_item_de ON importacao_item (importacao_id);

-- Quem é esta nota no sistema antigo e o que ele dizia na última importação.
CREATE TABLE nota_externa (
    sistema  TEXT NOT NULL,
    nota_id  TEXT NOT NULL REFERENCES nota(id),
    tipo     TEXT NOT NULL,
    externo  TEXT,                           -- código no sistema antigo, se o arquivo trouxe
    campos   TEXT NOT NULL,                  -- JSON: valores importados por último
    PRIMARY KEY (sistema, nota_id)
);
CREATE INDEX nota_externa_codigo ON nota_externa (sistema, tipo, externo);
