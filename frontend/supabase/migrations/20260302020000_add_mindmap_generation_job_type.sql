-- Add mindmap_generation to the job_type constraint so mindmap generation
-- can be tracked via the unified job system.

ALTER TABLE "RoleReady"."job" DROP CONSTRAINT IF EXISTS "job_job_type_check";
ALTER TABLE "RoleReady"."job" ADD CONSTRAINT "job_job_type_check"
  CHECK (job_type IN (
    'github_ingestion',
    'document_ingestion',
    'infographic_generation',
    'mindmap_generation',
    'tts_generation'
  ));
