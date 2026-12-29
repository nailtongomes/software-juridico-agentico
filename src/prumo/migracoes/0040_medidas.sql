-- O que o servidor mede de si, para quem o mantém saber onde melhorar (R-471): só nomes que o
-- próprio Prumo escreve, e números. Nada do que a pessoa disse, nem de quem.
CREATE TABLE medida (
    dia    TEXT NOT NULL,
    nome   TEXT NOT NULL,
    vezes  INTEGER NOT NULL,
    soma   INTEGER NOT NULL DEFAULT 0,   -- milissegundos ou minutos, conforme o nome
    pior   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (dia, nome)
);
