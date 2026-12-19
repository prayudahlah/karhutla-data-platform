"""Render konfigurasi Alertmanager Telegram dari environment.

Kalau token/chat id tidak tersedia, tulis konfigurasi default tanpa notifier
supaya Alertmanager tetap bisa start dan alert tetap terlihat di UI.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_local_env() -> None:
    """Muat .env root repo bila ada (mis. saat dijalankan langsung tanpa task)."""
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_file, override=False, interpolate=False)
TEMPLATE = ROOT / "infra" / "alertmanager" / "alertmanager.yml.tpl"
OUTPUT = ROOT / "infra" / "alertmanager" / "alertmanager.yml"
DEFAULT = """global:
  resolve_timeout: 5m

route:
  receiver: default
  group_by: [alertname, job]
  group_wait: 10s
  group_interval: 5m
  repeat_interval: 4h

receivers:
  - name: default
"""


def main() -> int:
    _load_local_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        rendered = (
            TEMPLATE.read_text(encoding="utf-8")
            .replace("__TELEGRAM_BOT_TOKEN__", token)
            .replace("__TELEGRAM_CHAT_ID__", chat_id)
        )
        print("alertmanager: Telegram aktif")
    else:
        rendered = DEFAULT
        print("alertmanager: Telegram belum dikonfigurasi, memakai receiver default")
    OUTPUT.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
