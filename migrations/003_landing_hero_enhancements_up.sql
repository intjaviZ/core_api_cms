-- Migración 003: Mejoras del Hero de la Landing Page (UP)

ALTER TABLE landing_profile
    ADD COLUMN IF NOT EXISTS hero_name VARCHAR(100) NOT NULL DEFAULT 'Javier Zárate',
    ADD COLUMN IF NOT EXISTS avatar_image_url TEXT,
    ADD COLUMN IF NOT EXISTS hero_primary_cta JSONB NOT NULL DEFAULT '{"label":"Proyectos","target_type":"section","target":"#proyectos"}'::jsonb,
    ADD COLUMN IF NOT EXISTS hero_secondary_cta JSONB NOT NULL DEFAULT '{"label":"Github","target_type":"external","target":"https://github.com/intjaviZ"}'::jsonb;
