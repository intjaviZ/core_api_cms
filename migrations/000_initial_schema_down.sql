-- Migración 000: Esquema inicial de PostgreSQL para JAZCREAM Core API (DOWN)
-- Atención: elimina todas las tablas base del CMS.

DROP TABLE IF EXISTS publications;
DROP TABLE IF EXISTS drafts;
DROP TABLE IF EXISTS templates;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS admins;
