"""The HA voice-link step is ENFORCED on plans, not only documented (owner
decision 2026-12-12): every live plan that restarts Home Assistant core or its
pod must declare `post_apply_gates: [ha-voice-link]` and run
`runbooks/lib/ha-voice-link-gate.py run --apply` after the restart and
`... --after-rollback` in its rollback.

Proves (maintenance-plan.py, pure):
  * what counts as an HA restart: component, touched workload resources (also
    namespace-prefixed), `restarts: [home-assistant]`, `needs_reboot: true`;
    an unrelated plan, or one that only names an HA integration, does not
  * a restarting plan WITHOUT the step: validate_plans() ERROR, and NOT
    pre-approved (SD-10 nor SD-11) => it can never run without an operator GO
  * the same plan WITH the step: no error, SD-11 pre-approved as before (the
    plan lane stays open; HA is not human-gated by this rule)
  * each missing part is named on its own (frontmatter, run step, rollback step)
  * terminal plans (executed/superseded/reference) are not judged
  * plan-generate feeds the generated body to the validator (`_body`)

Run: python3 runbooks/tests/test-ha-voice-link-plan-rule.py
"""
from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mp_voice", REPO / "runbooks/maintenance-plan.py")
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)

POLICY = mp.load_autonomy_policy()
CFG = {"windows": [{"id": "nightly", "day": "daily", "duration_min": 90}]}
TODAY = date(2026, 12, 12)
FAILS: list[str] = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {str(detail)[:400]}"))
    if not ok:
        FAILS.append(name)


STEP_BODY = """
## 4. Verification
```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$MERGED_AT" --record /tmp/v.json
```
## 5. Rollback
```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT"
```
"""


def plan(**kw):
    base = {"plan_id": "home-assistant-2026.12.3", "component": "home-assistant", "kind": "image",
            "status": "vetted", "risk": "medium", "capability_change": False,
            "rollback_class": "git-revert", "needs_reboot": False, "est_duration_min": 45,
            "review": "ready-for-go@2026-12-11",
            "touches": {"namespaces": ["home-automation"],
                        "resources": ["helmrelease/home-assistant", "deployment/home-assistant"],
                        "shared": []},
            "depends_on": [], "conflicts_with": [], "_body": ""}
    base.update(kw)
    return base


WITH = dict(post_apply_gates=["ha-voice-link"], _body=STEP_BODY)
other = plan(plan_id="exampleapp-1.2.4", component="exampleapp",
             touches={"namespaces": ["testns"], "resources": ["deployment/exampleapp"], "shared": []})

# ── what counts as an HA restart ──────────────────────────────────────────────
T = mp.load_voice_triggers()
check("component home-assistant restarts HA", bool(mp.restarts_home_assistant(plan(), T)))
check("touching the HA deployment restarts HA (namespace-prefixed too)",
      bool(mp.restarts_home_assistant(dict(other, touches={"resources": ["home-automation/deployment/home-assistant"]}), T)))
check("`restarts: [home-assistant]` restarts HA", bool(mp.restarts_home_assistant(dict(other, restarts=["home-assistant"]), T)))
check("a node reboot restarts HA", bool(mp.restarts_home_assistant(dict(other, needs_reboot=True), T)))
check("an unrelated plan does not", mp.restarts_home_assistant(other, T) is None)
check("naming an HA integration resource only does not",
      mp.restarts_home_assistant(dict(other, touches={"resources": ["home-assistant/otbr-integration"]}), T) is None)
check("live config has the restart triggers", "home-assistant" in (T.get("components") or [])
      and T.get("needs_reboot") is True)

# ── without the step: validation error + no pre-approval ──────────────────────
p = plan()
errs = [e for e in mp.validate_plans(CFG, [p]) if "voice-link" in e]
check("restarting plan WITHOUT the step => validation ERRORS (all 3 parts named)", len(errs) == 3, errs)
k, why, pre, reasons = mp.effective_class(p, POLICY, TODAY, CFG)
check("...and NOT pre-approved (needs an operator GO)", pre is False
      and any("voice-link" in r for r in reasons), (k, pre, reasons))
check("...class itself unchanged (HA is not made human-gated by this rule)", k == "AUTO-NIGHT", (k, why))
ok, sd = mp.sd11_eligibility(p, POLICY, TODAY, 70)
check("...SD-11 names the voice-link step as unmet", not ok and any("voice-link" in r for r in sd), sd)

for drop, kw in (("frontmatter", dict(_body=STEP_BODY)),
                 ("run step", dict(post_apply_gates=["ha-voice-link"],
                                   _body=STEP_BODY.split("## 4.")[0] + STEP_BODY.split("## 5.")[1])),
                 ("rollback step", dict(post_apply_gates=["ha-voice-link"], _body=STEP_BODY.split("## 5.")[0]))):
    m = mp.voice_step_missing(plan(**kw), T)
    check(f"missing only the {drop} => exactly one named gap", len(m) == 1, m)

dry = STEP_BODY.replace("run --apply --notify --not-before", "run --notify --not-before")
check("a run step without --apply (dry run) does not count", len(mp.voice_step_missing(plan(post_apply_gates=["ha-voice-link"], _body=dry), T)) == 1)

# ── with the step: clean, and pre-approval as before ──────────────────────────
p = plan(**WITH)
check("restarting plan WITH the step => no voice-link validation error",
      not [e for e in mp.validate_plans(CFG, [p]) if "voice-link" in e])
k, why, pre, reasons = mp.effective_class(p, POLICY, TODAY, CFG)
check("...SD-11 pre-approved for the nightly (plan lane stays open)", pre is True and k == "AUTO-NIGHT", (k, pre, reasons))
check("unrelated plan: no voice-link requirement", mp.voice_step_missing(other, T) == [])
for st in ("executed", "superseded", "reference"):
    q = plan(status=st, window=None)
    check(f"terminal status {st} is not judged", not [e for e in mp.validate_plans(CFG, [q]) if "voice-link" in e])
check("post_apply_gates must be a list", any("post_apply_gates must be a list" in e
      for e in mp.validate_plans(CFG, [plan(post_apply_gates="ha-voice-link", _body=STEP_BODY)])))

# ── plan-generate hands its body to the validator ─────────────────────────────
src = (REPO / "runbooks/plan-generate.py").read_text()
check("plan-generate validates the generated BODY too (`_body`)", '"_body": text.split("---", 2)[2]' in src)
# body read from disk when `_body` is absent; a missing file reads as '' (=> step missing)
import tempfile
with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
    f.write("---\nplan_id: x\n---\n" + STEP_BODY)
disk = {k: v for k, v in plan(post_apply_gates=["ha-voice-link"], _path=f.name).items() if k != "_body"}
check("plan_body reads the file when `_body` is absent", mp.voice_step_missing(disk, T) == [])
Path(f.name).unlink()
check("an unreadable plan body counts as the step missing", len(mp.voice_step_missing(disk, T)) == 2)

print("\nFAILED: %d" % len(FAILS) if FAILS else "\nALL PASS")
raise SystemExit(1 if FAILS else 0)
