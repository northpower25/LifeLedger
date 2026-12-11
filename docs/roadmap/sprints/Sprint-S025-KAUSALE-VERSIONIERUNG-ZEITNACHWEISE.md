# Sprint S-025: Kausale Versionierung und Zeitqualität

**Status:** Vorschlag, nicht implementiert. **Reihenfolge:** vor der weiteren
fachlichen Multi-Device-Sync-Implementierung in S-024, obwohl die Nummer
höher ist. Der vorhandene Marmot-Testclient bleibt ein separater
synthetischer Prototyp. Dauer und Aufwand werden erst nach Scope- und
Technikprüfung geschätzt; keine Releasezusage.

**Grundlage:** [RFC-0021](../../../rfc/0021-causal-versioning-and-time-evidence.md),
RFC-0005, RFC-0010/0010A, RFC-0013 und RFC-0017. Alle hier beschriebenen
Implementierungen sind künftige Arbeit; die Erstellung dieses Dokuments
verändert keinen Anwendungscode und gibt keine echten Gesundheitsdaten frei.

## Ziel

Die lokale VitaFabric-Grundlage für eindeutig identifizierte, kausal
verknüpfte Änderungen und reproduzierbare Projektionen herstellen; Zeit
getrennt als qualifizierte, fehlertolerante Beobachtung behandeln. Ein
deterministischer Test mit zwei isolierten lokalen Stores simuliert Geräte und
Zustellreihenfolgen **ohne Nostr als Voraussetzung**. Danach kann S-024 den
separaten Marmot-Adapter auf den freigegebenen Vertrag aufsetzen.

## Umfang und Reihenfolge

1. **Vertrag und Scope:** Einen synthetischen Ressourcentyp als ersten
   Durchstich auswählen; Ereignistypen, Operationen, kausale Eltern,
   Sequenz-Stream, Projektion, Integrität, Autorisierung, Replay und
   Kompatibilität in einem ausführbaren Schema mit Testvektoren festlegen.
   Lokaler Event-Bus bleibt gesundheitsdatenfrei und vom fachlichen Store
   getrennt. Bestehende FHIR- und Sicherheitsverträge bleiben maßgeblich.
2. **Lokaler Store:** Append-only fachliche Events, gesicherte Geräteinstanz,
   transaktionale Sequenzvergabe, geschützte Persistenz, Projektion,
   Audit und Outbox atomar umsetzen. Integritäts- und Zugriffsprüfungen dürfen
   nicht durch Replay oder Plugin-Schnittstellen umgangen werden.
3. **Kausaler Projektor:** Fehlende Eltern parken; Duplikate idempotent
   behandeln; Nebenläufigkeit erkennen. Nur ausdrücklich freigegebene
   unabhängige Operationen deterministisch zusammenführen; nicht mergebare
   Varianten gemäß RFC-0010 erhalten. Löschungen und Widerrufe beachten.
4. **Zeitqualität:** Lokale UTC-Beobachtung und monotone Messung getrennt
   halten; `unverified`, `estimated`, `stale`, `unavailable` sowie Ursachen
   erfassbar machen. Offline und bei Uhrsprüngen weiterarbeiten, ohne Zeit als
   Kausalitätsentscheidung zu nutzen. Eine externe NTS-Abfrage erst nach
   Entscheidung über Quelle, Zustimmung, Quorum, Grenzwerte und Datenschutz
   implementieren; bis dahin kein bestätigter Online-Zeitstatus.
5. **Migration und Recovery:** Bestehenden lokalen Testbestand als
   gekennzeichnete Baseline importieren, ohne Historie zu erfinden.
   Kompatibilität zu `lifeledger.patient.v1`, ungesendeter Outbox,
   Migrationsabbruch, Backup-Restore, Geräte-Epoch und Rollback spezifizieren
   und mit synthetischen Fixtures prüfen.
6. **Zeitbelege als Entwurf:** Schnittstelle, Datenminimierung,
   Beweisverifikation und Testvektoren für spätere RFC-3161-Belege
   spezifizieren; kein produktiver TSA-Dienst und keine externe Übermittlung
   ohne Freigabe. Belege sind unabhängig vom unveränderlichen Ursprungsevent.

## Nicht im Umfang

- Neue Nostr-Sync-Logik, Nostr als Zeitautorität oder behauptete
  Relay-`received_at`-Nachweise.
