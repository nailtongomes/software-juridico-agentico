-- Parte e parceiro viram um tipo só, `contato`, com o papel de cada um (R-259).
UPDATE nota SET tipo = 'contato', campos_json =
    json_set(campos_json, '$.papel', 'parte_contraria') WHERE tipo = 'parte';
UPDATE nota SET tipo = 'contato', campos_json = json_remove(json_patch(campos_json, json_object(
        'papel', coalesce(json_extract(campos_json, '$.especialidade'), 'outro'),
        'email', CASE WHEN json_extract(campos_json, '$.contato') LIKE '%@%'
            THEN json_extract(campos_json, '$.contato') END,
        'telefone', CASE WHEN json_extract(campos_json, '$.contato') NOT LIKE '%@%'
            THEN json_extract(campos_json, '$.contato') END)),
    '$.especialidade', '$.contato') WHERE tipo = 'parceiro';
