# Architektur

## Schichten

| Modul | Aufgabe |
|---|---|
| `mail_connector.cli` | JSON-freundliche Kommandozeile für LLMs und Menschen |
| `mail_connector.config` | Config laden, Defaults mergen, lokale Pfade bestimmen |
| `mail_connector.imap_client` | IMAP-Verbindung, Ordnerliste, Sync |
| `mail_connector.database` | SQLite+FTS5-Cache, Nachrichten, Threads, Profile |
| `mail_connector.links` | Link-Extraktion aus HTML-Bodies (Alt-Text-Fallback), manuelles Oeffnen |
| `mail_connector.profile` | Blacklist, Profilaufbau, Stil-/Beziehungs-Evidenz |
| `mail_connector.context` | Kontextpaket für neue Mails und Antworten |

## Datenfluss

```text
IMAP -> sync -> SQLite messages + FTS
                 |
                 +-> contact stream
                 +-> thread lookup
                 +-> profile ensure/update
                 +-> context JSON for mail writer
```

## Konfigurierbarer Antwortkontext

`context_fetch.on_send.enabled` und `context_fetch.on_reply.enabled` entscheiden, ob beim Schreiben oder Antworten automatisch Mailhistorie geladen wird.

Bei Antworten wird zuerst ein Thread gesucht, wenn `--thread-message-id` oder `--thread-subject` übergeben wird. Zusätzlich werden die letzten Kontaktmails geladen. So kann ein Mail-Writer nicht nur den letzten Prompt, sondern den tatsächlichen Verlauf berücksichtigen.

## Profil-Lifecycle

Profile werden lazy erstellt:

1. LLM/User fordert eine Mailaufgabe an.
2. CLI-Befehl `context <kontakt> --mode new|reply` läuft.
3. Blacklist wird geprüft.
4. Letzte Nachrichten und optional Thread werden geladen.
5. Profil wird erstellt oder aktualisiert, sofern `update_profile` aktiv ist.
6. Kontext und Profil werden als JSON ausgegeben.

Newsletter, No-Reply- und Systemsender bekommen kein Profil.

