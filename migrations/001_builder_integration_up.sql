-- Migración 001: Integración con builder-sites (UP)

-- Configuración no-code de la plantilla (la consume el Builder). Las columnas html y css NO se tocan.
ALTER TABLE templates
  ADD COLUMN IF NOT EXISTS config JSONB NOT NULL DEFAULT
  '{"regions":["site_header","article_header","content","site_footer"],"theme":{"font":"sans","accent":"#4f35d2","max_width":"medium"}}'::jsonb;

-- Copia congelada de la configuración al publicar: editar una plantilla no cambia lo ya publicado
ALTER TABLE publications
  ADD COLUMN IF NOT EXISTS frozen_template JSONB;

UPDATE publications p
SET frozen_template = t.config
FROM templates t
WHERE t.template_id = p.template_id
  AND p.frozen_template IS NULL;

ALTER TABLE publications
  ALTER COLUMN frozen_template SET NOT NULL;

-- Quién publicó (autor que se muestra en la página); inmutable
ALTER TABLE publications
  ADD COLUMN IF NOT EXISTS published_by_name VARCHAR(100);
