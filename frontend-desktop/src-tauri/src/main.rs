#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use base64::Engine;
use rcgen::generate_simple_self_signed;
use reqwest::blocking::Client;
use reqwest::Certificate;
use serde::{Deserialize, Serialize};
use std::io::{Error, ErrorKind, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};
use tauri::{Manager, RunEvent, State};

mod api_request_validation;
use api_request_validation::validate_api_request;

struct ApiState {
    base_url: String,
    ipc_secret: String,
    client: Client,
    child: Mutex<Sidecar>,
}

struct Sidecar(Child);

impl Sidecar {
    fn stop(&mut self) -> std::io::Result<()> {
        if self.0.try_wait()?.is_none() {
            self.0.kill()?;
            self.0.wait()?;
        }
        Ok(())
    }
}

impl Drop for Sidecar {
    fn drop(&mut self) {
        if let Err(error) = self.stop() {
            eprintln!("Failed to stop local API: {error}");
        }
    }
}

#[derive(Serialize)]
struct SidecarBootstrap {
    ipc_secret: String,
    certificate_pem: String,
    private_key_pem: String,
}

#[derive(Deserialize)]
struct ApiRequest {
    method: String,
    path: String,
    body: Option<String>,
    authorization: Option<String>,
}

#[derive(Serialize)]
struct ApiReply {
    status: u16,
    body: String,
}

#[derive(Serialize)]
struct WindowsRegistration {
    credential_id: String,
    public_key: String,
}

#[derive(Serialize)]
struct WindowsSignature {
    signature: String,
}

#[cfg(windows)]
mod windows_hello {
    use std::ffi::c_void;
    use std::ptr;

    type Handle = usize;
    type Status = i32;

    const NCRYPT_PAD_PKCS1_FLAG: u32 = 0x2;
    const NCRYPT_UI_FORCE_HIGH_PROTECTION_FLAG: u32 = 0x2;

    #[repr(C)]
    struct Pkcs1PaddingInfo {
        hash_algorithm: *const u16,
    }

    #[repr(C)]
    struct UiPolicy {
        version: u32,
        flags: u32,
        creation_title: *const u16,
        friendly_name: *const u16,
        description: *const u16,
    }

    #[link(name = "ncrypt")]
    unsafe extern "system" {
        fn NCryptOpenStorageProvider(provider: *mut Handle, name: *const u16, flags: u32)
            -> Status;
        fn NCryptCreatePersistedKey(
            provider: Handle,
            key: *mut Handle,
            algorithm: *const u16,
            name: *const u16,
            legacy_spec: u32,
            flags: u32,
        ) -> Status;
        fn NCryptOpenKey(
            provider: Handle,
            key: *mut Handle,
            name: *const u16,
            legacy_spec: u32,
            flags: u32,
        ) -> Status;
        fn NCryptSetProperty(
            object: Handle,
            property: *const u16,
            input: *const u8,
            input_len: u32,
            flags: u32,
        ) -> Status;
        fn NCryptFinalizeKey(key: Handle, flags: u32) -> Status;
        fn NCryptExportKey(
            key: Handle,
            export_key: Handle,
            blob_type: *const u16,
            parameters: *const c_void,
            output: *mut u8,
            output_len: u32,
            result_len: *mut u32,
            flags: u32,
        ) -> Status;
        fn NCryptSignHash(
            key: Handle,
            padding_info: *const c_void,
            hash: *const u8,
            hash_len: u32,
            signature: *mut u8,
            signature_len: u32,
            result_len: *mut u32,
            flags: u32,
        ) -> Status;
        fn NCryptFreeObject(object: Handle) -> Status;
    }

    struct Key(Handle);

    impl Drop for Key {
        fn drop(&mut self) {
            unsafe {
                NCryptFreeObject(self.0);
            }
        }
    }

    struct Provider(Handle);

    impl Drop for Provider {
        fn drop(&mut self) {
            unsafe {
                NCryptFreeObject(self.0);
            }
        }
    }

    fn wide(value: &str) -> Vec<u16> {
        value.encode_utf16().chain(Some(0)).collect()
    }

    fn check(status: Status) -> Result<(), String> {
        if status >= 0 {
            Ok(())
        } else {
            Err(format!("windows_hello_error_{status:08x}"))
        }
    }

    fn provider() -> Result<Provider, String> {
        let mut handle = 0;
        let name = wide("Microsoft Passport Key Storage Provider");
        check(unsafe { NCryptOpenStorageProvider(&mut handle, name.as_ptr(), 0) })?;
        Ok(Provider(handle))
    }

    fn open_key(provider: &Provider, credential_id: &str) -> Result<Key, String> {
        let mut handle = 0;
        let name = wide(credential_id);
        check(unsafe { NCryptOpenKey(provider.0, &mut handle, name.as_ptr(), 0, 0) })?;
        Ok(Key(handle))
    }

