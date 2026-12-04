-- Migración 000: Esquema inicial de PostgreSQL para JAZCREAM Core API (UP)
-- Idempotente: puede ejecutarse sobre una base de datos vacía o ya inicializada.

CREATE TABLE IF NOT EXISTS admins (
    admin_id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'INACTIVE')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS categories (
    category_id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    slug VARCHAR(80) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS templates (
    template_id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    html TEXT NOT NULL,
    css TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS drafts (
    draft_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(80) NOT NULL UNIQUE,
    meta_description TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    template_id INTEGER NOT NULL REFERENCES templates(template_id) ON DELETE RESTRICT,
    content_blocks JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_drafts_category_id ON drafts (category_id);
CREATE INDEX IF NOT EXISTS idx_drafts_created_at ON drafts (created_at DESC);

CREATE TABLE IF NOT EXISTS publications (
    publication_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(80) NOT NULL UNIQUE,
    meta_description TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    template_id INTEGER NOT NULL REFERENCES templates(template_id) ON DELETE RESTRICT,
    content_blocks JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(20) NOT NULL DEFAULT 'PUBLISHED' CHECK (status IN ('PUBLISHED', 'ARCHIVED')),
    public_url TEXT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    archived_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_publications_status ON publications (status);
CREATE INDEX IF NOT EXISTS idx_publications_category_id ON publications (category_id);
CREATE INDEX IF NOT EXISTS idx_publications_published_at ON publications (published_at DESC);
