//! LifeLedger Marmot host: a small, line-oriented JSON command surface over the
//! MDK `marmot-app` runtime. The host is not an authentication boundary; the
//! LifeLedger backend must complete reauthentication and MFA before it sends
//! any identity, relay or pairing command. Secrets only travel over the
//! private stdin/stdout pipe and are never logged.

use std::{path::PathBuf, time::Duration};

use cgka_traits::{GroupId, TransportEndpoint};
use marmot_account::AccountHome;
use marmot_app::{
    AccountSetupRequest, AppCreateGroupOptions, AppMessageQuery, DeviceLinkChoices,
    DeviceLinkEndReason, DeviceLinkPromptState, DeviceLinkSnapshot, MarmotApp, MarmotAppConfig,
    MarmotAppRuntime, NewDeviceLinkState,
};
use nostr::nips::nip19::{FromBech32, ToBech32};
use nostr::nips::nip49::{EncryptedSecretKey, KeySecurity};
use serde_json::{Value, json};
use zeroize::Zeroizing;

pub const SYNC_GROUP_NAME: &str = "LifeLedger Sync";
const NIP49_LOG_N: u8 = 18;

#[derive(Debug)]
pub struct HostError {
    pub code: &'static str,
    pub message: String,
}

impl HostError {
    fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
}

impl<E: std::fmt::Display> From<E> for HostError {
    fn from(error: E) -> Self {
        // Secret-bearing inputs are never part of SDK error messages.
        Self::new("host_error", error.to_string())
    }
}

type HostResult<T> = Result<T, HostError>;

pub struct Host {
    account_home: AccountHome,
    app: MarmotApp,
    runtime: MarmotAppRuntime,
    allow_loopback: bool,
    relays: Vec<String>,
}

fn arg<'a>(args: &'a Value, key: &str) -> HostResult<&'a str> {
    args.get(key)
        .and_then(Value::as_str)
        .ok_or_else(|| HostError::new("invalid_argument", format!("missing field {key}")))
}

fn arg_relays(args: &Value) -> HostResult<Vec<String>> {
    args.get("relays")
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(|item| item.as_str().map(str::to_owned))
                .collect()
        })
        .ok_or_else(|| HostError::new("invalid_argument", "missing field relays"))
}

fn emoji_json(code: Vec<marmot_app::DeviceLinkEmoji>) -> Value {
    json!(
        code.into_iter()
            .map(|e| json!({"emoji": e.emoji, "description": e.description}))
            .collect::<Vec<_>>()
    )
}

fn reason(reason: DeviceLinkEndReason) -> &'static str {
    match reason {
        DeviceLinkEndReason::Cancelled => "cancelled",
        DeviceLinkEndReason::CancelledElsewhere => "cancelled_elsewhere",
        DeviceLinkEndReason::CodesDiffer => "codes_differ",
        DeviceLinkEndReason::VerificationFailed => "verification_failed",
        DeviceLinkEndReason::TimedOut => "timed_out",
        DeviceLinkEndReason::AnsweredElsewhere => "answered_elsewhere",
        DeviceLinkEndReason::CannotLink => "cannot_link",
        DeviceLinkEndReason::Rejected => "rejected",
        DeviceLinkEndReason::LinkFailed => "link_failed",
    }
}

