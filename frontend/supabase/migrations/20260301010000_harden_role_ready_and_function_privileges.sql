-- =============================================================
-- Security hardening for multi-tenant backend-only access
--
-- Goals:
-- 1) Enforce backend-only direct access for "RoleReady" schema tables.
-- 2) Eliminate implicit PUBLIC execute privileges on sensitive functions.
-- =============================================================

-- -------------------------------------------------------------
-- A. RoleReady schema/table privileges (backend service_role only)
-- -------------------------------------------------------------

REVOKE USAGE ON SCHEMA "RoleReady" FROM anon;
REVOKE USAGE ON SCHEMA "RoleReady" FROM authenticated;

REVOKE ALL ON ALL TABLES IN SCHEMA "RoleReady" FROM anon;
REVOKE ALL ON ALL TABLES IN SCHEMA "RoleReady" FROM authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA "RoleReady" FROM anon;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA "RoleReady" FROM authenticated;

GRANT USAGE ON SCHEMA "RoleReady" TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "RoleReady" TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA "RoleReady" TO service_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" REVOKE ALL ON TABLES FROM anon;
ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" REVOKE ALL ON TABLES FROM authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" REVOKE ALL ON SEQUENCES FROM anon;
ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" REVOKE ALL ON SEQUENCES FROM authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA "RoleReady" GRANT USAGE, SELECT ON SEQUENCES TO service_role;

-- -------------------------------------------------------------
-- B. Function execute privileges (explicit allow-list)
-- -------------------------------------------------------------

-- Helper functions used by RLS policies.
REVOKE EXECUTE ON FUNCTION public.is_org_member(uuid) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.is_org_admin(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_org_member(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_org_admin(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_org_member(uuid) TO service_role;
GRANT EXECUTE ON FUNCTION public.is_org_admin(uuid) TO service_role;

-- Service operation: service_role only.
REVOKE EXECUTE ON FUNCTION public.create_organization(text, text, text, text) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.create_organization(text, text, text, text) FROM authenticated;
REVOKE EXECUTE ON FUNCTION public.create_organization(text, text, text, text) FROM anon;
GRANT EXECUTE ON FUNCTION public.create_organization(text, text, text, text) TO service_role;

-- Authenticated user RPC.
REVOKE EXECUTE ON FUNCTION public.accept_pending_invitations() FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.accept_pending_invitations() FROM anon;
GRANT EXECUTE ON FUNCTION public.accept_pending_invitations() TO authenticated;

-- Authenticated user RPC.
REVOKE EXECUTE ON FUNCTION public.get_organization_members(uuid) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.get_organization_members(uuid) FROM anon;
GRANT EXECUTE ON FUNCTION public.get_organization_members(uuid) TO authenticated;

-- Invitation preview must stay public for pre-login invite page.
REVOKE EXECUTE ON FUNCTION public.get_invitation_by_token(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_invitation_by_token(uuid) TO anon;
GRANT EXECUTE ON FUNCTION public.get_invitation_by_token(uuid) TO authenticated;
