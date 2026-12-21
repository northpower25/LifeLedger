# Nostr/Marmot Regression Matrix

Kein Backend-Fake, Desktop-Mock oder einzelner Rust-Test wird als realer
zwei-Windows-Geräte-Nachweis gewertet.

| Ebene | Abgedeckte Funktion | Testpfad | Ergebnis | Blocker/Interpretation |
| --- | --- | --- | --- | --- |
| Backend-Testclient | Pairing, Einladung, Annahme/Ablehnung, FULL/NEW_ONLY, Consent, Capability, Revocation, Causal Replay | `backend/tests/test_nostr_sync.py` | `PASS` | 100 fokussierte Nostr-/Causal-Tests inklusive Testclient-Sync grün. |
| Backend-Fake-Marmot | Hostaufrufe, Queue, Retry, Group-ID- und Member-Verhalten | `backend/tests/fake_marmot_host.py`, `test_nostr_sync.py` | `PASS` für Fake-Host-Ebene | Kein Beleg für echten MLS-/MDK-Datentransport. |
| Causal Event Unit | Signatur, Canonicalisierung, Parent/Sequence, Tombstone, Unicode/Size | `backend/tests/test_causal_patient_event.py` | `PASS` | Teil der 100 fokussierten Nostr-/Causal-Tests. |
| Causal Store | Gap, Duplicate, Collision, Quarantäne, Restart, Replay | `backend/tests/test_causal_patient_store.py` | `PASS` | Gepinnte SQLCipher-/Persistenzsuite grün. |
| Frontend | Polling, Retry, Revocation, Host-unavailable, Pairing-/Sync-UX | `frontend-desktop/tests/nostr.test.tsx`, `sync-worker.test.tsx` | `PASS` (Teil der 62 Vitest-Tests) | Mocked Frontend; kein echter Marmot-Prozess. |
| Rust/Marmot-Host | Zwei Hostidentitäten, LocalRelay, MLS-Mitgliedschaft, Nachrichten, Gerätelink/Sync | `backend/marmot-host/tests/two_devices.rs` | `BLOCKED` | MDK-Checkout am Pin `64d29df981a28d20c9280ecf49edb779ec225d73` fehlt; `build.sh` verlangt diesen externen Workspace. |
| Reales Zwei-Windows-Geräte-Szenario | Zwei Prozesse/Geräte, Neustart, Reconnect, UI, QR, Vergleichscode, MFA, MLS | keine automatisierte lokale Suite | `BLOCKED` | Erfordert zwei Windows-Laufumgebungen und reale Betriebssystem-/Hardware-Grenzen. |

## Kritische Preservation-Fälle

Die Backend-Testclient-Nachweise für folgende Fälle liefen im aktuellen
100-Test-Nostr/Causal-Lauf erfolgreich:

- getrennte Geräteidentitäten und signierter Offer: `test_pairing_offer_invite_accept_bootstraps_only_pending_authority`;
- sechseliger Vergleichspfad und Ablehnung: `test_pairing_accepts_real_marmot_group_id_and_declines_stale_invites`;
- Epoch-Rotation/Widerruf: `test_revoked_device_can_issue_fresh_pairing_epoch_after_explicit_rotation`;
- Resume/Re-Pair: `test_pairing_resumes_when_marmot_already_has_member`;
- Replay/Deduplizierung/Kausalität: `backend/tests/test_causal_patient_store.py`;
- `FULL`/`NEW_ONLY`: `test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent`;
- historische Dokumente und zielgerichteter Import:
  `test_full_import_includes_historical_documents`,
  `test_full_import_targets_only_the_device_that_confirmed_it`.

Noch blockiert bleiben ausschließlich:

- Gruppenpersistenz und Geräteentfernung im realen MDK-Host:
  `backend/marmot-host/tests/two_devices.rs`;
- der reale Zwei-Windows-Geräte-/MFA-/QR-Nachweis.

Nostr-, Marmot-, MLS-, Pairing- und Sync-Protokolle wurden in DEL-003 nicht
verändert.
