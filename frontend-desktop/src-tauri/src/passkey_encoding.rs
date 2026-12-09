use base64::{
    engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD},
    Engine,
};
use serde_json::json;

const ORIGIN: &str = "https://localhost";

pub fn decode_backend(value: &str, error: &str) -> Result<Vec<u8>, String> {
    STANDARD.decode(value).map_err(|_| error.to_string())
}

pub fn client_data(kind: &str, challenge: &str) -> Result<Vec<u8>, String> {
    let bytes = decode_backend(challenge, "passkey_challenge_invalid")?;
    if bytes.len() != 32 {
        return Err("passkey_challenge_invalid".into());
    }
    let webauthn_challenge = URL_SAFE_NO_PAD.encode(bytes);
    serde_json::to_vec(&json!({
        "type": kind, "challenge": webauthn_challenge, "origin": ORIGIN, "crossOrigin": false,
    }))
    .map_err(|_| "passkey_client_data_invalid".into())
}

#[cfg(test)]
mod tests {
    use super::{client_data, decode_backend};
    use base64::{engine::general_purpose::STANDARD, Engine};

    #[test]
    fn converts_backend_base64_to_webauthn_base64url() {
        let challenge = [0xfb; 32];
        let encoded = STANDARD.encode(challenge);
        let json: serde_json::Value =
            serde_json::from_slice(&client_data("webauthn.create", &encoded).unwrap()).unwrap();
        assert_eq!(
            json["challenge"],
            "-_v7-_v7-_v7-_v7-_v7-_v7-_v7-_v7-_v7-_v7-_s"
        );
        assert_eq!(json["origin"], "https://localhost");
    }

    #[test]
    fn decodes_backend_credential_id_with_padding() {
        let credential = b"credential";
        let encoded = STANDARD.encode(credential);
        assert_eq!(decode_backend(&encoded, "invalid").unwrap(), credential);
    }
}
