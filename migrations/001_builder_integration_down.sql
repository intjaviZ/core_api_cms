-- Migración 001: Integración con builder-sites (DOWN)

ALTER TABLE publications
  DROP COLUMN IF EXISTS published_by_name;

ALTER TABLE publications
  DROP COLUMN IF EXISTS frozen_template;

ALTER TABLE templates
  DROP COLUMN IF EXISTS config;
