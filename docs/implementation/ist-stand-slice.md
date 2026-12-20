# Implementierter IST-Stand des aktuellen LifeLedger-Slice

Stand: 2026-12-20

Codebasis: Commit
`09c65c3a88a30924a990571317997f622f5be816`

## Zweck und Statusmodell

Dieses Dokument fasst den aktuellen, ausführbaren Slice zusammen. Es beschreibt
nicht das geplante LifeLedger-Gesamtsystem.

| Status | Bedeutung |
| --- | --- |
| `IMPLEMENTIERT` | ausführbarer Code vorhanden; Tests oder konkrete Automatisierung belegen zentrale Pfade |
| `TEILWEISE` | Code vorhanden, aber begrenzte Semantik, Plattformabhängigkeit oder fehlende Migration/Abnahme |
| `EXPERIMENTELL` | End-to-End-Testpfad vorhanden, ausdrücklich ohne Produktfreigabe |
| `PLATZHALTER` | Dokumentation oder Struktur, aber keine belastbare Implementierung |
| `UNVERIFIZIERT` | Implementierung ohne aktuelle Abnahme auf der relevanten Referenzplattform |

Der Slice ist ausschließlich für synthetische Daten und interne Tests gedacht.
Er ist weder für echte Gesundheitsdaten noch für medizinische Entscheidungen
freigegeben.

## Systemübersicht

Der aktuelle Ablauf ist ein lokaler Windows-Desktop-Prozessverbund:

```text
React/TypeScript UI
       |
       | Tauri IPC
       v
Tauri Windows Host
       |
       | lokales gepinntes HTTPS + IPC-Secret
       v
Python FastAPI Sidecar
       |
       +--> SQLCipher + lokale Dokumentblobs
       +--> VitaFabric-nahe Gatewaylogik
       +--> Backup/Restore
       +--> optionaler Marmot-Rust-Unterprozess
                      |
                      +--> NOSTR-Relays
```

Die logischen Komponenten LifeLedger, Platform Core und VitaFabric sind im
Repository und teilweise im Code getrennt. Der laufende Slice bündelt aber
mehrere Verantwortungen in einem lokalen Python-Prozess. Es gibt noch keine
unabhängig deployten Platform-, VitaFabric- oder Plugin-Dienste.

## Ist-Inventar

| Capability | Status | Ist-Stand |
| --- | --- | --- |
| Windows-Desktop-Shell | `IMPLEMENTIERT` | React/TypeScript in Tauri 2; startet/steuert lokales Sidecar |
| lokales FastAPI-Sidecar | `IMPLEMENTIERT` | API unter `/api/v1`, lokale loopback-/TLS-/IPC-Boundary |
| Owner-Setup/Unlock/Lock | `IMPLEMENTIERT` | lokaler Owner, In-Memory-Session, mehrere Auth-/MFA-Pfade |
| TOTP, Passkey, Windows Hello | `IMPLEMENTIERT` | detailliert im separaten Auth-/MFA-IST-Dokument |
| SQLCipher-Datenspeicherung | `IMPLEMENTIERT` | gepinnter Driver, DEK, zusätzliche Payload- und Blobverschlüsselung |
| Patient | `IMPLEMENTIERT` | synthetische, begrenzte lokale FHIR-Ressource |
| DocumentReference und Viewer | `IMPLEMENTIERT` | PDF, PNG und UTF-8-Text, MIME-/Inhaltsprüfung, lokaler Viewer |
| MedicationStatement | `IMPLEMENTIERT` | synthetisches Patienten-Medikament mit Listen-/Timelinepfad |
| Coverage | `IMPLEMENTIERT` | zusätzlicher aktueller Pfad; nicht Teil des ursprünglichen Dreier-FHIR-Umfangs |
| Timeline | `IMPLEMENTIERT` | lokale sortierte Darstellung von Patient, Dokument und MedicationStatement; Coverage wird separat verwaltet |
| Consent und Capabilities | `IMPLEMENTIERT` | Owner-Self-Consent und explizite Grants vor geschützten Operationen |
| Audit und Outbox | `IMPLEMENTIERT` | verschlüsselte Payloads und Transaktionsintegration |
| Backup/Restore/Recovery | `IMPLEMENTIERT` | verschlüsselter Streaming-Container, Validate/Replace/Recovery |
| NOSTR/Marmot | `EXPERIMENTELL` | synthetischer Zwei-Geräte-Testpfad mit Pairing, MLS und Sync |
| kausale Eventprojektion | `TEILWEISE` | Patient-/Gerätegraph, Konflikt- und Replaypfad; noch kein generisches Event-Sourcing |
| FHIR-Profilkonformität | `TEILWEISE` | lokale Struktur-/Referenzprüfung, keine vollständige HL7-Konformitätsprüfung |
| Schema-Migration | `TEILWEISE` | Marker und eine konkrete Migration; kein generischer Upgrade/Downgrade |
| unabhängige Platform-/VitaFabric-Dienste | `PLATZHALTER` | Verträge und Modulbegrenzung vorhanden, kein eigenständiger Laufzeitdienst |
| Plugin-/WASM-Runtime | `PLATZHALTER` | RFCs und README, kein produktiver Host |
| Mobile/Web-Client | `PLATZHALTER` | Projektordner, keine vollständigen ausführbaren Clients |
| Home-Assistant-Integration | `PLATZHALTER` | Integrationsordner/Planung, kein implementierter Datenpfad |
| AI/MCP/LifeWeaver | `PLATZHALTER` | Konzepte, kein Produktpfad |
| signierter Release/Update | `UNVERIFIZIERT` | interner unsignierter Testinstaller, keine signierte Updatelinie |

