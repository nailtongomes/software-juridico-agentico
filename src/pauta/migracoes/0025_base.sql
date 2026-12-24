-- O banco inteiro, num arquivo só. Juntou, antes do piloto, as 24 migrações da fase de testes (D-140).
-- A próxima mudança é 0026_*.sql. O número segue de onde estava: banco de 1 a 24 é recusado com
-- explicação, e nunca confundido com um novo.

-- Núcleo: pessoas, tokens, notas, vínculos, participantes, eventos e busca.

CREATE TABLE pessoa (
    id          TEXT PRIMARY KEY,
    nome        TEXT NOT NULL,
    email       TEXT UNIQUE,
    oab         TEXT,
    papel       TEXT NOT NULL CHECK (papel IN
                ('socio', 'advogado', 'controladoria', 'secretaria', 'estagiario', 'agente')),
    ativo       INTEGER NOT NULL DEFAULT 1,
    criada_em   TEXT NOT NULL,
    ve_tudo     INTEGER NOT NULL DEFAULT 0   -- acesso por caso (R-190): só um sócio abre
);

CREATE TABLE token (
    hash        TEXT PRIMARY KEY,            -- sha256 do token; o token em si nunca é guardado
    prefixo     TEXT NOT NULL,               -- primeiros caracteres, para identificar e revogar
    pessoa_id   TEXT NOT NULL REFERENCES pessoa(id),
    nome        TEXT NOT NULL DEFAULT '',
    escopo      TEXT NOT NULL CHECK (escopo IN ('total', 'leitura')),
    criado_em   TEXT NOT NULL,
    ultimo_uso  TEXT,
    revogado_em TEXT,
    expira_em   TEXT,
    conexao     TEXT                         -- a mesma da `renovacao`, para revogar tudo junto
);
CREATE INDEX token_conexao ON token (conexao);
CREATE INDEX token_pessoa ON token (pessoa_id);

CREATE TABLE nota (
    id            TEXT PRIMARY KEY,
    tipo          TEXT NOT NULL,
    titulo        TEXT NOT NULL,
    corpo_md      TEXT NOT NULL DEFAULT '',
    campos_json   TEXT NOT NULL DEFAULT '{}',
    dono_id       TEXT NOT NULL REFERENCES pessoa(id),
    visibilidade  TEXT NOT NULL DEFAULT 'escritorio' CHECK (visibilidade IN ('escritorio', 'privado')),
    caso_id       TEXT,                      -- caso a que a nota pertence (o próprio id, se for caso)
    sigiloso      INTEGER NOT NULL DEFAULT 0, -- só tem efeito em notas do tipo caso (R-40)
    origem        TEXT NOT NULL,             -- quem criou e por onde: "pessoa_x via ia"
    versao        INTEGER NOT NULL DEFAULT 1,
    arquivada     INTEGER NOT NULL DEFAULT 0,
    criada_em     TEXT NOT NULL,
    atualizada_em TEXT NOT NULL
);
CREATE INDEX nota_tipo ON nota (tipo, atualizada_em);
CREATE INDEX nota_caso ON nota (caso_id);

CREATE TABLE participante (
    caso_id   TEXT NOT NULL REFERENCES nota(id),
    pessoa_id TEXT NOT NULL REFERENCES pessoa(id),
    PRIMARY KEY (caso_id, pessoa_id)
);

CREATE TABLE vinculo (
    origem_id  TEXT NOT NULL,
    destino_id TEXT NOT NULL,
    rotulo     TEXT NOT NULL,
    automatico INTEGER NOT NULL DEFAULT 0,   -- 1: nasceu de um campo de referência
    criado_por TEXT NOT NULL,
    criado_em  TEXT NOT NULL,
    PRIMARY KEY (origem_id, destino_id, rotulo)
);
CREATE INDEX vinculo_destino ON vinculo (destino_id);

CREATE TABLE evento (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    quando      TEXT NOT NULL,
    pessoa_id   TEXT,
    via         TEXT NOT NULL,               -- ia, tela, api, cli, extensao
    acao        TEXT NOT NULL,
    nota_id     TEXT,
    antes_json  TEXT,
    depois_json TEXT,
    agente      TEXT                         -- qual IA agiu (R-197): o token ou o aplicativo
);
CREATE INDEX evento_nota ON evento (nota_id, id);

