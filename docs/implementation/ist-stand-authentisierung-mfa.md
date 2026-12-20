# Implementierter IST-Stand: Authentifizierung und MFA

Stand: 2026-12-20

Codebasis: Commit
`09c65c3a88a30924a990571317997f622f5be816`

## Zweck und Quellen

Dieses Dokument beschreibt den aktuell implementierten lokalen
Authentifizierungs- und MFA-Ablauf der Windows-Anwendung. Es trennt
Authentifizierungsfaktoren, Entsperrung des Datenbankschlüssels und
Sitzungsverwaltung. Spezifikationsentwürfe oder nicht umgesetzte Ziele werden
nicht als implementiert dargestellt.

Primärquellen:

- [`backend/lifeledger/app.py`](../../backend/lifeledger/app.py)
- [`backend/lifeledger/identity_store.py`](../../backend/lifeledger/identity_store.py)
- [`backend/lifeledger/totp.py`](../../backend/lifeledger/totp.py)
- [`backend/lifeledger/passkey_verification.py`](../../backend/lifeledger/passkey_verification.py)
- [`backend/lifeledger/windows_login.py`](../../backend/lifeledger/windows_login.py)
- [`backend/lifeledger/windows_key_wrapper.py`](../../backend/lifeledger/windows_key_wrapper.py)
- [`frontend-desktop/src-tauri/src/windows_hello.rs`](../../frontend-desktop/src-tauri/src/windows_hello.rs)
- [`frontend-desktop/src-tauri/src/windows_passkey.rs`](../../frontend-desktop/src-tauri/src/windows_passkey.rs)

## Kurzüberblick

| Bereich | Implementierter Stand |
| --- | --- |
| lokaler Owner | genau ein Owner je lokaler Datenbank |
| Passwort | Argon2id-Hash und separater DEK-Wrapper |
| TOTP | RFC-6238, 6 Ziffern, 30 s, lokaler Replay-Schutz |
| Passkey/WebAuthn | Registrierung, Login und Reauthentifizierung |
| Windows Hello | eigener KeyCredential-/Signaturpfad, getrennt von Passkey |
| MFA-Policies | `totp`, `passkey`, `passkey_totp_any`, `passkey_totp` |
| Session | zufälliger Bearer-Token, nur im Backend-Prozess |
| Session-Lebenszeit | anfänglich 30 Minuten; begrenztes Touch |
| Reauthentifizierung | für sensible Security-, Recovery- und Pairing-Operationen |
| externer Identity Provider | nicht vorhanden |
| SMS/E-Mail/allgemeine Recovery-Codes | nicht implementiert |

## Owner und Setup

Die Datenbank ist auf einen einzigen lokalen Owner begrenzt. Der Setup erzeugt:

- eine Owner-ID;
- einen zufälligen 256-Bit-Datenbankschlüssel;
- Passwort-Hash und Schlüsselwrapper;
- einen TOTP-Seed;
- Consent- und Capability-Grundzustände;
- nach erfolgreicher Bestätigung die erste lokale Session.

Die MFA-Policy wird beim Setup festgelegt. Passkey-Credentials und weitere
TOTP-Credentials können später nach frischer Reauthentifizierung verwaltet
werden.

## Zwei Funktionen des Passworts

Das Passwort hat zwei getrennte Rollen:

1. Der gespeicherte Argon2id-Hash authentifiziert das Owner-Passwort.
2. Eine Argon2id-Ableitung mit dem Bootstrap-Salt entschlüsselt den
   AES-256-GCM-Wrapper des 256-Bit-DEK.

Parameter:

- Argon2id;
- Zeitkosten 3;
- Speicher 65.536 KiB;
- Parallelität 1;
- 32 Byte Ableitung bzw. Hashlänge;
- 16 Byte Salt.

Ein erfolgreich geöffneter DEK ist noch keine fertige Login-Session. Danach
müssen Owner-Zuordnung, Setupbestätigung, MFA, optionaler DB-Integritätscheck
und gegebenenfalls Passkey-/Windows-Hello-Nachweis erfolgreich sein.

## TOTP

`totp.py` akzeptiert sechsstellige TOTP-Codes im 30-Sekunden-Fenster vom
vorherigen bis zum nächsten Zeitschritt. Ein verbrauchter oder älterer
Zeitschritt wird nicht wieder akzeptiert.

