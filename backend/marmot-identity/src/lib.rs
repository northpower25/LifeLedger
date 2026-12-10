//! Internal Marmot identity integration. This library is not an authentication
//! boundary: callers must authorize each sensitive operation before invoking it.

use std::{path::Path, sync::Mutex};

use marmot_account::{AccountHome, AccountHomeError};
use nostr::nips::nip19::{FromBech32, ToBech32};
use nostr::nips::nip49::{EncryptedSecretKey, KeySecurity};
use nostr::prelude::PublicKey;
use thiserror::Error;
use zeroize::Zeroizing;

#[derive(Debug, Error)]
pub enum IdentityError {
    #[error("Marmot identity storage failed")]
    Storage(#[source] AccountHomeError),
    #[error("A Marmot identity already exists")]
    AlreadyExists,
    #[error("No Marmot identity is configured")]
    Missing,
    #[error("Multiple Marmot identities require manual recovery")]
    MultipleAccounts,
    #[error("The identity cannot sign locally")]
    NotLocalSigning,
    #[error("The Nostr public key is invalid")]
    InvalidPublicKey,
    #[error("An export password is required")]
    EmptyPassphrase,
    #[error("The encrypted identity or password is invalid")]
    InvalidEncryptedIdentity,
    #[error("The encrypted identity uses an unsupported work factor")]
    UnsupportedWorkFactor,
    #[error("Marmot identity state is unavailable")]
    StateUnavailable,
}

impl From<AccountHomeError> for IdentityError {
    fn from(error: AccountHomeError) -> Self {
        Self::Storage(error)
    }
}

pub struct MarmotIdentity {
    home: AccountHome,
    mutation: Mutex<()>,
}

impl MarmotIdentity {
    /// Use the platform credential store; never fall back to a plaintext file.
    pub fn open(root: impl AsRef<Path>, service: &str) -> Result<Self, IdentityError> {
        Ok(Self {
            home: AccountHome::open_with_keychain(root, service)?,
            mutation: Mutex::new(()),
        })
    }

    fn account_id(&self) -> Result<String, IdentityError> {
        let mut accounts = self.home.accounts_strict()?;
        if accounts.len() > 1 {
            return Err(IdentityError::MultipleAccounts);
        }
        let account = accounts.pop().ok_or(IdentityError::Missing)?;
        if !account.local_signing || account.signed_out {
            return Err(IdentityError::NotLocalSigning);
        }
        Ok(account.account_id_hex)
    }

    pub fn create(&self) -> Result<String, IdentityError> {
        let _guard = self
            .mutation
            .lock()
            .map_err(|_| IdentityError::StateUnavailable)?;
        if !self.home.accounts_strict()?.is_empty() {
            return Err(IdentityError::AlreadyExists);
        }
        let account = self.home.create_nostr_account()?;
        Self::npub_for(&account.account_id_hex)
    }

    pub fn npub(&self) -> Result<String, IdentityError> {
        Self::npub_for(&self.account_id()?)
    }

    pub fn reveal_nsec(&self) -> Result<Zeroizing<String>, IdentityError> {
        Ok(self.home.reveal_nsec(&self.account_id()?)?)
    }

    pub fn export_nip49(&self, passphrase: &str) -> Result<Zeroizing<String>, IdentityError> {
        if passphrase.is_empty() {
            return Err(IdentityError::EmptyPassphrase);
        }
        Ok(Zeroizing::new(self.home.export_encrypted_secret_key(
            &self.account_id()?,
            passphrase,
        )?))
    }

