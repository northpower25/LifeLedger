# API Alignment Report

## Quellen

- Ziel: RFC-0016
- Technische Source of Truth: `docs/implementation/openapi.json`
- Implementierung: FastAPI
- Historischer/klinischer Zieltext: `specifications/contracts/contract_api_v1.md`

## Klassifikation

| Kategorie | Definition |
|---|---|
| MATCH | OpenAPI und Implementierung stimmen technisch überein |
| MISSING | Vertrag fordert Operation/Schema, das fehlt |
| CONFLICT | Vertrag und Implementierung oder OpenAPI widersprechen sich |

## Befunde

| Bereich | Kategorie | Befund | Migration |
|---|---|---|---|
| `/api/v1/health` | MATCH | OpenAPI und FastAPI vorhanden | Beibehalten |
| Owner Setup/Unlock/Lock | MATCH | Implementierung und OpenAPI vorhanden | In Policy-Matrix aufnehmen |
| Patient Create/List | MATCH | `/patients` vorhanden | Update/Delete als Future/Platform kennzeichnen |
| Patient Get/Update | MISSING | Contract nennt Get/PUT, Slice nur POST/List | Kein stilles Hinzufügen; erst Profilmigration |
| Document Import/List | MATCH | Slice-Pfad vorhanden | Attachment-Mapping migrieren |
| Document Get/File | MISSING | Contract nennt `/documents/{id}` und `/file` | Slice kann Inline aus List lesen; separater Download später |
| Medication Create/List | MATCH | Slice-Pfad vorhanden | R4 Status-/Coding-Migration |
| Medication Get/Update | MISSING | Contract nennt `/medications` Update | Kein Sneaker-Update in V1 |
| Timeline | MATCH | `/patients/{id}/timeline` vorhanden | Paging/Sortierung v1 festlegen |
| Consent/Capabilities | MISSING | Altvertrag erwähnt generische Endpunkte | Bestehende lokale Consent-Revoke-Regel als OpenAPI dokumentieren |
| Backup | CONFLICT | Altvertrag `/backup/create`, Implementierung `/backup` | OpenAPI behält `/backup`; Legacy-Verweis entfernen oder migrationieren |
| Audit API | MISSING | `/audit` im Vertrag, kein Slice-Endpoint | Als Plattformziel ausweisen |
| Event API | MISSING | Subscribe/Replay im Vertrag, keine HTTP-API | Als Level 3/4 roadmapen |
| Standard Error Envelope | CONFLICT | Vertrag verlangt success/error; OpenAPI/FastAPI liefern direkte/HTTP-Detail-Responses | RFC-Fehlermodell als Migrationsvorgabe definieren |
| Errors mit correlation ID | MISSING | RFC-0016 verlangt opake Korrelations-ID | Nach Schema ergänzen, keine Daten in Fehlern |
| Pagination | MISSING | Kein vollständiges Pro-Kuhnregelwerk | Für Listen später festlegen |
| Idempotency | MISSING | Keine vertraglich dokumentierten Idempotency Keys | Mutationen vor Plattformfreigabe prüfen |
| 429/500/503 | MISSING | Statusvorgaben fehlen pro Operation | OpenAPI muss Operation-Responses enthalten |
| Consent/Capability per Endpoint | MISSING | Prosa vorhanden, nicht maschinenlesbar | Policy-Matrix mit Read/Write/Add-Operation |
| OpenAPI 3.1 | MATCH | Aktuelle Datei ist 3.1.0 | Export aus FastAPI bleibt Pflicht |

## Migration

1. OpenAPI wird aus FastAPI generiert und als checked-in Contract geprüft.
2. Fehler werden in einem versionierten `ProblemResponse`-Schema vereinheitlicht.
3. Der historische Markdown-Contract erhält Nur-Zielstatus und verweist auf
   Slice/OpenAPI.
4. Neue Endpunkte werden nur über RFC/API-Contract und Migration-Plan eingeführt.
5. OpenAPI erhält für jede geschützte Operation Consent, Capability und Audit
   als dokumentierte Metadaten oder externe Policy-Matrix.
