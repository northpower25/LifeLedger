use std::{io::BufRead, path::PathBuf};

use lifeledger_marmot_host::{Host, HostError};
use marmot_account::AccountHome;
use serde_json::{Value, json};

const KEYCHAIN_SERVICE: &str = "org.lifeledger.marmot";

fn reply(id: &Value, result: Result<Value, HostError>) {
    let body = match result {
        Ok(value) => json!({"id": id, "ok": true, "result": value}),
        Err(error) => json!({"id": id, "ok": false, "error": error.code, "message": error.message}),
    };
    println!("{body}");
}

fn main() {
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()
        .expect("tokio runtime");
    let (tx, mut rx) = tokio::sync::mpsc::unbounded_channel::<String>();
    std::thread::spawn(move || {
        for line in std::io::stdin().lock().lines().map_while(Result::ok) {
            if tx.send(line).is_err() {
                break;
            }
        }
    });
    runtime.block_on(async move {
        // The first line must be {"cmd":"init","args":{"home":..,"relays":[..]}}.
        let mut host: Option<Host> = None;
        while let Some(line) = rx.recv().await {
            let Ok(request) = serde_json::from_str::<Value>(&line) else {
                reply(&Value::Null, Err(HostError::from("invalid request")));
                continue;
            };
            let id = request.get("id").cloned().unwrap_or(Value::Null);
            let command = request.get("cmd").and_then(Value::as_str).unwrap_or("");
            let args = request.get("args").cloned().unwrap_or(Value::Null);
            if command == "shutdown" {
                if let Some(host) = host.take() {
                    host.shutdown().await;
                }
                reply(&id, Ok(json!({})));
                break;
            }
            if command == "init" {
                let result = async {
                    let home = args
                        .get("home")
                        .and_then(Value::as_str)
                        .map(PathBuf::from)
                        .ok_or_else(|| HostError::from("missing home"))?;
                    let relays = args
                        .get("relays")
                        .and_then(Value::as_array)
                        .map(|items| {
                            items
                                .iter()
                                .filter_map(|v| v.as_str().map(str::to_owned))
                                .collect()
                        })
                        .unwrap_or_default();
                    let loopback = std::env::var("LIFELEDGER_ALLOW_LOOPBACK_RELAYS")
                        .is_ok_and(|v| v == "1");
                    std::fs::create_dir_all(&home).map_err(HostError::from)?;
                    let account_home = AccountHome::open_with_keychain(&home, KEYCHAIN_SERVICE)
                        .map_err(HostError::from)?;
                    let new_host = Host::new(account_home, home, relays, loopback)?;
                    new_host.start().await?;
                    host = Some(new_host);
                    Ok(json!({"started": true}))
                }
                .await;
                reply(&id, result);
                continue;
            }
            match &host {
                Some(host) => reply(&id, host.handle(command, args).await),
                None if command == "relay.probe" => {
                    let relays = args
                        .get("relays")
                        .and_then(Value::as_array)
                        .map(|items| {
                            items
                                .iter()
                                .filter_map(|v| v.as_str().map(str::to_owned))
                                .collect()
                        })
                        .unwrap_or_default();
                    reply(
                        &id,
                        Ok(json!({"results": lifeledger_marmot_host::probe_relays(relays).await})),
                    );
                }
                None => reply(&id, Err(HostError::from("host not initialised"))),
            }
        }
        if let Some(host) = host {
            host.shutdown().await;
        }
    });
}
