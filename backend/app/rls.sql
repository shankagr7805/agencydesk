-- ============================================================================
-- AgencyDesk: Row-Level Security + integrity triggers
--
-- Design summary (full rationale in DESIGN.md):
--   * Every tenant-scoped table carries its own agency_id column, even where
--     it could be derived via a join. Policies never need multi-hop joins to
--     establish *tenancy* (they may still join to check role-specific scoping,
--     e.g. "is this task's project assigned to me").
--   * The API connects as `agencydesk_app`, a role that owns none of the
--     tables and has no BYPASSRLS. Table owners bypass RLS by default in
--     Postgres, so migrations/seeding run as the owner, and the app runs as
--     this separate, deliberately weaker role. FORCE ROW LEVEL SECURITY is
--     also set so even the owner would be bound by it.
--   * Every request sets three session-local GUCs before touching data:
--       app.agency_id   - the tenant boundary. Never trust an ID in a URL.
--       app.role        - agency_admin | agency_member | client_user
--       app.user_id     - the authenticated user
--       app.membership_id / app.client_id - role-specific scoping
--     If a request handler forgets a WHERE clause, or a bug lets a client ID
--     from Tenant B slip into a query, Postgres itself refuses the rows.
--     If these GUCs are never set (e.g. a stray psql session), every policy
--     evaluates to NULL/false -> zero rows. Fail closed, not fail open.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. Low-privilege runtime role
-- ---------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agencydesk_app') THEN
        CREATE ROLE agencydesk_app LOGIN PASSWORD 'agencydesk_app_pw' NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE agencydesk TO agencydesk_app;
GRANT USAGE ON SCHEMA public TO agencydesk_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO agencydesk_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agencydesk_app;

-- ---------------------------------------------------------------------------
-- 2. Enable + force RLS on every tenant-scoped table
-- ---------------------------------------------------------------------------
ALTER TABLE users             ENABLE ROW LEVEL SECURITY; ALTER TABLE users             FORCE ROW LEVEL SECURITY;
ALTER TABLE memberships       ENABLE ROW LEVEL SECURITY; ALTER TABLE memberships       FORCE ROW LEVEL SECURITY;
ALTER TABLE clients           ENABLE ROW LEVEL SECURITY; ALTER TABLE clients           FORCE ROW LEVEL SECURITY;
ALTER TABLE client_contacts   ENABLE ROW LEVEL SECURITY; ALTER TABLE client_contacts   FORCE ROW LEVEL SECURITY;
ALTER TABLE projects          ENABLE ROW LEVEL SECURITY; ALTER TABLE projects          FORCE ROW LEVEL SECURITY;
ALTER TABLE project_members   ENABLE ROW LEVEL SECURITY; ALTER TABLE project_members   FORCE ROW LEVEL SECURITY;
ALTER TABLE tasks             ENABLE ROW LEVEL SECURITY; ALTER TABLE tasks             FORCE ROW LEVEL SECURITY;
ALTER TABLE comments          ENABLE ROW LEVEL SECURITY; ALTER TABLE comments          FORCE ROW LEVEL SECURITY;
ALTER TABLE file_attachments  ENABLE ROW LEVEL SECURITY; ALTER TABLE file_attachments  FORCE ROW LEVEL SECURITY;
ALTER TABLE time_entries      ENABLE ROW LEVEL SECURITY; ALTER TABLE time_entries      FORCE ROW LEVEL SECURITY;
ALTER TABLE invites           ENABLE ROW LEVEL SECURITY; ALTER TABLE invites           FORCE ROW LEVEL SECURITY;
ALTER TABLE audit_log         ENABLE ROW LEVEL SECURITY; ALTER TABLE audit_log         FORCE ROW LEVEL SECURITY;

-- agencies itself: any authenticated session may read the row for its own
-- current agency_id (needed to render e.g. the agency name in the header).
CREATE POLICY agency_self_read ON agencies
    FOR SELECT
    USING (id::text = current_setting('app.agency_id', true));

