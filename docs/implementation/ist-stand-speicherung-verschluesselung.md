# Implementierter IST-Stand: Datenspeicherung und Verschlüsselung

Stand: 2026-12-20

Codebasis: Commit
`09c65c3a88a30924a990571317997f622f5be816`

## Zweck

Dieses Dokument beschreibt die vorhandenen lokalen Speicherorte,
Kryptoverfahren, Schlüsselableitungen, Formate, Backup-/Restore-Pfade und
deren Grenzen. Es ersetzt keine unabhängige Security-Prüfung.

Primärquellen:

- [`backend/lifeledger/crypto.py`](../../backend/lifeledger/crypto.py)
- [`backend/lifeledger/database.py`](../../backend/lifeledger/database.py)
- [`backend/lifeledger/schema.sql`](../../backend/lifeledger/schema.sql)
- [`backend/lifeledger/document_blobs.py`](../../backend/lifeledger/document_blobs.py)
- [`backend/lifeledger/streaming_backup.py`](../../backend/lifeledger/streaming_backup.py)
- [`backend/lifeledger/identity_store.py`](../../backend/lifeledger/identity_store.py)
- [`backend/lifeledger/windows_key_wrapper.py`](../../backend/lifeledger/windows_key_wrapper.py)
- [`specifications/storage/sqlite_database_encryption_gate_v1.md`](../../specifications/storage/sqlite_database_encryption_gate_v1.md)

## Speicherorte

| Speicher | Inhalt | Schutz |
| --- | --- | --- |
| SQLCipher-Datenbank | Schema, Owner, verschlüsselte Ressourcen, Consent, Capabilities, Audit, Outbox und Synczustand | SQLCipher mit 256-Bit-DEK; zusätzlich AES-256-GCM für viele Payloads |
| `.bootstrap.json` | Owner-ID, KDF-Metadaten, DEK-Wrapper und Formatmarker | Dateiformat unkritischer Metadaten, Wrapper mit AES-256-GCM |
| Dokument-Blobs | Dokumentinhalt | eigene streamende AES-256-GCM-Dateiformate |
| IdentityStore | TOTP-/Passkey-/Windows-Hello-Zustand | Windows-DPAPI, owner-gebundene Entropie, atomarer Schreibpfad |
| Marmot-Home | Marmot/MLS-Konto- und Gruppenzustand | MDK-Speicher; `nsec` über Plattform-Keychain |
| lokale Diagnose-/Logdatei | redigierte Diagnosedaten, standardmäßig aus | lokale Datei; keine Payloads oder Secrets vorgesehen |
| Backupdatei | SQLCipher-DB und referenzierte Blobs | AES-256-GCM-Container mit Argon2id-Wrapper |

Die NOSTR-`nsec` gehört nicht in die LifeLedger-DB oder in LifeLedger-Backups.
Der Python-Synczustand dagegen liegt in der verschlüsselten lokalen
SQLCipher-Datenbank.

## Schlüsselhierarchie

Der aktuelle lokale Datenpfad besitzt einen gemeinsamen 256-Bit-Datenschlüssel
(DEK) für SQLCipher, Anwendungsobjekte und lokale Dokumentableitungen. Eine
Trennung in unabhängige Domain-Keys für Health, Messenger, Vault oder Connect
ist nicht implementiert.

```text
Passwort / Recovery-Credential
          |
      Argon2id
          v
   AES-GCM-Wrapper
          |
          v
      256-Bit-DEK
       /        \
 SQLCipher   AES-GCM-Objekt-/Blob-Payloads
```

Weitere unabhängige Schlüssel:

- pro Dokumenttransfer ein frischer 256-Bit-AES-Schlüssel;
- pro Marmot-Account MDK/MLS-eigene NOSTR- und Gruppenschlüssel;
- pro lokale Ed25519-Geräte-Epoch ein LifeLedger-Enrollment-Schlüssel;
- pro Windows-DEK-Umschlag optional ein eigener 256-Bit-Wrapping-Key unter
  DPAPI;
- pro Backupcontainer ein aus DEK und Backup-ID abgeleiteter AES-GCM-Schlüssel.

## Argon2id und DEK-Wrapper

`crypto.py` definiert:

- Typ: Argon2id;
- Zeitkosten: 3;
- Speicher: 65.536 KiB;
- Parallelität: 1;
- 32 Byte Ausgabe;
- 16 Byte Salt.

