# Zielarchitektur – LifeLedger Personal Data Platform

- Version: 1.0
- Stand: 2026-12-19
- Status: `PROPOSED`, nicht akzeptiert; Änderungen benötigen RFC/ADR/Contract Review
- Bezug: [Assessment](repository-assessment.md), [RFC/ADR Matrix](rfc-adr-matrix.md)

## 1. Executive Summary

LifeLedger soll eine lokale, modulare Personal-Data-Plattform werden, deren
Health Record die erste Referenzanwendung bleibt. Das robuste Ziel ist nicht
„ein Prozess für alles“, sondern ein **gemeinsamer, schlanker Shell- und
Policy-Vertrag** um getrennte, optional startende Apps und Plattformdienste.
Health-Daten bleiben ausschließlich im VitaFabric-Pfad; nicht-medizinische
Apps erhalten eigene Domain-Verträge und dürfen nicht als FHIR-Modelle
fehlinterpretiert werden.

Empfehlung: einen integrierten, vertrauenswürdigen Host für Shell,
Identity/AuthN, Consent/AuthZ, Capability Enforcement, Session-/Step-up-
Policies, Key Broker, Audit, Secure Storage und Service-Lifecycle spezifizieren.
Apps melden Manifest, Navigation, Settings und Notifications über versionierte
Host-Schnittstellen an. Untrusted App-Logik erhält weder rohe Schlüssel,
beliebigen Netzwerkzugriff noch direkte Dateisystem-/Datenbankrechte.
WASM/Wasmtime ist ein möglicher Desktop-Plugin-Laufzeitkandidat, kein
plattformübergreifender Sicherheitsnachweis und keine UI-Sandbox an sich.

Ein Connect-Service bleibt optional und verändert standardmäßig keine
systemweite Netzwerkkonfiguration. Anwendungsrouting, Relay, Tor und VPN sind
verschiedene Profile. `TOR_REQUIRED` darf nicht direkt auf Klartext/Direct
zurückfallen. Systemweites VPN wird als separate, ausdrücklich genehmigte
OS-Integration geplant.

Die vorhandene Einzel-DEK-Vorgabe bleibt für den bestehenden Slice maßgeblich.
Anwendungsbezogene Schlüsselräume sind ein gewünschtes Ziel, aber bis zur
formalen Vertragsänderung ein Sicherheitsblocker, kein stilles Refactoring.

## 2. Prinzipien, Scope und Kern versus optional

### Kernvertrag

| Fähigkeit | Kern? | Begründung / Grenze |
| --- | --- | --- |
| Application Shell, lokale Registry, Navigation, Settings, Lifecycle | Ja | Gemeinsames Produkt, Locale, Accessibility und App-Deaktivierung; offline verfügbar. Registry bleibt lokal nutzbar, kein Marketplace-Zwang. |
| Identity, AuthN, AuthZ, Consent, Capability Enforcement, Step-up | Ja | Vertrauensentscheidungen werden vom Host und am Datenzugriff durchgesetzt, niemals nur von GUI/Manifest. Consent ist nicht Login und Capability ist nicht Consent. |
| Audit, sichere Fehlerpfade, Session-/Device-Revocation | Ja | Fehlende Pflichtkontrolle führt fail-closed; keine Secrets oder Health-Inhalte im Log/Event. |
| Krypto-/Key Broker, Secure Storage API | Ja | Private Datenbereiche benötigen verschlüsselte, autorisierte Speicherung; Apps bekommen nur Operationen/opaque Handles, keine exportierbaren Rohschlüssel. |
| App-API- und Schema-Versionierung | Ja | Ohne Versionierung werden Updates/Deaktivierung/Recovery und Drittanbieter unkontrollierbar. |
| VitaFabric Health Data Gateway | Ja für jede Health-App | Alle FHIR-Ressourcen, Importe, Provenienz und Health-Synchronisierung ausschließlich über VitaFabric. |
| App-spezifische Daten-/Domain-Verträge | Ja je App-Kategorie | Vault/Calendar/Contacts sind keine FHIR-Ressourcen. Nicht-FHIR-Apps bekommen eigenen Datenowner und Schema; kein Universalmodell im Core. |
| Lokaler Event Bus | Ja, sobald mehrere Module ihn nutzen | Nur versionierte, opake, payload-minimierte Benachrichtigungen. Fachliche Sync-Events bleiben vom Core-Bus getrennt. |
| Notifications API | Kernvertrag, Transport optional | Module brauchen einen einheitlichen, datensparsamen Vertrag; APNs/FCM/OS-Delivery ist optional und plattformbeschränkt. |
| Connect-/Transport Manager | Optionales Plattformpaket | Lokaler Betrieb muss ohne Netzwerk/Connect funktionieren. Klar definierte, policy-geprüfte Transportanforderung wird zur Voraussetzung sobald Remote-Kommunikation besteht. |
| Nostr Relay / Remote Relay / VPN | Optional | Keine Kernfunktion; Ausfall/Widerruf darf lokale Nutzung nicht verhindern. |
| LifeWeaver AI/MCP | Optional | Keine Voraussetzung für lokale Apps, Health oder Plattformstart. |
| Marketplace, Cloud-Sync, Push, kommerzieller VPN | Optional und separat freizugeben | Verursacht externe Abhängigkeit, Metadaten-, Rechts- und Betriebsrisiko. |

### Systemgrenzen

- **LifeLedger Shell/Apps:** UI, Workflow, Navigation, app-spezifische,
  nicht-health fachliche Regeln. Kein FHIR-Mapping, kein Health-Sync, keine
  Connectoren, keine AI-Provider-Integration und kein direkter Datenbankpfad.
- **Platform Host:** Identity/Sessions/Policy, Capability Gate, Step-up,
  Crypto/Key handles, App-/Service-Registry, lokale Secure Storage Vermittlung,
  Notifications API, Audit, Event Bus, Upgrade-/Revocation-Koordination.
  Keine Health-Modelle oder Geschäftsworkflows.
- **VitaFabric:** ausschließlicher Gateway/Owner für Health Data,
  FHIR R4/Profile, Provenienz, Import/Connectoren, Health-Datenqualität,
  Health-Sync-/Konfliktsemantik und kontrollierte Speicherung.
- **LifeWeaver:** optionale AI/MCP/Agenten/RAG; bekommt Daten nur über
  VitaFabric und konkrete Consent-/Capability-/Purpose Checks.