## Desktop- und Backendgrenze

### Desktop

`frontend-desktop` enthält die lokale Owner-, Health-Record- und
Syncoberfläche. Tauri-Commands im Rust-Host starten das Sidecar, übergeben
TLS-Zertifikatmaterial und IPC-Secret und vermitteln HTTP-Anfragen. Der
Browser/WebView greift nicht direkt auf die Health-DB zu.

### Backend

`backend/lifeledger/app.py` ist die lokale Kompositionswurzel. Die API umfasst
unter anderem:

- Owner-, Session-, Security- und Recovery-Endpunkte;
- Patient-, Dokument-, Medikament-, Coverage- und Timeline-Endpunkte;
- Consent-/Capability-bezogene Operationen;
- Backup-, Validate-, Restore- und Replace-Endpunkte;
- NOSTR/Marmot-Geräte-, Pairing- und Sync-Endpunkte;
- Readiness.

Die OpenAPI-Dateien unter
[`docs/implementation/openapi.yaml`](openapi.yaml) und
[`docs/implementation/openapi.json`](openapi.json) dokumentieren den
öffentlichen API-Vertrag.

## Daten- und Dokumentumfang

Der aktuelle Stand akzeptiert synthetische Ressourcen mit explizitem
`synthetic: true`. Dieses Flag ist eine Aufruferbehauptung, kein automatischer
Detektor.

Der implementierte Health-Pfad enthält:

- `Patient`;
- `DocumentReference`;
- `MedicationStatement`;
- Coverage;
- Timeline.

Dokumentimport unterstützt PDF, PNG und UTF-8-Klartext bis 100 MiB. Signatur,
MIME-Typ und Encoding werden validiert. FHIR-importierte eingebettete
Dokumente haben zusätzlich engere Limits.

Die Implementierung behauptet keine vollständige FHIR-R4-, Terminologie- oder
HL7-Validator-Konformität.

## Sicherheits- und Berechtigungsmodell

Eine fachliche Operation durchläuft mindestens:

1. IPC-/lokale Service-Grenze;
2. Bearer-Session;
3. Owner- und Ablaufprüfung;
4. Consent- und Capability-Prüfung;
5. Ressourcentyp- und Datenvalidierung;
6. transaktionale, verschlüsselte Persistenz;
7. Audit-/Outbox-Nebenwirkung.

Der aktuelle Slice wurde mit Owner-Self-Consent und Write-/Read-Grants für
den begrenzten Health Record eingerichtet. Ein widerrufenes Consent wird
fail-closed berücksichtigt.

Auth-/MFA und Kryptografie sind getrennt beschrieben:

- [`ist-stand-authentisierung-mfa.md`](ist-stand-authentisierung-mfa.md)
- [`ist-stand-speicherung-verschluesselung.md`](ist-stand-speicherung-verschluesselung.md)

## NOSTR/Marmot-Erweiterung

Der synthetische Syncpfad ist zusätzlich zum ursprünglichen Offline-Slice
vorhanden. Er umfasst:

- getrennte NOSTR- und Ed25519-Geräteidentitäten;
- signiertes QR-/Code-/MFA-Pairing;
- Einladung, Aufnahme, Revocation, Restore und neue Epoch;
- Marmot/MLS-Gruppen über einen separaten Rust-Host;
- kausalen Sync, Konflikte, Deduplizierung und Replay;
- Patient, Coverage, Medication, Dokument und Testchat;
- `FULL`- und `NEW_ONLY`-Initialimport.

