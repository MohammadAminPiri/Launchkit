import uuid


def test_owner_reads_and_renames_the_org(signup):
    ada = signup("ada@example.com")

    org = ada.get(f"/api/orgs/{ada.org_id}").json()
    assert (org["name"], org["slug"], org["plan"]) == ("ada's workspace", "ada-s-workspace", "free")

    renamed = ada.patch(f"/api/orgs/{ada.org_id}", json={"name": "  Analytical Engines  "})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Analytical Engines"
    assert renamed.json()["slug"] == "ada-s-workspace"  # slug is stable
    assert ada.patch(f"/api/orgs/{ada.org_id}", json={"name": " "}).status_code == 422
    # Line breaks would end up in an email subject line.
    injected = {"name": "Acme\nBcc: attacker@example.com"}
    assert ada.patch(f"/api/orgs/{ada.org_id}", json=injected).status_code == 422


def test_orgs_are_invisible_to_non_members(signup, client):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")

    # Another tenant's org looks exactly like one that does not exist.
    foreign = bob.get(f"/api/orgs/{ada.org_id}")
    missing = bob.get(f"/api/orgs/{uuid.uuid4()}")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
    assert bob.patch(f"/api/orgs/{ada.org_id}", json={"name": "Mine now"}).status_code == 404

    assert client.get(f"/api/orgs/{ada.org_id}").status_code == 401  # not signed in
    assert bob.get("/api/orgs/not-a-uuid").status_code == 422
