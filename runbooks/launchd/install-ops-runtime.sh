#!/bin/bash
# install-ops-runtime.sh -- install the launchd-run Mac ops code onto the
# INTERNAL disk and render its LaunchAgent plists (2026-12-08).
#
# Why: since the 2026-12-05 move of code/ to the external volume, macOS TCC
# refuses launchd-spawned /bin/bash, /bin/sh, /bin/zsh and /usr/bin/python3 any
# read of the volume ("Operation not permitted"; measured 2026-12-08 with a
# throwaway LaunchAgent, internal-file control read fine). Code that launchd
# runs therefore lives in a runtime copy on the internal disk, and nothing a
# plist names may point into the checkout.
#
#   runtime   ${CBERG_OPS_RUNTIME:-~/.local/share/cberg-ops}   copied files + MANIFEST.sha256
#   env file  ${CBERG_OPS_CONFIG:-~/.config/cberg-ops}/env     the ONE place that holds the
#             repo realpath (CBERG_OPS_REPO=...); readers parse it, never source it
#   plists    ~/Library/LaunchAgents/<label>.plist             rendered from the templates
#             here (@HOME@, @RUNTIME@), no wrapper, no WorkingDirectory
#
# Run it from the checkout, in a process that can read the volume (an iTerm
# pane, the nightly Step 0) -- never from launchd. As the login user, never root.
#
# usage: install-ops-runtime.sh [--check] [--reload] [--quiet]
#   (none)    install: copy changed files, plutil -lint, write MANIFEST.sha256,
#             print the labels whose plist or code changed
#   --check   install nothing; exit 1 when any installed file differs from what
#             an install would write now (repo changed, or an installed file was
#             altered), or the manifest does not verify; exit 0 when clean
#   --reload  after installing, bootout+bootstrap each changed or not-loaded
#             label (launchctl enable first, in case it was disabled)
# Exit: 0 ok/clean, 1 drift (--check), 2 usage/environment error.
set -euo pipefail

MODE=install
RELOAD=0
QUIET=0
for a in "$@"; do
    case "$a" in
        --check) MODE=check ;;
        --reload) RELOAD=1 ;;
        --quiet) QUIET=1 ;;
        -h|--help) sed -n '2,32p' "$0"; exit 0 ;;
        *) echo "install-ops-runtime: unknown argument: $a" >&2; exit 2 ;;
    esac
done

if [[ "$(id -u)" == "0" ]]; then
    echo "install-ops-runtime: refusing to run as root" >&2
    exit 2
fi

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd "$SRC_DIR/../.." && pwd -P)"
RUNTIME="${CBERG_OPS_RUNTIME:-$HOME/.local/share/cberg-ops}"
CONFIG_DIR="${CBERG_OPS_CONFIG:-$HOME/.config/cberg-ops}"
ENV_FILE="$CONFIG_DIR/env"
AGENTS="${CBERG_OPS_AGENTS_DIR:-$HOME/Library/LaunchAgents}"
MANIFEST="$RUNTIME/MANIFEST.sha256"
DOMAIN="gui/$(id -u)"

# Files copied verbatim into the runtime directory.
RUNTIME_FILES="headless-health-exporter.py headless-dispatcher-keeper.sh run-iterm-api-script.sh iterm2-headless-dispatcher-keeper.py start-headless-dispatcher.command iterm-watchdog.sh respawn-iterm-api.command"
# LaunchAgents rendered and installed. The two iTerm-API LaunchAgent templates
# (com.cberg.iterm-dispatcher-keeper, com.cberg.iterm2-harness) are NOT here on
# purpose: launchd-spawned iTerm-API scripts hang on a consent click.
LABELS="com.cberg.headless-health-exporter com.cberg.headless-dispatcher com.cberg.iterm-watchdog"

[[ -f "$REPO/runbooks/headless-dispatcher.py" ]] || {
    echo "install-ops-runtime: $REPO does not look like the checkout" >&2; exit 2; }

say() { [[ "$QUIET" == 1 ]] || echo "$@"; }

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/cberg-ops-stage.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/runtime" "$STAGE/agents" "$STAGE/config"

# ---- stage exactly what an install would write -------------------------------
for f in $RUNTIME_FILES; do
    cp "$SRC_DIR/$f" "$STAGE/runtime/$f"
