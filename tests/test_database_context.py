from __future__ import annotations

import email.message
from pathlib import Path

from mail_connector.context import build_context
from mail_connector.database import MailDatabase
from mail_connector.profile import is_blacklisted


def _raw_message(
    sender: str,
    to: str,
    subject: str,
    body: str,
    message_id: str,
    in_reply_to: str = "",
) -> bytes:
    msg = email.message.EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg["Date"] = "Fri, 19 Jun 2026 10:00:00 +0200"
    msg.set_content(body)
    return msg.as_bytes()


def test_database_search_contact_and_thread(tmp_path: Path):
    db = MailDatabase(tmp_path / "mail.db")
    db.upsert_message(
        account_id="private",
        folder="INBOX",
        uid=1,
        uidvalidity=1,
        raw_rfc822=_raw_message(
            "Simon <simon@example.de>",
            "me@example.de",
            "Termin",
            "Klappt morgen?",
            "<m1@example>",
        ),
    )
    db.upsert_message(
        account_id="private",
        folder="Sent",
        uid=2,
        uidvalidity=1,
        raw_rfc822=_raw_message(
            "Me <me@example.de>",
            "simon@example.de",
            "Re: Termin",
            "Ja, passt. Viele Grüße\nLukas",
            "<m2@example>",
            "<m1@example>",
        ),
    )

    assert db.search("Termin", limit=5)
    assert len(db.list_contact("simon@example.de", limit=10)) == 2
    assert len(db.get_thread(message_id="<m1@example>")) == 2
    db.close()


def test_context_updates_profile_with_recent_messages(tmp_path: Path):
    cfg = {
        "accounts": [{"id": "private", "username": "me@example.de"}],
        "context_fetch": {
            "on_send": {"enabled": True, "limit": 10, "update_profile": True},
            "on_reply": {
                "enabled": True,
                "limit": 10,
                "include_thread": True,
                "update_profile": True,
            },
        },
        "profile_update": {"minimum_messages_for_style": 1},
        "permissions": {"write_profiles": True},
        "blacklist": {
            "enabled": True,
            "address_contains": ["newsletter"],
            "emails": [],
            "domains": [],
            "subject_contains": [],
        },
    }
    db = MailDatabase(tmp_path / "mail.db")
    db.upsert_message(
        account_id="private",
        folder="Sent",
        uid=1,
        uidvalidity=1,
        raw_rfc822=_raw_message(
            "Me <me@example.de>",
            "simon@example.de",
            "Re: Termin",
            "Kurz und freundlich.\nViele Grüße\nLukas",
            "<m1@example>",
        ),
    )

    payload = build_context(
        db,
        cfg,
        "simon@example.de",
        mode="reply",
        own_addresses={"me@example.de"},
        thread_subject="Termin",
        category="family",
        category_source="user",
        category_evidence_level="high",
    )

    assert payload["profile_status"] == "ready"
    assert payload["profile"]["category"] == "family"
    assert payload["recent_messages"]
    assert payload["thread_messages"]
    assert "Empirisch" in payload["profile"]["style_summary"]
    db.close()


def test_disabled_context_does_not_overwrite_existing_profile(tmp_path: Path):
    cfg = {
        "accounts": [{"id": "private", "username": "me@example.de"}],
        "context_fetch": {
            "on_send": {"enabled": False, "limit": 10, "update_profile": True},
        },
        "profile_update": {"minimum_messages_for_style": 1},
        "permissions": {"write_profiles": True},
        "blacklist": {
            "enabled": True,
            "address_contains": [],
            "emails": [],
            "domains": [],
            "subject_contains": [],
        },
    }
    db = MailDatabase(tmp_path / "mail.db")
    db.upsert_profile(
        {
            "address": "simon@example.de",
            "category": "family",
            "category_source": "user",
            "category_evidence_level": "high",
            "style_summary": "Bestehende Evidenz bleibt erhalten.",
            "evidence": {"message_count": 3},
            "last_contact_at": 1780000000,
            "message_count": 3,
        }
    )

    payload = build_context(
        db, cfg, "simon@example.de", mode="new", own_addresses={"me@example.de"}
    )

    profile = db.get_profile("simon@example.de")
    assert payload["context_enabled"] is False
    assert payload["recent_messages"] == []
    assert profile["message_count"] == 3
    assert profile["style_summary"] == "Bestehende Evidenz bleibt erhalten."
    db.close()


def test_blacklist_blocks_newsletters():
    cfg = {
        "blacklist": {
            "enabled": True,
            "emails": [],
            "domains": [],
            "address_contains": ["newsletter", "noreply"],
            "subject_contains": ["unsubscribe"],
        }
    }
    assert is_blacklisted("newsletter@example.org", cfg)[0]
    assert is_blacklisted("person@example.org", cfg, subject="please unsubscribe")[0]
    assert not is_blacklisted("person@example.org", cfg)[0]
