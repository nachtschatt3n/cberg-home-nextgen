"""Generate standalone Codex roles from the shared Markdown. See SUBAGENTS.md."""

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".claude/agents"
TARGET = ROOT / ".codex/agents"
CLAUDE_ONLY = {"alert-triage-agent"}  # Monitor websocket watcher
DISPATCH = """1. **Dispatch all six specialists with Codex.** Use `spawn_agent` with
   `agent_type` set to each of `health-check-agent`, `security-agent`,
   `version-check-agent`, `doc-agent`, `media-manager` and `slo-agent`.
   Give each a unique task_name and a self-contained message per rule 2.
   Use available slots in parallel. Collect completions with `wait_agent`,
   release completed slots where supported and queue remaining briefs in
   waves within the same 480s deadline. Track unstarted work as missing.
   If slots cannot be reused, send pending briefs to the parent immediately.
   Keep `cluster-ops-agent` outside the audit. If dispatch is unavailable:
"""
DELEGATION = """Use Codex spawn_agent with the exact hyphenated agent_type and a
self-contained message. Respect session permissions, depth and available
slots. If delegation is unavailable, return pending briefs to the parent.
Never substitute direct mutations or claim that queued work ran.

"""


def replace_section(text, start, end, replacement):
    """Fail on changed boundaries instead of dropping an adjacent rule."""
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"review Codex translation for {start!r}")
    before, rest = text.split(start)
    return before + replacement + rest[rest.index(end):]


def adapt(name, body):
    body = body.replace("CLAUDE.md", "AGENTS.md").replace("cberg-agent", "cluster-ops-agent")
    if name == "daily-operation":
        body = replace_section(body, "   **Propagate the run trigger", "0b. **Get the Postgres",
                               "   Set `SWEEP_TRIGGER=manual` for every specialist and the orchestrator.\n"
                               "   Return scheduled requests to the Mac session before creating a cycle.\n\n")
        body = replace_section(body, "        # cron-triggered sweeps only", "    Every open critical",
                               "        # Manual sweep. Record triage without applying fixes.\n\n")
        body = replace_section(body, "Applied here on cron runs.", "    - **PLAN** — needs",
                               "Report it for the scheduled policy runner.\n")
        body = replace_section(body, "1. **Always invoke the six sweep agents",
                               "   - DO NOT synthesize", DISPATCH)
        body = replace_section(body, "6. **Forbid the Monitor", "## Output structure",
                               "6. Require foreground audits. Collect actual script results before reporting.\n\n")
        body = replace_section(body, "Read\n[feedback memory]", "HA errors are never", "")
        body = body.replace("subagents share this Mac's", "local specialists share this host's")
        body = body.replace("expose `Agent` tool", "enable Codex delegation")
        body = body.replace("immediately after the six `Agent` calls", "before the first dispatch")
        body = body.replace("each with `run_in_background: true`", "using asynchronous spawn_agent calls")
        body = body.replace("`run_in_background`", "via spawn_agent").replace("slo-agent.md", "slo-agent.toml")
        body = """Codex handles manual runs only. Leave recurring sweeps to the Mac
Claude session. Never set a cron trigger or apply cron-only fixes here.
Follow the manual branches below. Respect the shared deadline across waves.

""" + body
    if name == "maintenance-window-agent":
        body = body.replace("Agent tool, `run_in_background`", "spawn_agent")
        body = body.replace("**, ha-agent\n  for Home Assistant, and node-reboot upgrades",
                            "**. Return Home Assistant work to the parent for a qualified specialist.\n  Node-reboot upgrades")
    if name == "media-manager":
        body = body.replace("`.claude/agents/**`", "`.claude/agents/**`, `.codex/agents/**`")
    if name == "sure-data-audit-agent":
        body = body.replace("`/Users/mu/code/cberg-home-nextgen`", "the repository root")
        body = body.replace("/Users/mu/code/", "../")
    if name in {"maintenance-window-agent", "cluster-ops-agent", "media-manager"}:
        body = DELEGATION + body
    return body


def render(path):
    # This intentionally accepts only the current two scalar fields. New
    # tools or permissions need an explicit translation before generation.
    match = re.fullmatch(r"---\nname: ([a-z0-9-]+)\ndescription: ([^\n]+)\n---\n\n(.+)",
                         path.read_text(), re.S)
    if not match or match[1] != path.stem:
        raise ValueError(f"{path.name}: check name or unsupported frontmatter")
    name, description, body = match.groups()
    description = description.replace("cberg-agent", "cluster-ops-agent")
    if name == "daily-operation":
        description = description.split(" Use when")[0] + " Manual runs only in Codex."
    body = adapt(name, body.strip())
    result = (f"# Generated from .claude/agents/{path.name} by runbooks/sync-codex-agents.py\n"
              f'name = "{name}"\ndescription = {json.dumps(description, ensure_ascii=False)}\n'
              f"developer_instructions = '''\n{body}\n'''\n")
    if tomllib.loads(result)["developer_instructions"].strip() != body:
        raise ValueError(f"{name}: instructions failed TOML round trip")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on drift without writing")
    args = parser.parse_args()
    sources = {p.stem: p for p in SOURCE.glob("*.md")}
    if not CLAUDE_ONLY <= sources.keys():
        raise ValueError("review Claude-only exceptions")
    outputs = {TARGET / f"{name}.toml": render(path)
               for name, path in sorted(sources.items()) if name not in CLAUDE_ONLY}
    failed = False
    for extra in sorted(set(TARGET.glob("*.toml")) - outputs.keys()):
        print(f"Review orphan {extra.name} manually", file=sys.stderr)
        failed = True
    for path, content in outputs.items():
        if path.is_file() and path.read_bytes() == content.encode():
            continue
        if args.check:
            print(f"Stale or missing {path.name}", file=sys.stderr)
            failed = True
        else:
            path.write_text(content)
            print(f"Updated {path.name}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
