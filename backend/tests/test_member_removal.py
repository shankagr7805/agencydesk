"""Removing a team member mid-task -- decide what happens to tasks assigned
to an agency_member removed from a project, and implement it."""


def test_removing_member_unassigns_and_flags_their_tasks(client, seed_data, nova_admin):
    bob_mem = seed_data["bob_mem"]
    before = client.get(f"/tasks?project_id={seed_data['proj1_id']}", headers=nova_admin).json()
    bobs_tasks_before = [t for t in before if t["assignee_membership_id"] == bob_mem]
    assert len(bobs_tasks_before) >= 1

    resp = client.post(f"/team/{bob_mem}/remove", headers=nova_admin)
    assert resp.status_code == 200
    assert resp.json()["tasks_flagged_for_reassignment"] == len(bobs_tasks_before)

    after = client.get(f"/tasks?project_id={seed_data['proj1_id']}", headers=nova_admin).json()
    after_by_id = {t["id"]: t for t in after}
    for t in bobs_tasks_before:
        updated = after_by_id[t["id"]]
        assert updated["assignee_membership_id"] is None
        assert updated["needs_reassignment"] is True

    # Nothing else about the task was touched -- title/history intact.
    assert {t["title"] for t in before} == {t["title"] for t in after}


def test_removed_members_token_immediately_loses_access(client, seed_data, nova_admin, nova_member):
    bob_mem = seed_data["bob_mem"]
    # nova_member fixture already minted bob's token BEFORE removal.
    assert client.get("/projects", headers=nova_member).status_code == 200

    client.post(f"/team/{bob_mem}/remove", headers=nova_admin)

    # The same (still unexpired) token must now be rejected -- membership
    # status is re-checked on every request, not just at login.
    resp = client.get("/projects", headers=nova_member)
    assert resp.status_code == 401


def test_removed_member_disappears_from_project_assignment_but_task_history_stays(client, seed_data, nova_admin):
    bob_mem = seed_data["bob_mem"]
    client.post(f"/team/{bob_mem}/remove", headers=nova_admin)

    team = client.get("/team", headers=nova_admin).json()
    bob_row = next(m for m in team if m["id"] == bob_mem)
    assert bob_row["status"] == "removed"

    # Time entries bob logged before removal are still there -- removal
    # unassigns future work, it does not erase past work.
    time_entries = client.get(f"/tasks/{seed_data['t1']}/time-entries", headers=nova_admin).json()
    assert any(te["membership_id"] == bob_mem for te in time_entries)


def test_cannot_remove_the_last_admin(client, seed_data, nova_admin):
    resp = client.post(f"/team/{seed_data['alice_mem']}/remove", headers=nova_admin)
    assert resp.status_code == 400


def test_removing_a_member_does_not_affect_other_agencies(client, seed_data, nova_admin, bright_admin):
    """Sanity check that this edge case doesn't accidentally cross tenant
    lines: removing Nova's bob must have zero effect on Bright Studio."""
    bright_team_before = client.get("/team", headers=bright_admin).json()
    client.post(f"/team/{seed_data['bob_mem']}/remove", headers=nova_admin)
    bright_team_after = client.get("/team", headers=bright_admin).json()
    assert bright_team_before == bright_team_after
