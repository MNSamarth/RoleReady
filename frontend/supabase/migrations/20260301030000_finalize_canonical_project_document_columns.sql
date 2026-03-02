-- =============================================================
-- Finalize canonical column names (strict)
--
-- This migration is intentionally idempotent and acts as a
-- final convergence step even if earlier normalization migrations
-- were applied with different contents.
-- =============================================================

-- ---- project ----

ALTER TABLE "RoleReady"."project"
  ADD COLUMN IF NOT EXISTS title text,
  ADD COLUMN IF NOT EXISTS description text;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = 'RoleReady'
      AND table_name = 'project'
      AND column_name = 'project_name'
  ) THEN
    UPDATE "RoleReady"."project"
    SET title = COALESCE(title, project_name)
    WHERE title IS NULL;
  END IF;
END $$;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = 'RoleReady'
      AND table_name = 'project'
      AND column_name = 'project_description'
  ) THEN
    UPDATE "RoleReady"."project"
    SET description = COALESCE(description, project_description)
    WHERE description IS NULL;
  END IF;
END $$;

UPDATE "RoleReady"."project" SET title = 'Untitled project' WHERE title IS NULL;
UPDATE "RoleReady"."project" SET description = '' WHERE description IS NULL;

ALTER TABLE "RoleReady"."project"
  ALTER COLUMN title SET NOT NULL,
  ALTER COLUMN description SET NOT NULL;

ALTER TABLE "RoleReady"."project"
  DROP COLUMN IF EXISTS project_name,
  DROP COLUMN IF EXISTS project_description;

-- ---- document ----

ALTER TABLE "RoleReady"."document"
  ADD COLUMN IF NOT EXISTS filename text,
  ADD COLUMN IF NOT EXISTS chunk_index integer NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = 'RoleReady'
      AND table_name = 'document'
      AND column_name = 'type'
  ) THEN
    UPDATE "RoleReady"."document"
    SET filename = COALESCE(filename, type)
    WHERE filename IS NULL;
  END IF;
END $$;

UPDATE "RoleReady"."document" SET filename = 'unknown' WHERE filename IS NULL;

ALTER TABLE "RoleReady"."document"
  ALTER COLUMN filename SET NOT NULL;

ALTER TABLE "RoleReady"."document"
  DROP COLUMN IF EXISTS type;
