from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_storage_key_preserved_independently_of_session(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "render_authelia", ROOT / "scripts/render_authelia.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "configuration.yml"
    monkeypatch.setattr(module, "CONFIG_OUTPUT", output)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setenv("BASE_DOMAIN", "example.test")
    monkeypatch.setenv("SCHEME", "https")
    monkeypatch.setenv("AUTH_URL", "https://auth.example.test:18443")
    monkeypatch.setenv("APP_URL", "https://app.example.test:18443")
    monkeypatch.setenv("AUTHELIA_SESSION_SECRET", "s" * 48)
    monkeypatch.delenv("AUTHELIA_STORAGE_ENCRYPTION_KEY", raising=False)
    assert module._render_config()
    initial = yaml.safe_load(output.read_text())
    assert initial["storage"]["encryption_key"] == "s" * 48
    monkeypatch.setenv("AUTHELIA_STORAGE_ENCRYPTION_KEY", "s" * 48)
    monkeypatch.setenv("AUTHELIA_SESSION_SECRET", "n" * 48)
    assert module._render_config()
    updated = yaml.safe_load(output.read_text())
    assert updated["session"]["secret"] == "n" * 48
    assert updated["storage"]["encryption_key"] == initial["storage"]["encryption_key"]
    assert updated["session"]["cookies"][0]["authelia_url"].endswith(":18443")
