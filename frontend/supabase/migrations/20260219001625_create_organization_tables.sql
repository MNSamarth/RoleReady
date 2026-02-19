-- =============================================================
-- 1. CREATE TABLES (both must exist before RLS policies)
-- =============================================================

-- ----- organization -----

CREATE TABLE public.organization (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name       text NOT NULL,
  slug       text NOT NULL UNIQUE,
  logo_url   text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE public.organization IS 'Tenant entity representing a customer company.';

-- ----- organization_member -----

CREATE TABLE public.organization_member (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organization(id) ON DELETE CASCADE,
  user_id         uuid NOT NULL REFERENCES public.profile(id) ON DELETE CASCADE,
  role            text NOT NULL DEFAULT 'member'
                    CHECK (role IN ('admin', 'member')),
  created_at      timestamptz NOT NULL DEFAULT now(),

  UNIQUE (organization_id, user_id)
);

COMMENT ON TABLE public.organization_member IS 'Join table linking users to organizations with a role.';

CREATE INDEX idx_organization_member_user_id ON public.organization_member (user_id);
CREATE INDEX idx_organization_member_org_id  ON public.organization_member (organization_id);

-- =============================================================
-- 2. RLS POLICIES (tables now exist, safe to cross-reference)
-- =============================================================

-- ----- organization RLS -----

ALTER TABLE public.organization ENABLE ROW LEVEL SECURITY;

CREATE POLICY "members can view their organization"
  ON public.organization FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_member
      WHERE organization_member.organization_id = organization.id
        AND organization_member.user_id = auth.uid()
    )
  );

CREATE POLICY "admins can update their organization"
  ON public.organization FOR UPDATE
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_member
      WHERE organization_member.organization_id = organization.id
        AND organization_member.user_id = auth.uid()
        AND organization_member.role = 'admin'
    )
  );

-- ----- organization_member RLS -----

ALTER TABLE public.organization_member ENABLE ROW LEVEL SECURITY;

CREATE POLICY "members can view org members"
  ON public.organization_member FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_member AS self
      WHERE self.organization_id = organization_member.organization_id
        AND self.user_id = auth.uid()
    )
  );

CREATE POLICY "admins can insert members"
  ON public.organization_member FOR INSERT
  TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.organization_member AS admin_check
      WHERE admin_check.organization_id = organization_member.organization_id
        AND admin_check.user_id = auth.uid()
        AND admin_check.role = 'admin'
    )
  );

CREATE POLICY "admins can delete members"
  ON public.organization_member FOR DELETE
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.organization_member AS admin_check
      WHERE admin_check.organization_id = organization_member.organization_id
        AND admin_check.user_id = auth.uid()
        AND admin_check.role = 'admin'
    )
  );

-- =============================================================
-- 3. RPC: create_organization — atomic org + admin creation
-- =============================================================

CREATE OR REPLACE FUNCTION public.create_organization(
  org_name     text,
  org_slug     text,
  org_logo_url text DEFAULT NULL
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  new_org_id uuid;
BEGIN
  INSERT INTO public.organization (name, slug, logo_url)
  VALUES (org_name, org_slug, org_logo_url)
  RETURNING id INTO new_org_id;

  INSERT INTO public.organization_member (organization_id, user_id, role)
  VALUES (new_org_id, auth.uid(), 'admin');

  RETURN new_org_id;
END;
$$;

COMMENT ON FUNCTION public.create_organization IS 'Creates an organization and registers the caller as its admin.';
