"""Link extraction from HTML mail bodies.

Verifizierungs-/Login-Mails sind oft reines text/html ohne text/plain,
der eigentliche Link steckt in einem <a href="...">-Button, teils ohne
sichtbaren Linktext (Bild-Button mit alt-Fallback). Extraktion ist read-only und laeuft unabhaengig davon, ob
body_text leer ist - `cli.py` haengt die Liste an `mail_connector.cli`s
"read"/"links"-Befehle an, respektiert dabei aber `permissions.read_mail_bodies`
(siehe privacy.py) genau wie jedes andere Body-Feld.

`open_link()` fragt selbst NICHT nach Bestaetigung - das ist Sache des
Aufrufers (CLI: `permissions.open_links` + `--yes`).
"""
from __future__ import annotations

import webbrowser
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlparse


@dataclass
class MailLink:
    index: int
    text: str
    url: str
    domain: str

    def as_dict(self) -> dict:
        return {"index": self.index, "text": self.text, "url": self.url, "domain": self.domain}


class _LinkExtractor(HTMLParser):
    """Sammelt <a href="http(s)://...">Text</a> in Dokumentreihenfolge."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[MailLink] = []
        self._in_a = False
        self._href = None
        self._text_parts: list[str] = []
        self._alt_fallback = None

    def handle_starttag(self, tag, attrs):
        attrs_d = dict(attrs)
        if tag == "a":
            href = (attrs_d.get("href") or "").strip()
            if href.lower().startswith(("http://", "https://")):
                self._in_a = True
                self._href = href
                self._text_parts = []
                self._alt_fallback = None
        elif tag == "img" and self._in_a and not self._alt_fallback:
            alt = (attrs_d.get("alt") or "").strip()
            if alt:
                self._alt_fallback = alt

    def handle_data(self, data):
        if self._in_a:
            self._text_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._in_a:
            text = " ".join("".join(self._text_parts).split())
            if not text:
                text = self._alt_fallback or "(Bild-Link ohne Text)"
            self.links.append(MailLink(
                index=len(self.links) + 1,
                text=text,
                url=self._href,
                domain=urlparse(self._href).netloc,
            ))
            self._in_a = False
            self._href = None


def extract_links(html: str) -> list[MailLink]:
    """Extrahiert alle http(s)-Links aus einem HTML-Mailbody, Lesereihenfolge.

    Nur Extraktion - loest nichts aus. Tracking-Wrapper-URLs werden
    unveraendert als volle URL zurueckgegeben, nicht aufgeloest/abgerufen.
    """
    if not html:
        return []
    parser = _LinkExtractor()
    try:
        parser.feed(html)
    except Exception:
        return []
    return parser.links


def open_link(url: str) -> bool:
    """Oeffnet EINEN Link im Standardbrowser.

    Fragt selbst NICHT nach Bestaetigung - das ist Sache des Aufrufers
    (CLI: `permissions.open_links` muss aktiv sein UND `--yes` gesetzt).
    """
    return webbrowser.open(url)