-- ---------------------------------------------------------------------------
-- 3. users: global identity table. Visible only for yourself, or for people
--    who share your current agency context (as staff or as a client
--    contact of one of your clients). This stops Agency A staff from
--    browsing arbitrary emails/names belonging to people at Agency B.
-- ---------------------------------------------------------------------------
CREATE POLICY users_scoped ON users
    FOR SELECT
    USING (
        id::text = current_setting('app.user_id', true)
        OR EXISTS (
            SELECT 1 FROM memberships m
            WHERE m.user_id = users.id
              AND m.agency_id::text = current_setting('app.agency_id', true)
        )
        OR EXISTS (
            SELECT 1 FROM client_contacts cc JOIN clients c ON c.id = cc.client_id
            WHERE cc.user_id = users.id
              AND c.agency_id::text = current_setting('app.agency_id', true)
        )
    );

CREATE POLICY users_insert_self_or_system ON users
    FOR INSERT
    WITH CHECK (true); -- account creation happens via controlled invite-accept / signup endpoints only

CREATE POLICY users_update_self ON users
    FOR UPDATE
    USING (id::text = current_setting('app.user_id', true));

-- ---------------------------------------------------------------------------
-- 4. memberships: visible to staff of that agency only.
-- ---------------------------------------------------------------------------
CREATE POLICY memberships_tenant ON memberships
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) = 'agency_admin'
    );

-- ---------------------------------------------------------------------------
-- 5. clients: staff of the agency see all; a client_user sees only their
--    own client row.
-- ---------------------------------------------------------------------------
CREATE POLICY clients_tenant ON clients
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) IN ('agency_admin', 'agency_member')
            OR (current_setting('app.role', true) = 'client_user'
                AND id::text = current_setting('app.client_id', true))
        )
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    );

-- ---------------------------------------------------------------------------
-- 6. client_contacts
-- ---------------------------------------------------------------------------
CREATE POLICY client_contacts_scoped ON client_contacts
    USING (
        EXISTS (
            SELECT 1 FROM clients c
            WHERE c.id = client_contacts.client_id
              AND c.agency_id::text = current_setting('app.agency_id', true)
              AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
        )
        OR user_id::text = current_setting('app.user_id', true)
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM clients c
            WHERE c.id = client_contacts.client_id
              AND c.agency_id::text = current_setting('app.agency_id', true)
              AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
        )
    );

-- ---------------------------------------------------------------------------
-- 7. projects
-- ---------------------------------------------------------------------------
CREATE POLICY projects_tenant ON projects
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) = 'agency_admin'
            OR (current_setting('app.role', true) = 'agency_member'
                AND EXISTS (
                    SELECT 1 FROM project_members pm
                    WHERE pm.project_id = projects.id
                      AND pm.membership_id::text = current_setting('app.membership_id', true)
                ))
            OR (current_setting('app.role', true) = 'client_user'
                AND client_id::text = current_setting('app.client_id', true))
        )
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    );

-- ---------------------------------------------------------------------------
-- 8. project_members
-- ---------------------------------------------------------------------------
CREATE POLICY project_members_tenant ON project_members
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) = 'agency_admin'
    );

-- ---------------------------------------------------------------------------
-- 9. tasks
-- ---------------------------------------------------------------------------
CREATE POLICY tasks_tenant ON tasks
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) = 'agency_admin'
            OR (current_setting('app.role', true) = 'agency_member'
                AND EXISTS (
                    SELECT 1 FROM project_members pm
                    WHERE pm.project_id = tasks.project_id
                      AND pm.membership_id::text = current_setting('app.membership_id', true)
                ))
            OR (current_setting('app.role', true) = 'client_user'
                AND visibility = 'client_visible'
                AND EXISTS (
                    SELECT 1 FROM projects p
                    WHERE p.id = tasks.project_id
                      AND p.client_id::text = current_setting('app.client_id', true)
                ))
        )
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    );

