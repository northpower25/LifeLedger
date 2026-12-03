# Client-Owned Encrypted Storage Contract

Version: 1.0

Status: Owner-approved engineering contract; implementation and acceptance
remain blocked until the SQLite, bootstrap, artifact and Windows evidence
gates below are closed.

Owner: Platform Core + VitaFabric

## 1. Scope

This contract closes Sprint 02.5 storage, object, metadata and migration
requirements. It does not implement synchronization, Windows Hello,
recovery codes, authentication changes or a cloud provider.

All authoritative health logic, validation, provenance, consent, capability
checks and conflict resolution remain in VitaFabric. Storage is an
interchangeable infrastructure component with no health logic. Storage and
backup adapters are untrusted encrypted persistence only.

Semantic metadata, including FHIR content, titles, filenames, patient linkage,
provenance and document hashes, is encrypted inside the client-protected
object. A protocol may expose only the minimum opaque routing, version and
transfer fields needed to operate; each field must have a documented purpose
and must not disclose health semantics. The owner confirmed this limited
metadata exposure on 2026-12-03. The complete visible field set and retention
behavior are an implementation evidence item.

## 2. Data and Backup Envelope

Every health-data object and backup object uses AES-256-GCM. The envelope is
`lifeledger-object-envelope` or `lifeledger-backup-envelope`, versioned
independently.

```json
{
  "format": "lifeledger-object-envelope",
  "version": 1,
  "algorithm": "AES-256-GCM",
  "nonce": "<base64, exactly 12 bytes>",
  "ciphertext": "<base64, plaintext length plus 16-byte tag>",
  "aad": {
    "object_id": "<opaque UUID>",
    "object_type": "vita-fhir-resource",
    "object_version": "<opaque monotone or causal version>",
    "key_version": 1
  }
}
```

The nonce is generated with CSPRNG entropy and must never be reused with a key.
Random generation alone does not guarantee uniqueness across peers, resets or
large numbers of objects. A reviewed per-key usage limit and nonce-allocation
strategy are a prerequisite for implementing sync or releasing the envelope
helper. The 16-byte GCM tag is authenticated integrity data and is not a separate secret.
AAD is canonical UTF-8 JSON: sorted keys, no insignificant whitespace. The
exact AAD set is:

```text
format
version
object_id
object_type
object_version
key_version
```

Object payloads contain FHIR resources or binary documents as client-protected
content. Document objects contain the original file bytes. A FHIR
`DocumentReference` describes the logical document but is itself only stored
inside a protected data object; it is never a remote backend metadata field.
Patient linkage, title, filename, provenance, MIME type and SHA-256 document
hash are never exposed as storage metadata.

Unknown envelope versions, unsupported algorithms, missing fields, invalid
base64, duplicate nonce with an unchanged key, wrong AAD or an authentication
failure are fail-closed. The caller must preserve the original object and
surface a `CRYPTO_INTEGRITY_FAILURE`-equivalent error.
The caller must also compare authenticated object identity and version with
the expected local state: successful AEAD verification by itself cannot
detect replacement with a different valid envelope or replay of an old one.
The current standalone helper does not implement these checks or nonce
coordination and is not integrated into a storage or sync path.

## 3. Key Ownership and Rotation

The random 256-bit DEK belongs to the authorized client/user trust boundary.
The storage backend never receives it or any credential capable of deriving
it.

An encrypted backup may contain wrapped DEKs for the Backup Passphrase and
Backup Recovery Secret, as approved by the owner on 2026-12-03. It must never
contain a plaintext DEK, password, Recovery Secret, TOTP secret or Windows
Hello secret. Wrapper format, independent recovery behavior, authenticated
binding to backup generation, limits and rotation must be specified and
verified before backup implementation is considered accepted. Unwrapping a
DEK never authenticates a user or creates a session.

The V1 envelope contains an integer `key_version` but no `key_id`.
The version contains no key or key derivation parameter. Key wrapping,
password derivation and recovery credentials are defined by Sprint 03 and
must preserve this object format.

Key rotation creates new envelope key versions; old objects remain
decryptable, ciphertext is not rewritten unless the client authorizes a
rotation pass. A failed or interrupted rotation never deletes old ciphertext
or claims the old key is retired. Key retirement occurs only after a
completed, auditable re-encryption and local retention of a recovery copy.
Clients must preserve old key versions for offline rollback.

## 4. Minimized Synchronization Metadata

The remote schema permits only:

| Field | Purpose | Required |
|---|---|---|
| `object_id` | opaque retrieval and idempotency key | Yes |
| `object_version` | version/causal ordering | Yes |
| `object_type` | routing to VitaFabric object handler | Yes |
| `object_size` | transfer progress and storage limits | Yes |
| `updated_at` | sync retry/version visibility | Yes |
| `key_version` | select the public key metadata for client decryption | Yes |
| `ciphertext_sha256` | ciphertext corruption detection/deduplication | Optional |
| `author_device_id` | opaque/pseudonymous conflict provenance | Optional |

`updated_at` is required to support conflict retry and stale-object detection;
it must never be the sole conflict priority. `object_size` is required for
bound transfer and resumable sync; it may not reveal plaintext length. It is
prohibited to expose FHIR content, resource type details beyond the opaque
object handler category, document title, original filename, patient or
medication names, plaintext hash, DEK, KEK or credential material.

The field `author_device_id` is a rotating pseudonymous identifier, not a
stable hardware identifier. The backend must not receive serials,
Windows-user identities or account names. User-facing conflict review is
performed locally after decryption.

## 5. Multi-Device Conflict Authority

Every authorized decrypt-capable client is a peer data author. No client is
primary or master. VitaFabric applies the versioned conflict contract:

1. Existing or mergeable causal successor: apply as a normal update.
2. Independent mergeable fields: merge only explicit VitaFabric-supported
   fields and retain both provenances.
3. Non-mergeable changes: retain both encrypted variants and require explicit
   user resolution.
4. Delete versus change: preserve a confirmed tombstone; restore requires a
   new, explicitly authorized version.
5. Concurrent deletions: collapse to the same tombstone.

The sync backend stores only resulting encrypted variants and causality
metadata. It has no conflict decision authority.

## 6. Offline and Interruption Behavior

Writes use an atomic local commit boundary. Remote push is an idempotent
copy of a complete object. Partial remote uploads are ignored until a
complete object is acknowledged. A client may queue objects while offline and
resume from the same object ID and version.

No remote success acknowledgement may be interpreted as VitaFabric semantic
approval. Each client decrypts, validates and applies objects locally through
VitaFabric.
