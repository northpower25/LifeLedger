# Repository Assessment – Plattformzukunft

- Version: 1.0
- Stand: 2026-12-19
- Status: Review-Faktengrundlage; keine Produktionsfreigabe
- Bewerteter Checkout: `main` / `29fb2ee5a0bcb9d391a8bb7103a5e04b248530ab`
- Vorheriger Implementierungsreview: [zeitgebundener Review vom 27.11.2026](../../review/rfc-implementierungsreife-und-repository-review.md)

## 1. Befund in Kürze

**FACT:** Der Checkout ist nicht mehr nur ein Architektur-Gerüst. Er enthält
einen funktionsreichen, aber ausdrücklich begrenzten Windows-Testclient mit
synthetischen Gesundheitsdaten sowie einen experimentellen Zwei-Geräte-
Marmot/Nostr-Sync-Pfad. Diese Implementierungen sind nicht gleichbedeutend mit
einer freigegebenen Plattform oder einem sicheren Produkt.

**FACT:** Die Testausführung dieses Reviews erfolgte nicht. Der Befund beruht
auf getrackten Dateien, aktuellen Repository-Dokumenten, Quellpfaden und den
dort dokumentierten CI-/Owner-Ergebnissen. Es wurden weder Windows-Hardware-
Tests erneut ausgeführt noch Produktionssicherheitsbehauptungen verifiziert.

| Bereich | Status | Nachweis und Grenze |
| --- | --- | --- |
| Projektidentität / Plattformrahmen | `SPECIFIED`, `DRAFT` | README, ADR-0001/0002, RFC-0001/0002/0014. Die Plattformneuausrichtung ist Vorschlag; VitaFabric/LifeWeaver-Grenzen sind in Drafts und bestehenden Spezifikationen beschrieben. |
| Windows Health-Record-Slice | `IMPLEMENTED`, begrenzt | `backend/lifeledger/`, `frontend-desktop/`, OpenAPI und Tests; siehe [Slice-Vertrag](../../implementation/first-offline-slice.md). Nur synthetische Daten und beschränkte FHIR-Ressourcen. |
| Authentifizierung / MFA | `IMPLEMENTED`, bedingt | Lokale Passwort-, TOTP-, Passkey- und Windows-Hello-Pfade sind im Backend/Windows-Client vorhanden. Sprint-03-Spezifikation dokumentiert getestete Pfade und verbleibende Recovery-, Performance- und Sicherheitsgates. |
| Lokale geschützte Speicherung | `IMPLEMENTED`, bedingt | SQLite/SQLCipher, verschlüsselte Payloads und Dokument-Blobs sowie Backup v3; gültig nur für dokumentierten Testumfang. Vollständige persistent-artifact-, Stromausfall-, Referenzhardware- und Review-Gates offen. |
| VitaFabric-Health-Data-Zugang | `IMPLEMENTED`, begrenzt | Gateway-Logik liegt im lokalen FastAPI-Dienst. Kein vollständiger FHIR-R4-/HL7-Konformitätsnachweis; Datenpfad und Profile sind eng begrenzt. |
| FHIR-Profile / Validator | `SPECIFIED`, teilweise getestet | Profiles/Fixtures sind vorhanden; Doku nennt nicht ausgeführte gepinnte HL7-Validator- und Paketprüfungen. Kein Konformitätsclaim. |
| Causaler Ereignis-/Sync-Pfad | `IMPLEMENTED`, synthetischer Umfang | S-025 und S-024 Dokumente sowie Backend-, React- und Rust/Marmot-Host-Code sind vorhanden. S-025 ist im lokalen Code und Windows-Testclient implementiert; produktive Dedup-, Anti-Entropy-, Crash- und Review-Gates offen. |
| Nostr/Marmot | `IMPLEMENTED`, experimentell | Eigenes `backend/marmot-host/`, `marmot_bridge.py`, `nostr_sync.py`, `SyncWorker.tsx`; siehe [Zwei-Rechner-Test](../../implementation/nostr-zwei-rechner-test.md). Keine Produktions-/Interoperabilitätsfreigabe; kein NIP-44-Fallback für Health Sync. |
| Mobile / Web | `MISSING` | `frontend-mobile/README.md` und `frontend-web/README.md` sind Platzhalter; keine Mobile-/Web-Anwendung im Checkout. |
| Unified Application Shell / Registry | `MISSING` / `DRAFT` | Tauri-Shell besitzt ein Burger-Menü für Slice-Ansichten, aber kein installierbares App-Manifest, Navigation-/Settings-Registry oder Modul-Lifecycle-Framework. RFC-0007 ist Draft. |
| Plugin Host / WASM | `MISSING` / `DRAFT` | RFC-0006/0019 beschreiben WASM/Wasmtime und WIT. Kein Plugin-Host/SDK/konformer WASM-Laufzeitbeleg im getrackten Implementierungscode. |
| Core Connect Service / VPN | `MISSING` | Kein plattformweiter Dienst, systemweites VPN, Transport-Policy-Framework oder VPN-Provider-Adapter im Checkout nachgewiesen. |
| Lokaler Nostr Relay | `MISSING` | Der Client verwendet konfigurierbare externe Relays; kein Relay-Servercode/Deployment im Repository nachgewiesen. |
| Notification Framework | `MISSING` | Keine platformweite Notification API, Push-Abstraktion oder Delivery-Contract nachgewiesen. |
| Personal-data Apps (Vault, Kalender, Kontakte, Aufgaben, Notizen) | `MISSING` | Keine solchen Referenzanwendungen oder generischen, versionierten Domain-/Storage-Contracts im Checkout. |
| CI / Tests | `IMPLEMENTED`, eng | Workflows bauen/testen Slice- und Marmot-Änderungen. `repository.yml` allein prüft Bootstrap-Dateien/-Verzeichnisse. Kein allgemeiner Architecture, FHIR, security, dependency-license oder cross-platform compliance gate. |
| Dokumentation / Governance | `CONFLICTING` | Mehrere neue, detaillierte Implementierungsberichte sind verfügbar; `docs/tree.md` und älterer Review sind zeitgebunden. RFC-README nummeriert RFCs unvollständig; zwei Dateien beanspruchen Nummer 0020. |

