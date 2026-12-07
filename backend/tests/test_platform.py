import io
import json
import os
import zipfile
from typing import Any

import numpy as np
import polars as pl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import config
from app.db.models import Schedule
from app.db.session import get_engine
from app.exports.pbip import to_pbip
from app.ingestion import connectors
from app.ingestion.readers import IngestionError
from app.jobs import worker
from app.modeling import train
from app.modeling.forecast import forecast
from tests.test_api import login, register


def data(rows: int = 120) -> pl.DataFrame:
    rng = np.random.default_rng(0)
    x = rng.normal(size=rows)
    group = np.where(rng.random(rows) > 0.5, "a", "b")
    y = 3 * x + (group == "a") * 2 + rng.normal(scale=0.1, size=rows)
    return pl.DataFrame({
        "x": x, "group": group, "noise": rng.normal(size=rows), "y": y,
        "label": np.where(y > 1, "high", "low"),
        "day": pl.date_range(pl.date(2026, 1, 1), pl.date(2026, 1, 1) + pl.duration(days=rows - 1),
                             eager=True),
    })


@pytest.mark.parametrize("algorithm", ["auto", "linear", "random_forest", "lightgbm"])
@pytest.mark.parametrize(("task", "target"), [("regression", "y"), ("classification", "label")])
def test_supervised(task: train.Task, target: str, algorithm: str) -> None:
    result = train.train(data(), task, ["x", "group", "noise"], target, algorithm)
    assert result.report["importance"][0]["feature"] == "x"
    if algorithm == "auto":
        assert result.algorithm != "baseline"
        assert len(result.report["leaderboard"]) == 4
    json.dumps(result.report, allow_nan=False)
    scored = train.predict(result.artifact, data().drop(target))
    assert scored["prediction"].null_count() == 0


def test_clustering_and_bad_input() -> None:
    result = train.train(data(), "clustering", ["x", "group"])
    assert sum(result.report["sizes"]) == 120
    assert "cluster" in train.predict(result.artifact, data()).columns
    for kwargs in ({"features": ["day"], "target": "y"}, {"features": ["y"], "target": "y"},
                   {"features": ["x"], "target": "label"}, {"features": ["no"], "target": "y"}):
        with pytest.raises(train.ModelError):
            train.train(data(), "regression", **kwargs)  # type: ignore[arg-type]


def test_forecast_follows_a_weekly_pattern() -> None:
    days = data(140)["day"]
    frame = pl.DataFrame({"day": days, "sales": [100 + 20 * (i % 7) for i in range(140)]})
    report, result = forecast(frame, "day", "sales", "day", 14)
    assert result.height == 14
    assert report["leaderboard"][0]["mae"] < 5
    assert (result["low_95"] <= result["high_95"]).all()
    with pytest.raises(train.ModelError, match="at least"):
        forecast(frame.head(10), "day", "sales", "day", 14)


def test_pbip_layout() -> None:
    frame = pl.DataFrame({"Sales Amount": [1.5], "it's": ["a"]})
    with zipfile.ZipFile(io.BytesIO(to_pbip(frame, "my data"))) as archive:
        names = set(archive.namelist())
        assert {"my_data.pbip", "data.parquet", "my_data.SemanticModel/definition.pbism",
                "my_data.Report/definition.pbir", "my_data.Report/report.json"} <= names
        table = archive.read("my_data.SemanticModel/definition/tables/my_data.tmdl").decode()
        assert "column 'Sales Amount'" in table and "column 'it''s'" in table
        for name in names:
            if name.endswith((".json", ".pbip", ".pbir", ".pbism")):
                json.loads(archive.read(name))


def target(kind: str, port: int) -> connectors.Target:
    return connectors.Target(kind, "127.0.0.1", port, "shop",
                             "workbench" if kind == "postgresql" else "wb", "localtest", False)


@pytest.mark.skipif(not os.environ.get("WB_TEST_SOURCES"), reason="set WB_TEST_SOURCES=1")
@pytest.mark.parametrize(("kind", "port"), [("postgresql", 5432), ("mysql", 3306)])
def test_connectors_read_only(kind: str, port: int, client: TestClient) -> None:
    frame = connectors.fetch(target(kind, port), "SELECT * FROM orders ORDER BY id;")
    assert frame.height == 2
    assert frame["total"].dtype == pl.Float64 and frame["day"].dtype == pl.Date
    for query in ("DELETE FROM orders", "SELECT 1; DELETE FROM orders",
                  "WITH a AS (SELECT 1) DELETE FROM orders"):
        with pytest.raises(IngestionError):
            connectors.fetch(target(kind, port), query)
    assert connectors.fetch(target(kind, port), "select count(*) n from orders")["n"][0] == 2