    pub fn register(credential_id: &str) -> Result<Vec<u8>, String> {
        let provider = provider()?;
        let algorithm = wide("RSA");
        let name = wide(credential_id);
        let mut handle = 0;
        check(unsafe {
            NCryptCreatePersistedKey(
                provider.0,
                &mut handle,
                algorithm.as_ptr(),
                name.as_ptr(),
                0,
                0,
            )
        })?;
        let key = Key(handle);
        let length_property = wide("Length");
        let length = 2048u32;
        check(unsafe {
            NCryptSetProperty(
                key.0,
                length_property.as_ptr(),
                &length as *const u32 as *const u8,
                std::mem::size_of_val(&length) as u32,
                0,
            )
        })?;
        let title = wide("LifeLedger Windows Hello");
        let friendly = wide("LifeLedger health record");
        let description = wide("Confirm your Windows Hello gesture to unlock LifeLedger.");
        let policy = UiPolicy {
            version: 1,
            flags: NCRYPT_UI_FORCE_HIGH_PROTECTION_FLAG,
            creation_title: title.as_ptr(),
            friendly_name: friendly.as_ptr(),
            description: description.as_ptr(),
        };
        let ui_property = wide("UI Policy");
        check(unsafe {
            NCryptSetProperty(
                key.0,
                ui_property.as_ptr(),
                &policy as *const UiPolicy as *const u8,
                std::mem::size_of::<UiPolicy>() as u32,
                0,
            )
        })?;
        check(unsafe { NCryptFinalizeKey(key.0, 0) })?;
        export_public(&key)
    }

    fn export_public(key: &Key) -> Result<Vec<u8>, String> {
        let blob_type = wide("RSAPUBLICBLOB");
        let mut size = 0;
        check(unsafe {
            NCryptExportKey(
                key.0,
                0,
                blob_type.as_ptr(),
                ptr::null(),
                ptr::null_mut(),
                0,
                &mut size,
                0,
            )
        })?;
        if !(280..=1024).contains(&size) {
            return Err("windows_hello_public_key_invalid".into());
        }
        let mut output = vec![0u8; size as usize];
        check(unsafe {
            NCryptExportKey(
                key.0,
                0,
                blob_type.as_ptr(),
                ptr::null(),
                output.as_mut_ptr(),
                size,
                &mut size,
                0,
            )
        })?;
        output.truncate(size as usize);
        Ok(output)
    }

    pub fn sign(credential_id: &str, data: &[u8]) -> Result<Vec<u8>, String> {
        let provider = provider()?;
        let key = open_key(&provider, credential_id)?;
        let digest = {
            use sha2::{Digest, Sha256};
            Sha256::digest(data).to_vec()
        };
        let hash_algorithm = wide("SHA256");
        let padding_info = Pkcs1PaddingInfo {
            hash_algorithm: hash_algorithm.as_ptr(),
        };
        let mut signature = vec![0u8; 256];
        let mut written = 0;
        check(unsafe {
            NCryptSignHash(
                key.0,
                &padding_info as *const Pkcs1PaddingInfo as *const c_void,
                digest.as_ptr(),
                digest.len() as u32,
                signature.as_mut_ptr(),
                signature.len() as u32,
                &mut written,
                NCRYPT_PAD_PKCS1_FLAG,
            )
        })?;
        if written != 256 {
            return Err("windows_hello_signature_invalid".into());
        }
        signature.truncate(written as usize);
        Ok(signature)
    }
}

#[tauri::command]
fn windows_hello_register() -> Result<WindowsRegistration, String> {
    #[cfg(windows)]
    {
        let mut random = [0u8; 16];
        getrandom::getrandom(&mut random).map_err(|_| "windows_hello_random_failed")?;
        random[6] = (random[6] & 0x0f) | 0x40;
        random[8] = (random[8] & 0x3f) | 0x80;
        let hex = random.map(|byte| format!("{byte:02x}")).join("");
        let credential_id = format!(
            "{}-{}-{}-{}-{}",
            &hex[0..8],
            &hex[8..12],
            &hex[12..16],
            &hex[16..20],
            &hex[20..32]
        );
        let public_key = windows_hello::register(&credential_id)?;
        return Ok(WindowsRegistration {
            credential_id,
            public_key: base64::engine::general_purpose::STANDARD.encode(public_key),
        });
    }
    #[cfg(not(windows))]
    Err("windows_hello_unavailable".into())
}

#[tauri::command]
fn windows_hello_sign(
    credential_id: String,
    challenge: String,
) -> Result<WindowsSignature, String> {
    let challenge = base64::engine::general_purpose::STANDARD
        .decode(challenge)
        .map_err(|_| "windows_hello_challenge_invalid")?;
    #[cfg(windows)]
    {
        let signature = windows_hello::sign(&credential_id, &challenge)?;
        return Ok(WindowsSignature {
            signature: base64::engine::general_purpose::STANDARD.encode(signature),
        });
    }
    #[cfg(not(windows))]
    {
        let _ = credential_id;
        Err("windows_hello_unavailable".into())
    }
}

