**Gültigkeitsvermerk:** Dieses frühe Dokument ist keine aktuelle
Sicherheitsanforderung. Der [Implementation Contract](../../implementation/first-offline-slice.md)
definiert für den begrenzten Slice Passwort plus TOTP, Argon2id, AES-256-GCM,
Backup-Passphrase, Consent und Capabilities. Zusätzliche Passwortkomplexitäts-
regeln, Credential-Manager-Integrationen und Passkeys sind damit nicht
freigegeben. Sprint 05 ist für weitere Sprintarbeit bedingt abgeschlossen;
offene IPC- und weitere Sicherheitsnachweise bleiben bestehen. Eine
Same-User-Isolation wird nicht zugesichert.

# Sprint 03 - Security & Identity

## Ziel

Aufbau eines belastbaren lokalen Authentifizierungsmodells.

---

# Epic 3.1 Passwortregeln

## Anforderungen

Mindestens:

- 14 Zeichen
- Großbuchstaben
- Kleinbuchstaben
- Zahlen
- Sonderzeichen

Nicht erlaubt:

- Passwort
- 12345678
- qwertz
- Benutzername

---

# Epic 3.2 Backup Passphrase

## Anforderungen

- Entropieprüfung
- Mindestlänge
- Wörterbuchprüfung

---

# Epic 3.3 Passwortmanager Integration

## Windows

Credential Manager

## macOS

Keychain

## Linux

Secret Service API

---

# Epic 3.4 Passkey Vorbereitung

## Architektur

- Microsoft
- Apple
- Google

## Deliverables

- RFC
- Datenmodell
- UI Mockup

Keine Produktivimplementierung.

---

# Tests

- Passwortvalidator
- Passphrasevalidator
- Credential Speicherung

---

# Sprint-Abnahme

- [ ] Passwortregeln aktiv
- [ ] Backup-Passphrase validiert
- [ ] Credential Store Integration
- [ ] Passkey RFC erstellt
