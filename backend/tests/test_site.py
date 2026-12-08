from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli import main
from app.db.models import User
from app.db.session import get_engine
from tests.test_api import login, register

CONTACT = {"name": "Ada", "email": "ada@example.com", "topic": "deployment",
           "message": "How do I run this on our servers?"}


def test_contact_form_and_admin_inbox(client: TestClient) -> None:
    assert client.post("/api/contact", json=CONTACT).status_code == 201
    # A filled hidden field marks a bot: accepted, but not stored.
    assert client.post("/api/contact", json={**CONTACT, "website": "x.com"}).status_code == 201
    assert client.post("/api/contact", json={**CONTACT, "message": "short"}).status_code == 422
    register(client, "boss@example.com")
    assert client.get("/api/admin/messages").status_code == 403
    assert client.get("/api/auth/me").json()["is_admin"] is False
    assert main(["make-admin", "boss@example.com"]) == 0
    assert client.get("/api/auth/me").json()["is_admin"] is True
    inbox = client.get("/api/admin/messages").json()
    assert [m["name"] for m in inbox] == ["Ada"]
    assert client.delete(f"/api/admin/messages/{inbox[0]['id']}").status_code == 204
    assert client.get("/api/admin/messages").json() == []
    assert main(["make-admin", "nobody@example.com"]) == 1
    assert main(["remove-admin", "boss@example.com"]) == 0
    with Session(get_engine()) as db:
        assert db.query(User).filter_by(email="boss@example.com").one().is_admin is False


def test_contact_form_is_rate_limited(client: TestClient) -> None:
    codes = [client.post("/api/contact", json=CONTACT).status_code for _ in range(8)]
    assert codes[:5] == [201] * 5 and codes[5:] == [429] * 3


def test_overview_and_single_project(client: TestClient) -> None:
    register(client, "owner@example.com")
    project = client.post("/api/projects", json={"name": "P"}).json()["id"]
    assert client.get(f"/api/projects/{project}").json()["role"] == "owner"
    empty = client.get(f"/api/projects/{project}/overview").json()
    assert empty["counts"]["datasets"] == 0 and empty["recent_versions"] == []
    upload = client.post(f"/api/projects/{project}/datasets",
                         files={"file": ("a.csv", b"x\n1\n2\n")}).json()
    assert upload["source"] == "upload: a.csv" and upload["created_at"]
    client.post(f"/api/projects/{project}/sql",
                json={"query": "select * from a", "tables": {"a": upload["id"]}})
    seen = client.get(f"/api/projects/{project}/overview").json()
    assert seen["counts"]["datasets"] == 1 and seen["recent_versions"][0]["rows"] == 2
    actions = {a["action"]: a for a in seen["activity"]}
    assert actions["dataset_upload"]["email"] == "owner@example.com"
    assert actions["sql_query"]["detail"] == ""  # query text is not shown
    register(client, "stranger@example.com")
    assert client.get(f"/api/projects/{project}").status_code == 404
    assert client.get(f"/api/projects/{project}/overview").status_code == 404
    login(client, "owner@example.com")
