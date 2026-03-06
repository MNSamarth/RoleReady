-- =============================================================
-- Baseline domain schema snapshot
--
-- This migration must remain idempotent because local environments
-- may replay from scratch while remote has already applied it.
-- =============================================================

CREATE SCHEMA IF NOT EXISTS "RoleReady";
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS "RoleReady"."project" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  title text NOT NULL,
  description text NOT NULL,
  github_link text,
  jira_link text,
  confluence_link text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS "RoleReady"."document" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at timestamptz NOT NULL DEFAULT now(),
  filename text NOT NULL DEFAULT 'unknown',
  content text NOT NULL,
  chunk_index integer NOT NULL DEFAULT 0,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now(),
  project_id uuid REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  processed boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS "RoleReady"."embedding" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id uuid REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  vectors vector,
  chunk_index integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  document_id uuid REFERENCES "RoleReady"."document"(id) ON DELETE SET NULL,
  source text,
  content text
);

CREATE TABLE IF NOT EXISTS "RoleReady"."project_infographic" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  image_url text,
  project_id uuid NOT NULL REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  is_processed boolean NOT NULL DEFAULT false
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_project_infographic_project_id
  ON "RoleReady"."project_infographic"(project_id);

CREATE TABLE IF NOT EXISTS "RoleReady"."project_summary" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id uuid NOT NULL UNIQUE REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  content text,
  status boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
