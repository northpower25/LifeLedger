#!/usr/bin/env bash
# Baut lifeledger-marmot-host im gepinnten MDK-Workspace.
# Nutzung: build.sh <mdk-checkout> [test]
# Der Host wird in den MDK-Workspace kopiert, damit dessen [patch]-Abschnitte
# und Cargo.lock gelten. Cargo ergänzt nur den Eintrag des neuen Mitglieds.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mdk="$(cd "${1:?MDK-Checkout angeben}" && pwd)"
dest="$mdk/crates/lifeledger-marmot-host"
rm -rf "$dest"
mkdir -p "$dest"
cp -R "$here/Cargo.toml" "$here/src" "$here/tests" "$dest/"
if ! grep -q 'crates/lifeledger-marmot-host' "$mdk/Cargo.toml"; then
  sed -i 's#^members = \[#members = [\n    "crates/lifeledger-marmot-host",#' "$mdk/Cargo.toml"
fi
cd "$mdk"
if [ "${2:-}" = "test" ]; then
  cargo test --release -p lifeledger-marmot-host -- --nocapture --test-threads=1
fi
cargo build --release -p lifeledger-marmot-host
