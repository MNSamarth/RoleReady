-- =============================================================
-- Persist generated assets for automatic pipeline
--
-- 1) project_infographic: keep generated text outline
-- 2) project_mindmap: store generated Mermaid output
-- =============================================================

ALTER TABLE "RoleReady"."project_infographic"
  ADD COLUMN IF NOT EXISTS "infographic_text" text;

CREATE TABLE IF NOT EXISTS "RoleReady"."project_mindmap" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id uuid NOT NULL UNIQUE REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  mermaid text NOT NULL,
  retrieved_count integer NOT NULL DEFAULT 0,
  warning text,
  sources jsonb NOT NULL DEFAULT '[]'::jsonb,
  is_processed boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_project_mindmap_project_id
  ON "RoleReady"."project_mindmap"(project_id);

REVOKE ALL ON TABLE "RoleReady"."project_mindmap" FROM anon;
REVOKE ALL ON TABLE "RoleReady"."project_mindmap" FROM authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "RoleReady"."project_mindmap" TO service_role;
