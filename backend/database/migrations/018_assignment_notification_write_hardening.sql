-- Harden write paths for assignments and notifications tables.
-- Route all writes through service_role; authenticated users retain read-only access
-- subject to RLS. Consistent with migration 015 write path hardening.
-- Execute after 017_assignment_rules.sql.

BEGIN;

-- =========================================================
-- 1. ASSIGNMENTS TABLE PERMISSIONS
-- =========================================================

REVOKE INSERT, UPDATE ON TABLE public.assignments
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    lead_id,
    assigned_to,
    assigned_by,
    assignment_reason,
    created_at
), UPDATE (
    id,
    organization_id,
    lead_id,
    assigned_to,
    assigned_by,
    assignment_reason,
    created_at
)
ON TABLE public.assignments
FROM public, anon, authenticated;

GRANT SELECT ON TABLE public.assignments TO authenticated;
GRANT SELECT, INSERT, UPDATE ON TABLE public.assignments TO service_role;

-- =========================================================
-- 2. ASSIGNMENTS RLS POLICY (READ-ONLY FOR AUTHENTICATED)
-- =========================================================

DROP POLICY IF EXISTS assignments_insert ON public.assignments;
DROP POLICY IF EXISTS assignments_update ON public.assignments;

CREATE POLICY assignments_select
ON public.assignments
FOR SELECT
TO authenticated
USING (organization_id = public.current_org_id());

-- =========================================================
-- 3. NOTIFICATIONS TABLE PERMISSIONS
-- =========================================================

REVOKE INSERT ON TABLE public.notifications
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    user_id,
    notification_type,
    title,
    message,
    payload,
    is_read,
    read_at,
    created_at
)
ON TABLE public.notifications
FROM public, anon, authenticated;

GRANT SELECT ON TABLE public.notifications TO authenticated;
GRANT INSERT, UPDATE ON TABLE public.notifications TO service_role;

-- =========================================================
-- 4. NOTIFICATIONS RLS POLICY (READ-OWN, WRITE-THROUGH-SERVICE)
-- =========================================================

DROP POLICY IF EXISTS notifications_insert_admin ON public.notifications;

CREATE POLICY notifications_select
ON public.notifications
FOR SELECT
TO authenticated
USING (
    organization_id = public.current_org_id()
    AND user_id = auth.uid()
);

CREATE POLICY notifications_update_owner
ON public.notifications
FOR UPDATE
TO authenticated
USING (
    organization_id = public.current_org_id()
    AND user_id = auth.uid()
)
WITH CHECK (
    organization_id = public.current_org_id()
    AND user_id = auth.uid()
);

-- =========================================================
-- 5. SCHEMA ACCESS AND POSTGREST RELOAD
-- =========================================================

GRANT USAGE ON SCHEMA public TO service_role;

NOTIFY pgrst, 'reload schema';

COMMIT;