## 2. Repo-Inventar am Commit

- Branch: `main`; Arbeitsbaum beim Start sauber.
- Commit: `29fb2ee5a0bcb9d391a8bb7103a5e04b248530ab`
  (`Merge pull request #33 ... s025-causal-graph-foundation`, 2026-12-19).
- Getrackte Inhalte: 175 Markdown-Dateien, 57 Python- und 9 Rust-Dateien,
  9 TSX-/8 TS-Dateien; zahlreiche FHIR-R4-Paketdateien unter
  `specifications/fhir/profiles/`. Die große JSON-/Schematronzahl ist
  überwiegend eingebundener HL7-Standardinhalt und nicht gleichbedeutend mit
  plattformeigener Implementierung.
- Hauptbereiche: `backend/`, `frontend-desktop/`, Platzhalter
  `frontend-mobile/`/`frontend-web/`, `platform/{core,vitafabric,lifeweaver}/`,
  `integrations/homeassistant/`, `plugins/`, `specifications/`, `rfc/`,
  `adr/`, `docs/`, `tests/`, `tools/`, `infrastructure/`, `docker/`,
  `kubernetes/`, `.github/workflows/`.
- RFCs: Nummern 0001–0021 plus RFC-0010A und zwei verschiedene RFC-0020-Dateien
  (`0020-health-data-sharing-and-delegation.md` und
  `0020-ocr-provider-framework.md`). Der Index lässt den OCR-RFC aus. RFCs
  bleiben nach `rfc/README.md` Vorschläge/Drafts.
- ADRs: 0001–0004; ADR-0002/0003 sind Proposed, ADR-0004 dokumentiert
  Client-Owned Storage. Die vollständigen Statusdetails stehen in
  `adr/README.md` und den jeweiligen ADRs.
- Ausführbare Tests: Backend `backend/tests/`, Tauri/React
  `frontend-desktop/tests/`, Marmot-host `backend/marmot-host/tests/`,
  FHIR-Fixture-Validator unter `specifications/fhir/tests/`, allgemeine
  Teststruktur `tests/`. Diese Bestandsaufnahme führt sie nicht aus.
- Build-/Dependency-Anker: `backend/pyproject.toml` (Python ≥3.12,
  FastAPI/SQLite-Cipher-, Argon2-, FIDO2-Abhängigkeiten);
  `frontend-desktop/package.json` (React 19, TypeScript, Vite, Tauri 2);
  `frontend-desktop/src-tauri/Cargo.toml` und `backend/marmot-host/Cargo.toml`.
  Rust Host baut gegen einen extern gepinnten Marmot-Workspace; Build und
  Lizenz-/Plattformprüfung sind ein eigenständiges Gate.
- CI umfasst `repository.yml`, `windows-installer.yml` und
  `windows-slice.yml`; dokumentierte CI-Nummern in Sprintberichten sind
  historische Evidenz und wurden in diesem Auftrag nicht erneut abgefragt.

