# mail-connector

<p align="center">
  <a href="README.md">English</a> · <strong>Deutsch</strong>
</p>

<p align="center"><img src="assets/banner.png" width="100%" alt="mail-connector Banner"></p>
<!-- alternate banner: assets/banner-b.png (swap on occasion) -->

<p align="center">
  <a href="https://github.com/13upto200/mail-connector/actions"><img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Lizenz-MIT-green.svg" alt="Lizenz: MIT"></a>
  <a href="tests"><img src="https://img.shields.io/badge/tests-73%20passed-brightgreen.svg" alt="Tests: 73 passed"></a>
  <a href="#schnellstart"><img src="https://img.shields.io/badge/CLI-JSON-orange.svg" alt="CLI: JSON"></a>
  <a href="#sicherheitsmodell"><img src="https://img.shields.io/badge/Sicherheit-Read--Only%20IMAP-blueviolet.svg" alt="Sicherheit: Read-Only IMAP"></a>
  <a href="#architektur"><img src="https://img.shields.io/badge/Cache-SQLite%20FTS5-lightgrey.svg" alt="Cache: SQLite FTS5"></a>
  <a href="#sicherheitsmodell"><img src="https://img.shields.io/badge/Sicherheit-untrusted__external-red.svg" alt="Sicherheit: untrusted_external"></a>
  <a href="llms.txt"><img src="https://img.shields.io/badge/llms.txt-bereit-blue.svg" alt="llms.txt bereit"></a>
  <a href="https://github.com/13upto200"><img src="https://img.shields.io/badge/Org-13upto200-blue.svg" alt="Organisation: 13upto200"></a>
</p>

Lokaler, LLM-bedienbarer IMAP-Connector mit SQLite-Cache und JSON-CLI.
Die aktuelle Linie `0.1.2` ist ein Entwicklungsstand und Public Candidate: Sie kann
Mails synchronisieren, suchen und lesen sowie belegten Kontaktkontext aufbauen, garantiert
jedoch, dass sie keine Mails auf dem Remote-Server sendet, löscht, verändert oder verschiebt.

Englische Dokumentation: [README.md](README.md) | Maschinenkontext: [llms.txt](llms.txt)

---

## Navigation