def test_local_hosts_are_blocked(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WB_ALLOW_LOCAL_CONNECTIONS", "false")
    config.get_settings.cache_clear()
    for host in ("127.0.0.1", "localhost", "169.254.169.254", "0.0.0.0"):
        with pytest.raises(IngestionError):
            connectors.check_host(host)


def setup(client: TestClient) -> tuple[str, str]:
    register(client, "owner@example.com")
    project = client.post("/api/projects", json={"name": "P"}).json()["id"]
    upload = client.post(f"/api/projects/{project}/datasets",
                         files={"file": ("d.csv", data().write_csv().encode())})
    return project, upload.json()["id"]


def finish(client: TestClient, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = client.get(f"/api/jobs/{response.json()['job_id']}").json()
    assert job["status"] == "done", job
    return dict(job)


def test_model_registry_forecast_and_lineage(client: TestClient) -> None:
    project, version = setup(client)
    body = {"name": "m", "task": "regression", "features": ["x", "group"], "target": "y",
            "algorithm": "linear"}
    first = finish(client, client.post(f"/api/versions/{version}/train", json=body))
    second = finish(client, client.post(f"/api/versions/{version}/train", json=body))
    for job in (first, second):
        assert client.post(f"/api/models/{job['result_model_id']}/stage",
                           json={"stage": "production"}).status_code == 204
    models = client.get(f"/api/projects/{project}/models").json()
    assert sorted((m["number"], m["stage"]) for m in models) == [
        (1, "candidate"), (2, "production")]
    finish(client, client.post(f"/api/models/{first['result_model_id']}/predict",
                               json={"version_id": version, "output_name": "scored"}))
    finish(client, client.post(f"/api/versions/{version}/forecast", json={
        "name": "f", "date": "day", "value": "y", "frequency": "day", "horizon": 7}))
    graph = client.get(f"/api/projects/{project}/lineage").json()
    assert len(graph["nodes"]) == 6 and len(graph["edges"]) == 5
    assert client.get(f"/api/versions/{version}/export/pbip").status_code == 200
    failed = client.post(f"/api/versions/{version}/train", json={**body, "target": "label"})
    job = client.get(f"/api/jobs/{failed.json()['job_id']}").json()
    assert job["status"] == "failed" and "numeric" in job["error"]


def test_schedules_run_once_and_respect_roles(client: TestClient) -> None:
    project, _ = setup(client)
    body = {"name": "nightly", "source_name": "d", "output_name": "d_clean",
            "pipeline": {"steps": [{"id": "a", "op": "deduplicate"}]}, "interval_minutes": 60}
    created = client.post(f"/api/projects/{project}/schedules", json=body)
    assert created.status_code == 201, created.text
    assert client.post(f"/api/projects/{project}/schedules",
                       json={**body, "output_name": "d"}).status_code == 422
    with Session(get_engine()) as db:
        due = worker.claim_due(db)
        assert due == [created.json()["id"]]
        assert worker.claim_due(db) == []
    worker.execute_schedule(due[0])
    listed = client.get(f"/api/projects/{project}/schedules").json()
    assert listed[0]["last_status"].startswith("ok")
    with Session(get_engine()) as db:
        row = db.get(Schedule, due[0])
        assert row is not None
        row.pipeline = {"steps": [{"id": "x", "op": "drop_columns", "columns": ["gone"]}]}
        db.commit()
    worker.execute_schedule(due[0])
    listed = client.get(f"/api/projects/{project}/schedules").json()
    assert "missing columns" in listed[0]["last_status"]


def test_comments_and_member_removal(client: TestClient) -> None:
    project, version = setup(client)
    register(client, "peer@example.com")
    login(client, "owner@example.com")
    client.put(f"/api/projects/{project}/members",
               json={"email": "peer@example.com", "role": "viewer"})
    login(client, "peer@example.com")
    comment = client.post(f"/api/projects/{project}/comments",
                          json={"body": "check x", "version_id": version}).json()["id"]
    assert client.get(f"/api/projects/{project}/connections").status_code == 403
    login(client, "owner@example.com")
    assert client.get(f"/api/projects/{project}/comments").json()[0]["mine"] is False
    assert client.delete(f"/api/comments/{comment}").status_code == 204
    assert client.delete(
        f"/api/projects/{project}/members/owner@example.com").status_code == 409
    assert client.delete(
        f"/api/projects/{project}/members/peer@example.com").status_code == 204
    login(client, "peer@example.com")
    assert client.get(f"/api/projects/{project}/comments").status_code == 404


def test_connection_secrets(client: TestClient) -> None:
    project, _ = setup(client)
    body = {"name": "shop", "kind": "postgresql", "host": "127.0.0.1", "port": 5432,
            "database": "shop", "username": "workbench", "password": "localtest",
            "use_tls": False}
    created = client.post(f"/api/projects/{project}/connections", json=body)
    assert created.status_code == 201, created.text
    assert "localtest" not in client.get(f"/api/projects/{project}/connections").text
    with get_engine().connect() as db:
        stored: str = db.exec_driver_sql("SELECT password_encrypted FROM connections").scalar_one()
    assert stored != "localtest"
    if os.environ.get("WB_TEST_SOURCES"):
        finish(client, client.post(f"/api/connections/{created.json()['id']}/import",
                                   json={"query": "select * from orders", "output_name": "o"}))
