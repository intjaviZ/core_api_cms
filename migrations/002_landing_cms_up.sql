-- Migración 002: Módulo Gestor de Landing Page (UP)

-- 1. Perfil principal de la landing (registro único id = 1)
CREATE TABLE IF NOT EXISTS landing_profile (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    h1 VARCHAR(140) NOT NULL DEFAULT '',
    meta_description VARCHAR(320) NOT NULL DEFAULT '',
    hero_segments JSONB NOT NULL DEFAULT '[]'::jsonb,
    about_paragraphs JSONB NOT NULL DEFAULT '[]'::jsonb,
    public_url TEXT,
    checksum_sha256 VARCHAR(64),
    published_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by INTEGER REFERENCES admins(admin_id) ON DELETE SET NULL
);

INSERT INTO landing_profile (id, h1, hero_segments, about_paragraphs)
VALUES (1, '', '[]'::jsonb, '[]'::jsonb)
ON CONFLICT (id) DO NOTHING;

-- 2. Equipo de herramientas (tarjetas con nombre e imagen)
CREATE TABLE IF NOT EXISTS landing_tools (
    tool_id SERIAL PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    image_url TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Tarjetas de experiencia (título con enlace al repo/sitio, año, descripción y tecnologías)
CREATE TABLE IF NOT EXISTS landing_experiences (
    experience_id SERIAL PRIMARY KEY,
    title VARCHAR(140) NOT NULL,
    project_url TEXT NOT NULL,
    year VARCHAR(20) NOT NULL,
    description TEXT NOT NULL,
    technologies JSONB NOT NULL DEFAULT '[]'::jsonb,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Tarjetas de presentaciones (imagen, tipo de evento, nombre y descripción)
CREATE TABLE IF NOT EXISTS landing_presentations (
    presentation_id SERIAL PRIMARY KEY,
    name VARCHAR(140) NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    description TEXT NOT NULL,
    image_url TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
