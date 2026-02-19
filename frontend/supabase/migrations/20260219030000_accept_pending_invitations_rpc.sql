-- =============================================================
-- RPC: accept_pending_invitations
--
-- When an existing user is invited to an organization, the
-- handle_new_user trigger does not fire (user already exists).
-- This RPC lets the frontend consume pending invitations for
-- the currently authenticated user on login / app init.
-- =============================================================

CREATE OR REPLACE FUNCTION public.accept_pending_invitations()
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  caller_email text;
  accepted_count integer;
BEGIN
  SELECT email INTO caller_email FROM auth.users WHERE id = auth.uid();
  IF caller_email IS NULL THEN RETURN 0; END IF;

  INSERT INTO public.organization_member (organization_id, user_id, role)
  SELECT i.organization_id, auth.uid(), i.role
  FROM public.invitation i
  WHERE i.email = caller_email
    AND i.status = 'pending'
    AND (i.expires_at IS NULL OR i.expires_at > now())
  ON CONFLICT (organization_id, user_id) DO NOTHING;

  GET DIAGNOSTICS accepted_count = ROW_COUNT;

  UPDATE public.invitation SET status = 'accepted'
  WHERE email = caller_email AND status = 'pending'
    AND (expires_at IS NULL OR expires_at > now());

  RETURN accepted_count;
END;
$$;

-- Only authenticated users can call this
REVOKE EXECUTE ON FUNCTION public.accept_pending_invitations() FROM anon;
GRANT EXECUTE ON FUNCTION public.accept_pending_invitations() TO authenticated;
