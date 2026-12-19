# RFC 0021: Kausale Versionierung und Zeitnachweise

- Status: Draft – Architekturvorschlag; ein begrenzter synthetischer Teilumfang ist in S-025/S-024 implementiert, Produktionsreife nicht nachgewiesen
- Type: Architecture / Security RFC
- Owner: VitaFabric und Platform Core; verantwortliche Personen offen
- Depends On: RFC-0003, RFC-0005, RFC-0010, RFC-0010A, RFC-0013, RFC-0017
- Geplanter erster Umsetzungsschritt:
  [Sprint S-025](../docs/roadmap/sprints/Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md)

## 1. Ziel und Geltungsbereich

LifeLedger und VitaFabric sollen offline Änderungen eindeutig identifizieren,
kausale Vorgänger erkennen und lokale Projektionen deterministisch aus
verfügbarer Historie aufbauen können. Die Uhrzeit ist ein getrenntes,
qualifiziertes Provenienzmerkmal, **keine Versionsnummer und kein Beweis der
Reihenfolge**. Dieses RFC beschreibt einen Zielvertrag, keinen Nachweis
existierender Funktionen und keine Freigabe für echte Gesundheitsdaten.

VitaFabric besitzt die Gesundheitsdatenlogik, FHIR-Verträge und Projektionen;
berechtigte Geräte sind gleichberechtigte Autoren. Der lokale Event-Bus nach
RFC-0005/0017 übermittelt weiterhin ausschließlich gesundheitsdatenfreie
Benachrichtigungen mit opaken Referenzen. Der fachliche, verschlüsselte
VitaFabric-Event-Store ist ein **separater** Vertrag und ersetzt weder
Autorisierung noch den lokalen Bus. S-025 und der angeschlossene S-024-
Testclient enthalten inzwischen einen kausalen, lokalen/synthetischen
Event- und Projektionspfad. Dieser belegt nicht die vollständige Umsetzung
aller RFC-Verträge, Ressourcentypen, Stromausfall-/Recovery-Eigenschaften,
Anti-Entropy- oder Interoperabilitätsanforderungen und ist keine Freigabe für
echte Gesundheitsdaten. Der lokale Event-Bus bleibt davon getrennt.

## 2. Versions- und Kausalmodell

### Fachliches Event – vorgeschlagene logische Felder

| Feld | Bedeutung |
| --- | --- |
| `schema_version`, `event_type` | Versionierter fachlicher Ereignistyp und dessen zulässige Operationen |
| `event_id` | Bei Erstellung einmal vergebene, global eindeutige ID; bei Retry und Replay unverändert |
| `resource_id` | Stabile, opake Ressourcenidentität innerhalb des autorisierten Bereichs |
| `stream` | Definierter Berechtigungs-/Replikationsbereich der Sequenz |
| `device_id`, `device_epoch`, `device_sequence` | Eindeutige Geräteinstanz und streng steigende Sequenz je Instanz und definiertem Stream |
| `parents` | IDs aller bekannten unmittelbaren Elternversionen der Ressource; bei einer neuen Ressource leer |
| `operation` | Versionierte fachliche Änderung samt für Replay nötiger Werte und Provenienz; nicht bloß ein Verweis auf den aktuellen Stand |
| `observed_at`, `time_quality` | Optionale lokale UTC-Beobachtung und deren Qualität nach Abschnitt 4; keine Autorität für Kausalität |

Illustration eines synthetischen Testereignisses, **kein** freigegebenes
FHIR-Schema oder Wire-Format; Kennungen und Feldname sind Platzhalter:

```json
{
  "schema_version": 1,
  "event_type": "synthetic_label.changed.v1",
  "event_id": "example-event-b",
  "resource_id": "example-resource",
  "stream": "example-authorized-stream",
  "device_id": "example-device",
  "device_epoch": "example-installation",
  "device_sequence": 2,
  "parents": ["example-event-a"],
  "operation": {"field": "test_label", "value": "Test B"},
  "observed_at": "2027-01-01T10:00:00Z",
  "time_quality": "unverified"
}
```

