-- Enable Supabase Realtime on the job table so the frontend can subscribe
-- to job status changes via postgres_changes instead of polling.

ALTER TABLE "RoleReady"."job" REPLICA IDENTITY FULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_publication_tables
    WHERE pubname = 'supabase_realtime'
      AND schemaname = 'RoleReady'
      AND tablename = 'job'
  ) THEN
    ALTER PUBLICATION supabase_realtime ADD TABLE "RoleReady"."job";
  END IF;
END $$;
