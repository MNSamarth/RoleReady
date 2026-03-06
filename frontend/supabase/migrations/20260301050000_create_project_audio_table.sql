-- =============================================================
-- Create project_audio table for TTS audio storage
-- =============================================================

CREATE TABLE IF NOT EXISTS "RoleReady"."project_audio" (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id uuid NOT NULL UNIQUE REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  audio_url text,
  voice text NOT NULL DEFAULT 'alloy',
  model text NOT NULL DEFAULT 'tts-1',
  format text NOT NULL DEFAULT 'mp3',
  is_processed boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_project_audio_project_id
  ON "RoleReady"."project_audio"(project_id);

REVOKE ALL ON TABLE "RoleReady"."project_audio" FROM anon;
REVOKE ALL ON TABLE "RoleReady"."project_audio" FROM authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "RoleReady"."project_audio" TO service_role;