Die Tabelle beschreibt **logische** Felder und noch kein veröffentlichtes
Wire-Schema. Ein Event enthält nur Daten, die für seine fachliche Operation
und Replay notwendig sind. FHIR-Dokumente, PDF und andere große Blobs werden
nicht in den lokalen Event-Bus oder als vollständige Dokumentdatei in Nostr
gelegt. Wo ein Änderungswert übertragen werden muss, ist er Teil eines
gesondert versionierten, durch Marmot/MLS verschlüsselten Sync-Events oder
eines separat geschützten Objekts; reine Metadaten oder Hashes reichen zum
Rekonstruieren geänderter Daten nicht aus. Speicherobjekte und Backups bleiben
zusätzlich nach dem geltenden AES-256-GCM-Vertrag geschützt.

`event_id`, lokale `device_sequence`, FHIR-Ressourcenversion und
Schema-Version sind verschiedene Begriffe. Eine monotone ID, ein
UUIDv7-Zeitanteil oder eine fortlaufende Zahl allein begründen keine
geräteübergreifende Reihenfolge. Das bereits für den **lokalen Bus** in
`contract_event_bus_v1` festgelegte UUIDv7-Format bleibt unverändert; der
fachliche Sync-Event-ID-Vertrag wird separat festgelegt. Auch wenn UUIDv7
verwendet wird, darf dessen Zeitanteil nicht als Kausalitätsnachweis dienen.

- Vor Veröffentlichung Event, Sequenzzuordnung, lokale Projektion, Audit und
  Versandvormerkung atomar in derselben lokalen Transaktion persistieren;
  Rollback darf keine teilweise sichtbare Änderung hinterlassen.
- Ein Gerät darf für zwei verschiedene akzeptierte Events niemals dasselbe
  `(device_id, device_epoch, stream, device_sequence)` ausgeben. Identisches
  Event erneut empfangen ist idempotent; dasselbe vollständige Tupel für ein
  anderes Event oder dieselbe Event-ID mit anderem Inhalt ist eine
  Integritätsverletzung und wird quarantänisiert.
- Wiederhergestellte Backups dürfen keine bereits benutzte Sequenz wieder
  ausgeben. Wenn ein unbenutzter Fortsetzungszähler nicht sicher nachweisbar
  ist, wird vor neuen Schreibvorgängen eine **neue Geräteinstanz/Epoch** mit
  frischer gerätebezogener Identität registriert; keine stille Wiederverwendung
  oder automatische Reaktivierung widerrufener Geräte. Dafür sind Aufnahme,
  Autorisierung und Schlüsselbindung gesondert festzulegen.
- Eltern-IDs bilden einen ressourcenbezogenen azyklischen Kausalgraphen.
  Ein Merge-Event referenziert alle zusammengeführten aktuellen Köpfe.
  Zwei Köpfe ohne Vorfahrbeziehung sind nebenläufig; Ankunftsreihenfolge,
  Uhren und Relay-ACKs ändern diese Beziehung nicht.
- Sequenzen sind auf einen explizit definierten Berechtigungs-/Replikations-
  Stream begrenzt. Ein Empfänger darf aus absichtlich nicht freigegebenen
  Events nicht auf Transportverlust schließen. Sichtbarkeit, Lückenanzeige
  und Anti-Entropie benötigen einen separaten autorisierten Sync-Vertrag.
- Fehlende Eltern zunächst dauerhaft als ausstehend markieren und berechtigt
  nachfordern; erst nach Kausalitätsprüfung einen echten Konflikt ausweisen.
  Nicht auf einen fehlenden Elternteil „erraten“ oder den Fortschritt als
  vollständig melden.

### Verbindliche Geräte- und Sequenzverträge

Für den fachlichen VitaFabric-Sync gilt:

- Ein Gerät besitzt ein eigenes Ed25519-Schlüsselpaar. `device_id` ist der
  kanonisch dargestellte öffentliche Schlüssel; der private Schlüssel bleibt
  lokal auf diesem Gerät. Eine `device_id` wird keinem anderen Gerät erneut
  zugewiesen und bleibt für die Lebensdauer derselben Installation stabil.
