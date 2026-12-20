# Security Negative Test Matrix

Die Zielsemantik ist fail-closed. Fehlende, widerrufene, veraltete oder
unzulässige Autorisierung darf keinen Zugriff oder keine Mutation freigeben.
Bekannte Abweichungen dürfen nicht als Expected Failure festgeschrieben werden.

| Sicherheitsfall | Konkreter Test | Aktuelles Ergebnis | Gate |
| --- | --- | --- | --- |
| Ungültige/abgelaufene Session | `backend/tests/test_api.py::test_sqlcipher_diagnostic_requires_an_authenticated_session`, `test_session_touch_uses_inactivity_timeout_without_refresh_token`, `test_expired_session_is_rejected_and_removed_from_protected_routes` | `PASS` | Fehlende Credentials, Touch-Lifecycle und gealterter Bearer-Token in gepinnter Vollsuite bestanden |
| TOTP-Replay / paralleler Verbrauch | `backend/tests/test_identity_store.py::test_totp_state_is_independent_and_replay_protected`, `test_concurrent_totp_consumption_and_write_failure` | `PASS` | Gepinnte Vollsuite |
| Passkey-Challenge wiederverwendet oder Kontext falsch | `backend/tests/test_passkey_challenge.py`, `test_passkey_verification.py` | `PASS` (10 relevante Tests) | verfügbar |
| MFA-/Faktor-Bypass | `backend/tests/test_identity_store.py::test_passkey_policy_is_persisted_and_totp_cannot_bypass_it`, `test_api.py::test_passkey_policy_cannot_be_bypassed_by_totp_for_restore` | `PASS` | Gepinnte Vollsuite; Windows-Hardware separat |
| Fehlender/widerrufener Consent | `backend/tests/test_nostr_sync.py::test_sync_cannot_be_enabled_when_patient_consent_is_revoked`, `test_revoked_patient_consent_does_not_consume_incoming_event` | `PASS` | Gepinnte Vollsuite |
| Fehlende/widerrufene Capability | `backend/tests/test_nostr_sync.py::test_revoked_patient_capability_stops_outgoing_sync`, `test_revocation_replicates_and_incompatible_capability_fails_closed` | `PASS` | Gepinnte Vollsuite |
| Falscher Owner | `backend/tests/test_api.py::test_replace_other_owner_requires_fresh_factors_and_invalidates_session`, `test_streaming_backup.py::test_streaming_archive_rejects_wrong_passphrase_and_tampering` | `PASS` | Gepinnte Vollsuite |
| Veraltete oder wiederholte Operation | `backend/tests/test_passkey_challenge.py::test_challenge_is_consumed_once_even_with_concurrent_requests`, `test_causal_patient_store.py::test_changed_event_id_and_sequence_reuse_are_quarantined` | `PASS` | Gepinnte Vollsuite |
| Audit-/Transaktionsfehler | `backend/tests/test_api.py::test_unlock_survives_isolated_audit_failure_without_allowing_totp_replay`, `test_authorization_denial_rolls_back_work_and_persists_audit` | `PASS` | Gepinnte Vollsuite |
| Unzulässiger Scope / privater IPC-Kanal | `backend/tests/test_api.py::test_packaged_api_requires_the_private_host_channel`; Tauri `api_request_validation.rs` | `BLOCKED` | App/SQLCipher bzw. Rust |
| Manipulierter Ciphertext/Wrong Key/Missing Blob | `backend/tests/test_crypto.py::test_versioned_object_envelope_is_authenticated_and_fail_closed`, `test_document_blobs.py::test_blob_rejects_tampering_wrong_key_missing_and_wrong_identity` | `PASS` | verfügbar |
| Beschädigtes/abgeschnittenes Backup | `backend/tests/test_streaming_backup.py::test_backup_rejects_truncated_file`, `test_streaming_archive_rejects_wrong_passphrase_and_tampering` | `PASS` | Gepinnte Vollsuite |
| Abgebrochene Dateiveröffentlichung/Replace | `backend/tests/test_api.py::test_interrupted_replacement_preserves_previous_database` | `PASS` | Gepinnte Vollsuite |
| Falscher/veralteter Geräte-Epoch/Widerruf | `backend/tests/test_nostr_sync.py::test_pairing_invite_rejects_tampered_or_stale_signed_offer`, `test_historical_self_revocation_does_not_override_recent_reapproval` | `PASS` | Backend-Testclient; reales MDK bleibt separat |
| Ungültiger/unerwarteter MIME-Inhalt | `frontend-desktop/tests/documents.test.ts` | `PASS` | Node |
| Keine überschreibende/abgebrochene Backup-Datei | `frontend-desktop/tests/backup.test.ts` | `PASS` | Node |
| Fehlender synthetischer Marker | `backend/tests/test_functional_baseline.py::test_synthetic_golden_fixture_rejects_missing_synthetic_marker` | `PASS` | verfügbar |

## Security Finding

**SF-DEL003-001 – Tauri-IPC-Testlücke, kein nachgewiesener Host-/Scheme-Bruch.**
Die Rust-Validierung akzeptiert ausschließlich Pfade mit Präfix `/api/v1/`,
Methoden GET/POST/PUT/DELETE und nur die Coverage-Query; die Anfrage wird an
einen gepinnten `https://127.0.0.1:<port>`-Client angehängt und verwendet
keinen vom WebView wählbaren Host. Request-Authorization erlaubt nur das
Präfix `Bearer ` und lehnt ASCII-Steuerzeichen ab. Damit ist im Review kein
SSRF-, Host- oder Header-Injection-Pfad nachweisbar.

Die Unit-Abdeckung charakterisiert jedoch kodierte Traversierung, Fragmente,
malformierte Prozentkodierung und die resultierende `reqwest`-URL-Boundary
nicht. Das ist ein P2-Testgap, kein als Regression erwünschtes Verhalten.
Empfehlung: Tests in einem separaten, produktionsnahen Tauri-/reqwest-PR
ergänzen und unerwartet akzeptierte Eingaben dort technisch entscheiden.
Keine Produktänderung erfolgt in DEL-003.

**SF-DEL003-002 – API-Contract-Sicht ist nicht Runtime-Sicht.**
Der statische Contract-Check kann nicht allein beweisen, dass
Sicherheitsdependencies zur Laufzeit greifen. Auf dem integrierten Stand wurde
deshalb zusätzlich die vollständige gepinnte Backend-Suite ausgeführt
(`323 passed, 5 Windows skips`). Die statische Prüfung substituiert diesen
Runtime-Lauf weiterhin nicht.
