# Sprint S-025: Kausale Versionierung und Zeitqualität

**Status:** Vorschlag mit experimentellen Teilimplementierungen; kein
Anwendungs-Sync nach S-025. **Reihenfolge:** vor der weiteren
fachlichen Multi-Device-Sync-Implementierung in S-024, obwohl die Nummer
höher ist. Der vorhandene Marmot-Testclient bleibt ein separater
synthetischer Prototyp. Dauer und Aufwand werden erst nach Scope- und
Technikprüfung geschätzt; keine Releasezusage.

**Grundlage:** [RFC-0021](../../../rfc/0021-causal-versioning-and-time-evidence.md),
RFC-0005, RFC-0010/0010A, RFC-0013 und RFC-0017. Alle hier beschriebenen
Die ursprüngliche Erstellung dieses Dokuments veränderte keinen
Anwendungscode. Experimentelle Bausteine und ihre Grenzen sind am Ende
aufgeführt; sie geben keine echten Gesundheitsdaten frei.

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

## Verbindlicher Implementierungsauftrag für die spätere Umsetzung

Die folgenden Anforderungen sind normative Implementierungsvorgaben für
S-025. Sie erweitern nicht den Umfang dieses Dokumentationsauftrags: Im
Rahmen dieser Dokumentänderung wird keine Implementierung begonnen. Die
technischen Gates weiter unten müssen vor der jeweils betroffenen
Implementierung geschlossen sein.

1. Never use timestamps for conflict resolution.
2. Never use relay order for conflict resolution.
3. Replay operations must be side effect free.
4. Projection rebuilding must be side effect free.
5. Synchronization must be idempotent.
6. Accepted event_ids must be stored permanently.
7. Event processing must use causal parent validation.
8. Missing parents must enter SYNC_GAP state.
9. Duplicate event_ids must be ignored.
10. Event loops must be impossible by design.
11. A received event must never be republished.
12. Only newly created user operations may create new event_ids.
13. Conflict detection must operate exclusively on causal graph analysis.
14. Clinical resources SHALL NOT use Last Writer Wins.

Für die Umsetzung konkretisiert RFC-0021 die Begriffe und Grenzen:

- `device_id` ist der kanonisch dargestellte öffentliche Schlüssel eines
  eigenen Ed25519-Geräteschlüsselpaars; der private Schlüssel bleibt lokal.
  Geräte-Enrollment und Bindung an Identity, Consent und Capability sind
  erforderlich. `device_epoch` ist eine UUIDv4; sie wird nach Restore, Klon,
  nicht belegbarer Sequenzkontinuität und Korruptions-Recovery erneuert.
  Eine Kloninstallation erhält eine eigene Geräteidentität, bevor sie
  schreiben darf.
- `device_sequence` ist streng steigend und nur innerhalb
  `(device_id, device_epoch, stream)` eindeutig, nicht global und nicht pro
  Ressource. Sequenzlücken sind nicht mit fehlenden Kausal-Parents
  gleichzusetzen.
- Ein Event ist erst nach erfolgreicher Schema-, Integritäts-,
  Geräte-, Consent-, Capability- und Kausalitätsprüfung sowie dauerhaftem
  VitaFabric-Commit `accepted`. Ein noch nicht verfügbarer Parent hält das
  Event pending. Event, Deduplizierungsnachweis, Kausalindex, Projektion und
  erforderliche Auditdaten bilden eine atomare fachliche Commit-Grenze;
  lokale Erzeugung umfasst zusätzlich Sequenz und Versandvormerkung.
- Replay und Projektions-/Recovery-Rebuilds dürfen ihre erforderliche
  Projektion aktualisieren und vorgeschriebene Auditierung ausführen, aber
  keine neuen fachlichen Events, Bus-/Sync-Veröffentlichungen oder externen
  Workflow-Aktionen auslösen. Derselbe Event im `SYNC_GAP`-Pending-Bestand
  wird idempotent nur einmal nachgehalten.