- `device_epoch` ist eine UUIDv4 und bezeichnet eine eindeutige
  Installationsinstanz. Sie wird bei Backup-Wiederherstellung, Klonerstellung,
  nicht nachweisbarer Sequenzkontinuität und Korruptions-Recovery neu erzeugt.
  Eine Kloninstallation darf nicht mit kopierter Geräteidentität schreiben:
  vor Schreibfreigabe benötigt sie eine eigene Geräteidentität und Epoch.
  Welche vorhandene Identität eine Wiederherstellung auf demselben Gerät
  behalten darf, hängt vom unten genannten Enrollment-/Recovery-Gate ab.
- `device_sequence` ist nur innerhalb des Tupels
  `(device_id, device_epoch, stream)` eindeutig und streng steigend. Sie ist
  weder global noch pro Ressource eindeutig. Sequenzwerte verschiedener
  Streams oder Geräte begründen keine Reihenfolge zueinander.
- Der fachliche Sync-Event-Vertrag ist vom lokalen Event-Bus-Vertrag
  RFC-0005/0017 getrennt. Fachliche Events, ihre Payloads und Sync-Receipts
  werden nicht als lokale Bus-Events veröffentlicht. Zulässige lokale
  Benachrichtigungen bleiben gesundheitsdatenfrei und enthalten höchstens
  opake Referenzen.

### Annahme, Commit und Event-Loop-Schutz

Ein eingehendes Event ist erst **accepted**, wenn Schema, Integrität,
Geräteautorisierung, Consent, Capability und erforderliche Kausalitätsprüfung
erfolgreich waren und der VitaFabric-Commit dauerhaft abgeschlossen ist.
Ein Event mit fehlendem Elternteil ist bis zur Validierung und Übernahme
pending, nicht accepted. Ein Erfolg nach außen darf nicht vor diesem Commit
bestätigt werden.

Der Commit ist die atomare fachliche Grenze: Eventbytes und
Deduplizierungsnachweis, Kausalindex, aktualisierte Projektion und erforderliche
Auditdaten werden gemeinsam festgeschrieben. Für ein lokal neu erzeugtes
Event gehören außerdem Sequenzreservierung und Versandvormerkung dazu. Ein
empfangenes Event erzeugt keine neue Versandvormerkung für denselben
fachlichen Sync-Vertrag und wird nicht erneut publiziert. Rollback macht
keinen Teil dieser Änderung als accepted sichtbar. Die konkrete
Transaktionsgrenze über vorhandene Speicherkomponenten muss vor Umsetzung
nachgewiesen werden (Implementierungs-Gate).

Nach erfolgreicher Annahme darf ein Event weder durch Replay noch durch
Synchronisation, Wiederherstellung, Import oder Projektionsaufbau ein neues
Event mit anderer `event_id` auslösen. Replay und alle Projektions-/Recovery-
Rebuilds sind frei von fachlichen Seiteneffekten: Der erforderliche Aufbau
einer Projektion und die vorgeschriebene Auditierung bleiben zulässig, erzeugen
aber keine neuen fachlichen Events, Bus-/Sync-Veröffentlichungen oder
externen Workflow-Aktionen. Eine neue `event_id` entsteht nur für eine
ausdrücklich neu ausgeführte Benutzeroperation oder eine dadurch explizit
ausgelöste Workflow-Operation, nicht als automatische Reaktion auf ein
empfangenes Event. Erneute Zustellung desselben Events ist auch im
`SYNC_GAP`-Pending-Bestand idempotent zu führen: identischer Inhalt bleibt ein
Pending-Eintrag, abweichender Inhalt mit derselben ID ist eine
Integritätsverletzung und wird quarantänisiert. Das Event darf nicht mehrfach
angewandt oder erneut publiziert werden.
Erneute Zustellung eines bereits accepted `event_id` wird ignoriert und darf
auch keine weitere lokale Bus- oder Sync-Veröffentlichung auslösen.

