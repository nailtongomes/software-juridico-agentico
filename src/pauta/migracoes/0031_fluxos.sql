-- Uma tabela só para o que o Pauta abre sozinho (R-302): antes eram `regra` (publicação) e `ciclo`
-- (data, silêncio e caso novo), cada uma com uma tarefa e um jeito de contar.
CREATE TABLE fluxo (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    quando       TEXT NOT NULL,             -- como a pessoa disse; o que não é data nem caso é publicação
    passos_json  TEXT NOT NULL,             -- [{o_que, instrucoes, quem, dias, antes_do_fatal, prazo, depois}]
    revisor_id   TEXT REFERENCES pessoa(id),   -- vazio: o responsável pelo caso
    ativo        INTEGER NOT NULL DEFAULT 1,
    desde        TEXT NOT NULL,             -- conta a partir daqui: religar não cobra o que passou
    criado_por   TEXT REFERENCES pessoa(id),   -- vazio: veio pronto com o Pauta
    criado_em    TEXT NOT NULL
);

CREATE TABLE fluxo_item (                  -- o que cada vez abriu. A chave impede repetir
    fluxo_id    TEXT NOT NULL REFERENCES fluxo(id),
    chave       TEXT NOT NULL,             -- o dia; ou a publicação, o prazo ou o caso
    passo       INTEGER NOT NULL,
    nota_id     TEXT NOT NULL REFERENCES nota(id),
    quando      TEXT NOT NULL,
    PRIMARY KEY (fluxo_id, chave, passo)
);
CREATE INDEX fluxo_item_nota ON fluxo_item (nota_id);

-- `regra` aceitava dois nomes que só mudam na maiúscula: o segundo ganha um número
INSERT INTO fluxo
SELECT id, CASE WHEN vez = 1 THEN nome ELSE nome || ' (' || vez || ')' END, quando,
    json_array(json_patch('{}', json_object('o_que', nome, 'instrucoes', instrucoes,
        'quem', quem_id, 'dias', dias))),
    revisor_id, ativo, substr(criado_em, 1, 10), criado_por, criado_em
FROM (SELECT *, row_number() OVER (PARTITION BY lower(nome) ORDER BY criado_em) AS vez FROM regra);

INSERT INTO fluxo
SELECT c.id, CASE WHEN EXISTS (SELECT 1 FROM fluxo f WHERE f.nome = c.nome)
        THEN c.nome || ' (rotina)' ELSE c.nome END, c.quando,
    json_array(json_patch('{}', json_object('o_que', c.nome, 'instrucoes',
        CASE WHEN c.instrucoes = c.nome THEN NULL ELSE c.instrucoes END, 'quem', c.quem_id,
        'dias', c.dias))),
    NULL, c.ativo, c.desde, c.criado_por, c.criado_em
FROM ciclo c;

-- lista de caso novo: um passo por linha das instruções
WITH RECURSIVE linhas (id, quem, dias, n, linha, resto) AS (
    SELECT id, quem_id, dias, 0, '', instrucoes || char(10) FROM ciclo
    WHERE lower(quando) LIKE '%caso%' AND lower(quando) NOT LIKE '%cliente%'
    UNION ALL
    SELECT id, quem, dias, n + 1,
        trim(substr(resto, 1, instr(resto, char(10)) - 1), ' -*•' || char(9) || char(13)),
        substr(resto, instr(resto, char(10)) + 1)
    FROM linhas WHERE resto != ''
)
UPDATE fluxo SET passos_json = (
    SELECT json_group_array(json_patch('{}', json_object('o_que',
        CASE WHEN linha GLOB '[0-9][.)] *' THEN substr(linha, 4)
            WHEN linha GLOB '[0-9][0-9][.)] *' THEN substr(linha, 5) ELSE linha END,
        'quem', quem, 'dias', dias)))
    FROM (SELECT * FROM linhas l WHERE l.id = fluxo.id AND l.linha != '' ORDER BY n))
WHERE id IN (SELECT id FROM linhas WHERE linha != '');

INSERT INTO fluxo_item SELECT regra_id, nota_id, 0, tarefa_id, quando FROM regra_disparo;
INSERT OR IGNORE INTO fluxo_item
SELECT ciclo_id,
    CASE WHEN chave GLOB 'caso_*:[0-9]*' AND length(chave) - instr(chave, ':') <= 2
        THEN substr(chave, 1, instr(chave, ':') - 1) ELSE chave END,
    CASE WHEN chave GLOB 'caso_*:[0-9]*' AND length(chave) - instr(chave, ':') <= 2
        THEN CAST(substr(chave, instr(chave, ':') + 1) AS INTEGER) ELSE 0 END,
    tarefa_id, quando
FROM ciclo_vez;

DROP TABLE regra_disparo;
DROP TABLE regra;
DROP TABLE ciclo_vez;
DROP TABLE ciclo;

-- Os que já vêm com o Pauta. O do preparo só age quando alguém diz que há preparo; o outro espera
-- o escritório ligar.
INSERT INTO fluxo VALUES
('flu_preparo', (SELECT 'Preparo do recurso' || CASE WHEN count(*) THEN ' (do Pauta)' ELSE '' END
    FROM fluxo WHERE nome = 'Preparo do recurso'), 'prazo com preparo',
 '[{"o_que": "Gerar a guia do preparo", "antes_do_fatal": 3, "instrucoes": "Guia no site do tribunal; na Justiça do Trabalho, custas e depósito recursal. Guarde o PDF na pasta do caso."}, {"o_que": "Pagar a guia do preparo", "antes_do_fatal": 1, "depois": true, "instrucoes": "Guarde o comprovante de pagamento, e não o de agendamento, na pasta do caso: ele vai com o recurso."}]',
 NULL, 1, date('now'), NULL, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')),
('flu_publicacao', (SELECT 'Prazo da publicação' || CASE WHEN count(*) THEN ' (do Pauta)' ELSE '' END
    FROM fluxo WHERE nome = 'Prazo da publicação'), 'com prazo no texto',
 '[{"o_que": "Cumprir o que a publicação manda", "prazo": true}]',
 NULL, 0, date('now'), NULL, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'));
