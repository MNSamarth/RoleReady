-- Grant permissions on RoleReady.job table
-- service_role: full CRUD (used by backend via service_role key, bypasses RLS)
-- authenticated: SELECT only (used by frontend via RLS policies)

GRANT USAGE ON SCHEMA "RoleReady" TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON "RoleReady"."job" TO service_role;

GRANT SELECT ON "RoleReady"."job" TO authenticated;