- Gleiche `event_id` und gleicher unveränderlicher Inhalt bedeutet
  Duplikat: ignorieren, ohne erneute Veröffentlichung oder Seiteneffekt.
  Gleiche ID bei anderem Inhalt ist eine Integritätsverletzung und wird
  quarantänisiert. Dasselbe vollständige Tupel
  `(device_id, device_epoch, stream, device_sequence)` bei anderem Event ist
  ein fataler Protokollverstoß, kein Konflikt. Die Ereignis-ID-Deduplizierung
  ist dauerhaft und muss unabhängig von Projektionsaufbau, Neustart und Retry
  erhalten bleiben; accepted IDs dürfen nicht vergessen oder erneut
  angenommen werden.
- Fehlende erforderliche Parents setzen `SYNC_GAP`; diese Events bleiben
  pending, bis Parents nachgeladen und validiert wurden. `SYNC_GAP` darf
  keinen Konfliktstatus oder Konflikt-Dialog auslösen. Zyklen, Selbst-Parents
  und ungültige Kausalbeziehungen werden nicht angewandt oder still repariert.
- Konflikt liegt nur bei nebenläufigen Änderungen derselben Ressource und
  desselben logischen Feldes ohne ausdrücklich zugelassene deterministische
  Merge-Operation vor. Zeit, Zustellreihenfolge, Duplikate, Replay und
  fehlende Parents sind keine Konfliktkriterien. Kausalität wird anhand
  validierter Parents und des Kausalgraphen ausgewertet; Sequenzen gelten nur
  innerhalb ihres Geräte-/Epoch-/Stream-Scope.
- Der fachliche VitaFabric-Event-Store bleibt vom lokalen Event Bus nach
  RFC-0005/0017 getrennt. Eingehende Events werden nicht zurück in den
  fachlichen Sync publiziert; zulässige lokale Bus-Benachrichtigungen bleiben
  gesundheitsdatenfrei. Eventverarbeitung, Replay, Backup-Import,
  Recovery-Rebuild und Projektions-Rebuild dürfen keine neuen Events
  auslösen. Neue IDs entstehen ausschließlich durch ausdrücklich neu
  ausgeführte Benutzeroperationen oder durch davon explizit ausgelöste
  Workflow-Operationen, nie automatisch als Reaktion auf ein empfangenes
  Event.

### Zusätzliche Abnahmekriterien für Event- und Sync-Idempotenz

- Replay eines accepted Events erzeugt kein neues Event und verändert keine
  externe Versandqueue. Projektions-, Recovery- und Import-Rebuilds erzeugen
  ebenfalls weder Sync-Events noch historische Ereignisse.
- Wiederholte Synchronisation sowie doppelte Relay-Zustellung erzeugen keine
  zusätzlichen Events. Empfängt Gerät B ein Event von A, darf B exakt dieses
  Event nicht erneut publizieren; Deduplizierung und Annahme bleiben auch
  nach Neustart und Rebuild wirksam.
- Für gleiche `event_id` mit gleichen Inhaltsbytes wird keine zweite
  fachliche Anwendung ausgelöst. Gleiche `event_id` mit abweichendem Inhalt
  wird als Integritätsverletzung quarantänisiert; dasselbe vollständige Tupel
  `(device_id, device_epoch, stream, device_sequence)` mit abweichendem Event
  wird als Protokollverletzung erkannt. Beides löst weder einen Konflikt-Merge
  noch eine unbegrenzte Retry-Schleife aus.
- Ein Event mit fehlendem Parent bleibt in `SYNC_GAP` und wird nach
  erfolgreichem Nachladen und Validieren einmalig angewandt. `SYNC_GAP`
  erzeugt keine Konflikt-UI. Eine bloße Sequenzlücke gilt nicht ohne
  autorisierten Stream-Nachweis als verlorenes Event.
- Ein invalides oder zyklisches Parent-Set kann nicht angewandt werden.
  Quarantäne/Fail-stop ist sichtbar, begrenzt und so isoliert, dass die lokale
  Anwendung und nicht betroffene Streams weiterarbeiten können.
- Zwei konkurrierende klinische Änderungen werden ohne LWW erhalten und
  gemäß RFC-0010 zur Konfliktbehandlung vorgelegt. Zeitstempel,
  `observed_at`, UUIDv7-Zeitanteile, Relay-Reihenfolge und NTS-/TSA-Zeit
  verändern weder Konfliktstatus noch Gewinner.