- **Application Domains:** jede Nicht-Health-App besitzt ein versioniertes,
  eigenes Datenmodell und Datennamespace, aber keinen Direktzugriff auf
  Plattformdateien/DB. Secure Storage nimmt opaque/encrypted objects entgegen;
  Domänenservice interpretiert die fachlichen Inhalte.
- **Connect Service:** optionale Netzwerksteuerung/Proxy/VPN-Adapters,
  keine Gesundheitsinhalte und keine Benutzer-/Marmot-Schlüssel.
- **Relay:** speichert nur anwendungsspezifische Events/Ciphertext. Keine
  MLS-/Marmot-Entschlüsselung.

### Technische Auswahl (PROPOSAL)

| Technologie | Empfehlung | Nutzen | Kosten / Blocker |
| --- | --- | --- | --- |
| Tauri 2 | Bestehender Windows-Slice fortsetzen; Desktop-Shell und nativer Host. | Kleinere lokale App, direkter OS-Host, aktueller Code. | Tauri WebView ist keine Hardware-Enklave. Native Service/IPC, signing, update, platform APIs und Same-User-Isolation müssen separat geprüft werden. |
| React + TypeScript | Shell-/Web-UI am Desktop weiterverwenden; gemeinsame Manifest-/Design-/Contract-Schicht über Clients, nicht zwingend identische Views. | Vorhandene React-UI, starkes Ökosystem und Web-Distribution. | Untrusted JS im privilegierten WebView ist nicht ausreichend isoliert; Browser-Speicher ist kein dauerhafter hardwaregeschützter Key Store. |
| Flutter | Mobile Client als eigenständige native Implementierung weiter bewerten, weil `frontend-mobile` dies vorsieht. | Plattformnative UI, Mobile APIs und Accessibility-Möglichkeiten. | Noch kein Client/ADR; geteilter App-Code/Manifest und i18n brauchen explizite Verträge, keine Annahme einer identischen Component-Runtime. |
| WASM Component Model / Wasmtime | Kandidat für isolierte, nicht-UI Plugin-Logik auf Hosts, wo Ressourcen-/Importgrenzen nachweisbar sind. | Capability-basierte Imports und begrenzte Runtime-Schnittstelle. | RFC-0006 ist Draft; kein Plugin-Host. Kein automatischer OS-/Side-channel-Schutz; Mobile, Browser, native UI, FFI und Performance benötigen Machbarkeitsnachweis. |
| FastAPI | Beibehalten als bestehende Slice-/Prototyp-Komposition, nicht als vorentschiedener universeller privilegierter Daemon. | Vorhandene API/Tests/OpenAPI. | Python-Umgebung, Prozessstart, lokale IPC, Packaging und Same-User-Angriffspfad müssen stabil und gering privilegiert sein. Core-Service-Boundary noch nicht beschlossen. |
| Rust Host | Bestehende Tauri-/Marmot-Rust-Bereiche als Kandidat für privilegierte native Funktionen evaluieren; keine pauschale Rewrite-Vorgabe. | Native Integration, bestehender Code und Marmot-Host. | Ein weiterer Prozess/Service, FFI, Speicher-/Concurrency-Fehler, Build-/Lizenzkomplexität und Migration erhöhen Aufwand. ADR muss messbare Kriterien haben. |

**Abgelehnte Abkürzungen:** Ein monolithischer Core, der UI, FHIR,
Connect/VPN, Relay, Apps und AI umfasst; eine direkte DB pro Plugin; ein
gemeinsamer Schlüssel aller Apps; beliebige React-Komponenten in einer
privilegierten WebView; ein stiller Direct-Fallback für privacy-required
Transporte. Diese Optionen verletzen Grenzen oder vergrößern die TCB unnötig.

### Vergleichende Bewertung der Optionen

Vorläufige qualitative Bewertung für einen kleinen Open-Source-Maintainer-
Kern (ungefähr vier FTE), Windows zuerst und keine verpflichtende Cloud.
`5` bedeutet günstig bzw. stark; bei „Komplexität“ und „Betrieb“ bedeutet das
geringe Belastung. Bewertungen sind Screening, keine Benchmark oder
akzeptierte Architekturentscheidung.

| Option | Sicherheit | Datenschutz | Komplexität | Wartbarkeit | Performance | Plattformbreite | Interop | Aufwand | Betriebsaufwand | Vendor-Neutralität | Erweiterbarkeit | Empfehlung |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Tauri/React Desktop + Flutter Mobile + versionierte gemeinsame Contracts | 4 | 4 | 3 | 4 | 4 | 4 | 4 | 3 | 4 | 4 | 4 | Ausgewogen; mobile UI bleibt eigenständig und muss geprüft werden. |
| React/WebView überall (inkl. Mobile Wrapper) | 2 | 3 | 4 | 3 | 3 | 3 | 4 | 4 | 4 | 3 | 3 | Nur wenn native Security-/Background-APIs nachgewiesen; keine Default-Empfehlung. |
| Flutter überall | 4 | 4 | 3 | 4 | 4 | 3 | 4 | 3 | 4 | 3 | 4 | Gute Alternative; erst Web-/Accessibility-/Plugin-Support evaluieren. |
| WASM/Wasmtime für nicht-UI Plugin-Logik | 4* | 4* | 2 | 3 | 3 | 2 | 4 | 2 | 3 | 4 | 5 | Zielkandidat, nur nach Plattform-Isolationstest; *Host selbst bleibt TCB. |
| Native Prozess je Plugin | 3 | 3 | 2 | 3 | 4 | 3 | 3 | 2 | 2 | 4 | 3 | Alternative ohne WASM, nur mit OS-Sandbox und enger Host-API. |
| Container je Plugin | 3 | 3 | 1 | 2 | 2 | 1 | 3 | 1 | 1 | 3 | 3 | Kein Mobile-/Desktop-Default; zu schwergewichtig. |
| FastAPI als bestehende Slice-Komposition | 3 | 3 | 4 | 4 | 3 | 3 | 5 | 4 | 4 | 3 | 3 | Für begrenzten Slice fortsetzen; kein automatischer Plattform-Daemon-Entscheid. |
| Separater nativer Rust Host/Service | 4 | 4 | 2 | 3 | 4 | 3 | 4 | 2 | 2 | 4 | 4 | Technischer Kandidat; nur bei klarer IPC-/Threat-/Kostenbegründung. |
| Bestehenden gepflegten Relay integrieren | 3 | 3 | 4 | 3 | 4 | 4 | 4 | 3 | 3 | 2 | 3 | Bevorzugt gegenüber eigener Relay-Implementierung; Auswahl steht aus. |
| Eigenen Relay schreiben | 2 | 2 | 1 | 1 | 3 | 3 | 2 | 1 | 1 | 4 | 4 | Nicht empfohlen, solange bestehende Implementierung Anforderungen erfüllen kann. |
| Lokale Benachrichtigung ohne Push | 4 | 5 | 4 | 4 | 4 | 3 | 2 | 4 | 4 | 5 | 3 | Datenschutzfreundlicher Basisweg; mobile Hintergrundzustellung begrenzt. |
| Opaque APNs/FCM Wake-Hint (optional) | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 2 | 2 | 3 | Optional; Provider sieht Timing/Identifier, keine Nachricht/Health-Inhalte. |
| App-Proxy vor systemweitem VPN | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | MVP-Reihenfolge; schützt nur explizite App-Aufrufe. |
| Systemweites VPN / native OS extension | 3 | 2 | 1 | 2 | 3 | 1 | 3 | 1 | 1 | 3 | 3 | Später; OS-Berechtigung, Leak- und Rollback-Nachweise erforderlich. |

