# CHANGELOG

## [Unreleased] - 2026-11-03

- Discoverability, Design & Visual Architecture (Pfad B):
  - PEP 621 Entdeckbarkeit: `keywords`-Katalog in `pyproject.toml` (`imap`, `email`, `sqlite`, `fts5`, `llm`, `ai-agents`, `local-first`, `json-cli`, `zero-trust`, `privacy`) für PyPI und GitHub Search Indexierung hinzugefügt.
  - Vektorgrafik-Vorschau: Interaktive, hochauflösende Terminal-Sitzungsvorschau `assets/cli-session-preview.svg` mit Dark-Mode Syntax-Highlighting für `mailc sync` und `mailc context` (inkl. `security.content_trust="untrusted_external"`) in beiden READMEs (EN/DE) integriert.
  - Fail-Closed Sicherheitsvisualisierung: Dediziertes zweites Mermaid-Sequenzdiagramm (`sequenceDiagram`) zur Veranschaulichung der sicheren HTML-Link-Extraktion und der zweistufigen Browser-Gating-Sicherheitsbarriere (`permissions.open_links` und `--yes` Flag) in beiden READMEs (EN/DE) kodifiziert.
  - Dokumentations-Präzisierung: Versionszeile in beiden READMEs auf den aktuellen Release-Zweig `0.1.2` synchronisiert; Mermaid-Syntax mit 100% sauberer Kanten- und Nachrichten-Quotierung validiert (`lint_mermaid.py`: 0 Warnungen).
  - Vertragstests: `tests/test_metadata.py` um Validierungen für Keywords, SVG-Preview-Asset und Sequenzdiagramme erweitert.

## 0.1.2 - 2026-09-18

- CI-Workflow Automation & Härtung:
  - `.github/workflows/ci.yml` für Python 3.10-3.14 mit `timeout-minutes: 15`, `concurrency: cancel-in-progress`, `ruff check .`, `pytest -ra -v` und `compileall` etabliert.
  - `.github/workflows/stale.yml` mit `timeout-minutes: 10`, `concurrency` und `actions/stale@v9` hinzugefügt.
  - `.github/workflows/welcome.yml` mit `timeout-minutes: 5`, `concurrency` und `actions/first-interaction@v3` hinzugefügt.
- Multi-Host Cloud-Sync & Gitignore-Härtung:
  - `.gitignore` um Sync-Konfliktmuster (`*-conflict-*`, `* (kopie)*`, `*conflicted copy*`), Locks (`LOCK*`, `LOCK.permissions.json`, `uv.lock`), SQLite-Sidecars (`*.db-wal`, `*.sqlite-shm`) und Test-Caches (`.hypothesis/`, `.nyc_output/`) erweitert.
- PEP 621 Metadaten & Konfiguration:
  - `pyproject.toml` um `license-files = ["LICENSE", "THIRD_PARTY_LICENSES.md"]`, vollständige PEP 621 Projekt-URLs (`Documentation`, `Security`, `Organization`, `Third-Party Licenses`, `LLM Ready`), Python 3.13/3.14 Classifiers sowie gehärtete pytest/ruff Optionen erweitert.
- Drittanbieter-Lizenzinventar & SBOM:
  - `THIRD_PARTY_LICENSES.md` mit 100% Python-Standardbibliothek-Laufzeit-Audit (`dependencies = []`), Zero-Copyleft-Garantie, `RunAsInvoker` unprivilegiertem User Mode und Invarianten-Matrix (`INV-MAIL-01..08`, `INV-LOCAL-01..10`) neu erstellt.
- Sicherheitsrichtlinie:
  - `SECURITY.md` zweisprachig (DE/EN) mit 48h Erstreaktions- und 5-Werktage-Triage-SLA, GitHub Private Vulnerability Reporting und Vertrauensgrenzen gehärtet.
- Manifest & Release-Dokumente:
  - `MANIFEST.in` um `include THIRD_PARTY_LICENSES.md` und `exclude LOCK*` synchronisiert.
- Version 0.1.2 Harmonization:
  - Versionsnummer in `mail_connector/__init__.py`, `pyproject.toml` und `llms.txt` harmonisiert.
- Vertragstests:
  - `tests/test_repository_hygiene.py` und `tests/test_metadata.py` um umfassende Prüfungen für CI-Workflows, Gitignore-Multi-Host-Regeln, PEP 621 URLs, SPDX-Lizenzen, Security-SLA und Versionskonsistenz ausgebaut.