-- Busca sem acento e sem caixa: "joao" acha "João".
CREATE VIRTUAL TABLE nota_busca USING fts5(
    nota_id UNINDEXED, titulo, texto, tokenize = 'unicode61 remove_diacritics 2'
);

-- Links das views: agenda no celular, envio de documentos pelo cliente.
-- O link é uma chave de acesso: fica o sha256, com validade, limite de usos e revogação.

CREATE TABLE link (
    hash         TEXT PRIMARY KEY,
    prefixo      TEXT NOT NULL,
    modelo       TEXT NOT NULL,              -- agenda | envio_documentos
    pessoa_id    TEXT NOT NULL REFERENCES pessoa(id),  -- quem gerou; as ações valem em nome dela
    escopo       TEXT NOT NULL,              -- escopo do token de quem gerou
    parametros   TEXT NOT NULL DEFAULT '{}',
    criado_em    TEXT NOT NULL,
    expira_em    TEXT NOT NULL,
    max_usos     INTEGER,                    -- envios aceitos (envio_documentos)
    usos         INTEGER NOT NULL DEFAULT 0,
    revogado_em  TEXT,
    aberto_em    TEXT                        -- última vez que abriu a página inicial (R-226)
);
CREATE INDEX link_pessoa ON link (pessoa_id, criado_em);

-- Novidades da caixa de entrada: o que os outros fizeram e interessa a uma pessoa.
-- É passivo (R-31): nada é disparado, a pessoa vê quando abre a IA ou a tela.

CREATE TABLE aviso (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    motivo     TEXT NOT NULL,
    nota_id    TEXT NOT NULL REFERENCES nota(id),
    por        TEXT NOT NULL REFERENCES pessoa(id),
    quando     TEXT NOT NULL,
    visto_em   TEXT,
    ordem      INTEGER NOT NULL DEFAULT 0,  -- só cresce: quem consulta diz até onde leu (R-209).
                                            -- A linha é regravada, então o `id` não serve
    via        TEXT,
    agente     TEXT                         -- qual IA da pessoa fez (R-197)
);
CREATE INDEX aviso_ordem ON aviso (ordem);
CREATE UNIQUE INDEX aviso_novo ON aviso (pessoa_id, motivo, nota_id) WHERE visto_em IS NULL;

-- Importação de outro sistema: área de espera, o que entrou e de onde veio cada nota.
-- Nada daqui vai para o caderno antes de um sócio aprovar.

CREATE TABLE importacao (
    id           TEXT PRIMARY KEY,
    sistema      TEXT NOT NULL,              -- nome do sistema antigo, normalizado
    rotulo       TEXT NOT NULL,              -- como a pessoa escreveu
    arquivo      TEXT NOT NULL,
    assunto      TEXT NOT NULL,              -- clientes | processos | prazos | tarefas | compromissos
    colunas      TEXT NOT NULL,              -- JSON: cabeçalhos, na ordem
    mapa         TEXT NOT NULL,              -- JSON: coluna → destino
    ajustes      TEXT NOT NULL DEFAULT '{}', -- JSON: responsável e controlador padrão, pessoas
    avisos       TEXT NOT NULL DEFAULT '[]', -- JSON: o que a leitura do arquivo estranhou
    conferencia  TEXT,                       -- JSON: último ensaio; vira o resultado ao gravar
    situacao     TEXT NOT NULL DEFAULT 'espera'
                 CHECK (situacao IN ('espera', 'gravada', 'desfeita', 'descartada')),
    criada_por   TEXT NOT NULL REFERENCES pessoa(id),
    criada_em    TEXT NOT NULL,
    gravada_em   TEXT,
    ia_id        TEXT REFERENCES pessoa(id)  -- veio de uma IA de fora: um sócio confere e grava
);

