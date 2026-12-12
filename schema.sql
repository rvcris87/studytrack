-- Tabelas do StudyTrack (PostgreSQL / Neon).
-- Cole tudo no SQL Editor do Neon e clique em Run.

CREATE TABLE IF NOT EXISTS usuarios (
    id SERIAL PRIMARY KEY,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    perfil_estudo TEXT DEFAULT 'Personalizado'
);

CREATE TABLE IF NOT EXISTS tarefas (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    materia TEXT,
    prazo TEXT,
    prioridade TEXT DEFAULT 'média',
    status TEXT DEFAULT 'pendente',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS conteudos (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    materia TEXT,
    descricao TEXT,
    status TEXT DEFAULT 'pendente',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS questoes (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    pergunta TEXT NOT NULL,
    materia TEXT,
    tema TEXT,
    nivel TEXT DEFAULT 'médio',
    resposta TEXT,
    status TEXT DEFAULT 'pendente',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS metas (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo TEXT NOT NULL,
    materia TEXT,
    tipo TEXT NOT NULL,
    status TEXT DEFAULT 'pendente',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS flashcards (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    frente TEXT NOT NULL,
    verso TEXT NOT NULL,
    materia TEXT,
    status TEXT DEFAULT 'novo',
    created_at TEXT,
    proxima_revisao TEXT,
    intervalo INTEGER DEFAULT 1,
    facilidade REAL DEFAULT 2.5,
    revisoes INTEGER DEFAULT 0,
    ultima_revisao TEXT
);
