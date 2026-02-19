-- =============================================================
-- RPC: get_invitation_by_token
--
-- Public-facing function that returns invitation details for
-- the /invite landing page. Accessible by both anon and
-- authenticated users so unauthenticated visitors can preview
-- the organization before signing in.
-- =============================================================

CREATE TYPE public.invitation_preview AS (
  organization_name text,
  organization_logo_url text,
  role text,
  email text,
  status text,
  expires_at timestamptz
);

CREATE OR REPLACE FUNCTION public.get_invitation_by_token(invite_token uuid)
RETURNS public.invitation_preview
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
STABLE
AS $$
DECLARE
  result public.invitation_preview;
BEGIN
  SELECT
    o.name,
    o.logo_url,
    i.role,
    i.email,
    CASE
      WHEN i.status = 'pending' AND i.expires_at IS NOT NULL AND i.expires_at <= now()
        THEN 'expired'
      ELSE i.status
    END,
    i.expires_at
  INTO result
  FROM public.invitation i
  JOIN public.organization o ON o.id = i.organization_id
  WHERE i.token = invite_token;

  RETURN result;
END;
$$;

-- Allow both anon and authenticated access
GRANT EXECUTE ON FUNCTION public.get_invitation_by_token(uuid) TO anon;
GRANT EXECUTE ON FUNCTION public.get_invitation_by_token(uuid) TO authenticated;
