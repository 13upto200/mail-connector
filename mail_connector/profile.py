"""Contact profile creation and updates."""

from __future__ import annotations

import re
import email.utils
from collections import Counter
from typing import Any

from .mail_parser import extract_addresses


def normalize_address(value: str) -> str:
    addresses = extract_addresses(value)
    if len(addresses) != 1:
        raise ValueError("A single valid email address is required")
    normalized = addresses[0].strip().lower()
    local, separator, domain = normalized.rpartition("@")
    if separator != "@" or not local or not domain or any(char.isspace() for char in normalized):
        raise ValueError("A single valid email address is required")
    return normalized


def is_blacklisted(address: str, cfg: dict[str, Any], *, subject: str = "") -> tuple[bool, str]:
    blacklist = cfg.get("blacklist", {})
    if not blacklist.get("enabled", True):
        return False, ""
    normalized = normalize_address(address)
    local, _, domain = normalized.partition("@")

    if normalized in {str(x).lower() for x in blacklist.get("emails", [])}:
        return True, "email"
    if domain and domain in {str(x).lower() for x in blacklist.get("domains", [])}:
        return True, "domain"
    for needle in blacklist.get("address_contains", []):
        if str(needle).lower() in normalized or str(needle).lower() in local:
            return True, f"address_contains:{needle}"
    lower_subject = (subject or "").lower()
    for needle in blacklist.get("subject_contains", []):
        if str(needle).lower() in lower_subject:
            return True, f"subject_contains:{needle}"
    return False, ""


def build_profile(
    address: str,
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
    *,
    own_addresses: set[str] | None = None,
    category: str | None = None,
    category_source: str | None = None,
    category_evidence_level: str | None = None,
) -> dict[str, Any]:
    normalized = normalize_address(address)
    allowed_categories = {str(item) for item in cfg.get("profile_update", {}).get("categories", [])}
    if category is not None and allowed_categories and category not in allowed_categories:
        raise ValueError(f"Unsupported profile category: {category}")
    if category_source is not None and category_source not in {
        "user",
        "inferred",
        "not_enough_evidence",
    }:
        raise ValueError(f"Unsupported category source: {category_source}")
    if category_evidence_level is not None and category_evidence_level not in {
        "low",
        "medium",
        "high",
    }:
        raise ValueError(f"Unsupported evidence level: {category_evidence_level}")
    own = {item.lower() for item in (own_addresses or set())}
    newest = max((row.get("date") or 0 for row in messages), default=None)
    outgoing = [row for row in messages if _is_outgoing(row, own)]
    incoming = [row for row in messages if not _is_outgoing(row, own)]

    inferred_category = category or "unknown"
    inferred_source = category_source or ("user" if category else "not_enough_evidence")
    evidence_level = category_evidence_level or ("high" if category else "low")
    style_summary = summarize_style(outgoing, cfg)

    evidence = {
        "message_count": len(messages),
        "outgoing_count": len(outgoing),
        "incoming_count": len(incoming),
        "recent_subjects": [row.get("subject", "") for row in messages[:10]],
        "source": "mail_cache",
        "style_features": style_features(outgoing),
    }

    return {
        "address": normalized,
        "display_name": display_name_from_messages(normalized, messages),
        "category": inferred_category,
        "category_source": inferred_source,
        "category_evidence_level": evidence_level,
        "relationship_estimate": estimate_relationship(inferred_category, evidence_level),
        "style_summary": style_summary,
        "evidence": evidence,
        "last_contact_at": newest,
        "message_count": len(messages),
    }


def summarize_style(messages: list[dict[str, Any]], cfg: dict[str, Any]) -> str:
    minimum = int(cfg.get("profile_update", {}).get("minimum_messages_for_style", 2))
    usable_messages = [message for message in messages if (message.get("body_text") or "").strip()]
    if len(usable_messages) < minimum:
        return "Nicht genug ausgehende Mails für eine belastbare Stilbeschreibung."
    features = style_features(usable_messages)
    if features["du_markers"] > features["sie_markers"]:
        form = "duzend"
    elif features["sie_markers"] > features["du_markers"]:
        form = "siezend"
    else:
        form = "Anrede nicht eindeutig"
    avg_words = features["avg_words"]
    if avg_words <= 60:
        length = "kurz"
    elif avg_words <= 140:
        length = "mittel"
    else:
        length = "ausführlich"
    return (
        f"Empirisch aus {len(usable_messages)} ausgehenden Mails: {length}, {form}, "
        f"{features['avg_sentences']:.1f} Sätze im Schnitt, "
        f"häufige Schlusszeilen: {', '.join(features['common_closings'][:3]) or 'keine klaren'}."
    )


def style_features(messages: list[dict[str, Any]]) -> dict[str, Any]:
    word_counts: list[int] = []
    sentence_counts: list[int] = []
    closings: Counter[str] = Counter()
    du_markers = 0
    sie_markers = 0

    for row in messages:
        body = (row.get("body_text") or "").strip()
        if not body:
            continue
        words = re.findall(r"\w+", body, flags=re.UNICODE)
        sentences = re.findall(r"[.!?]+", body)
        word_counts.append(len(words))
        sentence_counts.append(max(1, len(sentences)))
        lower = body.lower()
        du_markers += sum(lower.count(token) for token in (" du ", " dir ", " dich ", " dein"))
        sie_markers += sum(lower.count(token) for token in (" sie ", " ihnen ", " ihre ", " ihr "))
        for line in reversed([line.strip() for line in body.splitlines() if line.strip()]):
            if len(line) <= 80:
                closings[line] += 1
                break

    return {
        "avg_words": round(sum(word_counts) / len(word_counts), 1) if word_counts else 0,
        "avg_sentences": round(sum(sentence_counts) / len(sentence_counts), 1)
        if sentence_counts
        else 0,
        "du_markers": du_markers,
        "sie_markers": sie_markers,
        "common_closings": [item for item, _ in closings.most_common(5)],
    }


def display_name_from_messages(address: str, messages: list[dict[str, Any]]) -> str:
    for row in messages:
        for field in ("from_addr", "to_addrs"):
            value = row.get(field) or ""
            for name, parsed_address in email.utils.getaddresses([value]):
                if parsed_address.lower() == address and name.strip():
                    return name.strip()
    return ""


def estimate_relationship(category: str, evidence_level: str) -> str:
    if category in {"family", "inner-circle", "friends"}:
        return f"nah ({category}, Evidenzgrad {evidence_level})"
    if category in {"colleagues", "professional"}:
        return f"beruflich ({category}, Evidenzgrad {evidence_level})"
    if category == "service":
        return f"dienstleistungsbezogen (Evidenzgrad {evidence_level})"
    return f"unbekannt (Evidenzgrad {evidence_level})"


def _is_outgoing(row: dict[str, Any], own_addresses: set[str]) -> bool:
    from_addresses = set(extract_addresses(row.get("from_addr") or ""))
    return bool(from_addresses & own_addresses)
