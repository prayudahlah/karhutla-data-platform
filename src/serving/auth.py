"""Identitas pengguna dari header Authelia/Caddy."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from serving.deps import get_settings
from serving.settings import Settings


@dataclass(frozen=True)
class Identity:
    user: str
    groups: tuple[str, ...]
    is_admin: bool
    is_operator: bool


def get_identity(request: Request) -> Identity:
    user = request.headers.get("Remote-User", "").strip()
    raw_groups = request.headers.get("Remote-Groups", "")
    groups = tuple(group.strip() for group in raw_groups.split(",") if group.strip())
    return Identity(
        user=user,
        groups=groups,
        is_admin="admin" in groups,
        is_operator="operator" in groups,
    )


def require_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Identity:
    """Wajib login saat AUTH_REQUIRED aktif."""
    identity = get_identity(request)
    if settings.auth_required and not identity.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Butuh login SSO",
        )
    return identity


def require_admin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Identity:
    """Wajib grup admin saat AUTH_REQUIRED aktif."""
    identity = get_identity(request)
    if not settings.auth_required:
        return identity
    if not identity.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Butuh login SSO",
        )
    if not identity.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Butuh grup admin",
        )
    return identity


def require_operator(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Identity:
    """Wajib grup operator atau admin saat AUTH_REQUIRED aktif."""
    identity = get_identity(request)
    if not settings.auth_required:
        return identity
    if not identity.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Butuh login SSO",
        )
    if not (identity.is_operator or identity.is_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Butuh grup operator atau admin",
        )
    return identity
