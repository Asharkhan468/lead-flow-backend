-- Align database policies with migration 015 privilege model.
-- Migration 015 revoked INSERT and UPDATE on public.leads from authenticated,
-- routing all writes through service_role. The leads_insert and leads_update
-- policies created by migrations 004 and 008 are now ineffective because
-- authenticated no longer holds those table privileges. Remove them to avoid
-- confusion and stale policy surface area.
--
-- RLS remains enabled and FORCED. No permissions are granted to authenticated.
-- No secrets are exposed. No SQL is executed against a live database by this file.

drop policy if exists leads_insert on public.leads;
drop policy if exists leads_update on public.leads;
