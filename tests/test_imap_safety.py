from __future__ import annotations

from typing import Any

from mail_connector.imap_client import ImapConnector, decode_modified_utf7, encode_modified_utf7


class FakeConnection:
    def __init__(self, *, uidvalidity: int = 1, fail_uid: bytes | None = None):
        self.uidvalidity = uidvalidity
        self.fail_uid = fail_uid
        self.fetched: list[bytes] = []
        self.fetch_fields: list[str] = []
        self.selected: list[str] = []

    def select(self, folder: str, readonly: bool = True):
        assert readonly is True
        self.selected.append(folder)
        return "OK", []

    def response(self, name: str):
        assert name == "UIDVALIDITY"
        return "OK", [str(self.uidvalidity).encode()]

    def uid(self, command: str, *args: Any):
        if command == "search":
            return "OK", [b"1 2 3"]
        assert command == "fetch"
        uid = args[0]
        if args[1] == "(UID FLAGS)":
            values = uid.split(b",")
            return "OK", [
                (f"1 (UID {int(value)} FLAGS (\\Seen))".encode(), b"") for value in values
            ]
        self.fetched.append(uid)
        self.fetch_fields.append(args[1])
        if uid == self.fail_uid:
            return "NO", []
        return "OK", [
            (
                b"1 (FLAGS (\\Seen) RFC822.SIZE 123)",
                b"From: a@example.org\r\nTo: b@example.org\r\n\r\nbody",
            )
        ]


class FakeDatabase:
    def __init__(self, state: tuple[int, int] | None = (1, 0)):
        self.state = state
        self.upserts: list[int] = []
        self.saved_state: tuple[int, int] | None = None
        self.resets: list[tuple[str, str]] = []
        self.reconciliations: list[tuple[set[int], dict[int, str]]] = []

    def get_folder_state(self, _account: str, _folder: str):
        return self.state

    def reset_folder(self, account: str, folder: str):
        self.resets.append((account, folder))

    def upsert_message(self, **kwargs: Any):
        self.upserts.append(kwargs["uid"])

    def set_folder_state(self, _account: str, _folder: str, uidvalidity: int, last_uid: int):
        self.saved_state = (uidvalidity, last_uid)

    def reconcile_folder(
        self,
        _account: str,
        _folder: str,
        _uidvalidity: int,
        present_uids: set[int],
        flags_by_uid: dict[int, str],
    ):
        self.reconciliations.append((present_uids, flags_by_uid))


def _connector(connection: FakeConnection) -> ImapConnector:
    connector = ImapConnector({"id": "private"})
    connector.conn = connection  # type: ignore[assignment]
    return connector


def test_fetch_failure_does_not_advance_past_missing_uid():
    connection = FakeConnection(fail_uid=b"2")
    database = FakeDatabase()

    result = _connector(connection).sync_folder(database, "INBOX")  # type: ignore[arg-type]

    assert connection.fetched == [b"1", b"2"]
    assert database.upserts == [1]
    assert database.saved_state == (1, 1)
    assert result["last_uid"] == 1


def test_uidvalidity_change_resets_cached_folder_before_sync():
    connection = FakeConnection(uidvalidity=2)
    database = FakeDatabase(state=(1, 99))

    _connector(connection).sync_folder(database, "INBOX", limit=1)  # type: ignore[arg-type]

    assert database.resets == [("private", "INBOX")]
    assert database.saved_state == (2, 1)


def test_limit_processes_oldest_pending_uids_without_gaps():
    connection = FakeConnection()
    database = FakeDatabase()

    _connector(connection).sync_folder(database, "INBOX", limit=2)  # type: ignore[arg-type]

    assert connection.fetched == [b"1", b"2"]
    assert database.saved_state == (1, 2)
    assert database.reconciliations[-1][0] == {1, 2, 3}
    assert database.reconciliations[-1][1][3] == "\\Seen"


def test_metadata_only_sync_fetches_headers_not_bodies():
    connection = FakeConnection()
    database = FakeDatabase()

    _connector(connection).sync_folder(  # type: ignore[arg-type]
        database,
        "INBOX",
        limit=1,
        include_bodies=False,
    )

    assert connection.fetch_fields == ["(BODY.PEEK[HEADER] FLAGS RFC822.SIZE)"]


def test_uidvalidity_lookup_failure_preserves_database_state():
    connection = FakeConnection()
    connection.response = lambda _name: ("NO", [])  # type: ignore[method-assign]
    connection.status = lambda *_args: ("NO", [])  # type: ignore[attr-defined]
    database = FakeDatabase(state=(1, 99))

    import pytest

    with pytest.raises(RuntimeError, match="UIDVALIDITY"):
        _connector(connection).sync_folder(database, "INBOX")  # type: ignore[arg-type]

    assert database.resets == []
    assert database.saved_state is None


def test_empty_folder_reports_the_reset_uid_watermark():
    connection = FakeConnection()
    real_uid = connection.uid
    connection.uid = lambda command, *args: (  # type: ignore[method-assign]
        ("OK", [b""]) if command == "search" else real_uid(command, *args)
    )
    database = FakeDatabase(state=(1, 99))

    result = _connector(connection).sync_folder(database, "INBOX")  # type: ignore[arg-type]

    assert database.saved_state == (1, 0)
    assert result["last_uid"] == 0


def test_modified_utf7_folder_names_are_decoded():
    assert decode_modified_utf7("Rechnungen &AMQ- 2026") == "Rechnungen Ä 2026"


def test_modified_utf7_folder_names_are_encoded_for_wire_use():
    value = "Rechnungen Ä & 2026"
    encoded = encode_modified_utf7(value)

    assert encoded == "Rechnungen &AMQ- &- 2026"
    assert decode_modified_utf7(encoded) == value

    connection = FakeConnection()
    _connector(connection).sync_folder(FakeDatabase(), value)  # type: ignore[arg-type]
    assert connection.selected == [encoded]


def test_list_folders_fails_loudly_instead_of_inventing_inbox():
    connection = FakeConnection()
    connection.list = lambda: ("NO", [])  # type: ignore[attr-defined]
    connector = _connector(connection)

    import pytest

    with pytest.raises(RuntimeError, match="list IMAP folders"):
        connector.list_folders()


def test_list_folders_decodes_modified_utf7():
    connection = FakeConnection()
    connection.list = lambda: (  # type: ignore[attr-defined]
        "OK",
        [b'(\\HasNoChildren) "/" "Rechnungen &AMQ- 2026"'],
    )
    assert _connector(connection).list_folders() == ["Rechnungen Ä 2026"]
