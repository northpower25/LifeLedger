# API Compatibility Report

## Mechanismus

`backend/scripts/check_functional_baseline.py` liest ausschließlich die
eingecheckten OpenAPI-Artefakte und Frontend-Quellen. Es ändert keine API-Datei.
Der Check prüft:

1. JSON und YAML sind inhaltlich identisch.
2. Der kanonische SHA-256-Fingerabdruck des **gesamten** OpenAPI-Dokuments ist
   unverändert. Dadurch werden auch Request-/Response-Modelle, Komponenten,
   Statuscodes und Fehlerantworten statisch festgehalten.
3. 21 explizit repräsentative Contract-Pfade mit 27 Slice-Operationen und ihren
   Methoden sind separat benannt; der Vollfingerabdruck deckt alle 108 Pfade
   und 121 Operationen des eingecheckten Contracts ab.
4. Geschützte Medical-/Backup-Operationen sowie Owner-Lock deklarieren
   `HTTPBearer`; Owner-Status, Unlock und Backup-Recovery bleiben bewusst
   öffentlich.
5. Statisch erkennbare `api(...)`-Pfade des Frontends existieren im Contract.
   Für statische Pfade werden zudem die Request-Methoden aus `RequestInit`
   geprüft. Dynamische Pfad-Hilfsfunktionen werden bewusst als Warnung
   ausgewiesen und benötigen Runtime-/Review-Evidence.
6. Die Requirements- und Golden-Fixture-Matrix ist vollständig und referenziert
   ausschließlich vorhandene Pfade.

Der zugehörige Test ist
`backend/tests/test_functional_baseline.py::test_checked_in_api_contract_supports_frozen_client_operations`.

## Ergebnis

| Check | Ergebnis | Beleg |
| --- | --- | --- |
| JSON/YAML-Parität | `PASS` | `check_openapi_pair` in `backend/scripts/check_functional_baseline.py` |
| Frontend-Pfadmenge | `PASS` | `check_frontend_paths` |
| Bearer-Semantik repräsentativer geschützter Routen | `PASS` | `check_contract` |
| Owner-Lock-Bearer und explizit öffentliche Owner-/Recovery-Operationen | `PASS` | `check_contract` |
| Gesamter OpenAPI-Fingerprint mit Schemas, Status- und Fehlerantworten | `PASS` | `check_openapi_fingerprint` |
| Öffentliche Recovery-Semantik | `PASS` | `POST /api/v1/backup/recover` bleibt ohne Bearer-Sicherheitsanforderung |
| FastAPI-Runtime vs. OpenAPI-Dateien | `PASS` | `test_api.py::test_checked_in_openapi_contract_matches_fastapi` in gepinnter Vollsuite grün |
| Alt-/Neu-Client-Kompatibilitätsmatrix | `BLOCKED` | keine produktive zweite Clientversion im Scope |
| Breaking-Diff gegen eine genehmigte Vorgängerversion | `BLOCKED` | diese Baseline friert den aktuellen Stand ein; eine Versionsdiff-Policy ist Folgearbeit DEL-010 |

## Einordnung

Ein erfolgreicher statischer Check bleibt kein Ersatz für einen
FastAPI-Runtime-Lauf. Am aktuellen Integrationscommit wurden daher sowohl
der statische Check als auch
`test_api.py::test_checked_in_openapi_contract_matches_fastapi` im gepinnten
Backend-Lauf ausgeführt. Es wurden keine Routen, Schemas, Statuscodes oder
Fehlerantworten geändert, um den Check grün zu machen.