## 3. Frühere Repository-Review-Aussagen neu bewertet

Der Review
[„Implementierungsreife und Repository-Abgleich“](../../review/rfc-implementierungsreife-und-repository-review.md)
ist mit Stand 27.11.2026 und Commit `7d8486a` als historische Analyse
gekennzeichnet. Seine übergreifenden Bedenken zu Bedrohungsmodell,
Versionierung, Offline-Widerruf, Leistungsbudgets, Validator-Pinning,
Recovery und Release-Gates bleiben zutreffend. Die damalige zentrale Aussage
„keine Produktimplementierung“ und zahlreiche „Verzeichnis-READMEs sind
Platzhalter“ treffen für den heutigen Checkout nicht mehr zu.

**Neuer Beleg:** `docs/implementation/first-offline-slice.md` führt den
umgesetzten Tauri-/FastAPI-Client, eingeschränkten FHIR-Ressourcenumfang,
verschlüsselte Speicherung, Backup/Restore und offene Windows-Gates aus.
`specifications/security/identity-authentication-sprint03.md` dokumentiert
den bedingten Sprint-03-Abschluss und verbleibende Recovery-/Security-Gates.
`Sprint-S024`, `Sprint-S025`, `backend/marmot-host/` und
`docs/implementation/nostr-zwei-rechner-test.md` dokumentieren einen
synthetischen Sync-Pfad, nicht Produktionsreife. Der alte Review sollte als
historische Momentaufnahme verlinkt bleiben und nicht weiter als aktueller
Implementierungsstand zitiert werden.

## 4. Architekturkonflikte und Blocker

### CA-01 – Gemeinsamer Slice-DEK versus App-Domain-Schlüssel

