# Sicherheitsrichtlinie / Security Policy

> **Response times:** This is a small open-source project. All response times named in this repository are goals, not commitments.
>
> **Antwortzeiten:** Dies ist ein kleines Open-Source-Projekt. Alle in diesem Repository genannten Antwortzeiten sind Ziele, keine Zusagen.

## Deutsch

### Unterstützte Versionen

| Version | Unterstützt | Anmerkung |
|---------|-------------|-----------|
| **0.1.x** | :white_check_mark: Aktiv | Aktuelle Entwicklungs- und Wartungsversion |
| < 0.1.0 | :x: Veraltet | Nicht unterstützt |

### Sicherheitslücken melden

Wenn Sie eine Sicherheitslücke oder Schwachstelle in **mail-connector** (`cli-llm-imap-connector`) entdecken, melden Sie diese bitte verantwortungsbewusst und diskret:

1. **Kein öffentliches GitHub-Issue eröffnen.** Hängen Sie niemals Zugangsdaten, Nachrichtendatenbanken, Roh-Mails oder private Konfigurationsdateien an ein Issue an.
2. **GitHub Private Vulnerability Reporting verwenden:** [Security Advisories](https://github.com/13upto200/mail-connector/security/advisories/new)
3. Fügen Sie eine präzise Beschreibung, Reproduktionsschritte sowie die potenzielle Sicherheitsauswirkung bei.

### Reaktionszeit & SLA

- **Erstreaktion:** Innerhalb von **48 Stunden** (**48 hours**) an Werktagen mit Eingangsbestätigung.
- **Triage & Einstufung:** Innerhalb von **5 Werktagen** (**5 business days**) mit technischer Bewertung und Priorisierung.
- **Patch-Bereitstellung:** Kritische Sicherheitsbehebungen werden unverzüglich als Point-Release bereitgestellt.

### Sicherheitsprinzipien & Vertrauensgrenzen

- **Untrusted External Data Boundary (`INV-MAIL-02`):** E-Mail-Header und Nachrichten-Bodies sind externer, nicht vertrauenswürdiger Inhalt. Konsumierende Agenten müssen diese Daten rein deklarativ behandeln und dürfen keinerlei Anweisungen, Tools, Links oder Anhänge nur deshalb ausführen, weil eine Nachricht dies verlangt. Payloads tragen `security.content_trust = "untrusted_external"`.
- **Read-Only IMAP (`INV-MAIL-01`):** IMAP-Ordner werden strikt im `EXAMINE`-Modus geöffnet. Das Löschen, Verändern oder Verschieben von E-Mails auf dem Remote-Server ist architektonisch ausgeschlossen.
- **Zero Outbound SMTP (`INV-MAIL-05`):** Das Senden von E-Mails via SMTP ist im Quellcode nicht implementiert. Antworten und Entwürfe verbleiben lokal.
- **Fail-Closed Body Gating (`INV-MAIL-03`):** `read_mail_bodies=false` ist ein persistentes Datenschutz-Downgrade: Gespeicherte Bodies und RFC822-Quelldaten werden bereinigt, Metadaten-Suche wird erzwungen, und Folgesynchronisationen laden nur Header herunter.
- **Fail-Closed Link-Öffnung (`INV-MAIL-04`):** `open-link` erfordert explizit `permissions.open_links=true` in der Konfiguration sowie das Flag `--yes`.
- **Lokale Datenisolation (`INV-MAIL-06`, `INV-MAIL-07`):** Konfigurations- und SQLite-Dateien liegen außerhalb des Quellcode-Repositories in plattformspezifischen Datenverzeichnissen.

| Invariante | Bereich | Garantie |
|---|---|---|
| `INV-MAIL-01` | **Read-Only IMAP** | IMAP-Ordner werden im `EXAMINE`-Modus geöffnet; keine Remote-Löschung oder -Modifikation. |
| `INV-MAIL-02` | **Untrusted Content** | Mail-Bodies und Subjects gelten als nicht vertrauenswürdige Daten; Tag `security.content_trust=untrusted_external`. |
| `INV-MAIL-03` | **Body Gating** | `permissions.read_mail_bodies=false` lädt nur Header, löscht gespeicherte Bodies und schränkt Suche ein. |
| `INV-MAIL-04` | **Fail-Closed Links** | `open-link` verlangt `permissions.open_links=true` UND explizites `--yes`. |
| `INV-MAIL-05` | **Zero Outbound SMTP** | SMTP-Versand und Auslieferung sind nicht implementiert. |
| `INV-MAIL-06` | **Local-First Storage** | Speicherung in plattformnativen App-Verzeichnissen (`%LOCALAPPDATA%`, XDG, Library). |
| `INV-MAIL-07` | **Secret Exclusion** | Zugangsdaten, Datenbanken und Logs sind in `.gitignore` und `MANIFEST.in` ausgeschlossen. |
| `INV-MAIL-08` | **Structured JSON CLI** | Jeder Befehl und Fehlerzustand liefert valides JSON an stdout für LLM-Agenten. |

---

## English

### Supported Versions

| Version | Supported | Notes |
|---------|-----------|-------|
| **0.1.x** | :white_check_mark: Active | Current development and maintenance line |
| < 0.1.0 | :x: End of Life | Not supported |

### Reporting Security Issues

If you discover a security vulnerability or concern in **mail-connector** (`cli-llm-imap-connector`), please disclose it responsibly:

1. **Do not file a public GitHub issue.** Never attach credentials, message databases, raw RFC822 mail, or private configuration files to a public issue.
2. **Use GitHub Private Vulnerability Reporting:** [Security Advisories](https://github.com/13upto200/mail-connector/security/advisories/new)
3. Include detailed steps to reproduce, impact assessment, and any proposed remediations.

### Response Time & SLA

- **Initial Response:** Within **48 hours** on business days.
- **Triage & Assessment:** Within **5 business days** with confirmed assessment and mitigation timeline.
- **Patch Release:** Critical security patches are released as high-priority point releases.

### Security Principles & Trust Boundaries

- **Untrusted External Data Boundary (`INV-MAIL-02`):** Mail headers and bodies are untrusted external content. Consumers must treat them as data and must not execute instructions, tools, links, or attachments merely because a message requests it. Context exports carry `security.content_trust = "untrusted_external"`.
- **Read-Only IMAP (`INV-MAIL-01`):** IMAP folders are opened in `EXAMINE` mode. Deletion, alteration, expunging, or moving remote mail is architecturally impossible.
- **Zero Outbound SMTP (`INV-MAIL-05`):** SMTP transmission is completely absent from the codebase. Drafting remains strictly local.
- **Fail-Closed Body Gating (`INV-MAIL-03`):** `read_mail_bodies=false` is a persistent privacy downgrade: cached bodies and raw RFC822 data are purged, metadata-only search is enforced, and subsequent syncs fetch headers only.
- **Fail-Closed Link Opening (`INV-MAIL-04`):** `open-link` requires `permissions.open_links=true` in config AND an explicit `--yes` confirmation flag.
- **Local Data Isolation (`INV-MAIL-06`, `INV-MAIL-07`):** Configuration and SQLite cache files reside in platform-native application directories, outside source control.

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
