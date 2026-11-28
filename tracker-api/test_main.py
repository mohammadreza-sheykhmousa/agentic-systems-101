import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy.pool import StaticPool

from main import app, get_session

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@pytest.fixture(name="client")
def client_fixture():
    SQLModel.metadata.create_all(test_engine)

    def get_session_override():
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    SQLModel.metadata.drop_all(test_engine)


def register_and_login(client, username, password="secret123"):
    client.post("/register", json={"username": username, "password": password})
    response = client.post("/token", data={"username": username, "password": password})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_register_and_login(client):
    response = client.post("/register", json={"username": "alice", "password": "secret123"})
    assert response.status_code == 200
    assert response.json()["username"] == "alice"
    assert "hashed_password" not in response.json()

    response = client.post("/token", data={"username": "alice", "password": "secret123"})
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_register_duplicate_username_fails(client):
    client.post("/register", json={"username": "alice", "password": "secret123"})
    response = client.post("/register", json={"username": "alice", "password": "anotherpass"})
    assert response.status_code == 400


def test_login_wrong_password_fails(client):
    client.post("/register", json={"username": "alice", "password": "secret123"})
    response = client.post("/token", data={"username": "alice", "password": "wrongpass"})
    assert response.status_code == 401


def test_tasks_require_authentication(client):
    response = client.get("/tasks")
    assert response.status_code == 401

    response = client.post("/tasks", json={"title": "no auth task"})
    assert response.status_code == 401


def test_create_and_list_task(client):
    headers = register_and_login(client, "alice")

    response = client.post("/tasks", json={"title": "Buy milk", "done": False}, headers=headers)
    assert response.status_code == 200
    created = response.json()
    assert created["title"] == "Buy milk"
    assert created["done"] is False

    response = client.get("/tasks", headers=headers)
    assert response.status_code == 200
    titles = [task["title"] for task in response.json()]
    assert "Buy milk" in titles


def test_update_and_delete_task(client):
    headers = register_and_login(client, "alice")
    created = client.post("/tasks", json={"title": "Buy milk", "done": False}, headers=headers).json()
    task_id = created["id"]

    response = client.put(f"/tasks/{task_id}", json={"title": "Buy oat milk", "done": True}, headers=headers)
    assert response.status_code == 200
    assert response.json()["title"] == "Buy oat milk"
    assert response.json()["done"] is True

    response = client.delete(f"/tasks/{task_id}", headers=headers)
    assert response.status_code == 200

    response = client.get(f"/tasks/{task_id}", headers=headers)
    assert response.status_code == 404


def test_user_cannot_access_other_users_task(client):
    headers_a = register_and_login(client, "alice")
    headers_b = register_and_login(client, "bob")

    task = client.post("/tasks", json={"title": "Alice's secret task"}, headers=headers_a).json()
    task_id = task["id"]

    response = client.get("/tasks", headers=headers_b)
    assert task_id not in [t["id"] for t in response.json()]

    response = client.get(f"/tasks/{task_id}", headers=headers_b)
    assert response.status_code == 404

    response = client.put(f"/tasks/{task_id}", json={"title": "hacked", "done": True}, headers=headers_b)
    assert response.status_code == 404

    response = client.delete(f"/tasks/{task_id}", headers=headers_b)
    assert response.status_code == 404

    response = client.get(f"/tasks/{task_id}", headers=headers_a)
    assert response.status_code == 200


def test_habit_entry_ownership(client):
    headers_a = register_and_login(client, "alice")
    headers_b = register_and_login(client, "bob")

    habit = client.post("/habits", json={"name": "Drink water"}, headers=headers_a).json()
    habit_id = habit["id"]

    response = client.post(
        f"/habits/{habit_id}/entries", json={"completed_on": "2026-11-18"}, headers=headers_b
    )
    assert response.status_code == 404

    response = client.get(f"/habits/{habit_id}/entries", headers=headers_b)
    assert response.status_code == 404

    response = client.post(
        f"/habits/{habit_id}/entries", json={"completed_on": "2026-11-18"}, headers=headers_a
    )
    assert response.status_code == 200
