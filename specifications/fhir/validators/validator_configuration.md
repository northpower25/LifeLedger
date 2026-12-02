# Validator Configuration

Version: 1.0.0 (Zielversion)  
Status: Zielversionen beschlossen; HL7-Integration und Paketprüfsummen noch ausstehend

## 1. Vorgesehene Umgebung

Produkt: HL7 FHIR Validator `6.5.17`; FHIR R4 `4.0.1`. Sämtliche
CI-, Entwicklungs- und Testumgebungen verwenden exakt dieselbe Version.
Ausführung und alle Pflichtprüfungen funktionieren offline ohne Cloud,
Internet oder Terminologieserver. Artefakt-URLs, Versionen und die verfügbare
Validator-Prüfsumme stehen in der
[Validator-Lockdatei](../validator-lock.md). Paket-Prüfsummen werden bei
erstem erfolgreichem Download ergänzt.
Die Java-Runtime ist noch nicht gepinnt; für die HL7-Validator-Ausführung ist
ein festes Runtime-Artefakt vor der Release-Abnahme erforderlich.

Als Offline-Pakete beschlossen sind `hl7.fhir.r4.core#4.0.1` und
`hl7.fhir.uv.extensions.r4#5.2.0`. Das bereitgestellte R4-Archiv und seine
Metadaten sind geprüft; ein Abgleich mit dem Originalregister steht aus. Das
bereitgestellte Paket ohne
Suffix `.r4` deklariert FHIR R5 und eine R5-Terminologieabhängigkeit und ist
nicht mit der freigegebenen R4-Variante identisch; siehe
[Lockdatei](../validator-lock.md). SNOMED CT,
nationale Terminologieserver und proprietäre Erweiterungen sind ausgeschlossen.
Fehlende Pflicht-Assets dürfen nicht als erfolgreiche Validierung gelten.

Der netzwerkisolierte Startversuch des Validators verlangte zusätzlich
`hl7.fhir.xver-extensions#0.1.0` und `hl7.terminology.r4#6.2.0`. Nach deren
temporärer Bereitstellung versucht er weiterhin `hl7.terminology#null`
online aufzulösen; die Ursache ist offen. Die zusätzlichen Pakete sind noch
nicht für die Anwendung ausgeliefert oder vollständig lizenzrechtlich geprüft.
Ein Terminologiepaket ist kein Terminologieserver; ausgeschlossene oder
lizenzpflichtige Inhalte dürfen nicht ungeprüft übernommen werden.

## 2. Pipeline und Fehlerbehandlung

JSON-Parsing → FHIR-Struktur → versioniertes Profil → Terminologie und
Referenzen → Persistierung. Die Referenzprüfung umfasst auch lokale
Existenz- und Zugriffsprüfung; ein allgemeiner FHIR-Validator ersetzt diese
Anwendungsprüfung nicht. Ungültige Eingaben dürfen weder Ressource noch
Änderungsereignis persistieren.

| Schweregrad | Zielverhalten |
| --- | --- |
| Fehler, einschließlich fataler Fehler | Ressource ablehnen, Audit-Ereignis ohne Gesundheitsinhalt |
| Warnung | Ressource speichern, Warnstatus ausweisen, Audit-Ereignis |
| Information | Meldung ignorieren, Ressource speichern |

`STRICT` bedeutet, dass Validatorfehler die Ressource ablehnen und nicht
persistieren; der Ablehnungsversuch erzeugt ein Audit-Ereignis ohne
Gesundheitsinhalt. Warnungen erlauben Speicherung, werden als Warnstatus
ausgewiesen und auditiert. Informationsmeldungen werden ignoriert, die
Ressource wird gespeichert. Ein Validatorausfall oder fehlende Pflicht-Assets
ist ein sichtbarer Fehler und niemals ein Erfolg-Fallback. Security-Audits
ohne Owner-Schlüssel verwenden den bestehenden Security-Auditpfad; sie dürfen
keine Inhalte protokollieren.

### Dokument-Hash-Ausnahme

Der MVP speichert bestehende `Attachment.hash`-Werte unverändert und erzeugt
auch für neue Dokumente SHA-256. Der Export übernimmt den Hash unverändert.
Das weicht von der FHIR-R4-Festlegung für `Attachment.hash` (SHA-1) ab. Die
Abweichung ist eine ausdrücklich festgelegte MVP-Ausnahme: weder Rekalkulation
noch Migration. Profil- und Validator-Tests müssen diese Ausnahme kenntlich
machen; das Projekt darf darauf basierend keine vollständige
R4-Profilkonformität für diese Attachments behaupten. Die übrigen Struktur- und
Referenzprüfungen bleiben verpflichtend.

Falls der gepinnte HL7-Validator genau diese bekannte SHA-256-Abweichung als
Fehler meldet, wird ausschließlich diese Regel auf den expliziten Warncode
`ATTACHMENT_HASH_SHA256_PROFILE_DEVIATION` abgebildet. Der Datensatz wird mit
Warnstatus gespeichert und auditiert. Jeder weitere Validatorfehler führt
unverändert zur Ablehnung. Ein Test-Fixture muss die Ausnahme und das
unveränderte Exportverhalten beweisen.

## 3. Profile und Nachweise

### Implementierungsstatus des Importpfads

Der aktuelle Desktop-Import ruft den HL7 Validator noch nicht auf. Er verwendet
einen begrenzten lokalen JSON-Parser und Normalisierer für die dokumentierten
Ressourcen und Regeln; dieser prüft weder sämtliche FHIR-R4-Invarianten noch
die maschinenlesbaren Profile. Importvorschau und erfolgreiche lokale
Normalisierung sind deshalb ausdrücklich **kein** Nachweis für HL7-
Validierung oder vollständige FHIR-Konformität. Die Offline-Validator-
Integration bleibt vor der Sprintfreigabe offen.

Für Patient, Coverage und die Länder-Extension sind versionierte
`StructureDefinition`-Dateien mit kanonischer URL, Basisprofil und
Kardinalitäten sowie ValueSets vorhanden:
[Patient](../profiles/core_patient_profile.md),
[Coverage](../profiles/core_coverage_profile.md),
[Validator-Lock](../validator-lock.md).
Unabhängige Prüfung und Ausführung mit dem HL7-Validator stehen noch aus.
Die vorhandenen Profile und ValueSets sind noch nicht durch den HL7-Validator
verifiziert:
[Patient StructureDefinition](../profiles/core_patient_profile.json),
[Coverage StructureDefinition](../profiles/core_coverage_profile.json),
[Country Extension](../extensions/coverage-country.json).
`DocumentReference` und `MedicationStatement` bleiben beim Bundle-Export zu
berücksichtigen; ihre HL7-Profilvalidierungstiefe ist gesondert festzulegen.

Für alle betroffenen Ressourcen und Referenzen sind synthetische gültige und
ungültige Fixtures mit erwarteten Ergebnissen sowie reproduzierbare Tests
bereitzustellen. Erste Sprint-02-Fixtures liegen in `fixtures/valid/` und
`fixtures/invalid/`; sie werden bislang nur durch projektlokale Checks
geprüft, nicht durch den HL7-Validator. Das bestehende
[`validate_fhir_fixtures.py`](../tests/validate_fhir_fixtures.py) prüft
projektlokale Strukturen und ist **kein** HL7-Validator.
