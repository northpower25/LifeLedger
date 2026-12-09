# Backup & Restore Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: Platform Core + VitaFabric

Last Updated: YYYY-MM-DD

## Sprint 02 Erweiterung

**Ergänzende Owner-Entscheidung:** Importierte Dokumente sollen als separate,
verschlüsselte Blobs gespeichert und durch die Datenbank referenziert werden.
Ein Backup muss Datenbank und alle zugehörigen Blobs gemeinsam sichern und
nach Integritäts- und Vollständigkeitsprüfung wiederherstellen. Zielgrößen sind
100 MiB pro Dokument und 10 GiB pro Backup. Der neue dateibasierte
Backup-v3-Pfad sichert Datenbank und Blobs; der frühere JSON-/Base64-Pfad
ist für Blob-Dokumente gesperrt. Die vollständige Windows-Abnahme,
Stromausfalltests und ein tatsächlicher 10-GiB-Test stehen noch aus.

Der First-Slice-Backupumfang oben ist historisch auf drei Ressourcen begrenzt.
Schema v2 ergänzt `Coverage`; neue v2-Backups müssen diese Ressource,
Consent/Capability-Zustand, Audit und Outbox einschließen. Alte synthetische
Schema-v1-Testbackups sind nicht produktionsrelevant und werden nicht migriert
oder wiederhergestellt. Ein v1-Backup ist sichtbar als inkompatibel
abzuweisen. Es gibt keine automatische Retention oder physische
Ressourcenlöschung.

## Sprint 03 Recovery Decision

Am 2026-12-02 hat der Projekteigentümer zwei getrennte Recovery-Ziele
festgelegt:

- **Authentication Recovery:** Recovery-Codes zur Wiederherstellung des
  Anmeldezugangs nach Verlust des TOTP-Geräts. Diese Codes sind kein
  Datenentschlüsselungs- oder Backup-Credential und dürfen nicht alle Faktoren
  deaktivieren oder ohne Eigentumsnachweis Zugang gewähren. Es werden zehn
  einmalig nutzbare Codes erzeugt und als Hash gespeichert; sie sind
  widerrufbar, rotierbar und auditierbar.
- **Data Recovery:** Ein Backup Recovery Secret für verschlüsselte Daten nach
  Geräteverlust oder Anwendungsneuinstallation. Die Wiederherstellung darf
  nicht ausschließlich vom ursprünglichen TPM oder Windows Hello abhängen.
  Sie setzt ein intaktes, zugängliches Backup und das zugehörige Secret
  voraus; nach dem letzten Backup entstandene Änderungen sind nicht enthalten.
  Die vorhandene Backup-Passphrase bleibt erhalten; sowohl sie als auch das
  zusätzliche Backup Recovery Secret können zum Entschlüsseln von Backups
  verwendet werden. Das Recovery Secret ist kein Login und darf keine Session
  oder Benutzeridentität erzeugen. Nach dem Entschlüsseln müssen neue
  Authentifizierungs-Credentials und TOTP registriert werden; erst ein
  anschließender normaler Login erstellt eine Session.

  Die Mindestlänge der Backup-Passphrase wird für Sprint 03 auf 14 Zeichen
  vereinheitlicht und im aktuellen Sprint-03-Arbeitsstand umgesetzt. Eine
  Legacy-Migration für inkompatible synthetische Backups ist nicht vorgesehen.

Ein einzelner DEK schützt alle geschützten Daten einschließlich Backups und
wird über passwortbasierte Ableitung, Backup Recovery Secret und
optional TPM/Windows Hello geschützt. Die genaue Schlüsselhierarchie,
Envelope-Form, Secret-Erzeugung und -Rotation, Eigentumsnachweis,
Backup-Wrapper und Absturzverhalten sind technische Entwurfsaufgaben.
Authentication Recovery-Codes bleiben von beiden Data-Recovery-Credentials
getrennt. Ein erfolgreicher DEK-Unwrap beweist weder Anmeldung noch
Session-Berechtigung.

