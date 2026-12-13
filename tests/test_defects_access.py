"""Object-level authorization (IDOR / BOLA) and workflow tests for defects."""


def ids(resp):
    return sorted(d["defect_id"] for d in resp.json())


# ------------------------------------------------------------------ reads

def test_guarantee_sees_all_defects(client, world, auth):
    r = client.get("/defects/", headers=auth("guarantee"))
    assert ids(r) == sorted([world["defect_a"].defect_id, world["defect_b"].defect_id])


def test_overseer_sees_only_own_org(client, world, auth):
    r = client.get("/defects/", headers=auth("overseer_a"))
    assert ids(r) == [world["defect_a"].defect_id]


def test_vendor_sees_only_assigned(client, world, auth):
    assert ids(client.get("/defects/", headers=auth("vendor_x"))) == [world["defect_a"].defect_id]
    assert ids(client.get("/defects/", headers=auth("vendor_y"))) == []


def test_admin_cannot_list_defects(client, world, auth):
    # Previously unknown roles fell through with no filter and saw every defect.
    assert client.get("/defects/", headers=auth("admin")).status_code == 403


def test_idor_overseer_cannot_read_other_org_defect(client, world, auth):
    did = world["defect_b"].defect_id
    assert client.get(f"/defects/{did}", headers=auth("overseer_a")).status_code == 404
    assert client.get(f"/defects/{did}/history", headers=auth("overseer_a")).status_code == 404


def test_idor_vendor_cannot_read_unassigned_defect(client, world, auth):
    did = world["defect_a"].defect_id
    assert client.get(f"/defects/{did}", headers=auth("vendor_y")).status_code == 404
    assert client.get(f"/defects/{did}", headers=auth("vendor_x")).status_code == 200


# ----------------------------------------------------------------- create

def test_overseer_creates_defect_on_own_vessel(client, world, auth):
    r = client.post("/defects/", headers=auth("overseer_a"), json={
        "vessel_id": world["vessel_a"].vessel_id, "equipment_id": world["equip_a"].equipment_id,
        "description": "Gearbox vibration"})
    assert r.status_code == 201
    assert r.json()["status"] == "OPEN"


def test_overseer_cannot_create_defect_on_other_org_vessel(client, world, auth):
    r = client.post("/defects/", headers=auth("overseer_a"), json={
        "vessel_id": world["vessel_b"].vessel_id, "equipment_id": world["equip_b"].equipment_id,
        "description": "x" * 10})
    assert r.status_code == 404


def test_equipment_must_belong_to_vessel(client, world, auth):
    r = client.post("/defects/", headers=auth("overseer_a"), json={
        "vessel_id": world["vessel_a"].vessel_id, "equipment_id": world["equip_b"].equipment_id,
        "description": "mismatch"})
    assert r.status_code == 400


def test_create_defect_rejects_unknown_fields(client, world, auth):
    r = client.post("/defects/", headers=auth("overseer_a"), json={
        "vessel_id": world["vessel_a"].vessel_id, "equipment_id": world["equip_a"].equipment_id,
        "description": "ok desc", "status": "CLOSED"})
    assert r.status_code == 422


def test_vendor_cannot_create_defect(client, world, auth):
    r = client.post("/defects/", headers=auth("vendor_x"), json={
        "vessel_id": world["vessel_a"].vessel_id, "equipment_id": world["equip_a"].equipment_id,
        "description": "nope"})
    assert r.status_code == 403


# ----------------------------------------------------------------- status

def patch_status(client, headers, defect_id, status):
    return client.patch(f"/defects/{defect_id}/status", headers=headers, json={"status": status})


def test_idor_vendor_cannot_update_unassigned_defect(client, world, auth):
    # The original bug: any vendor could move any defect to IN_PROGRESS/RESOLVED.
    r = patch_status(client, auth("vendor_y"), world["defect_a"].defect_id, "IN_PROGRESS")
    assert r.status_code == 404


def test_full_lifecycle(client, world, auth):
    did = world["defect_a"].defect_id
    assert patch_status(client, auth("vendor_x"), did, "IN_PROGRESS").status_code == 200
    assert patch_status(client, auth("vendor_x"), did, "RESOLVED").status_code == 200
    assert patch_status(client, auth("guarantee"), did, "ACCEPTED").status_code == 200
    r = patch_status(client, auth("guarantee"), did, "CLOSED")
    assert r.status_code == 200 and r.json()["status"] == "CLOSED"

    history = client.get(f"/defects/{did}/history", headers=auth("guarantee")).json()
    assert [h["new_value"] for h in history if h["action"] == "STATUS_UPDATE"][:4] == \
        ["CLOSED", "ACCEPTED", "RESOLVED", "IN_PROGRESS"]


def test_invalid_status_value_rejected(client, world, auth):
    assert patch_status(client, auth("guarantee"), world["defect_a"].defect_id, "HACKED").status_code == 422


def test_invalid_transition_rejected(client, world, auth):
    # ASSIGNED -> CLOSED skips the workflow.
    assert patch_status(client, auth("guarantee"), world["defect_a"].defect_id, "CLOSED").status_code == 409


def test_wrong_role_for_transition(client, world, auth):
    # Only the vendor may start work; the overseer and guarantee dept may not.
    did = world["defect_a"].defect_id
    assert patch_status(client, auth("overseer_a"), did, "IN_PROGRESS").status_code == 403
    assert patch_status(client, auth("guarantee"), did, "IN_PROGRESS").status_code == 403


def test_assigned_cannot_be_set_via_status_patch(client, world, auth):
    # OPEN -> ASSIGNED must go through /assignments (which records the vendor).
    assert patch_status(client, auth("guarantee"), world["defect_b"].defect_id, "ASSIGNED").status_code == 409