pub fn snapshot_json(snapshot: DeviceLinkSnapshot) -> Value {
    let new_device = snapshot.new_device.map(|state| match state {
        NewDeviceLinkState::WaitingForAnswer => json!({"state": "waiting_for_answer"}),
        NewDeviceLinkState::Comparing { code } => {
            json!({"state": "comparing", "code": emoji_json(code)})
        }
        NewDeviceLinkState::WaitingForOtherDevice => json!({"state": "waiting_for_other_device"}),
        NewDeviceLinkState::Joining => json!({"state": "joining"}),
        NewDeviceLinkState::Linked => json!({"state": "linked"}),
        NewDeviceLinkState::Ended { reason: why } => {
            json!({"state": "ended", "reason": reason(why)})
        }
    });
    let prompts = snapshot
        .prompts
        .into_iter()
        .map(|prompt| {
            let mut state = match prompt.state {
                DeviceLinkPromptState::Preparing => json!({"state": "preparing"}),
                DeviceLinkPromptState::Comparing { code } => {
                    json!({"state": "comparing", "code": emoji_json(code)})
                }
                DeviceLinkPromptState::CompetingRequests => json!({"state": "competing_requests"}),
                DeviceLinkPromptState::RateLimited { retry_at } => {
                    json!({"state": "rate_limited", "retry_at": retry_at})
                }
                DeviceLinkPromptState::CannotLink { missing } => {
                    json!({"state": "cannot_link", "missing": missing})
                }
                DeviceLinkPromptState::TooManyDevices => json!({"state": "too_many_devices"}),
                DeviceLinkPromptState::Linking => json!({"state": "linking"}),
                DeviceLinkPromptState::Linked => json!({"state": "linked"}),
                DeviceLinkPromptState::AddedElsewhere {
                    device_label,
                    added_by_label,
                } => json!({
                    "state": "added_elsewhere",
                    "device_label": device_label,
                    "added_by_label": added_by_label,
                }),
                DeviceLinkPromptState::Ended { reason: why } => {
                    json!({"state": "ended", "reason": reason(why)})
                }
            };
            let object = state.as_object_mut().expect("prompt state is an object");
            object.insert("prompt_id".into(), json!(prompt.prompt_id));
            object.insert("slot_id_hex".into(), json!(prompt.slot_id_hex));
            object.insert("requested_at".into(), json!(prompt.requested_at));
            state
        })
        .collect::<Vec<_>>();
    json!({
        "new_device": new_device,
        "prompts": prompts,
        "device_group_stalled": snapshot.device_group_stalled,
    })
}

impl Host {
    pub fn new(
        account_home: AccountHome,
        home: PathBuf,
        relays: Vec<String>,
        allow_loopback: bool,
    ) -> HostResult<Self> {
        let relays = validate_relays(relays, allow_loopback)?;
        let config = MarmotAppConfig::white_noise()
            .with_allow_loopback_relay_endpoints(allow_loopback)
            .with_directory_relay_urls(relays.clone())
            .with_device_groups(true);
        let app = MarmotApp::with_relays_and_account_home_and_config(
            home,
            relays.clone(),
            account_home.clone(),
            config,
        );
        let runtime = app.runtime();
        Ok(Self {
            account_home,
            app,
            runtime,
            allow_loopback,
            relays,
        })
    }

    pub async fn start(&self) -> HostResult<()> {
        self.runtime.start().await?;
        Ok(())
    }

    pub async fn shutdown(&self) {
        self.runtime.shutdown().await;
    }

    fn endpoints(&self, relays: &[String]) -> HostResult<Vec<TransportEndpoint>> {
        Ok(validate_relays(relays.to_vec(), self.allow_loopback)?
            .into_iter()
            .map(TransportEndpoint)
            .collect())
    }

    fn account(&self) -> HostResult<marmot_account::AccountSummary> {
        let mut accounts = self.account_home.accounts_strict()?;
        if accounts.len() > 1 {
            return Err(HostError::new(
                "multiple_accounts",
                "Multiple identities require manual recovery",
            ));
        }
        let account = accounts
            .pop()
            .ok_or_else(|| HostError::new("no_identity", "No identity is configured"))?;
        if !account.local_signing || account.signed_out {
            return Err(HostError::new(
                "not_local_signing",
                "The identity cannot sign locally",
            ));
        }
        Ok(account)
    }

    fn npub(account: &marmot_account::AccountSummary) -> HostResult<String> {
        use nostr::nips::nip19::ToBech32;
        Ok(nostr::prelude::PublicKey::from_hex(&account.account_id_hex)?.to_bech32()?)
    }