Accepted `event_id`-Werte werden dauerhaft und unabhängig von Projektionen,
Prozessneustarts und Transport-Retries nachgehalten. Gleiche `event_id` mit
gleichem unveränderlichem Inhalt ist ein Duplikat und wird ignoriert; gleiche
`event_id` mit abweichendem Inhalt ist eine Integritätsverletzung und wird
quarantänisiert. Dasselbe vollständige Tupel
`(device_id, device_epoch, stream, device_sequence)` mit einer anderen
Event-Identität ist ein fataler Protokollverstoß, kein fachlicher Konflikt.
Die exakte Vergleichsrepräsentation ist ein Implementierungs-Gate. Der
dauerhafte Deduplizierungsnachweis darf accepted IDs nicht vergessen oder
deren erneute Annahme ermöglichen. Er muss mit RFC-0005-Event-Retention und
RFC-0010-Tombstone-, Widerrufs- und Löschregeln vereinbar sein; eine Löschung
darf diese Verträge nicht umgehen. Ist das nicht nachgewiesen, bleibt der
betroffene Sync gesperrt.

### Lücken, Elternvalidierung und Konflikte

Ein erforderlicher, noch nicht verfügbarer Parent setzt den Zustand
`SYNC_GAP`. Das Event bleibt ausstehend, bis Parents nachgeladen und validiert
sind. `SYNC_GAP` ist kein Konflikt und darf keine Konflikt-UI auslösen.
Abwesenheit in einem Relay ist kein Beweis, dass ein Parent nicht existiert.
Sequenzlücken sind davon getrennt: sie beweisen für sich weder fehlende
autorisierte Events noch einen Konflikt; absichtlich nicht freigegebene Events
dürfen nicht als Transportverlust interpretiert werden. Ein Empfänger darf
einen Eventgraphen erst als vollständig melden, wenn die dafür erforderlichen
Parents und der autorisierte Stream-Stand nachgewiesen sind.

Self-Parents, zyklische oder sonst strukturell ungültige Parent-Beziehungen
sind Integritäts-/Protokollfehler und keine Konflikte. Unbekannte Parents
bleiben zunächst `SYNC_GAP`; nachgewiesen ungültige Parents dürfen nicht
automatisch repariert oder als gültig angewandt werden. Begrenzte
Anti-Entropie-, Wiederholungs- und Quarantäneverfahren werden vor
Implementierung festgelegt; sie dürfen weder endlose Retry-Schleifen noch
einen Stillstand der übrigen lokalen Anwendung verursachen.

Ein fachlicher Konflikt liegt ausschließlich vor, wenn zwei Änderungen
nebenläufig sind, dieselbe Ressource und dasselbe logische Feld betreffen und
keine für diesen Ressourcentyp ausdrücklich freigegebene deterministische
Merge-Operation existiert. Verschiedene Geräte, Zeitpunkte oder
Zustellreihenfolgen, fehlende Parents, Replay und Duplikate sind für sich
keine Konflikte. Klinische Ressourcen verwenden niemals Last Writer Wins.

Konflikte werden ausschließlich anhand der validierten Kausalgraphen und der
freigegebenen Operationen bestimmt. Zeitstempel einschließlich `observed_at`,
UUIDv7-Zeitanteile, Relay-Reihenfolge und Nostr-, NTS- oder TSA-Zeitangaben
dürfen weder Konflikte entscheiden noch Konfliktprioritäten bilden.
Sequenzen prüfen nur die Reihenfolge innerhalb ihres definierten
Geräte-/Epoch-/Stream-Bereichs; sie und die Parent-Kanten begründen keine
geräteübergreifende Ordnung ohne Kausalbeziehung.

### Vor Implementierung zu schließende Gates

Die folgenden Punkte sind notwendige technische Vertragsdetails. Die
betroffenen Kern-Sync-Funktionen dürfen erst nach dokumentierter Klärung
implementiert werden:

