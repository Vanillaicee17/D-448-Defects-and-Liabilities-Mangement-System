"""Access control for vessels, equipment, assignments, users and vendors."""


# ----------------------------------------------------------------- vessels

def test_overseer_can_read_own_vessel(client, world, auth):
    # Regression: role was compared with "Overseeing Team", so this always returned 403.
    r = client.get(f"/vessels/{world['vessel_a'].vessel_id}", headers=auth("overseer_a"))
    assert r.status_code == 200


def test_overseer_cannot_read_other_org_vessel(client, world, auth):
    assert client.get(f"/vessels/{world['vessel_b'].vessel_id}", headers=auth("overseer_a")).status_code == 404


def test_vessel_list_scoped(client, world, auth):
    r = client.get("/vessels/", headers=auth("overseer_b"))
    assert [v["organisation"] for v in r.json()] == ["ORG_B"]


def test_vendor_cannot_list_vessels(client, world, auth):
    assert client.get("/vessels/", headers=auth("vendor_x")).status_code == 403


def test_vessel_guarantee_date_validation(client, world, auth):
    r = client.post("/vessels/", headers=auth("guarantee"), json={
        "series_name": "C", "shipyard_yard_number": 3, "delivery_date": "2025-01-01",
        "status": "Delivered", "date_till_guarantee_period": "2024-01-01", "organisation": "ORG_A"})
    assert r.status_code == 422


# --------------------------------------------------------------- equipment

def test_equipment_list_scoped_to_org(client, world, auth):
    # Regression: OverseeingTeam previously received every organisation's equipment.
    r = client.get("/equipment/", headers=auth("overseer_a"))
    assert [e["equipment_id"] for e in r.json()] == [world["equip_a"].equipment_id]


def test_equipment_by_other_org_vessel_denied(client, world, auth):
    r = client.get(f"/equipment/vessel/{world['vessel_b'].vessel_id}", headers=auth("overseer_a"))
    assert r.status_code == 404


# ------------------------------------------------------------- assignments

def test_guarantee_can_list_assignments(client, world, auth):
    # Regression: required role was "Guarantee Dept" (typo) so nobody could list.
    r = client.get("/assignments/", headers=auth("guarantee"))
    assert r.status_code == 200 and len(r.json()) == 1


def test_assign_vendor_flow(client, world, auth):
    did = world["defect_b"].defect_id
    r = client.post("/assignments/", headers=auth("guarantee"),
                    json={"defect_id": did, "vendor_id": world["vendor_y"].vendor_id})
    assert r.status_code == 201
    assert client.get(f"/defects/{did}", headers=auth("vendor_y")).json()["status"] == "ASSIGNED"
    # Double assignment is rejected.
    r = client.post("/assignments/", headers=auth("guarantee"),
                    json={"defect_id": did, "vendor_id": world["vendor_x"].vendor_id})
    assert r.status_code == 409


def test_assign_unknown_vendor(client, world, auth):
    r = client.post("/assignments/", headers=auth("guarantee"),
                    json={"defect_id": world["defect_b"].defect_id, "vendor_id": 9999})
    assert r.status_code == 404


def test_overseer_cannot_assign(client, world, auth):
    r = client.post("/assignments/", headers=auth("overseer_b"),
                    json={"defect_id": world["defect_b"].defect_id, "vendor_id": world["vendor_y"].vendor_id})
    assert r.status_code == 403


def test_vendor_sees_own_assignments(client, world, auth):
    assert len(client.get("/assignments/vendor_assignment", headers=auth("vendor_x")).json()) == 1
    assert client.get("/assignments/vendor_assignment", headers=auth("vendor_y")).json() == []


# ------------------------------------------------------------------- users

def new_user(world, **over):
    body = {"name": "New", "email": "new@test.example", "password": "An0ther!Strong1",
            "role_id": world["roles"]["OverseeingTeam"], "organisation": "ORG_A"}
    body.update(over)
    return body


def test_only_admin_manages_users(client, world, auth):
    assert client.post("/users/", headers=auth("guarantee"), json=new_user(world)).status_code == 403
    r = client.post("/users/", headers=auth("admin"), json=new_user(world))
    assert r.status_code == 201
    assert "password" not in r.json() and "password_hash" not in r.json()


def test_multiple_users_per_organisation(client, world, auth):
    # Regression: organisation had a UNIQUE constraint (one user per org).
    assert client.post("/users/", headers=auth("admin"), json=new_user(world)).status_code == 201


def test_weak_password_rejected(client, world, auth):
    r = client.post("/users/", headers=auth("admin"), json=new_user(world, password="password"))
    assert r.status_code == 422


def test_unknown_role_rejected(client, world, auth):
    assert client.post("/users/", headers=auth("admin"), json=new_user(world, role_id=999)).status_code == 404


def test_vendor_user_requires_vendor_company(client, world, auth):
    r = client.post("/users/", headers=auth("admin"), json=new_user(world, role_id=world["roles"]["Vendor"]))
    assert r.status_code == 400


def test_get_missing_user_404(client, world, auth):
    assert client.get("/users/9999", headers=auth("admin")).status_code == 404


def test_admin_cannot_demote_self(client, world, auth):
    uid = world["users"]["admin"].user_id
    r = client.patch(f"/users/{uid}", headers=auth("admin"), json={"role_id": world["roles"]["Vendor"]})
    assert r.status_code == 400


def test_user_update_rejects_unknown_fields(client, world, auth):
    uid = world["users"]["overseer_a"].user_id
    r = client.patch(f"/users/{uid}", headers=auth("admin"), json={"password_hash": "x"})
    assert r.status_code == 422


# ----------------------------------------------------------------- vendors

def test_vendor_role_cannot_list_vendor_directory(client, world, auth):
    assert client.get("/vendors/", headers=auth("vendor_x")).status_code == 403


def test_vendor_limit_bounds(client, world, auth):
    assert client.get("/vendors/?limit=0", headers=auth("guarantee")).status_code == 422
    assert client.get("/vendors/?limit=1000", headers=auth("guarantee")).status_code == 422
