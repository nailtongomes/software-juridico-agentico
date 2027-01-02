-- Revisões imutáveis. Revogar acrescenta uma versão sem destinatário.
CREATE TABLE regra_plantao (
    alvo TEXT NOT NULL,
    versao INTEGER NOT NULL,
    escolha TEXT NOT NULL,
    autor TEXT NOT NULL,
    quando TEXT NOT NULL,
    PRIMARY KEY (alvo, versao)
);
CREATE TABLE decisao_plantao (
    prazo TEXT PRIMARY KEY,
    publicacao TEXT NOT NULL,
    autor TEXT NOT NULL,
    quando TEXT NOT NULL,
    fundamento TEXT NOT NULL
);
