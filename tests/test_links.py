"""Unit tests for mail_connector.links.

Verifizierungsmails (Anthropic, Nebius u.a.) sind oft reines text/html ohne
text/plain; der Link steckt in einem <a href>-Button, teils ohne sichtbaren
Linktext (Bild-Button). `extract_links()` ist die gemeinsame Extraktion fuer
den `read`/`links`/`open-link`-CLI-Pfad.
"""
from __future__ import annotations

from mail_connector.links import extract_links, open_link


def test_extracts_button_with_visible_text_in_order():
    html = (
        '<a href="https://example-provider.test/magic?token=FAKE-TOKEN-123">Bei Example anmelden</a>'
        '<a href="https://support.example-provider.test/help">Support kontaktieren</a>'
    )
    links = extract_links(html)
    assert len(links) == 2
    assert links[0].index == 1
    assert links[0].text == "Bei Example anmelden"
    assert links[0].url == "https://example-provider.test/magic?token=FAKE-TOKEN-123"
    assert links[0].domain == "example-provider.test"
    assert links[1].text == "Support kontaktieren"
    assert links[1].domain == "support.example-provider.test"


def test_image_only_button_falls_back_to_placeholder_when_no_alt():
    html = '<a href="https://verify.example-mail.test/confirm?token=FAKE-456"><img src="cid:1" alt=""></a>'
    links = extract_links(html)
    assert len(links) == 1
    assert links[0].text == "(Bild-Link ohne Text)"


def test_image_button_uses_alt_text_when_present():
    html = '<a href="https://example.test/verify?t=1"><img src="cid:1" alt="E-Mail bestaetigen"></a>'
    links = extract_links(html)
    assert len(links) == 1
    assert links[0].text == "E-Mail bestaetigen"


def test_no_html_body_returns_no_links():
    assert extract_links("") == []


def test_non_http_links_are_ignored():
    html = (
        '<a href="mailto:someone@example.test">Mail</a>'
        '<a href="#anchor">Sprungmarke</a>'
        '<a href="https://example.test/real">Echt</a>'
    )
    links = extract_links(html)
    assert len(links) == 1
    assert links[0].url == "https://example.test/real"


def test_tracking_wrapper_url_shown_verbatim_not_resolved():
    wrapper_url = "https://email.example-mail.test/e3t/Ctc/XY123/d38dPw04/VX4fdW6Jj7t"
    html = f'<a href="{wrapper_url}">Mehr erfahren</a>'
    links = extract_links(html)
    assert links[0].url == wrapper_url


def test_as_dict_matches_json_shape():
    html = '<a href="https://example.test/x">Text</a>'
    link = extract_links(html)[0]
    assert link.as_dict() == {
        "index": 1,
        "text": "Text",
        "url": "https://example.test/x",
        "domain": "example.test",
    }


def test_open_link_calls_webbrowser_open(monkeypatch):
    calls = []
    monkeypatch.setattr("mail_connector.links.webbrowser.open", lambda u: calls.append(u) or True)
    assert open_link("https://example.test/x") is True
    assert calls == ["https://example.test/x"]