- Für jeden implementierten Ressourcentyp und Stream existieren versionierte
  synthetische Testvektoren für zulässige Parents, ungültige Graphen,
  Deduplizierung und genau die freigegebenen Merge-Operationen. Es gibt
  keinen pauschalen FHIR-Feld- oder Array-Merge.

## Offene Implementierungs-Gates

Bereits im Änderungsauftrag eindeutig entschiedene Regeln (insbesondere
Idempotenz, Zeitunabhängigkeit, `SYNC_GAP` für fehlende Parents und Verbot von
LWW für klinische Ressourcen) sind keine offenen Fragen. Die folgenden
Details müssen dagegen vor Implementierung spezifiziert werden; der Umfang
der Blockade ist ausgewiesen:

| Gate | Noch festzulegen | Blockade |
| --- | --- | --- |
| Geräte-Enrollment und Schlüsselbindung | Kanonisches Ed25519-Keyformat; Bindung an autorisierte Identität, Consent und Capability; Enrollment, Widerruf und Rotation. Die Nostr-Kontoidentität (`npub`/`nsec`) nach RFC-0010A bleibt von der Ed25519-Geräteidentität getrennt, ohne direkte Wiederverwendung oder Gleichsetzung; ein Bindungs-/Enrollment-Protokoll ist festzulegen und zu prüfen | Kern-Sync und Gerätefreigabe |
| Klon-/Restore-Semantik | Ob und wann ein Restore dieselbe `device_id` behalten darf; Schlüssel-Wiederherstellung oder Neuausstellung; genaue Sequenz- und Epoch-Aktivierung sowie Schreibsperre, solange Kontinuität unklar ist | Schreiben nach Restore/Klon |
| `accepted` und transaktionaler Commit | Durchführbare atomare Grenze für Eventbytes, Sequenz, Deduplizierung, Kausalindex, Projektion, Audit und ausgehende Vormerkung; Verhalten bei Audit-/Store-Fehler und Zeitpunkt der Bestätigung | Annahme und Verarbeitung aller Sync-Events |
| Dauerhafte Deduplizierung versus Retention/Löschung | Datensparsame Speicherung des dauerhaft verpflichtenden `event_id`-Nachweises und Abstimmung mit Backups, Tombstone-/Payload-Löschung, Retention und offline befindlichen Geräten; accepted IDs dürfen nicht vergessen oder erneut angenommen werden; RFC-0005 und RFC-0010 dürfen nicht abgeschwächt werden | Produktiver Sync bis zum Nachweis der Vereinbarkeit |
| „Same content“ und Integrität | Exakte versionierte Kanonisierung/Byte-Grenzen, Hash- und Signaturbindung, Behandlung variabler/nicht-signierter Metadaten und portable synthetische Testvektoren | Interoperable Duplikatserkennung |
| Sequenzlücken und Nachladen | Wann ein autorisierter Stream fortlaufende Sequenznachweise liefert, Unterschied zu Parent-Lücken und absichtlich nicht sichtbaren Events; begrenzte Anti-Entropie-, Retry-, Backoff-, Quoten- und Abbruchstrategie | Verlässlicher Multi-Device-Abgleich, nicht lokaler Offline-Betrieb |
| Fehlerhafte Parents/Sequenzen | Exakter Quarantäne-/Fail-stop-Scope und Recovery-Pfad für Zyklen, ungültige Parents und same-sequence/different-event; Isolation gegenüber anderen Streams und UI | Robuster Sync-Fehlerpfad |
| Erster Ressourcentyp, Streams und Merge | Auswahl eines RFC-0013-konformen ersten Ressourcentyps, versionierte Stream-Registry, Definition logischer Felder und Positiv-/Negativliste erlaubter Merge-Operationen | Projektor und Konflikterkennung |
| NTS-Zeitqualität | Quellen, Einwilligung, Quorum, Messalter, Abweichungsgrenzen, Datenschutz und Offline-/Bootstrap-Verhalten | Nur optionale NTS-/Zeitqualität-Funktion |
| RFC-3161-Zeitbelege | TSA-Vertrauen, Auswahl betroffener Eventklassen, Prüfprofil, externe Übermittlung, Retention und Langzeitvalidierung | Nur optionale TSA-Funktion |