Der 256-Bit-DEK wird mit AES-256-GCM umhüllt. Der Wrapper enthält 12 Byte
Nonce, 32 Byte Ciphertext und 16 Byte Tag, insgesamt 60 Byte. Als AAD dient
`owner-key:<owner_id>`.

Das externe Bootstrap speichert Formatversion 2, Owner-ID, KDF-/Cipher-,
Identity- und Backupmarker, Salt und Wrapper. Ein optionaler zusätzlicher
Passwortwrapper kann parallel gespeichert werden. Der Inhalt wird atomar über
eine temporäre Datei mit `fsync` und `os.replace` veröffentlicht; unter Unix
wird die Datei auf `0600` gesetzt.

## SQLCipher

Die Öffnung akzeptiert ausschließlich die gepinnte SQLCipher-Version
`4.17.0 community` und prüft `cipher_status = 1`. `PRAGMA key` wird mit dem
32-Byte-DEK als Hex übergeben. Es werden erzwungen:

- `temp_store = MEMORY`;
- `foreign_keys = ON`;
- `busy_timeout = 10000`;
- ein Build mit geeignetem `TEMP_STORE`-Compile-Optionstatus.

Klartextdateien mit `SQLite format 3`-Header werden als Legacy-Fehler
abgewiesen. Eine vorhandene, aber schemalose oder nicht unterstützte
verschlüsselte DB wird ebenfalls nicht geöffnet.

Der Storage-Gate dokumentiert die SQLCipher-Seitenverschlüsselung mit
AES-256-CBC und HMAC-SHA512. Diese SQLCipher-interne Verschlüsselung ist von
der Anwendungsverschlüsselung der einzelnen Payloads zu unterscheiden.

## Datenbankschema und Payloads

Das ausführbare Schema enthält unter anderem:

- `identity_owner`;
- `patients`;
- `document_references`;
- `medication_statements`;
- `consent`;
- `capability_grants`;
- `audit`;
- `event_outbox`;
- nachfolgend dynamisch ergänzte Sync-, Causal-, Coverage- und
  Managementtabellen.

Ressourcen-, Consent-, Capability-, Audit- und Outbox-Payloads werden in BLOBs
und an zahlreichen Stellen zusätzlich mit AES-256-GCM verschlüsselt.
Beziehungs- und Auswahlfelder wie Owner-ID, Ressource-ID, Patient-ID, Zeit und
Status bleiben im SQLCipher-Schema als strukturierte Felder vorhanden.

AAD ist domänenspezifisch, beispielsweise aus Tabellenname und Datensatz-ID
gebildet. Dadurch kann ein gültiger Ciphertext nicht unbeachtet zwischen
unterschiedlichen Datensätzen oder Tabellen verschoben werden.

## Objekt-Envelope

`seal_object_envelope`/`open_object_envelope` unterstützen
`lifeledger-object-envelope` Version 1:

- AES-256-GCM;
- zufällige 12-Byte-Nonce;
- 16-Byte-GCM-Tag;
- Base64-kodierte Nonce und Ciphertext;
- AAD mit `object_id`, `object_type`, `object_version` und `key_version`;
- kanonische AAD aus sortiertem, kompaktem UTF-8-JSON.

Der Helper erzeugt ein valides Format, besitzt aber selbst keine globale
Nonce-Wiederverwendungsstatistik oder Key-Lifecycle-Zustandsmaschine.

## Lokale Dokumentblobs

Lokale Dokumente bis 100 MiB werden separat von der SQLCipher-DB gespeichert.
Jeder Blob hat:

- Magic `LLDOCBLB`;
- Formatversion 1;
- UUID und ursprüngliche Länge im Header;
- zufällige 12-Byte-Nonce;
- abgeleiteten 256-Bit-Schlüssel;
- AES-256-GCM-Stream;
- 16-Byte-Tag;
- SHA-256 in den zugehörigen Dokumentmetadaten.

Die Ableitung lautet HKDF-SHA256, 32 Byte, Salt = UUID-Bytes, Info
`LifeLedger local document blob v1`. Der vollständige Header wird als AAD
verwendet. Schreiben erfolgt blockweise in 1-MiB-Schritten, exklusiv und als
Modus `0600`. Eine unvollständige Datei wird entfernt.

