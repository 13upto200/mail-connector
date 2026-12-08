"""Command line interface for the LLM IMAP connector."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .config import (
    DEFAULT_CONFIG,
    account_by_id,
    database_path,
    ensure_config,
    load_config,
    own_addresses,
    save_config,
)
from .context import build_context
from .database import MailDatabase
from .imap_client import ImapConnector
from .links import extract_links, open_link
from .privacy import apply_body_permission, body_access_allowed, redact_message_body
from .profile import build_profile, is_blacklisted, normalize_address


def emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def positive_int(value: str) -> int:
    parsed = int(value)
    if not 1 <= parsed <= 1000:
        raise argparse.ArgumentTypeError("must be an integer between 1 and 1000")
    return parsed


def positive_uid(value: str) -> int:
    parsed = int(value)
    if not 1 <= parsed <= 0xFFFFFFFF:
        raise argparse.ArgumentTypeError("must be an IMAP UID between 1 and 4294967295")
    return parsed


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="mailc", description="LLM-friendly IMAP connector")
    root.add_argument("--config", help="Path to config JSON")
    sub = root.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create config if missing")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing config")

    accounts = sub.add_parser("accounts", help="Account commands")
    accounts_sub = accounts.add_subparsers(dest="accounts_cmd", required=True)
    accounts_sub.add_parser("list", help="List configured accounts").add_argument(
        "--json", action="store_true"
    )

    p_folders = sub.add_parser("folders", help="List IMAP folders")
    p_folders.add_argument("--account", required=True)
    p_folders.add_argument("--json", action="store_true")

    p_sync = sub.add_parser("sync", help="Sync an IMAP folder into SQLite")
    p_sync.add_argument("--account", required=True)
    p_sync.add_argument("--folder", default="INBOX")
    p_sync.add_argument("--limit", type=positive_int, default=None)
    p_sync.add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="Search local cache")
    p_search.add_argument("query")
    p_search.add_argument("--account")
    p_search.add_argument("--folder")
    p_search.add_argument("--limit", type=positive_int, default=20)
    p_search.add_argument("--json", action="store_true")

    p_read = sub.add_parser("read", help="Read one cached message")
    p_read.add_argument("--account", required=True)
    p_read.add_argument("--folder", required=True)
    p_read.add_argument("--uid", required=True, type=positive_uid)
    p_read.add_argument("--json", action="store_true")

    p_links = sub.add_parser(
        "links", help="Extract http(s) links from a cached message's HTML body"
    )
    p_links.add_argument("--account", required=True)
    p_links.add_argument("--folder", required=True)
    p_links.add_argument("--uid", required=True, type=positive_uid)

    p_open_link = sub.add_parser(
        "open-link", help="Open one previously listed link in the default browser"
    )
    p_open_link.add_argument("--account", required=True)
    p_open_link.add_argument("--folder", required=True)
    p_open_link.add_argument("--uid", required=True, type=positive_uid)
    p_open_link.add_argument("--nr", required=True, type=positive_int, help="Link index from 'links'")
    p_open_link.add_argument(
        "--yes",
        action="store_true",
        help="Confirms opening. Without this flag the link is only shown, never opened.",
    )

    contact = sub.add_parser("contact", help="Contact commands")
    contact_sub = contact.add_subparsers(dest="contact_cmd", required=True)
    p_stream = contact_sub.add_parser("stream", help="List recent mail with a contact")
    p_stream.add_argument("address")
    p_stream.add_argument("--limit", type=positive_int, default=10)
    p_stream.add_argument("--json", action="store_true")

    profile = sub.add_parser("profile", help="Profile commands")
    profile_sub = profile.add_subparsers(dest="profile_cmd", required=True)
    p_ensure = profile_sub.add_parser("ensure", help="Create or update a contact profile")
    p_ensure.add_argument("address")
    p_ensure.add_argument("--limit", type=positive_int, default=10)
    p_ensure.add_argument("--category")
    p_ensure.add_argument("--category-source", default="user")
    p_ensure.add_argument("--evidence-level", default="high")
    p_ensure.add_argument("--json", action="store_true")

    profiles = sub.add_parser("profiles", help="Profiles maintenance")
    profiles_sub = profiles.add_subparsers(dest="profiles_cmd", required=True)
    p_cleanup = profiles_sub.add_parser("cleanup", help="Delete stale profiles")
    p_cleanup.add_argument("--older-than-days", type=positive_int)
    p_cleanup.add_argument("--json", action="store_true")

    p_context = sub.add_parser(
        "context", aliases=["draft-context"], help="Build send/reply context"
    )
    p_context.add_argument("address")
    p_context.add_argument("--mode", choices=["new", "reply"], default="new")
    p_context.add_argument("--thread-message-id")
    p_context.add_argument("--thread-subject")
    p_context.add_argument("--category")
    p_context.add_argument("--category-source")
    p_context.add_argument("--evidence-level")
    p_context.add_argument("--json", action="store_true")

    p_thread = sub.add_parser("thread", help="Read cached thread")
    thread_selector = p_thread.add_mutually_exclusive_group(required=True)
    thread_selector.add_argument("--message-id")
    thread_selector.add_argument("--subject")
    p_thread.add_argument("--limit", type=positive_int, default=30)
    p_thread.add_argument("--json", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    try:
        args = parser().parse_args(argv)
        return dispatch(args)
    except SystemExit as exc:
        if exc.code == 0:
            return 0
        emit({"ok": False, "error": "invalid_arguments", "type": "ArgumentError"})
        return int(exc.code or 2)
    except Exception as exc:
        emit({"ok": False, "error": str(exc), "type": exc.__class__.__name__})
        return 1


def dispatch(args: argparse.Namespace) -> int:
    if args.command == "init":
        path = Path(args.config) if args.config else None
        target = Path(path) if path else None
        if args.force:
            target = save_config(DEFAULT_CONFIG, target)
        else:
            target = ensure_config(target)
        emit({"ok": True, "config_path": str(target)})
        return 0

    cfg = load_config(args.config)
    db_path = database_path(cfg)

    if args.command == "accounts":
        rows = [
            {
                "id": item.get("id"),
                "label": item.get("label"),
                "protocol": item.get("protocol", "IMAP"),
                "host": item.get("host"),
                "port": item.get("port", 993),
                "username": item.get("username"),
                "has_password_env": bool(item.get("password_env")),
                "has_keyring": bool(item.get("keyring_service")),
            }
            for item in cfg.get("accounts", [])
        ]
        emit({"ok": True, "accounts": rows})
        return 0

    if args.command == "folders":
        account = account_by_id(cfg, args.account)
        with ImapConnector(account) as imap:
            emit({"ok": True, "account_id": args.account, "folders": imap.list_folders()})
        return 0

    with MailDatabase(db_path) as db:
        if not body_access_allowed(cfg):
            db.purge_message_bodies()
        if args.command == "sync":
            account = account_by_id(cfg, args.account)
            with ImapConnector(account) as imap:
                result = imap.sync_folder(
                    db,
                    args.folder,
                    limit=args.limit,
                    include_bodies=body_access_allowed(cfg),
                )
            emit({"ok": True, "sync": result, "database": str(db_path)})
            return 0

        if args.command == "search":
            results = db.search(
                args.query,
                account_id=args.account,
                folder=args.folder,
                limit=args.limit,
                include_bodies=body_access_allowed(cfg),
            )
            emit(
                {
                    "ok": True,
                    "query": args.query,
                    "results": apply_body_permission(results, cfg),
                }
            )
            return 0

        if args.command == "read":
            msg = db.get_message(args.account, args.folder, args.uid)
            if not msg:
                emit({"ok": False, "error": "message_not_found"})
                return 1
            db.log_action(
                "READ",
                account_id=args.account,
                folder=args.folder,
                uid=str(args.uid),
                contact=msg.get("from_addr"),
                subject=msg.get("subject"),
            )
            payload: dict[str, Any] = {
                "ok": True,
                "message": msg if body_access_allowed(cfg) else redact_message_body(msg),
            }
            # Verifizierungsmails sind oft reines text/html - der Link ging
            # sonst unter, weil er nur im Markup steckte. Extraktion respektiert
            # dieselbe Body-Permission wie das message-Feld selbst.
            if body_access_allowed(cfg) and cfg.get("output", {}).get("links_as_links", True):
                payload["links"] = [
                    link.as_dict() for link in extract_links(msg.get("body_html") or "")
                ]
            emit(payload)
            return 0

        if args.command == "links":
            msg = db.get_message(args.account, args.folder, args.uid)
            if not msg:
                emit({"ok": False, "error": "message_not_found"})
                return 1
            if not body_access_allowed(cfg):
                emit({"ok": True, "links": None, "body_access": "redacted_by_permission"})
                return 0
            links = [link.as_dict() for link in extract_links(msg.get("body_html") or "")]
            emit({"ok": True, "account_id": args.account, "folder": args.folder,
                  "uid": args.uid, "links": links})
            return 0

        if args.command == "open-link":
            if not cfg.get("permissions", {}).get("open_links", False):
                raise PermissionError("permissions.open_links is disabled")
            msg = db.get_message(args.account, args.folder, args.uid)
            if not msg:
                emit({"ok": False, "error": "message_not_found"})
                return 1
            if not body_access_allowed(cfg):
                emit({"ok": False, "error": "body_access_denied"})
                return 1
            links = extract_links(msg.get("body_html") or "")
            match = next((link for link in links if link.index == args.nr), None)
            if not match:
                emit({"ok": False, "error": "link_not_found", "available_links": len(links)})
                return 1
            if not args.yes:
                emit({
                    "ok": False,
                    "error": "confirmation_required",
                    "link": match.as_dict(),
                    "hint": "retry with --yes to actually open it",
                })
                return 3
            db.log_action(
                "OPEN_LINK",
                account_id=args.account,
                folder=args.folder,
                uid=str(args.uid),
                extra={"url": match.url},
            )
            open_link(match.url)
            emit({"ok": True, "opened": match.as_dict()})
            return 0

        if args.command == "contact":
            address = normalize_address(args.address)
            emit(
                {
                    "ok": True,
                    "address": address,
                    "messages": apply_body_permission(
                        db.list_contact(address, limit=args.limit), cfg
                    ),
                }
            )
            return 0

        if args.command == "profile":
            if not cfg.get("permissions", {}).get("write_profiles", False):
                raise PermissionError("permissions.write_profiles is disabled")
            address = normalize_address(args.address)
            blocked, reason = is_blacklisted(address, cfg)
            if blocked:
                emit(
                    {
                        "ok": True,
                        "address": address,
                        "profile_status": "blacklisted",
                        "reason": reason,
                    }
                )
                return 0
            messages = apply_body_permission(db.list_contact(address, limit=args.limit), cfg)
            subject_block = first_subject_blacklist(address, messages, cfg)
            if subject_block:
                emit(
                    {
                        "ok": True,
                        "address": address,
                        "profile_status": "blacklisted",
                        "reason": subject_block,
                    }
                )
                return 0
            profile_payload = build_profile(
                address,
                messages,
                cfg,
                own_addresses=own_addresses(cfg),
                category=args.category,
                category_source=args.category_source if args.category else None,
                category_evidence_level=args.evidence_level if args.category else None,
            )
            db.upsert_profile(profile_payload)
            emit({"ok": True, "profile": db.get_profile(address)})
            return 0

        if args.command == "profiles":
            if not cfg.get("permissions", {}).get("write_profiles", False):
                raise PermissionError("permissions.write_profiles is disabled")
            days = (
                args.older_than_days
                if args.older_than_days is not None
                else int(
                    cfg.get("profile_update", {}).get(
                        "cleanup_profiles_after_days_without_contact", 365
                    )
                )
            )
            deleted = db.cleanup_profiles(days)
            emit({"ok": True, "deleted": deleted, "older_than_days": days})
            return 0

        if args.command in {"context", "draft-context"}:
            payload = build_context(
                db,
                cfg,
                args.address,
                mode=args.mode,
                own_addresses=own_addresses(cfg),
                thread_message_id=args.thread_message_id,
                thread_subject=args.thread_subject,
                category=args.category,
                category_source=args.category_source,
                category_evidence_level=args.evidence_level,
            )
            db.log_action("CONTEXT", contact=payload["address"], extra={"mode": args.mode})
            emit({"ok": True, "context": payload})
            return 0

        if args.command == "thread":
            messages = db.get_thread(
                message_id=args.message_id,
                subject_hint=args.subject,
                limit=args.limit,
            )
            emit(
                {
                    "ok": True,
                    "messages": apply_body_permission(messages, cfg),
                }
            )
            return 0

    return 0


def first_subject_blacklist(
    address: str,
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> str | None:
    for message in messages:
        blocked, reason = is_blacklisted(
            address,
            cfg,
            subject=str(message.get("subject") or ""),
        )
        if blocked:
            return reason
    return None


if __name__ == "__main__":
    sys.exit(main())