-- ---------------------------------------------------------------------------
-- 10. comments -- clients can INSERT (to comment) but only ever on a
--     client-visible task belonging to their own client, and their own
--     comments are always forced client_visible (see trigger below).
--     Clients can never change task status; there is simply no UPDATE
--     policy granting them tasks_tenant write access above.
-- ---------------------------------------------------------------------------
CREATE POLICY comments_tenant ON comments
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) = 'agency_admin'
            OR (current_setting('app.role', true) = 'agency_member'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN project_members pm ON pm.project_id = t.project_id
                    WHERE t.id = comments.task_id
                      AND pm.membership_id::text = current_setting('app.membership_id', true)
                ))
            OR (current_setting('app.role', true) = 'client_user'
                AND comments.visibility = 'client_visible'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN projects p ON p.id = t.project_id
                    WHERE t.id = comments.task_id
                      AND t.visibility = 'client_visible'
                      AND p.client_id::text = current_setting('app.client_id', true)
                ))
        )
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) IN ('agency_admin', 'agency_member')
            OR (current_setting('app.role', true) = 'client_user'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN projects p ON p.id = t.project_id
                    WHERE t.id = comments.task_id
                      AND t.visibility = 'client_visible'
                      AND p.client_id::text = current_setting('app.client_id', true)
                ))
        )
    );

-- ---------------------------------------------------------------------------
-- 11. file_attachments -- same shape as comments. Clients may only flip
--     status (approve / needs_changes) on a file they can already see;
--     enforced by application-layer endpoint (only touches status field)
--     plus this same visibility-scoped USING clause.
-- ---------------------------------------------------------------------------
CREATE POLICY files_tenant ON file_attachments
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) = 'agency_admin'
            OR (current_setting('app.role', true) = 'agency_member'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN project_members pm ON pm.project_id = t.project_id
                    WHERE t.id = file_attachments.task_id
                      AND pm.membership_id::text = current_setting('app.membership_id', true)
                ))
            OR (current_setting('app.role', true) = 'client_user'
                AND file_attachments.visibility = 'client_visible'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN projects p ON p.id = t.project_id
                    WHERE t.id = file_attachments.task_id
                      AND t.visibility = 'client_visible'
                      AND p.client_id::text = current_setting('app.client_id', true)
                ))
        )
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND (
            current_setting('app.role', true) IN ('agency_admin', 'agency_member')
            OR (current_setting('app.role', true) = 'client_user'
                AND EXISTS (
                    SELECT 1 FROM tasks t JOIN projects p ON p.id = t.project_id
                    WHERE t.id = file_attachments.task_id
                      AND t.visibility = 'client_visible'
                      AND p.client_id::text = current_setting('app.client_id', true)
                ))
        )
    );

-- ---------------------------------------------------------------------------
-- 12. time_entries -- agency-internal only. Clients never see raw time
--     entries at all (only aggregate hours through the dashboard, computed
--     server-side from a staff-context query -- see dashboard router).
-- ---------------------------------------------------------------------------
CREATE POLICY time_entries_staff_only ON time_entries
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) IN ('agency_admin', 'agency_member')
    );

-- ---------------------------------------------------------------------------
-- 13. invites -- agency_admin only.
-- ---------------------------------------------------------------------------
CREATE POLICY invites_admin_only ON invites
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) = 'agency_admin'
    )
    WITH CHECK (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) = 'agency_admin'
    );

