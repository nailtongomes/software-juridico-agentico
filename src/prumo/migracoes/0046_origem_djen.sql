-- A primeira busca conhecida continua disponível para registros anteriores.
CREATE TABLE origem_djen (
    codigo TEXT NOT NULL REFERENCES publicacao_externa(codigo) ON DELETE CASCADE,
    via TEXT NOT NULL,
    quando TEXT NOT NULL,
    PRIMARY KEY(codigo, via)
);
INSERT INTO origem_djen SELECT codigo, achada_por, lida_em FROM publicacao_externa
WHERE nota_id IS NOT NULL AND codigo NOT LIKE '%:%';
ALTER TABLE publicacao_externa ADD COLUMN conteudo TEXT;
