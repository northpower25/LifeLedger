# NOSTR/Marmot-Testclient: Zwei-Rechner-Test (nur synthetische Daten)

Dieser Testclient synchronisiert **ausschließlich synthetische Patientendaten**
zwischen zwei Windows-Rechnern mit der LifeLedger Windows App über NOSTR/Marmot
(MLS, Ende-zu-Ende-verschlüsselt; kein NIP-44-Fallback). Der Installer ist
unsigniert und nur für interne Tests gedacht.

**Testinstaller:** Der Windows-Workflow bietet zwei getrennte Artefakte:
`LifeLedger-windows-offline-internal-test` ohne Marmot-Host und
`LifeLedger-windows-nostr-internal-test` mit Marmot-Host. Nur letzterer kann
für die folgende Zwei-Rechner-Anleitung verwendet werden. Die Gerätefreigabe
ist experimentell und nicht vollständig abgesichert, der Patienten-Sync ist
nicht kausal und Dokumentdateien werden nicht übertragen. Der Marmot-Host
muss für den NOSTR-Installer erfolgreich gebaut und hochgeladen werden; ein
anschließend fehlgeschlagener Host-Test verhindert dessen Build nicht, kann
aber den Gesamtworkflow als fehlgeschlagen markieren.

## Sicherheitshinweis zum nsec (auch in der App-GUI)

- Halte deinen **nsec geheim**. Wer ihn besitzt, kann deine NOSTR-Identität
  verwenden.
- Beide Rechner teilen sich dieselbe Identität. Wird der Schlüssel auf einem
  Gerät kompromittiert, sind **alle** Geräte betroffen. Das Entfernen eines
  Geräts ersetzt keine Schlüsselrotation.
- Der nsec liegt ausschließlich im Windows Credential Manager (Dienst
  `org.lifeledger.marmot`), nie in der LifeLedger-Datenbank, in Backups, Logs
  oder Events. Erzeugen, Anzeigen, Export, Import und Relay-Änderungen
  erfordern frische Authentifizierung inklusive aller aktivierten MFA-Faktoren.
- Verwende keine echten Gesundheitsdaten.

## Ablauf

**Rechner A**

1. LifeLedger installieren, Owner einrichten (Passwort + 2FA/3FA).
2. Einstellungen → *NOSTR / Marmot*: Authentifizierungsfelder ausfüllen,
   *Neue Identität erzeugen*.
3. Relays prüfen (*Status prüfen*), bei Bedarf hinzufügen (`wss://…`) oder
   nicht funktionierende entfernen (Änderungen erfordern Authentifizierung).
4. *Sync aktivieren (erstes Gerät)*. Vorhandene synthetische Patienten werden
   als Events in die Warteschlange gestellt.
5. Transfer-Passphrase (mind. 12 Zeichen) eingeben, *Verschlüsselten Schlüssel
   exportieren*. Der `ncryptsec1…`-String (NIP-49, scrypt log_n=18, XChaCha20-
   Poly1305) darf über einen beliebigen Kanal übertragen werden, die Passphrase
   **nicht** über denselben Kanal.

**Rechner B**

1. LifeLedger installieren, eigenen Owner einrichten.
2. Einstellungen → *NOSTR / Marmot*: `ncryptsec1…` und Passphrase eingeben,
   *Identität importieren*. Die angezeigte npub muss mit A übereinstimmen.
3. Gleiche Relays wie A verwenden (hinzufügen).
4. *Kopplung starten (neues Gerät)*: Es erscheinen Emojis.

**Rechner A:** Unter *Gerätekopplung* erscheint die Anfrage mit denselben
Emojis. Vergleichen, *Freigeben*, anschließend *Emojis stimmen überein* — auf
**beiden** Rechnern bestätigen.

**Rechner B:** *Sync beitreten (gekoppeltes Gerät)*.
Unter *Gekoppelte Geräte* zeigt jedes Gerät die von Marmot gespeicherte
Geräteliste. Andere Geräte können nach frischer Authentifizierung über
*Kopplung widerrufen* zur Entfernung vorgemerkt werden. Die Entfernung kann
verzögert stattfinden; die App zeigt dies an. Ein Gerät, das den gemeinsamen
nsec kennt, besitzt weiterhin die Kontoidentität: Bei Kompromittierung genügt
der Widerruf nicht und eine Schlüsselrotation ist erforderlich.

**Separate kausale Gerätefreigabe (experimentell):** Unter *Gekoppelte Geräte*
kann jedes Gerät nach erneuter Authentifizierung einen lokalen, Windows-DPAPI-
geschützten Signaturschlüssel erzeugen. Öffentlichen Schlüssel, Epoch und
Fingerabdruck auf jedem Rechner über einen unabhängigen vertrauenswürdigen
Kanal vergleichen und die Daten des jeweils anderen Geräts ausdrücklich
freigeben. Die Freigabe und ihr Widerruf gelten nur auf dem Rechner, auf dem
sie vorgenommen werden; eine widerrufene Epoch kann nicht erneut freigegeben
werden. Sie sind unabhängig von der Marmot-Kopplung. Diese Oberfläche ist eine
Vorbereitung: Der bisherige Patienten-Sync wertet die Freigabe noch nicht aus
und verwendet weiterhin den nicht kausalen v1-Vertrag.