## 0.1.1 - 2026-09-10

- Discoverability & Design (Pfad B):
  - Zweisprachige README-Architektur (`README.md` & `README_de.md`) mit synchronisierten Shields.io-Badges (Python 3.10+, MIT, Tests 63 passed, CLI JSON, Read-Only IMAP, SQLite FTS5, Security untrusted_external, llms.txt, 13upto200) und 11-Punkte-Schnellnavigation.
  - Interaktives Architektur- und Datenfluss-Diagramm (`flowchart TD`) und Interaktions-Sequenzdiagramm (`sequenceDiagram`) für LLM-Antwortkontext und Profil-Lifecycle unter strikter Einhaltung von `HOOK-BANNER-ASSET-01` (gequotete Labels, `lint_mermaid.py` validiert).
  - 8 Governance- & Sicherheits-Invarianten (`INV-MAIL-01` bis `INV-MAIL-08`) in beiden Sprachfassungen kodifiziert.
  - PEP 621 Projekt-URLs (`Homepage`, `Repository`, `Issues`, `Changelog`, `Organization`) in `pyproject.toml` ergänzt.
  - Maschinenlesbare Übersicht `llms.txt` für autonome KI-Agenten ergänzt und in `MANIFEST.in` aufgenommen.
  - Ökosystem-Synergiematrix (`anonymizer`, `steuer-assistent`, `clirec`) dokumentiert.
  - Automatisierte Vertragstests in `tests/test_metadata.py` zur dauerhaften Absicherung von Metadaten, Badges, Links und Mermaid-Syntax implementiert.

## Unreleased - 2026-08-30

- Link-Extraktion aus HTML-only-Mails ergänzt: neues Modul `mail_connector.links`
  (stdlib `html.parser`, Alt-Text-Fallback für Bild-Buttons), CLI-Befehle
  `links` und `open-link`, `read` hängt bei aktivem `output.links_as_links`
  (Default an) automatisch eine `links`-Liste an. `open-link` ist fail-closed
  hinter dem neuen `permissions.open_links` (Default aus) und verlangt
  zusätzlich `--yes`; ohne beides wird nie etwas geöffnet.

## 0.1.1 - 2026-07-16

- Body-Permissions auf IMAP-Abruf, Speicherung, Ausgabe und Metadatensuche
  durchgesetzt; bestehende Bodies werden beim Downgrade dauerhaft entfernt.
- UID-/UIDVALIDITY-, Retry-, Expunge-, Flag-, Thread- und Kontaktgrenzen gehärtet.
- Profilclaims, Subject-Blacklist, CLI-JSON-Fehler und Konfigvalidierung korrigiert.
- Plattform-native Pfade, Timeouts und Modified-UTF-7-Ordner-Roundtrip ergänzt.
- Konfigurations-Tempdateien werden schon vor dem atomaren Replace privat
  angelegt und gehärtet.
- Zweisprachige Doku, MIT-Lizenz, Security-Policy, Release-Gate und erweiterte
  Regressionstests ergänzt.

## Unreleased - 2026-06-28

- Security-Hygiene: projektlokale `.gitignore` für lokale Mail-Konfigurationen, Secrets, SQLite-Maildaten, Mail-Exporte, Logs und Backup-Artefakte ergänzt und per Regressionstest abgesichert.

## Unreleased - 2026-06-26

- README um eine komfortable Keyring-Einrichtung ergänzt: Passwortquellen-Reihenfolge, Installation der optionalen `keyring`-Abhängigkeit, Speichern im Windows Credential Manager und sicherer Sync-Smoke ohne Klartextpasswort im Repository.

## 0.1.0 - 2026-06-19

- Neues DEV-Projekt angelegt.
- SQLite+FTS5-Mailcache implementiert.
- IMAP-Sync und JSON-CLI implementiert.
- Kontaktprofile mit Lazy-Erstellung, Kategoriequelle und Evidenzgrad implementiert.
- Kontextabruf für Antworten: letzte Kontaktmails plus optionaler Threadverlauf.
- Blacklist gegen Newsletter/No-Reply/Systemsender ergänzt.
- Projektstatus, Registry-Eintrag und Check-Log ergänzt.
