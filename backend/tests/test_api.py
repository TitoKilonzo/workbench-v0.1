from typing import Any

from fastapi.testclient import TestClient

PASSWORD = "a-long-password"


def register(client: TestClient, email: str) -> None:
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text


def login(client: TestClient, email: str) -> None:
    client.cookies.clear()
    client.post("/api/auth/login", json={"email": email, "password": PASSWORD})


def setup(client: TestClient) -> tuple[str, str]:
    register(client, "owner@example.com")
    project = client.post("/api/projects", json={"name": "P"}).json()["id"]
    response = client.post(f"/api/projects/{project}/datasets",
                           files={"file": ("s.csv", b"city,sales\nNBO,1\nNBO,1\nMSA,\n")})
    assert response.status_code == 201, response.text
    return project, response.json()["id"]


def test_full_flow(client: TestClient) -> None:
    project, version = setup(client)
    profile = client.get(f"/api/versions/{version}/profile").json()
    assert profile["duplicate_rows"] == 1
    assert client.get(f"/api/versions/{version}/profile").json() == profile
    pipeline: dict[str, Any] = {"steps": [{"id": "a", "op": "deduplicate"}]}
    shown = client.post(f"/api/versions/{version}/preview", json={"pipeline": pipeline}).json()
    assert len(shown["rows"]) == 2
    job = client.post(f"/api/versions/{version}/run",
                      json={"pipeline": pipeline, "output_name": "s"}).json()["job_id"]
    done = client.get(f"/api/jobs/{job}").json()
    assert done["status"] == "done", done
    listed = client.get(f"/api/projects/{project}/datasets").json()
    assert sorted((v["number"], v["rows"]) for v in listed) == [(1, 3), (2, 2)]

    chart = {"type": "bar", "x": "city"}
    assert client.post(f"/api/versions/{version}/chart", json=chart).json()["data"]
    saved = client.post(f"/api/projects/{project}/charts",
                        json={"name": "c", "version_id": version, "spec": chart})
    assert saved.status_code == 201
    assert len(client.get(f"/api/projects/{project}/charts").json()) == 1
    assert client.post(f"/api/projects/{project}/pipelines",
                       json={"name": "p", "definition": pipeline}).status_code == 201
    sql = client.post(f"/api/projects/{project}/sql",
                      json={"query": "select count(*) from s", "tables": {"s": version}})
    assert sql.json()["rows"] == [[3]]
    for kind in ("csv", "xlsx", "parquet", "powerbi"):
        assert client.get(f"/api/versions/{version}/export/{kind}").status_code == 200
    assert "def transform" in client.post(
        f"/api/versions/{version}/python", json={"pipeline": pipeline}).text
    for kind in ("pdf", "docx", "pptx"):
        body = {"title": "R", "format": kind, "sections": [{"heading": "h", "chart": chart}]}
        assert client.post(f"/api/versions/{version}/report", json=body).status_code == 200


def test_errors_are_reported(client: TestClient) -> None:
    project, version = setup(client)
    bad = {"pipeline": {"steps": [{"id": "z", "op": "drop_nulls", "columns": ["no"]}]}}
    response = client.post(f"/api/versions/{version}/preview", json=bad)
    assert response.status_code == 422
    assert response.json()["detail"]["step_id"] == "z"
    job = client.post(f"/api/versions/{version}/run",
                      json={**bad, "output_name": "x"}).json()["job_id"]
    assert client.get(f"/api/jobs/{job}").json()["status"] == "failed"
    upload = client.post(f"/api/projects/{project}/datasets", files={"file": ("a.exe", b"x")})
    assert upload.status_code == 422


def test_access_control(client: TestClient) -> None:
    project, version = setup(client)
    register(client, "other@example.com")
    assert client.get(f"/api/versions/{version}/profile").status_code == 404
    assert client.get(f"/api/projects/{project}/datasets").status_code == 404
    # A join cannot reach another user's data.
    mine = client.post("/api/projects", json={"name": "Q"}).json()["id"]
    own = client.post(f"/api/projects/{mine}/datasets",
                      files={"file": ("t.csv", b"city\nNBO\n")}).json()["id"]
    steal = {"pipeline": {"steps": [{"id": "j", "op": "join", "dataset_version_id": version,
                                     "left_on": ["city"], "right_on": ["city"]}]}}
    assert client.post(f"/api/versions/{own}/preview", json=steal).status_code == 422

    login(client, "owner@example.com")
    member = {"email": "other@example.com", "role": "viewer"}
    assert client.put(f"/api/projects/{project}/members", json=member).status_code == 204
    demote = {"email": "owner@example.com", "role": "viewer"}
    assert client.put(f"/api/projects/{project}/members", json=demote).status_code == 409
    login(client, "other@example.com")
    assert client.get(f"/api/versions/{version}/profile").status_code == 200
    run = {"pipeline": {"steps": []}, "output_name": "x"}
    assert client.post(f"/api/versions/{version}/run", json=run).status_code == 403
    client.cookies.clear()
    assert client.get("/api/projects").status_code == 401


def test_login_is_rate_limited(client: TestClient) -> None:
    register(client, "a@example.com")
    body = {"email": "a@example.com", "password": "wrong-password"}
    # Over twice the limit, so a window boundary cannot hide it.
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(25)]
    assert codes[0] == 401 and 429 in codes