**Synchronisation:** Die App ruft während der entsperrten Sitzung alle 15 s
nach Abschluss des vorigen Laufs automatisch ab; *Jetzt
synchronisieren* löst sofort aus. Lege auf A einen synthetischen Patienten an,
ändere ihn oder lösche ihn — B übernimmt die Änderung. Ändern beide Rechner
dieselbe Revision gleichzeitig, bleibt eine **Konfliktvariante** erhalten
(*Konflikte* im Status) statt eines stillen Überschreibens.
Die Konfliktdetails vergleichen den aktuellen Stand dieses Geräts mit der
empfangenen Version; sie lösen den Konflikt noch nicht auf. Unverändertes
erneutes Speichern erzeugt kein neues Sync-Ereignis.

**Test-Chat:** Unter der Patientensynchronisation eine Nachricht eingeben und
*Nachricht senden* auswählen. Alle Geräte in der bestehenden Marmot-Gruppe
können sie lesen. *Veröffentlicht* bedeutet nicht, dass die Nachricht bei
einem anderen Gerät angekommen ist. Der Chat ist ausschließlich für
synthetische Testnachrichten bestimmt, nicht für die Kommunikation mit
Familienmitgliedern oder Behandelnden.

## Sync-Vertrag `lifeledger.patient.v1`

Nachricht (JSON, max. 60 KB) in einer Marmot-Gruppe des gemeinsamen Kontos:

```json
{"v":1,"kind":"lifeledger.patient.v1","event_id":"…","origin":"<device>",
 "patient_id":"…","op":"upsert|tombstone","rev":2,"base_rev":1,
 "resource":{…FHIR Patient…},"synthetic":true,"created_at":"…"}
```

- `rev == base_rev + 1`; Anwendung idempotent über `event_id`; eigene Events
  und veraltete Revisionen werden ignoriert.
- `base_rev` ≠ lokale Revision → Konfliktvariante, kein Überschreiben.
- Events ohne `synthetic:true`, mit ungültiger Ressource oder zu groß werden
  abgelehnt und in der lokalen Datenbank gezählt; die abgelehnten Inhalte werden nicht
  gespeichert oder übernommen. Es werden keine Dokumente/Anhänge übertragen.
- Die Aktivierung und der Versand vorgemerkter Patientenereignisse prüfen
  Patienten-Leserechte, die Übernahme prüft Patienten-Schreibrechte.
  Bei verweigerter Übernahme wird der Abrufstand nicht weitergeschaltet.
  Diese Prüfungen ersetzen weder Geräte-Enrollment noch einen Nachweis
  gegen gleichzeitigen Widerruf während eines bereits laufenden Versands.
- Zu große ausgehende Events bleiben in der Warteschlange und stoppen den
  Sync-Lauf sichtbar mit `sync_event_too_large`; sie gelten nicht als
  übertragen. Eine automatische Aufteilung gibt es noch nicht.
- Wenn kein Relay eine Veröffentlichung bestätigt, bleibt das Event zur
  Wiederholung vorgemerkt und der Lauf meldet `sync_publish_failed`. Eine
  erfolgreiche Veröffentlichung belegt weiterhin nicht die Zustellung.
- Die Patienten-Leseberechtigung wird vor jedem ausgehenden Event erneut
  geprüft. Ein bereits begonnener Netzwerkversand lässt sich dadurch nicht
  rückwirkend verhindern.
- Patientenänderungen werden weiterhin als vollständige Patientenressource
  übertragen; eine feldweise Zusammenführung ist noch nicht implementiert.
- Chat-Nachrichten verwenden den getrennten Nachrichtentyp
  `lifeledger.test-chat.v1` und werden lokal verschlüsselt gespeichert.

## Architektur

`lifeledger-marmot-host.exe` (Rust, MDK `marmot-app`, gepinnt) läuft als
Kindprozess des Python-Sidecars (Stdio-JSON, Datei
`marmot_bridge.py`). API: `/api/v1/nostr/*`.

## Bekannte Grenzen

- Installer unsigniert (SmartScreen-Warnung); kein Produktionsrelease.
- Der Zwei-Rechner-Test auf zwei echten Windows-Rechnern muss manuell durch
  den Tester erfolgen; CI prüft den Host (Zwei-Geräte-Test mit lokalem Relay)
  und den Installer-Start.
- Relay-Status (*online/offline*) zeigt nur die Verbindbarkeit, **keinen**
  Zustellnachweis. Öffentliche Relays können Nachrichten verwerfen oder
  limitieren.
- Relay-Änderungen in der App veröffentlichen keine neuen Relay-Listen im Netz;
  beide Rechner müssen manuell dieselben Relays führen.
- Sync läuft nur bei entsperrter Sitzung.
- Der automatische Abruf läuft nur, solange die App geöffnet und die Sitzung
  entsperrt ist. Übernommene Daten können nach Bestätigung in der Ansicht
  aktualisiert werden; dabei gehen nicht gespeicherte Eingaben verloren.
- Dokumente, Medikamente und Versicherungen werden nicht synchronisiert.
- Nur synthetische Daten; Löschen = Tombstone, keine physische Löschung auf
  Relays.
