-- =============================================================
-- public.profile — app-facing projection of auth.users
-- =============================================================

CREATE TABLE public.profile (
  id           uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  display_name text NOT NULL,
  avatar_url   text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE public.profile IS 'App-facing user profile, 1:1 with auth.users.';

-- ----- Auto-creation trigger -----

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  INSERT INTO public.profile (id, display_name, avatar_url)
  VALUES (
    new.id,
    COALESCE(new.raw_user_meta_data ->> 'full_name', new.email),
    new.raw_user_meta_data ->> 'avatar_url'
  );
  RETURN new;
END;
$$;

CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_user();

-- ----- RLS -----

ALTER TABLE public.profile ENABLE ROW LEVEL SECURITY;

CREATE POLICY "profiles are viewable by authenticated users"
  ON public.profile FOR SELECT
  TO authenticated
  USING (true);

CREATE POLICY "users can update their own profile"
  ON public.profile FOR UPDATE
  TO authenticated
  USING (id = auth.uid())
  WITH CHECK (id = auth.uid());

-- ----- Backfill existing users -----

INSERT INTO public.profile (id, display_name, avatar_url)
SELECT
  id,
  COALESCE(raw_user_meta_data ->> 'full_name', email),
  raw_user_meta_data ->> 'avatar_url'
FROM auth.users
ON CONFLICT (id) DO NOTHING;