| Gate | Erforderliche Festlegung | Wirkung bei offenem Gate |
| --- | --- | --- |
| Enrollment und Schlüsselbindung | Kanonische Byte-/Textdarstellung des Ed25519-Public-Keys, Bindung an Identity/Consent/Capability sowie Enrollment, Widerruf und Rotation; die Nostr-Kontoidentität (`npub`/`nsec`) nach RFC-0010A ist von der Ed25519-Geräteidentität getrennt, keine direkte Wiederverwendung oder Gleichsetzung; ein Bindungs-/Enrollment-Protokoll ist festzulegen und zu prüfen | Blockiert Geräte- und Multi-Device-Sync |
| Klon und Restore | Wann `device_id` nach Restore erhalten bleibt oder neu gebunden wird; sichere lokale Schlüsselablage; Erzeugung und Aktivierung der neuen Epoch; Schreibsperre bei ungeklärter Kontinuität | Blockiert Schreibfreigabe nach Restore/Klon |
| Commit und `accepted` | Transaktionsfähige Grenze für Event, Deduplizierung, Projektion, Audit sowie lokale Outbox; Bestätigung erst nach Commit | Blockiert Annahmebestätigung und Event-Verarbeitung |
| Deduplizierung und Löschung | Datensparsame Speicherung des dauerhaft verpflichtenden ID-Nachweises und Abstimmung mit Payload-Löschung, Retention, Tombstones und Backups, ohne accepted IDs zu vergessen oder erneut anzunehmen | Blockiert produktiven Sync bis zur Vereinbarkeit; kein Weglöschen von Tombstones |
| Inhaltsgleichheit und Integrität | Versioniertes kanonisches Eventformat, Hash-/Signaturbindung, Feldgrenzen und synthetische Testvektoren für „same content“ | Blockiert interoperable Deduplizierung |
| Sequenzlücken und Anti-Entropie | Sequenzstart und -vergabe einschließlich Rollback, Abgrenzung echter erwarteter Stream-Lücken von absichtlich unsichtbaren Events, autorisierte Wasserstände, begrenzte Nachlade-/Retry-/Backoff- und Abbruchregeln | Blockiert verlässliche Lückenerkennung und Wiederanlauf |
| Ungültige Graphen/Sequenzen | Quarantäne- oder Fail-stop-Geltungsbereich für Zyklen, ungültige Parents und same-sequence/different-event; sichtbare Wiederherstellung ohne Stillstand anderer Streams oder der App | Blockiert robuste Fehlerbehandlung im Sync |
| Registry und Merge | Erster Ressourcentyp, versionierte Stream-Registry, Definition logischer Felder und Positiv-/Negativliste erlaubter Merge-Operationen | Blockiert Projektions- und Konfliktimplementierung |

Die Gates für konkrete NTS-Quellen, Quorum, Zustimmung, Messalter und
Abweichungsgrenzen sowie für TSA-Vertrauen und Live-Belege betreffen dagegen
ausschließlich optionale Zeit-/TSA-Funktionen. Sie blockieren nicht den lokalen
kausalen Kern-Sync, solange diese Funktionen deaktiviert bleiben.

## 3. Projektion, Merge und Replay

Eine einfache kausale Folge wird ohne Benutzereingriff angewandt. Nur
ressourcentypspezifisch als unabhängig und mergebar freigegebene Änderungen
dürfen bei Nebenläufigkeit deterministisch zusammengeführt werden; dieselben
gültigen Events müssen unabhängig von Zustellreihenfolge konvergieren. FHIR-
Arrays, unbekannte Extensions und klinische Werte sind nicht pauschal
feldweise mergebar. Nicht sicher mergebare Varianten bleiben verschlüsselt
erhalten. RFC-0010 bestimmt Widerruf, Tombstone-Priorität, manuelle
Konfliktauflösung und Sperren nachgelagerter Verarbeitung; Last Writer Wins
ist für FHIR-/klinische Daten **nicht freigegeben**.

