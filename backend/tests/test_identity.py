"""One person, two agencies -- the same email may be a client contact for
two different agencies with different roles in each. Login and identity
must support this cleanly."""


def test_login_lists_all_contexts_for_one_email(client, seed_data):
    resp = client.post("/auth/login", json={"email": "bob@nova.test", "password": seed_data["password"]})
    assert resp.status_code == 200
    contexts = resp.json()["contexts"]
    types = {(c["context_type"], c["agency_id"]) for c in contexts}
    assert (("staff", seed_data["nova_id"])) in types
    assert (("client", seed_data["bright_id"])) in types


def test_same_person_gets_independent_tokens_per_context(client, seed_data, nova_member, bob_as_globex_client):
    """nova_member and bob_as_globex_client are literally the same human
    (bob@nova.test) logged in twice, in two different roles at two
    different agencies. Their tokens must behave as fully separate
    sessions -- no data bleeds between them."""
    nova_projects = client.get("/projects", headers=nova_member).json()
    globex_projects = client.get("/projects", headers=bob_as_globex_client).json()

    assert {p["client_id"] for p in nova_projects} == {seed_data["acme_id"]}
    assert {p["client_id"] for p in globex_projects} == {seed_data["globex_id"]}

    # As staff, bob can see Nova's team roster.
    assert client.get("/team", headers=nova_member).status_code == 200
    # The exact same person, in his client hat, cannot -- client_user has
    # no access to a team roster at all.
    assert client.get("/team", headers=bob_as_globex_client).status_code == 403


def test_second_person_also_spans_two_agencies_as_client_both_times(client, seed_data,
                                                                      acme_client_user, initech_client_user):
    """frank@freelance.test: a client_user for Acme Corp (Nova Digital) AND
    a client_user for Initech (Bright Studio) -- same email, two agencies,
    same role type but completely separate client relationships."""
    acme_projects = client.get("/projects", headers=acme_client_user).json()
    initech_projects = client.get("/projects", headers=initech_client_user).json()

    assert {p["client_id"] for p in acme_projects} == {seed_data["acme_id"]}
    assert {p["client_id"] for p in initech_projects} == {seed_data["initech_id"]}
    assert {p["id"] for p in acme_projects}.isdisjoint({p["id"] for p in initech_projects})


def test_login_as_rejects_a_context_the_user_does_not_hold(client, seed_data):
    """bob@nova.test has no relationship at all with Acme Corp / Nova's
    other client -- picking an arbitrary client_id he's not attached to
    must fail even though he does have SOME valid contexts."""
    resp = client.post("/auth/login-as", json={
        "email": "bob@nova.test", "password": seed_data["password"],
        "context_type": "client", "client_id": seed_data["acme_id"],
    })
    assert resp.status_code == 403


def test_token_pins_exactly_one_agency_not_all_of_a_users_agencies(client, seed_data, bob_as_globex_client):
    """Even though bob also has a Nova Digital staff membership, a token
    minted for his Globex/Bright Studio client context must not grant any
    access to Nova Digital data."""
    resp = client.get("/team", headers=bob_as_globex_client)  # Nova's staff-only endpoint
    assert resp.status_code == 403