fn start_api(app: &tauri::App) -> Result<ApiState, Box<dyn std::error::Error>> {
    let port_listener = TcpListener::bind(("127.0.0.1", 0))?;
    let port = port_listener.local_addr()?.port();
    drop(port_listener);

    let resource_dir = app.path().resource_dir()?;
    let sidecar_name = if cfg!(windows) {
        "lifeledger-api.exe"
    } else {
        "lifeledger-api"
    };
    let candidates = [
        std::env::var_os("LIFELEDGER_API_BIN").map(PathBuf::from),
        Some(resource_dir.join("lifeledger-api").join(sidecar_name)),
    ];
    let sidecar = candidates
        .into_iter()
        .flatten()
        .find(|path| path.is_file())
        .ok_or_else(|| {
            Error::new(
                ErrorKind::NotFound,
                format!("local_api_binary_missing: {sidecar_name}"),
            )
        })?;

    let mut random = [0u8; 32];
    getrandom::getrandom(&mut random)
        .map_err(|error| Error::new(ErrorKind::Other, error.to_string()))?;
    let ipc_secret = random
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect::<String>();
    let tls = generate_simple_self_signed(vec!["127.0.0.1".to_string()])?;
    let certificate_pem = tls.cert.pem();
    let private_key_pem = tls.key_pair.serialize_pem();
    let bootstrap = serde_json::to_vec(&SidecarBootstrap {
        ipc_secret: ipc_secret.clone(),
        certificate_pem: certificate_pem.clone(),
        private_key_pem,
    })?;
    let mut command = Command::new(sidecar);
    command
        .args(["--port", &port.to_string(), "--ipc-stdin"])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::inherit());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let mut child = Sidecar(command.spawn()?);
    let mut child_stdin = child
        .0
        .stdin
        .take()
        .ok_or_else(|| Error::new(ErrorKind::BrokenPipe, "local_api_stdin_unavailable"))?;
    child_stdin.write_all(&bootstrap)?;
    child_stdin.write_all(b"\n")?;
    drop(child_stdin);

    let base_url = format!("https://127.0.0.1:{port}");
    let pinned_certificate = Certificate::from_pem(certificate_pem.as_bytes())?;
    let client = Client::builder()
        .no_proxy()
        .add_root_certificate(pinned_certificate)
        .connect_timeout(Duration::from_secs(2))
        .timeout(Duration::from_secs(120))
        .build()?;
    let deadline = Instant::now() + Duration::from_secs(15);
    loop {
        let ready = client
            .get(format!("{base_url}/api/v1/health"))
            .header("X-LifeLedger-IPC", &ipc_secret)
            .timeout(Duration::from_millis(500))
            .send()
            .and_then(|response| response.json::<serde_json::Value>())
            .is_ok_and(|body| {
                body["status"] == "ok" && body["pid"].as_u64() == Some(u64::from(child.0.id()))
            });
        if ready && child.0.try_wait()?.is_none() {
            break;
        }
        if Instant::now() >= deadline {
            return Err("local_api_start_timeout".into());
        }
        if child.0.try_wait()?.is_some() {
            return Err("local_api_process_exited".into());
        }
        thread::sleep(Duration::from_millis(100));
    }
    Ok(ApiState {
        base_url,
        ipc_secret,
        client,
        child: Mutex::new(child),
    })
}

#[tauri::command]
fn api_request(request: ApiRequest, state: State<'_, ApiState>) -> Result<ApiReply, String> {
    validate_api_request(&request.method, &request.path)?;
    let method = reqwest::Method::from_bytes(request.method.as_bytes())
        .map_err(|_| "api_method_not_allowed")?;
    let mut call = state
        .client
        .request(method, format!("{}{}", state.base_url, request.path))
        .header("X-LifeLedger-IPC", &state.ipc_secret);
    if request.path.starts_with("/api/v1/backup/file") {
        call = call.timeout(Duration::from_secs(3600));
    }
    if let Some(authorization) = request.authorization {
        if !authorization.starts_with("Bearer ")
            || authorization.bytes().any(|byte| byte.is_ascii_control())
        {
            return Err("authorization_header_invalid".into());
        }
        call = call.header("Authorization", authorization);
    }
    if let Some(body) = request.body {
        call = call.header("Content-Type", "application/json").body(body);
    }
    let response = call.send().map_err(|error| {
        if error.is_timeout() {
            "local_api_timeout"
        } else {
            "local_api_unavailable"
        }
    })?;
    let status = response.status().as_u16();
    let body = response.text().map_err(|error| {
        if error.is_timeout() {
            "local_api_timeout"
        } else {
            "local_api_response_invalid"
        }
    })?;
    Ok(ApiReply { status, body })
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let state = start_api(app)?;
            app.manage(state);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            api_request,
            windows_hello_register,
            windows_hello_sign
        ])
        .build(tauri::generate_context!())
        .expect("LifeLedger desktop host failed to start");
    app.run(|handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(state) = handle.try_state::<ApiState>() {
                if let Ok(mut child) = state.child.lock() {
                    if let Err(error) = child.stop() {
                        eprintln!("Failed to stop local API: {error}");
                    }
                } else {
                    eprintln!("Failed to lock local API process state");
                }
            }
        }
    });
}
