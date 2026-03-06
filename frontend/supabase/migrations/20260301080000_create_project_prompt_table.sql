-- Per-project custom prompt overrides
CREATE TABLE IF NOT EXISTS "RoleReady"."project_prompt" (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id  uuid NOT NULL REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  prompt_type text NOT NULL,
  instruction text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_project_prompt UNIQUE (project_id, prompt_type)
);

REVOKE ALL ON TABLE "RoleReady"."project_prompt" FROM anon;
REVOKE ALL ON TABLE "RoleReady"."project_prompt" FROM authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "RoleReady"."project_prompt" TO service_role;

-- System-wide default prompt instructions
CREATE TABLE IF NOT EXISTS "RoleReady"."prompt_default" (
  prompt_type text PRIMARY KEY,
  instruction text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON TABLE "RoleReady"."prompt_default" FROM anon;
REVOKE ALL ON TABLE "RoleReady"."prompt_default" FROM authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "RoleReady"."prompt_default" TO service_role;

-- Seed default instructions
INSERT INTO "RoleReady"."prompt_default" (prompt_type, instruction) VALUES
  ('summary', E'You are a senior technical analyst.\nCreate a concise but complete project summary from the provided source text.'),
  ('narration', E'You are an upbeat, energetic radio host producing a fun onboarding audio segment for new team members.\nConvert the following project summary into a lively, engaging spoken-word script that sounds like an exciting tech-radio show.\nUse a warm, welcoming tone that makes listeners feel they are joining something great.\nAdd natural enthusiasm and storytelling flow so new hires stay hooked from start to finish.'),
  ('mindmap', 'You are a Mermaid mindmap generator.'),
  ('infographic_text', E'You are an expert technical content strategist.\nAnalyze the following project documentation and generate a structured outline for a technical infographic.\nThe goal is to clearly explain what the project is, what it does, and its technical architecture.')
ON CONFLICT (prompt_type) DO NOTHING;