Die Bewertung begründet eine inkrementelle Plattform- und Prozessgrenze,
nicht die Annahme, dass Tauri, Flutter, Rust oder WASM bereits den
Sicherheitsnachweis liefern. Eine unabhängige OS-/Security-Prüfung kann die
Rangfolge ändern.

## 3. Application Shell und Erweiterungsverträge

### Registries

Ein lokales, signiertes App-Manifest deklariert: stabile App-ID, Hersteller,
SemVer, Manifest-/API-/WIT-Version, Paket-Digest/Signatur, Typ, unterstützte
Clients, Locale-Ressourcen, Routes (ID und lokalisierte Beschriftungs-Keys),
Settings-Schema, Capability-Anfragen, Optionale/erforderliche Abhängigkeiten,
Data-Domain-ID, Notification-Typen und Update-/Migration-Plan. Ein Manifest
ist **Deklaration, keine Autorisierung**. Freigabe entsteht durch Host-Policy
und Consent; unbekannte Capabilities führen zur Ablehnung.

- **Application Registry:** Installiert, aktiviert, blockiert, defekt,
  deaktiviert oder entfernt; Pakete lokal verfügbar/offline. Kein
  stiller Download fehlender Abhängigkeiten. Lockfile pinnt Version und Digest.
- **Navigation Registry:** nur registrierte, namespaced, konfliktgeprüfte
  Routen. Shell rendert auf Desktop-Seitenleiste/Hamburger, Mobile Drawer/
  Bottom Navigation und Web-responsiv; keine App kann Shell/Policy-Routen
  überschreiben.
- **Settings Registry:** deklarative, typisierte Schema-Felder mit
  `scope`, Version, Locale-Key, Sensitivitätslabel und Verschlüsselungs-
  Richtlinie; Secrets ausschließlich via Key Broker/credential handle.
  Migration nur App-namespace, atomar, rollbackfähig.
- **Notification Registry:** namespaced Event-Typen und `public/generic`,
  `private`, `sensitive` Klassen. Lock-Screen-Ausgabe erhält keine
  sensiblen Details.
- **Lifecycle:** install → verify → resolve dependencies → authorize →
  staged migration → activate → health check → atomic switch. Disable stoppt
  Handler/Jobs/Subscriptions, widerruft Sessions/Capabilities, behält
  verschlüsselte Nutzerdaten. Deinstallieren löscht Daten nur mit expliziter,
  bestätigter und rückrollbarer/exportierbarer Policy.

### UI-Isolation

Desktop Core und Shell bilden die Trusted UI. App-Pakete sollen im MVP nur
declarative Routes/Settings und capability-gesteuerte API-Aufrufe beitragen.
Ausführbare, fremde UI-Module bekommen eine separate WebView-/Prozess- oder
nachweislich isolierte Rendering-Grenze; kein Zugriff auf Tauri Commands,
Tokens, lokale URLs, Schlüssel oder Host-Dateien. Der WASM Plugin Host ist
für UI nicht automatisch geeignet. Für Mobile/Web gilt eine getrennte
Client-Grenze; Plattform-APIs laufen durch systemeigene Permissions.

### Accessibility und i18n

Ziel: WCAG 2.2 AA für unterstützte Web-/Desktop-UI und entsprechende
plattformspezifische Accessibility-Prüfung bei Mobile. Anforderungen umfassen
Tastatur-/Screenreader-Navigation, Fokusreihenfolge und Sichtbarkeit,
Kontrast, Vergrößerung/Responsive Reflow, Touch target spacing, Fehler-
Hinweise, reduced motion und Status nicht allein über Farbe. Deutsch und
Englisch sind erste Pflicht-Locale; keine UI-Strings im Modulcode, Locale-
aware Datum/Zeit/Zahlen/Einheiten, Zeitzone pro Anzeige und
Locale-/DST-Negativtests. WCAG-Erfüllung erfordert sowohl automatisierte als
auch manuelle Tests.

## 4. Security Workspace, AuthN/AuthZ und Key Domains

### Trust model

Ein „Secure Workspace“ ist ein **logischer, hostkontrollierter,
verschlüsselter Anwendungsraum**, kein Hardware-Enklave-Versprechen.
Prozess-/Sandboxgrenzen begrenzen Plugin-Rechte, Hardware-Keys können
Schlüsselmaterial im Ruhezustand schützen, OS/UI können aber im laufenden
Prozess Daten sehen. Screenshot, Accessibility APIs, Clipboard, GPU,
Crashdump, Swap, Malware, lokale Admin-/Kernel-Akteure und User selbst
bleiben kontextabhängige Risiken. UI-Maskierung ist keine
Verschlüsselungsgrenze.

### Begriffe und Flow

- **Authentication:** Identität/Authenticator beweisen.
- **Authorization:** Policy entscheidet konkreten Vorgang und Ressource.
- **Consent:** zweck-/scopebezogene Einwilligung, bei Health weiterhin Pflicht.
- **Capability:** vom Host durchgesetztes enges technisches Recht.
- **Encryption:** Vertraulichkeit/Integrität gespeicherter oder übertragener
  Inhalte; ersetzt keine Policy.
