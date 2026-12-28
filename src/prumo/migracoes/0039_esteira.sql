-- A esteira (D-294 a D-299): prazo só entra na agenda depois que alguém valida a publicação.
-- O que tinha aberto sozinho e ninguém escolheu volta para a esteira, com a publicação.
CREATE TEMP TABLE proposto AS
    SELECT p.id FROM nota p JOIN nota b ON b.id = json_extract(p.campos_json, '$.publicacao')
    WHERE p.tipo = 'prazo' AND p.arquivada = 0 AND b.arquivada = 0
    AND json_extract(p.campos_json, '$.opcoes') IS NOT NULL
    AND json_extract(b.campos_json, '$.destino') = 'nova';
INSERT INTO proposto
    SELECT t.id FROM nota t WHERE t.tipo = 'tarefa' AND t.arquivada = 0
    AND json_extract(t.campos_json, '$.situacao') != 'feito'
    AND json_extract(t.campos_json, '$.origem') IN (SELECT id FROM proposto);
DELETE FROM fluxo_item WHERE EXISTS (
    SELECT 1 FROM fluxo_item i JOIN proposto x ON x.id = i.nota_id
    WHERE i.fluxo_id = fluxo_item.fluxo_id AND i.chave = fluxo_item.chave);
UPDATE nota SET arquivada = 1, versao = versao + 1 WHERE id IN (SELECT id FROM proposto);
DROP TABLE proposto;
-- o que sobrou aberto fica na agenda, à espera da conferência, como qualquer outro
UPDATE nota SET campos_json = json_remove(campos_json, '$.opcoes')
WHERE tipo = 'prazo' AND json_extract(campos_json, '$.opcoes') IS NOT NULL;
-- o fluxo que vinha com o Prumo virou o jeito normal de tratar publicação
DELETE FROM fluxo_item WHERE fluxo_id IN (
    SELECT id FROM fluxo WHERE nome = 'Prazo da publicação' AND criado_por IS NULL);
DELETE FROM fluxo WHERE nome = 'Prazo da publicação' AND criado_por IS NULL;

-- A conta do dia: de que dia é cada item do diário, e por que não virou publicação.
ALTER TABLE publicacao_externa ADD COLUMN dia TEXT;
ALTER TABLE publicacao_externa ADD COLUMN porque TEXT;   -- repetida, vazia, ilegivel, historico
UPDATE publicacao_externa SET dia = (SELECT coalesce(
    json_extract(campos_json, '$.disponibilizada_em'), json_extract(campos_json, '$.data'))
    FROM nota WHERE id = nota_id);
UPDATE publicacao_externa SET porque = CASE
    WHEN achada_por LIKE 'histórico %' THEN 'historico'
    WHEN achada_por LIKE 'sem texto: %' THEN 'vazia'
    WHEN codigo LIKE 'ilegível:%' THEN 'ilegivel'
    ELSE 'repetida' END
WHERE nota_id IS NULL;
CREATE INDEX publicacao_externa_dia ON publicacao_externa (dia);
CREATE INDEX publicacao_externa_nota ON publicacao_externa (nota_id);

-- Texto antigo guardado comprimido: a nota fica com o começo, e o inteiro volta ao abrir.
CREATE TABLE texto_guardado (
    nota_id  TEXT PRIMARY KEY REFERENCES nota(id),
    inteiro  BLOB NOT NULL
);
