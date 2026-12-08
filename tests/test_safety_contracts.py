from __future__ import annotations

import email.message
import json
from pathlib import Path

import pytest

from mail_connector.cli import main, parser
from mail_connector.config import DEFAULT_CONFIG
from mail_connector.context import build_context
from mail_connector.database import MailDatabase
from mail_connector.profile import build_profile, normalize_address, summarize_style


def _raw(sender: str, recipient: str, subject: str, message_id: str, body: str = "secret") -> bytes:
    message = email.message.EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = message_id
    message["Date"] = "Thu, 16 Jul 2026 10:00:00 +0200"
    message.set_content(body)
    return message.as_bytes()


def _config(tmp_path: Path, *, read_bodies: bool = True, write_profiles: bool = True) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    cfg["database"]["path"] = str(tmp_path / "mail.db")
    cfg["accounts"] = [{"id": "private", "host": "imap.example.org", "username": "me@example.org"}]
    cfg["permissions"]["read_mail_bodies"] = read_bodies
    cfg["permissions"]["write_profiles"] = write_profiles
    return cfg


def test_default_config_does_not_claim_a_completed_age_check():
    assert DEFAULT_CONFIG["profile_update"]["last_age_check"] is None


def test_cleanup_rejects_non_positive_days(tmp_path: Path):
    with MailDatabase(tmp_path / "mail.db") as db:
        with pytest.raises(ValueError):
            db.cleanup_profiles(0)
        with pytest.raises(ValueError):
            db.cleanup_profiles(-1)

    with pytest.raises(SystemExit):
        parser().parse_args(["profiles", "cleanup", "--older-than-days", "-1"])


def test_profile_mutations_respect_write_permission(tmp_path: Path, capsys):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(_config(tmp_path, write_profiles=False)), encoding="utf-8")

    assert main(["--config", str(cfg_path), "profile", "ensure", "person@example.org"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["type"] == "PermissionError"


def test_read_permission_redacts_cached_bodies(tmp_path: Path, capsys):
    cfg = _config(tmp_path, read_bodies=False)
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("Person <person@example.org>", "me@example.org", "Hello", "<m1>"),
        )

    assert (
        main(
            [
                "--config",
                str(cfg_path),
                "read",
                "--account",
                "private",
                "--folder",
                "INBOX",
                "--uid",
                "1",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["message"]["body_text"] is None
    assert payload["message"]["body_access"] == "redacted_by_permission"

    with MailDatabase(tmp_path / "mail.db") as db:
        payload = build_context(
            db,
            cfg,
            "person@example.org",
            mode="new",
            own_addresses={"me@example.org"},
        )
        assert "Empirisch" not in payload["profile"]["style_summary"]


def test_permission_downgrade_removes_search_oracle_and_cached_bodies(tmp_path: Path, capsys):
    cfg = _config(tmp_path, read_bodies=False)
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw(
                "person@example.org",
                "me@example.org",
                "Ordinary subject",
                "<m1>",
                body="ultra-private-keyword",
            ),
        )

    assert main(["--config", str(cfg_path), "search", "ultra-private-keyword"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"] == []
    with MailDatabase(tmp_path / "mail.db") as db:
        row = db.conn.execute(
            "SELECT body_text, body_html, raw_rfc822 FROM messages WHERE uid=1"
        ).fetchone()
        assert row["body_text"] == ""
        assert row["body_html"] == ""
        assert row["raw_rfc822"] is None


def test_contact_and_subject_matching_are_exact(tmp_path: Path):
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="a",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Termin", "<m1>"),
        )
        db.upsert_message(
            account_id="a",
            folder="INBOX",
            uid=2,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org.evil", "me@example.org", "Terminplanung", "<m2>"),
        )

        assert [row["uid"] for row in db.list_contact("person@example.org")] == [1]
        assert [row["uid"] for row in db.get_thread(subject_hint="Termin")] == [1]


def test_context_thread_is_scoped_to_requested_contact(tmp_path: Path):
    cfg = _config(tmp_path)
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="a",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Termin", "<m1>"),
        )
        db.upsert_message(
            account_id="a",
            folder="INBOX",
            uid=2,
            uidvalidity=1,
            raw_rfc822=_raw("attacker@example.org", "me@example.org", "Termin", "<m2>"),
        )

        payload = build_context(
            db,
            cfg,
            "person@example.org",
            mode="reply",
            own_addresses={"me@example.org"},
            thread_subject="Termin",
        )

        assert [row["uid"] for row in payload["thread_messages"]] == [1]


def test_message_id_thread_walks_to_parent_and_keeps_chronology(tmp_path: Path):
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="a",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Termin", "<m1>"),
        )
        reply = email.message.EmailMessage()
        reply["From"] = "me@example.org"
        reply["To"] = "person@example.org"
        reply["Subject"] = "Re: Termin"
        reply["Message-ID"] = "<m2>"
        reply["In-Reply-To"] = "<m1>"
        reply["References"] = "<m1>"
        reply["Date"] = "Thu, 16 Jul 2026 11:00:00 +0200"
        reply.set_content("reply")
        db.upsert_message(
            account_id="a",
            folder="Sent",
            uid=2,
            uidvalidity=1,
            raw_rfc822=reply.as_bytes(),
        )

        assert [
            row["message_id"]
            for row in db.get_thread(message_id="<m2>", contact_address="person@example.org")
        ] == ["<m1>", "<m2>"]


def test_context_bounds_and_untrusted_content_metadata(tmp_path: Path):
    cfg = _config(tmp_path)
    with MailDatabase(tmp_path / "mail.db") as db:
        payload = build_context(db, cfg, "person@example.org", mode="new")
        assert payload["security"]["content_trust"] == "untrusted_external"

        cfg["context_fetch"]["on_send"]["limit"] = -1
        with pytest.raises(ValueError):
            build_context(db, cfg, "person@example.org", mode="new")

        with pytest.raises(ValueError):
            build_context(db, _config(tmp_path), "person@example.org", mode="invalid")


def test_profile_claims_stay_neutral_and_names_match_exact_recipient():
    message = {
        "from_addr": "me@example.org",
        "to_addrs": "Wrong <wrong@example.org>, Right <right@example.org>",
        "body_text": "Guten Tag. Abschied.",
        "date": 1,
        "subject": "Hello",
    }
    cfg = {"profile_update": {"minimum_messages_for_style": 1, "categories": ["unknown"]}}
    profile = build_profile(
        "right@example.org",
        [message],
        cfg,
        own_addresses={"me@example.org"},
    )
    assert profile["display_name"] == "Right"
    assert "Anrede nicht eindeutig" in summarize_style([message], cfg)


def test_existing_style_survives_redacted_context(tmp_path: Path):
    cfg = _config(tmp_path, read_bodies=False)
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="Sent",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("me@example.org", "person@example.org", "Hello", "<m1>"),
        )
        db.upsert_profile(
            {
                "address": "person@example.org",
                "style_summary": "Verified historical style",
                "evidence": {"style_features": {"avg_words": 42}},
                "message_count": 20,
                "last_contact_at": 100,
            }
        )

        payload = build_context(db, cfg, "person@example.org", own_addresses={"me@example.org"})
        assert payload["profile"]["style_summary"] == "Verified historical style"
        assert payload["profile"]["message_count"] == 20


def test_subject_blacklist_is_enforced_in_context(tmp_path: Path):
    cfg = _config(tmp_path)
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Newsletter July", "<m1>"),
        )
        payload = build_context(db, cfg, "person@example.org")
        assert payload["profile_status"] == "blacklisted"
        assert payload["blacklist_reason"].startswith("subject_contains:")


