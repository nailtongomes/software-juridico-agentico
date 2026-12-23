-- Qual IA agiu (R-197): o nome do token ou do aplicativo que a pessoa conectou.
ALTER TABLE evento ADD COLUMN agente TEXT;

-- Para onde vão os avisos de cada pessoa (R-199). Só depois de confirmado o endereço recebe algo.
CREATE TABLE canal (
    pessoa_id     TEXT PRIMARY KEY REFERENCES pessoa(id),
    email         TEXT NOT NULL,
    quando        TEXT NOT NULL DEFAULT 'urgente' CHECK (quando IN ('urgente', 'tudo')),
    codigo        TEXT,               -- sha256 do link de confirmação
    pedido_em     TEXT NOT NULL,
    confirmado_em TEXT,
    falhas        INTEGER NOT NULL DEFAULT 0,
    erro          TEXT,               -- a última falha, em português; some quando volta a sair
    tentar_em     TEXT
);

-- O que já saiu, para nada ir duas vezes. Sem o texto: só a chave.
CREATE TABLE aviso_enviado (
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    chave      TEXT NOT NULL,
    enviado_em TEXT NOT NULL,
    PRIMARY KEY (pessoa_id, chave)
);

-- Arquivos não ficam mais no servidor (R-198). O que uma versão antiga guardou continua na pasta
-- `arquivos`: a nota passa a dizer onde está, até alguém levar para o Drive e anotar o link.
UPDATE nota SET campos_json = json_remove(
    json_set(campos_json, '$.mensagem', trim(coalesce(json_extract(campos_json, '$.mensagem'), '')
        || ' (Ficou no servidor, em arquivos/' || json_extract(campos_json, '$.guardado_em')
        || '. Leve para o Drive e anote o link.)')),
    '$.guardado_em', '$.sha256', '$.tamanho')
WHERE tipo = 'documento' AND json_extract(campos_json, '$.guardado_em') IS NOT NULL;