Der aktuelle Zeitschritt wird im separaten IdentityStore gespeichert. Falls
dieser State bei älteren Testständen fehlt, kann der im Owner-Datensatz
gespeicherte Schritt als Fallback verwendet werden. Der Replay-Schutz schützt
gegen eine einfache Wiederholung, setzt aber eine hinreichend korrekte lokale
Uhr voraus.

## Passkey/WebAuthn

Passkey-Challenges sind zufällig, 32 Byte lang, an Owner, Zweck, Credential
und Zeit gebunden und einmalig. Unterstützte Zwecke sind Registrierung, Login
und Reauthentifizierung.

Bei Registrierung und Assertion werden geprüft:

- RP-ID und Origin;
- `crossOrigin == false`;
- User Verification `REQUIRED`;
- übereinstimmende Credential-ID;
- gespeicherter öffentlicher Schlüssel und Signatur;
- Backup-Eligibility-Zustand;
- Signaturzähler, sofern dieser vom Authenticator verwendet wird.

Der Windows-Client führt die WebAuthn-Ceremony im Tauri-Rust-Pfad aus; das
Backend verifiziert die Antwort.

Bis zu 16 TOTP- und 16 Passkey-Credentials können gespeichert werden. Das
Hinzufügen, Umbennen und Entfernen ist reauthentifiziert. Das letzte nach
Policy notwendige Credential darf nicht entfernt werden.

## Windows Hello

Windows Hello ist ein eigener Pfad und nicht identisch mit WebAuthn/Passkey:

1. Tauri registriert eine Windows-KeyCredential.
2. Das Backend gibt eine Challenge aus und prüft Signatur, Credential-ID und
   Owner-Bindung.
3. Bei erfolgreicher Registrierung wird der aktive DEK in einem
   Windows-DPAPI-gebundenen Envelope abgelegt.
4. Für Windows-Login öffnet der lokale Wrapper den DEK, und das Backend prüft
   Hello-Signatur sowie die noch erforderlichen TOTP-/Passkey-Faktoren.

Ein erfolgreiches DPAPI-Unwrap ist ausdrücklich kein Authentifizierungsbeweis;
die signierte Hello-Challenge bleibt erforderlich.

## MFA-Policies

Das Passwort bleibt beim Passwort-/Passkey-Endpunkt immer erforderlich, um den
DEK-Wrapper zu öffnen. Windows Hello kann den Passwortanteil durch den
DPAPI-/Hello-gebundenen DEK-Umschlag ersetzen, nicht aber die Policy-Faktoren.

| Policy | Passwort-/Passkey-Pfad | Windows-Hello-Pfad |
| --- | --- | --- |
| `totp` | Passwort + TOTP | Hello + TOTP |
| `passkey` | Passwort + Passkey | Hello + Passkey |
| `passkey_totp_any` | Passwort + (Passkey oder TOTP) | Hello + (Passkey oder TOTP) |
| `passkey_totp` | Passwort + Passkey + TOTP | Hello + Passkey + TOTP |

`passkey_totp` ist damit die stärkste implementierte Kombination.
Policy-Wechsel sind nur in freigegebene, lockout-sichere Richtungen möglich.

## Login- und Unlock-Endpunkte

### Passwort + TOTP

`POST /api/v1/owner/unlock` öffnet den Bootstrap-DEK-Wrapper und prüft danach
Owner, Setupstatus und TOTP. Bei `passkey_totp_any` kann dieser Endpunkt den
TOTP-Zweig benutzen.

Bei `passkey` oder `passkey_totp` weist der normale Unlock mit
`passkey_authentication_required` auf den Passkey-Endpunkt.

### Passkey

Der Passkey-Flow besteht aus:

- Challenge-Endpunkt;
- lokaler Tauri-WebAuthn-Ceremony;
- `POST /api/v1/owner/passkey/login`.

Der Login öffnet zuerst den DEK mit dem Passwort, prüft dann Passkey und bei
Policybedarf TOTP, kontrolliert die DB und gibt die Session aus.

### Windows Hello

Der Hello-Flow besteht aus Login-Challenge, lokaler KeyCredential-Signatur,
MFA-Prüfung nach Policy und Öffnung des DPAPI-/AES-GCM-DEK-Envelopes. Nach
Erfolg besitzt die Session die Methode `windows`.

## Session

`SessionStore` liegt ausschließlich im Arbeitsspeicher des Python-Prozesses:

- Token: `secrets.token_urlsafe(32)`;
- Inhalt: Owner-ID, aktiver DEK, Loginmethode, Challenge-Binding, Ablaufzeit
  und Aktiv-Flag;