def test_address_and_config_validation_fail_closed(tmp_path: Path):
    with pytest.raises(ValueError):
        normalize_address("not-an-address")

    cfg_path = tmp_path / "invalid.json"
    invalid = _config(tmp_path)
    invalid["accounts"].append(dict(invalid["accounts"][0]))
    cfg_path.write_text(json.dumps(invalid), encoding="utf-8")
    assert main(["--config", str(cfg_path), "accounts", "list"]) == 1


def test_metadata_only_storage_drops_bodies_and_raw_source(tmp_path: Path):
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Hello", "<m1>"),
            include_bodies=False,
        )
        row = db.conn.execute(
            "SELECT body_text, body_html, raw_rfc822 FROM messages WHERE uid=1"
        ).fetchone()
        assert row["body_text"] == ""
        assert row["body_html"] == ""
        assert row["raw_rfc822"] is None


def test_force_init_replaces_existing_config(tmp_path: Path, capsys):
    cfg_path = tmp_path / "config.json"
    cfg = _config(tmp_path)
    cfg["app"]["name"] = "custom"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    assert main(["--config", str(cfg_path), "init", "--force"]) == 0
    capsys.readouterr()
    written = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert written["app"]["name"] == DEFAULT_CONFIG["app"]["name"]


def test_cli_accepts_realistic_large_uid(tmp_path: Path, capsys):
    cfg = _config(tmp_path)
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=5000,
            uidvalidity=1,
            raw_rfc822=_raw("person@example.org", "me@example.org", "Hello", "<m1>"),
        )

    assert (
        main(
            [
                "--config",
                str(cfg_path),
                "read",
                "--account",
                "private",
                "--folder",
                "INBOX",
                "--uid",
                "5000",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["message"]["uid"] == 5000


def test_cli_argument_errors_emit_json(capsys):
    assert main(["search", "query", "--limit", "0"]) == 2
    assert json.loads(capsys.readouterr().out)["type"] == "ArgumentError"


def test_reconcile_marks_expunged_messages_and_refreshes_flags(tmp_path: Path):
    with MailDatabase(tmp_path / "mail.db") as db:
        for uid in (1, 2):
            db.upsert_message(
                account_id="a",
                folder="INBOX",
                uid=uid,
                uidvalidity=1,
                raw_rfc822=_raw(
                    "person@example.org",
                    "me@example.org",
                    f"Message {uid}",
                    f"<m{uid}>",
                ),
            )
        db.reconcile_folder("a", "INBOX", 1, {2}, {2: "\\Seen"})
        assert db.get_message("a", "INBOX", 1) is None
        assert db.get_message("a", "INBOX", 2)["flags"] == "\\Seen"
