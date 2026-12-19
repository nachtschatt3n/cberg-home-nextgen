#!/usr/bin/env -S DISABLE_AUTO_UPDATE=true /bin/zsh -il
# Session program of the iTerm window opened by headless-dispatcher-keeper.sh
# (`create window with default profile command <this file>`), so the dispatcher
# gets a real tty and an iTerm session the OpenClaw pod resolves by its command
# line. `-il` (interactive login) loads ~/.zshrc, so mise's python3 and claude
# resolve exactly as in the operator's own panes -- a plain login shell picked
# the Command Line Tools python 3.9 in the 2026-09-28 install test.
# DISABLE_AUTO_UPDATE must be set in the shebang, before ~/.zshrc loads: on
# 2026-12-19 the first window after a reboot hung at the oh-my-zsh "update?"
# prompt, so the dispatcher never started while the keeper, which matches the
# command line, reported it present.
# When the dispatcher exits the session ends; the keeper opens a fresh window
# within one poll. Can also be run by hand from any pane.
# The repo comes from CBERG_OPS_REPO in ~/.config/cberg-ops/env (written by
# install-ops-runtime.sh; this file also runs from the internal-disk runtime
# copy), else from this file's own location in a checkout. No literal path.
printf '\033]1;ai-server-cron\007'
env_file="${CBERG_OPS_ENV:-$HOME/.config/cberg-ops/env}"
repo=""
[[ -r "$env_file" ]] && repo="$(sed -n 's/^CBERG_OPS_REPO=//p' "$env_file" | tail -1)"
[[ -n "$repo" ]] || repo="${0:A:h:h:h}"
if [[ ! -f "$repo/runbooks/headless-dispatcher.py" ]]; then
    print -u2 "start-headless-dispatcher: no dispatcher under '$repo' (env file: $env_file)"
    sleep 60
    exit 1
fi
cd "$repo" || exit 1
exec python3 runbooks/headless-dispatcher.py
