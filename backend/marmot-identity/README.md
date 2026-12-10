# Experimental Marmot identity library

This internal Rust library uses Marmot Development Kit v0.23.0 at the pinned
commit in `Cargo.lock` for Nostr account creation, public key derivation,
private key reveal, and password-protected NIP-49 export/import. Production
construction uses the OS credential store and has no plaintext file fallback.
Tests use an in-memory secret store and synthetic keys only.

This is not yet connected to the Python backend, app, relay or Marmot runtime.
It is **not an authorization boundary**: a future caller must enforce fresh
Owner authentication and every configured MFA factor separately for each
sensitive operation, protect IPC, record audit events without secret values,
and fail closed. No UI, API or process endpoint may expose this library before
those checks are implemented and tested. Identity creation and import are
serialized within one library instance; the caller must additionally
serialize access across processes and instances sharing an account home.

The existing LifeLedger backup does not include this separate credential store
or any MLS state. Import transfers only the Nostr identity, not group
membership; authenticated device pairing and recovery remain unimplemented.
The shared `nsec` compromises the same account on every device if disclosed,
and device removal does not rotate it. Only synthetic testing is permitted.

```sh
cargo test --locked --manifest-path backend/marmot-identity/Cargo.toml
```