-- As linhas do arquivo. Depois de gravar, ficam só as que não entraram.
CREATE TABLE importacao_linha (
    importacao_id TEXT NOT NULL REFERENCES importacao(id),
    numero        INTEGER NOT NULL,          -- linha no arquivo, como a pessoa vê na planilha
    dados         TEXT NOT NULL,             -- JSON: valores, na ordem das colunas
    PRIMARY KEY (importacao_id, numero)
);

-- O que a importação fez, para poder desfazer.
CREATE TABLE importacao_item (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    importacao_id TEXT NOT NULL REFERENCES importacao(id),
    nota_id       TEXT NOT NULL REFERENCES nota(id),
    criou         INTEGER NOT NULL,
    versao        INTEGER NOT NULL,          -- versão da nota logo depois
    antes         TEXT,                      -- JSON: campos de antes, se só atualizou
    veio_antes    TEXT                       -- JSON: linha de nota_externa de antes
);
CREATE INDEX importacao_item_de ON importacao_item (importacao_id);

-- Quem é esta nota no sistema antigo e o que ele dizia na última importação.
CREATE TABLE nota_externa (
    sistema  TEXT NOT NULL,
    nota_id  TEXT NOT NULL REFERENCES nota(id),
    tipo     TEXT NOT NULL,
    externo  TEXT,                           -- código no sistema antigo, se o arquivo trouxe
    campos   TEXT NOT NULL,                  -- JSON: valores importados por último
    PRIMARY KEY (sistema, nota_id)
);
CREATE INDEX nota_externa_codigo ON nota_externa (sistema, tipo, externo);

-- Primeiro acesso: convite, código de uso único e login dos aplicativos de IA (OAuth 2.1).
-- Códigos e tokens ficam só como sha256.

CREATE TABLE codigo_acesso (
    hash       TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    escopo     TEXT NOT NULL CHECK (escopo IN ('total', 'leitura')),
    convite    TEXT NOT NULL REFERENCES link(hash),
    expira_em  TEXT NOT NULL,
    usado_em   TEXT
);

CREATE TABLE app_ia (                        -- Claude, ChatGPT…: cadastro automático (RFC 7591)
    id         TEXT PRIMARY KEY,
    dados      TEXT NOT NULL,
    criado_em  TEXT NOT NULL
);

CREATE TABLE autorizacao (                   -- vive minutos: do "conectar" até o token
    hash       TEXT PRIMARY KEY,
    etapa      TEXT NOT NULL CHECK (etapa IN ('pedido', 'codigo')),
    app_id     TEXT NOT NULL REFERENCES app_ia(id),
    dados      TEXT NOT NULL,
    pessoa_id  TEXT REFERENCES pessoa(id),
    escopo     TEXT,
    expira_em  TEXT NOT NULL
);

CREATE TABLE renovacao (                     -- refresh token, trocado a cada uso
    hash       TEXT PRIMARY KEY,
    conexao    TEXT NOT NULL,                -- a mesma do começo ao fim, para revogar tudo junto
    app_id     TEXT NOT NULL REFERENCES app_ia(id),
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    escopo     TEXT NOT NULL,
    expira_em  TEXT NOT NULL,
    trocada_em TEXT
);
CREATE INDEX renovacao_conexao ON renovacao (conexao);

-- Diário de Justiça Eletrônico Nacional (DJEN): o que já foi lido, o que falhou e o que se procura.

CREATE TABLE publicacao_externa (            -- o mesmo item, por qualquer caminho, entra uma vez
    codigo      TEXT PRIMARY KEY,            -- id no DJEN
    nota_id     TEXT REFERENCES nota(id),    -- vazio: já estava no Pauta, lançada à mão
    achada_por  TEXT NOT NULL,
    lida_em     TEXT NOT NULL
);

CREATE TABLE diario_fonte (                  -- 'OAB RN 1234' ou 'caderno TJRN'
    chave        TEXT PRIMARY KEY,
    coberta_ate  TEXT,                       -- último dia lido por inteiro
    lida_em      TEXT,
    aviso        TEXT,
    erro         TEXT
);

CREATE TABLE diario_padrao (                 -- o que procurar no texto do caderno, além da OAB
    nome        TEXT PRIMARY KEY,
    padrao      TEXT NOT NULL,
    exemplo     TEXT NOT NULL,               -- trecho que o padrão tem de achar
    criado_por  TEXT NOT NULL REFERENCES pessoa(id),
    criado_em   TEXT NOT NULL
);