    pub fn import_nip49(&self, encrypted: &str, passphrase: &str) -> Result<String, IdentityError> {
        let _guard = self
            .mutation
            .lock()
            .map_err(|_| IdentityError::StateUnavailable)?;
        if !self.home.accounts_strict()?.is_empty() {
            return Err(IdentityError::AlreadyExists);
        }
        if passphrase.is_empty() {
            return Err(IdentityError::EmptyPassphrase);
        }
        if encrypted.len() > 256 {
            return Err(IdentityError::InvalidEncryptedIdentity);
        }
        let encrypted = EncryptedSecretKey::from_bech32(encrypted)
            .map_err(|_| IdentityError::InvalidEncryptedIdentity)?;
        // The SDK export uses 18; reject weaker or excessive scrypt work factors.
        if encrypted.log_n() != 18 {
            return Err(IdentityError::UnsupportedWorkFactor);
        }
        let secret = encrypted
            .decrypt(passphrase)
            .map_err(|_| IdentityError::InvalidEncryptedIdentity)?;
        let secret_hex = Zeroizing::new(secret.to_secret_hex());
        let account = self.home.import_nostr_account(&secret_hex)?;
        if encrypted.key_security() == KeySecurity::Weak {
            self.home
                .mark_key_handled_insecurely(&account.account_id_hex)?;
        }
        Self::npub_for(&account.account_id_hex)
    }

    fn npub_for(account_id: &str) -> Result<String, IdentityError> {
        PublicKey::from_hex(account_id)
            .map_err(|_| IdentityError::InvalidPublicKey)?
            .to_bech32()
            .map_err(|_| IdentityError::InvalidPublicKey)
    }
}

#[cfg(test)]
mod tests {
    use std::{
        collections::HashMap,
        sync::{Arc, Mutex},
    };

    use marmot_account::{
        AccountHome, AccountHomeError, AccountHomeResult, AccountSecretStore, AccountSummary,
    };
    use nostr::{
        nips::{nip19::FromBech32, nip49::EncryptedSecretKey},
        prelude::Keys,
    };
    use tempfile::TempDir;

    use super::{IdentityError, MarmotIdentity};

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

    fn identity(dir: &TempDir) -> MarmotIdentity {
        MarmotIdentity {
            home: AccountHome::open_with_secret_store(dir.path(), Arc::new(MemoryStore::default())),
            mutation: Mutex::new(()),
        }
    }

    #[test]
    fn concurrent_creation_only_creates_one_identity() {
        let dir = TempDir::new().unwrap();
        let identity = identity(&dir);
        std::thread::scope(|scope| {
            let first = scope.spawn(|| identity.create());
            let second = scope.spawn(|| identity.create());
            let results = [first.join().unwrap(), second.join().unwrap()];
            assert_eq!(results.iter().filter(|result| result.is_ok()).count(), 1);
            assert_eq!(
                results
                    .iter()
                    .filter(|result| matches!(result, Err(IdentityError::AlreadyExists)))
                    .count(),
                1
            );
        });
    }

    #[test]
    fn creation_and_reveal_use_the_same_account_without_replacement() {
        let dir = TempDir::new().unwrap();
        let identity = identity(&dir);
        assert!(matches!(identity.npub(), Err(IdentityError::Missing)));
        let npub = identity.create().unwrap();
        assert!(npub.starts_with("npub1"));
        assert_eq!(identity.npub().unwrap(), npub);
        assert!(identity.reveal_nsec().unwrap().starts_with("nsec1"));
        assert!(matches!(
            identity.create(),
            Err(IdentityError::AlreadyExists)
        ));
    }

    #[test]
    fn nip49_export_requires_password_and_decrypts_with_the_correct_password() {
        let dir = TempDir::new().unwrap();
        let identity = identity(&dir);
        let npub = identity.create().unwrap();
        assert!(matches!(
            identity.export_nip49(""),
            Err(IdentityError::EmptyPassphrase)
        ));
        let encrypted = identity.export_nip49("synthetic-test-password").unwrap();
        let key = EncryptedSecretKey::from_bech32(&encrypted).unwrap();
        assert!(key.decrypt("incorrect-password").is_err());
        assert!(key.decrypt("synthetic-test-password").is_ok());
        let other_dir = TempDir::new().unwrap();
        let imported = super::tests::identity(&other_dir);
        assert!(matches!(
            imported.import_nip49(&encrypted, "incorrect-password"),
            Err(IdentityError::InvalidEncryptedIdentity)
        ));
        assert!(matches!(imported.npub(), Err(IdentityError::Missing)));
        assert_eq!(
            imported
                .import_nip49(&encrypted, "synthetic-test-password")
                .unwrap(),
            npub
        );
        assert!(matches!(
            imported.import_nip49(&encrypted, "synthetic-test-password"),
            Err(IdentityError::AlreadyExists)
        ));
    }
}
