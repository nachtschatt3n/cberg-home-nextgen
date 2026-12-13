"""Offline Codex discovery, instruction parity and operational safeguards."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CODEX = REPO / ".codex"
SPECIALISTS = {"health-check-agent", "security-agent", "version-check-agent",
               "doc-agent", "media-manager", "slo-agent"}
REQUIRED = SPECIALISTS | {"daily-operation", "cluster-ops-agent", "maintenance-window-agent",
                          "plan-reviewer-agent", "upgrade-planner-agent", "sure-data-audit-agent"}


def require(condition, message):
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def main():
    cfg = tomllib.loads((CODEX / "config.toml").read_text())
    require("multi_agent" not in cfg.get("features", {}), "deprecated multi_agent feature")
    require(not any(isinstance(v, dict) for v in cfg.get("agents", {}).values()),
            "use standalone role files instead of duplicate registrations")
    instructions = REPO / "AGENTS.md"
    alias = REPO / "CLAUDE.md"
    require(alias.is_symlink() and alias.resolve() == instructions, "CLAUDE.md must link to AGENTS.md")
    size = instructions.stat().st_size
    limit = cfg.get("project_doc_max_bytes", 32768)
    require(size <= limit, f"AGENTS.md truncated ({size} > {limit} bytes)")
    print(f"PASS shared instructions ({size}/{limit} bytes)")

    result = subprocess.run([sys.executable, REPO / "runbooks/sync-codex-agents.py", "--check"])
    require(result.returncode == 0, "review sources and run python3 runbooks/sync-codex-agents.py")
    roles = {p.stem: tomllib.loads(p.read_text()) for p in (CODEX / "agents").glob("*.toml")}
    require(REQUIRED <= roles.keys(), f"missing roles: {REQUIRED - roles.keys()}")
    for name, role in roles.items():
        require(role["name"] == name and role["description"].strip()
                and role["developer_instructions"].strip(), f"{name}: invalid role")
        text = role["description"] + "\n" + role["developer_instructions"]
        refs = set(re.findall(r"\b[a-z][a-z0-9-]+-agent\b", text)) - {"per-agent", "sub-agent"}
        unknown = refs - roles.keys()
        require(not unknown, f"{name}: unknown roles {unknown}")
        for token in ("subagent_type", "run_in_background", "`Agent`", "Agent tool",
                      "`Monitor`", "/Users/", "/home/mu/", "CLAUDE.md"):
            require(token not in text, f"{name}: untranslated {token}")
    print(f"PASS {len(roles)} standalone roles, references and generated instructions")

    bodies = {key: role["developer_instructions"] for key, role in roles.items()}
    for name in ("cluster-ops-agent", "media-manager"):
        rule = next(line for line in bodies[name].splitlines() if line.startswith("1. **Never delete"))
        require('subdir == "/"' in rule and "empty" in rule and "`..`" in rule
                and "STOP — whatever `reclaimPolicy` says" in rule and "AND" not in rule,
                f"{name}: root-subdir STOP must be unconditional")
        require("propagate Rules 1–3 verbatim" in bodies[name], f"{name}: storage delegation")
    require("Ingress annotations" not in bodies["cluster-ops-agent"], "obsolete Homepage ingress")
    require(not re.search(r"^- AR-\d+", bodies["security-agent"], re.M), "static risk exceptions")
    daily = bodies["daily-operation"]
    require("SWEEP_TRIGGER=cron" not in daily and "--apply-fixes" not in daily,
            "Codex cannot run scheduled remediation")
    dispatch = daily.split("1. **Dispatch all six specialists", 1)[-1].split("2. **Brief", 1)[0]
    for specialist in SPECIALISTS:
        require(f"`{specialist}`" in dispatch, f"missing sweep specialist {specialist}")
    window = bodies["maintenance-window-agent"]
    steps = ["## First action", "## Step 0a", "## Step 0 —", "## Step 1", "## Step 4",
             "## Step 0.5", "## Step 5", "**Then finalize the run"]
    position = -1
    for step in steps:
        position = window.find(step, position + 1)
        require(position >= 0, f"missing or out-of-order window step {step}")
    required = {
        "cluster-ops-agent": ["HTTPRoute", "gethomepage.dev/enabled", "security_ref"],
        "health-check-agent": ["FindingsWriter"],
        "security-agent": ["accepted_risks", "unexpired", "security_ref"],
        "doc-agent": ["security_ref"],
        "version-check-agent": ["security_ref"],
        "daily-operation": ["spawn_agent", "wait_agent", "waves", "SWEEP_CYCLE_ID", "SWEEP_TRIGGER=manual",
                            "4c.", "auto-update.py --json", "Do NOT pass `--apply`", "4d0.",
                            "needs_plan_groups", "4d0b", "plan-reviewer-agent", "4d.", "4e.",
                            "finding-triage.py", "manual runs only"],
        "maintenance-window-agent": ["AUTO_UPDATE_APPLY=1", "auto-update.py --apply", "coverage.py --json",
                                     "backup_gate", "--require-premises", "autonomy-record.py record",
                                     "rollback", "--finalize", "cluster-ops-agent"],
        "upgrade-planner-agent": ["needs_replan", "## Premise commands", "security_ref"],
        "plan-reviewer-agent": ["strictly READ-ONLY", "## Refined plans", "## Premise commands"],
    }
    for name, tokens in required.items():
        for token in tokens:
            require(token in bodies[name], f"{name}: missing {token}")
    print("PASS storage, routing, findings, sweep, planning and maintenance checks")


if __name__ == "__main__":
    main()
