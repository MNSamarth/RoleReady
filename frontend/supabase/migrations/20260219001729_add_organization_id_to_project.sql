-- =============================================================
-- Add organization_id to "RoleReady".project
-- =============================================================
-- Nullable initially so existing rows are preserved.
-- After backfilling (assigning projects to an org), run:
--   ALTER TABLE "RoleReady".project ALTER COLUMN organization_id SET NOT NULL;

ALTER TABLE "RoleReady".project
  ADD COLUMN organization_id uuid REFERENCES public.organization(id);

CREATE INDEX idx_project_organization_id ON "RoleReady".project (organization_id);