Die Gates zu NTS und TSA blockieren nicht den lokalen kausalen Kern-Sync,
solange diese optionalen Funktionen deaktiviert bleiben. Alle anderen
Kern-Gates müssen vor Implementierung des jeweils betroffenen Sync-Pfads
geschlossen und im ausführbaren Vertrag dokumentiert sein.

## Akzeptanzkriterien

- A erzeugt und ändert eine synthetische Ressource offline; Replay allein
  aus der freigegebenen Baseline und sämtlichen erlaubten Events ergibt auf
  beiden simulierten Geräten dieselbe Projektion.
- Vorgänger vor/nach Kind, Duplikate, verzögerte, fehlende und umsortierte
  Events werden geprüft: fehlende Eltern bleiben sichtbar ausstehend;
  Duplikate ändern nichts; keine fehlenden Daten werden als vollständig
  gemeldet. Identische ID mit anderem Inhalt oder dasselbe vollständige
  `(device_id, device_epoch, stream, device_sequence)` für ein anderes Event
  wird abgewiesen.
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

### Entscheidungen für die weitere Umsetzung (2026-12-11)

- Der erste Durchstich verwendet synthetische Patienten. Nebenläufige
  Änderungen an unterschiedlichen logischen Feldern sollen automatisch
  zusammengeführt werden; bei Änderungen desselben Feldes entscheidet der
  Benutzer. Eltern, Event-IDs und der Kausalgraph bestimmen die
  Nebenläufigkeit, nicht Zeitstempel.
- Listen, insbesondere frühere Namen, Adressen und Telekommunikationsdaten,
  werden jeweils als ein atomarer Wert behandelt; es gibt keinen
  automatischen Merge einzelner Listeneinträge. Löschungen und Widerrufe
  unterliegen weiterhin RFC-0010. Die konkrete Feld-/Stream-Registry und
  Testvektoren sind noch festzulegen.
- Das anschließende Ziel umfasst weitere Datenarten und Dokumentdateien.
  Dafür ist ein eigener verschlüsselter Objekttransport erforderlich:
  zunächst ein lokal betriebener synthetischer HTTPS-Testdienst; Nostr
  überträgt keine vollständigen Dokumentdateien. Protokoll,
  Authentifizierung, Schlüsselverteilung, Verfügbarkeit, Löschung und
  Datenschutz müssen noch spezifiziert und geprüft werden.
- Die Windows-Testversion bleibt auf synthetische Daten beschränkt. Diese
  Entscheidungen schließen weder die übrigen Sicherheits- und
  Migrations-Gates noch bedeuten sie eine Freigabe für echte Daten.

Der isolierte Baustein `backend/lifeledger/causal_graph.py` prüft Parent-IDs,
Zyklen und fehlende Vorfahren ohne Persistenz oder Seiteneffekte. Er ist
nicht an den fachlichen Store oder den Nostr-Sync angeschlossen und ersetzt
keine Schema-, Integritäts-, Ressourcen- oder Autorisierungsprüfung. Der
Aufrufer muss die Größe des Graphen begrenzen. Eine Event-Annahme oder
vollständige Synchronisation folgt daraus nicht.

`backend/lifeledger/causal_patient_simulator.py` ergänzt einen isolierten
In-Memory-Simulator für synthetische Patienten-Feldänderungen. Er bildet
kausale Vorgänger und parallele Varianten ab, führt unabhängige Feldänderungen
zusammen und behandelt Listen atomar. Fehlende Vorfahren bleiben ausstehend;
eine Projektion mit ausstehenden Events ist nicht vollständig. Die Eingabe
ist auf 1024 Events, 32 Parents je Event und 60.000 Bytes je Änderung
begrenzt; bei vielen konkurrierenden Änderungen wächst der Vergleichsaufwand
quadratisch. Für größere Historien wäre ein separat geprüfter Ansatz nötig.
Auch gleichlautende nebenläufige Änderungen desselben Feldes bleiben mangels
freigegebener Zusammenführungsregel als Varianten erhalten.
Die Tests simulieren zwei Zustellreihenfolgen, nicht zwei persistente Stores.
Der Simulator ist nicht in Anwendung oder Sync eingebunden und validiert
weder Inhalte noch Identität, Autorisierung oder Integrität. Tombstones,
Restore, Migration und persistente Deduplizierung sind nicht implementiert.

