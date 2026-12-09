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

#[derive(Serialize)]
struct BackupFileCandidate {
    path: String,
}

#[tauri::command]
fn default_backup_directory() -> Result<String, String> {
    let base = std::env::var_os("LOCALAPPDATA")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir());
    let directory = base.join("LifeLedger").join("Backup");
    std::fs::create_dir_all(&directory).map_err(|_| "backup_directory_unavailable")?;
    Ok(directory.to_string_lossy().into_owned())
}

#[tauri::command]
fn list_backup_files(path: String) -> Result<Vec<BackupFileCandidate>, String> {
    let selected = std::path::Path::new(&path);
    let directory = if selected.is_dir() {
        selected
    } else {
        selected.parent().unwrap_or(selected)
    };
    let mut files = Vec::new();
    for entry in std::fs::read_dir(directory).map_err(|_| "backup_directory_unavailable")? {
        let entry = entry.map_err(|_| "backup_directory_unavailable")?;
        let path = entry.path();
        if path.is_file()
            && path
                .extension()
                .and_then(|value| value.to_str())
                .is_some_and(|value| value.eq_ignore_ascii_case("llbackup"))
        {
            files.push(BackupFileCandidate {
                path: path.to_string_lossy().into_owned(),
            });
        }
    }
    files.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(files)
}

mod passkey_encoding;
#[cfg(windows)]
mod windows_hello;
#[cfg(windows)]
mod windows_passkey;

#[tauri::command]
async fn passkey_register(
    window: tauri::WebviewWindow,
    owner_id: String,
    challenge: String,
) -> Result<serde_json::Value, String> {
    #[cfg(windows)]
    {
        let hwnd = window.hwnd().map_err(|_| "passkey_window_unavailable")?.0 as isize;
        return tauri::async_runtime::spawn_blocking(move || {
            logged(
                "passkey_register",
                windows_passkey::register(hwnd, &owner_id, &challenge),
            )
        })
        .await
        .map_err(|_| "passkey_worker_failed".to_string())?;
    }
    #[cfg(not(windows))]
    {
        let _ = (window, owner_id, challenge);
        Err("passkey_unavailable".into())
    }
}

#[tauri::command]
async fn passkey_authenticate(
    window: tauri::WebviewWindow,
    credential_id: String,
    challenge: String,
) -> Result<serde_json::Value, String> {
    #[cfg(windows)]
    {
        let hwnd = window.hwnd().map_err(|_| "passkey_window_unavailable")?.0 as isize;
        return tauri::async_runtime::spawn_blocking(move || {
            logged(
                "passkey_authenticate",
                windows_passkey::authenticate(hwnd, &credential_id, &challenge),
            )
        })
        .await
        .map_err(|_| "passkey_worker_failed".to_string())?;
    }
    #[cfg(not(windows))]
    {
        let _ = (window, credential_id, challenge);
        Err("passkey_unavailable".into())
    }
}

// Schreibt ausschließlich Fehlercodes und Zeitstempel, niemals Schlüssel, Challenges oder TOTP-Codes.
fn log_event(message: &str) {
    use std::io::Write as _;
    let Some(base) = std::env::var_os("LOCALAPPDATA") else {
        return;
    };
    let directory = PathBuf::from(base).join("LifeLedger");
    if std::fs::create_dir_all(&directory).is_err() {
        return;
    }
    let seconds = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|elapsed| elapsed.as_secs())
        .unwrap_or(0);
    if let Ok(mut file) = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(directory.join("client.log"))
    {
        let _ = writeln!(file, "{seconds} {message}");
    }
}

fn logged<T>(operation: &str, result: Result<T, String>) -> Result<T, String> {
    match &result {
        Ok(_) => log_event(&format!("{operation} ok")),
        Err(code) => log_event(&format!("{operation} failed {code}")),
    }
    result
}

#[tauri::command]
async fn windows_hello_register() -> Result<WindowsRegistration, String> {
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
        let public_key = logged("hello_register", windows_hello::register(&credential_id))?;
        return Ok(WindowsRegistration {
            credential_id,
            public_key: base64::engine::general_purpose::STANDARD.encode(public_key),
        });
    }
    #[cfg(not(windows))]
    Err("windows_hello_unavailable".into())
}

#[tauri::command]
async fn windows_hello_sign(
    credential_id: String,
    challenge: String,
) -> Result<WindowsSignature, String> {
    let challenge = base64::engine::general_purpose::STANDARD
        .decode(challenge)
        .map_err(|_| "windows_hello_challenge_invalid")?;
    #[cfg(windows)]
    {
        let signature = logged(
            "hello_sign",
            windows_hello::sign(&credential_id, &challenge),
        )?;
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
            windows_hello_sign,
            passkey_register,
            passkey_authenticate,
            list_backup_files,
            default_backup_directory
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
