from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
import mail_connector.config as config_module

from mail_connector.cli import main
from mail_connector.cli import parser
from mail_connector.config import (
    DEFAULT_CONFIG,
    database_path,
    load_config,
    platform_paths,
    save_config,
)


def test_config_defaults_include_context_policy(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    save_config(DEFAULT_CONFIG, cfg_path)
    cfg = load_config(cfg_path)
    assert cfg["context_fetch"]["on_send"]["enabled"] is True
    assert cfg["context_fetch"]["on_send"]["limit"] == 10
    assert cfg["context_fetch"]["on_reply"]["include_thread"] is True
    assert cfg["profile_update"]["mode"] == "lazy_on_write_trigger"


def test_config_temp_and_target_are_private_before_atomic_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg_path = tmp_path / "config.json"
    real_replace = os.replace
    real_secure = config_module.secure_private_file
    observed_modes: list[int] = []
    secured_paths: list[Path] = []

    def tracked_secure(path: Path) -> None:
        secured_paths.append(path)
        real_secure(path)

    def checked_replace(source: str | Path, target: str | Path) -> None:
        assert Path(source) in secured_paths
        mode = stat.S_IMODE(Path(source).stat().st_mode)
        observed_modes.append(mode)
        if os.name != "nt":
            assert mode & (stat.S_IRWXG | stat.S_IRWXO) == 0
        real_replace(source, target)

    monkeypatch.setattr(config_module, "secure_private_file", tracked_secure)
    monkeypatch.setattr(config_module.os, "replace", checked_replace)
    save_config(DEFAULT_CONFIG, cfg_path)

    assert observed_modes
    assert cfg_path in secured_paths
    if os.name != "nt":
        assert stat.S_IMODE(cfg_path.stat().st_mode) & (stat.S_IRWXG | stat.S_IRWXO) == 0


def test_database_path_expands_localappdata():
    cfg = {"database": {"path": "%LOCALAPPDATA%/LLMImapConnector/data/test.db"}}
    path = database_path(cfg)
    assert path.name == "test.db"


def test_platform_paths_use_native_linux_and_macos_roots():
    linux_config, linux_data = platform_paths({}, "linux", Path("/home/test"))
    assert linux_config == Path("/home/test/.config/LLMImapConnector")
    assert linux_data == Path("/home/test/.local/share/LLMImapConnector")

    mac_config, mac_data = platform_paths({}, "darwin", Path("/Users/test"))
    assert mac_config == Path("/Users/test/Library/Application Support/LLMImapConnector/config")
    assert mac_data == Path("/Users/test/Library/Application Support/LLMImapConnector/data")


def test_cli_accounts_list_outputs_json(tmp_path: Path, capsys):
    cfg_path = tmp_path / "config.json"
    cfg = {
        **DEFAULT_CONFIG,
        "database": {"path": str(tmp_path / "mail.db")},
        "accounts": [
            {
                "id": "private",
                "label": "Privat",
                "host": "imap.example.org",
                "username": "me@example.org",
            }
        ],
    }
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    assert main(["--config", str(cfg_path), "accounts", "list", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["accounts"][0]["id"] == "private"


def test_cli_rejects_non_positive_limits():
    cli_parser = parser()
    with pytest.raises(SystemExit):
        cli_parser.parse_args(["sync", "--account", "private", "--limit", "0"])