Replay validiert Version, Integrität, Kausalität und projektionsrelevante
historische Autorisierung/Policy; der aktuelle Zugriff unterliegt zusätzlich
aktuellem Consent, Gerätewiderruf und Löschung. Ein Replay darf keine
widerrufenen Rechte reaktivieren oder Tombstones umgehen. Ein Snapshot ist
ein versionierter, integritätsgeschützter Beschleuniger mit explizitem
Event-/Kausalstand und kein Ersatz für die zur Reproduktion benötigte
Historie. Nicht verfügbare, absichtlich gelöschte oder nicht mehr autorisierte
Historie wird als solche angezeigt; vollständiges Replay darf nicht behauptet
werden. Aufbewahrung, Löschung, Backup und Schlüsselvernichtung benötigen vor
Produktivnutzung eine eigene abgestimmte Policy.

## 4. Zeitqualität statt Zeitautorität

### Stufe A – lokaler Betrieb und optionale Zeitsynchronisation

Das Gerät erfasst eine lokale UTC-Systemzeit als **Behauptung des Geräts**.
Sie darf auch bei Rückwärts- oder Vorwärtssprüngen keine ID-Wiederverwendung,
falsche Kausalität oder Datenverlust auslösen. Eine monotone Prozessuhr
misst nur Zeitabstände während ihrer gültigen Laufzeit; sie ist weder UTC
noch nach Neustart ein global vergleichbarer Zähler.