### Experimenteller Store-Vertrag für synthetische Patienten

`causal_patient_event.py` und `causal_patient_store.py` implementieren einen
separaten Testvertrag, **noch nicht den LifeLedger-Sync-Pfad**:

- Der Stream `synthetic.patient.v1` verwendet UUIDv4 für Event, Ressource und
  Geräte-Epoch. Der Gerätebezeichner ist der rohe Ed25519-Public-Key als
  64-stelliges kleingeschriebenes Hex. Die Sequenz ist eine positive
  64-Bit-SQLite-Ganzzahl innerhalb `(device_id, device_epoch, stream)`.
- Version 1 signiert `LifeLedger synthetic patient event v1` gefolgt von
  einem Nullbyte und dem kanonischen Event-JSON: ASCII, JSON-Escapes für
  Unicode, sortierte Objektfelder, keine Leerzeichen. Das Envelope enthält
  Event und Ed25519-Signatur als kleingeschriebenes Hex. Eltern sind sortierte,
  eindeutige Event-UUIDs; Zeit und Relay-Reihenfolge sind nicht Bestandteil
  der Kausalentscheidung. Ein synthetischer Signatur-Testvektor liegt in
  `backend/tests/test_causal_patient_event.py`.
- Der Store erwartet eine laufende schreibende SQLCipher-Transaktion.
  Eventinhalt wird zusätzlich mit dem übergebenen Schlüssel verschlüsselt.
  Er hält Parents, Sequenzzuordnung und ID-Deduplizierung dauerhaft vor.
  Fehlende Parents bleiben ausstehend; ungültige Graphen, ID- und
  Sequenzkollisionen werden quarantänisiert. Projektion, Audit und
  Autorisierung sind explizite Aufruferpflichten. Eine lokale Benutzeroperation
  erzeugt atomar eine Outbox-Vormerkung; eingehende Events erzeugen keine.
  Die Tests verwenden zwei getrennte SQLCipher-Dateien und synthetische
  Patienten, nicht die bestehende Anwendungsprojektion oder eine
  Netzwerkverbindung.
- Bei wiederverwendeter Event-ID mit anderem Inhalt oder wiederverwendeter
  Sequenz sperrt der Store den signierenden `(device_id, device_epoch, stream)`
  dauerhaft und quarantänisiert dessen ausstehende Events. Eine andere Epoch
  wird dadurch nicht automatisch freigegeben: Das bleibt Aufgabe des noch
  nicht implementierten Geräte-Enrollments. Bereits angenommene Events und
  andere Streams werden durch die Sperre nicht zurückgerollt.
- Ein Event darf keine niedrigere oder gleiche Sequenz wie ein kausaler
  Vorfahre derselben Geräte-Epoch und desselben Streams besitzen. Die Prüfung
  erfasst auch indirekte Vorfahren über andere Geräte und quarantänisiert
  Verstöße; bloß außer Reihenfolge empfangene unabhängige Events bleiben
  zulässig.
- `causal_patient_projection.py` projiziert die ausdrücklich genannten
  Patientenfelder als verschlüsselte Varianten. Unabhängige Felder werden
  kombiniert, konkurrierende Schreibvorgänge desselben Feldes bleiben
  einschließlich ihrer Event-IDs als Konflikt erhalten. Eine explizite
  Nutzeroperation mit beiden Konflikt-Parents kann sie auflösen; Listen
  bleiben atomar. Ein Tombstone verbirgt die Ressource auch bei konkurrierendem
  Update. Ein Restore ist nicht implementiert. Die Anzeige liefert auch
  ausstehende Events und fehlende Parents; sie darf bei Lücken keine
  Vollständigkeit behaupten. Rebuild überprüft signierte Events und
  Parent-Index, fordert eine historische Autorisierungsprüfung vom Aufrufer
  und erzeugt keine Outbox-Einträge. Eine Implementierung historischer
  Policy-Prüfung existiert noch nicht.
