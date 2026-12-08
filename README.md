# mail-connector

<p align="center">
  <strong>English</strong> · <a href="README_de.md">Deutsch</a>
</p>

<p align="center"><img src="assets/banner.png" width="100%" alt="mail-connector banner"></p>
<!-- alternate banner: assets/banner-b.png (swap on occasion) -->

<p align="center">
  <a href="https://github.com/13upto200/mail-connector/actions"><img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License: MIT"></a>
  <a href="tests"><img src="https://img.shields.io/badge/tests-73%20passed-brightgreen.svg" alt="Tests: 73 passed"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/CLI-JSON-orange.svg" alt="CLI: JSON"></a>
  <a href="#safety-model"><img src="https://img.shields.io/badge/safety-Read--Only%20IMAP-blueviolet.svg" alt="Safety: Read-Only IMAP"></a>
  <a href="#architecture"><img src="https://img.shields.io/badge/cache-SQLite%20FTS5-lightgrey.svg" alt="Cache: SQLite FTS5"></a>
  <a href="#safety-model"><img src="https://img.shields.io/badge/security-untrusted__external-red.svg" alt="Security: untrusted_external"></a>
  <a href="llms.txt"><img src="https://img.shields.io/badge/llms.txt-ready-blue.svg" alt="llms.txt ready"></a>
  <a href="https://github.com/13upto200"><img src="https://img.shields.io/badge/org-13upto200-blue.svg" alt="Organization: 13upto200"></a>
</p>

Local-first, LLM-friendly IMAP connector with a SQLite cache and a JSON CLI.
The current `0.1.2` line is a development and public-candidate package: it can sync,
search, read, and prepare evidence-backed contact context, while guaranteeing that it
cannot send, delete, alter, or move remote mail.

German documentation: [README_de.md](README_de.md) | Machine context: [llms.txt](llms.txt)

---

## Navigation