- **KDF / wrapping / key storage:** Schlüssel erzeugen, getrennt verpacken
  und unter OS/hardware-/recovery-Mechanismen halten.
- **Session:** zeitbegrenzte, widerrufbare Authentisierung; nur der
  Plattformhost validiert sie.

Jede Anfrage folgt `Identity → Consent (falls einschlägig) → Capability →
Policy/Purpose → Resource Access → Audit`. Fehlt ein Ergebnis oder ist
Pflichtdienst nicht erreichbar, `DENY`. UI-Sperre kann UX bieten, aber nicht
autorisieren.

### Step-up (PROPOSAL für spätere Verträge)

Vorgeschlagene Baseline: primäre lokale Authentifizierung mit User
Verification; Offline-Authentisierung muss vollständig lokal auswertbar sein.
Step-up-Grant ist zweck-, Ressourcen-, Session- und einmalgebunden, maximal
5 Minuten alt und verbraucht sich bei erfolgreicher Aktion. Standard-Sitzung:
15 Minuten Inaktivität, absolute 12 Stunden; Vault-Domain: 5 Minuten
Inaktivität. Bei Lock, OS-Sperre, Nutzerwechsel, Credential-Änderung,
Consent-/Capability-Widerruf, Restore, Fehler oder Device Revocation werden
Sessions/Secrets sofort verworfen. Konkrete Werte sind `PROPOSED`, vor
Akzeptanz gegen Anwendungsrisiko/UX zu prüfen.

Immer Step-up: Schlüssel-/Recovery-Verwaltung, Backup/Export/Restore,
Connect-/VPN-Administration, Sicherheitsrichtlinien, Credential-/Device-
Management, Consent-Veränderung mit Gesundheitsdatenzugriff. Passwortmanager
fordert bei Autofill/Export/Änderungen eine eigene Vault-Policy.

Passkey/WebAuthn beweist Authentisierung, ist kein Datenverschlüsselungs-
schlüssel. Synchronisierte Passkeys können Cloud-/Device-Verfügbarkeit
benötigen und sind nicht immer hardwaregebunden. Ein lokaler Windows Hello
Faktor ist nicht zwingend unabhängig von einem Windows-Passkey. FIDO2
Security-Key mit UV kann starke hardwaregestützte Authentisierung sein, aber
verhindert keine kompromittierte OS-Session. TOTP ist offlinefähig, jedoch
phishing-anfällig und uhrabhängig. MFA verlangt unabhängige Faktoren;
zwei Gesten am gleichen synchronisierten Provider sind nicht automatisch
unabhängig.

Login-Recovery-Codes dürfen Authentifizierung neu herstellen, aber nicht
Gesundheitsdaten entschlüsseln. Backup-Recovery-Credentials dürfen Daten
entschlüsseln, aber keine Session begründen. Verlorene Schlüssel ohne
gültigen Recovery-Weg sind nicht „zurücksetzbar“ ohne Vertraulichkeitsverlust.
Es gibt keinen Master Key oder Support-Backdoor.

### Schlüssel-/Verschlüsselungsmodell (PROPOSED, Vertragskonflikt offen)

1. Pro Datenobjekt random 256-bit DEK; vorhandene Security/Storage Contracts
   verlangen AES-256-GCM für Health-, Backup- und Sync-Objekte. Unique
   96-bit nonce je Schlüssel/Objekt, authentifizierte AAD (domain ID,
   object ID, type/version, key version), CSPRNG plus dokumentierte
   Kollisions-/Nutzungsgrenzen und Integrity-fail closed.
2. Domain-spezifische zufällige Key Encryption Keys (KEK) bzw. Schlüssel-
   Hierarchie: `health`, `messenger`, `vault`, `office`, `connect-service`.
   App-Schlüssel dürfen nicht wiederverwendet werden. Key Broker stellt
   opaque, scope-beschränkte Operationen bereit; Module erhalten kein rohes
   DEK/KEK. Relay-/Nostr-/MLS-Signatur- und Gruppenmaterial bleibt getrennt.
3. HKDF-SHA-256 nur für kontextgebundene Ableitung aus hochentropischem,
   zufälligem Root-Material mit eindeutigen labels/context; **niemals** als
   Passwort-KDF oder Ersatz für Argon2id. Passwörter nutzen Argon2id und
   versionierte Parameter; AEAD-Wrapping hat eigene, eindeutige Nonces und
   purpose/domain AAD. TLS 1.3 schützt den Kanal, nicht Storage und nicht
   Endpunktkompromisse.
4. OS keystore (TPM, Secure Enclave, Android Keystore/StrongBox, Credential
   Manager) kann KEK-Wrapping unterstützen, ist pro Gerät/Funktion optional
   und keine plattformweite Garantie. Offline/Recovery-Wrapping ist getrennt
   und von Benutzer aufbewahrt; Backup enthält keine Klartextschlüssel.
5. Rotation hat Zwei-Phasen-Commit: neue Wrapper/Version erstellen,
   verifizieren, alle erforderlichen Objekte migrieren, Backup/rollback
   verfügbar halten; erst dann alte Version widerrufen. Offline-Geräte und
   alte Backups verlängern den Bestand alter Schlüssel, daher kann Rotation
   nicht augenblicklich alle Kopien löschen.

**BLOCKER:** Die aktuell dokumentierte Sprint-03-Vorgabe eines gemeinsamen
DEK für den geschützten Slice widerspricht einer Aufteilung auf fünf
Key-Domains. Bestehende Schlüsselverträge bleiben maßgeblich, bis der
Owner/Architecture Review sie ändert. Eine Domainaufteilung erfordert eine
formale Vertragsänderung, Format-/Migrations-/Backup-/Recovery-Testplan sowie
explizite Versionierung; kein Code wird hiermit beauftragt.

## 5. Process, Storage und Event Architektur

### Process boundaries

Zum aktuellen Slice kann der Tauri Host + lokaler FastAPI Sidecar weiter
innerhalb des Testumfangs betrieben werden. Für zukünftige Drittanbieter ist
dies keine ausreichende Isolation. Zielbild trennt: UI Shell, Trust Host/
Policy Broker, VitaFabric Health Service, app-/plugin runtime, Connect
Service und optionale Relay/notification adapters. Verteilung auf Prozesse
erfolgt nach Threat Model und messbaren IPC-/latency budgets, nicht nach
Microservice-Trend.