- Der persistente Store hat keine feste Grenze von 1.024 Events; ein Test
  prüft 1.025 Ereignisse. Eine unbegrenzte Ressourcen- oder Laufzeitgarantie
  folgt daraus nicht. Die ältere In-Memory-Simulation behält ihre eigene
  Grenze und ist nicht der persistente Store.
- `causal_device_identity.py` kann ein separates lokales Ed25519-Schlüsselpaar
  mit Windows-DPAPI schützen. Ein vorhandener oder beschädigter Schlüssel wird
  nicht automatisch ersetzt. Dies ist **keine Gerätefreigabe**: Bindung an
  Marmot-Kopplung, Consent und Capability sowie Widerruf, Klon- und
  Restore-Erkennung sind nicht implementiert.
- Die Prüfung des gepinnten Marmot Development Kit
  (`64d29df981a28d20c9280ecf49edb779ec225d73`) zeigt: `AppMessageRecord`
  liefert den Kontoabsender, aber keine authentifizierte Geräte-Slot-ID;
  `host_group_event` entfernt den Sender-Leaf-Index. Die Kontoidentität
  allein kann daher keinen Ed25519-Geräteschlüssel einem freigegebenen
  Marmot-Slot zuordnen. Eine mögliche Alternative ist eine unabhängige
  Freigabe des vollständigen Geräteschlüssels und seiner Epoch nach
  Fingerabdruckvergleich über einen vertrauenswürdigen zweiten Kanal.
  Eingehende Signaturen müssten gegen diese lokal auditierte Freigabe und
  die jeweils gültigen Berechtigungen geprüft werden. Dies wäre eine
  eigenständige Gerätefreigabe, **kein** Nachweis einer Slot-Bindung.
  Widerruf, historische Prüfung und neue Freigabe nach Restore oder Klon
  bleiben dabei erforderlich. Der Testclient implementiert diese getrennte,
  lokal auditierte Freigabe über Schlüssel, Epoch und Fingerabdruck; sie ist
  ausdrücklich keine Marmot-Slot-Bindung und noch nicht produktionsabgenommen.
- `document_blobs.py` unterstützt experimentell die blockweise
  Umverschlüsselung lokaler Dokumente in ein transportables AES-GCM-Objekt
  mit zufälligem objektspezifischem Schlüssel und dessen authentifizierten
  Import unter einem anderen lokalen Schlüssel. Schlüssel und Inhalts-Hash
  müssen vertraulich und authentifiziert übertragen werden; die Tests prüfen
  Manipulation und die maximale Dokumentgröße. Der Testclient überträgt
  dieses Transportobjekt, den frischen Schlüssel, die Metadaten und eine
  Gerätesignatur innerhalb einer Marmot-verschlüsselten NOSTR-Nachricht.
  Die GUI konfiguriert 1 bis 16 MiB Originalgröße; 4 MiB ist der Standard.
  Ein HTTPS-Dienst ist dafür nicht mehr vorgesehen.

Die Anwendung ist nun an den signierten kausalen Patienten-Store und die
Feldprojektion angeschlossen. Eine getrennte, bestätigte Gerätefreigabe wird
vor Annahme und erneut vor Versand geprüft. Unabhängige Feldänderungen
konvergieren, parallele verschiedene Werte bleiben Konflikte. Der Testclient
überträgt lokale Dokumente in der beschriebenen Form. Vor Produktionsfreigabe
fehlen insbesondere die auditierte Nutzerauflösung, Restore, historische
Policy-Wiederherstellung, Recovery, externe Dokumentablagen,
Missbrauchsbegrenzung, Anti-Entropie und ein manueller Zwei-Windows-Test. Der Store
vertraut den übergebenen Autorisierungs- und Projektor-Callbacks; er beweist
keine Berechtigung und erzwingt deren Seiteneffektfreiheit nicht selbst.
Coverage, MedicationStatement und weitere Ressourcen sind noch nicht kausal
angebunden. Der bestehende `lifeledger.patient.v1`-Empfangspfad bleibt nur
für die Ablehnung beziehungsweise Altbestandsdiagnose erhalten; neue
Patientenänderungen verwenden den Kausalgraphen.
