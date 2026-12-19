//! End-to-end: one identity on two devices through NIP-49, device linking and a
//! message over a local relay.

use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

use lifeledger_marmot_host::Host;
use marmot_account::{
    AccountHome, AccountHomeError, AccountHomeResult, AccountSecretStore, AccountSummary,
};
use nostr::prelude::Keys;
use nostr_relay_builder::LocalRelay;
use nostr_relay_builder::builder::RelayBuilder;
use serde_json::{Value, json};

#[derive(Default)]
struct MemoryStore(Mutex<HashMap<String, Keys>>);

impl AccountSecretStore for MemoryStore {
    fn has_secret_for_label(&self, label: &str) -> AccountHomeResult<bool> {
        Ok(self.0.lock().unwrap().contains_key(label))
    }
    fn write_secret(&self, account: &AccountSummary, keys: &Keys) -> AccountHomeResult<()> {
        self.0
            .lock()
            .unwrap()
            .insert(account.label.clone(), keys.clone());
        Ok(())
    }
    fn load_secret(&self, account: &AccountSummary) -> AccountHomeResult<Keys> {
        self.0
            .lock()
            .unwrap()
            .get(&account.label)
            .cloned()
            .ok_or_else(|| AccountHomeError::SecretNotFound(account.account_id_hex.clone()))
    }
    fn remove_secret(&self, account: &AccountSummary) -> AccountHomeResult<()> {
        self.0.lock().unwrap().remove(&account.label);
        Ok(())
    }
}

fn host(dir: &tempfile::TempDir, relay: &str, store: Arc<MemoryStore>) -> Host {
    let home = dir.path().to_path_buf();
    let account_home =
        AccountHome::open_with_secret_store(&home, store);
    Host::new(account_home, home, vec![relay.to_owned()], true).expect("host")
}

