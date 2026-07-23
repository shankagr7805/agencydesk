"""Internal content leaking to clients -- check every code path, not just
the main list view (search, filters, and comments are easy to miss)."""


def test_client_only_sees_client_visible_tasks(client, seed_data, acme_client_user):
    tasks = client.get(f"/tasks?project_id={seed_data['proj1_id']}", headers=acme_client_user).json()
    assert len(tasks) > 0
    assert all(t["visibility"] == "client_visible" for t in tasks)
    titles = {t["title"] for t in tasks}
    assert "Renegotiate hosting contract" not in titles  # the seeded internal task


def test_client_cannot_fetch_internal_task_directly_by_id(client, seed_data, nova_admin, acme_client_user):
    all_tasks = client.get(f"/tasks?project_id={seed_data['proj1_id']}", headers=nova_admin).json()
    internal_task = next(t for t in all_tasks if t["visibility"] == "internal")

    resp = client.get(f"/tasks/{internal_task['id']}", headers=acme_client_user)
    assert resp.status_code == 404


def test_internal_content_does_not_leak_through_search(client, seed_data, acme_client_user):
    """The seeded internal task's description mentions 'AWS' -- searching
    for it as a client must return nothing, because RLS filters the row
    out before the search predicate is even evaluated against it."""
    resp = client.get(f"/tasks?project_id={seed_data['proj1_id']}&q=AWS", headers=acme_client_user)
    assert resp.json() == []

    resp2 = client.get(f"/tasks?project_id={seed_data['proj1_id']}&status=todo", headers=acme_client_user)
    assert all(t["visibility"] == "client_visible" for t in resp2.json())


def test_internal_comment_not_visible_to_client(client, seed_data, nova_admin, acme_client_user):
    comments = client.get(f"/tasks/{seed_data['t1']}/comments", headers=acme_client_user).json()
    bodies = " ".join(c["body"] for c in comments)
    assert "brand guidelines PDF" not in bodies  # the seeded internal-only comment
    assert all(c["visibility"] == "client_visible" for c in comments)

    staff_comments = client.get(f"/tasks/{seed_data['t1']}/comments", headers=nova_admin).json()
    assert len(staff_comments) > len(comments)  # staff sees the internal one too


def test_client_comment_is_forced_client_visible_even_if_requested_internal(client, seed_data, acme_client_user):
    resp = client.post(f"/tasks/{seed_data['t1']}/comments", headers=acme_client_user, json={
        "body": "Trying to sneak an internal comment in",
        "visibility": "internal",
    })
    assert resp.status_code == 201
    assert resp.json()["visibility"] == "client_visible"


def test_client_cannot_comment_on_internal_task(client, seed_data, nova_admin, acme_client_user):
    all_tasks = client.get(f"/tasks?project_id={seed_data['proj1_id']}", headers=nova_admin).json()
    internal_task = next(t for t in all_tasks if t["visibility"] == "internal")

    resp = client.post(f"/tasks/{internal_task['id']}/comments", headers=acme_client_user,
                        json={"body": "how did I even find this task"})
    assert resp.status_code == 404  # the task lookup itself is RLS-scoped, so it 404s before the 403 check


def test_client_cannot_create_task_or_change_status(client, seed_data, acme_client_user):
    resp = client.post("/tasks", headers=acme_client_user,
                        json={"project_id": seed_data["proj1_id"], "title": "Client-created task"})
    assert resp.status_code == 403

    resp2 = client.patch(f"/tasks/{seed_data['t1']}", headers=acme_client_user, json={"status": "done"})
    assert resp2.status_code == 403


def test_dashboard_hides_hours_from_client_but_shows_task_counts(client, seed_data, nova_admin, acme_client_user):
    staff_view = client.get(f"/projects/{seed_data['proj1_id']}/dashboard", headers=nova_admin).json()
    client_view = client.get(f"/projects/{seed_data['proj1_id']}/dashboard", headers=acme_client_user).json()

    assert staff_view["total_hours"] is not None
    assert client_view["total_hours"] is None
    # client's status counts only reflect client_visible tasks, so they're
    # less-than-or-equal to staff's, and never claim to see the internal one
    assert sum(client_view["task_counts_by_status"].values()) <= sum(staff_view["task_counts_by_status"].values())


def test_internal_file_not_listed_or_downloadable_by_client(client, seed_data, nova_admin, acme_client_user):
    import io
    upload = client.post(
        f"/tasks/{seed_data['t2']}/files",  # t2 is the internal task
        headers=nova_admin,
        files={"upload": ("internal_notes.txt", io.BytesIO(b"agency-eyes-only"), "text/plain")},
        data={"visibility": "internal"},
    )
    assert upload.status_code == 201
    file_id = upload.json()["id"]

    listing = client.get(f"/tasks/{seed_data['t2']}/files", headers=acme_client_user)
    # t2 itself is internal, so a client_user gets 404 on the task before
    # ever reaching the file list.
    assert listing.status_code == 404

    download = client.get(f"/tasks/{seed_data['t2']}/files/{file_id}/download", headers=acme_client_user)
    assert download.status_code == 404
