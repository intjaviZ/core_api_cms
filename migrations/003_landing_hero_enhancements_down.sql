-- Migración 003: Mejoras del Hero de la Landing Page (DOWN)

ALTER TABLE landing_profile
    DROP COLUMN IF EXISTS hero_secondary_cta,
    DROP COLUMN IF EXISTS hero_primary_cta,
    DROP COLUMN IF EXISTS avatar_image_url,
    DROP COLUMN IF EXISTS hero_name;