Die Zielarchitektur führt TOTP-Seeds, Recovery-Code-Verifikatoren und
Authenticator-Metadaten in einem getrennt geschützten Identity Store. Der
Wiederherstellungsablauf muss neue Zugangsdaten registrieren und darf einen
älteren TOTP-Replay-Stand nicht unbemerkt als aktuellen Zustand aktivieren.
Die bisherige Backup-Implementierung verwendet noch die Owner-/TOTP-Daten
aus der Gesundheitsdatenbank und ist nicht auf den neuen Store umgestellt.

**Owner-Entscheidung vom 03.12.2026:** Ein verschlüsseltes Backup darf
verschlüsselte DEK-Wrapper für die Backup-Passphrase und für das Backup
Recovery Secret enthalten. Nicht zulässig sind Klartext-DEK, Passwörter,
Recovery Secret, TOTP-Secrets oder Windows Hello-Secrets im Backup.
Die Wrapper müssen unabhängig nutzbar und kryptografisch an Format und
Backupgeneration gebunden sein. Konkrete KDF-/Wrapperparameter,
Integritätsbindung, Rotation, Limits und crash-sichere Erneuerung sind
technische Sprint-02.5-/Sprint-03-Arbeit und vor dem Einsatz zu spezifizieren
und zu testen.

**Ergänzende Owner-Entscheidung:** Das Backup Recovery Secret ist dauerhaft
pro Profil statt pro Backup. Es muss getrennt von den Backups sicher
aufbewahrt werden: Wer ein Backup und das zugehörige Secret besitzt, kann
dessen Daten entschlüsseln. Bei Verlust des Secrets bleibt die Wiederherstellung
mit der jeweiligen Backup-Passphrase möglich. Bei einer späteren Rotation
können bereits erstellte Backups nicht nachträglich geschützt werden; deren
alte Secrets bleiben für deren Recovery erforderlich. Erzeugung, Anzeige,
Rotation und Recovery mit neuer Credential- und TOTP-Registrierung sind noch
nicht implementiert oder abgenommen.

Sprint 03 verlangt vollständige Verschlüsselung lokaler Datenbestände im
Ruhezustand, einschließlich Datenbank, WAL, SHM, temporärer Dateien, Backups
und Dokumentenspeicher. Der First Offline Slice verschlüsselt Payloads, lässt
aber SQLite-Metadaten sichtbar und erfüllt das neue Ziel nicht. Die konkrete
Umsetzung und der Nachweis für Journale, Backup-Snapshots, Absturzpfade und
betriebssystemseitig erzeugte Artefakte sind noch zu spezifizieren.
Same-User-Isolation ist ausdrücklich nicht zugesichert.

Für inkompatible synthetische Installationen und Backups werden keine
Migrationspfade entwickelt; sie dürfen ausdrücklich verworfen und neu
initialisiert werden. `schema_version`, `identity_version`, `crypto_version`
und `backup_format_version` werden im Clientzustand geführt und strikt
validiert. Sie dienen als Grundlage für eine spätere, ausdrücklich freizugebende
Produktivmigration; eine solche Migration ist nicht Teil von Sprint 03.

Für den Backup-Restore gilt als Sprint-03-Abnahmeziel ≤ 30 Sekunden mit einem
synthetischen Testdatensatz. Datensatz, Testhardware, Messgrenzen und Verfahren
müssen vor der Abnahme dokumentiert werden; das ältere allgemeine 60-Sekunden-
Ziel unten ist für diese Sprint-03-Abnahme nicht maßgeblich.

---

# Purpose

This contract defines:

- Backup creation
- Backup encryption
- Backup validation
- Backup restoration
- Disaster recovery
- Recovery verification

A backup is considered successful only if:

```text
Restore works successfully
```

