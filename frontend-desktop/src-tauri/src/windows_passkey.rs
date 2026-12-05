use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use serde_json::{json, Value};
use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::HWND;
use windows::Win32::Networking::WindowsWebServices::*;

const RP_ID: PCWSTR = w!("localhost");
const ORIGIN: &str = "https://localhost";

fn client_data(kind: &str, challenge: &str) -> Result<Vec<u8>, String> {
    let bytes = URL_SAFE_NO_PAD
        .decode(challenge)
        .map_err(|_| "passkey_challenge_invalid")?;
    if bytes.len() != 32 {
        return Err("passkey_challenge_invalid".into());
    }
    serde_json::to_vec(&json!({
        "type": kind, "challenge": challenge, "origin": ORIGIN, "crossOrigin": false,
    }))
    .map_err(|_| "passkey_client_data_invalid".into())
}

fn data(json: &mut [u8]) -> WEBAUTHN_CLIENT_DATA {
    WEBAUTHN_CLIENT_DATA {
        dwVersion: 1,
        cbClientDataJSON: json.len() as u32,
        pbClientDataJSON: json.as_mut_ptr(),
        pwszHashAlgId: WEBAUTHN_HASH_ALGORITHM_SHA_256,
    }
}

unsafe fn copy_buffer(pointer: *const u8, size: u32, limit: u32) -> Result<Vec<u8>, String> {
    if pointer.is_null() || size == 0 || size > limit {
        return Err("passkey_response_invalid".into());
    }
    Ok(std::slice::from_raw_parts(pointer, size as usize).to_vec())
}

fn fail(stage: &str, error: windows::core::Error) -> String {
    format!("passkey_{stage}_{:08x}", error.code().0 as u32)
}

pub fn register(hwnd: isize, owner_id: &str, challenge: &str) -> Result<Value, String> {
    if owner_id.len() != 36 || !owner_id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-') {
        return Err("passkey_owner_invalid".into());
    }
    let mut user_id = owner_id.as_bytes().to_vec();
    let rp = WEBAUTHN_RP_ENTITY_INFORMATION {
        dwVersion: 1,
        pwszId: RP_ID,
        pwszName: w!("LifeLedger"),
        ..Default::default()
    };
    let user = WEBAUTHN_USER_ENTITY_INFORMATION {
        dwVersion: 1,
        cbId: user_id.len() as u32,
        pbId: user_id.as_mut_ptr(),
        pwszName: w!("LifeLedger Owner"),
        pwszDisplayName: w!("LifeLedger Owner"),
        ..Default::default()
    };
    let mut parameters = [
        WEBAUTHN_COSE_CREDENTIAL_PARAMETER {
            dwVersion: 1,
            pwszCredentialType: WEBAUTHN_CREDENTIAL_TYPE_PUBLIC_KEY,
            lAlg: WEBAUTHN_COSE_ALGORITHM_ECDSA_P256_WITH_SHA256,
        },
        WEBAUTHN_COSE_CREDENTIAL_PARAMETER {
            dwVersion: 1,
            pwszCredentialType: WEBAUTHN_CREDENTIAL_TYPE_PUBLIC_KEY,
            lAlg: WEBAUTHN_COSE_ALGORITHM_RSASSA_PKCS1_V1_5_WITH_SHA256,
        },
    ];
    let params = WEBAUTHN_COSE_CREDENTIAL_PARAMETERS {
        cCredentialParameters: parameters.len() as u32,
        pCredentialParameters: parameters.as_mut_ptr(),
    };
    let mut json = client_data("webauthn.create", challenge)?;
    let client = data(&mut json);
    let options = WEBAUTHN_AUTHENTICATOR_MAKE_CREDENTIAL_OPTIONS {
        dwVersion: 1,
        dwTimeoutMilliseconds: 120_000,
        dwUserVerificationRequirement: WEBAUTHN_USER_VERIFICATION_REQUIREMENT_REQUIRED,
        dwAttestationConveyancePreference: WEBAUTHN_ATTESTATION_CONVEYANCE_PREFERENCE_NONE,
        ..Default::default()
    };
    unsafe {
        let output = WebAuthNAuthenticatorMakeCredential(
            HWND(hwnd as *mut _),
            &rp,
            &user,
            &params,
            &client,
            Some(&options),
        )
        .map_err(|e| fail("register", e))?;
        if output.is_null() {
            return Err("passkey_response_invalid".into());
        }
        let result = (|| {
            let attestation = &*output;
            let id = copy_buffer(attestation.pbCredentialId, attestation.cbCredentialId, 1024)?;
            let object = copy_buffer(
                attestation.pbAttestationObject,
                attestation.cbAttestationObject,
                16384,
            )?;
            let id = URL_SAFE_NO_PAD.encode(id);
            Ok(json!({
                "id": id, "rawId": id, "type": "public-key",
                "response": {
                    "clientDataJSON": URL_SAFE_NO_PAD.encode(&json),
                    "attestationObject": URL_SAFE_NO_PAD.encode(object),
                }
            }))
        })();
        WebAuthNFreeCredentialAttestation(Some(output));
        result
    }
}

pub fn authenticate(hwnd: isize, credential_id: &str, challenge: &str) -> Result<Value, String> {
    let mut id = URL_SAFE_NO_PAD
        .decode(credential_id)
        .map_err(|_| "passkey_credential_invalid")?;
    if id.is_empty() || id.len() > 1024 {
        return Err("passkey_credential_invalid".into());
    }
    let mut credential = WEBAUTHN_CREDENTIAL {
        dwVersion: 1,
        cbId: id.len() as u32,
        pbId: id.as_mut_ptr(),
        pwszCredentialType: WEBAUTHN_CREDENTIAL_TYPE_PUBLIC_KEY,
    };
    let options = WEBAUTHN_AUTHENTICATOR_GET_ASSERTION_OPTIONS {
        dwVersion: 1,
        dwTimeoutMilliseconds: 120_000,
        CredentialList: WEBAUTHN_CREDENTIALS {
            cCredentials: 1,
            pCredentials: &mut credential,
        },
        dwUserVerificationRequirement: WEBAUTHN_USER_VERIFICATION_REQUIREMENT_REQUIRED,
        ..Default::default()
    };
    let mut json = client_data("webauthn.get", challenge)?;
    let client = data(&mut json);
    unsafe {
        let output =
            WebAuthNAuthenticatorGetAssertion(HWND(hwnd as *mut _), RP_ID, &client, Some(&options))
                .map_err(|e| fail("authenticate", e))?;
        if output.is_null() {
            return Err("passkey_response_invalid".into());
        }
        let result = (|| {
            let assertion = &*output;
            let result_id =
                copy_buffer(assertion.Credential.pbId, assertion.Credential.cbId, 1024)?;
            let authenticator = copy_buffer(
                assertion.pbAuthenticatorData,
                assertion.cbAuthenticatorData,
                16384,
            )?;
            let signature = copy_buffer(assertion.pbSignature, assertion.cbSignature, 4096)?;
            let id = URL_SAFE_NO_PAD.encode(result_id);
            Ok(json!({
                "id": id, "rawId": id, "type": "public-key",
                "response": {
                    "clientDataJSON": URL_SAFE_NO_PAD.encode(&json),
                    "authenticatorData": URL_SAFE_NO_PAD.encode(authenticator),
                    "signature": URL_SAFE_NO_PAD.encode(signature),
                }
            }))
        })();
        WebAuthNFreeAssertion(output);
        result
    }
}
