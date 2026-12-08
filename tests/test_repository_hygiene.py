from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_gitignore_covers_local_mail_and_secret_artifacts():
    gitignore = PROJECT_ROOT / ".gitignore"
    assert gitignore.exists()

    patterns = {
        line.strip()
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    required_patterns = {
        ".env",
        ".env.*",
        "!.env.example",
        "!.env.sample",
        "config.local.json",
        "config.*.local.json",
        "*.secret.json",
        "secrets.json",
        "credentials.json",
        "tokens.json",
        "*.key",
        "*.pem",
        "data/",
        "mail_cache/",
        "*.db",
        "*.sqlite",
        "*.sqlite3",
        "*.eml",
        "*.mbox",
        "*.rfc822",
        "*.log",
    }

    assert required_patterns <= patterns
    assert "config.example.json" not in patterns


def test_gitignore_covers_multi_host_and_lock_hygiene():
    gitignore = PROJECT_ROOT / ".gitignore"
    assert gitignore.exists()

    patterns = {
        line.strip()
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    required_sync_patterns = {
        "LOCK",
        "LOCK.*",
        "*.lock",
        "LOCK*.txt",
        "LOCK.permissions.json",
        "uv.lock",
        "!package-lock.json",
        "*conflicted copy*",
        "*.db-wal",
        "*.db-shm",
        "*.sqlite-wal",
        "*.sqlite-shm",
        ".hypothesis/",
        ".nyc_output/",
    }

    assert required_sync_patterns <= patterns


def test_release_documents_and_manifest_are_complete():
    for name in (
        "LICENSE",
        "THIRD_PARTY_LICENSES.md",
        "README.md",
        "README_de.md",
        "SECURITY.md",
        "RELEASE_GATE.md",
        "MANIFEST.in",
    ):
        assert (PROJECT_ROOT / name).is_file(), f"Missing required document: {name}"

    manifest = (PROJECT_ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "include THIRD_PARTY_LICENSES.md" in manifest
    assert "include README_de.md" in manifest
    assert "include SECURITY.md" in manifest
    assert "include RELEASE_GATE.md" in manifest
    assert "exclude LOCK*" in manifest