IPC: authentisierte lokale Named Pipe/Unix Domain Socket oder plattform-
gleichwertiger Kanal mit peer identity, launch/session binding, explicit
protocol version, request nonce/replay control, size limits, timeout und
audit correlation. Loopback HTTP allein ist kein Authentisierungs- oder
Same-User-Schutz. Plugin-to-plugin calls verboten; host-mediated typed APIs.
Shutdown beendet Subscriptions/Secrets und lässt persistente Writes nur an
definierten Commitpunkten gelten.

### Storage

Health: VitaFabric encrypted objects/SQLite storage abstraction gemäß
Contract. Nicht-Health: je App versioniertes Domain-Schema in separatem,
verschlüsseltem Namespace; Office/Vault-Modelle bleiben eigene Domains,
nicht FHIR. Lokaler Host verwaltet Schlüsselhandles, DB-/Blobzugriffe,
Backup, retention, migrations. Manifest oder Plugin kann kein beliebiges
Dateisystem auswählen. Object metadata muss minimiert werden. Backups
verschlüsselt, versioniert und nach Restore nachweisbar geprüft; Daten-
retention/gelöschte Kopien pro Offline-Sync unresolved.

### Event Bus / APIs

Lokal, offline, versioniert, immutable, idempotent and auditierbar. Nur
opaque IDs und minimierte Metadaten; niemals Health-Inhalt, Token, Secret,
Recovery Key oder privater Schlüssel. Policy/consent wird an tatsächlichem
Datenzugriff erneut geprüft; Eventzustellung ist nie Autorisierung.
Fachlicher VitaFabric Event Store/S-025 ist vom lokalen platform bus getrennt.

## 6. Network/Connect Architektur

### Privacy Transport Framework

Anwendungen deklarieren Kommunikationsziel, Identität/endpoint constraints,
purpose, data class, allowed transport set, minimum security, timeout,
reconnect strategy, traffic/size bounds und whether offline queueing is
permitted. Der Policy Engine wählt nur einen Adapter, der **alle**
Anforderungen erfüllt. Adapter-Capabilities: TCP/UDP, TLS 1.3, remote
endpoint authentication, proxy/tunnel, onion, private-LAN, multicast
(default off), DNS policy, metering, IPv6, background, local/network scope.

- profiles: `DIRECT_TLS`, `LAN_TLS`, `SYSTEM_VPN`, `APP_PROXY`,
  `TOR_REQUIRED`, `RELAY_E2EE`, `OFFLINE_ONLY`.
- Adapterkandidaten umfassen HTTPS/WSS, optional HTTP/3/QUIC, LAN,
  SOCKS5/HTTP CONNECT, Tor, vorhandene System-VPNs, WireGuard und optional
  Tailscale/Headscale. Die Nennung ist keine Support- oder API-Behauptung.
- selection, DNS resolution, route, endpoint identity, cert pinning policy,
  fallback/connection lifecycle and errors are host-owned.
- explicit policy classes: `REQUIRED`, `PREFERRED`, `ALLOWED`; a `REQUIRED`
  transport never silently falls back to a weaker class. Tor DNS and
  endpoint errors stop the connection. An opt-in user change is required
  before a weaker route can be selected.
- no arbitrary `NETWORK_ACCESS` on plugins. Host proxy resolves and
  revalidates destination after DNS/redirect; deny private/LAN target by
  default for external connectors to reduce SSRF/rebinding; local access
  needs separate capability.
- audit records identify app, profile, policy, opaque endpoint, adapter,
  decision and result—not message content, secrets or high-cardinality
  health detail. Diagnostic verbosity is opt-in, local, redacted, bounded
  and retention-limited.

### Connect deployment

**Empfehlung:** Desktop-Installer enthält das Connect-Service-Paket
standardmäßig als deaktivierte, nicht privilegierte Komponente, sofern die
Plattforminstallation dies ohne Netzwerkänderung zulässt. Installation darf
keine Autostart-Registrierung mit Netzwerkzugriff, Route, DNS, Firewall,
Proxy, System-VPN, Default-Route oder VPN-Aktivierung setzen. Aktivierung und
Hintergrundbetrieb erfordern eine verständliche, explizite Nutzerentscheidung;
System-VPN benötigt zusätzlich native OS-Zustimmung. Auf Mobilgeräten werden
OS-konforme Extensions/Services nur aktiviert, wenn die Funktion vom Nutzer
ausgewählt und von der Plattform genehmigt wurde. Ist eine sichere deaktivierte
Installation nicht möglich, wird Connect separat angeboten. Der Dienst kann
autorisierte Ciphertexte empfangen/speichern, wenn die OS-Lifecycle-Regeln
dies erlauben; er kann keine Benutzernachrichten entschlüsseln oder
Benutzerdaten öffnen. Er läuft standardmäßig nicht als Root/Administrator;
privilegierte Netzwerk-Extensions sind getrennte signierte Komponenten.

Transport order proposal: (1) direct TLS for local API/service calls,
(2) LAN/private network with authenticated endpoint and explicit LAN opt-in,
(3) SOCKS5/HTTP CONNECT/user configured proxy as app-only adapter,
(4) Tor for applications that require anonymity, with no Direct fallback,
(5) Nostr relay adapter for protocol-based asynchronous communication,
(6) WireGuard/provider/system VPN adapter only after native OS service and
kill-switch proof, and (7) Tailscale/Headscale or another private-network
adapter only after identity, ACL, routing and account/vendor boundaries are
reviewed. System VPN is later than app-only proxy and not an MVP. Existing
system VPN can remain user-managed and unmodified. HTTP/3/QUIC is an optional
direct-network adapter only where UDP, endpoint identity and failure policy
are supported; ordinary Tor SOCKS is not a generic QUIC transport and must
not trigger a Direct fallback.

No single cross-platform VPN daemon can deliver the requested feature matrix:
Windows system service/driver/WFP and firewall; Linux per-user systemd plus
privileged network namespace/netlink/nftables; macOS LaunchAgent/Daemon and
NetworkExtension/System Extension; Android `VpnService` with user approval
and one active VPN; iOS NetworkExtension app extension/entitlements and
background restrictions. Feature availability/permission is OS/version/
store dependent. Selected-app/system-wide tunneling and split DNS require
native integration and explicit per-platform acceptance.

### Fail-closed handling

