-- =============================================================
-- Fix infinite recursion in RLS policies
--
-- Problem: organization_member SELECT policy references itself,
-- and organization/invitation policies reference organization_member
-- which triggers the same self-referential SELECT RLS → infinite loop.
--
-- Solution: SECURITY DEFINER helper functions that bypass RLS
-- when checking membership/admin status.
-- =============================================================

-- 1. Helper functions (SECURITY DEFINER = bypass RLS)

CREATE OR REPLACE FUNCTION public.is_org_member(check_org_id uuid)
RETURNS boolean
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.organization_member
    WHERE organization_id = check_org_id
      AND user_id = auth.uid()
  );
$$;

CREATE OR REPLACE FUNCTION public.is_org_admin(check_org_id uuid)
RETURNS boolean
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.organization_member
    WHERE organization_id = check_org_id
      AND user_id = auth.uid()
      AND role = 'admin'
  );
$$;

-- 2. Drop all affected policies

-- organization_member policies
DROP POLICY IF EXISTS "members can view org members"    ON public.organization_member;
DROP POLICY IF EXISTS "admins can insert members"       ON public.organization_member;
DROP POLICY IF EXISTS "admins can delete members"       ON public.organization_member;

-- organization policies
DROP POLICY IF EXISTS "members can view their organization" ON public.organization;
DROP POLICY IF EXISTS "admins can update their organization" ON public.organization;

-- invitation policies
DROP POLICY IF EXISTS "admins can view org invitations"  ON public.invitation;
DROP POLICY IF EXISTS "admins can create invitations"    ON public.invitation;
DROP POLICY IF EXISTS "admins can revoke invitations"    ON public.invitation;

-- 3. Recreate policies using helper functions

-- ----- organization_member -----

CREATE POLICY "members can view org members"
  ON public.organization_member FOR SELECT
  TO authenticated
  USING (public.is_org_member(organization_id));

CREATE POLICY "admins can insert members"
  ON public.organization_member FOR INSERT
  TO authenticated
  WITH CHECK (public.is_org_admin(organization_id));

CREATE POLICY "admins can delete members"
  ON public.organization_member FOR DELETE
  TO authenticated
  USING (public.is_org_admin(organization_id));

-- ----- organization -----

CREATE POLICY "members can view their organization"
  ON public.organization FOR SELECT
  TO authenticated
  USING (public.is_org_member(id));

CREATE POLICY "admins can update their organization"
  ON public.organization FOR UPDATE
  TO authenticated
  USING (public.is_org_admin(id));

-- ----- invitation -----

CREATE POLICY "admins can view org invitations"
  ON public.invitation FOR SELECT
  TO authenticated
  USING (public.is_org_admin(organization_id));

CREATE POLICY "admins can create invitations"
  ON public.invitation FOR INSERT
  TO authenticated
  WITH CHECK (public.is_org_admin(organization_id));

CREATE POLICY "admins can revoke invitations"
  ON public.invitation FOR DELETE
  TO authenticated
  USING (
    status = 'pending'
    AND public.is_org_admin(organization_id)
  );
