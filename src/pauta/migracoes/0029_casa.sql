-- Vários escritórios num endereço (R-289): o código vai na frente de cada chave. Vazia, o servidor é
-- de um escritório só.
CREATE TABLE casa (
    unico     INTEGER PRIMARY KEY CHECK (unico = 1),
    codigo    TEXT NOT NULL,
    nome      TEXT NOT NULL,
    criada_em TEXT NOT NULL
);
-- na entrada comum, o aplicativo que já ligou alguém fica: ele volta com o mesmo cadastro
ALTER TABLE app_ia ADD COLUMN usado_em TEXT;