- Ausgabe als Bearer-Token;
- Anfangslaufzeit: 30 Minuten;
- kein persistentes oder refreshbares Token;
- eine neue Session invalidiert alle vorherigen Sessions;
- Lock, Restore, Ablauf, Prozessende oder Reset entfernen die Session.

`owner/session/touch` kann die Restlaufzeit auf 1 bis 30 Minuten setzen. Das
ist kein OAuth-Refresh und kein dauerhaft verlängertes Login. Ein normaler
API-Aufruf verlängert die Session nicht automatisch.

## Frische Reauthentifizierung

`verify_session_reauthentication` wird für sensible Änderungen verwendet,
unter anderem für:

- TOTP-/Passkey-/Windows-Hello-Verwaltung;
- Backup-Replace und Recovery-Vorgänge;
- NOSTR-Identität, Export, Import und Relayänderungen;
- Pairing, Revocation und Restore;
- lokalen Client-Reset;
- Diagnoseoptionen.

Die vorhandene Session allein reicht nicht. Eine Passwort-Session muss Passwort
und den konfigurierten MFA-Nachweis erneut liefern. Eine Windows-Session muss
einen frischen Hello-Proof und den Policy-MFA-Nachweis liefern.

## Persistenz der MFA-Zustände

Der IdentityStore speichert TOTP- und Passkey-Daten getrennt von der
verschlüsselten Health-DB. Die Datei wird:

- mit Windows-DPAPI und owner-gebundener Entropie geschützt;
- über eine temporäre Datei atomar ersetzt;
- unter Unix mit Modus `0600` geschrieben;
- durch einen lokalen Zustandslock serialisiert.

Gespeichert werden MFA-Policy, TOTP-Seeds und Replay-Schritte,
Passkey-Credentials und Signaturzähler sowie optional die Windows-Bindung.

## Recovery

Implementiert sind getrennte Recoveryzwecke:

- **Backup-Passphrase:** öffnet den Backup-DEK-Wrapper; ersetzt nicht das
  spätere Owner-Login.
- **Backup-Recovery-Secret:** zweiter 32-Byte-Wrapper für die Backupdatei;
  kein MFA-Einmalcode.
- **Passkey-Recovery-Key:** portable Struktur zum Wiederzuordnen eines
  gespeicherten Passkey-Credentials.
- **TOTP-Seed:** Wert zum initialen Einrichten eines Authenticators.

Windows-Hello-Bindungen bleiben an das ursprüngliche Windows-Konto gebunden.
Ein allgemeiner Satz von MFA-Einmalcodes, eine Passwortvergessen-Funktion mit
Remote-Reset oder ein Cloud-Recovery-Service sind nicht implementiert.

Beim Zusammenführen eines Auth-Backups werden TOTP-Replay- und
Passkey-Signaturzähler nicht rückwärts gesetzt.

## Tests

Vorhandene Tests decken unter anderem:

- TOTP-Wiederholungsablehnung;
- mehrere TOTP-/Passkey-Credentials;
- Lockout-sichere Credential-Entfernung;
- Passkey-Registrierung, Assertion und Signaturzähler;
- Windows-Hello-Registrierung und Login;
- Sessionablauf und Invalidierung;
- Reauthentifizierung;
- Restore-/Merge des IdentityState;
- NOSTR-Mutationen mit frischer MFA.

Diese Tests belegen den Kontrollfluss, nicht automatisch eine vollständige
native Windows-Hardware-Abnahme.

## Nicht implementiert oder ausdrücklich nicht behauptet

- kein externer IdP oder Cloudkonto;
- keine Remote-Session- oder Multi-Device-Accountverwaltung;
- kein SMS-, E-Mail- oder Push-MFA-Kanal;
- keine universellen Einmal-Recovery-Codes;
- kein serverseitiger Passwortreset;
- kein passwortloser Browserlogin;
- kein Schutzanspruch gegen gleichberechtigten Prozess, Administrator, Kernel,
  Memory-Dump oder vollständig kompromittiertes OS.

Passkeys und Windows Hello ersetzen weder Consent noch Capabilities. Nach der
Authentifizierung prüft der Datenzugriff weiterhin Session, Owner, Consent,
Capability und Ressourcengrenze. NOSTR-Gerätefreigabe ist ebenfalls kein Login-
oder MFA-Äquivalent.
