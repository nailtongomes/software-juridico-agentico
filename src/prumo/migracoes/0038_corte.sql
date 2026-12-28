-- O corte (D-289 a D-292): possível cliente, contrato de honorários, dinheiro do caso e horas saem.
-- O que já estava escrito não some: vira nota de texto, com tudo o que tinha.
UPDATE nota SET
    corpo_md = trim(coalesce(corpo_md, '') || char(10) || char(10) || 'Era ' || tipo || ': ' || campos_json),
    campos_json = CASE WHEN caso_id IS NULL THEN json_object('titulo', titulo)
        ELSE json_object('titulo', titulo, 'caso', caso_id) END,
    tipo = 'nota'
WHERE tipo IN ('lead', 'contrato', 'valor');
UPDATE nota SET campos_json = json_remove(campos_json,
    '$.lead_origem', '$.lead', '$.lead_sugerido', '$.horas', '$.estimativa')
WHERE tipo IN ('cliente', 'caso', 'documento', 'chegada', 'tarefa', 'prazo', 'compromisso', 'pedido');
DELETE FROM codigo_curto WHERE tipo = 'lead';
