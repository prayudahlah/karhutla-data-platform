from __future__ import annotations

import json

from fastapi.testclient import TestClient

from serving.main import create_app
from serving.settings import Settings


def _settings(tmp_path):
    return Settings(gold_root=tmp_path, catalog_root=tmp_path)


def _write(tmp_path, catalog, lineage=None):
    (tmp_path / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    if lineage is not None:
        (tmp_path / "lineage.json").write_text(json.dumps(lineage), encoding="utf-8")


def _catalog():
    return {
        "layer": "gold",
        "run_id": "run-uji",
        "table_count": 1,
        "tables": [
            {
                "name": "cell_daily",
                "owner": "Kelompok 8",
                "layer": "gold",
                "status": "implemented",
                "classification": "public",
                "retention": "mengikuti Silver",
                "grain": "satu baris per sel per hari",
                "business_key": ["cell_id", "date"],
                "location": {"storage": "Garage", "prefix": "gold/cell_daily"},
                "freshness": {"expected": "harian"},
                "quality_rules": ["cell_id unik"],
                "consumers": ["dashboard"],
                "source_models": ["hotspot_scar_label"],
                "schema": {
                    "cell_id": {"type": "string", "description": "indeks sel"},
                    "label_risk": {"type": "integer"},
                },
            }
        ],
    }


def _raw_dataset():
    return {
        "name": "firms_hotspot_raw",
        "owner": "Kelompok 8 - Batch",
        "layer": "bronze",
        "status": "implemented",
        "classification": "public",
        "retention": {"topic": "7 hari", "bronze": "tanpa batas"},
        "refresh_schedule": "polling setiap 10 menit",
        "freshness": {"expected": "harian"},
        "location": {
            "storage": "Garage (S3-compatible)",
            "bucket": "lakehouse",
            "prefix": "bronze/firms",
        },
        "format": "JSON Lines",
        "grain": "Satu baris per hotspot",
        "schema": {
            "event_id": {"type": "string", "description": "id event"},
        },
        "quality_rules": ["event_id unik"],
        "consumers": ["silver_firms_hotspot"],
        "lineage": {
            "upstream": "NASA FIRMS",
            "pipeline": "stream -> bronze",
            "downstream": "silver -> gold",
        },
        "owner_contact": "lihat README repository",
    }


def _lineage():
    return {
        "layer": "gold",
        "run_id": "run-uji",
        "node_count": 2,
        "edge_count": 1,
        "nodes": [
            {"id": "firms", "layer": "bronze", "type": "source"},
            {"id": "cell_daily", "layer": "gold", "type": "table"},
        ],
        "edges": [{"from": "firms", "to": "cell_daily", "note": "dbt ref"}],
        "event_count": 2,
        "events": [
            {
                "run_id": "run-uji",
                "job": "gold.daily",
                "inputs": ["firms"],
                "outputs": ["cell_daily"],
                "consumers": ["fastapi"],
                "status": "success",
                "started_at": "2026-12-19T20:55:13Z",
                "finished_at": "2026-12-19T20:55:13Z",
            },
            {
                "run_id": "run-gagal",
                "job": "ml.inference",
                "inputs": ["cell_daily"],
                "outputs": [],
                "consumers": [],
                "status": "failed",
                "started_at": "2026-12-19T21:00:00Z",
                "finished_at": "2026-12-19T21:00:01Z",
            },
        ],
    }


def test_portal_shows_notice_without_catalog(tmp_path):
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/?klasik=1")

    assert response.status_code == 200
    assert "Katalog belum ada" in response.text


def test_catalog_lists_tables(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/catalog?klasik=1")

    assert response.status_code == 200
    assert "cell_daily" in response.text
    assert "Terpasang" in response.text


def test_dataset_page_renders_schema(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/catalog/cell_daily?klasik=1")

    assert response.status_code == 200
    assert "label_risk" in response.text
    assert "indeks sel" in response.text


def test_unknown_dataset_returns_404(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    assert client.get("/catalog/tidak-ada").status_code == 404


def test_catalog_lists_raw_metadata(tmp_path):
    catalog = _catalog()
    catalog["raw_dataset_count"] = 1
    catalog["raw_datasets"] = [_raw_dataset()]
    _write(tmp_path, catalog)
    client = TestClient(create_app(_settings(tmp_path)))

    klassik = client.get("/catalog?klasik=1").text
    assert "Dataset raw (Bronze)" in klassik
    assert "firms_hotspot_raw" in klassik
    assert "polling setiap 10 menit" in klassik
    assert "bronze/firms" in klassik

    react = client.get("/catalog").text
    assert '"raw_datasets"' in react
    assert '"firms_hotspot_raw"' in react


def test_raw_dataset_detail_renders_metadata(tmp_path):
    catalog = _catalog()
    catalog["raw_dataset_count"] = 1
    catalog["raw_datasets"] = [_raw_dataset()]
    _write(tmp_path, catalog)
    client = TestClient(create_app(_settings(tmp_path)))

    klassik = client.get("/catalog/firms_hotspot_raw?klasik=1")
    assert klassik.status_code == 200
    assert "firms_hotspot_raw" in klassik.text
    assert "JSON Lines" in klassik.text
    assert "NASA FIRMS" in klassik.text
    assert "lihat README repository" in klassik.text
    assert "event_id" in klassik.text
    assert "Bronze" in klassik.text

    react = client.get("/catalog/firms_hotspot_raw")
    assert react.status_code == 200
    assert 'data-page="dataset"' in react.text
    assert '"is_raw": true' in react.text
    assert '"firms_hotspot_raw"' in react.text


def test_lineage_page_lists_edges(tmp_path):
    _write(tmp_path, _catalog(), _lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/lineage?klasik=1")

    assert response.status_code == 200
    assert "firms" in response.text
    assert "dbt ref" in response.text


def test_lineage_page_shows_event_activity_newest_first(tmp_path):
    _write(tmp_path, _catalog(), _lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/lineage?klasik=1").text

    assert "Aktivitas run" in html
    assert "2 event" in html
    assert "1 sukses" in html
    assert "1 gagal" in html
    assert "gold.daily" in html
    assert "ml.inference" in html
    assert "fastapi" in html
    assert html.index("ml.inference") < html.index("gold.daily")


def test_lineage_page_without_events_shows_notice(tmp_path):
    lineage = _lineage()
    lineage.pop("events")
    lineage.pop("event_count")
    _write(tmp_path, _catalog(), lineage)
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/lineage?klasik=1").text

    assert "Belum ada event lineage" in html
    assert "Aktivitas run" in html


def test_admin_page_shows_identity_header(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/admin", headers={"Remote-User": "admin", "Remote-Groups": "admin"})

    assert response.status_code == 200
    assert "admin" in response.text


def test_dashboard_page_renders(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert '<h1 class="serif">Pantau Karhutla</h1>' in response.text
    assert "/static/dashboard.css" in response.text
    # React bila build tersedia; Jinja sebagai fallback.
    assert (
        "/static/dashboard-react/dashboard-react.js" in response.text
        or "/static/dashboard.js" in response.text
    )


def test_dashboard_klasik_page_renders(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/dashboard/klasik")

    assert response.status_code == 200
    assert "Total hotspot" in response.text
    assert "/static/dashboard.js" in response.text


def test_header_shows_logged_in_user(tmp_path):
    _write(tmp_path, _catalog())
    settings = Settings(
        gold_root=tmp_path, catalog_root=tmp_path, auth_url="https://auth.contoh"
    )
    client = TestClient(create_app(settings))

    response = client.get("/", headers={"Remote-User": "viewer"})

    assert response.status_code == 200
    assert "viewer" in response.text
    assert "Keluar" in response.text


def test_header_hides_sso_button_without_auth_url(tmp_path):
    _write(tmp_path, _catalog())
    settings = Settings(gold_root=tmp_path, catalog_root=tmp_path, auth_url="")
    client = TestClient(create_app(settings))

    response = client.get("/?klasik=1")

    assert response.status_code == 200
    assert "Masuk SSO" not in response.text


def test_header_shows_sso_button_with_auth_url(tmp_path):
    _write(tmp_path, _catalog())
    settings = Settings(
        gold_root=tmp_path, catalog_root=tmp_path, auth_url="https://auth.contoh"
    )
    client = TestClient(create_app(settings))

    response = client.get("/?klasik=1")

    assert response.status_code == 200
    assert 'href="https://auth.contoh"' in response.text


def test_peta_page_renders(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/peta")

    assert response.status_code == 200
    # React bila build tersedia; Jinja sebagai fallback.
    assert (
        "/static/peta-react/peta-react.js" in response.text
        or "/static/peta.js" in response.text
    )


def test_peta_klasik_page_renders(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/peta/klasik")

    assert response.status_code == 200
    assert "Peta pemantauan" in response.text
    assert "/static/peta.js" in response.text


def test_dashboard_button_points_to_react_dashboard(tmp_path):
    _write(tmp_path, _catalog())
    settings = Settings(gold_root=tmp_path, catalog_root=tmp_path)
    client = TestClient(create_app(settings))

    response = client.get("/?klasik=1", headers={"Remote-User": "viewer"})

    assert 'href="/dashboard"' in response.text
    assert "Metabase" not in response.text


def test_lineage_graph_renders_nodes_edges_and_links(tmp_path):
    _write(tmp_path, _catalog(), _lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/lineage?klasik=1").text

    assert html.count('class="ln-node ') == 2
    assert html.count('marker-end="url(#ln-arrow') == 1
    assert 'href="/catalog/cell_daily"' in html
    assert 'class="ln-rail gold"' in html
    assert 'role="group"' in html
    assert "marker-end" in html


def _chain_lineage():
    return {
        "layer": "gold",
        "run_id": "run-uji",
        "node_count": 4,
        "edge_count": 3,
        "nodes": [
            {"id": "firms", "layer": "bronze", "type": "source"},
            {"id": "hotspot", "layer": "silver", "type": "dataset"},
            {"id": "lain", "layer": "silver", "type": "dataset"},
            {"id": "cell_daily", "layer": "gold", "type": "table"},
        ],
        "edges": [
            {"from": "firms", "to": "hotspot", "note": "normalisasi"},
            {"from": "firms", "to": "lain", "note": "normalisasi"},
            {"from": "hotspot", "to": "cell_daily", "note": "dbt ref"},
        ],
    }


def test_lineage_focus_keeps_only_related_edges(tmp_path):
    _write(tmp_path, _catalog(), _chain_lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/lineage", params={"focus": "hotspot", "klasik": "1"}).text

    assert html.count('marker-end="url(#ln-arrow') == 2
    assert "1 hulu, 1 hilir" in html
    assert "Tampilkan semua" in html
    assert 'class="ln-node silver dim"' in html


def test_lineage_unknown_focus_keeps_full_graph(tmp_path):
    _write(tmp_path, _catalog(), _chain_lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/lineage", params={"focus": "tidak-ada", "klasik": "1"}).text

    assert html.count('marker-end="url(#ln-arrow') == 3
    assert "Node tidak ditemukan" in html


def test_home_react_shell(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/")

    assert response.status_code == 200
    assert 'data-page="home"' in response.text
    assert "/static/portal-react/portal-react.js" in response.text


def test_catalog_react_payload(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/catalog")

    assert response.status_code == 200
    assert 'data-page="catalog"' in response.text
    assert "cell_daily" in response.text


def test_dataset_react_payload(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/catalog/cell_daily")

    assert response.status_code == 200
    assert 'data-page="dataset"' in response.text
    assert "business_key" in response.text


def test_lineage_react_payload(tmp_path):
    _write(tmp_path, _catalog(), _lineage())
    client = TestClient(create_app(_settings(tmp_path)))

    response = client.get("/lineage")

    assert response.status_code == 200
    assert 'data-page="lineage"' in response.text
    assert '"edges"' in response.text
    assert '"events"' in response.text
    assert '"job": "ml.inference"' in response.text
    assert '"event_counts"' in response.text


def test_graph_places_layers_left_to_right():
    from serving.portal.graph import build_graph

    graph = build_graph(_chain_lineage(), {"cell_daily"})

    assert graph is not None
    positions = {node["id"]: node for node in graph["nodes"]}
    assert positions["firms"]["x"] < positions["hotspot"]["x"] < positions["cell_daily"]["x"]
    assert positions["hotspot"]["y"] != positions["lain"]["y"]
    assert graph["edges"][0]["path"].startswith("M ")


def test_catalog_summary_counts_tables_and_columns(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/catalog?klasik=1").text

    assert '<span class="cat-label">Tabel</span><span class="cat-value mono">1<' in html
    assert '<span class="cat-label">Kolom terpasang</span><span class="cat-value mono">2<' in html
    assert 'data-label="Kolom"' in html
    assert 'class="col-meter' in html


def _catalog_with_location():
    catalog = _catalog()
    catalog["tables"][0]["location"] = {
        "storage": "Garage",
        "prefix": "gold/cell_daily",
        "publish": {
            "table_format": "Iceberg v2",
            "publish_command": "python -m batch.gold.publish --table cell_daily",
            "partition_note": "Partisi memakai tanggal fitur.",
        },
    }
    catalog["tables"][0]["freshness"] = {
        "expected": "harian",
        "alert_threshold": "tidak ada baris baru lebih dari 26 jam",
        "measured_by": "freshness_at",
    }
    return catalog


def test_dataset_shows_structured_location_and_freshness(tmp_path):
    _write(tmp_path, _catalog_with_location())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/catalog/cell_daily?klasik=1").text

    assert "Format tabel" in html
    assert "Iceberg v2" in html
    assert "Perintah publish" in html
    assert "python -m batch.gold.publish --table cell_daily" in html
    assert "Partisi memakai tanggal fitur." in html
    assert "Ambang alert" in html
    assert "tidak ada baris baru lebih dari 26 jam" in html
    assert "Lihat JSON lokasi" in html


def test_dataset_schema_lists_columns_with_type(tmp_path):
    _write(tmp_path, _catalog())
    client = TestClient(create_app(_settings(tmp_path)))

    html = client.get("/catalog/cell_daily?klasik=1").text

    assert "2 kolom" in html
    assert '<span class="type-badge mono">string</span>' in html
    assert "indeks sel" in html


def test_nav_uses_avatar_with_role(tmp_path):
    _write(tmp_path, _catalog())
    settings = Settings(
        gold_root=tmp_path, catalog_root=tmp_path, auth_url="https://auth.contoh"
    )
    client = TestClient(create_app(settings))

    html = client.get("/", headers={"Remote-User": "viewer", "Remote-Groups": "admin"}).text

    assert '<details class="nav-account">' in html
    assert 'class="nav-avatar is-admin"' in html
    assert 'aria-label="Menu akun viewer, peran admin"' in html
    assert ">V</span>" in html
    assert 'class="account-item" href=' in html
    assert ">Keluar</a>" in html



def test_service_links_follow_sso_role(tmp_path):
    settings = Settings(
        gold_root=tmp_path,
        catalog_root=tmp_path,
        auth_required=True,
        grafana_url="https://grafana.example.test",
        loki_url="https://grafana.example.test/d/karhutla-logs/karhutla-logs",
        mlflow_url="https://mlflow.example.test",
        prefect_url="https://prefect.example.test",
    )
    client = TestClient(create_app(settings))
    for group in ("viewer", "operator", "not-admin"):
        response = client.get("/", headers={"Remote-User": group, "Remote-Groups": group})
        assert response.status_code == 200
        assert settings.loki_url in response.text
        assert settings.mlflow_url not in response.text
        assert settings.prefect_url not in response.text
    admin = client.get("/", headers={"Remote-User": "admin", "Remote-Groups": "admin"})
    assert settings.mlflow_url in admin.text
    assert settings.prefect_url in admin.text
    assert settings.loki_url in admin.text
