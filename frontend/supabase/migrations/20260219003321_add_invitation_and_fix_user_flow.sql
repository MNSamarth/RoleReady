-- =============================================================
-- 1. public.invitation — email-based org invitation
-- =============================================================

CREATE TABLE public.invitation (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email           text NOT NULL,
  organization_id uuid NOT NULL REFERENCES public.organization(id) ON DELETE CASCADE,
  role            text NOT NULL DEFAULT 'member'
                    CHECK (role IN ('admin', 'member')),
  invited_by      uuid REFERENCES public.profile(id) ON DELETE SET NULL,
  token           uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
  status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'accepted', 'expired')),
  expires_at      timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),

  UNIQUE (email, organization_id)
);

COMMENT ON TABLE public.invitation IS 'Pending invitations. Consumed automatically when the invitee signs up.';

CREATE INDEX idx_invitation_email   ON public.invitation (email);
CREATE INDEX idx_invitation_org_id  ON public.invitation (organization_id);
CREATE INDEX idx_invitation_token   ON public.invitation (token);

-- ----- RLS -----

ALTER TABLE public.invitation ENABLE ROW LEVEL SECURITY;

-- Org admins can view invitations for their org
CREATE POLICY "admins can view org invitations"
  ON public.invitation FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_member
      WHERE organization_member.organization_id = invitation.organization_id
        AND organization_member.user_id = auth.uid()
        AND organization_member.role = 'admin'
    )
  );

-- Org admins can create invitations
CREATE POLICY "admins can create invitations"
  ON public.invitation FOR INSERT
  TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.organization_member
      WHERE organization_member.organization_id = invitation.organization_id
        AND organization_member.user_id = auth.uid()
        AND organization_member.role = 'admin'
    )
  );

-- Org admins can revoke (delete) pending invitations
CREATE POLICY "admins can revoke invitations"
  ON public.invitation FOR DELETE
  TO authenticated
  USING (
    status = 'pending'
    AND EXISTS (
      SELECT 1 FROM public.organization_member
      WHERE organization_member.organization_id = invitation.organization_id
        AND organization_member.user_id = auth.uid()
        AND organization_member.role = 'admin'
    )
  );

-- =============================================================
-- 2. Replace handle_new_user() — now consumes invitations
-- =============================================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  -- Create profile
  INSERT INTO public.profile (id, display_name, avatar_url)
  VALUES (
    new.id,
    COALESCE(new.raw_user_meta_data ->> 'full_name', new.email),
    new.raw_user_meta_data ->> 'avatar_url'
  );

  -- Consume pending invitations: create org memberships
  INSERT INTO public.organization_member (organization_id, user_id, role)
  SELECT i.organization_id, new.id, i.role
  FROM public.invitation i
  WHERE i.email = new.email
    AND i.status = 'pending'
    AND (i.expires_at IS NULL OR i.expires_at > now());

  -- Mark consumed invitations as accepted
  UPDATE public.invitation
  SET status = 'accepted'
  WHERE email = new.email
    AND status = 'pending'
    AND (expires_at IS NULL OR expires_at > now());

  RETURN new;
END;
$$;

-- =============================================================
-- 3. Replace create_organization() — service_role only
--    Creates org + invitation for the first admin
-- =============================================================

-- Drop old 3-arg signature before creating the new 4-arg version
DROP FUNCTION IF EXISTS public.create_organization(text, text, text);

CREATE OR REPLACE FUNCTION public.create_organization(
  org_name     text,
  org_slug     text,
  admin_email  text,
  org_logo_url text DEFAULT NULL
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  new_org_id   uuid;
  existing_uid uuid;
BEGIN
  -- Create organization
  INSERT INTO public.organization (name, slug, logo_url)
  VALUES (org_name, org_slug, org_logo_url)
  RETURNING id INTO new_org_id;

  -- Check if this email already has a signed-up user
  SELECT id INTO existing_uid
  FROM auth.users
  WHERE email = admin_email;

  IF existing_uid IS NOT NULL THEN
    -- User exists: directly add as admin
    INSERT INTO public.organization_member (organization_id, user_id, role)
    VALUES (new_org_id, existing_uid, 'admin');
  ELSE
    -- User not yet signed up: create invitation
    INSERT INTO public.invitation (email, organization_id, role)
    VALUES (admin_email, new_org_id, 'admin');
  END IF;

  RETURN new_org_id;
END;
$$;

-- Restrict to service_role only (not callable by authenticated/anon)
REVOKE EXECUTE ON FUNCTION public.create_organization(text, text, text, text) FROM authenticated;
REVOKE EXECUTE ON FUNCTION public.create_organization(text, text, text, text) FROM anon;