Required route unavailable ⇒ no connection; queue only if app contract
allows encrypted offline queue. Connection loss: stop new writes, preserve
durable pending ciphertext, mark state unavailable, bounded backoff with
jitter, no policy downgrade. Tunnel kill-switch claim requires OS firewall/
route test across IPv4/IPv6, DNS, network switch, sleep/wake, crash and
uninstall; app-proxy blocking does not prove system-wide leak prevention.

### Commercial VPN providers

Provider Registry separates verified adapter facts from assumptions:
provider ID, supported API/version, authentication method, subscription/
partner relationship, configuration lifetime, region/endpoint discovery,
credential scope, privacy/legal review, platform availability and last
verification. Public WireGuard config download does **not** imply a public
provisioning API. Current research verifies Proton has user-generated
WireGuard config documentation, but provider APIs/partner entitlements for
Mullvad, Proton and IVPN are not established by this repository or this
review. No account linking, purchase or provider API may be promised until
the provider itself confirms availability and terms. Prefer user-provided
config or handoff to official client as an early option; do not scrape
credential portals. In-app purchasing, commissions, privacy policy, GDPR,
store rules, liability, trademark and AGPL/dependency licensing require
separate legal/store review. Local-first use must not require any provider.

## 7. Nostr / Marmot / Relay architecture

Distinct layers:

1. **Nostr protocol:** signed events, relay request/response, NIP-defined
   kinds and filters.
2. **Marmot/MLS:** group identity, KeyPackages, group state, commit/epoch,
   welcome/member lifecycle, encrypted MLS application messages, replay /
   dedupe inputs. MLS is standardized as RFC 9420; Marmot bindings and
   MIPs remain version-/implementation-dependent and under development.
3. **Transport:** Nostr, relay, Tor/proxy/LAN; handles route and delivery,
   not group keys or FHIR semantics.
4. **Application:** Messenger or LifeLedger device-sync contract, event
   version, payload schema, data retention and conflict rules.
5. **Identity/Authorization:** LifeLedger user/device identity, group
   enrollment, local authorization, capability/consent where data is
   health-related. Nostr public key is not a LifeLedger health authorization.

NIP-01 is the base relay/event format; NIP-17 private messages uses NIP-44
payload encryption and NIP-59 gift wrapping. Legacy NIP-04 is discouraged.
NIP-17 is not MLS group messaging. RFC-0010A's own-device sync scope and
S-024 Marmot path must not be extended to family/community sharing without a
separate contract. The official NIPs index reviewed on 2026-12-19 marks
NIP-EE MLS messaging as superseded/discouraged in favor of Marmot; pin exact
NIP/MIP/revision/SDK in a compatibility matrix before release. Marmot is
still changing, so current API shape is not a stable forever contract.

### Relay choices

Prefer an existing maintained Nostr relay and integrate it behind a narrow
adapter; do not write a relay until requirements prove no maintained option
meets license, storage encryption, event policy, authz, quota, maintenance,
backup/restore and security review. No suitable implementation was validated
in this review; selection is **OPEN**.

| Relay mode | Purpose and additional boundary |
| --- | --- |
| Personal/local | One instance/user; bind local-only by default; no public listeners. |
| Household | Private LAN/Connect scope; per-user/device auth and quota; household membership is not implied by network access. |
| Community | Publicly reachable; abuse/spam and privacy/retention operations need separate governance. |
| LAN | Explicit local-network binding, endpoint identity, no unauthenticated discovery or health identifiers in mDNS/tags. |
| Tor onion | Onion endpoint and Tor-only policy; no clearnet fallback, distinct availability and traffic-correlation risks. |
| Private VPN/Tailscale/Headscale | Access is limited to authenticated private network; VPN membership is not LifeLedger consent or app authorization. |

A local relay is optional, uses separate service and relay-storage keys,
serves ciphertext only, validates envelope/event shape and quotas, enforces
relay authentication/access control, rate limits and spam controls, and does
not possess Nostr-user/MLS key material or decrypt. Retention, storage quota,
backup/restore, key rotation, monitoring, federation and discovery require
separate policies and tests; no federation/discovery is assumed by default.
Household/community federation, Tor Onion and VPN relays are separate
deployment profiles with privacy, anti-abuse and availability gates.

Relay cannot guarantee durable delivery, global order, deletion from other
copies, or invisibility of traffic metadata. Relay storage encryption at rest
protects stored data but not a compromised running service/operator; it does
replace E2E encryption. Receiver must validate signature/group epoch,
authorization, replay/duplicate, schema and limits before applying. Key
rotation/removal affects future group epochs, not plaintext already received
or offline devices.

## 8. Notification model

Module emits a typed, versioned intent: opaque event/reference, app ID,
privacy class, dedupe key, expiry, user-visible generic title/body key,
deep link (namespaced, no secret), and required unlock/action policy. Host
authorizes, persists a minimal local envelope, performs dedupe, localizes,
and maps to OS channel. Any detail above generic content is fetched only by
the app after unlock and renewed Consent/Capability checks.

APNs/FCM payload is only opaque wake hint or privacy-safe generic notice;
remote push provider can see delivery identifiers/timing. Push tokens are
secrets. If OS is locked, show generic message without sender/text/health
details or suppress entirely per user choice. An encrypted Marmot message
can be received/stored by a background client if OS permits, but the
notification service must not obtain MLS keys solely to preview/decrypt it.
Delivery is best-effort, not guaranteed (especially iOS background,
force-quit, battery/network restrictions). Offline messages stay queued by
relay/group contract and are fetched/decrypted after user unlock.

## 9. Representative applications / readiness

