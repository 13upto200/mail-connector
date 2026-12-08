"""Email parsing helpers."""

from __future__ import annotations

import email
import email.header
import email.utils
from datetime import datetime
from typing import Any


def decode_header_value(value: Any, default: str = "") -> str:
    if not value:
        return default
    try:
        parts = email.header.decode_header(value)
        text = ""
        for payload, encoding in parts:
            if isinstance(payload, bytes):
                for enc in (encoding, "utf-8", "latin-1", "cp1252"):
                    if not enc:
                        continue
                    try:
                        text += payload.decode(enc, errors="replace")
                        break
                    except LookupError:
                        continue
                else:
                    text += payload.decode("utf-8", errors="replace")
            else:
                text += str(payload)
        return text
    except Exception:
        return str(value)


def extract_addresses(value: str) -> list[str]:
    return [addr.lower() for _, addr in email.utils.getaddresses([value or ""]) if addr]


def first_email(value: str) -> str:
    addresses = extract_addresses(value)
    return addresses[0] if addresses else ""


def parse_date_to_ts(value: str | None) -> int | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()
        return int(parsed.timestamp())
    except Exception:
        return None


def timestamp_now() -> int:
    return int(datetime.now().timestamp())


def extract_bodies(msg: email.message.Message) -> tuple[str, str]:
    text_parts: list[str] = []
    html_parts: list[str] = []

    def decode_part(part: email.message.Message) -> str:
        payload = part.get_payload(decode=True)
        if payload is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        try:
            return payload.decode(charset, errors="replace")
        except LookupError:
            return payload.decode("utf-8", errors="replace")

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            disposition = (part.get_content_disposition() or "").lower()
            if disposition == "attachment":
                continue
            content_type = part.get_content_type()
            if content_type == "text/plain":
                body = decode_part(part)
                if body:
                    text_parts.append(body)
            elif content_type == "text/html":
                body = decode_part(part)
                if body:
                    html_parts.append(body)
    else:
        content_type = msg.get_content_type()
        body = decode_part(msg)
        if content_type == "text/html":
            html_parts.append(body)
        else:
            text_parts.append(body)

    return "\n".join(text_parts).strip(), "\n".join(html_parts).strip()


def parse_rfc822(raw_rfc822: bytes) -> dict[str, Any]:
    msg = email.message_from_bytes(raw_rfc822)
    body_text, body_html = extract_bodies(msg)
    return {
        "message_id": (msg.get("Message-ID") or "").strip(),
        "date": parse_date_to_ts(msg.get("Date")),
        "from_addr": decode_header_value(msg.get("From")),
        "to_addrs": decode_header_value(msg.get("To")),
        "cc_addrs": decode_header_value(msg.get("Cc")),
        "bcc_addrs": decode_header_value(msg.get("Bcc")),
        "reply_to": decode_header_value(msg.get("Reply-To")),
        "subject": decode_header_value(msg.get("Subject"), default=""),
        "body_text": body_text,
        "body_html": body_html,
        "in_reply_to": (msg.get("In-Reply-To") or "").strip(),
        "refs": (msg.get("References") or "").strip(),
        "size": len(raw_rfc822),
    }
