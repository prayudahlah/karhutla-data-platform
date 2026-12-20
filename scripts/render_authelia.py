"""Render infra/authelia/configuration.yml dan users.yml dari templat + environment.

Kenapa dirender, bukan dibaca langsung: Authelia memakai domain dan skema di
beberapa tempat (cookie, redirect, access control), dan menulisnya sebagai
variabel environment di YAML tidak selalu jelas urutannya. Satu berkas hasil
render lebih mudah diperiksa saat demo.

users.yml tidak lagi disimpan di Git: hash kata sandi hanya ada di .env atau
berkas hasil render yang gitignored. Kalau hash tidak tersedia tetapi
users.yml sudah ada, rendering dilewati agar demo lokal tidak rusak.

Jalankan: python scripts/render_authelia.py
"""

from __future__ import annotations

import argparse
import base64
import binascii
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def _load_local_env(env_file: Path | None = None) -> None:
    """Muat env dari file yang diberikan atau .env root repo bila ada."""
    target = env_file or (ROOT / ".env")
    if not target.is_file():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None
    if load_dotenv is not None:
        load_dotenv(target, override=False, interpolate=False)
        return
    # Fallback untuk image Python tanpa python-dotenv (mis. init container).
    for raw in target.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
CONFIG_TEMPLATE = ROOT / "infra" / "authelia" / "configuration.yml.tpl"
CONFIG_OUTPUT = ROOT / "infra" / "authelia" / "configuration.yml"
USERS_TEMPLATE = ROOT / "infra" / "authelia" / "users.yml.tpl"
USERS_OUTPUT = ROOT / "infra" / "authelia" / "users.yml"

MIN_SECRET_LENGTH = 32


def _read_secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    # Di .env, "$" sering perlu ditulis "$$" supaya tidak dianggap variabel.
    return value.replace("$$", "$")


def _read_hash(name: str) -> str:
    """Baca hash dari versi base64 (disarankan) atau plaintext.

    go-task/dotenv memperlakukan "$" sebagai awal variabel, jadi hash argon2
    yang ditulis langsung di .env bisa terpotong. Versi base64 aman karena
    tidak memuat "$".
    """
    encoded = os.environ.get(f"{name}_B64", "").strip()
    if encoded:
        try:
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8").strip()
        except (binascii.Error, UnicodeDecodeError):
            print(f"{name}_B64 bukan base64 yang valid.", file=sys.stderr)
            return ""
        return decoded
    return _read_secret(name)


def _public_urls(scheme: str, base_domain: str) -> tuple[str, str]:
    """URL eksternal Authelia dan portal; ikut menyertakan port lokal non-standar."""
    auth_url = os.environ.get("AUTH_URL", "").strip().rstrip("/")
    app_override = os.environ.get("APP_URL", "").strip().rstrip("/")
    if auth_url:
        parsed = urlsplit(auth_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError(f"AUTH_URL tidak valid: {auth_url!r}")
        if parsed.port:
            app_url = app_override or f"{parsed.scheme}://app.{base_domain}:{parsed.port}"
        else:
            app_url = app_override or f"{parsed.scheme}://app.{base_domain}"
        return auth_url, app_url
    app_url = app_override or f"{scheme}://app.{base_domain}"
    return f"{scheme}://auth.{base_domain}", app_url


def _render_config() -> bool:
    base_domain = os.environ.get("BASE_DOMAIN", "localhost").strip()
    scheme = os.environ.get("SCHEME", "http").strip().lower()
    secret = _read_secret("AUTHELIA_SESSION_SECRET")
    storage_key = _read_secret("AUTHELIA_STORAGE_ENCRYPTION_KEY") or secret

    if scheme not in {"http", "https"}:
        print(f"SCHEME harus http atau https, bukan {scheme!r}", file=sys.stderr)
        return False
    if not base_domain:
        print("BASE_DOMAIN tidak boleh kosong", file=sys.stderr)
        return False
    if len(secret) < MIN_SECRET_LENGTH:
        print(
            "AUTHELIA_SESSION_SECRET wajib diisi minimal "
            f"{MIN_SECRET_LENGTH} karakter. Generate dengan: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"',
            file=sys.stderr,
        )
        return False
    if len(storage_key) < MIN_SECRET_LENGTH:
        print("AUTHELIA_STORAGE_ENCRYPTION_KEY minimal 32 karakter.", file=sys.stderr)
        return False
    try:
        auth_external_url, app_external_url = _public_urls(scheme, base_domain)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return False

    rendered = (
        CONFIG_TEMPLATE.read_text(encoding="utf-8")
        .replace("__BASE_DOMAIN__", base_domain)
        .replace("__SCHEME__", scheme)
        .replace("__SESSION_SECRET__", secret)
        .replace("__STORAGE_ENCRYPTION_KEY__", storage_key)
        .replace("__COOKIE_SECURE__", "true" if scheme == "https" else "false")
        .replace("__AUTH_EXTERNAL_URL__", auth_external_url)
        .replace("__APP_EXTERNAL_URL__", app_external_url)
    )
    CONFIG_OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"ditulis: {CONFIG_OUTPUT.relative_to(ROOT)}")
    print(f"domain : {app_external_url}")
    return True


def _render_users() -> bool:
    viewer = _read_hash("AUTHELIA_VIEWER_PASSWORD_HASH")
    admin = _read_hash("AUTHELIA_ADMIN_PASSWORD_HASH")

    if not viewer and not admin and USERS_OUTPUT.is_file():
        print(
            "users.yml sudah ada dan hash tidak diisi; rendering dilewati.",
            file=sys.stderr,
        )
        return True
    if not viewer or not admin:
        print(
            "AUTHELIA_VIEWER_PASSWORD_HASH_B64 dan AUTHELIA_ADMIN_PASSWORD_HASH_B64 "
            "wajib diisi untuk membuat users.yml. Lihat .env.example.",
            file=sys.stderr,
        )
        return False
    for name, value in (("viewer", viewer), ("admin", admin)):
        if not value.startswith("$argon2"):
            print(
                f"Hash {name} tidak terlihat seperti argon2id (harus diawali $argon2).",
                file=sys.stderr,
            )
            return False

    rendered = (
        USERS_TEMPLATE.read_text(encoding="utf-8")
        .replace("__VIEWER_PASSWORD_HASH__", viewer)
        .replace("__ADMIN_PASSWORD_HASH__", admin)
    )
    USERS_OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"ditulis: {USERS_OUTPUT.relative_to(ROOT)}")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render infra/authelia/configuration.yml dan users.yml"
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="file env sumber (default: .env di root repo)",
    )
    args = parser.parse_args(argv)
    _load_local_env(Path(args.env_file) if args.env_file else None)
    ok_config = _render_config()
    ok_users = _render_users()
    return 0 if ok_config and ok_users else 2


if __name__ == "__main__":
    raise SystemExit(main())