| App | Platform services / capabilities | Storage + keys | Auth, background, sync, OS dependencies |
| --- | --- | --- | --- |
| Password Manager | Shell, AuthN/step-up, Key Broker, Secure Storage, audit, browser integration broker, notifications optional. Capabilities: own vault read/write, clipboard/autofill, export. | Isolated vault namespace; independent random Vault DEK/KEK. Passkeys remain OS/provider-managed credentials; never export private keys from OS. | Very short vault idle-lock; reauth on vault unlock/export/credential changes. Desktop browser native messaging/extension; mobile autofill extension; backup recovery independently tested. |
| Calendar | App registry/navigation/settings, local scheduler, Notification API, transport/CalDAV adapter, secure storage. Read/write own calendar, subscribe notifications. | Calendar-only encrypted domain; iCalendar items and timezone metadata; independent keys. | Offline recurrence/timezone, DST and duplicate sync tests; notifications best-effort; CalDAV consent and endpoint policy. |
| Contacts | Shell, Secure Storage, import/export, transport, optional notification. Contacts API, permission per book and fields. | vCard/CardDAV namespace, separate key. | OS address-book permission only if explicitly integrated; stable IDs, merge/conflicts, sync and deletion markers. |
| Tasks/ToDos | Scheduler, Settings, Notification API, local domain store, optional transport. | Separate task namespace/key; offline recurrence/due date. | OS background alarms not exact/guaranteed; user timezone, DST, dedupe/replay and cross-device conflict tests. |
| Messenger | Nostr client, Marmot/MLS engine, Relay/Transport API, Notification API, identity/key broker. | Separate Nostr identity, device signing keys, MLS state, message cache; relay keys separate. | Step-up for key/device/group management; background fetch best-effort; group epoch/rotation, dedupe/replay, offline recovery and NIP/MIP interoperability. |
| Health Record | VitaFabric, FHIR R4, consent, capability, provenance, audit, storage, backup/restore. | Existing Health-domain content, AES-GCM object/backup contract; domain key isolation blocked by current shared-DEK contract. | MFA/step-up for sensitive export/restore, offline local access per consent rules, VitaFabric conflict handling; no direct app DB. |

Readiness requires each scenario to pass against the same registry, Host API,
policy, key, storage, lifecycle and test contracts; merely having a manifest is
not enough.

## 10. Required Mermaid diagrams

### System Context

```mermaid
flowchart LR
  User[User] --> Shell[LifeLedger Shell]
  Shell --> Host[Platform Host]
  Shell --> Apps[Applications]
  Apps -->|Health requests| VF[VitaFabric]
  VF --> FHIR[FHIR R4 and provenance]
  VF --> Store[Encrypted health storage]
  Apps -->|Non-health domain API| Domain[App domain services]
  Domain --> SecureStore[Host Secure Storage]
  Host --> Identity[Identity / Policy / Consent]
  Host --> Notify[Notification API]
  Host -. optional .-> Connect[Connect Service]
  Connect -. optional transport .-> Relay[Nostr relays / remote services]
  Apps -. optional .-> LW[LifeWeaver]
  LW -->|authorized health access only| VF
```

### Component Architecture

```mermaid
flowchart TB
  subgraph TrustedHost[Trusted platform host - proposal]
    UI[Shell: routes, settings, locale]
    Registry[App and dependency registry]
    Policy[Identity, consent, capability, step-up]
    KeyBroker[Key broker and secure storage API]
    Bus[Local versioned event bus]
    Audit[Audit and diagnostics]
    Notify[Notification broker]
  end
  subgraph Domains[Separately owned domains]
    Health[LifeLedger Health UI]
    VF[VitaFabric gateway / FHIR]
    PIM[Calendar, Contacts, Tasks, Notes]
    Vault[Password Vault]
    Messenger[Messenger]
  end
  subgraph Optional[Optional services]
    WASM[WASM plugin host]
    Connect[Connect / transport adapters]
    Relay[Ciphertext relay]
    LW[LifeWeaver]
  end
  UI --> Registry
  Health --> Policy --> VF
  PIM --> KeyBroker
  Vault --> KeyBroker
  Messenger --> Policy
  VF --> Audit
  Registry --> WASM
  Messenger --> Connect --> Relay
  VF --> LW
```

### Trust Boundaries

```mermaid
flowchart LR
  subgraph TB1[Untrusted external inputs]
    Plugin[Third-party package]
    Network[Network, relay, provider]
    UserFiles[Imported file]
  end
  subgraph TB2[OS security boundary]
    OS[Operating system / kernel / local administrator]
  end
  subgraph TB3[LifeLedger trusted host boundary]
    Host[Host policy, key broker, audit]
    UI[Trusted shell]
    Module[Restricted app/plugin runtime]
  end
  subgraph TB4[Data owner boundaries]
    VF[VitaFabric Health domain]
    Vault[Password Vault domain]
    Other[Other app domains]
  end
  Plugin -->|signed manifest is not trust| Module
  Module -->|typed host imports only| Host
  Host --> VF
  Host --> Vault
  Host --> Other
  Network -->|untrusted ciphertext/events| Host
  UserFiles -->|validate then import| VF
  OS -. can inspect/compromise runtime .-> Host
  OS -. can inspect/compromise runtime .-> Module
```

### Health Data Flow

```mermaid
sequenceDiagram
  participant App as Health UI
  participant Host as Host Policy
  participant VF as VitaFabric
  participant Crypto as Key Broker
  participant Store as Encrypted Storage
  App->>Host: typed operation + session
  Host->>Host: identity, consent, capability, purpose
  Host->>VF: authorized request
  VF->>VF: FHIR profile, provenance, validation
  VF->>Crypto: encrypt/decrypt request for Health domain
  Crypto-->>VF: opaque operation result
  VF->>Store: encrypted object only
  Store-->>VF: ciphertext / opaque metadata
  VF-->>App: authorized, minimized result
```

### Authentication Flow

```mermaid
sequenceDiagram
  actor User
  participant UI as Shell
  participant Host as Trusted Host
  participant Auth as Local Authenticator
  participant Policy as Policy / Consent
  participant App as Application
  User->>UI: Unlock / request sensitive action
  UI->>Host: purpose-bound request
  Host->>Auth: verify selected local factor(s)
  Auth-->>Host: proof + user verification result
  Host->>Host: enforce session, expiry, replay and lock state
  Host->>Policy: identity, consent, capability, resource scope
  Policy-->>Host: allow or deny
  Host-->>App: one-use operation grant (not raw credential)
  App->>Host: invoke authorized host API
  Host->>Host: consume grant and audit
```

### Key Access Flow

```mermaid
flowchart TD
  Password[Password / passkey / OS user verification] --> AuthN[Authentication only]
  AuthN --> Session[Host session]
  Session --> Policy[Consent + Capability + purpose]
  Policy --> KeyBroker[Key Broker]
  KeyBroker -->|opaque scoped handle| Domain[Health / Vault / Office / Messenger]
  Domain --> ObjectKey[Domain/object DEK]
  ObjectKey --> Envelope[AEAD object envelope]
  Recovery[Independent recovery credential] -->|separate wrapper| KeyBroker
  RelayKey[Relay storage key] -. never user DEK .-> Relay[Ciphertext Relay]
  MLS[MLS group epoch keys] -. never Health DB key .-> Message[Messenger payload]
```

