-- Identificadores na ordem do pedido, sem copiar descrições nem alertas.
CREATE TABLE recibo_prazo (
    pessoa_id TEXT NOT NULL,
    tentativa TEXT NOT NULL,
    conteudo TEXT NOT NULL,
    principal TEXT NOT NULL,
    etapas TEXT NOT NULL,
    PRIMARY KEY (pessoa_id, tentativa)
);
