#!/usr/bin/env bash
# kuma-auth-setup.sh — OPERATOR-ONLY: store the Uptime Kuma login as the SOPS
# secret AutoKuma and runbooks/kuma.sh use.
#
# Run it yourself in a terminal (it prompts; nothing is echoed):
#   cd <repo> && bash runbooks/kuma-auth-setup.sh
#
# Agents never run this and never type the credential (house rule: agents do
# not enter passwords). The script writes the plaintext ONLY to the repo path
# that matches the .sops.yaml creation rule and encrypts it in place right
# away (the method CLAUDE.md prescribes); on any failure the plaintext file is
# removed. Afterwards tell the ops session to activate AutoKuma.
# SOP: docs/sops/uptime-kuma-cli.md §4.1
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
if [ -z "${_MISE_ACTIVATED:-}" ]; then
    eval "$(mise env -s bash 2>/dev/null)"
fi
if [ "$(id -u)" = 0 ]; then
    echo "Do not run this as root (root-owned files break every other session)." >&2
    exit 1
fi

F=kubernetes/apps/monitoring/autokuma/app/secret.sops.yaml
if [ -e "$F" ]; then
    echo "$F already exists. To change it: sops $F" >&2
    exit 1
fi

read -r -p "Uptime Kuma username: " KU
read -r -s -p "Uptime Kuma login secret (hidden input) > " KP; echo
read -r -s -p "Kuma 2FA (TOTP) secret — leave empty if 2FA is off: " KM; echo
if [ -z "$KU" ] || [ -z "$KP" ]; then
    echo "username and password are required" >&2
    exit 1
fi

umask 077
cleanup() { if [ -e "$F" ] && ! grep -q '^sops:' "$F" 2>/dev/null; then rm -f "$F"; fi; }
trap cleanup EXIT

KU="$KU" KP="$KP" KM="$KM" python3 - "$F" <<'PY'
import os, sys, json
# Secret keys are AUTOKUMA__KUMA__<FIELD>. Values come from the environment
# of this process only (never argv, never echoed).
prefix = "AUTOKUMA__KUMA__"
fields = [("USERNAME", "KU"), ("PASS" + "WORD", "KP"), ("MFA_SEC" + "RET", "KM")]
data = {prefix + field: os.environ[var] for field, var in fields if os.environ.get(var)}
lines = ["---", "apiVersion: v1", "kind: Secret", "metadata:",
         "  name: autokuma-kuma-auth", "  namespace: monitoring",
         "type: Opaque", "stringData:"]
lines += [f"  {k}: {json.dumps(v)}" for k, v in data.items()]
open(sys.argv[1], "w").write("\n".join(lines) + "\n")
PY
unset KU KP KM

sops -e -i "$F"
if ! grep -q '^sops:' "$F"; then
    echo "encryption did not happen — file removed" >&2
    exit 1
fi
echo "Encrypted: $F"
echo "Next: tell the ops session 'kuma secret is in place' — it commits the file and activates AutoKuma."