### Nostr / Marmot Message Flow

```mermaid
sequenceDiagram
  participant Sender as Sender App
  participant MLS as Marmot / MLS client
  participant Transport as Nostr transport
  participant Relay as Relay (untrusted)
  participant Receiver as Authorized recipient
  Sender->>Sender: app payload + policy check
  Sender->>MLS: encrypt in current group epoch
  MLS-->>Transport: encrypted MLS bytes + routing envelope
  Transport->>Relay: publish signed Nostr event
  Relay->>Relay: validate size, auth policy, quota; store ciphertext only
  Relay-->>Transport: delivery / event
  Transport->>MLS: candidate ciphertext
  MLS->>MLS: verify group epoch, signature, replay and dedupe
  MLS-->>Receiver: decrypt only after authorization/unlock
```

### VPN Connection Flow

```mermaid
sequenceDiagram
  actor User
  participant App
  participant Policy as Transport Policy
  participant Connect as Connect Service
  participant OS as Native OS VPN boundary
  participant Network
  App->>Policy: required profile + endpoint identity
  Policy->>Policy: filter adapters against REQUIRED constraints
  Policy->>User: request explicit OS/system VPN consent if needed
  User-->>OS: approve/deny native permission
  OS-->>Connect: scoped tunnel interface
  Connect->>Network: authenticated tunnel / DNS policy
  Network-->>Connect: tunnel state
  Connect-->>Policy: connected, degraded or failed
  alt required transport fails
    Policy-->>App: fail closed; queue only if allowed
  else valid adapter
    Policy-->>App: approved transport handle
  end
```

### Notification Flow

```mermaid
sequenceDiagram
  participant App
  participant Host as Notification Host
  participant Queue as Local encrypted queue
  participant OS as OS notifications
  participant Push as APNs/FCM (optional)
  App->>Host: versioned intent + privacy class + dedupe key
  Host->>Host: permission, consent, policy, lock/privacy check
  Host->>Queue: store minimized opaque intent
  Host->>OS: generic or unlocked local notification
  Push-->>Host: opaque wake hint (best-effort)
  Host->>Queue: fetch ciphertext only if OS permits
  Note over Host,OS: No plaintext message/health detail is pushed or rendered while locked
```

### Application Lifecycle

```mermaid
stateDiagram-v2
  [*] --> Discovered
  Discovered --> Verified: signature, digest, manifest
  Verified --> Authorized: policy and user approval
  Authorized --> Staged: dependency lock and data backup
  Staged --> Active: migrations + health check pass
  Staged --> RolledBack: migration/health check fails
  Active --> Disabled: stop jobs, revoke sessions, remove subscriptions
  Disabled --> Active: reauthorize and health check
  Disabled --> Removed: explicit uninstall
  Removed --> [*]
```

### Deployment Topology

```mermaid
flowchart TB
  subgraph Device[User device]
    Shell[Shell UI]
    Host[Trusted host]
    VF[VitaFabric]
    Domains[App domain services]
    DB[(Encrypted local storage)]
    Connect[Optional user service]
    RelayLocal[Optional local ciphertext relay]
    Shell --> Host
    Host --> VF
    Host --> Domains
    VF --> DB
    Domains --> DB
    Connect -. authorized ciphertext only .-> RelayLocal
  end
  RelayRemote[Optional remote relay / VPN / proxy]
  Provider[Optional external provider]
  Connect -. TLS / Marmot / policy .-> RelayRemote
  Domains -. user consent + scoped request .-> Provider
  OS[OS Key Store / native network extension] --> Host
  OS --> Connect
```

## 11. Fehlerverhalten, Testing und Migration

- **Deny:** policy, key broker, audit-critical commit, capability, consent or
  profile unavailable → deny protected operation; report explicit generic
  error, do not return success-shaped empty data.
- **Offline:** core shell and installed app work without Marketplace/cloud.
  Remote features queue only encrypted payloads, with bounded storage, expiry
  and user-visible backlog. Unverified revocation for an offline device
  cannot be claimed as immediate.
- **Audit:** immutable security event envelope and atomicity rules per
  contract; no sensitive content. An audit failure policy is per operation;
  authentication may have an independent report path as existing contract
  defines; never claim an event was recorded if storage/report path failed.
- **Migration:** app settings/schema and packages staged and rollbackable;
  domain key/schema migration runs only after authentication and authorized
  decryption. Platform upgrades do not rewrite Health data; VitaFabric-owned
  client migration only. No silent test data removal.
- **Testing:** synthetic fixtures only; positive, negative, integration,
  restart/recovery, offline, multi-client, localization, WCAG manual, resource
  and performance tests; platform-specific network/IPC key storage tests.
  Reference hardware and budgets must be recorded before app/plugin release.
- **Release:** complete threat model, code review, independent security
  review, dependency/license/SBOM, reproducible/signature verification,
  installer upgrade/rollback, tested restore, documented residual risks,
  explicit human approval. Docs never substitute for evidence.

## 12. Performance and operational side effects

Per-request identity/consent/capability checks, audit, FHIR validation,
AEAD wrapping, sandboxing and event deduplication increase CPU/IO, startup
time and memory. Do not remove checks to meet budgets; define hardware,
dataset, p50/p95/p99 thresholds and fail criteria first. Windows Slice already
documents a 66.50-second SQLCipher integrity test on a CI runner, 100-MiB
document buffering and 10-GiB backup staging costs. Mobile background limits,
WASM startup and network-proxy DNS checks add latency. Notification queue
and relay quotas need storage bounds. Every proposal must measure rather than
assume negligible overhead.

## 13. Offene Fragen

- Which host process owns policy/key APIs on each target, and how is peer IPC
  authenticated beyond a loopback secret?
- How does a generic encrypted domain store coexist with each app's own data
  contract without moving Health out of VitaFabric?
- How will the single-DEK Slice contract transition to app-domain key
  isolation, if approved?
- What Wasmtime/WASI/API versions and platform combinations can be supported
  and independently tested?
- Which maintained relay and Marmot binding is selected, with pinned versions
  and interoperable vectors?
- Which notification semantics are acceptable when iOS/Android suppress
  background work?
- Which VPN provider operations are contractually available and allowed by
  each app store / jurisdiction?
