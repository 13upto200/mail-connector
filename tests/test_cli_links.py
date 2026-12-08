"""CLI-Vertrag fuer `links` / `open-link` und die Link-Anreicherung von `read`.

Verifizierungsmails sind oft reines text/html ohne text/plain - der Link
steckte sonst nur im rohen Markup. Nutzt echte MailDatabase-Fixtures wie
test_safety_contracts.py statt Fakes, um denselben Vertrag zu pruefen, den
`permissions.read_mail_bodies` fuer body_text/body_html bereits hat.
"""
from __future__ import annotations

import email.message
import json
from pathlib import Path

from mail_connector.cli import main
from mail_connector.config import DEFAULT_CONFIG
from mail_connector.database import MailDatabase

HTML_ONE_LINK = '<a href="https://example.test/verify?token=FAKE">Anmelden</a>'


def _raw_html(sender: str, recipient: str, subject: str, message_id: str, html: str) -> bytes:
    message = email.message.EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = message_id
    message["Date"] = "Sun, 30 Aug 2026 10:00:00 +0200"
    message.set_content(html, subtype="html")
    return message.as_bytes()


def _config(tmp_path: Path, *, open_links: bool = False, links_as_links: bool = True) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    cfg["database"]["path"] = str(tmp_path / "mail.db")
    cfg["accounts"] = [{"id": "private", "host": "imap.example.org", "username": "me@example.org"}]
    cfg["permissions"]["open_links"] = open_links
    cfg["output"]["links_as_links"] = links_as_links
    return cfg


def _seed(tmp_path: Path, html: str = HTML_ONE_LINK) -> None:
    with MailDatabase(tmp_path / "mail.db") as db:
        db.upsert_message(
            account_id="private",
            folder="INBOX",
            uid=1,
            uidvalidity=1,
            raw_rfc822=_raw_html(
                "Absender <a@example.invalid>", "me@example.org", "Betreff", "<m1>", html
            ),
        )


def _write_cfg(tmp_path: Path, cfg: dict) -> Path:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    return cfg_path


def test_links_lists_extracted_link(tmp_path: Path, capsys):
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path))
    rc = main(["--config", str(cfg_path), "links", "--account", "private", "--folder", "INBOX", "--uid", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["ok"] is True
    assert payload["links"] == [{
        "index": 1, "text": "Anmelden",
        "url": "https://example.test/verify?token=FAKE", "domain": "example.test",
    }]


def test_links_reports_none_found(tmp_path: Path, capsys):
    _seed(tmp_path, html="<p>kein Link hier</p>")
    cfg_path = _write_cfg(tmp_path, _config(tmp_path))
    rc = main(["--config", str(cfg_path), "links", "--account", "private", "--folder", "INBOX", "--uid", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["links"] == []


def test_links_redacted_when_body_access_disabled(tmp_path: Path, capsys):
    _seed(tmp_path)
    cfg = _config(tmp_path)
    cfg["permissions"]["read_mail_bodies"] = False
    cfg_path = _write_cfg(tmp_path, cfg)
    rc = main(["--config", str(cfg_path), "links", "--account", "private", "--folder", "INBOX", "--uid", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["links"] is None
    assert payload["body_access"] == "redacted_by_permission"


def test_open_link_without_permission_is_denied(tmp_path: Path, capsys):
    """Default (permissions.open_links=False) blockt das Oeffnen komplett,
    unabhaengig von --yes - fail-closed wie send_mail/delete_or_move_mail."""
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path, open_links=False))
    rc = main(["--config", str(cfg_path), "open-link", "--account", "private",
               "--folder", "INBOX", "--uid", "1", "--nr", "1", "--yes"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["type"] == "PermissionError"


def test_open_link_without_yes_only_shows_and_does_not_open(tmp_path: Path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr("mail_connector.cli.open_link", lambda u: calls.append(u))
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path, open_links=True))
    rc = main(["--config", str(cfg_path), "open-link", "--account", "private",
               "--folder", "INBOX", "--uid", "1", "--nr", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 3
    assert calls == [], "ohne --yes darf NIE ein Browser geoeffnet werden"
    assert payload["error"] == "confirmation_required"
    assert payload["link"]["url"] == "https://example.test/verify?token=FAKE"


def test_open_link_with_yes_opens_exactly_that_link(tmp_path: Path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr("mail_connector.cli.open_link", lambda u: calls.append(u))
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path, open_links=True))
    rc = main(["--config", str(cfg_path), "open-link", "--account", "private",
               "--folder", "INBOX", "--uid", "1", "--nr", "1", "--yes"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert calls == ["https://example.test/verify?token=FAKE"]
    assert payload["opened"]["url"] == "https://example.test/verify?token=FAKE"


def test_open_link_unknown_number_exits_without_opening(tmp_path: Path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr("mail_connector.cli.open_link", lambda u: calls.append(u))
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path, open_links=True))
    rc = main(["--config", str(cfg_path), "open-link", "--account", "private",
               "--folder", "INBOX", "--uid", "1", "--nr", "99", "--yes"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["error"] == "link_not_found"
    assert calls == []


def test_read_appends_link_list_by_default(tmp_path: Path, capsys):
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path))
    rc = main(["--config", str(cfg_path), "read", "--account", "private", "--folder", "INBOX", "--uid", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["links"][0]["text"] == "Anmelden"


def test_read_omits_link_list_when_mode_off(tmp_path: Path, capsys):
    _seed(tmp_path)
    cfg_path = _write_cfg(tmp_path, _config(tmp_path, links_as_links=False))
    rc = main(["--config", str(cfg_path), "read", "--account", "private", "--folder", "INBOX", "--uid", "1"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert "links" not in payload