-- Histórico do DJEN (até 5 anos): períodos a ler e processos que apareceram neles.

CREATE TABLE diario_historico (
    oab        TEXT NOT NULL,
    de         TEXT NOT NULL,
    ate        TEXT NOT NULL,
    achadas    INTEGER,
    estranhas  INTEGER NOT NULL DEFAULT 0,   -- vieram num formato que não deu para ler
    lida_em    TEXT,                         -- vazio: falta ler
    PRIMARY KEY (oab, de)
);

CREATE TABLE processo_achado (
    numero       TEXT PRIMARY KEY,           -- como o tribunal escreve
    tribunal     TEXT,
    orgao        TEXT,
    classe       TEXT,
    partes       TEXT,
    cliente      TEXT,                       -- só quando a publicação deixa claro quem é
    oab          TEXT NOT NULL,              -- de quem, na equipe, foi a última publicação
    sigiloso     INTEGER NOT NULL DEFAULT 0,
    primeira     TEXT NOT NULL,
    ultima       TEXT NOT NULL,
    publicacoes  INTEGER NOT NULL,
    provavel     TEXT,                       -- a parte que o texto liga ao nosso advogado (R-188)
    oabs         TEXT NOT NULL DEFAULT ''    -- todos os nossos no processo: "RN 1234;RN 5678" (R-215)
);

-- O que a pessoa já respondeu sobre quem aparece no diário (R-188).

CREATE TABLE parte_dita (                    -- "é cliente" ou "é a parte contrária", uma vez só
    nome      TEXT PRIMARY KEY,              -- sem acento e sem caixa
    cliente   INTEGER NOT NULL,
    dita_por  TEXT NOT NULL REFERENCES pessoa (id),
    dita_em   TEXT NOT NULL
);

-- IAs que trabalham para o escritório e as regras "quando chegar X, peça Y" (R-137, R-260).

CREATE TABLE ia (
    pessoa_id      TEXT PRIMARY KEY REFERENCES pessoa(id),
    responsavel_id TEXT NOT NULL REFERENCES pessoa(id),   -- quem responde por ela (R-134)
    faz            TEXT NOT NULL,
    triagem        INTEGER NOT NULL DEFAULT 0,            -- sugere destino para o que chega
    criada_em      TEXT NOT NULL
);

CREATE TABLE regra (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL UNIQUE,
    quando       TEXT NOT NULL,             -- nome do que o Pauta reconhece, ou um trecho
    instrucoes   TEXT NOT NULL,
    quem_id      TEXT REFERENCES pessoa(id),      -- vazio: o responsável pelo caso
    revisor_id   TEXT REFERENCES pessoa(id),      -- vazio: o responsável pelo caso
    dias         INTEGER NOT NULL,
    ativo        INTEGER NOT NULL DEFAULT 1,
    criado_por   TEXT NOT NULL REFERENCES pessoa(id),
    criado_em    TEXT NOT NULL
);

CREATE TABLE regra_disparo (              -- a mesma publicação dispara cada regra uma vez
    regra_id    TEXT NOT NULL REFERENCES regra(id),
    nota_id     TEXT NOT NULL REFERENCES nota(id),
    tarefa_id   TEXT NOT NULL REFERENCES nota(id),
    quando      TEXT NOT NULL,
    PRIMARY KEY (regra_id, nota_id)
);
CREATE INDEX regra_disparo_tarefa ON regra_disparo (tarefa_id);

-- a cada leitura de uma IA, o acesso sai das tarefas abertas dela
CREATE INDEX nota_quem ON nota (json_extract(campos_json, '$.quem')) WHERE tipo = 'tarefa';

