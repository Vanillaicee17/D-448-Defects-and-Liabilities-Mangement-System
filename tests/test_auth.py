from datetime import datetime, timedelta, timezone

import jwt

from app.core.auth import create_refresh_token
from tests.conftest import PASSWORD

SECRET = "test-secret-key-0123456789abcdef0123456789abcdef"


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_login_success_returns_tokens(client, world):
    r = login(client, "overseer_a@test.example")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    claims = jwt.decode(body["access_token"], SECRET, algorithms=["HS256"])
    # Role/org are not embedded: they're always read fresh from the DB.
    assert set(claims) == {"sub", "type", "iat", "exp", "jti"}


def test_login_wrong_password_and_unknown_email_are_indistinguishable(client, world):
    bad_pw = login(client, "overseer_a@test.example", "Wrong!Passw0rd1")
    no_user = login(client, "nobody@test.example", "Wrong!Passw0rd1")
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json() == no_user.json()


def test_login_rate_limited_after_repeated_failures(client, world):
    for _ in range(5):
        assert login(client, "overseer_a@test.example", "Wrong!Passw0rd1").status_code == 401
    r = login(client, "overseer_a@test.example")  # even the right password is blocked now
    assert r.status_code == 429
    assert "Retry-After" in r.headers


def test_refresh_token_in_body(client, world):
    tokens = login(client, "guarantee@test.example").json()
    r = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    assert client.get("/vessels/", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200


def test_access_token_cannot_be_used_as_refresh(client, world):
    tokens = login(client, "guarantee@test.example").json()
    r = client.post("/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert r.status_code == 401


def test_refresh_token_cannot_be_used_as_access(client, world):
    refresh = create_refresh_token(world["users"]["guarantee"].user_id)
    assert client.get("/vessels/", headers={"Authorization": f"Bearer {refresh}"}).status_code == 401


def test_missing_token(client, world):
    assert client.get("/defects/").status_code == 401


def test_expired_token_rejected(client, world):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    token = jwt.encode({"sub": str(world["users"]["guarantee"].user_id), "type": "access",
                        "iat": past, "exp": past + timedelta(minutes=5)}, SECRET, algorithm="HS256")
    assert client.get("/vessels/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_forged_token_wrong_key_rejected(client, world):
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": str(world["users"]["admin"].user_id), "type": "access",
                        "iat": now, "exp": now + timedelta(minutes=5)}, "attacker-key" * 4, algorithm="HS256")
    assert client.get("/users/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_alg_none_token_rejected(client, world):
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": str(world["users"]["admin"].user_id), "type": "access",
                        "iat": now, "exp": now + timedelta(minutes=5)}, None, algorithm="none")
    assert client.get("/users/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_for_deleted_user_rejected(client, world, auth, db):
    headers = auth("overseer_a2")
    db.delete(world["users"]["overseer_a2"])
    db.commit()
    assert client.get("/vessels/", headers=headers).status_code == 401


def test_role_change_takes_effect_immediately(client, world, auth, db):
    headers = auth("overseer_a")
    assert client.get("/vessels/", headers=headers).status_code == 200
    world["users"]["overseer_a"].role_id = world["roles"]["Vendor"]
    db.commit()
    # Old token, new (DB) role: overseeing permissions are gone.
    assert client.get("/vessels/", headers=headers).status_code == 403


def test_security_headers_present(client, world):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"


def test_me_returns_role_and_scope(client, world, auth):
    body = client.get("/auth/me", headers=auth("vendor_x")).json()
    assert body["role"] == "Vendor" and body["vendor_name"] == "Vendor X"
    assert "password_hash" not in body


def test_roles_list_admin_only(client, world, auth):
    assert client.get("/users/roles", headers=auth("guarantee")).status_code == 403
    names = [r["role_name"] for r in client.get("/users/roles", headers=auth("admin")).json()]
    assert set(names) == {"Admin", "GuaranteeDept", "OverseeingTeam", "Vendor"}
