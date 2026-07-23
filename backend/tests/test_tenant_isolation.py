"""Cross-tenant access: Tenant A can't read/write Tenant B's data, even by
guessing an ID."""


def test_project_list_never_crosses_tenants(client, seed_data, nova_admin, bright_admin):
    nova_projects = client.get("/projects", headers=nova_admin).json()
    bright_projects = client.get("/projects", headers=bright_admin).json()

    assert {p["id"] for p in nova_projects}.isdisjoint({p["id"] for p in bright_projects})
    assert all(p["client_id"] in (seed_data["acme_id"], seed_data["initron_id"]) for p in nova_projects)


def test_cannot_fetch_other_tenants_project_by_guessing_id(client, seed_data, nova_admin, bright_admin):
    nova_projects = client.get("/projects", headers=nova_admin).json()
    nova_project_id = nova_projects[0]["id"]

    # Bright Studio's admin guesses/knows Nova's real project UUID.
    resp = client.get(f"/projects/{nova_project_id}", headers=bright_admin)
    assert resp.status_code == 404  # not 403 -- existence itself isn't confirmed


def test_cannot_fetch_other_tenants_task_by_guessing_id(client, seed_data, nova_admin, bright_admin):
    nova_tasks = client.get("/tasks", headers=nova_admin).json()
    task_id = nova_tasks[0]["id"]

    resp = client.get(f"/tasks/{task_id}", headers=bright_admin)
    assert resp.status_code == 404


def test_cannot_create_task_under_another_tenants_project(client, seed_data, bright_admin, nova_admin):
    """Even with require_admin satisfied (Bright's own admin), the project_id
    in the payload belongs to Nova. The new task's agency_id is always taken
    from the CALLER's own token (Bright), and the enforce_task_agency
    trigger rejects a row whose agency_id doesn't match its project's
    agency_id -- so this fails closed at the database layer, not just the
    app layer."""
    resp = client.post("/tasks", headers=bright_admin, json={
        "project_id": seed_data["proj1_id"],  # Nova Digital's project
        "title": "Sneaky cross-tenant task",
    })
    assert resp.status_code >= 400

    nova_tasks = client.get("/tasks", headers=nova_admin).json()
    assert "Sneaky cross-tenant task" not in {t["title"] for t in nova_tasks}


def test_team_roster_is_tenant_scoped(client, seed_data, nova_admin, bright_admin):
    nova_team = client.get("/team", headers=nova_admin).json()
    bright_team = client.get("/team", headers=bright_admin).json()
    nova_emails = {m["email"] for m in nova_team}
    bright_emails = {m["email"] for m in bright_team}
    assert "carol@bright.test" not in nova_emails
    assert "alice@nova.test" not in bright_emails


def test_agency_member_only_sees_assigned_projects(client, seed_data, nova_member):
    """bob@nova.test is assigned to proj1 via project_members in the seed
    data. agency_member scoping (not just tenant scoping) is enforced by
    the same RLS policy."""
    projects = client.get("/projects", headers=nova_member).json()
    assert all(p["id"] == seed_data["proj1_id"] for p in projects)


def test_invites_are_admin_only_and_tenant_scoped(client, seed_data, nova_admin, nova_member, bright_admin):
    # agency_member cannot list invites at all
    resp = client.get("/invites", headers=nova_member)
    assert resp.status_code == 403

    # Bright's admin cannot see Nova's invites
    nova_invites = client.get("/invites", headers=nova_admin).json()
    bright_invites = client.get("/invites", headers=bright_admin).json()
    assert {i["id"] for i in nova_invites}.isdisjoint({i["id"] for i in bright_invites})


def test_time_entries_never_returned_to_client(client, seed_data, acme_client_user):
    """Belt-and-suspenders: require_staff blocks this at the app layer, and
    the time_entries_staff_only RLS policy blocks it again at the DB layer."""
    resp = client.get(f"/tasks/{seed_data['t1']}/time-entries", headers=acme_client_user)
    assert resp.status_code == 403