- [Architecture & Data Flow](#architecture)
- [Workflow Sequence](#workflow-sequence)
- [Safety Model & Governance Invariants](#safety-model)
- [Installation](#install)
- [Quick Start](#quick-start)
- [Links in HTML-Only Messages](#links-in-html-only-messages)
- [Configuration & Passwords](#configuration)
- [Context and Profiles](#context-and-profiles)
- [Ecosystem & Sister Modules](#ecosystem)
- [Development Checks](#development-checks)
- [License](#license)

---

## Architecture

`mail-connector` decouples slow, network-bound IMAP operations from real-time agent execution by maintaining an offline SQLite cache with FTS5 full-text indexing.

```mermaid
flowchart TD
    subgraph Remote["Remote IMAP Infrastructure"]
        IMAP["IMAP Server (read-only / EXAMINE)"]
    end

    subgraph Security["Security & Permission Gate"]
        PermGate["Permission Controller<br/>(read_mail_bodies, open_links, write_profiles)"]
        Parser["MIME & Link Parser<br/>(mail_parser.py, links.py)"]
    end

    subgraph LocalCache["Local-First SQLite Engine"]
        DB[("SQLite Cache & FTS5 Index<br/>(database.py)")]
        Threads["Thread & Contact Matcher<br/>(subject & References / In-Reply-To)"]
    end

    subgraph LLMContext["LLM Context & Profile Pipeline"]
        ProfileSynth["Contact Profile Synthesizer<br/>(profile.py: style & relationship)"]
        ContextPkg["LLM Context Assembler<br/>(context.py: untrusted_external)"]
    end

    subgraph Interface["Operator & Agent Interface"]
        CLI["JSON CLI Dispatcher (mailc)<br/>(cli.py: structured JSON stdout)"]
        Agent["Autonomous Agent / LLM Worker"]
    end

    IMAP -->|"EXAMINE (read-only fetch)"| PermGate
    PermGate -->|"sanitized message stream"| Parser
    Parser -->|"store headers, metadata, FTS5"| DB
    DB -->|"retrieve message history"| Threads
    Threads -->|"filtered interaction stream"| ProfileSynth
    Threads -->|"thread & recent context"| ContextPkg
    ProfileSynth -->|"evidence-backed profile"| ContextPkg
    ContextPkg -->|"JSON context payload"| CLI
    CLI -->|"structured JSON (stdout)"| Agent
```

---

## Workflow Sequence

The following diagram illustrates how an LLM agent requests context for an email reply:

```mermaid
sequenceDiagram
    autonumber
    actor LLM as "LLM Agent / CLI User"
    participant CLI as "CLI Dispatcher (cli.py)"
    participant Context as "Context Engine (context.py)"
    participant DB as "SQLite Cache (database.py)"
    participant Profile as "Profile Synthesizer (profile.py)"

    LLM->>CLI: "context person@example.org --mode reply --thread-message-id <msg-id>"
    activate CLI
    CLI->>Context: "build_context(account, email, mode='reply', thread_id='<msg-id>')"
    activate Context

    Context->>DB: "get_thread_messages(account, thread_id)"
    activate DB
    DB-->>Context: "return thread message sequence"
    deactivate DB

    Context->>DB: "get_recent_messages(account, email, limit=20)"
    activate DB
    DB-->>Context: "return contact interaction history"
    deactivate DB

    opt "Lazy Profile Update (permissions.write_profiles=true)"
        Context->>Profile: "ensure_contact_profile(email, messages)"
        activate Profile
        Profile->>Profile: "check blacklist (newsletter / no-reply / system)"
        Profile->>Profile: "extract style evidence & salutation patterns"
        Profile->>DB: "persist / update profile cache"
        Profile-->>Context: "return contact profile metadata"
        deactivate Profile
    end

    Context->>Context: "tag payload with security.content_trust = 'untrusted_external'"
    Context-->>CLI: "return complete context dictionary"
    deactivate Context

    CLI-->>LLM: "emit structured JSON to stdout"
    deactivate CLI
```

---

## Safety Model

`mail-connector` is built with a zero-trust, fail-closed safety design tailored for autonomous agents:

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

---

## Install

Install a built wheel, or install non-editably from a trusted source checkout:

```powershell
python -m pip install .
python -m pip install ".[keyring]"
```

---

## Quick Start

```powershell
python -m mail_connector.cli init
python -m mail_connector.cli accounts list
python -m mail_connector.cli sync --account private --folder INBOX --limit 200
python -m mail_connector.cli search "meeting"
python -m mail_connector.cli context person@example.org --mode reply --thread-message-id "<message-id>"
```

<p align="center"><img src="assets/cli-session-preview.svg" width="100%" alt="mailc JSON CLI Session Preview"></p>

Every command writes JSON to stdout. Legacy `--json` switches are accepted for
compatibility but are not required. Invalid CLI arguments also produce a JSON
error on stdout; argparse may additionally print usage text to stderr.

---

## Links in HTML-Only Messages

Verification and login emails are often plain `text/html` without a `text/plain`
alternative, placing critical URLs inside an `<a href>` button. The `read` command
attaches an extracted `links` array by default (`output.links_as_links` in config);
the `links` command extracts them standalone; `open-link` opens a link only after
explicit double confirmation:

```powershell
python -m mail_connector.cli links --account private --folder INBOX --uid 123
python -m mail_connector.cli open-link --account private --folder INBOX --uid 123 --nr 1
python -m mail_connector.cli open-link --account private --folder INBOX --uid 123 --nr 1 --yes
```

The workflow below details the fail-closed verification pipeline:

```mermaid
sequenceDiagram
    autonumber
    actor Agent as "Agent / User"
    participant CLI as "CLI Dispatcher (mailc)"
    participant Cache as "SQLite Cache (body_html)"
    participant Links as "Link Parser (links.py)"
    participant Browser as "System Browser"

    Agent->>CLI: "links --account private --folder INBOX --uid 123"
    activate CLI
    CLI->>Cache: "retrieve cached body_html"
    activate Cache
    Cache-->>CLI: "return HTML payload (local offline read)"
    deactivate Cache
    CLI->>Links: "extract_links_from_html(body_html)"
    activate Links
    Links-->>CLI: "return extracted link items [nr, text, url]"
    deactivate Links
    CLI-->>Agent: "emit JSON link array (stdout, 0 network egress)"
    deactivate CLI

    Agent->>CLI: "open-link --uid 123 --nr 1"
    activate CLI
    CLI->>CLI: "evaluate confirmation: missing --yes flag"
    CLI-->>Agent: "emit JSON 'confirmation_required' (exit 3, browser NOT invoked)"
    deactivate CLI

    Agent->>CLI: "open-link --uid 123 --nr 1 --yes"
    activate CLI
    CLI->>CLI: "check config: permissions.open_links == true"
    alt "permissions.open_links == false"
        CLI-->>Agent: "emit JSON error 'permissions.open_links is disabled' (exit 1)"
    else "permissions.open_links == true"
        CLI->>Browser: "webbrowser.open(target_url)"
        CLI-->>Agent: "emit JSON 'opened' (stdout)"
    end
    deactivate CLI
```

`open-link` is fail-closed: without `permissions.open_links: true` in configuration,
it fails with `permissions.open_links is disabled`. Even when enabled, invoking it
without `--yes` only previews the URL (JSON `confirmation_required`, exit code 3).
Extraction never fetches URLs over the network; it reads only the cached `body_html`
gated by `permissions.read_mail_bodies`.

---

## Configuration

Default locations are platform-native:

| Platform | Config | Data |
|---|---|---|
| Windows | `%LOCALAPPDATA%\LLMImapConnector\config` | `%LOCALAPPDATA%\LLMImapConnector\data` |
| macOS | `~/Library/Application Support/LLMImapConnector/config` | `~/Library/Application Support/LLMImapConnector/data` |
| Linux | `$XDG_CONFIG_HOME/LLMImapConnector` | `$XDG_DATA_HOME/LLMImapConnector` |

Copy `config.example.json` to a private local path. Password resolution order:

1. Environment variable named by `password_env`;
2. Optional OS keyring entry (`keyring_service` + `keyring_user`);
3. Direct `password` field only in an ignored private config file.

The portable `%APP_DATA%` placeholder resolves to the platform-specific data
directory. Per-account `timeout_seconds` defaults to 30 and must be between 1
and 300 seconds.

Keyring setup:

```powershell
python -m pip install ".[keyring]"
python -m keyring set LLMImapConnector private
```

---

## Context and Profiles

`context <address>` loads recent messages and, for replies, an optional thread.
Use `--thread-message-id` whenever available; subject-only fallback can combine
separate conversations with the same contact and subject. Context payloads carry
an explicit `security.content_trust=untrusted_external` marker.

Profiles are created lazily for writing/reply tasks. Newsletter, no-reply,
system, and configured subject patterns are excluded. Existing empirical style
evidence is preserved when body access is disabled or the current context has
no usable body evidence.

---

## Ecosystem

`mail-connector` functions as a foundational component within the local AI ecosystem:

| Repository | Role | Integration |
|---|---|---|
| `13upto200/mail-connector` | **Mail Gateway** | Read-only IMAP sync, FTS5 cache, LLM context assembler |
| `open201miles/anonymizer` | **Privacy Redaction** | Local PII pseudonymization and redaction for email contexts |
| `open201miles/steuer-assistent` | **Tax Assistant** | Automated receipt and invoice extraction from cached emails |
| `dev-bricks/clirec` | **CLI Recording** | Session recording and deterministic test assertions |

---

## Development Checks

```powershell
python -m pytest -q
python -m compileall -q mail_connector tests
ruff check mail_connector tests
ruff format --check mail_connector tests
```

See [RELEASE_GATE.md](RELEASE_GATE.md) for the verified boundary and remaining
external gates.

---

## License

This project is licensed under the [MIT License](LICENSE).