async fn wait_for<F, Fut>(what: &str, mut check: F) -> Value
where
    F: FnMut() -> Fut,
    Fut: std::future::Future<Output = Option<Value>>,
{
    let deadline = Instant::now() + Duration::from_secs(90);
    loop {
        if let Some(value) = check().await {
            return value;
        }
        assert!(Instant::now() < deadline, "timeout waiting for {what}");
        tokio::time::sleep(Duration::from_millis(500)).await;
    }
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn identity_transfer_link_and_sync_message() {
    let relay = LocalRelay::new(RelayBuilder::default().max_filter_limit(5_000));
    relay.run().await.expect("relay");
    let url = relay.url().await.to_string();

    let dir_a = tempfile::TempDir::new().unwrap();
    let dir_b = tempfile::TempDir::new().unwrap();
    let store_a = Arc::new(MemoryStore::default());
    let store_b = Arc::new(MemoryStore::default());
    let a = host(&dir_a, &url, store_a.clone());
    let b = host(&dir_b, &url, store_b.clone());
    a.start().await.unwrap();
    b.start().await.unwrap();

    let created = a
        .handle("identity.create", json!({"relays": [url]}))
        .await
        .map_err(|e| e.message)
        .expect("create");
    let npub = created["npub"].as_str().unwrap().to_owned();
    let exported = a
        .handle("identity.export_nip49", json!({"passphrase": "test-passphrase-1"}))
        .await
        .map_err(|e| e.message)
        .expect("export");
    let wrong = b
        .handle(
            "identity.import_nip49",
            json!({"encrypted": exported["ncryptsec"], "passphrase": "wrong", "relays": [url]}),
        )
        .await;
    assert!(wrong.is_err());
    let imported = b
        .handle(
            "identity.import_nip49",
            json!({"encrypted": exported["ncryptsec"], "passphrase": "test-passphrase-1", "relays": [url]}),
        )
        .await
        .map_err(|e| e.message)
        .expect("import");
    assert_eq!(imported["npub"], json!(npub));

    let group = a
        .handle("sync.ensure_group", json!({}))
        .await
        .map_err(|e| e.message)
        .expect("group");
    let group_id = group["group_id_hex"].as_str().unwrap().to_owned();

    b.handle("device.link.start", json!({}))
        .await
        .map_err(|e| e.message)
        .expect("link start");
    let prompt = wait_for("prompt on A", || async {
        let snapshot = a.handle("device.link.snapshot", json!({})).await.ok()?;
        snapshot["prompts"]
            .as_array()?
            .iter()
            .find(|p| p["state"] == "comparing")
            .cloned()
    })
    .await;
    let b_code = wait_for("code on B", || async {
        let snapshot = b.handle("device.link.snapshot", json!({})).await.ok()?;
        let device = snapshot["new_device"].clone();
        (device["state"] == "comparing").then(|| device["code"].clone())
    })
    .await;
    assert_eq!(prompt["code"], b_code, "emoji codes must match");
    a.handle(
        "device.link.approve",
        json!({"prompt_id": prompt["prompt_id"], "label": "Rechner A"}),
    )
    .await
    .map_err(|e| e.message)
    .expect("approve");
    b.handle("device.link.confirm", json!({}))
        .await
        .map_err(|e| e.message)
        .expect("confirm B");
    let _ = a.handle("device.link.confirm", json!({})).await;

    wait_for("group on B", || async {
        let found = b
            .handle("sync.find_group", json!({"group_id_hex": group_id}))
            .await
            .ok()?;
        found["group_id_hex"].is_string().then_some(found)
    })
    .await;

    a.handle(
        "sync.send",
        json!({"group_id_hex": group_id, "payload": "{\"hello\":\"synthetic\"}"}),
    )
    .await
    .map_err(|e| e.message)
    .expect("send");
    wait_for("message on B", || async {
        let polled = b
            .handle("sync.poll", json!({"group_id_hex": group_id}))
            .await
            .ok()?;
        polled["messages"]
            .as_array()?
            .iter()
            .any(|m| m["plaintext"] == "{\"hello\":\"synthetic\"}")
            .then_some(polled)
    })
    .await;

    a.shutdown().await;
    b.shutdown().await;
    drop(a);
    drop(b);

    let a = host(&dir_a, &url, store_a);
    let b = host(&dir_b, &url, store_b);
    a.start().await.unwrap();
    b.start().await.unwrap();

    for (name, device) in [("A", &a), ("B", &b)] {
        wait_for(&format!("linked devices after restart on {name}"), || async {
            let result = device.handle("device.list", json!({})).await.ok()?;
            (result["devices"].as_array()?.len() == 2).then_some(result)
        }).await;
        let group = device
            .handle("sync.find_group", json!({"group_id_hex": group_id}))
            .await
            .unwrap();
        assert_eq!(group["group_id_hex"], group_id);
    }

    a.handle(
        "sync.send",
        json!({"group_id_hex": group_id, "payload": "{\"hello\":\"after restart\"}"}),
    ).await.map_err(|e| e.message).expect("send after restart");
    wait_for("message after restart", || async {
        let polled = b.handle("sync.poll", json!({"group_id_hex": group_id})).await.ok()?;
        polled["messages"].as_array()?.iter()
            .any(|m| m["plaintext"] == "{\"hello\":\"after restart\"}")
            .then_some(polled)
    }).await;

    let devices = a.handle("device.list", json!({})).await.unwrap();
    let other = devices["devices"].as_array().unwrap().iter()
        .find(|device| device["is_this_device"] == false).unwrap();
    a.handle("device.remove", json!({"slot_id_hex": other["slot_id_hex"]}))
        .await.map_err(|e| e.message).expect("request device removal");
    wait_for("device removal", || async {
        let devices = a.handle("device.list", json!({})).await.ok()?;
        (devices["devices"].as_array()?.len() == 1).then_some(devices)
    }).await;
    a.shutdown().await;
    b.shutdown().await;
}
