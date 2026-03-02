-- Enable Supabase Realtime on the project table so the frontend can subscribe
-- to pipeline status changes instead of polling.

ALTER TABLE "RoleReady"."project" REPLICA IDENTITY FULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_publication_tables
    WHERE pubname = 'supabase_realtime'
      AND schemaname = 'RoleReady'
      AND tablename = 'project'
  ) THEN
    ALTER PUBLICATION supabase_realtime ADD TABLE "RoleReady"."project";
  END IF;
END $$;