done
for l in $LABELS; do
    sed -e "s|@HOME@|$HOME|g" -e "s|@RUNTIME@|$RUNTIME|g" \
        "$SRC_DIR/$l.plist" > "$STAGE/agents/$l.plist"
    if grep -qE '@[A-Z_]+@' "$STAGE/agents/$l.plist"; then
        echo "install-ops-runtime: unrendered placeholder in $l.plist" >&2; exit 2
    fi
    if grep -qF "$REPO" "$STAGE/agents/$l.plist" || grep -q '/Volumes/' "$STAGE/agents/$l.plist"; then
        echo "install-ops-runtime: $l.plist points into the code volume" >&2; exit 2
    fi
    plutil -lint -s "$STAGE/agents/$l.plist" || {
        echo "install-ops-runtime: plutil -lint failed for $l.plist" >&2; exit 2; }
done
{
    echo "# Written by runbooks/launchd/install-ops-runtime.sh -- do not hand-edit."
    echo "# The one place that holds the repo realpath for launchd-run Mac ops code."
    echo "# Readers parse KEY=value lines; nothing sources this file."
    echo "CBERG_OPS_REPO=$REPO"
    echo "CBERG_OPS_RUNTIME=$RUNTIME"
} > "$STAGE/config/env"

# pairs "staged installed" for every managed file
pairs() {
    local f l
    for f in $RUNTIME_FILES; do echo "$STAGE/runtime/$f $RUNTIME/$f"; done
    for l in $LABELS; do echo "$STAGE/agents/$l.plist $AGENTS/$l.plist"; done
    echo "$STAGE/config/env $ENV_FILE"
}

manifest_body() {  # sha256 of every installed managed file, absolute paths
    local s dst
    while read -r s dst; do
        [[ -f "$dst" ]] && shasum -a 256 "$dst"
    done < <(pairs)
}

if [[ "$MODE" == "check" ]]; then
    drift=0
    while read -r src dst; do
        if [[ ! -f "$dst" ]]; then
            echo "DRIFT missing   $dst"; drift=1
        elif ! cmp -s "$src" "$dst"; then
            echo "DRIFT differs   $dst"; drift=1
        fi
    done < <(pairs)
    if [[ ! -f "$MANIFEST" ]]; then
        echo "DRIFT missing   $MANIFEST"; drift=1
    elif ! diff -q <(manifest_body) "$MANIFEST" >/dev/null; then
        echo "DRIFT manifest  $MANIFEST does not match the installed files"; drift=1
    fi
    if [[ "$drift" == 0 ]]; then
        say "OK clean manifest_sha256=$(shasum -a 256 "$MANIFEST" | cut -c1-16)"
        exit 0
    fi
    exit 1
fi

# ---- install -----------------------------------------------------------------
mkdir -p "$RUNTIME" "$CONFIG_DIR" "$AGENTS"
changed_files=""
while read -r src dst; do
    if [[ -f "$dst" ]] && cmp -s "$src" "$dst"; then continue; fi
    tmp="$dst.new.$$"
    cp "$src" "$tmp"
    case "$dst" in
        *.sh|*.py|*.command) chmod 755 "$tmp" ;;
        *) chmod 644 "$tmp" ;;
    esac
    mv -f "$tmp" "$dst"
    changed_files="$changed_files $dst"
    say "installed $dst"
done < <(pairs)
manifest_body > "$MANIFEST.new.$$"
mv -f "$MANIFEST.new.$$" "$MANIFEST"
chmod 644 "$MANIFEST"

# A label changed when its plist changed or a runtime file it names changed.
changed_labels=""
for l in $LABELS; do
    hit=0
    for c in $changed_files; do
        if [[ "$c" == "$AGENTS/$l.plist" ]] || grep -qF "$c" "$AGENTS/$l.plist"; then hit=1; fi
    done
    [[ "$hit" == 1 ]] && changed_labels="$changed_labels $l"
done
say "manifest_sha256=$(shasum -a 256 "$MANIFEST" | cut -c1-16) changed_labels=${changed_labels:- none}"

if [[ "$RELOAD" == 1 ]]; then
    for l in $LABELS; do
        loaded=1
        launchctl print "$DOMAIN/$l" >/dev/null 2>&1 || loaded=0
        case " $changed_labels " in *" $l "*) ;; *) [[ "$loaded" == 1 ]] && continue ;; esac
        launchctl enable "$DOMAIN/$l"
        if [[ "$loaded" == 1 ]]; then
            launchctl bootout "$DOMAIN/$l" 2>/dev/null || true
            for _ in 1 2 3 4 5 6 7 8 9 10; do
                launchctl print "$DOMAIN/$l" >/dev/null 2>&1 || break
                sleep 0.5
            done
        fi
        launchctl bootstrap "$DOMAIN" "$AGENTS/$l.plist"
        say "reloaded $l"
    done
fi
exit 0