    fn setup_request(
        &self,
        relays: &[String],
        import: Option<Zeroizing<String>>,
    ) -> HostResult<AccountSetupRequest> {
        let endpoints = self.endpoints(relays)?;
        if endpoints.is_empty() {
            return Err(HostError::new("no_relay", "At least one relay is required"));
        }
        Ok(AccountSetupRequest {
            identity: None,
            import_nsec: import,
            default_relays: endpoints.clone(),
            bootstrap_relays: endpoints.clone(),
            inbox_relays: Vec::new(),
            discovery_relays: endpoints,
            publish_missing_relay_lists: true,
            publish_initial_key_package: true,
        })
    }

    pub async fn handle(&self, command: &str, args: Value) -> HostResult<Value> {
        match command {
            "status" => match self.account() {
                Ok(account) => Ok(json!({
                    "identity": true,
                    "npub": Self::npub(&account)?,
                    "relays": self.relays,
                })),
                Err(error) if error.code == "no_identity" => {
                    Ok(json!({"identity": false, "relays": self.relays}))
                }
                Err(error) => Err(error),
            },
            "identity.create" => {
                if !self.account_home.accounts_strict()?.is_empty() {
                    return Err(HostError::new("identity_exists", "An identity already exists"));
                }
                let request = self.setup_request(&arg_relays(&args)?, None)?;
                let result = self.runtime.create_or_import_account(request).await?;
                Ok(json!({"npub": Self::npub(&result.account)?}))
            }
            "identity.import_nip49" => {
                if !self.account_home.accounts_strict()?.is_empty() {
                    return Err(HostError::new("identity_exists", "An identity already exists"));
                }
                let passphrase = Zeroizing::new(arg(&args, "passphrase")?.to_owned());
                let encrypted = Zeroizing::new(arg(&args, "encrypted")?.to_owned());
                if passphrase.is_empty() {
                    return Err(HostError::new("empty_passphrase", "A password is required"));
                }
                if encrypted.len() > 256 {
                    return Err(HostError::new("invalid_encrypted_identity", "Invalid export"));
                }
                let encrypted_key = EncryptedSecretKey::from_bech32(&encrypted).map_err(|_| {
                    HostError::new("invalid_encrypted_identity", "Invalid export or password")
                })?;
                if encrypted_key.log_n() != NIP49_LOG_N {
                    return Err(HostError::new(
                        "unsupported_work_factor",
                        "Unsupported NIP-49 work factor",
                    ));
                }
                let weak = encrypted_key.key_security() == KeySecurity::Weak;
                let secret = encrypted_key.decrypt(&passphrase).map_err(|_| {
                    HostError::new("invalid_encrypted_identity", "Invalid export or password")
                })?;
                let secret_hex = Zeroizing::new(secret.to_secret_hex());
                let request = self.setup_request(&arg_relays(&args)?, Some(secret_hex))?;
                let result = self.runtime.create_or_import_account(request).await?;
                if weak {
                    self.account_home
                        .mark_key_handled_insecurely(&result.account.account_id_hex)?;
                }
                Ok(json!({"npub": Self::npub(&result.account)?}))
            }
            "identity.export_nip49" => {
                let passphrase = Zeroizing::new(arg(&args, "passphrase")?.to_owned());
                if passphrase.is_empty() {
                    return Err(HostError::new("empty_passphrase", "A password is required"));
                }
                let account = self.account()?;
                let encrypted = Zeroizing::new(
                    self.account_home
                        .export_encrypted_secret_key(&account.account_id_hex, &passphrase)?,
                );
                Ok(json!({"ncryptsec": encrypted.as_str()}))
            }
            "identity.reveal_nsec" => {
                let account = self.account()?;
                let nsec = self.account_home.reveal_nsec(&account.account_id_hex)?;
                Ok(json!({"nsec": nsec.as_str()}))
            }
            "relay.probe" => Ok(json!({"results": probe_relays(arg_relays(&args)?).await})),
            "device.link.start" => {
                let account = self.account()?;
                let snapshot = self.runtime.start_device_link(&account.label).await?;
                Ok(snapshot_json(snapshot))
            }
            "device.link.snapshot" => {
                let account = self.account()?;
                let snapshot = self.runtime.device_link_snapshot(&account.label).await?;
                Ok(snapshot_json(snapshot))
            }
            "device.link.approve" => {
                let account = self.account()?;
                let label = args
                    .get("label")
                    .and_then(Value::as_str)
                    .unwrap_or("LifeLedger Windows")
                    .to_owned();
                let snapshot = self
                    .runtime
                    .link_device(
                        &account.label,
                        arg(&args, "prompt_id")?,
                        DeviceLinkChoices {
                            label,
                            add_to_all_chats: true,
                            bring_history: false,
                        },
                    )
                    .await?;
                Ok(snapshot_json(snapshot))
            }
            "device.link.confirm" => {
                let account = self.account()?;
                let snapshot = self
                    .runtime
                    .confirm_device_link_match(&account.label)
                    .await?;
                Ok(snapshot_json(snapshot))
            }
            "device.link.cancel" => {
                let account = self.account()?;
                let snapshot = self.runtime.cancel_device_link(&account.label).await?;
                Ok(snapshot_json(snapshot))
            }
            "device.list" => {
                let account = self.account()?;
                let devices = self.runtime.linked_devices(&account.label).await?;
                let leftover_chats = self.runtime.removed_device_leftover_chats(&account.label).await?;
                Ok(json!({"devices": devices.into_iter().map(|device| json!({
                    "slot_id_hex": device.slot_id_hex,
                    "is_this_device": device.is_this_device,
                    "label": device.label,
                    "platform": device.platform,
                    "removal_pending": device.removal_pending,
                })).collect::<Vec<_>>(), "leftover_chats": leftover_chats}))
            }
            "device.remove" => {
                let account = self.account()?;
                self.runtime.remove_linked_device(
                    &account.label, arg(&args, "slot_id_hex")?.to_owned(),
                ).await?;
                Ok(json!({}))
            }
            "sync.find_group" => {
                let account = self.account()?;
                let requested = arg(&args, "group_id_hex")?;
                let group = self
                    .app
                    .groups(&account.label)?
                    .into_iter()
                    .find(|group| group.group_id_hex == requested);
                Ok(json!({"group_id_hex": group.map(|group| group.group_id_hex)}))
            }
            "sync.invite_member" => {
                let account = self.account()?;
                let group_id = GroupId::new(hex::decode(arg(&args, "group_id_hex")?)?);
                let member = arg(&args, "member_npub")?.to_owned();
                let member_id_hex = nostr::prelude::PublicKey::parse(&member)
                    .map_err(|error| HostError::new(
                        "pairing_member_invalid",
                        format!("Invalid pairing member: {error}"),
                    ))?
                    .to_hex();
                let already_member = self
                    .runtime
                    .group_members(&account.label, &group_id)
                    .await?
                    .into_iter()
                    .any(|entry| entry.member_id_hex == member_id_hex);
                if already_member {
                    return Ok(json!({
                        "operation": {"published": false, "already_member": true},
                        "member_outcomes": [{
                            "account_id_hex": member_id_hex,
                            "status": "already_member",
                            "selected_device_count": 0,
                        }],
                        "resumed": true,
                    }));
                }
                self.runtime.publish_key_package(&account.label).await?;
                let mut last_error = None;
                for attempt in 1..=5 {
                    match self
                        .runtime
                        .invite_members(
                            &account.label, &group_id, &[member.clone()]
                        )
                        .await
                    {
                        Ok(result) => return Ok(json!(result)),
                        Err(error) => {
                            if error.to_string().contains(
                                "the group's last change has not reached every relay yet"
                            ) {
                                if args
                                    .get("accept_undelivered")
                                    .and_then(Value::as_bool)
                                    .unwrap_or(false)
                                {
                                    self.runtime
                                        .acknowledge_group_commit_undelivered(
                                            &account.label, &group_id,
                                        )
                                        .await?;
                                    last_error = Some(error);
                                    continue;
                                }
                                return Err(HostError::new(
                                    "pairing_invite_relay_undelivered",
                                    error.to_string(),
                                ));
                            }
                            last_error = Some(error);
                            if attempt < 5 {
                                tokio::time::sleep(Duration::from_secs(2)).await;
                            }
                        }
                    }
                }
                Err(HostError::new(
                    "pairing_invite_failed",
                    last_error
                        .map(|error| error.to_string())
                        .unwrap_or_else(|| "invite failed without detail".to_owned()),
                ))
            }
            "sync.publish_key_package" => {
                let account = self.account()?;
                self.runtime.publish_key_package(&account.label).await?;
                Ok(json!({"published": true}))
            }
            "sync.pending_invites" => {
                let account = self.account()?;
                let invites = self
                    .app
                    .pending_group_invites(&account.label)?
                    .into_iter()
                    .map(|invite| {
                        let welcomer_hex =
                            invite.welcomer.as_ref().map(|id| hex::encode(id.as_slice()));
                        let welcomer_npub = invite.welcomer.and_then(|id| {
                            nostr::prelude::PublicKey::from_slice(id.as_slice())
                                .ok()
                                .and_then(|key| key.to_bech32().ok())
                        });
                        json!({
                            "group_id_hex": hex::encode(invite.group_id.as_slice()),
                            "welcomer_account_id_hex": welcomer_hex,
                            "welcomer_npub": welcomer_npub,
                        })
                    })
                    .collect::<Vec<_>>();
                Ok(json!({"invites": invites}))
            }
            "sync.accept_invite" => {
                let account = self.account()?;
                let group_id = GroupId::new(hex::decode(arg(&args, "group_id_hex")?)?);
                let expected = arg(&args, "expected_welcomer")?;
                let invite = self
                    .app
                    .pending_group_invites(&account.label)?
                    .into_iter()
                    .find(|invite| invite.group_id == group_id)
                    .ok_or_else(|| HostError::new("group_invite_not_found", "Invite not found"))?;
                let welcomer_hex = invite
                    .welcomer
                    .as_ref()
                    .map(|id| hex::encode(id.as_slice()))
                    .ok_or_else(|| {
                        HostError::new("group_invite_without_welcomer", "Invite has no welcomer")
                    })?;
                let welcomer_npub = invite
                    .welcomer
                    .and_then(|id| {
                        nostr::prelude::PublicKey::from_slice(id.as_slice())
                            .ok()
                            .and_then(|key| key.to_bech32().ok())
                    })
                    .ok_or_else(|| {
                        HostError::new("group_invite_welcomer_invalid", "Invalid welcomer")
                    })?;
                if expected != welcomer_hex && expected != welcomer_npub {
                    return Err(HostError::new(
                        "group_invite_welcomer_mismatch",
                        "Unexpected welcomer",
                    ));
                }
                self.runtime
                    .accept_group_invite(&account.label, &group_id)
                    .await?;
                Ok(json!({
                    "group_id_hex": hex::encode(group_id.as_slice()),
                    "welcomer_account_id_hex": welcomer_hex,
                    "welcomer_npub": welcomer_npub,
                }))
            }
            "sync.decline_invite" => {
                let account = self.account()?;
                let group_id = GroupId::new(hex::decode(arg(&args, "group_id_hex")?)?);
                self.runtime
                    .decline_group_invite(&account.label, &group_id)
                    .await?;
                Ok(json!({"declined": true, "group_id_hex": hex::encode(group_id.as_slice())}))
            }
            "sync.ensure_group" => {
                let account = self.account()?;
                let requested = args.get("group_id_hex").and_then(Value::as_str);
                let existing = self
                    .app
                    .groups(&account.label)?
                    .into_iter()
                    .find(|group| match requested {
                        Some(group_id) => group.group_id_hex == group_id,
                        None => false,
                    });
                if let Some(group) = existing {
                    return Ok(json!({"group_id_hex": group.group_id_hex, "created": false}));
                }
                if requested.is_some() {
                    return Err(HostError::new(
                        "group_not_found",
                        "The persisted group is not available",
                    ));
                }
                let created = self
                    .runtime
                    .create_group_with_options(
                        &account.label,
                        SYNC_GROUP_NAME,
                        &[],
                        AppCreateGroupOptions::default(),
                    )
                    .await?;
                let group_id = created
                    .operation
                    .ok_or_else(|| HostError::new("group_create_failed", "Group was not created"))?;
                Ok(json!({"group_id_hex": hex::encode(group_id.as_slice()), "created": true}))
            }
            "sync.send" => {
                let account = self.account()?;
                let group_id = GroupId::new(hex::decode(arg(&args, "group_id_hex")?)?);
                let summary = self
                    .runtime
                    .send_message(&account.label, &group_id, arg(&args, "payload")?.as_bytes().to_vec())
                    .await?;
                Ok(json!({
                    "published": summary.published,
                    "message_ids": summary.message_ids,
                }))
            }
            "sync.poll" => {
                let account = self.account()?;
                let after = args.get("after").and_then(Value::as_i64).unwrap_or(0);
                let query = AppMessageQuery {
                    group_id_hex: args
                        .get("group_id_hex")
                        .and_then(Value::as_str)
                        .map(str::to_owned),
                    kinds: None,
                    limit: Some(200),
                };
                let messages = self
                    .app
                    .messages_after_insert_order(&account.label, query, after)?;
                Ok(json!({"messages": messages}))
            }
            _ => Err(HostError::new("unknown_command", "Unknown command")),
        }
    }
}