Die aktuelle Sprint-03-Vorgabe nennt einen unabhängig generierten DEK, der die
geschützten Slice-Daten und Backups schützt. Der neue Zielauftrag verlangt
getrennte Schlüsselbereiche für Health, Messenger, Vault, Office und Connect.
Das ist ein echter **Scope-/Krypto-Vertragskonflikt**. Für den bestehenden
Slice bleibt die beschlossene Umsetzung unverändert. Domain-Schlüssel dürfen
erst nach RFC-/Contract-Änderung, Migrations-/Recovery-Plan und
Negativtests eingeführt werden; siehe [GAP-06](gap-analysis.md#gap-06-domain-key-separation).

### CA-02 – Gesundheit/FHIR versus nicht-medizinische Datenmodelle

VitaFabric ist der Health-Data-Gateway, nicht eine allgemeine Speicherung für
Passwörter, Kalender, Kontakte oder Notizen. FHIR ist für FHIR-Ressourcen
kanonisch, aber nicht das Datenmodell dieser anderen Apps. Es fehlen eine
Anwendungs-/Domain-Speichergrenze und Verträge für Nicht-Health-Daten. Die
Lösung darf weder Gesundheit an VitaFabric vorbei führen noch VitaFabric
zwingen, Nicht-Gesundheitsmodelle aufzunehmen. Vertrags- und
Ownership-Entscheidung erforderlich.

### CA-03 – Anwendung als Plugin versus integrierter Health Record

RFC-0006/0007 beschreiben Applications als spezialisierten Plugin-Typ;
ADR-0003 schlägt den integrierten ersten Health Record als Ausnahme vor.
Beide Ansätze können koexistieren, wenn die Shell-/Application-Schnittstelle
keine Berechtigungen implizit verleiht. UI-Code im privilegierten WebView wäre
jedoch keine belastbare Isolation für Drittanbieter.

### CA-04 – RFC-0020-Kollision / Event-Bus-Grenze

Health Data Sharing und OCR Provider tragen beide „RFC 0020“. Nur ersterer
steht im RFC-Index. RFC-0021 folgt; **0022** ist die höchste fortlaufende
Nummer für eine neue Proposal-Datei, sofern Maintainer die Nummernkonvention
bestätigen. Die beiden RFC-0020-Dateien müssen vor Annahme/Veröffentlichung
renummeriert oder eindeutig als Legacy-Kollision referenziert werden.

Zudem widerspricht RFC-0021-Kopftext („noch nicht implementiert“) dem
S-025-Bericht zum synthetischen lokalen und Marmot-Testclient-Pfad. Eine
gezielte Statusaktualisierung ist enthalten; produktive Gates bleiben
unverändert.

### CA-05 – Mobile und Desktop-Technologie

Der konkrete Client ist Tauri 2 + React/TypeScript auf Windows; Mobile ist
derzeit nur Flutter-Plan, Web nur React/TypeScript-Plan. Kein Entscheid
belegt eine gemeinsame Runtime oder WCAG-2.2-AA-Konformität. Ein einheitliches
Produktgefühl und dieselben versionierten Verträge sind erreichbar; identische
UI-Binärdateien, gleiches Hardware-Key-Verhalten und gleiches Background-
Verhalten über Browser, Desktop, Android und iOS sind es nicht.

### CA-06 – Connect-/VPN-Dienst

Ein automatisch installierter Connect-Prozess darf keine Route, DNS-, Proxy-,
Firewall- oder VPN-Einstellung verändern. Systemweites Routing benötigt eine
explizite, widerrufbare Betriebssystemfreigabe und native, plattformgetestete
Komponenten. iOS bietet keinen frei laufenden Universal-Daemon; Mobile-
Hintergrundbetrieb ist OS-gesteuert.

## 5. Aktuelle Release-/Security-Blocker

`BLOCKED` für produktive Daten, allgemeine Plattformfreigabe oder externe
Anwendungen, solange relevante Punkte nicht geschlossen und unabhängig
abgenommen sind:

1. Vollständiges Threat Model und nachgewiesene Vertrauensgrenzen für
   Same-User, OS-Admin, Kernel, Crash-/Swap-/Pagefile und lokale IPC;
   Same-User-Isolation ist im aktuellen Slice ausdrücklich kein Claim.
2. Vollständige persistente Artefakt- und Stromausfallbelege für DB/WAL/
   Journal/SHM/Temp/Bootstrap/Backups und Windows ACL-/Packaging-Pfade.
3. Recovery-Secret-/Recovery-Codes, Domain-Key-Vertrag, Rotation, Offline-
   Recovery und Migrations-/Rollback-Geschichte.
4. Dokumentierte Performance auf festgelegter Referenzhardware; der >4-GiB-
   Integritätscheck dauerte laut Sprintbericht 66,50 s auf einem CI-Runner.
   Große Dokumente puffern Daten mehrfach im Speicher; 10-GiB-Backup/-Restore
   ist nicht end-to-end nachgewiesen.
5. Formale Marmot/MLS-Sicherheits- und Interoperabilitätsprüfung,
   langfristige Anti-Entropy-/Quota-/Recovery-Tests und unabhängiges Review.
6. Gepinnte HL7-Paket-Prüfsummen und Validator-Lauf für relevante Profile.
7. Maintainer-Security-Review, unabhängiger Security-Review,
   Lizenzprüfung, signierte Release- und Rollback-Nachweise sowie explizite
   menschliche Freigabe.

Diese Liste ergänzt die vertraglichen Sprint- und Security-Gates; sie hebt
keinen davon auf. Für die vollständige Maßnahmenzuordnung siehe
[Gap Analysis](gap-analysis.md) und
[Platform Readiness](readiness-traceability.md).

## 6. Review-Protokoll

- Branch/Commit/Struktur und getrackte Dateipfade geprüft.
- Relevante README-, RFC-, ADR-, Contract-, Sprint-, CI- und Implementierungs-
  Übersichten gelesen.
- Maßgebliche aktuelle Standards/OS-Grenzen per Webrecherche orientiert;
  Referenzen und deren Reifegrenzen sind in
  [Constraints](technical-constraints.md) genannt.
- Keine Tests, Builds, Code-Review-Toolchain, Secret-Scan oder CodeQL-
  Ausführung in diesem Dokumentationsauftrag.
- Keine produktive Implementierung, Abhängigkeit oder Freigabe vorgenommen.

## 7. Offene Entscheidungen

- [ ] RFC-0020-Nummernkollision und Index korrigieren.
- [ ] Domain-Schlüssel, Datenräume und Recovery-Interaktion mit der bestehenden
  Single-DEK-Vorgabe entscheiden.
- [ ] API-/Prozessgrenzen: Windows-Slice-FastAPI-Backend versus künftiger
  plattformweiter Hostdienst.
- [ ] Gemeinsame Declarative App Manifest-/UI-Verträge versus native
  Anwendungsschnittstellen pro Client.
- [ ] Unterstützungsmatrix von WASM/Wasmtime/WASI auf Desktop, Android, iOS
  und Browser.
- [ ] Notification-/Connect-Hintergrundverhalten pro Betriebssystem.
- [ ] Referenz-Relay-Implementierung und Marmot-Spezifikationsversion mit
  Lizenz-, Wartungs- und Interop-Nachweis.
- [ ] VPN-Provider-Provisioning, Provider-Verträge, Abrechnung und
  Rechts-/Store-Prüfungen.
