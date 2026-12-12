#!/usr/bin/env bash
# kuma.sh — run the Uptime Kuma CLI (`kuma`, pinned as "cargo:kuma-cli" in
# .mise.toml) against the in-cluster Uptime Kuma.
#
#   runbooks/kuma.sh monitor list
#   runbooks/kuma.sh --format yaml --pretty monitor get 63
#   runbooks/kuma.sh monitor pause 63
#
# What it does, so callers do not have to:
#   - port-forwards svc/uptime-kuma (monitoring, 3001) to a free localhost port.
#     The public route goes through Authentik forward-auth, which the CLI's
#     Socket.IO login cannot pass, so the CLI always talks to the Service.
#   - reads the Kuma login from the cluster Secret autokuma-kuma-auth (the same
#     credential AutoKuma uses) into the CLI's environment. Values are never
#     printed, never passed as command-line arguments (visible in `ps`) and
#     never written to disk.
#   - tears the port-forward down on exit and passes the CLI's exit code through.
#
# The Secret is created by the operator with runbooks/kuma-auth-setup.sh.
# SOP: docs/sops/uptime-kuma-cli.md
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
if [ -z "${_MISE_ACTIVATED:-}" ]; then
    eval "$(mise env -s bash 2>/dev/null)"
fi

NS=monitoring
SECRET=autokuma-kuma-auth

if ! command -v kuma >/dev/null 2>&1; then
    echo "kuma.sh: the kuma CLI is not installed — run: mise install cargo:kuma-cli" >&2
    exit 2
fi

secret_value() {
    # $1 = data key. Empty output when the key is absent.
    kubectl -n "$NS" get secret "$SECRET" -o "jsonpath={.data.$1}" 2>/dev/null | base64 -d 2>/dev/null || true
}

if ! kubectl -n "$NS" get secret "$SECRET" >/dev/null 2>&1; then
    echo "kuma.sh: Secret $NS/$SECRET not found. The operator creates it with runbooks/kuma-auth-setup.sh (docs/sops/uptime-kuma-cli.md §4.1)." >&2
    exit 3
fi

KUMA__USERNAME="$(secret_value AUTOKUMA__KUMA__USERNAME)"
KUMA__PASSWORD="$(secret_value AUTOKUMA__KUMA__PASSWORD)"
if [ -z "$KUMA__USERNAME" ] || [ -z "$KUMA__PASSWORD" ]; then
    echo "kuma.sh: $NS/$SECRET lacks AUTOKUMA__KUMA__USERNAME or AUTOKUMA__KUMA__PASSWORD" >&2
    exit 3
fi
export KUMA__USERNAME KUMA__PASSWORD
MFA="$(secret_value AUTOKUMA__KUMA__MFA_SECRET)"
if [ -n "$MFA" ]; then
    export KUMA__MFA_SECRET="$MFA"
fi
unset MFA

PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
kubectl -n "$NS" port-forward svc/uptime-kuma "$PORT:3001" >/dev/null 2>&1 &
PF=$!
trap 'kill "$PF" 2>/dev/null || true' EXIT

for _ in $(seq 1 50); do
    if python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.2); sys.exit(s.connect_ex(('127.0.0.1', $PORT)))" 2>/dev/null; then
        break
    fi
    if ! kill -0 "$PF" 2>/dev/null; then
        echo "kuma.sh: port-forward to svc/uptime-kuma failed" >&2
        exit 4
    fi
    sleep 0.2
done

set +e
kuma --url "http://127.0.0.1:$PORT" "$@"
rc=$?
set -e
exit "$rc"
