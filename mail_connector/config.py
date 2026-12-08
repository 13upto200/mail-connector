"""Configuration helpers for the LLM IMAP connector."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

APP_NAME = "LLMImapConnector"
CONFIG_SCHEMA = "llm-imap-connector-config-v1"


def platform_paths(
    environ: Mapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
) -> tuple[Path, Path]:
    env = os.environ if environ is None else environ
    current_platform = sys.platform if platform is None else platform
    user_home = Path.home() if home is None else home
    local_app_data = env.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data) / APP_NAME
        return base / "config", base / "data"
    if current_platform == "darwin":
        base = user_home / "Library" / "Application Support" / APP_NAME
        return base / "config", base / "data"
    config_root = Path(env.get("XDG_CONFIG_HOME", user_home / ".config"))
    data_root = Path(env.get("XDG_DATA_HOME", user_home / ".local" / "share"))
    return config_root / APP_NAME, data_root / APP_NAME


CONFIG_HOME, DATA_HOME = platform_paths()
APP_HOME = DATA_HOME
DEFAULT_CONFIG_PATH = CONFIG_HOME / "config.json"
DEFAULT_DB_PATH = DATA_HOME / "mail_connector.db"

DEFAULT_CONFIG: dict[str, Any] = {
    "schema": CONFIG_SCHEMA,
    "app": {"name": "LLM IMAP Connector", "timezone": "Europe/Berlin"},
    "database": {"path": str(DEFAULT_DB_PATH)},
    "accounts": [],
    "context_fetch": {
        "on_send": {"enabled": True, "limit": 10, "update_profile": True},
        "on_reply": {
            "enabled": True,
            "limit": 10,
            "include_thread": True,
            "prefer_thread": True,
            "update_profile": True,
        },
    },
    "profile_update": {
        "mode": "lazy_on_write_trigger",
        "minimum_messages_for_style": 2,
        "cleanup_profiles_after_days_without_contact": 365,
        "last_age_check": None,
        "categories": [
            "family",
            "inner-circle",
            "friends",
            "colleagues",
            "professional",
            "service",
            "public-institution",
            "unknown",
        ],
    },
    "blacklist": {
        "enabled": True,
        "emails": [],
        "domains": [],
        "address_contains": [
            "no-reply",
            "noreply",
            "newsletter",
            "notifications",
            "notification",
            "mailer-daemon",
            "bounce",
            "robot",
            "automated",
        ],
        "subject_contains": ["newsletter", "unsubscribe", "abmelden"],
    },
    "permissions": {
        "read_mail_bodies": True,
        "write_profiles": True,
        "send_mail": False,
        "delete_or_move_mail": False,
        # Oeffnen eines extrahierten Links im Standardbrowser ist eine
        # echte Aktion mit Seiteneffekt - fail-closed wie send_mail/delete_or_move_mail.
        "open_links": False,
    },
    "output": {
        "default_format": "json",
        "redact_raw_rfc822": True,
        # Verifizierungsmails stecken den Link oft in einem HTML-Button
        # ohne text/plain-Entsprechung; Default: Links werden extrahiert
        # und mitgeliefert (Toggle, keine Aktion - siehe permissions.open_links).
        "links_as_links": True,
    },
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def expand_path(value: str | Path) -> Path:
    raw = str(value)
    raw = raw.replace("%APP_DATA%", str(DATA_HOME))
    raw = raw.replace("%LOCALAPPDATA%/LLMImapConnector/data", str(DATA_HOME))
    raw = raw.replace("%LOCALAPPDATA%\\LLMImapConnector\\data", str(DATA_HOME))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        raw = raw.replace("%LOCALAPPDATA%", local_app_data)
    raw = os.path.expandvars(raw)
    raw = os.path.expanduser(raw)
    return Path(raw)


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path) if path else DEFAULT_CONFIG_PATH
    if not target.exists():
        return deepcopy(DEFAULT_CONFIG)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Config is not valid JSON: {target}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"Config root must be an object: {target}")
    merged = deep_merge(DEFAULT_CONFIG, raw)
    validate_config(merged)
    return merged


def save_config(cfg: dict[str, Any], path: str | Path | None = None) -> Path:
    validate_config(cfg)
    target = Path(path) if path else DEFAULT_CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        secure_private_file(temporary)
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            file_descriptor = -1
            handle.write(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, target)
        secure_private_file(target)
    finally:
        if file_descriptor >= 0:
            os.close(file_descriptor)
        temporary.unlink(missing_ok=True)
    return target


def ensure_config(path: str | Path | None = None) -> Path:
    target = Path(path) if path else DEFAULT_CONFIG_PATH
    if not target.exists():
        save_config(DEFAULT_CONFIG, target)
    return target


def database_path(cfg: dict[str, Any]) -> Path:
    return expand_path(cfg.get("database", {}).get("path") or DEFAULT_DB_PATH)


def account_by_id(cfg: dict[str, Any], account_id: str) -> dict[str, Any]:
    for account in cfg.get("accounts", []):
        if str(account.get("id")) == account_id:
            return account
    raise KeyError(f"Unknown account id: {account_id}")


def own_addresses(cfg: dict[str, Any]) -> set[str]:
    result = set()
    for account in cfg.get("accounts", []):
        username = str(account.get("username", "")).strip().lower()
        if username:
            result.add(username)
    return result


def secure_private_file(path: Path) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def validate_config(cfg: dict[str, Any]) -> None:
    if cfg.get("schema") != CONFIG_SCHEMA:
        raise ValueError(f"Unsupported config schema: {cfg.get('schema')!r}")

    database = cfg.get("database")
    if not isinstance(database, dict) or not isinstance(database.get("path"), str):
        raise ValueError("database.path must be a string")

    accounts = cfg.get("accounts")
    if not isinstance(accounts, list):
        raise ValueError("accounts must be a list")
    seen_ids: set[str] = set()
    for index, account in enumerate(accounts):
        if not isinstance(account, dict):
            raise ValueError(f"accounts[{index}] must be an object")
        account_id = str(account.get("id", "")).strip()
        if not account_id:
            raise ValueError(f"accounts[{index}].id must not be empty")
        if account_id in seen_ids:
            raise ValueError(f"Duplicate account id: {account_id}")
        seen_ids.add(account_id)
        port = int(account.get("port", 993))
        if not 1 <= port <= 65535:
            raise ValueError(f"Invalid port for account {account_id}: {port}")
        timeout = float(account.get("timeout_seconds", 30))
        if not 1 <= timeout <= 300:
            raise ValueError(f"Invalid timeout for account {account_id}: {timeout}")

    permissions = cfg.get("permissions")
    if not isinstance(permissions, dict):
        raise ValueError("permissions must be an object")
    for name in (
        "read_mail_bodies",
        "write_profiles",
        "send_mail",
        "delete_or_move_mail",
        "open_links",
    ):
        if not isinstance(permissions.get(name), bool):
            raise ValueError(f"permissions.{name} must be boolean")
