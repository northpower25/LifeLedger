use windows::core::HSTRING;
use windows::Security::Credentials::{
    KeyCredentialCreationOption, KeyCredentialManager, KeyCredentialStatus,
};
use windows::Storage::Streams::{DataReader, DataWriter, IBuffer};

fn failure(stage: &str, error: windows::core::Error) -> String {
    format!("windows_hello_{stage}_{:08x}", error.code().0 as u32)
}

fn status_error(stage: &str, status: KeyCredentialStatus) -> String {
    let name = match status {
        KeyCredentialStatus::UserCanceled => "user_canceled",
        KeyCredentialStatus::NotFound => "not_found",
        KeyCredentialStatus::UserPrefersPassword => "user_prefers_password",
        KeyCredentialStatus::CredentialAlreadyExists => "credential_exists",
        KeyCredentialStatus::SecurityDeviceLocked => "security_device_locked",
        _ => "unknown",
    };
    format!("windows_hello_{stage}_{name}_{}", status.0)
}

fn read_buffer(buffer: &IBuffer) -> Result<Vec<u8>, String> {
    let reader = DataReader::FromBuffer(buffer).map_err(|e| failure("buffer", e))?;
    let length = reader
        .UnconsumedBufferLength()
        .map_err(|e| failure("buffer", e))?;
    let mut bytes = vec![0u8; length as usize];
    reader
        .ReadBytes(&mut bytes)
        .map_err(|e| failure("buffer", e))?;
    Ok(bytes)
}

// Der Windows-Hello-Dialog wird vom Betriebssystem beim Anlegen bzw. Signieren angezeigt.
// Die Aufrufe blockieren und müssen daher auf einem Hintergrund-Thread laufen.
pub fn register(credential_id: &str) -> Result<Vec<u8>, String> {
    let supported = KeyCredentialManager::IsSupportedAsync()
        .and_then(|operation| operation.get())
        .map_err(|e| failure("support_check", e))?;
    if !supported {
        return Err("windows_hello_not_configured".into());
    }
    let result = KeyCredentialManager::RequestCreateAsync(
        &HSTRING::from(credential_id),
        KeyCredentialCreationOption::FailIfExists,
    )
    .and_then(|operation| operation.get())
    .map_err(|e| failure("create", e))?;
    let status = result.Status().map_err(|e| failure("create", e))?;
    if status != KeyCredentialStatus::Success {
        return Err(status_error("create", status));
    }
    let credential = result.Credential().map_err(|e| failure("create", e))?;
    let public_key = credential
        .RetrievePublicKeyWithDefaultBlobType()
        .map_err(|e| failure("public_key", e))?;
    let bytes = read_buffer(&public_key)?;
    if !(200..=1024).contains(&bytes.len()) {
        return Err("windows_hello_public_key_invalid".into());
    }
    Ok(bytes)
}

pub fn sign(credential_id: &str, data: &[u8]) -> Result<Vec<u8>, String> {
    let opened = KeyCredentialManager::OpenAsync(&HSTRING::from(credential_id))
        .and_then(|operation| operation.get())
        .map_err(|e| failure("open", e))?;
    let status = opened.Status().map_err(|e| failure("open", e))?;
    if status != KeyCredentialStatus::Success {
        return Err(status_error("open", status));
    }
    let credential = opened.Credential().map_err(|e| failure("open", e))?;
    let writer = DataWriter::new().map_err(|e| failure("sign", e))?;
    writer.WriteBytes(data).map_err(|e| failure("sign", e))?;
    let buffer = writer.DetachBuffer().map_err(|e| failure("sign", e))?;
    let signed = credential
        .RequestSignAsync(&buffer)
        .and_then(|operation| operation.get())
        .map_err(|e| failure("sign", e))?;
    let status = signed.Status().map_err(|e| failure("sign", e))?;
    if status != KeyCredentialStatus::Success {
        return Err(status_error("sign", status));
    }
    let signature = read_buffer(&signed.Result().map_err(|e| failure("sign", e))?)?;
    if signature.len() != 256 {
        return Err("windows_hello_signature_invalid".into());
    }
    Ok(signature)
}
