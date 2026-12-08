"""SQLite storage for cached mail and contact profiles."""

from __future__ import annotations

import json
import stat
import sqlite3
import time
from pathlib import Path
from typing import Any

from .mail_parser import extract_addresses, parse_rfc822

MAX_QUERY_LIMIT = 1000

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    folder TEXT NOT NULL,
    uid INTEGER NOT NULL,
    uidvalidity INTEGER NOT NULL DEFAULT 0,
    message_id TEXT,
    date INTEGER,
    from_addr TEXT,
    to_addrs TEXT,
    cc_addrs TEXT,
    bcc_addrs TEXT,
    reply_to TEXT,
    subject TEXT,
    body_text TEXT,
    body_html TEXT,
    in_reply_to TEXT,
    refs TEXT,
    flags TEXT,
    raw_rfc822 BLOB,
    size INTEGER,
    reader TEXT,
    fetched_at INTEGER DEFAULT (strftime('%s','now')),
    deleted_from_server INTEGER DEFAULT 0,
    UNIQUE(account_id, folder, uidvalidity, uid)
);

CREATE INDEX IF NOT EXISTS idx_messages_account_folder ON messages(account_id, folder);
CREATE INDEX IF NOT EXISTS idx_messages_date ON messages(date DESC);
CREATE INDEX IF NOT EXISTS idx_messages_message_id ON messages(message_id);
CREATE INDEX IF NOT EXISTS idx_messages_in_reply_to ON messages(in_reply_to);

CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    subject, body_text, from_addr, to_addrs,
    content=messages,
    content_rowid=id,
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, subject, body_text, from_addr, to_addrs)
    VALUES (new.id, new.subject, new.body_text, new.from_addr, new.to_addrs);
END;

CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, subject, body_text, from_addr, to_addrs)
    VALUES ('delete', old.id, old.subject, old.body_text, old.from_addr, old.to_addrs);
END;

CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, subject, body_text, from_addr, to_addrs)
    VALUES ('delete', old.id, old.subject, old.body_text, old.from_addr, old.to_addrs);
    INSERT INTO messages_fts(rowid, subject, body_text, from_addr, to_addrs)
    VALUES (new.id, new.subject, new.body_text, new.from_addr, new.to_addrs);
END;

CREATE TABLE IF NOT EXISTS folder_state (
    account_id TEXT NOT NULL,
    folder TEXT NOT NULL,
    uidvalidity INTEGER NOT NULL DEFAULT 0,
    last_uid INTEGER NOT NULL DEFAULT 0,
    last_sync INTEGER DEFAULT 0,
    PRIMARY KEY(account_id, folder)
);

CREATE TABLE IF NOT EXISTS contact_profiles (
    address TEXT PRIMARY KEY,
    display_name TEXT,
    category TEXT DEFAULT 'unknown',
    category_source TEXT DEFAULT 'inferred',
    category_evidence_level TEXT DEFAULT 'low',
    relationship_estimate TEXT DEFAULT 'unbekannt',
    style_summary TEXT DEFAULT '',
    evidence_json TEXT DEFAULT '{}',
    last_contact_at INTEGER,
    last_profile_update INTEGER,
    message_count INTEGER DEFAULT 0,
    created_at INTEGER DEFAULT (strftime('%s','now')),
    updated_at INTEGER DEFAULT (strftime('%s','now'))
);

CREATE INDEX IF NOT EXISTS idx_profiles_category ON contact_profiles(category);
CREATE INDEX IF NOT EXISTS idx_profiles_last_contact ON contact_profiles(last_contact_at DESC);

CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp INTEGER NOT NULL DEFAULT (strftime('%s','now')),
    action TEXT NOT NULL,
    account_id TEXT,
    folder TEXT,
    uid TEXT,
    contact TEXT,
    subject TEXT,
    extra TEXT
);
CREATE INDEX IF NOT EXISTS idx_actions_contact ON actions(contact);
CREATE INDEX IF NOT EXISTS idx_actions_timestamp ON actions(timestamp DESC);
"""


class MailDatabase:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        try:
            self.path.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "MailDatabase":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def set_folder_state(
        self, account_id: str, folder: str, uidvalidity: int, last_uid: int
    ) -> None:
        self.conn.execute(
            """INSERT INTO folder_state(account_id, folder, uidvalidity, last_uid, last_sync)
               VALUES (?, ?, ?, ?, strftime('%s','now'))
               ON CONFLICT(account_id, folder) DO UPDATE SET
                 uidvalidity = excluded.uidvalidity,
                 last_uid = excluded.last_uid,
                 last_sync = strftime('%s','now')""",
            (account_id, folder, uidvalidity, last_uid),
        )
        self.conn.commit()

    def get_folder_state(self, account_id: str, folder: str) -> tuple[int, int] | None:
        row = self.conn.execute(
            "SELECT uidvalidity, last_uid FROM folder_state WHERE account_id=? AND folder=?",
            (account_id, folder),
        ).fetchone()
        return (int(row["uidvalidity"]), int(row["last_uid"])) if row else None

    def upsert_message(
        self,
        *,
        account_id: str,
        folder: str,
        uid: int,
        uidvalidity: int,
        raw_rfc822: bytes,
        flags: str = "",
        include_bodies: bool = True,
        message_size: int | None = None,
    ) -> int:
        parsed = parse_rfc822(raw_rfc822)
        if message_size is not None:
            parsed["size"] = message_size
        if not include_bodies:
            parsed["body_text"] = ""
            parsed["body_html"] = ""
        cur = self.conn.execute(
            """INSERT INTO messages(
                account_id, folder, uid, uidvalidity, message_id, date,
                from_addr, to_addrs, cc_addrs, bcc_addrs, reply_to, subject,
                body_text, body_html, in_reply_to, refs, flags, raw_rfc822, size,
                deleted_from_server
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(account_id, folder, uidvalidity, uid) DO UPDATE SET
                message_id=excluded.message_id,
                date=excluded.date,
                from_addr=excluded.from_addr,
                to_addrs=excluded.to_addrs,
                cc_addrs=excluded.cc_addrs,
                bcc_addrs=excluded.bcc_addrs,
                reply_to=excluded.reply_to,
                subject=excluded.subject,
                body_text=excluded.body_text,
                body_html=excluded.body_html,
                in_reply_to=excluded.in_reply_to,
                refs=excluded.refs,
                flags=excluded.flags,
                raw_rfc822=excluded.raw_rfc822,
                size=excluded.size,
                fetched_at=strftime('%s','now'),
                deleted_from_server=0""",
            (
                account_id,
                folder,
                uid,
                uidvalidity,
                parsed["message_id"],
                parsed["date"],
                parsed["from_addr"],
                parsed["to_addrs"],
                parsed["cc_addrs"],
                parsed["bcc_addrs"],
                parsed["reply_to"],
                parsed["subject"],
                parsed["body_text"],
                parsed["body_html"],
                parsed["in_reply_to"],
                parsed["refs"],
                flags,
                raw_rfc822 if include_bodies else None,
                parsed["size"],
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid or 0)

    def search(
        self,
        query: str,
        *,
        account_id: str | None = None,
        folder: str | None = None,
        limit: int = 20,
        include_bodies: bool = True,
    ) -> list[dict[str, Any]]:
        query = query.strip()
        if not query:
            raise ValueError("Search query must not be empty")
        limit = bounded_limit(limit)
        if not include_bodies:
            return self._metadata_search(
                query,
                account_id=account_id,
                folder=folder,
                limit=limit,
            )
        where = ["messages_fts MATCH ?", "m.deleted_from_server = 0"]
        params: list[Any] = [query]
        if account_id:
            where.append("m.account_id = ?")
            params.append(account_id)
        if folder:
            where.append("m.folder = ?")
            params.append(folder)
        params.append(limit)
        try:
            rows = self.conn.execute(
                f"""SELECT m.id, m.account_id, m.folder, m.uid, m.message_id, m.date,
                           m.from_addr, m.to_addrs, m.subject, m.in_reply_to, m.refs,
                           snippet(messages_fts, 1, '[', ']', '...', 12) AS snippet,
                           bm25(messages_fts) AS rank
                    FROM messages m
                    JOIN messages_fts ON m.id = messages_fts.rowid
                    WHERE {" AND ".join(where)}
                    ORDER BY rank LIMIT ?""",
                params,
            ).fetchall()
        except sqlite3.OperationalError as exc:
            if "fts5" not in str(exc).lower() and "syntax error" not in str(exc).lower():
                raise
            rows = self._fallback_like_search(
                query, account_id=account_id, folder=folder, limit=limit
            )
        return [dict(row) for row in rows]

    def _fallback_like_search(
        self,
        query: str,
        *,
        account_id: str | None,
        folder: str | None,
        limit: int,
    ) -> list[sqlite3.Row]:
        where = [
            "(subject LIKE ? ESCAPE '\\' OR body_text LIKE ? ESCAPE '\\' OR from_addr LIKE ? ESCAPE '\\' OR to_addrs LIKE ? ESCAPE '\\')"
        ]
        like = f"%{escape_like(query)}%"
        params: list[Any] = [like, like, like, like]
        if account_id:
            where.append("account_id = ?")
            params.append(account_id)
        if folder:
            where.append("folder = ?")
            params.append(folder)
        params.append(limit)
        return self.conn.execute(
            f"""SELECT id, account_id, folder, uid, message_id, date, from_addr, to_addrs,
                       subject, in_reply_to, refs, substr(body_text, 1, 180) AS snippet,
                       0 AS rank
                FROM messages
                WHERE {" AND ".join(where)} AND deleted_from_server = 0
                ORDER BY date DESC LIMIT ?""",
            params,
        ).fetchall()

    def _metadata_search(
        self,
        query: str,
        *,
        account_id: str | None,
        folder: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        where = [
            "(subject LIKE ? ESCAPE '\\' OR from_addr LIKE ? ESCAPE '\\' "
            "OR to_addrs LIKE ? ESCAPE '\\' OR cc_addrs LIKE ? ESCAPE '\\')",
            "deleted_from_server = 0",
        ]
        like = f"%{escape_like(query)}%"
        params: list[Any] = [like, like, like, like]
        if account_id:
            where.append("account_id = ?")
            params.append(account_id)
        if folder:
            where.append("folder = ?")
            params.append(folder)
        params.append(limit)
        rows = self.conn.execute(
            f"""SELECT id, account_id, folder, uid, message_id, date, from_addr,
                       to_addrs, subject, in_reply_to, refs,
                       substr(subject, 1, 180) AS snippet, 0 AS rank
                FROM messages
                WHERE {" AND ".join(where)}
                ORDER BY date DESC LIMIT ?""",
            params,
        ).fetchall()
        return [dict(row) for row in rows]

    def get_message(self, account_id: str, folder: str, uid: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT id, account_id, folder, uid, message_id, date, from_addr, to_addrs,
                      cc_addrs, bcc_addrs, reply_to, subject, body_text, body_html,
                      in_reply_to, refs, flags, size, reader
               FROM messages
               WHERE account_id=? AND folder=? AND uid=? AND deleted_from_server=0""",
            (account_id, folder, uid),
        ).fetchone()
        return dict(row) if row else None

    def list_contact(self, address: str, *, limit: int = 10) -> list[dict[str, Any]]:
        addresses = extract_addresses(address)
        if len(addresses) != 1:
            raise ValueError("A single valid contact email address is required")
        normalized = addresses[0].lower()
        limit = bounded_limit(limit)
        pattern = f"%{escape_like(normalized)}%"
        rows = self.conn.execute(
            """SELECT id, account_id, folder, uid, message_id, date, from_addr, to_addrs,
                      cc_addrs, subject, body_text, in_reply_to, refs, reader, flags, size
               FROM messages
               WHERE deleted_from_server=0
                 AND (lower(from_addr) LIKE ? ESCAPE '\\'
                      OR lower(to_addrs) LIKE ? ESCAPE '\\'
                      OR lower(cc_addrs) LIKE ? ESCAPE '\\')
               ORDER BY date DESC NULLS LAST
               """,
            (pattern, pattern, pattern),
        ).fetchall()
        exact_rows = [
            dict(row)
            for row in rows
            if normalized
            in {
                *extract_addresses(row["from_addr"] or ""),
                *extract_addresses(row["to_addrs"] or ""),
                *extract_addresses(row["cc_addrs"] or ""),
            }
        ]
        return exact_rows[:limit]

    def get_thread(
        self,
        *,
        message_id: str | None = None,
        subject_hint: str | None = None,
        contact_address: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        limit = bounded_limit(limit)
        normalized_contact = None
        if contact_address is not None:
            contact_addresses = extract_addresses(contact_address)
            if len(contact_addresses) != 1:
                raise ValueError("A single valid contact email address is required")
            normalized_contact = contact_addresses[0].lower()
        if message_id:
            message_id = message_id.strip()
            if not message_id:
                raise ValueError("message_id must not be empty")
            rows = self.conn.execute(
                """SELECT id, account_id, folder, uid, message_id, date, from_addr, to_addrs, cc_addrs,
                          subject, body_text, in_reply_to, refs, reader
                   FROM messages
                   WHERE deleted_from_server=0
                   ORDER BY date ASC""",
            ).fetchall()
            if normalized_contact:
                rows = [row for row in rows if message_matches_contact(row, normalized_contact)]
            return thread_graph(rows, message_id)[-limit:]
        if subject_hint:
            clean = strip_reply_prefix(subject_hint)
            if not clean:
                raise ValueError("subject_hint must not be empty")
            pattern = f"%{escape_like(clean)}%"
            rows = self.conn.execute(
                """SELECT id, account_id, folder, uid, message_id, date, from_addr, to_addrs, cc_addrs,
                          subject, body_text, in_reply_to, refs, reader
                   FROM messages
                   WHERE deleted_from_server=0 AND subject LIKE ? ESCAPE '\\'
                   ORDER BY date ASC""",
                (pattern,),
            ).fetchall()
            normalized = clean.casefold()
            exact_rows = [
                dict(row)
                for row in rows
                if strip_reply_prefix(row["subject"] or "").casefold() == normalized
            ]
            if normalized_contact:
                exact_rows = [
                    row for row in exact_rows if message_matches_contact(row, normalized_contact)
                ]
            return exact_rows[-limit:]
        return []

    def upsert_profile(self, profile: dict[str, Any]) -> None:
        evidence_json = json.dumps(profile.get("evidence", {}), ensure_ascii=False)
        now = int(time.time())
        self.conn.execute(
            """INSERT INTO contact_profiles(
                address, display_name, category, category_source, category_evidence_level,
                relationship_estimate, style_summary, evidence_json,
                last_contact_at, last_profile_update, message_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%s','now'), strftime('%s','now'))
            ON CONFLICT(address) DO UPDATE SET
                display_name=excluded.display_name,
                category=excluded.category,
                category_source=excluded.category_source,
                category_evidence_level=excluded.category_evidence_level,
                relationship_estimate=excluded.relationship_estimate,
                style_summary=excluded.style_summary,
                evidence_json=excluded.evidence_json,
                last_contact_at=excluded.last_contact_at,
                last_profile_update=excluded.last_profile_update,
                message_count=excluded.message_count,
                updated_at=strftime('%s','now')""",
            (
                profile["address"],
                profile.get("display_name", ""),
                profile.get("category", "unknown"),
                profile.get("category_source", "inferred"),
                profile.get("category_evidence_level", "low"),
                profile.get("relationship_estimate", "unbekannt"),
                profile.get("style_summary", ""),
                evidence_json,
                profile.get("last_contact_at"),
                now,
                profile.get("message_count", 0),
            ),
        )
        self.conn.commit()

    def get_profile(self, address: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM contact_profiles WHERE address=?",
            (address.lower(),),
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        try:
            result["evidence"] = json.loads(result.pop("evidence_json") or "{}")
        except json.JSONDecodeError:
            result["evidence"] = {}
        return result

    def cleanup_profiles(self, older_than_days: int = 365) -> int:
        if not isinstance(older_than_days, int) or not 1 <= older_than_days <= 36500:
            raise ValueError("older_than_days must be between 1 and 36500")
        cutoff = int(time.time()) - older_than_days * 86400
        cur = self.conn.execute(
            "DELETE FROM contact_profiles WHERE last_contact_at IS NOT NULL AND last_contact_at < ?",
            (cutoff,),
        )
        self.conn.commit()
        return int(cur.rowcount)

    def purge_message_bodies(self) -> int:
        cur = self.conn.execute(
            """UPDATE messages
               SET body_text='', body_html='', raw_rfc822=NULL
               WHERE body_text != '' OR body_html != '' OR raw_rfc822 IS NOT NULL"""
        )
        self.conn.commit()
        return int(cur.rowcount)

    def reconcile_folder(
        self,
        account_id: str,
        folder: str,
        uidvalidity: int,
        present_uids: set[int],
        flags_by_uid: dict[int, str],
    ) -> None:
        with self.conn:
            self.conn.execute(
                """UPDATE messages SET deleted_from_server=1
                   WHERE account_id=? AND folder=? AND uidvalidity=?""",
                (account_id, folder, uidvalidity),
            )
            for batch in chunks(sorted(present_uids), 500):
                placeholders = ",".join("?" for _ in batch)
                self.conn.execute(
                    f"""UPDATE messages SET deleted_from_server=0
                        WHERE account_id=? AND folder=? AND uidvalidity=?
                          AND uid IN ({placeholders})""",
                    (account_id, folder, uidvalidity, *batch),
                )
            self.conn.executemany(
                """UPDATE messages SET flags=?
                   WHERE account_id=? AND folder=? AND uidvalidity=? AND uid=?""",
                [
                    (flags, account_id, folder, uidvalidity, uid)
                    for uid, flags in flags_by_uid.items()
                ],
            )

    def reset_folder(self, account_id: str, folder: str) -> None:
        with self.conn:
            self.conn.execute(
                "DELETE FROM messages WHERE account_id=? AND folder=?",
                (account_id, folder),
            )
            self.conn.execute(
                "DELETE FROM folder_state WHERE account_id=? AND folder=?",
                (account_id, folder),
            )

    def log_action(self, action: str, **fields: Any) -> None:
        self.conn.execute(
            """INSERT INTO actions(action, account_id, folder, uid, contact, subject, extra)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                action,
                fields.get("account_id"),
                fields.get("folder"),
                fields.get("uid"),
                fields.get("contact"),
                fields.get("subject"),
                json.dumps(fields.get("extra", {}), ensure_ascii=False),
            ),
        )
        self.conn.commit()


def strip_reply_prefix(subject: str) -> str:
    value = subject or ""
    prefixes = ("re:", "aw:", "fwd:", "wg:")
    changed = True
    while changed:
        changed = False
        stripped = value.strip()
        lower = stripped.lower()
        for prefix in prefixes:
            if lower.startswith(prefix):
                value = stripped[len(prefix) :].strip()
                changed = True
                break
    return value.strip()


def bounded_limit(value: int, *, maximum: int = MAX_QUERY_LIMIT) -> int:
    if not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"limit must be between 1 and {maximum}")
    return value


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def reference_tokens(value: str) -> set[str]:
    return {token.strip() for token in value.split() if token.strip()}


def message_matches_contact(row: dict[str, Any] | sqlite3.Row, address: str) -> bool:
    return address in {
        *extract_addresses(row["from_addr"] or ""),
        *extract_addresses(row["to_addrs"] or ""),
        *extract_addresses(row["cc_addrs"] or ""),
    }


def thread_graph(rows: list[sqlite3.Row], starting_message_id: str) -> list[dict[str, Any]]:
    identifiers = {starting_message_id}
    selected: dict[int, sqlite3.Row] = {}
    changed = True
    while changed:
        changed = False
        for row in rows:
            row_identifiers = {
                str(row["message_id"] or "").strip(),
                str(row["in_reply_to"] or "").strip(),
                *reference_tokens(row["refs"] or ""),
            }
            row_identifiers.discard("")
            if not identifiers.intersection(row_identifiers):
                continue
            row_id = int(row["id"])
            if row_id not in selected:
                selected[row_id] = row
                changed = True
            before = len(identifiers)
            identifiers.update(row_identifiers)
            changed = changed or len(identifiers) != before
    ordered = sorted(selected.values(), key=lambda row: int(row["date"] or 0))
    return [dict(row) for row in ordered]


def chunks(values: list[int], size: int) -> list[list[int]]:
    return [values[index : index + size] for index in range(0, len(values), size)]
