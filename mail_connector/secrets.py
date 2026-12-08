"""Secret resolution helpers."""

from __future__ import annotations

import os
from typing import Any


def resolve_password(account: dict[str, Any]) -> str:
    env_name = str(account.get("password_env", "")).strip()
    if env_name and os.environ.get(env_name):
        return os.environ[env_name]

    service = str(account.get("keyring_service", "")).strip()
    user = str(account.get("keyring_user", "") or account.get("username", "")).strip()
    if service and user:
        try:
            import keyring  # type: ignore

            password = keyring.get_password(service, user)
            if password:
                return password
        except Exception:
            pass

    return str(account.get("password", "") or "")