-- invite acceptance happens before the acceptor has any agency session
-- (they aren't a member yet), so it is handled by a dedicated, unauthenticated
-- endpoint that runs its DB work through the migrator connection in a tightly
-- scoped transaction -- see routers/invites.py `accept_invite`.

-- ---------------------------------------------------------------------------
-- 14. audit_log -- agency_admin read only; system inserts happen through
--     application code using the same session context (agency_id always set).
-- ---------------------------------------------------------------------------
CREATE POLICY audit_log_admin_read ON audit_log
    FOR SELECT
    USING (
        agency_id::text = current_setting('app.agency_id', true)
        AND current_setting('app.role', true) = 'agency_admin'
    );

CREATE POLICY audit_log_insert ON audit_log
    FOR INSERT
    WITH CHECK (agency_id::text = current_setting('app.agency_id', true));

-- ============================================================================
-- 15. Integrity triggers: keep denormalized agency_id honest, and prevent a
--     client-authored comment from ever being marked internal.
-- ============================================================================
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_tasks_updated_at BEFORE UPDATE ON tasks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_files_updated_at BEFORE UPDATE ON file_attachments
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- SECURITY DEFINER is essential here, not cosmetic: these functions run
-- as whichever role calls the triggering INSERT/UPDATE -- normally
-- `agencydesk_app`, which is RLS-bound. Without SECURITY DEFINER, the
-- SELECT inside e.g. enforce_task_agency() would itself be filtered by
-- the projects_tenant RLS policy under the CALLER's session context. If
-- Bright Studio's session tries to insert a task pointing at Nova's
-- project (a genuine cross-tenant attack, not a typo), that SELECT would
-- see zero rows -- not because the project doesn't exist, but because
-- Bright's session isn't allowed to see it -- and `NEW.agency_id <> NULL`
-- evaluates to NULL, which PL/pgSQL treats as a non-match, so the RAISE
-- EXCEPTION would never fire and the mismatched row would silently
-- insert. Owning these functions as the migration role (a superuser, see
-- README) makes them bypass RLS entirely for their internal lookups, so
-- they see ground truth regardless of who's calling.
CREATE OR REPLACE FUNCTION enforce_project_agency() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF NEW.agency_id IS DISTINCT FROM (SELECT agency_id FROM clients WHERE id = NEW.client_id) THEN
        RAISE EXCEPTION 'project.agency_id must match its client.agency_id';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_project_agency BEFORE INSERT OR UPDATE ON projects
    FOR EACH ROW EXECUTE FUNCTION enforce_project_agency();

CREATE OR REPLACE FUNCTION enforce_task_agency() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF NEW.agency_id IS DISTINCT FROM (SELECT agency_id FROM projects WHERE id = NEW.project_id) THEN
        RAISE EXCEPTION 'task.agency_id must match its project.agency_id';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_task_agency BEFORE INSERT OR UPDATE ON tasks
    FOR EACH ROW EXECUTE FUNCTION enforce_task_agency();

CREATE OR REPLACE FUNCTION enforce_child_agency_matches_task() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF NEW.agency_id IS DISTINCT FROM (SELECT agency_id FROM tasks WHERE id = NEW.task_id) THEN
        RAISE EXCEPTION '% .agency_id must match its task.agency_id', TG_TABLE_NAME;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_comment_agency BEFORE INSERT OR UPDATE ON comments
    FOR EACH ROW EXECUTE FUNCTION enforce_child_agency_matches_task();
CREATE TRIGGER trg_file_agency BEFORE INSERT OR UPDATE ON file_attachments
    FOR EACH ROW EXECUTE FUNCTION enforce_child_agency_matches_task();
CREATE TRIGGER trg_time_agency BEFORE INSERT OR UPDATE ON time_entries
    FOR EACH ROW EXECUTE FUNCTION enforce_child_agency_matches_task();

-- A client-authored comment can never be internal, even if the client
-- somehow sends visibility='internal' in the request body.
CREATE OR REPLACE FUNCTION enforce_client_comment_visibility() RETURNS trigger AS $$
BEGIN
    IF NEW.author_type = 'client' THEN
        NEW.visibility := 'client_visible';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_client_comment_visibility BEFORE INSERT OR UPDATE ON comments
    FOR EACH ROW EXECUTE FUNCTION enforce_client_comment_visibility();

-- Partial unique index: only one *pending* invite per (agency, email, role,
-- client) tuple. Resending an invite must find-and-refresh this row rather
-- than insert a new one -- see routers/invites.py.
CREATE UNIQUE INDEX uq_invites_pending
    ON invites (agency_id, lower(email), role, coalesce(client_id, '00000000-0000-0000-0000-000000000000'))
    WHERE status = 'pending';
