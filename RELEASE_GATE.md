# Release Gate: mail-connector 0.1.1

**Status:** development / public-candidate  
**Review date:** 2026-07-16  
**Public release:** blocked by external gates below

## Verified locally

- Read-only IMAP and explicit no-send/no-delete/no-move boundary.
- Permission-aware body fetch, persistence, output, search, and downgrade purge.
- Exact contact matching, contact-scoped thread context, transitive Message-ID
  traversal, bounded limits, UIDVALIDITY protection, retry-safe watermarks,
  expunge reconciliation, and flag refresh.
- JSON CLI errors, config validation, private temp files plus atomic config
  replacement, platform-native paths, connection timeouts, and Modified UTF-7
  folder decoding/encoding.
- MIT license, English and German documentation, security policy,
  packaging metadata, and release exclusions present.
- `python -m pytest -q`: 40 passed; Ruff lint/format and `compileall` passed.
- Isolated sdist/wheel build, `twine check`, fresh wheel installation,
  `pip check`, metadata import, CLI help/init/account-list smokes passed.
- Public repository target: `13upto200/mail-connector`.

## External/manual gates still open

- Approve public visibility before any public release. The private source
  repository and green local checks are not publication authorization.
- Run real IMAP sync/list/read smokes against authorized test accounts on
  Windows, macOS, and Linux, including non-ASCII folder names and expunges.
- Verify the optional keyring path on all supported operating systems.
- Decide whether Gmail API support and an explicit SMTP permission gate belong
  in a later version. Neither is part of 0.1.1.

## Release decision

The source is a locally verified public candidate, not a published release.
No package upload, tag, or repository publication is authorized by this gate.
