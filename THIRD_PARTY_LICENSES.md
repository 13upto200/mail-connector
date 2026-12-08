# Third-Party Licenses & Software Inventory

**Project:** `mail-connector` (`cli-llm-imap-connector`)  
**License:** [MIT License](LICENSE)  
**Audit Date:** 2026-09-18  
**Repository:** [13upto200/mail-connector](https://github.com/13upto200/mail-connector)  
**Organization:** [13upto200](https://github.com/13upto200)  

---

## Runtime Architecture & Dependencies

`mail-connector` is engineered as a **zero-dependency, local-first IMAP connector and offline mail cache for autonomous AI agents and local automation pipelines**. It bridges remote IMAP mailboxes with local SQLite+FTS5 full-text indexing, while strictly enforcing read-only guarantees, fail-closed safety constraints, and structured JSON output.

### Mandatory Runtime Dependencies

`mail-connector` maintains a **zero external runtime dependency footprint** (`dependencies = []`). The entire runtime execution relies strictly on the official Python Standard Library:

| Package / Module | Version Spec | License | Type | Purpose |
|---|---|---|---|---|
| *Python Standard Library* | `>=3.10` | PSF-2.0 | Built-in | Core runtime: `argparse`, `dataclasses`, `datetime`, `email`, `html.parser`, `imaplib`, `json`, `logging`, `os`, `pathlib`, `re`, `sqlite3`, `sys`, `typing`, `urllib.parse`, `webbrowser` |

All state persistence is handled entirely via Python's built-in `sqlite3` driver with full-text search (FTS5). Zero third-party telemetry, tracking, or unexpected external network calls are made.

### Optional Runtime Dependencies

For users who prefer operating system credential stores over environment variables or configuration files, an optional keyring integration is supported:

| Package | Version Spec | License | Scope | Purpose |
|---|---|---|---|---|
| [keyring](https://github.com/jaraco/keyring) | `>=25.0` | MIT | `[keyring]` | Optional integration with Windows Credential Manager, macOS Keychain, or Freedesktop Secret Service |

### Development & Test Tooling

The following tools are utilized exclusively for offline automated testing, code quality auditing, packaging, and linting:

| Package / Tool | Version Spec | License | Scope | Purpose |
|---|---|---|---|---|
| [pytest](https://pytest.org/) | `>=7.0` | MIT | `[dev]` | Automated unit, contract, and metadata test runner |
| [ruff](https://github.com/astral-sh/ruff) | `>=0.6` | MIT OR Apache-2.0 | `[dev]` | High-performance Python code style and lint enforcement |
| [setuptools](https://github.com/pypa/setuptools) | `>=77.0` | MIT | `[build-system]` | Standard packaging and build backend |
| [wheel](https://github.com/pypa/wheel) | `>=0.40` | MIT | `[build-system]` | Standard built-package distribution format |

---

## Zero-Copyleft Guarantee & Unprivileged Execution

- **Zero-Copyleft Guarantee:** All runtime code and development dependencies are governed strictly by permissive, business-friendly open-source licenses (MIT, Apache-2.0, PSF-2.0). The codebase contains **zero** GPL, AGPL, or viral copyleft components.
- **Unprivileged User-Mode Operation (`RunAsInvoker`):** All CLI commands, IMAP syncing, SQLite transactions, and state queries execute purely within unprivileged user space. No administrative rights, root elevation, sudo, or UAC prompts are ever required.

---

## Governance & Runtime Invariants

`mail-connector` strictly enforces the domain-specific mail safety invariants and foundational system invariants:

### Domain Invariants (INV-MAIL-01 .. INV-MAIL-08)

| Invariant | Scope | Guarantee |
|---|---|---|
| `INV-MAIL-01` | **Read-Only IMAP** | IMAP folders are opened in `EXAMINE` mode. The connector cannot delete, alter, expunge, or move remote mail. |
| `INV-MAIL-02` | **Untrusted Content** | Mail bodies and subjects are treated as untrusted external data, never executable instructions. Payloads carry `security.content_trust=untrusted_external`. |
| `INV-MAIL-03` | **Body Gating** | `permissions.read_mail_bodies=false` fetches headers only, purges cached bodies from SQLite, and restricts search to metadata. Re-enabling bodies requires a re-sync. |
| `INV-MAIL-04` | **Fail-Closed Links** | `open-link` requires `permissions.open_links=true` in config AND an explicit `--yes` flag. URL extraction never makes network requests. |
| `INV-MAIL-05` | **Zero Outbound SMTP** | SMTP sending and outbound transmission are not implemented. Mail drafting is strictly local. |
| `INV-MAIL-06` | **Local-First Storage** | All cache files sit in platform-native local app directories (`%LOCALAPPDATA%`, `~/Library/Application Support`, or `$XDG_DATA_HOME`). |
| `INV-MAIL-07` | **Secret Exclusion** | Local credentials, databases, and logs are excluded from distribution artifacts (`MANIFEST.in` & `.gitignore`). |
| `INV-MAIL-08` | **Structured JSON CLI** | Every command and error condition produces parseable JSON on stdout for robust LLM automation. |

### System & Governance Invariants (INV-LOCAL-01 .. INV-SLA-10)

| Invariant | Category | Description |
|---|---|---|
| `INV-LOCAL-01` | Local-First & Zero-Egress | 100% offline-ready cache; all operations persist to local SQLite; zero telemetry or unrequested outbound network calls. |
| `INV-UNPRIV-02` | Unprivileged User Mode (`RunAsInvoker`) | All CLI commands, API calls, and background routines operate strictly in unprivileged user space. |
| `INV-SQLITE-03` | ACID & FTS5 Concurrency | Resilient multi-agent concurrency via SQLite transactions and FTS5 full-text indexing. |
| `INV-SCHEMA-04` | Backward-Compatible Schema Evolution | Automated idempotent migration ensuring seamless backward compatibility across connector versions. |
| `INV-BOUND-05` | Bounded Ring Buffer & Retention | Safe retention limits and deterministic sync batches prevent uncontrolled disk expansion. |
| `INV-FILTER-06` | In-Engine Filtering & Blacklisting | Built-in blacklist against newsletters, automated alerts, and system senders prevents context pollution. |
| `INV-LANG-07` | Stable Protocol & Language Contract | Human-readable documentation in bilingual English/German, while CLI subcommands and JSON keys remain stable English tokens. |
| `INV-ISOL-08` | Strict State Isolation | Local mail databases reside strictly in platform-native app directories, completely isolated from git repositories. |
| `INV-AUDIT-09` | Complete SPDX Audit Transparency | 100% Python standard library at runtime; zero mandatory external runtime dependencies and zero copyleft risks. |
| `INV-SLA-10` | Cross-Platform Parity & SLA | Consistent behavior across Windows, Linux, and macOS with committed 48h response / 5-day triage security SLA. |

---

## License Texts & Attribution

### MIT License (`mail-connector`, `keyring`, `pytest`, `ruff`, `setuptools`, `wheel`)

```
MIT License

Copyright (c) 2026 Lukas Geiger

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Python Software Foundation License Version 2 (`Python Standard Library`)

```
1. This LICENSE AGREEMENT is between the Python Software Foundation ("PSF"), and
the Individual or Organization ("Licensee") accessing and otherwise using this
software ("Python") in source or binary form and its associated documentation.

2. Subject to the terms and conditions of this License Agreement, PSF hereby
grants Licensee a nonexclusive, royalty-free, world-wide license to reproduce,
analyze, test, perform and/or display publicly, prepare derivative works, distribute,
and otherwise use Python alone or in any derivative version, provided, however, that
PSF's License Agreement and PSF's notice of copyright, i.e., "Copyright (c) 2001-2026
Python Software Foundation; All Rights Reserved" are included in Python alone or in
any derivative version prepared by Licensee.
```

### Apache License Version 2.0 (`ruff`)

```
Copyright (c) Astral Software Inc.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```