- [Architektur & Datenfluss](#architektur)
- [Arbeitsablauf-Sequenz](#arbeitsablauf-sequenz)
- [Sicherheitsmodell & Governance-Invarianten](#sicherheitsmodell)
- [Installation](#installation)
- [Schnellstart](#schnellstart)
- [Links in reinen HTML-Mails](#links-in-reinen-html-mails)
- [Pfade und Passwörter](#pfade-und-passwörter)
- [Kontext und Profile](#kontext-und-profile)
- [Ökosystem & Geschwister-Module](#ökosystem)
- [Verifikation](#verifikation)
- [Lizenz](#lizenz)

---

## Architektur

`mail-connector` entkoppelt langsame, netzwerkgebundene IMAP-Abrufe von der Echtzeit-Ausführung lokaler KI-Agenten über einen Offline-SQLite-Cache mit FTS5-Volltextindizierung.

```mermaid
flowchart TD
    subgraph Remote["Remote-IMAP-Infrastruktur"]
        IMAP["IMAP-Server (read-only / EXAMINE)"]
    end

    subgraph Security["Sicherheits- & Permission-Gate"]
        PermGate["Permission-Controller<br/>(read_mail_bodies, open_links, write_profiles)"]
        Parser["MIME- & Link-Parser<br/>(mail_parser.py, links.py)"]
    end

    subgraph LocalCache["Lokale SQLite-Engine"]
        DB[("SQLite-Cache & FTS5-Index<br/>(database.py)")]
        Threads["Thread- & Kontakt-Matcher<br/>(Betreff & References / In-Reply-To)"]
    end

    subgraph LLMContext["LLM-Kontext- & Profil-Pipeline"]
        ProfileSynth["Kontaktprofil-Synthesizer<br/>(profile.py: Stil & Historie)"]
        ContextPkg["LLM-Kontext-Assembler<br/>(context.py: untrusted_external)"]
    end

    subgraph Interface["Operator- & Agenten-Schnittstelle"]
        CLI["JSON-CLI-Dispatcher (mailc)<br/>(cli.py: strukturiertes JSON stdout)"]
        Agent["Autonomer Agent / LLM-Worker"]
    end

    IMAP -->|"EXAMINE (read-only Abruf)"| PermGate
    PermGate -->|"bereinigter Nachrichtenstrom"| Parser
    Parser -->|"Header, Metadaten, FTS5 speichern"| DB
    DB -->|"Nachrichtenhistorie abfragen"| Threads
    Threads -->|"gefilterter Interaktionsstrom"| ProfileSynth
    Threads -->|"Thread & aktueller Kontext"| ContextPkg
    ProfileSynth -->|"belegtes Kontaktprofil"| ContextPkg
    ContextPkg -->|"JSON-Kontextpaket"| CLI
    CLI -->|"strukturiertes JSON (stdout)"| Agent
```

---

## Arbeitsablauf-Sequenz

Das folgende Sequenzdiagramm verdeutlicht die Bereitstellung von E-Mail-Kontext für einen Antwortentwurf:

```mermaid
sequenceDiagram
    autonumber
    actor LLM as "LLM-Agent / CLI-Nutzer"
    participant CLI as "CLI-Dispatcher (cli.py)"
    participant Context as "Kontext-Engine (context.py)"
    participant DB as "SQLite-Cache (database.py)"
    participant Profile as "Profil-Synthesizer (profile.py)"

    LLM->>CLI: "context person@example.org --mode reply --thread-message-id <msg-id>"
    activate CLI
    CLI->>Context: "build_context(account, email, mode='reply', thread_id='<msg-id>')"
    activate Context

    Context->>DB: "get_thread_messages(account, thread_id)"
    activate DB
    DB-->>Context: "Thread-Nachrichtenfolge zurückgeben"
    deactivate DB

    Context->>DB: "get_recent_messages(account, email, limit=20)"
    activate DB
    DB-->>Context: "Kontakt-Interaktionshistorie zurückgeben"
    deactivate DB

    opt "Lazy Profilaktualisierung (permissions.write_profiles=true)"
        Context->>Profile: "ensure_contact_profile(email, messages)"
        activate Profile
        Profile->>Profile: "Blacklist prüfen (Newsletter / No-Reply / System)"
        Profile->>Profile: "Stilevidenz & Grußformeln analysieren"
        Profile->>DB: "Profil im Cache persistieren / aktualisieren"
        Profile-->>Context: "Kontaktprofil-Metadaten zurückgeben"
        deactivate Profile
    end

    Context->>Context: "Nutzlast mit security.content_trust = 'untrusted_external' markieren"
    Context-->>CLI: "vollständiges Kontext-Dictionary übergeben"
    deactivate Context

    CLI-->>LLM: "strukturiertes JSON auf stdout ausgeben"
    deactivate CLI
```

---

## Sicherheitsmodell

`mail-connector` basiert auf einem kompromisslosen Zero-Trust- und Fail-Closed-Sicherheitsmodell für autonome Agenten:

| Invariante | Bereich | Garantie |
|---|---|---|
| `INV-MAIL-01` | **Read-Only IMAP** | IMAP-Ordner werden strikt im `EXAMINE`-Modus geöffnet. Der Connector kann keine Mails remote löschen, manipulieren oder verschieben. |
| `INV-MAIL-02` | **Nicht vertrauenswürdiger Inhalt** | Mailinhalte und Betreffzeilen gelten als nicht vertrauenswürdige externe Daten. Kontexte tragen `security.content_trust=untrusted_external`. |
| `INV-MAIL-03` | **Body-Gating** | `permissions.read_mail_bodies=false` lädt nur Header, bereinigt gecachte Bodies dauerhaft aus SQLite und sperrt Volltextsuche in Inhalten. |
| `INV-MAIL-04` | **Fail-Closed Link-Öffnung** | `open-link` verlangt `permissions.open_links=true` in der Konfiguration UND das explizite `--yes`-Flag. Die URL-Extraktion ruft nie das Web auf. |
| `INV-MAIL-05` | **Kein ausgehendes SMTP** | SMTP-Versand und direkte E-Mail-Übertragungen sind nicht implementiert. Die Entwurfserstellung erfolgt rein lokal. |
| `INV-MAIL-06` | **Lokale Speicherung** | Alle Cache-Dateien liegen in plattformspezifischen App-Verzeichnissen (`%LOCALAPPDATA%`, `~/Library/Application Support`, `$XDG_DATA_HOME`). |
| `INV-MAIL-07` | **Geheimnisschutz** | Lokale Zugangsdaten, SQLite-Datenbanken und Logs sind von Distributionsartefakten ausgeschlossen (`MANIFEST.in` & `.gitignore`). |
| `INV-MAIL-08` | **Strukturierte JSON-CLI** | Jeder Befehl und Fehlerfall erzeugt maschinenlesbares JSON auf stdout für eine zuverlässige Agenten-Integration. |

---

## Installation

Ein gebautes Wheel oder diese vertrauenswürdige Quellkopie nicht-editierbar
installieren:

```powershell
python -m pip install .
python -m pip install ".[keyring]"
```

---

## Schnellstart

```powershell
python -m mail_connector.cli init
python -m mail_connector.cli accounts list
python -m mail_connector.cli sync --account private --folder INBOX --limit 200
python -m mail_connector.cli search "Termin"
python -m mail_connector.cli context person@example.org --mode reply --thread-message-id "<message-id>"
```

<p align="center"><img src="assets/cli-session-preview.svg" width="100%" alt="mailc JSON-CLI-Sitzungsvorschau"></p>

Alle Befehle geben JSON auf stdout aus. Die alten `--json`-Schalter bleiben aus
Kompatibilitätsgründen erlaubt, sind aber nicht nötig. Ungültige CLI-Argumente
erzeugen ebenfalls einen strukturierten JSON-Fehler auf stdout.

---

## Links in reinen HTML-Mails

Verifizierungs- und Login-Mails sind oft reines `text/html` ohne `text/plain`-Alternative;
der Link steckt in einem `<a href>`-Button. `read` hängt standardmäßig ein `links`-Array
an (Umschalter `output.links_as_links` in der Config); `links` extrahiert sie eigenständig;
`open-link` öffnet einen Link erst nach ausdrücklicher Bestätigung:

```powershell
python -m mail_connector.cli links --account private --folder INBOX --uid 123
python -m mail_connector.cli open-link --account private --folder INBOX --uid 123 --nr 1
python -m mail_connector.cli open-link --account private --folder INBOX --uid 123 --nr 1 --yes
```

Das folgende Diagramm veranschaulicht den Fail-Closed-Verifikationsablauf:

```mermaid
sequenceDiagram
    autonumber
    actor Agent as "Agent / Nutzer"
    participant CLI as "CLI-Dispatcher (mailc)"
    participant Cache as "SQLite-Cache (body_html)"
    participant Links as "Link-Parser (links.py)"
    participant Browser as "System-Browser"

    Agent->>CLI: "links --account private --folder INBOX --uid 123"
    activate CLI
    CLI->>Cache: "gecachtes body_html abfragen"
    activate Cache
    Cache-->>CLI: "HTML-Inhalt zurueckgeben (lokal offline)"
    deactivate Cache
    CLI->>Links: "extract_links_from_html(body_html)"
    activate Links
    Links-->>CLI: "extrahierte Link-Eintraege [nr, text, url]"
    deactivate Links
    CLI-->>Agent: "JSON-Linkliste ausgeben (stdout, 0 Netzwerkzugriffe)"
    deactivate CLI

    Agent->>CLI: "open-link --uid 123 --nr 1"
    activate CLI
    CLI->>CLI: "Bestaetigung pruefen: fehlendes --yes Flag"
    CLI-->>Agent: "JSON 'confirmation_required' (Exit 3, Browser NICHT aufgerufen)"
    deactivate CLI

    Agent->>CLI: "open-link --uid 123 --nr 1 --yes"
    activate CLI
    CLI->>CLI: "Konfiguration pruefen: permissions.open_links == true"
    alt "permissions.open_links == false"
        CLI-->>Agent: "JSON-Fehler 'permissions.open_links is disabled' (Exit 1)"
    else "permissions.open_links == true"
        CLI->>Browser: "webbrowser.open(target_url)"
        CLI-->>Agent: "JSON 'opened' (stdout)"
    end
    deactivate CLI
```

`open-link` ist fail-closed wie `send_mail`/`delete_or_move_mail`: ohne
`permissions.open_links: true` in der Config kommt `permissions.open_links is
disabled`; selbst dann wird ohne `--yes` nur angezeigt, nicht geöffnet (JSON
`confirmation_required`, Exit-Code 3). Die Extraktion ruft nie selbst eine URL
ab, sondern liest nur das bereits gecachte `body_html` - geschützt durch
dieselbe `permissions.read_mail_bodies` wie jedes andere Body-Feld.

---

## Pfade und Passwörter

Windows nutzt `%LOCALAPPDATA%\LLMImapConnector`, macOS
`~/Library/Application Support/LLMImapConnector` und Linux die XDG-Verzeichnisse.
Der portable Platzhalter `%APP_DATA%` zeigt auf das jeweilige Datenverzeichnis.
Die accountspezifische `timeout_seconds` steht standardmäßig auf 30 und muss
zwischen 1 und 300 liegen.

Passwort-Auflösungsreihenfolge:

1. Umgebungsvariable aus `password_env`;
2. Optionaler Keyring-Eintrag des Betriebssystems (`keyring_service` + `keyring_user`);
3. Direktes `password`-Feld nur in einer privaten, ungetrackten Konfiguration.

Keyring-Einrichtung:

```powershell
python -m pip install ".[keyring]"
python -m keyring set LLMImapConnector private
```

---

## Kontext und Profile

`context <adresse>` lädt die jüngsten Nachrichten und bei Antworten den
optionalen Thread. Bei Antworten immer `--thread-message-id` übergeben;
Betreff-Matching kann separate Vorgänge zusammenwerfen. Das Ergebnis ist mit
`security.content_trust=untrusted_external` markiert.

Profile werden bei Schreib-/Antwortaufgaben lazily gebildet. Newsletter-,
No-Reply-, System- und konfigurierte Betreffmuster sind ausgeschlossen.
Bestehende Stilevidenz bleibt erhalten, wenn der Body-Zugriff deaktiviert ist
oder der aktuelle Kontext keine nutzbare Evidenz liefert.

---

## Ökosystem

`mail-connector` fungiert als Kernkomponente im lokalen KI-Ökosystem:

| Repository | Rolle | Integration |
|---|---|---|
| `13upto200/mail-connector` | **Mail Gateway** | Read-Only IMAP-Sync, FTS5-Cache, LLM-Kontext-Assembler |
| `open201miles/anonymizer` | **Datenschutz-Redaktion** | Lokale PII-Pseudonymisierung und Bereinigung von Mailkontexten |
| `open201miles/steuer-assistent` | **Steuerassistent** | Automatische Beleg- und Rechnungsextraktion aus gecachten Mails |
| `dev-bricks/clirec` | **CLI-Aufzeichnung** | Sitzungsaufzeichnung und deterministische Test-Assertions |

---

## Verifikation

```powershell
python -m pytest -q
python -m compileall -q mail_connector tests
ruff check mail_connector tests
ruff format --check mail_connector tests
```

Den geprüften Reifegrad und die verbleibenden externen Freigabeschritte
beschreibt [RELEASE_GATE.md](RELEASE_GATE.md).

---

## Lizenz

Dieses Projekt ist unter der [MIT-Lizenz](LICENSE) lizenziert.