- Live-TSA als Voraussetzung, Bitcoin-Verankerung, Familien-/Arztfreigaben,
  Medizinprodukttauglichkeit oder echte Gesundheitsdaten.
- Vollständige FHIR-Abdeckung, pauschaler Array-/Feld-Merge, LWW für
  klinische Daten, unbewiesene Replay-Garantien über öffentliche Relays.
- Synchronisierung von PDF-/Dokument-Blobs; dafür folgt ein eigener
  verschlüsselter Storage-/Transportvertrag.

## Akzeptanzkriterien

- A erzeugt und ändert eine synthetische Ressource offline; Replay allein
  aus der freigegebenen Baseline und sämtlichen erlaubten Events ergibt auf
  beiden simulierten Geräten dieselbe Projektion.
- Vorgänger vor/nach Kind, Duplikate, verzögerte, fehlende und umsortierte
  Events werden geprüft: fehlende Eltern bleiben sichtbar ausstehend;
  Duplikate ändern nichts; keine fehlenden Daten werden als vollständig
  gemeldet. Identische ID/Sequenz mit anderem Inhalt wird abgewiesen.
- Zwei unabhängige freigegebene Operationen konvergieren in beiden
  Zustellreihenfolgen; konkurrierende klinisch relevante Werte bleiben
  erhalten und lösen keinen stillen LWW aus. Tombstone-vs-Update und
  Consent-/Gerätewiderruf folgen RFC-0010.
- Uhrsprung rückwärts/vorwärts, widersprüchliche Quellen, fehlendes Quorum,
  abgelaufene Messung, Neustart und Offline-Betrieb erzeugen korrekte
  Qualitätszustände, aber keine geänderte Kausalität oder Sequenzkollision.
- Simulierte NTS-Zertifikats-/Bootstrapfehler, ungeschützte Antworten und
  manipulierte Messungen führen nicht zu einem stillen Downgrade oder
  bestätigten Zeitstatus. Konkrete externe Server werden nicht vorausgesetzt.
- Bei Absturz zwischen den Transaktionsschritten gibt es weder verlorene
  Events noch doppelt vergebene Sequenzen; Wiederanlauf, Backup-Restore,
  Geräte-Neuregistrierung und Rollback sind nachgewiesen.
- Eine Baseline aus Bestandsdaten ist als solche markiert; frühere Events
  werden nicht erfunden. Alte Clients und ausstehende Nachrichten sind
  nach dem freigegebenen Migrationsvertrag geschützt.
- Zeit-/Beweisstatus und Fehler sind unterscheidbar; keine nicht geprüfte
  Quellenangabe oder TSA-Antwort gilt als verifiziert. Bei unbekannter Zeit
  gelten die separat freigegebenen Zugriffspolicies.
- Offline-Fixtures für die spezifizierte spätere TSA-Prüfung decken falschen
  Imprint, falsche Nonce, ungültige Signatur, unbekannten Trust-Anker,
  abgelaufenes/widerrufenes Zertifikat und fehlende Genauigkeit ab. Sie
  ersetzen weder einen freigegebenen Anbieter noch Live-Nachweise.
- Synthetische Zwei-Store-Tests, Sicherheits- und Datenschutzreview,
  versionierte Schemas/Testvektoren und aktualisierte Dokumentation liegen
  vor. Danach wird der S-024-Adapter separat umgesetzt und geprüft.

**Folgeabnahme in S-024:** Zwei installierte Windows-Clients tauschen nach
der späteren Adapterintegration synthetische Änderungen aus, holen offline
entstandene Lücken nach und behalten ihre Kopplung nach Neustart. Dies ist
kein bereits erfülltes S-025-Kriterium und kein Ersatz für die lokalen Tests.

## Entscheidungen und Gates vor Teilimplementierungen

- Owner: erste Ressource und ausdrücklich sichere Merge-Operationen.
- Security/Owner: Offline-Policy für zeitabhängige Freigaben; Geräte- und
  Schlüssel-Wiederherstellung; Retention und Löschung.
- Owner/Privacy: ob und welche NTS-Quellen verwendet werden, Zustimmung,
  Quorum, Grenzwerte und Verbindungsmetadaten.
- Vor realen TSA-Anfragen separat: Anbieter, Vertrauen, Validierung,
  Langzeitbeweise, Kosten und juristische Einordnung.

Diese offenen Entscheidungen blockieren nur ihre jeweiligen Funktionen,
nicht die lokale kausale Grundlage. Sicherheits- und Datenfreigabegates
gelten weiterhin.