Ein optionaler Zeitdienst kann mehrere organisatorisch unabhängige Quellen
vergleichen. Bevorzugt werden authentisierte NTS-Quellen nach
[RFC 8915](https://www.rfc-editor.org/rfc/rfc8915); Verfügbarkeit,
NTS-Unterstützung, Betreiber, Netz- und Datenschutzpolitik der konkret
konfigurierten Server müssen tatsächlich überprüft werden. Die vorgeschlagenen
NTP-/PTB-Servernamen sind **keine verifizierte NTS- oder Verfügbarkeitszusage**.
Ungeprüftes arithmetisches Mitteln ist ungeeignet; Auswahl/Ausreißererkennung
und Unsicherheitsabschätzung müssen auf einem geprüften Verfahren beruhen,
z. B. [RFC 5905](https://www.rfc-editor.org/rfc/rfc5905).

Pro Messung: Quellenklasse, Beobachtungszeit, geschätzter Offset und
Unsicherheit, Messalter und Status; keine Garantie auf ein mathematisch
verifiziertes UTC-Intervall behaupten, sofern die Annahmen nicht nachgewiesen
sind. NTS authentisiert Serverantworten, nicht die tatsächliche Korrektheit
einer kompromittierten Quelle und schützt nicht zuverlässig vor Verzögerung.
Zeitverbindungen sind explizit konfigurierbar, datensparsam und deaktivierbar;
kein stilles Downgrade auf ungeschütztes NTP. Die App verändert die Systemuhr
nicht. Quorum, unabhängige Quellen, Grenzen für Messalter/Abweichung und das
Verhalten bei TLS-Bootstrap mit falscher Uhr sind vor Implementierung
festzulegen; kein erfundener Vertrauensstatus bei fehlendem Quorum.

Mindestzustände der Anzeige: `unverified` (nur Gerätezeit), `estimated`
(Policy für Quellen, Alter und Übereinstimmung erfüllt), `stale` (frühere
Schätzung abgelaufen) und `unavailable` (keine brauchbare Zeit). Eine
nachweisbare Zeitaussage erfordert einen getrennten Beleg. Kein Zustand darf
eine tatsächlich nicht vorliegende Prüfung als erfolgreich darstellen.
Offline bleibt lokales Arbeiten möglich; Consent-Ablauf, Delegation und
Notfallzugriff folgen ihren eigenen Fail-Closed-Policies, wenn deren sichere
zeitliche Prüfung nicht möglich ist.

### Stufe B – RFC-3161-Zeitnachweis, optional und ereignisbezogen

Für ausgewählte, ausdrücklich freigegebene Ereignisklassen kann ein
vertrauenswürdiger Zeitstempeldienst später einen signierten Token nach
[RFC 3161](https://www.rfc-editor.org/rfc/rfc3161) ausstellen. Er belegt
unter den Prüf- und Vertrauensannahmen der TSA, dass der gebundene Datenabdruck
**spätestens zum TSA-Zeitpunkt unter Berücksichtigung der angegebenen bzw.
vertraglich abgesicherten Genauigkeit** vorlag. Er belegt weder tatsächlichen
Entstehungszeitpunkt noch fachliche Richtigkeit, Identität des Autors oder
rechtliche Verbindlichkeit. Ein nachträglicher Offline-Antrag belegt nur den
späteren Belegzeitpunkt, nicht rückwirkend die lokale Ereigniszeit.

Vor einem produktiven Vertrag festlegen: datensparsame Auswahl und
Einwilligung, geeignete Trust-Anker, Policy/OIDs, Zertifikatsketten,
Zeitstempel-EKU, Algorithmen, Genauigkeit, Widerrufsnachweise und
Langzeitvalidierung/Erneuerung. Request und Antwort auf identischen
Hash-Algorithmus und Message-Imprint, Nonce (falls angefordert), Token-
Signatur, TSA-Zertifikat und Policy prüfen; unbekannte oder nicht
nachgewiesene Genauigkeit nicht als genaue Zeit darstellen. Ausschließlich
erfolgreich geprüfte Tokens erhalten `verified`; `pending`, `failed`,
`unavailable` und `unverified` bleiben unterscheidbar.

Zu stempeln ist ein versions- und domänentrennender Commitment über **genau
definierte, vor dem Antrag dauerhaft gespeicherte Eventbytes** und einen
pro Ereignis kryptografisch zufälligen, geheim gehaltenen Salt. Salt und
Zuordnung bleiben im berechtigten verschlüsselten Store; deren Verlust
verhindert die spätere Prüfung. Ein Hash kleiner oder vorhersagbarer Inhalte
allein ist kein ausreichender Datenschutz. Hash- und Signaturschemata,
Kanonisierung, Bytegrenzen und Salt-Verwaltung benötigen vor Umsetzung
ausführbare Testvektoren; z. B. JCS nach
[RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) nur, wenn dessen
I-JSON-/Zahlenbeschränkungen für die gewählten Daten erfüllt sind. Kein
unversionierter ad-hoc-JSON-Hash. Der geprüfte Token wird separat und
unveränderlich dem Event zugeordnet; er darf das ursprüngliche Event nicht
nachträglich ändern. Fehlgeschlagene oder verzögerte Belege dürfen Offline-
Schreiben nicht blockieren. Für Aktionen mit rechtlich notwendigem sofortigem
Nachweis ist eine eigene Policy zu entscheiden, bevor sie freigegeben werden.
Eine TSA-Auswahl oder eine Aussage über qualifizierte elektronische
Zeitstempel ist hiermit nicht getroffen.

Ein gesonderter, ebenfalls nur illustrativer Belegeintrag könnte so aussehen:

```json
{
  "evidence_schema_version": 1,
  "event_id": "example-event-b",
  "commitment_profile": "example-profile",
  "commitment_reference": "protected-local-reference",
  "status": "pending",
  "tsa_token_reference": null
}
```

Profil, geschütztes Salt, Commitment und Token sind tatsächlich erst nach
Spezifikation ihrer Formate und Prüfregeln verwendbar; das Beispiel ist kein
RFC-3161-Request. Nach Erhalt wird ein geprüfter Token separat gespeichert.
Kein ausstehender Beleg gilt als vorhandener Nachweis.

### Stufe C – Nostr-Relay-Beobachtungen

[NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md) definiert
`created_at` als vom Event-Ersteller gesetztes, signiertes Feld, nicht als
unabhängige Relay-Uhr. Die `OK`-Antwort enthält Annahme/Ablehnung, aber keinen
standardisierten signierten `received_at`-Nachweis. Relays können Zeiten
filtern, speichern oder auslassen; ihre Angaben sind keine globale Uhr.
Mehrere ACKs beweisen weder Zustellung an Geräte noch Manipulationserkennung.
Eine lokale ACK-Empfangszeit ist lediglich eine lokale Beobachtung.
Ein optionaler relay-spezifischer signierter Beleg müsste Format, Identität,
Bindung, Vertrauensanker und Sicherheitsprüfung separat definieren und wäre
ohne diese Prüfung **kein** Zeitnachweis.

### Stufe D – öffentliches Anchoring, spätere Option

Bitcoin-/Merkle-Anchoring ist **nicht im ersten Sprint** und wird nicht
automatisch für klinische Ereignisse aktiviert. Ein späterer Entwurf müsste
Commitment/Salt, Batch-Bildung und Beweispfad, Bestätigungen, Kettenvalidierung,
Reorganisationen, Kosten, Betrieb, Aufbewahrung und Datenschutz prüfen.
Eine bestätigte Aufnahme belegt unter den Ketten- und Kryptografieannahmen
eine frühere Existenz des Commitments als seine bestätigte Aufnahme, aber
keinen exakten UTC-Zeitpunkt, Inhalt, Autor oder medizinische Richtigkeit.
Blockzeiten sind keine vertrauenswürdigen präzisen Zeitstempel.
Öffentliche, dauerhafte Commitments können korrelierbar sein; Hashing allein
anonymisiert nicht. Vor externer Veröffentlichung sind eigene Datenschutz-,
Sicherheits-, Rechts- und Owner-Freigaben erforderlich.

## 5. Integrität und Schnittstellen

Die fachliche Event-ID ist stabil über Wiederholungen; ein versionierter
Integritätsnachweis muss dieselben unveränderlichen Bytes binden. Individuelle
Gerätesignaturen, ihre Bindung an registrierte Geräte und Widerrufs-/Recovery-
Regeln sind vor produktivem Multi-Device-Sync zu spezifizieren und zu prüfen.
Eine Signatur oder ein geteilter `nsec` beweist für sich weder reale Uhrzeit
noch eine individuelle Geräteidentität. Metadaten und Werte bleiben innerhalb
der autorisierten Verschlüsselungsgrenze; Logs, Relay-Tags, Zeitdienste und
öffentliche Ketten erhalten keine Patientenkennungen, Dokumentnamen,
unverschlüsselten Gesundheitsdaten, Schlüssel oder ungeprüften Inhalts-Hashes.

Der Sync-Adapter liest später autorisierte Events aus der VitaFabric-Outbox
und gibt eingehende Events an VitaFabric zur Validierung, atomaren
Übernahme, Projektion und Auditierung weiter. Relays sind weder Event-Store
noch garantierte Replay-Quelle. Fehlende Historie muss über einen separat
autorisierten Peer-/verschlüsselten Storage-Pfad nachgeliefert oder als
unvollständig angezeigt werden.

## 6. Migration und Abnahme

Für vorhandene Testdaten ist ein versionierter, auditierter Baseline-Snapshot
mit erkennbarem Migrationszeitpunkt vorzusehen. Ein Snapshot behauptet keine
vorherige Ereignishistorie. Bestehende `lifeledger.patient.v1`-Clients und
Outbox-Inhalte erfordern einen expliziten Kompatibilitäts- und
Migrationsvertrag; kein stilles Verwerfen oder gleichzeitiges Anwenden zweier
Autoritäten. Backup/Restore, Abbruch, Wiederanlauf und Rollback mit
unveränderten Altdaten sind vor Umstellung zu testen.

Abnahmekriterien und Abhängigkeiten stehen in Sprint S-025. Offene
Produktentscheidungen: Ressourcen- und Feldschema des ersten Durchstichs,
konkrete NTS-Quellen und Aktivierung/Quorum, Consent-/Ablaufpolicy bei
unbekannter Zeit, TSA-Anbieter und Beweispolicy, Retention/Löschung,
Recovery, sowie eventuelle spätere Bitcoin-Nutzung. Keine davon gilt allein
durch dieses Draft als genehmigt. NTP, TSA und Bitcoin sind keine
Voraussetzung für kausale Offline-Versionierung.
