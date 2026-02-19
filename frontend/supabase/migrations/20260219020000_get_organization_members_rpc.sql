-- =============================================================
-- RPC: get_organization_members
--
-- Returns organization members with email from auth.users.
-- SECURITY DEFINER allows safe access to auth.users without
-- duplicating email into the profile table.
-- Only accessible by authenticated users who are members of
-- the target organization.
-- =============================================================

CREATE OR REPLACE FUNCTION public.get_organization_members(target_org_id uuid)
RETURNS TABLE (
  id uuid,
  user_id uuid,
  role text,
  created_at timestamptz,
  display_name text,
  avatar_url text,
  email text
)
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
STABLE
AS $$
BEGIN
  -- Verify caller is a member of the organization
  IF NOT public.is_org_member(target_org_id) THEN
    RAISE EXCEPTION 'Not a member of this organization';
  END IF;

  RETURN QUERY
  SELECT
    om.id,
    om.user_id,
    om.role::text,
    om.created_at,
    p.display_name::text,
    p.avatar_url::text,
    u.email::text
  FROM public.organization_member om
  JOIN public.profile p ON p.id = om.user_id
  JOIN auth.users u ON u.id = om.user_id
  WHERE om.organization_id = target_org_id
  ORDER BY om.created_at;
END;
$$;

REVOKE EXECUTE ON FUNCTION public.get_organization_members(uuid) FROM anon;
GRANT EXECUTE ON FUNCTION public.get_organization_members(uuid) TO authenticated;
