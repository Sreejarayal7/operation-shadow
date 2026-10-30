from tests.helpers import PASSWORD, bearer, cookie_header, login, refresh_cookie, register

NEW_PASSWORD = "Brand-new-pass-98765"


def make_user(client, email="ana@example.com"):
    register(client, email=email, name="Ana Lee")


def session(client, email="ana@example.com", password=PASSWORD):
    response = login(client, email=email, password=password)
    assert response.status_code == 200
    client.cookies.clear()
    token = response.json()["access_token"]
    return {**bearer(token), **cookie_header(refresh_cookie(response))}


def refresh_with(client, headers):
    return client.post("/auth/refresh", headers={"Cookie": headers["Cookie"]})


def test_requires_login(client):
    assert client.patch("/account/profile", json={"full_name": "Someone"}).status_code == 401
    body = {"current_password": "x", "new_password": NEW_PASSWORD}
    assert client.post("/account/password", json=body).status_code == 401
    assert client.get("/auth/sessions").status_code == 401
    assert client.post("/auth/sessions/revoke-others").status_code == 401


def test_profile_update(client):
    make_user(client)
    headers = session(client)

    response = client.patch("/account/profile", json={"full_name": "  New Name  "}, headers=headers)
    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    assert client.get("/auth/me", headers=headers).json()["full_name"] == "New Name"

    too_short = client.patch("/account/profile", json={"full_name": "A"}, headers=headers)
    assert too_short.status_code == 422


def test_wrong_current_password_is_rejected(client):
    make_user(client)
    headers = session(client)

    body = {"current_password": "not-the-password", "new_password": NEW_PASSWORD}
    assert client.post("/account/password", json=body, headers=headers).status_code == 400
    assert login(client, password=PASSWORD).status_code == 200


def test_new_password_must_differ(client):
    make_user(client)
    headers = session(client)

    body = {"current_password": PASSWORD, "new_password": PASSWORD}
    assert client.post("/account/password", json=body, headers=headers).status_code == 422


def test_password_change_signs_out_other_devices_but_not_this_one(client):
    make_user(client)
    this_device = session(client)
    other_device = session(client)

    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    response = client.post("/account/password", json=body, headers=this_device)
    assert response.status_code == 204
    fresh_cookie = refresh_cookie(response)
    client.cookies.clear()

    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password=NEW_PASSWORD).status_code == 200
    client.cookies.clear()

    assert client.post("/auth/refresh", headers=cookie_header(fresh_cookie)).status_code == 200
    assert refresh_with(client, other_device).status_code == 401


def test_sessions_list_and_revoke_others(client):
    make_user(client)
    this_device = session(client)
    other_device = session(client)

    listing = client.get("/auth/sessions", headers=this_device).json()["items"]
    assert len(listing) == 2
    assert sum(1 for item in listing if item["current"]) == 1

    result = client.post("/auth/sessions/revoke-others", headers=this_device)
    assert result.status_code == 200
    assert result.json()["revoked"] == 1

    remaining = client.get("/auth/sessions", headers=this_device).json()["items"]
    assert len(remaining) == 1
    assert remaining[0]["current"] is True
    assert refresh_with(client, this_device).status_code == 200
    assert refresh_with(client, other_device).status_code == 401


def test_revoke_others_needs_a_current_session(client):
    make_user(client)
    headers = session(client)
    only_token = {"Authorization": headers["Authorization"]}

    assert client.post("/auth/sessions/revoke-others", headers=only_token).status_code == 400


def test_audit_log_has_events_but_no_passwords(client):
    make_user(client)
    headers = session(client)
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    assert client.post("/account/password", json=body, headers=headers).status_code == 204
    client.cookies.clear()
    token = login(client, password=NEW_PASSWORD).json()["access_token"]
    client.cookies.clear()

    events = client.get("/audit/events", headers=bearer(token)).json()["items"]
    actions = [item["action"] for item in events]
    assert "account.password_change" in actions

    text = str(events)
    assert PASSWORD not in text
    assert NEW_PASSWORD not in text
    assert client.get("/audit/verify", headers=bearer(token)).json()["intact"] is True