Backup creation alone is insufficient. Restore capability is mandatory. 

---

# Scope

Applies to:

- LifeLedger
- VitaFabric
- Desktop Client
- Future Mobile Clients
- Future Sync Systems
- Future Cloud Scenarios

---

# Design Principles

## Local First

Backups must work without cloud services.

Required:

```text
Offline Backup
Offline Restore
```

Cloud services are optional. 

---

## Encryption First

Backups must never exist unencrypted.

Forbidden:

```text
Plaintext ZIP
Plaintext SQLite
Plaintext JSON Export
```

Required:

```text
Encrypted Backup Package
```

---

## Recovery First

The platform must assume:

```text
Device Lost
Disk Failure
Corrupt Database
User Error
```

Recovery is a primary capability.

---

# Backup Ownership

Business Owner

Profile Owner

Technical Owner

Platform Core

Data Owner

VitaFabric

---

# Backup Scope

## Included Resources

Patient

DocumentReference

MedicationStatement

Audit References

Consent References

Provenance Metadata

Settings

Application Settings

---

## Excluded Resources

Runtime Caches

Temporary Files

Session Tokens

Authentication Sessions

Dead Runtime State

---

# Backup Structure

Logical Structure

```text
backup.llb
│
├── metadata.json
├── vitafabric.enc
├── documents.enc
├── settings.enc
├── checksums.json
└── manifest.json
```

---

# Backup Metadata

Required Fields

```json
{
  "backup_version": "1.0",
  "created_at": "",
  "schema_version": "",
  "resource_count": 0,
  "hash_algorithm": "SHA256"
}
```

---

# Encryption Requirements

## Algorithm

AES-256-GCM

Required.

---

## Key Derivation

Argon2id

Required.

---

## Backup Passphrase

Required.

Must never be stored inside backup.

Must never be recoverable from backup.

Security requirements derive from platform security objectives. 【1-fdec83】

---

# Backup Passphrase Rules

Minimum:

```text
14 characters
```

Hinweis: Der ursprüngliche First Slice akzeptierte 12 Zeichen; der aktuelle
Sprint-03-Arbeitsstand verlangt mindestens 14 Zeichen.

Recommended:

```text
20+ characters
```

---

Must not contain:

```text
username
patient name
email
```

---

# Integrity Verification

Every backup must contain:

```text
SHA256 checksums
```

Verification required:

Before Restore

---

Restore must stop if:

```text
Hash mismatch
Corrupt archive
Missing file
```

---

# Backup Versions

Backup Version

```text
backup_version
```

Schema Version

```text
schema_version
```

Contract Version

```text
contract_version
```

All required.

---

# Compatibility Rules

Restore supported for:

```text
same version

older backup
→ newer software
```

---

Not guaranteed:

```text
newer backup
→ older software
```

---

# Restore Workflow

## Step 1

Open Backup

---

## Step 2

Verify Manifest

---

## Step 3

Verify Checksums

---

## Step 4

Verify Encryption

---

## Step 5

Decrypt

---

## Step 6

Verify Data Contract

---

## Step 7

Restore Resources

---

## Step 8

Run Consistency Validation

---

## Step 9

Generate Restore Audit Event

---

# Restore Validation Rules

Patient references valid

Document references valid

Medication references valid

Timeline rebuild successful

Provenance preserved

Audit references preserved

---

Restore rejected if any critical validation fails.

---

# Recovery Scenarios

## Supported

User Migration

New Device

Disk Failure

Database Corruption

Application Reinstallation

System Rebuild

---

## Unsupported

Unknown Backup Format

Unknown Encryption Format

Unrecoverable Corruption

Missing Passphrase

Sprint 03 also permits the Backup Recovery Secret instead of the passphrase
for backup decryption. Recovery remains impossible without an intact backup
and a valid supported Data Recovery credential.

---

# Audit Requirements

Mandatory Events