pub fn validate_relays(relays: Vec<String>, allow_loopback: bool) -> HostResult<Vec<String>> {
    let mut out: Vec<String> = Vec::new();
    for relay in relays {
        let relay = relay.trim().to_owned();
        let loopback = relay.starts_with("ws://127.0.0.1")
            || relay.starts_with("ws://localhost")
            || relay.starts_with("ws://[::1]");
        if !(relay.starts_with("wss://") || (allow_loopback && loopback)) || relay.len() > 512 {
            return Err(HostError::new("invalid_relay", "Relay URL must use wss://"));
        }
        if !out.contains(&relay) {
            out.push(relay);
        }
    }
    Ok(out)
}

/// Connects to every relay and reports whether a WebSocket session opened.
/// A connection says nothing about event delivery.
pub async fn probe_relays(relays: Vec<String>) -> Vec<Value> {
    let mut tasks = tokio::task::JoinSet::new();
    for (index, url) in relays.into_iter().enumerate() {
        tasks.spawn(async move {
            let started = std::time::Instant::now();
            let client = nostr_sdk::prelude::Client::default();
            let outcome = match client.add_relay(&url).await {
                Ok(_) => client
                    .try_connect_relay(&url)
                    .timeout(Duration::from_secs(8))
                    .await
                    .map_err(|error| error.to_string()),
                Err(error) => Err(error.to_string()),
            };
            client.shutdown().await;
            let value = match outcome {
                Ok(()) => json!({
                    "url": url, "status": "connected",
                    "latency_ms": started.elapsed().as_millis() as u64,
                }),
                Err(error) => json!({"url": url, "status": "offline", "error": error}),
            };
            (index, value)
        });
    }
    let mut results = Vec::new();
    while let Some(joined) = tasks.join_next().await {
        if let Ok(item) = joined {
            results.push(item);
        }
    }
    results.sort_by_key(|(index, _)| *index);
    results.into_iter().map(|(_, value)| value).collect()
}