Beim Lesen wird vor Rückgabe des vollständigen Inhalts der GCM-Tag verifiziert.
Für Backupprüfung gibt es einen begrenzten Streaming-Verifikationspfad, der
den Klartext nicht vollständig akkumuliert.

## Dokumenttransfer

Für NOSTR/Marmot wird ein lokaler Blob nicht im lokalen Format weitergereicht:

1. Ein frischer 256-Bit-Transferschlüssel und eine 12-Byte-Nonce werden erzeugt.
2. Der lokale Blob wird im Speicherstrom entschlüsselt.
3. Ein `LLDOCTX1`-Objekt wird mit AES-256-GCM erzeugt.
4. Der Empfänger prüft Header, Größe, Tag und erwarteten SHA-256.
5. Erst dann wird eine neue lokale `LLDOCBLB`-Datei mit dem Empfänger-DEK
   geschrieben.

Der Transferschlüssel wird nicht als ungeschützte Datei persistiert.

## Backup

### Format 3: Backup-Passphrase

`streaming_backup.py` erzeugt einen Container mit:

- Magic `LLBACKUP`;
- Formatversion aus `BACKUP_FORMAT_VERSION`, aktuell 3;
- 16 Byte Backup-ID;
- 16 Byte Argon2id-Salt;
- 12 Byte AES-GCM-Nonce;
- AES-256-GCM-umhülltem DEK.

Die Backup-Passphrase muss 14 bis 256 Zeichen lang sein. Der DEK-Wrapper
nutzt Argon2id und den kompletten Prefix als AAD.

Der Inhalt ist ein streamendes Tar-Archiv mit der SQLCipher-DB und
referenzierten Blobs. Der Container-Schlüssel wird mit HKDF-SHA256 aus DEK und
Backup-ID abgeleitet, Info `LifeLedger streaming backup v3`. Der Header ist
AAD für die AES-GCM-Stromverschlüsselung. Maximalgröße: 10 GiB.

### Format 4: zusätzlicher Recovery-Wrapper

Wenn beim Erstellen ein 32-Byte-Recovery-Secret übergeben wird, entsteht
Version 4. Das Backup enthält zusätzlich einen Recovery-Wrapper, dessen KEK
mit HKDF-SHA256, Salt = Backup-ID und Info
`LifeLedger backup recovery wrapper v4` abgeleitet wird. Format 4 bleibt mit
dem Passphrase-Wrapper lesbar.

Das Recovery-Secret ist ein zweiter Schlüssel-Wrapper, kein Ersatz für das
spätere Owner-Login.

## Restore und Validierung

Restore läuft in einer `TemporaryDirectory`:

1. Header, Größe und genau eine Credentialart werden geprüft.
2. Der DEK wird über Passphrase oder Recovery-Secret entsiegelt.
3. Der verschlüsselte Datenstrom wird erst vollständig authentifiziert.
4. Danach wird er ein zweites Mal entschlüsselt und dateiweise extrahiert.
5. Pfadnamen, Duplikate und Größen der Datenbank-/Blob-Einträge werden
   validiert.
6. Die extrahierte SQLCipher-DB wird geöffnet, integritätsgeprüft und der
   einzige bestätigte Owner validiert.
7. Jede referenzierte Blob-ID, Größe und jeder SHA-256 muss mit den
   Dokumentmetadaten übereinstimmen; unreferenzierte Blobs führen zum Fehler.
8. Erst nach Bestätigung wird der aktive Zustand ersetzt.

Die Stagingdateien sind weiterhin verschlüsselte SQLCipher-/Blobdateien. Sie
liegen während Restore temporär auf dem Datenträger. Für große Backups ist
zusätzlicher freier Speicher und Laufzeit erforderlich.

## IdentityStore und Windows-Schutz

Der MFA-Zustand liegt außerhalb der Health-DB. `identity_store.py` schützt das
JSON mit Windows-DPAPI und owner-gebundener Entropie, schreibt atomar und
begrenzt die Datei auf eine maximale Zustandsgröße.

Der IdentityStore enthält:

- MFA-Policy;
- bis zu 16 TOTP-Seeds und ihren Replay-Zähler;
- bis zu 16 Passkey-Credentials und ihre Signaturzähler;
- optional die Windows-Hello-Bindung.

Für Backups wird der IdentityState mit einem aus dem DEK abgeleiteten
Objektschlüssel AES-GCM-geschützt. Beim Merge werden bekannte TOTP-Schritte
und Passkey-Counter nur auf den größeren Wert gesetzt.