Er bleibt experimentell. Details und offene Gates:
[`ist-stand-nostr-marmot.md`](ist-stand-nostr-marmot.md).

## Backup, Restore und lokale Recovery

Implementiert:

- passwortgeschützter Streaming-Backup;
- optionaler zusätzlicher Recovery-Secret-Wrapper;
- Validate ohne aktive Ersetzung;
- Replace eines aktuellen Owners mit frischer Reauthentifizierung;
- Recovery in eine leere lokale Installation;
- Integritätsprüfung von DB und referenzierten Dokumentblobs;
- atomare/neue Datei-Publikation;
- Sitzungssperrung nach Restore/Replace.

Nicht vorhanden:

- Remote-Backup-Service;
- Cloud-Sync des Backups;
- produktive Unterstützung beliebiger Altbackups;
- unabhängige Migration aller privaten Marmot-/MLS-Zustände.

## Migration und Kompatibilität

Der Slice validiert folgende Marker:

- Schema `2`;
- Identity `3`;
- Crypto `1`;
- Backupformat `3`.

Es gibt eine fest verdrahtete SQL-Migration `002_sprint02_migration.sql`.
Ein allgemeiner Migrationsgraph, Upgrade-/Downgrade-Automatik, Dualread,
Rollback und Produktionsdatenmigration fehlen.

NOSTR nutzt derzeit ausschließlich Protokollversion 1. Versionsaushandlung
und Featureprüfung blockieren inkompatible Peers; ein Transformationsadapter
zwischen zwei Versionen ist nicht implementiert.

## Tests und Verifikation

### Im Repository vorhandene Testflächen

- Backend-Unit-/API-Tests unter `backend/tests`;
- Rust-Marmot-Host-Test mit lokalem Relay;
- React/Vitest-Tests für UI, Auth und Sync;
- Fixture-/FHIR-Validierung;
- Workflow-Schritte für Windows-Sidecar, Desktop und Installer;
- Backup-, Crypto-, Blob-, TOTP-, Passkey- und Windows-Hello-Tests.

### Belastbare Testaussage

Vorhandene Tests belegen die jeweilige Implementierungsabsicht und viele
negative Pfade. Sie beweisen nicht automatisch:

- aktuelle native Abnahme auf Windows 10/11-Referenzhardware;
- erfolgreiche Ausführung aller Backend-Tests in jeder sauberen Umgebung;
- Sicherheit gegen kompromittiertes OS oder gleichberechtigten Prozess;
- 10-GiB-Backup, Power Loss oder 100-MiB-Dokumentperformance;
- unabhängige Marmot/MLS-Interoperabilität;
- Release- oder SmartScreen-Vertrauen.

## Bekannte Grenzen

1. **Echte Gesundheitsdaten:** nicht freigegeben.
2. **Plattformzugriff:** keine Plugin-, Mobile-, Web- oder externe
   App-Integration mit direktem DB-Zugriff.
3. **Netzwerk:** lokales Sidecar bleibt Loopback-/IPC-gebunden; NOSTR ist ein
   optionaler, experimenteller externer Transport.
4. **Synchronisation:** nur bei entsperrter, offener App; kein dauerhaftes
   Hintergrundversprechen.
5. **Migration:** keine produktive Vorwärts-/Rückwärtsmigration.
6. **Löschung:** kein garantierter physischer Lösch- oder Rückrufnachweis für
   SSDs, Backups oder Relays.
7. **Installer:** interner Testbuild ist unsigniert.
8. **Abgrenzung:** keine AI-, Home-Assistant-, Mobile-, Web-, Arzt- oder
   Family-Sharing-Funktion im produktiven Slice.

## Referenzen

- [`first-offline-slice.md`](first-offline-slice.md): ursprünglicher und
  fortlaufend gepflegter Implementierungsvertrag, teilweise historisch.
- [`review/02-functional-inventory.md`](../architecture/future-platform/review/02-functional-inventory.md):
  priorisierte Capability-Inventur.
- [`review/05-migration-impact-assessment.md`](../architecture/future-platform/review/05-migration-impact-assessment.md):
  Migrationswirkung und offen gebliebene Architekturentscheidungen.
- [`Sprint-S024-NOSTR-ZERO-KNOWLEDGE-POC.md`](../roadmap/sprints/Sprint-S024-NOSTR-ZERO-KNOWLEDGE-POC.md):
  Sprintumfang und offene Gates.
- [`Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md`](../roadmap/sprints/Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md):
  kausaler Syncvertrag.
