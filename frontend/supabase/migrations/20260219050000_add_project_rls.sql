-- =============================================================
-- Enable RLS on "RoleReady".project and add access policies
--
-- SELECT: any authenticated org member can view projects
-- INSERT / UPDATE: only org admins can create or edit projects
-- =============================================================

-- 1. Enable RLS

ALTER TABLE "RoleReady".project ENABLE ROW LEVEL SECURITY;

-- 2. Grant schema + table access to authenticated role

GRANT USAGE ON SCHEMA "RoleReady" TO authenticated;
GRANT SELECT, INSERT, UPDATE ON "RoleReady".project TO authenticated;

-- 3. Policies (reuse existing SECURITY DEFINER helpers)

CREATE POLICY "members can view org projects"
  ON "RoleReady".project FOR SELECT
  TO authenticated
  USING (public.is_org_member(organization_id));

CREATE POLICY "admins can create projects"
  ON "RoleReady".project FOR INSERT
  TO authenticated
  WITH CHECK (public.is_org_admin(organization_id));

CREATE POLICY "admins can update projects"
  ON "RoleReady".project FOR UPDATE
  TO authenticated
  USING (public.is_org_admin(organization_id));
