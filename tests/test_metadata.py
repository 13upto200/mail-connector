from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_readme_files_exist_and_have_language_switchers():
    en_readme = PROJECT_ROOT / "README.md"
    de_readme = PROJECT_ROOT / "README_de.md"
    llms_txt = PROJECT_ROOT / "llms.txt"

    assert en_readme.is_file()
    assert de_readme.is_file()
    assert llms_txt.is_file()

    en_content = en_readme.read_text(encoding="utf-8")
    de_content = de_readme.read_text(encoding="utf-8")

    assert "README_de.md" in en_content
    assert "README.md" in de_content
    assert "llms.txt" in en_content
    assert "llms.txt" in de_content


def test_readme_badges_present_and_consistent():
    en_content = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    de_content = (PROJECT_ROOT / "README_de.md").read_text(encoding="utf-8")

    badges = [
        "https://img.shields.io/badge/python-3.10%2B-blue.svg",
        "https://img.shields.io/badge/tests-73%20passed-brightgreen.svg",
        "https://img.shields.io/badge/CLI-JSON-orange.svg",
        "https://img.shields.io/badge/org-13upto200-blue.svg",
    ]

    for badge in badges:
        assert badge in en_content, f"Missing badge in README.md: {badge}"
        if "tests-73" in badge or "python-3.10" in badge:
            assert badge in de_content, f"Missing badge in README_de.md: {badge}"


def test_readme_mermaid_diagrams_present_and_valid():
    en_content = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    de_content = (PROJECT_ROOT / "README_de.md").read_text(encoding="utf-8")

    for content in (en_content, de_content):
        assert "```mermaid" in content
        assert "flowchart TD" in content
        assert "sequenceDiagram" in content

        # Check that edge labels are properly quoted (HOOK-BANNER-ASSET-01)
        unquoted_edge = re.search(r"--+>\|[^\"\r\n]+\|", content)
        assert unquoted_edge is None, f"Found unquoted edge label: {unquoted_edge.group(0) if unquoted_edge else ''}"


def test_llms_txt_structure():
    content = (PROJECT_ROOT / "llms.txt").read_text(encoding="utf-8")

    assert "# mail-connector" in content
    assert "cli-llm-imap-connector" in content
    assert "mailc" in content
    assert "INV-MAIL-01" in content or "Read-Only Remote IMAP" in content
    assert "untrusted_external" in content
    assert "python -m mail_connector.cli" in content
    assert "mail_connector/cli.py" in content


def test_pyproject_project_urls():
    content = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "[project.urls]" in content
    assert "Homepage" in content
    assert "Repository" in content
    assert "Issues" in content
    assert "Changelog" in content


def test_pyproject_project_urls_comprehensive():
    content = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    expected_urls = [
        "Homepage",
        "Repository",
        "Issues",
        "Documentation",
        "Changelog",
        "Security",
        "Organization",
        '"Third-Party Licenses"',
        '"LLM Ready"',
    ]
    for url_key in expected_urls:
        assert url_key in content, f"Missing expected project URL: {url_key}"


def test_manifest_includes_llms_txt():
    manifest = (PROJECT_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "include llms.txt" in manifest


def test_ci_workflow_structure_and_hardening():
    ci_path = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.is_file(), "Missing .github/workflows/ci.yml"

    content = ci_path.read_text(encoding="utf-8")
    assert "cancel-in-progress: true" in content
    assert "timeout-minutes: 15" in content
    assert "contents: read" in content
    for version in ('"3.10"', '"3.11"', '"3.12"', '"3.13"', '"3.14"'):
        assert version in content, f"Missing Python version {version} in matrix"
    assert "ruff check ." in content
    assert "pytest -ra -v" in content
    assert "python -m compileall" in content


def test_stale_workflow_hardening():
    stale_path = PROJECT_ROOT / ".github" / "workflows" / "stale.yml"
    assert stale_path.is_file(), "Missing .github/workflows/stale.yml"

    content = stale_path.read_text(encoding="utf-8")
    assert "cancel-in-progress: true" in content
    assert "timeout-minutes: 10" in content
    assert "actions/stale@v9" in content


def test_welcome_workflow_hardening():
    welcome_path = PROJECT_ROOT / ".github" / "workflows" / "welcome.yml"
    assert welcome_path.is_file(), "Missing .github/workflows/welcome.yml"

    content = welcome_path.read_text(encoding="utf-8")
    assert "cancel-in-progress: true" in content
    assert "timeout-minutes: 5" in content
    assert "actions/first-interaction@v3" in content


def test_third_party_licenses_structure():
    tpl_path = PROJECT_ROOT / "THIRD_PARTY_LICENSES.md"
    assert tpl_path.is_file(), "Missing THIRD_PARTY_LICENSES.md"

    content = tpl_path.read_text(encoding="utf-8")
    assert "Audit Date" in content
    assert "2026-09-18" in content
    assert "INV-MAIL-01" in content
    assert "INV-LOCAL-01" in content
    assert "Zero-Copyleft Guarantee" in content
    assert "RunAsInvoker" in content
    assert "Python Standard Library" in content
    assert "MIT License" in content


def test_security_policy_bilingual_and_sla():
    sec_path = PROJECT_ROOT / "SECURITY.md"
    assert sec_path.is_file(), "Missing SECURITY.md"

    content = sec_path.read_text(encoding="utf-8")
    assert "## Deutsch" in content
    assert "## English" in content
    assert "48 Stunden" in content
    assert "48 hours" in content
    assert "5 Werktagen" in content
    assert "5 business days" in content
    assert "INV-MAIL-01" in content
    assert "security/advisories/new" in content


def test_version_consistency():
    from mail_connector import __version__

    assert __version__ == "0.1.2"

    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in pyproject

    llms = (PROJECT_ROOT / "llms.txt").read_text(encoding="utf-8")
    assert f"- **Version**: `{__version__}`" in llms

    changelog = (PROJECT_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {__version__} - 2026-09-18" in changelog


def test_readme_terminal_preview_asset():
    preview_path = PROJECT_ROOT / "assets" / "cli-session-preview.svg"
    assert preview_path.is_file(), "Missing assets/cli-session-preview.svg"

    svg_content = preview_path.read_text(encoding="utf-8")
    assert "<svg" in svg_content
    assert "</svg>" in svg_content
    assert "mailc" in svg_content
    assert "untrusted_external" in svg_content

    en_content = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    de_content = (PROJECT_ROOT / "README_de.md").read_text(encoding="utf-8")
    assert "assets/cli-session-preview.svg" in en_content
    assert "assets/cli-session-preview.svg" in de_content


def test_pyproject_keywords():
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "keywords = [" in pyproject
    for kw in ("imap", "email", "sqlite", "fts5", "llm", "ai-agents", "local-first", "json-cli"):
        assert f'"{kw}"' in pyproject
