-- A equipe adicional já está em participante. O identificador do assunto é estável.
CREATE TABLE politica_acesso (
    id TEXT PRIMARY KEY,
    sigiloso INTEGER NOT NULL CHECK (sigiloso IN (0, 1)),
    responsavel TEXT,
    controlador TEXT
);

INSERT INTO politica_acesso
SELECT id, sigiloso, json_extract(campos_json, '$.responsavel'),
       json_extract(campos_json, '$.controlador')
FROM nota WHERE tipo='caso';

-- Compatibilidade com as gravações anteriores, inclusive importação e restauração.
CREATE TRIGGER politica_criada AFTER INSERT ON nota WHEN NEW.tipo='caso'
BEGIN
    INSERT INTO politica_acesso VALUES (
        NEW.id, NEW.sigiloso, json_extract(NEW.campos_json, '$.responsavel'),
        json_extract(NEW.campos_json, '$.controlador'));
END;

CREATE TRIGGER politica_atualizada AFTER UPDATE OF campos_json, sigiloso ON nota
WHEN NEW.tipo='caso'
BEGIN
    UPDATE politica_acesso SET sigiloso=NEW.sigiloso,
        responsavel=json_extract(NEW.campos_json, '$.responsavel'),
        controlador=json_extract(NEW.campos_json, '$.controlador')
    WHERE id=NEW.id;
    SELECT CASE WHEN changes()<>1 THEN RAISE(ABORT, 'Política de acesso ausente') END;
END;

CREATE TRIGGER politica_removida AFTER DELETE ON nota WHEN OLD.tipo='caso'
BEGIN
    DELETE FROM politica_acesso WHERE id=OLD.id;
END;
