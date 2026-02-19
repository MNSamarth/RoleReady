-- Job tracking table for async backend operations
CREATE TABLE IF NOT EXISTS "RoleReady"."job" (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES "RoleReady"."project"(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  job_type TEXT NOT NULL CHECK (job_type IN ('github_ingestion', 'document_ingestion', 'infographic_generation')),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Index for querying jobs by project
CREATE INDEX idx_job_project_id ON "RoleReady"."job"(project_id);
CREATE INDEX idx_job_project_type ON "RoleReady"."job"(project_id, job_type);

-- Enable RLS
ALTER TABLE "RoleReady"."job" ENABLE ROW LEVEL SECURITY;

-- Members of the project's organization can read jobs
CREATE POLICY "org_members_can_read_jobs"
  ON "RoleReady"."job"
  FOR SELECT
  USING (
    EXISTS (
      SELECT 1
      FROM "RoleReady"."project" p
      JOIN public.organization_member om
        ON om.organization_id = p.organization_id
      WHERE p.id = "RoleReady"."job".project_id
        AND om.user_id = auth.uid()
    )
  );