`windows_key_wrapper.py` verwendet DPAPI
`CryptProtectData`/`CryptUnprotectData`. Die Entropie wird aus Owner-ID und
Credential-ID mit SHA-256 gebunden. Optional liegt der DEK in einem
AES-GCM-Envelope, dessen 256-Bit-Wrapper selbst unter DPAPI geschützt ist. Ein
erfolgreiches DPAPI-Unwrap ist kein Authentifizierungsnachweis; Windows Hello
muss separat signiert und verifiziert werden.

## NOSTR/Marmot-Schlüssel

`backend/marmot-host/src/main.rs` öffnet `AccountHome` über
`AccountHome::open_with_keychain` mit Dienst `org.lifeledger.marmot`. Der
Produktionspfad speichert damit `nsec` im Plattform-Keychain, nicht in der
LifeLedger-SQLCipher-DB. Marmot-App speichert seinen Gruppenstatus im
Marmot-Home.

Die privaten Ed25519-LifeLedger-Geräteepochen werden separat vom Backend
geschützt. Eine Backup-/Restore- und Upgrade-Migration des privaten
Marmot-/MLS-Zustands ist nicht implementiert oder nachgewiesen.

## Versionierung und Migration

Aktuelle Marker:

- Schema: 2;
- Identity: 3;
- Crypto: 1;
- Backupformat: 3.

Bootstrap und DB müssen die erwarteten Marker tragen. Andere oder fehlende
Marker werden abgewiesen. `initialize` führt die fest vorhandene
Sprint-02-Migration `002_sprint02_migration.sql` einmalig aus, aber es gibt
keinen generischen, aufsteigenden Migrationsrunner, keinen Downgrade und
keinen nachgewiesenen produktiven Rollback.

Inkompatible synthetische Testdaten dürfen neu initialisiert werden; sie
werden nicht still in ein unbekanntes Format konvertiert.

## Löschung

Implementiert ist logisches Löschen bzw. Dateientfernen:

- SQL-`DELETE` für zugehörige Datensätze;
- `unlink` für Bootstrap, Identity, Blobs und temporäre Dateien;
- Tombstones für synchronisierte fachliche Löschungen;
- lokaler Wipe nach selbst publizierter Revocation oder bestätigtem widerrufenem
  Zustand.

Nicht belegt ist sicheres Überschreiben, Wear-Leveling-sichere physische
Vernichtung oder vollständige Löschung bereits an externe Relays oder Backups
ausgelieferter Chiffren. App-, Windows-, SSD- und Backupkopien können nicht
allein durch einen lokalen Tombstone zurückgerufen werden.

## Timing, Speicher und Seiteneffekte

- Dokumentimport über WebView/Tauri/FastAPI nutzt Base64 und kann kurzzeitig
  ein Mehrfaches der Dokumentgröße im Speicher erfordern.
- Backup/Restore benötigt Freiraum für temporäre verschlüsselte DB/Blobs.
- AES-GCM- und SQLCipher-Verifikation kann bei 10-GiB-Backups oder
  100-MiB-Dokumenten längere Laufzeit beanspruchen.
- Restore authentifiziert große Backups vor der Entschlüsselung mit einem
  vollständigen Lesedurchlauf und extrahiert anschließend in einem zweiten
  Durchlauf.
- Argon2id benötigt absichtlich 64 MiB Speicher pro Ableitung.
- Verwaiste verschlüsselte Blobs können bei Abbruch verbleiben; ein
  automatischer globaler Garbage Collector ist nicht belegt.

## Tests und offene Nachweise

Tests im Repository decken unter anderem:

- Klartext-SQLite-Abweisung und Versionsmarker;
- falsche Passphrase/Recovery-Credential;
- Manipulation, Trunkierung und falsche Tags;
- verschlüsselte Dokument- und Transferblobs;
- Backup-/Blob-Satzkonsistenz;
- IdentityState-Backup und Replay-Counter-Merge;
- DPAPI-/Windows-Wrapper-Mocks;
- lokale Backup-/Restore-Szenarien.

Noch nicht nachgewiesen sind die vollständige 10-GiB-Abnahme,
Power-Loss-Dauerhaftigkeit auf Referenzhardware, Malware-/Memory-Dump-Widerstand,
Domain-Key-Trennung und eine unabhängige kryptografische Freigabe.
