"""Invite races -- resending an invite shouldn't duplicate it; accepting
the same invite twice shouldn't create two accounts."""
import concurrent.futures

from sqlalchemy import create_engine, text

from tests.conftest import TEST_DB


def _count(sql, **params):
    engine = create_engine(TEST_DB, future=True)
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def test_resending_an_invite_does_not_duplicate_it(client, seed_data, nova_admin):
    email = "resend-test@nova.test"
    r1 = client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"})
    assert r1.status_code == 201
    first_token = r1.json()["token"]

    r2 = client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"})
    assert r2.status_code == 201
    second_token = r2.json()["token"]

    assert r1.json()["id"] == r2.json()["id"]         # same invite row
    assert first_token != second_token                 # token was refreshed, not reused
    assert _count(
        "SELECT count(*) FROM invites WHERE email=:e AND status='pending'", e=email
    ) == 1


def test_concurrent_invite_creation_produces_exactly_one_pending_row(client, seed_data, nova_admin):
    """Best-effort concurrency check backing up the manually-verified curl
    race (see DESIGN.md): two near-simultaneous creates for the same
    (agency, email, role) must never leave more than one pending invite,
    regardless of scheduling."""
    email = "concurrent-test@nova.test"

    def create():
        return client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: create(), range(2)))

    assert all(r.status_code == 201 for r in results)
    assert _count(
        "SELECT count(*) FROM invites WHERE email=:e AND status='pending'", e=email
    ) == 1


def test_accepting_the_same_invite_twice_creates_only_one_account(client, seed_data, nova_admin):
    email = "double-accept@nova.test"
    invite = client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"}).json()
    token = invite["token"]

    def accept():
        return client.post("/auth/accept-invite", json={"token": token, "name": "Double Accept", "password": "Passw0rd!"})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: accept(), range(2)))

    statuses = sorted(r.status_code for r in results)
    assert statuses == [200, 409]  # exactly one winner, one clean rejection
    assert _count("SELECT count(*) FROM users WHERE email=:e", e=email) == 1
    assert _count(
        "SELECT count(*) FROM memberships m JOIN users u ON u.id=m.user_id "
        "WHERE u.email=:e AND m.status='active'", e=email
    ) == 1


def test_accept_invite_is_rejected_after_first_use(client, seed_data, nova_admin):
    email = "single-use@nova.test"
    invite = client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"}).json()
    token = invite["token"]

    first = client.post("/auth/accept-invite", json={"token": token, "name": "Single Use", "password": "Passw0rd!"})
    assert first.status_code == 200

    second = client.post("/auth/accept-invite", json={"token": token, "name": "Single Use", "password": "Passw0rd!"})
    assert second.status_code == 409


def test_revoked_invite_cannot_be_accepted(client, seed_data, nova_admin):
    email = "revoke-test@nova.test"
    invite = client.post("/invites", headers=nova_admin, json={"email": email, "role": "agency_member"}).json()

    revoke = client.post(f"/invites/{invite['id']}/revoke", headers=nova_admin)
    assert revoke.status_code == 204

    accept = client.post("/auth/accept-invite",
                          json={"token": invite["token"], "name": "X", "password": "Passw0rd!"})
    assert accept.status_code == 409
