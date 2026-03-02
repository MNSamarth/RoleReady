-- Add 'tts_generation' to the job_type check constraint

ALTER TABLE "RoleReady"."job"
  DROP CONSTRAINT IF EXISTS "job_job_type_check";

ALTER TABLE "RoleReady"."job"
  ADD CONSTRAINT "job_job_type_check"
  CHECK (job_type IN ('github_ingestion', 'document_ingestion', 'infographic_generation', 'tts_generation'));