```text
BACKUP_CREATED
BACKUP_VERIFIED
BACKUP_FAILED

RESTORE_STARTED
RESTORE_COMPLETED
RESTORE_FAILED
```

---

Audit Entry

```text
timestamp
user
event
result
backup_version
```

No patient content allowed.

---

# Consent Requirements

Restore process requires:

```text
Authenticated User
```

For Sprint 03 device-loss Data Recovery, importing and decrypting a backup
with a valid Data Recovery credential is an explicitly scoped exception to
the authenticated restore flow. It does not create a session or authorize
health-data access: new credentials and TOTP must be registered for the
recovered User ID, followed by a normal
login. Existing authenticated restore
and replacement permissions are not relaxed.

Restore does NOT automatically grant:

```text
Consent
Capabilities
Access Permissions
```

Identity rules remain enforced after restore. 

---

# Event Bus Integration

Publish

```text
BACKUP_CREATED
BACKUP_FAILED

RESTORE_STARTED
RESTORE_COMPLETED
RESTORE_FAILED
```

Events must follow platform event contracts. 

---

# Storage Provider Rules

Future storage adapters:

```text
SQLite
PostgreSQL
Nextcloud
OneDrive
S3
```

must only ever receive:

```text
encrypted data objects
encrypted backup objects
minimum synchronization/version metadata
```

Adapters must never receive:

```text
plaintext health data
decryption keys
```

Data and backup objects use AES-256-GCM. VitaFabric encrypts objects before
handing them to a storage adapter. Storage is not the source of truth;
authorized, decrypt-capable clients are equal data authors and own the
intelligible data. Cloud administrators must not be able to decrypt stored
content. Timestamps and object sizes may be exposed only where required for
synchronization or versioning; device identifiers remain opaque and
pseudonymous.

Storage or server upgrades never migrate user data. A compatible client may
migrate data only after it has successfully decrypted that data. Such
migration rules do not imply a Sprint-03 legacy-data migration; incompatible
synthetic test installations may still be explicitly discarded under the
Sprint-03 rule.

The versioned backup envelope and client migration rollback requirements are
normative in
[`client_owned_encrypted_storage_v1.md`](../storage/client_owned_encrypted_storage_v1.md)
and
[`client_migration_contract_v1.md`](../storage/client_migration_contract_v1.md).

---

# Zero Knowledge Preparation

Future sync support must assume:

```text
provider has encrypted data objects and minimized sync/version metadata
provider has no keys
provider cannot decrypt data
```

Not required for V1.

Reserved for future.



---

# Synthetic Test Dataset

Minimum Fixture

```text
10 Patients

20 Documents

20 Medication Statements
```

Synthetic only.

No real health data.

---

# Mandatory Positive Tests

Create Backup

Validate Backup

Restore Backup

Restore To New Device

Restore After Reinstall

Restore Timeline

Restore Documents

Restore Medications

---

# Mandatory Negative Tests

Wrong Passphrase

Corrupt Archive

Missing File

Modified Checksum

Modified Manifest

Unsupported Version

Interrupted Restore

---

# Disaster Recovery Tests

Must Test

```text
Deleted Database

Deleted Application

Deleted User Profile

Device Migration
```

---

# Performance Targets

Backup

```text
<60 seconds
```

for default test dataset.

Restore

```text
<60 seconds
```

for default test dataset.

---

# Security Requirements

Required

```text
AES-256-GCM

Argon2id

Hash Validation

Integrity Checks

Audit Logging
```

Forbidden

```text
Plaintext Backup

Shared Encryption Keys

Hardcoded Secrets

Silent Restore Failures
```

---

# Definition Of Done

Backup & Restore implementation is compliant when:

- Backup works offline
- Restore works offline
- Encryption works
- Argon2id works
- Validation works
- Integrity verification works
- Audit works
- Synthetic recovery tests pass
- New-device migration succeeds
- Corruption detection succeeds
