-- Add status column to the project table for pipeline state tracking.
-- Valid values: created, ingesting, ingestion_completed, generating_assets, completed, failed

ALTER TABLE "RoleReady"."project"
  ADD COLUMN IF NOT EXISTS "status" TEXT NOT NULL DEFAULT 'created';