-- Regras de triagem do escritório (R-203). Sem linha ativa, vale o padrão da versão. As antigas ficam.
CREATE TABLE triagem (
    versao      INTEGER PRIMARY KEY AUTOINCREMENT,
    regras_json TEXT NOT NULL,             -- o conjunto inteiro: atualizar o Pauta não mexe nele
    base        INTEGER NOT NULL,          -- a versão do padrão que a casa já viu
    criada_por  TEXT NOT NULL REFERENCES pessoa(id),
    criada_em   TEXT NOT NULL,
    ativa       INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX triagem_ativa ON triagem (ativa) WHERE ativa = 1;

-- IAs de fora, ligadas por um endereço em vez do MCP (R-227 a R-233). O endereço é um `link` de
-- modelo 'agente', no nome da própria IA; aqui ficam o que ela fez e os nomes que não viu.

CREATE TABLE ia_uso (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    pessoa_id     TEXT NOT NULL REFERENCES pessoa (id),
    quando        TEXT NOT NULL,
    dia           TEXT NOT NULL,              -- dia do escritório: o limite é por dia
    acao          TEXT NOT NULL,              -- leu | entregou | perguntou | enviou
    nota_id       TEXT REFERENCES nota (id),
    importacao_id TEXT REFERENCES importacao (id)
);
CREATE INDEX ia_uso_do_dia ON ia_uso (pessoa_id, dia);

-- "[Cliente 1]" é quem, nesta tarefa. Fica guardado para a entrega voltar com o nome certo.
CREATE TABLE ia_nomes (
    pessoa_id TEXT NOT NULL REFERENCES pessoa (id),
    nota_id   TEXT NOT NULL REFERENCES nota (id),
    trocas    TEXT NOT NULL,                  -- JSON: rótulo → valor
    PRIMARY KEY (pessoa_id, nota_id)
);

-- Piloto: protocolo por uma extensão e cópias de segurança.

CREATE TABLE extensao (
    id           TEXT PRIMARY KEY,
    nome         TEXT NOT NULL,
    porta        TEXT NOT NULL,               -- executor_tribunal/v1
    hash         TEXT NOT NULL UNIQUE,        -- do token dela
    ligada_por   TEXT NOT NULL REFERENCES pessoa(id),
    ligada_em    TEXT NOT NULL,
    vista_em     TEXT,
    desligada_em TEXT
);
CREATE UNIQUE INDEX extensao_porta ON extensao (porta) WHERE desligada_em IS NULL;

CREATE TABLE protocolo (
    id           TEXT PRIMARY KEY,
    trabalho_id  TEXT NOT NULL REFERENCES nota(id),
    processo_id  TEXT NOT NULL REFERENCES nota(id),
    arquivos     TEXT NOT NULL,               -- ids dos documentos, a peça primeiro
    pedido_por   TEXT NOT NULL REFERENCES pessoa(id),   -- quem mandou e assina
    situacao     TEXT NOT NULL CHECK (situacao IN
        ('aguardando', 'em_andamento', 'conferir', 'protocolado', 'falhou', 'cancelado')),
    extensao_id  TEXT REFERENCES extensao(id),
    andamento    TEXT,
    criado_em    TEXT NOT NULL,
    mudou_em     TEXT NOT NULL
);
-- um pedido vivo por trabalho: dois protocolos da mesma peça é erro caro
CREATE UNIQUE INDEX protocolo_vivo ON protocolo (trabalho_id)
    WHERE situacao IN ('aguardando', 'em_andamento', 'conferir');

CREATE TABLE copia (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    quando    TEXT NOT NULL,
    arquivo   TEXT,
    tamanho   INTEGER,
    erro      TEXT,
    fora_em   TEXT,                           -- última vez que a cópia saiu deste servidor
    ensaiada_em TEXT                          -- ensaio de volta (R-159)
);

-- Juntar repetidos e corrigir vários de uma vez: ensaio, ok da pessoa e volta.
CREATE TABLE arrumacao (
    id          TEXT PRIMARY KEY,
    origem      TEXT NOT NULL,               -- 'conversa' ou 'tela'
    pedido      TEXT NOT NULL,               -- JSON
    resultado   TEXT NOT NULL,               -- JSON: o ensaio; depois de feita, o que mudou
    situacao    TEXT NOT NULL DEFAULT 'espera'
                CHECK (situacao IN ('espera', 'feita', 'desfeita', 'descartada')),
    pessoa_id   TEXT NOT NULL REFERENCES pessoa(id),
    criada_em   TEXT NOT NULL,
    feita_em    TEXT
);

CREATE TABLE arrumacao_item (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    arrumacao_id TEXT NOT NULL REFERENCES arrumacao(id),
    nota_id      TEXT NOT NULL REFERENCES nota(id),
    antes        TEXT NOT NULL,              -- JSON, para desfazer
    depois       TEXT NOT NULL
);
CREATE INDEX arrumacao_item_de ON arrumacao_item (arrumacao_id);

CREATE TABLE nao_repetida (                  -- a pessoa olhou e disse: são diferentes
    a   TEXT NOT NULL,
    b   TEXT NOT NULL,
    por TEXT NOT NULL REFERENCES pessoa(id),
    em  TEXT NOT NULL,
    PRIMARY KEY (a, b)
);

-- Falha nunca calada (R-161 a R-164) e chamados (R-166).

CREATE TABLE rotina (                        -- o último erro de cada robô, até ele voltar a dar certo
    nome   TEXT PRIMARY KEY,
    erro   TEXT NOT NULL,
    desde  TEXT NOT NULL
);

CREATE TABLE aviso_fora (                    -- o que já foi avisado fora do Pauta (celular, grupo)
    chave       TEXT PRIMARY KEY,            -- diario, copia…; '_canal' guarda a falha do próprio aviso
    avisado_em  TEXT NOT NULL,
    erro        TEXT
);

CREATE TABLE chamado (
    id         TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa (id),
    tipo       TEXT NOT NULL,                -- erro, ideia
    titulo     TEXT NOT NULL,
    texto      TEXT NOT NULL,
    criado_em  TEXT NOT NULL,
    enviado_em TEXT,
    url        TEXT,
    erro       TEXT
);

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
    tentar_em     TEXT,
    resumo        TEXT                -- resumo da manhã (R-211): HH:MM, ou nada
);

