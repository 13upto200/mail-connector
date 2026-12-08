"""Minimal IMAP client used by the CLI."""

from __future__ import annotations

import base64
import imaplib
import re
from typing import Any

from .database import MailDatabase
from .secrets import resolve_password


class ImapConnector:
    def __init__(self, account: dict[str, Any]):
        self.account = account
        self.conn: imaplib.IMAP4_SSL | None = None

    @property
    def account_id(self) -> str:
        return str(self.account["id"])

    def connect(self) -> None:
        password = resolve_password(self.account)
        if not password:
            raise RuntimeError(
                f"No password available for account {self.account_id}. "
                "Set password_env or keyring credentials."
            )
        host = str(self.account["host"])
        port = int(self.account.get("port", 993))
        timeout = float(self.account.get("timeout_seconds", 30))
        username = str(self.account["username"])
        self.conn = imaplib.IMAP4_SSL(host, port, timeout=timeout)
        self.conn.login(username, password)

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.logout()
            except Exception:
                pass
            self.conn = None

    def __enter__(self) -> "ImapConnector":
        self.connect()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def list_folders(self) -> list[str]:
        if self.conn is None:
            raise RuntimeError("IMAP connection is not open")
        status, data = self.conn.list()
        if status != "OK":
            raise RuntimeError("Could not list IMAP folders")
        if not data:
            return []
        folders: list[str] = []
        for item in data:
            if not item:
                continue
            text = item.decode("utf-8", errors="replace") if isinstance(item, bytes) else str(item)
            stripped = text.strip()
            if stripped.endswith('"'):
                pos = stripped.rfind('"', 0, len(stripped) - 1)
                name = stripped[pos + 1 : -1]
            else:
                name = stripped.rsplit(" ", 1)[-1].strip('"')
            if name:
                folders.append(decode_modified_utf7(name))
        return folders

    def sync_folder(
        self,
        db: MailDatabase,
        folder: str,
        *,
        limit: int | None = None,
        include_bodies: bool = True,
    ) -> dict[str, Any]:
        if self.conn is None:
            raise RuntimeError("IMAP connection is not open")
        wire_folder = encode_modified_utf7(folder)
        status, _ = self.conn.select(wire_folder, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Could not select folder {folder!r}")

        uidvalidity = self._uidvalidity(folder)
        prev = db.get_folder_state(self.account_id, folder)
        uidvalidity_changed = bool(prev and prev[0] != uidvalidity)
        since_uid = prev[1] if prev and prev[0] == uidvalidity else 0
        status, data = self.conn.uid("search", None, "ALL")
        if status != "OK" or not data or not data[0]:
            if status != "OK":
                raise RuntimeError(f"Could not search folder {folder!r}")
            if uidvalidity_changed:
                db.reset_folder(self.account_id, folder)
            db.reconcile_folder(self.account_id, folder, uidvalidity, set(), {})
            db.set_folder_state(self.account_id, folder, uidvalidity, 0)
            return {
                "account_id": self.account_id,
                "folder": folder,
                "new_messages": 0,
                "last_uid": 0,
            }

        present_uid_bytes = [uid for uid in data[0].split() if uid.isdigit()]
        present_uids = {int(uid) for uid in present_uid_bytes}
        raw_uids = [uid for uid in present_uid_bytes if int(uid) > since_uid]
        if limit is not None:
            raw_uids = raw_uids[: int(limit)]

        count = 0
        max_uid = since_uid
        reset_pending = uidvalidity_changed
        for uid_bytes in raw_uids:
            uid = int(uid_bytes)
            fetch_fields = (
                "(BODY.PEEK[] FLAGS RFC822.SIZE)"
                if include_bodies
                else "(BODY.PEEK[HEADER] FLAGS RFC822.SIZE)"
            )
            status, msg_data = self.conn.uid("fetch", uid_bytes, fetch_fields)
            if status != "OK" or not msg_data:
                break
            raw_rfc822 = None
            flags = ""
            message_size = None
            for part in msg_data:
                if isinstance(part, tuple) and len(part) >= 2:
                    header = part[0].decode("utf-8", errors="replace")
                    match = re.search(r"FLAGS \(([^)]*)\)", header)
                    if match:
                        flags = match.group(1)
                    size_match = re.search(r"RFC822\.SIZE (\d+)", header)
                    if size_match:
                        message_size = int(size_match.group(1))
                    raw_rfc822 = part[1]
            if raw_rfc822:
                if reset_pending:
                    db.reset_folder(self.account_id, folder)
                    reset_pending = False
                db.upsert_message(
                    account_id=self.account_id,
                    folder=folder,
                    uid=uid,
                    uidvalidity=uidvalidity,
                    raw_rfc822=raw_rfc822,
                    flags=flags,
                    include_bodies=include_bodies,
                    message_size=message_size,
                )
                count += 1
                max_uid = max(max_uid, uid)
            else:
                break
        if not reset_pending:
            db.reconcile_folder(
                self.account_id,
                folder,
                uidvalidity,
                present_uids,
                self._fetch_flags(present_uid_bytes),
            )
            db.set_folder_state(self.account_id, folder, uidvalidity, max_uid)
        return {
            "account_id": self.account_id,
            "folder": folder,
            "new_messages": count,
            "last_uid": max_uid,
        }

    def _uidvalidity(self, folder: str) -> int:
        if self.conn is None:
            return 0
        status, data = self.conn.response("UIDVALIDITY")
        if status == "OK" and data and data[0]:
            try:
                return int(data[0].decode() if isinstance(data[0], bytes) else data[0])
            except Exception:
                pass
        status, data = self.conn.status(encode_modified_utf7(folder), "(UIDVALIDITY)")
        if status == "OK" and data and data[0]:
            text = (
                data[0].decode("utf-8", errors="replace")
                if isinstance(data[0], bytes)
                else str(data[0])
            )
            match = re.search(r"UIDVALIDITY (\d+)", text)
            if match:
                return int(match.group(1))
        raise RuntimeError(f"Could not determine UIDVALIDITY for folder {folder!r}")

    def _fetch_flags(self, uid_values: list[bytes]) -> dict[int, str]:
        if self.conn is None:
            return {}
        result: dict[int, str] = {}
        for index in range(0, len(uid_values), 500):
            message_set = b",".join(uid_values[index : index + 500])
            status, data = self.conn.uid("fetch", message_set, "(UID FLAGS)")
            if status != "OK" or not data:
                continue
            for part in data:
                header_value = part[0] if isinstance(part, tuple) else part
                if not isinstance(header_value, (bytes, str)):
                    continue
                header = (
                    header_value.decode("utf-8", errors="replace")
                    if isinstance(header_value, bytes)
                    else header_value
                )
                uid_match = re.search(r"\bUID (\d+)\b", header)
                flags_match = re.search(r"FLAGS \(([^)]*)\)", header)
                if uid_match:
                    result[int(uid_match.group(1))] = flags_match.group(1) if flags_match else ""
        return result


def decode_modified_utf7(value: str) -> str:
    """Decode the modified UTF-7 mailbox encoding defined by RFC 3501."""
    output: list[str] = []
    index = 0
    while index < len(value):
        if value[index] != "&":
            output.append(value[index])
            index += 1
            continue
        end = value.find("-", index)
        if end == -1:
            output.append(value[index:])
            break
        encoded = value[index + 1 : end]
        if not encoded:
            output.append("&")
        else:
            standard = encoded.replace(",", "/")
            standard += "=" * (-len(standard) % 4)
            try:
                output.append(base64.b64decode(standard).decode("utf-16-be"))
            except (ValueError, UnicodeDecodeError):
                output.append(value[index : end + 1])
        index = end + 1
    return "".join(output)


def encode_modified_utf7(value: str) -> str:
    """Encode a Unicode mailbox name using RFC 3501 modified UTF-7."""
    output: list[str] = []
    pending: list[str] = []

    def flush_pending() -> None:
        if not pending:
            return
        raw = "".join(pending).encode("utf-16-be")
        encoded = base64.b64encode(raw).decode("ascii").rstrip("=").replace("/", ",")
        output.append(f"&{encoded}-")
        pending.clear()

    for char in value:
        codepoint = ord(char)
        if 0x20 <= codepoint <= 0x7E:
            flush_pending()
            output.append("&-" if char == "&" else char)
        else:
            pending.append(char)
    flush_pending()
    return "".join(output)
