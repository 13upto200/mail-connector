"""Privacy helpers shared by CLI and context surfaces."""

from __future__ import annotations

from typing import Any


def body_access_allowed(cfg: dict[str, Any]) -> bool:
    return bool(cfg.get("permissions", {}).get("read_mail_bodies", True))


def redact_message_body(message: dict[str, Any]) -> dict[str, Any]:
    redacted = dict(message)
    for field in ("body_text", "body_html", "snippet"):
        if field in redacted:
            redacted[field] = None
    redacted["body_access"] = "redacted_by_permission"
    return redacted


def apply_body_permission(
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    if body_access_allowed(cfg):
        return messages
    return [redact_message_body(message) for message in messages]