-- O que já saiu, para nada ir duas vezes. Sem o texto: só a chave.
CREATE TABLE aviso_enviado (
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    chave      TEXT NOT NULL,
    enviado_em TEXT NOT NULL,
    PRIMARY KEY (pessoa_id, chave)
);

-- Código curto de caso e de possível cliente, para o assunto do e-mail (R-216). O número nunca
-- volta a ser usado: um e-mail antigo não pode cair no caso de outra pessoa.
CREATE TABLE codigo_curto (
    tipo    TEXT NOT NULL,                      -- caso | lead
    numero  INTEGER NOT NULL,
    nota_id TEXT NOT NULL UNIQUE REFERENCES nota (id),
    PRIMARY KEY (tipo, numero)
);

-- O painel de cada pessoa: só o que ela mudou no padrão do papel dela (R-222, D-117).
CREATE TABLE painel (
    pessoa_id TEXT PRIMARY KEY REFERENCES pessoa (id),
    ajuste    TEXT NOT NULL,     -- JSON: ordem, tirados, filtros e consultas fixadas
    mudado_em TEXT NOT NULL
);

-- Em quais ferramentas as IAs erram (R-240). Só contagem por dia: nem o que foi pedido, nem quem.

CREATE TABLE uso_mcp (
    dia        TEXT NOT NULL,
    programa   TEXT NOT NULL,              -- o aplicativo conectado: Claude, ChatGPT…
    ferramenta TEXT NOT NULL,
    resultado  TEXT NOT NULL,              -- certa | parametro | desconhecida | falhou | código do ErroPauta
    vezes      INTEGER NOT NULL,
    PRIMARY KEY (dia, programa, ferramenta, resultado)
);

-- Limites deste escritório (R-244). Só quem cuida do servidor muda, com `pauta plano`.
-- Sem linha: servidor do próprio escritório, sem cota. Em qualquer número, 0 é sem limite.
CREATE TABLE plano (
    unico      INTEGER PRIMARY KEY CHECK (unico = 1),
    nome       TEXT NOT NULL,
    banco_mb   INTEGER NOT NULL,
    pessoas    INTEGER NOT NULL,
    por_minuto INTEGER NOT NULL,
    por_dia    INTEGER NOT NULL,
    desde      TEXT NOT NULL
);
