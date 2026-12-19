def create(client):
    return client.post(
        "/api/v1/contracts",
        headers={"X-Role": "initiator", "X-Actor": "Ivanov"},
        json={
            "number": "Д-001",
            "title": "Тестовый договор",
            "counterparty_name": "ООО Ромашка",
            "contract_type": "Service",
            "amount": "1000",
            "currency": "RUB",
        },
    )

def test_create_contract(client):
    r = create(client)
    assert r.status_code == 201
    assert r.json()["status"] == "draft"

def test_submit_action(client):
    obj = create(client).json()
    r = client.post(f"/api/v1/contracts/{obj['id']}/actions/submit",
                    headers={"X-Role":"initiator"}, json={"comment":"На согласование"})
    assert r.status_code == 200
    assert r.json()["status"] == "submitted"

def test_forbidden_role(client):
    obj = create(client).json()
    r = client.post(f"/api/v1/contracts/{obj['id']}/actions/submit",
                    headers={"X-Role":"lawyer"}, json={})
    assert r.status_code == 403

def test_invalid_action_state(client):
    obj = create(client).json()
    r = client.post(f"/api/v1/contracts/{obj['id']}/actions/finance_approve",
                    headers={"X-Role":"finance"}, json={})
    assert r.status_code == 409

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status":"ok","db":"ok"}

def test_history_created(client):
    obj = create(client).json()
    r = client.get(f"/api/v1/contracts/{obj['id']}/history")
    assert r.status_code == 200
    assert len(r.json()) == 1
