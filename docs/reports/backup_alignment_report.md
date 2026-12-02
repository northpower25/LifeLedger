# Backup Alignment Report

**Historische Einordnung:** Die Sprint-03-Entscheidung vom 02.12.2026
vereinheitlicht die Mindestlänge der Backup-Passphrase auf 14 Zeichen und
verlangt für inkompatible synthetische Altbestände keine Migration. Die
nachstehende Empfehlung für 12 Zeichen und Legacy-Migration ist überholt.
Der aktuelle Sprint-03-Arbeitsstand setzt 14 Zeichen um. Maßgeblich sind der aktuelle
[Backup-Vertrag](../../specifications/contracts/contract_backup_restore_v1.md)
und die [Sprint-03-Spezifikation](../../specifications/security/identity-authentication-sprint03.md).

## Quellen

- `specifications/contracts/contract_backup_restore_v1.md`
- `docs/implementation/first-offline-slice.md`
- FastAPI-/VitaFabric-Implementierung
- OpenAPI

## Bewertung

| Area | Contract | Slice/Implementation | Bewertung |
|---|---|---|---|
| Passphrase | 14 Zeichen | 12 Zeichen Minimum | CONFLICT |
| Encryption | AES-256-GCM | AES-256-GCM | MATCH |
| KDF | Argon2id | Argon2id, feste Parameter | MATCH |
| Package | metadata/checksums/manifest | verschlüsseltes SQLite-Image in Envelope | CONFLICT |
| Integrity | SHA-256 Checksums | GCM Authentication + innerer SQLite integrity_check | PARTIAL |
| Version | backup/schema/contract | Envelope-Version und Schema-Version | PARTIAL |
| Restore | authenticated | Legacy Restore authorized; Startscreen recovery no session | CONFLICT, aber dokumentiert |
| Recovery | not specified consistently | empty database only | Slice-konform |
| Replace | authenticated | password + fresh TOTP | MATCH |
| Cross-Owner | no explicit contract | explicit replace flow | Slice-Extension |

## Passphrase

Für V1 gilt 12 Zeichen in der Implementierung und Slice-Spezifikation.
Der 14-Zeichen-Wert ist ein nicht implementierter Alt-Contract. Der neue
Slice-Contract soll 12 als Release-Mindestwert festhalten. Eine spätere
Verschärfung benötigt Migration, UX-Warnung und Kompatibilitätsentscheidung.

## Manifest

Das derzeitige Format enthält keine sichtbaren `backup_version`,
`resource_count`, `contract_version` oder SHA-256 Manifestfelder. Stattdessen
werden verschlüsseltes Ciphertext und JSON-KDF-/Cipher-Parameter geführt.
Das ist für V1 ein bewusstes Lagerformat. Ein Plattformformat benötigt eine
kompatible, versionierte Migration.

## Encryption

AES-256-GCM ist konsistent. Risiken bleiben:

- Passphrase-Mindestwert
- Argon2-Parameter auf langsamen Geräten
- 64-MiB-Rohdatenlimit
- 10-MiB-Dokumente erhöhen Peak-Memory
- wiederhergestellte Daten werden vollständig in Memory geprüft

## Integrity

GCM ist ein Authentizitätsnachweis, ersetzt aber kein separates
Resource-Referenz-/Provenienz-Validierungsmodell. Restore prüft SQLite,
Foreign Keys und Schema. FHIR-Ressourcen werden nicht in allen Fällen durch
den vollständigen HL7 Validator geprüft.

## Restore-/Recovery-Flow

- Legacy same-owner restore ist token-geschützt
- Startscreen recovery ist für empty database
- cross-owner replace benötigt Passwort und TOTP
- Restore invalidiert Sessions
- kein Audit-Event für recovery, wenn der alte data key nicht verfügbar ist

## Empfehlung

P0: Slice-Format einfrieren und Version 1 als dokumentiertes V1-Format kennzeichnen.
P1: Manifest-/Resource-Count-Felder innerhalb eines neuen V2-Formats ergänzen
und ältere Backups migrieren.
