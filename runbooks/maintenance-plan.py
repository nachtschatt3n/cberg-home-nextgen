#!/usr/bin/env python3
"""maintenance-plan — reconcile held updates ↔ plans ↔ maintenance windows.

The auto-updater HOLDS every non-safe update; each such update is supposed to
get an executable plan (written by an upgrade-planner-agent) that runs in one of
the scheduled maintenance windows (runbooks/maintenance-windows.yaml). This
script is the glue + the read the SWEEP uses to "check the schedule":

  * which held updates still have NO plan  → the sweep dispatches a planner
  * which plans are stale (PR moved/closed since the plan was written)
  * which window is next, and what's queued for it
  * capacity / reboot / interference warnings per window

It changes NOTHING (no merges, no git). Read-only reporting + JSON.

Usage:
    python3 runbooks/maintenance-plan.py            # human schedule report
    python3 runbooks/maintenance-plan.py --json     # machine-readable
"""
from __future__ import annotations

import argparse
import json
import os
import re
import pathlib
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from lib.plan_matching import match_held_to_plan, target_covers  # noqa: E402

SCRIPT_DIR = Path(__file__).parent.resolve()
REPO_ROOT = SCRIPT_DIR.parent
WINDOWS_YAML = SCRIPT_DIR / "maintenance-windows.yaml"
RISK_WEIGHT = {"low": 1, "medium": 2, "high": 3}
_WD = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
       "friday": 4, "saturday": 5, "sunday": 6}


def load_windows():
    return yaml.safe_load(WINDOWS_YAML.read_text())


def on_demand_slot(cfg) -> dict | None:
    """The top-level `on_demand:` slot (the operator-triggered NOW run), or None.

    Deliberately NOT part of `windows:` (see the YAML comment): cron parity,
    per-occurrence liveness and the scheduler all read `windows:` and must
    never see a slot that has no schedule. Consumers that DO need it — plan
    window-ref validation, stuck-row detection, the reconciler's per-slot
    checks, run-now.py — ask for it here. A block without an `id` is treated
    as absent (fail closed: a `now:` ref then fails validation as undeclared).
    """
    od = (cfg or {}).get("on_demand")
    if not isinstance(od, dict) or not str(od.get("id") or "").strip():
        return None
    return {**od, "id": str(od["id"]).strip()}


def plans_dir(cfg):
    return REPO_ROOT / cfg.get("planning", {}).get("plans_dir", "runbooks/maintenance/plans")


# Files in the plans directory that load_plans() could NOT turn into a plan,
# as "<relative path>: <why>". Reset on every load. F-6a398b8b (2026-09-15):
# the loader used to `continue` past an unparseable frontmatter, so a plan
# with one unquoted `: ` inside a `premises.run:` value vanished from
# --validate ("all invariants hold"), --open and the premises gate ("no
# matching plans") at once — a BROKEN plan read as NO plan, which is the
# plan-or-page gap wearing a different hat. A scheduled plan that becomes
# unparseable would silently drop out of every window. Callers surface this
# list: validate_plans() turns it into errors, reconcile() carries it in
# validation_errors, plan-premises.py refuses to treat a named-but-unreadable
# plan as absent.
PLAN_LOAD_ERRORS: list[str] = []


def load_plans(cfg):
    """Parse frontmatter of every plan file. Returns list of dicts (+ _path).

    Populates PLAN_LOAD_ERRORS with every file it had to skip and why.
    """
    out = []
    PLAN_LOAD_ERRORS.clear()
    d = plans_dir(cfg)
    for p in sorted(d.glob("*.md")):
        if p.name.lower() == "readme.md":
            continue
        rel = str(p.relative_to(REPO_ROOT)) if str(p).startswith(str(REPO_ROOT)) else str(p)
        text = p.read_text()
        if not text.startswith("---"):
            PLAN_LOAD_ERRORS.append(f"{rel}: no frontmatter (file does not start with '---')")
            continue
        try:
            fm = text.split("---", 2)[1]
            meta = yaml.safe_load(fm) or {}
        except Exception as e:
            first = (str(e).splitlines() or [""])[0][:160]
            PLAN_LOAD_ERRORS.append(f"{rel}: frontmatter unparseable — {type(e).__name__}: {first}")
            continue
        if not isinstance(meta, dict):
            PLAN_LOAD_ERRORS.append(f"{rel}: frontmatter is not a mapping ({type(meta).__name__})")
            continue
        meta["_path"] = rel
        out.append(meta)
    return out


def _last_json_object(text: str):
    """The last top-level JSON object in `text`, or None.

    Belt-and-braces for the 2026-08-18 bug: auto-update.py now fences its
    stdout (see its `emit_json`), but a plain `json.loads` on that stdout meant
    ANY future library print silently degraded this to `0 held update(s)` — a
    number the sweep reports as fact. Scanning back from the last `{` recovers
    the payload instead.
    """
    depth = start = 0
    for i in range(len(text) - 1, -1, -1):
        if text[i] == "}":
            if depth == 0:
                start = i
            depth += 1
        elif text[i] == "{":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[i:start + 1])
                except Exception:
                    return None
    return None


def get_held():
    """(held, error) — held (non-safe) updates from the auto-updater, decoupled
    via subprocess. `error` is non-None when the count is UNKNOWN, which must
    never be rendered as zero."""
    try:
        p = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "auto-update.py"), "--json"],
            capture_output=True, text=True, timeout=300,
        )
    except Exception as e:
        return [], f"auto-update.py did not run: {type(e).__name__}: {e}"
    data = _last_json_object(p.stdout or "")
    if data is None:
        tail = (p.stderr or "").strip().splitlines()[-1:] or [""]
        return [], (f"auto-update.py --json produced no parseable JSON "
                    f"(rc={p.returncode}; last stderr: {tail[0][:120]})")
    return data.get("held", []), None


# ── coverage.py is the SOURCE OF TRUTH for "needs a plan" (2026-09-27) ──────
# get_held() reads auto-update.py, which only ever sees OPEN RENOVATE PRs. With
# 0 open PRs it returns an empty held list, and this report printed
# "all held updates have a plan ✅" while coverage.py listed 22 needs_plan rows
# (17 with no plan file) — the direct-bump universe is invisible to the PR
# reader. coverage.py enumerates the FULL actionable universe, so its
# needs_plan / needs_plan_groups is authoritative; the held-PR check stays as a
# cross-check (union — strictly safer). An unreadable coverage result is
# UNKNOWN, never "all planned".
COVERAGE_JSON_PATH: str | None = None   # --coverage-json: reuse the sweep's 4d0 run
COVERAGE_SKIP: str | None = None        # reason, when the caller opted out


def get_coverage():
    """(coverage_dict, error). `error` non-None => needs-plan state UNKNOWN."""
    if COVERAGE_SKIP:
        return None, f"coverage not consulted ({COVERAGE_SKIP})"
    try:
        if COVERAGE_JSON_PATH:
            text = Path(COVERAGE_JSON_PATH).read_text()
            rc, err = 0, ""
        else:
            p = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "coverage.py"), "--json"],
                capture_output=True, text=True, timeout=420)
            text, rc, err = p.stdout or "", p.returncode, p.stderr or ""
    except Exception as e:
        return None, f"coverage.py did not run: {type(e).__name__}: {e}"
    data = _last_json_object(text)
    if data is None:
        tail = err.strip().splitlines()[-1:] or [""]
        return None, (f"coverage.py --json produced no parseable JSON "
                      f"(rc={rc}; last stderr: {tail[0][:120]})")
    if data.get("error"):
        return None, f"coverage.py reported: {data['error']}"
    if "needs_plan" not in data or "needs_plan_groups" not in data:
        return None, ("coverage.py output has no needs_plan/needs_plan_groups key "
                      "(older coverage.py or a truncated file?)")
    return data, None


def next_occurrence(day_name, start_hhmm, today, now=None):
    """The next date this window runs — TIME-AWARE (fixed 2026-08-18, F-f95a8b52).

    `start_hhmm` was accepted and ignored, so a same-weekday window was always
    scheduled for TODAY regardless of the clock: at 23:17 on a Tuesday the tool
    announced "next window: tue-early 2026-08-18 05:00", ~18h in the PAST. That
    is not a cosmetic slip — the window agent and the sweep both read this to
    decide what is due, and a window in the past reads as "now".
    """
    if str(day_name).lower() == "daily":
        now2 = now or datetime.now()
        try:
            hh, mm = (int(x) for x in str(start_hhmm).split(":")[:2])
        except (TypeError, ValueError):
            return today
        if now2.date() == today and (now2.hour, now2.minute) >= (hh, mm):
            return today + timedelta(days=1)
        return today
    wd = _WD[day_name.lower()]
    delta = (wd - today.weekday()) % 7
    d = today + timedelta(days=delta)
    if delta == 0:
        now = now or datetime.now()
        try:
            hh, mm = (int(x) for x in str(start_hhmm).split(":")[:2])
        except (TypeError, ValueError):
            return d                      # unparseable start → keep old behaviour
        if now.date() == today and (now.hour, now.minute) >= (hh, mm):
            d += timedelta(days=7)        # today's slot has already started
    return d


def upcoming_windows(cfg, today, horizon_days=14, now=None):
    """List concrete window occurrences within the horizon, soonest first."""
    occ = []
    for w in cfg["windows"]:
        d = next_occurrence(w["day"], w["start"], today, now)
        step = 1 if str(w.get("day", "")).lower() == "daily" else 7
        bumps = range(0, horizon_days + 1, step) if step == 1 else (0, 7)
        for bump in bumps:  # daily: every day; weekly: this week + next
            dd = d + timedelta(days=bump)
            if (dd - today).days <= horizon_days:
                occ.append({**w, "date": dd.isoformat(),
                            "slot": f"{w['id']}:{dd.isoformat()}"})
    occ.sort(key=lambda x: (x["date"], x["start"]))
    return occ


def held_key(h):
    """Stable id for a held update: prefer PR number, else dep."""
    return f"pr{h['number']}" if h.get("number") else h.get("dep", "?")


# A plan in one of these states can never run again: `executed` is done,
# `superseded` was deliberately replaced by a newer plan, `reference` is
# deliberately outside the window system. Matching a held update against one is
# WORSE than finding nothing — it RESOLVES the update against a dead file, so
# the live plan is never seen and the "needs a plan" question stops being asked.
# Measured 2026-09-22 (F-9ec14462): held PR #212 (aqua:siderolabs/talos
# 1.13.10 -> 1.14.1) matched BOTH talos plans on the name key `talos`, and load
# order handed it talos-1.14.0 (superseded, target v1.14.0) over the live
# talos-1.14.1 (draft, the actual 1.14.1 plan). The bump was then filed STALE
# against a plan that will never run, and reported AMBIGUOUS every sweep, while
# the plan that will actually execute went unmentioned.
TERMINAL_PLAN_STATUSES = ("executed", "superseded", "reference")

# auto-update.py's G5 cooldown gate (`classify` -> gate "age"). A hold at this
# gate has already PASSED the type and policy gates: it is safe-lane work whose
# only impediment is a timer, and the maintenance-window agent merges it at
# Step 0 once the cooldown elapses. It needs no upgrade plan and no planner
# agent (F-50f5de70) — the gates are evaluated in order, so `age` is reached
# only by an update the policy has already cleared.
AGE_COOLDOWN_GATE = "age"

_FETCH_DECISIONS = object()   # "caller supplied nothing" — reconcile fetches


def reconcile(cfg, today, decisions=_FETCH_DECISIONS):
    held, held_error = get_held()
    coverage, coverage_error = get_coverage()
    plans = load_plans(cfg)
    validation_errors = validate_plans(cfg, plans)
    liveness = window_liveness_figures(cfg, today)
    sweep_liveness = sweep_cron_liveness_report()
    parity_errors, parity_verified = cron_parity(cfg)
    autonomy = load_autonomy_policy()
    exec_classes = []
    for p in plans:
        if p.get("status") in TERMINAL_PLAN_STATUSES:
            continue
        # effective_class = execution_class + SD-10 pre-approval + SD-11
        # (interruption-tolerant nightly); one function so the scheduler,
        # autonomy-record.py eligible and this report can never disagree.
        cls, why, pre, pre_why = effective_class(p, autonomy, today, cfg)
        _wk, _wk_why = weekend_class(p)
        exec_classes.append({"plan_id": p.get("plan_id"), "class": cls,
                             "weekend_attended": _wk and not pre, "weekend_why": _wk_why,
                             "reason": why, "window": p.get("window"),
                             # SD-10: runs in `preapproved_windows` with no GO
                             "preapproved": pre, "preapproval": pre_why})

    # 1) held updates lacking a fresh plan.
    # Matching via lib/plan_matching (PR number / normalized names / version
    # pair). The previous inline lookup keyed plans by PR and by the held dep's
    # IMAGE BASENAME — the talos plan (pr: null, component "Talos Linux" vs dep
    # ghcr.io/siderolabs/installer) missed both, was reported NEEDS A PLAN
    # every sweep, and got a redundant planner dispatched every cycle.
    # The candidate set EXCLUDES terminal plans (see TERMINAL_PLAN_STATUSES):
    # a dead file must not absorb a live held update. This narrows the MATCH
    # SET only — the files stay on disk, `retired_still_windowed` and the
    # orphan/validation passes below still read them — and a held update whose
    # only plan is terminal now surfaces as NEEDS A PLAN, which is the truth.
    matchable = [p for p in plans if p.get("status") not in TERMINAL_PLAN_STATUSES]
    needs_plan, stale, ambiguous, cooling = [], [], [], []
    for h in held:
        plan, others = match_held_to_plan(h, matchable)
        if others:
            ambiguous.append({"held": held_key(h),
                              "picked": plan.get("_path"),
                              "also_matched": [o.get("_path") for o in others]})
        if not plan:
            row = {"key": held_key(h), "dep": h.get("dep"),
                   "pr": h.get("number"), "cur": h.get("cur"),
                   "new": h.get("new"), "gate": h.get("gate"),
                   "reason": h.get("reason")}
            # An age-cooldown hold is WAITING ON A TIMER, not missing a plan
            # (F-50f5de70). Dispatching a planner for it burns an agent on work
            # the safe lane performs by itself, and files a plan nobody will
            # ever run. It is bucketed rather than dropped: the same gate also
            # holds an update whose age is UNKNOWN on both measures, which
            # clears only when a human looks — invisible is not the fix for
            # mis-labelled.
            if str(h.get("gate") or "").strip().lower() == AGE_COOLDOWN_GATE:
                cooling.append(row)
            else:
                needs_plan.append(row)
            continue
        # stale if the plan's target no longer covers the held bump. Version-
        # TOKEN comparison, not string equality: a prose target like
        # "talosVersion v1.13.9" is the same target as "v1.13.9".
        if plan.get("target") and h.get("new") and not target_covers(plan, h):
            stale.append({"plan": plan["_path"], "plan_target": plan.get("target"),
                          "now_target": h.get("new"), "component": plan.get("component")})
        # stale by age
        gen = plan.get("generated")
        if gen:
            try:
                age = (today - date.fromisoformat(str(gen))).days
                if age > cfg["planning"]["stale_after_days"] and plan.get("status") not in {"executed", "superseded"}:
                    stale.append({"plan": plan["_path"], "age_days": age,
                                  "component": plan.get("component"), "reason": "unused > stale_after_days"})
            except Exception:
                pass

    # plans whose PR is no longer held (merged elsewhere / closed) → superseded
    held_prs = {str(h.get("number")) for h in held}
    orphan = [p["_path"] for p in plans
              if p.get("pr") and str(p["pr"]) not in held_prs
              and p.get("status") not in {"executed", "superseded"}]

    # 2) window occupancy + warnings
    occ = upcoming_windows(cfg, today)
    win_by_slot = {w["slot"]: w for w in occ}
    # Capacity/over-time/interference are properties of the window ID (its
    # duration + risk budget), NOT of a specific dated occurrence. Keying those
    # checks on `occ` — which only spans horizon_days (14) — silently skipped
    # EVERY plan scheduled further out: media-naming-p3 at 240m in a 90m window
    # on a date 20 days away tripped nothing. A validation that quietly does not
    # run for two-thirds of the queue is the same silent-skip class as the ES
    # field bugs. Resolve the window def by id so the checks cover all plans.
    win_by_id = {w["id"]: w for w in cfg["windows"]}
    # The on-demand slot joins the per-slot checks (OVER-TIME against its
    # ceiling, REBOOT-IN-NONREBOOT, INTERFERENCE, RISK-CLASS STACKING) but NOT
    # the risk-load budget: an on-demand run is operator-chosen, attended and
    # strictly serial, so a capacity_risk it never declared must not invent an
    # OVER-CAPACITY warning. It is NOT added to `occ`/next_windows.
    _od = on_demand_slot(cfg)
    if _od and _od["id"] not in win_by_id:
        win_by_id[_od["id"]] = {**_od, "_on_demand": True}
    # A plan in a TERMINAL state (executed / superseded) is not schedulable
    # work — but it stays in this map if its file still carries a `window:`,
    # and then it inflates that slot's risk-load and time budget and lists as
    # though it were queued. Both live cases did exactly that:
    # superset-pg-decommission (executed 2026-09-05) held sat-attended:2026-09-05
    # and talos-1.13.9 (superseded) held sun-attended:2026-08-30, a slot whose
    # date had long passed. `unrun_plans` already exempts these two statuses
    # from the MISSED warning, but nothing kept them out of OCCUPANCY.
    # Excluding them silently would trade a false capacity signal for an
    # invisible file-hygiene miss, so the exclusion is paired with its own
    # warning below — the detector must not go blind to fix the symptom.
    retired = retired_still_windowed(plans)
    scheduled = {}
    for p in plans:
        slot = p.get("window")
        if slot and p.get("status") not in MISSED_EXEMPT_STATUSES:
            scheduled.setdefault(slot, []).append(p)

    warnings = []
    serialize_notes = []   # serial-window overlaps: run-order info, not warnings
    for p in retired:
        warnings.append(
            f"RETIRED PLAN STILL WINDOWED: {p.get('plan_id')} "
            f"(status {p.get('status')}) still names {p.get('window')} — "
            f"retire the file (plans/README.md: delete once executed)")
    for slot, ps in scheduled.items():
        w = win_by_slot.get(slot) or win_by_id.get(slot.split(":", 1)[0])
        # missed window (date in the past, plan neither ran nor was retired).
        # `superseded` is NOT a miss: the plan was deliberately replaced by a
        # newer one and will never run, so counting it warns forever about
        # work that no longer exists (talos-1.13.9, superseded by
        # talos-1.13.10, warned on sun-attended:2026-08-30 indefinitely).
        # Everything else that is not `executed` — including `blocked` — stays
        # a warning on purpose: those are open items, and narrowing this
        # predicate further would trade a false positive for a false negative.
        try:
            wdate = date.fromisoformat(slot.split(":", 1)[1])
            unrun = unrun_plans(ps)
            if wdate < today and unrun:
                if _od and slot.split(":", 1)[0] == _od["id"]:
                    # stamped for an on-demand run that did not execute them —
                    # the stamp is stale and home-operation tick will expire
                    # the GO; re-stamp or clear the window.
                    warnings.append(f"STALE ON-DEMAND stamp {slot}: {len(unrun)} "
                                    f"plan(s) stamped for a NOW run not executed — "
                                    f"re-run or clear their window")
                else:
                    warnings.append(f"MISSED window {slot}: {len(unrun)} plan(s) "
                                    f"not executed")
        except Exception:
            wdate = None
        if not w:
            continue
        load = sum(RISK_WEIGHT.get(p.get("risk", "medium"), 2) for p in ps)
        if not w.get("_on_demand") and load > w.get("capacity_risk", 4):
            warnings.append(f"OVER-CAPACITY {slot}: risk-load {load} > {w['capacity_risk']}")
        # TIME capacity — distinct from risk-load, and previously unchecked.
        # risk-load is a coarse "how much can go wrong" budget; it says nothing
        # about whether the work FITS. On 2026-08-15 four windows were silently
        # over-committed on time, including envoy-gateway-phase2 alone at 120m in
        # a 60m slot and the next morning's window at 120m in 90m. A plan that
        # cannot fit either overruns into the day or gets abandoned half-done,
        # which is worse than not starting it.
        mins = sum(int(p.get("est_duration_min") or 0) for p in ps)
        wmins = int(w.get("duration_min") or 0)
        if wmins and mins > wmins:
            warnings.append(
                f"OVER-TIME {slot}: est {mins}m of work in a {wmins}m window "
                f"(+{mins - wmins}m) — {', '.join(p.get('plan_id','?') for p in ps)}")
        elif wmins and mins > wmins * 0.9:
            warnings.append(
                f"TIGHT {slot}: est {mins}m of {wmins}m used — no slack for a "
                f"rollback if something goes wrong")
        if any(p.get("needs_reboot") for p in ps) and not w.get("allow_reboot"):
            warnings.append(f"REBOOT-IN-NONREBOOT {slot}: a needs_reboot plan is in a window with allow_reboot:false")
        # shallow interference flag (the window agent does the deep check)
        #
        # SERIAL windows (attended + on-demand) loosened 2026-12-14 (operator:
        # "not aggressive enough, the plans expire before execution"). The
        # window agent runs plans in an attended window ONE AT A TIME with
        # per-plan verification gates, so an overlap on a namespace or on a
        # shared surface such as `monitoring` (which most plans declare only
        # because their gates READ Prometheus) is an ORDERING matter, not a
        # reason to split the plans across weekends. Treating it as a blocker
        # left 11 vetted plans one per weekend into late January, past their
        # review life. In a serial window an overlap is therefore reported as a
        # SERIALIZE note (run order), and stays a blocking INTERFERENCE warning
        # only when the two plans touch the SAME object (`touches.resources`)
        # or both touch cluster-core infra (SHARED_INFRA_FLOOR: storage,
        # longhorn, cni, gateway, etcd, dns), where a second change on top of
        # the first muddies attribution cluster-wide. Unattended windows keep
        # the strict rule. conflicts_with / exclusive / RISK-CLASS STACKING /
        # capacity are unchanged and still bind every window.
        _iw, _sn = slot_interference(slot, ps, w)
        warnings.extend(_iw)
        serialize_notes.extend(_sn)

        # RISK-CLASS STACKING. The check above keys on shared namespaces/infra,
        # which cannot see the most dangerous collision there is: two
        # IRREVERSIBLE plans in one slot. The four database-engine majors in
        # flight on 2026-09-05 (paperclip-postgresql `ai`, superset-pg
        # `databases`, paperless-db `office`, authentik-pg `kube-system`) all
        # sit in DIFFERENT namespaces with empty `shared`, so they intersect on
        # nothing and the interference check stays silent — while stacking any
        # two of them means a window that cannot be rolled back if the second
        # one fails. Two planner agents independently warned about exactly this
        # in prose, and paperless-db-12.3.3.md already documents it, but no
        # check enforced it. Blast radius is set by reversibility, not by
        # namespace.
        irreversible = [p for p in ps
                        if p.get("rollback_class") in IRREVERSIBLE_ROLLBACK]
        if len(irreversible) > 1:
            ids = ", ".join(sorted(str(p.get("plan_id")) for p in irreversible))
            warnings.append(
                f"RISK-CLASS STACKING {slot}: {len(irreversible)} irreversible "
                f"plans in one slot ({ids}) — if the second fails there is no "
                f"rollback path for the window. Serialize across slots.")

    # DEAD CROSS-REFERENCES. A depends_on/conflicts_with naming a plan_id that does
    # not exist is silently UNENFORCED — the sequencer finds nothing to order against
    # and proceeds as if the constraint were satisfied. It reads as a guard while
    # being no guard at all, and it appears NATURALLY: retiring an executed plan (as
    # the transient-plan convention requires) orphans every reference to it.
    # Found 2026-08-15: app-template-5.0 still guarded against `talos-v1.13.7`, long
    # since executed and deleted — so the rule stopping a mass workload churn from
    # landing on top of node drains had quietly stopped applying.
    # Same shape as the rest of this month's audit fixes: an unresolvable reference
    # scored as a satisfied one. See docs/sops/audit-script-correctness.md.
    known_ids = {p.get("plan_id") for p in plans if p.get("plan_id")}
    for p in plans:
        for key in ("depends_on", "conflicts_with"):
            refs = p.get(key) or []
            if isinstance(refs, str):
                refs = [refs]
            for r in refs:
                if not isinstance(r, str) or not r.strip():
                    continue
                if r.strip() not in known_ids:
                    warnings.append(
                        f"DEAD-REF {p.get('plan_id')}: {key} -> '{r.strip()}' names no "
                        f"existing plan — this guard is NOT enforced")

    # plans stuck waiting for an operator go/no-go — routed to OpenClaw home-operation
    # (keyed on plan_id), which owns the reminder cadence until answered.
    #
    # A plan the operator has ALREADY approved is NOT awaiting a go/no-go: it
    # keeps `status: awaiting-go` until the window agent executes it, because
    # the GO is the recorded home-operation decision and NEVER a status value
    # (see the VALID_STATUSES note). Status alone cannot tell the two apart, so
    # every sweep re-asked for a decision already given (F-0c639ada). Do NOT be
    # misled by nextcloud-34.0.4, which is also approved yet correctly absent
    # here: that is an accident of ITS lifecycle status (`vetted`), not evidence
    # that status encodes approval — approval has to be asked for, keyed on
    # plan_id, against the ledger that holds it.
    #
    # `decisions` is injectable so this stays testable without a cluster.
    # None = NOT READABLE, which must never read as "nobody has decided" (see
    # answered_plan_ids). Asked for only when there is something to cross-check:
    # this is a kubectl exec, and with no awaiting-go plan it cannot change any
    # output.
    if decisions is _FETCH_DECISIONS:
        decisions = (fetch_recorded_decisions()
                     if any(p.get("status") == "awaiting-go" for p in plans)
                     else [])
    answered = answered_plan_ids(decisions)
    approved_pending_exec = sorted(
        str(p.get("plan_id")) for p in plans
        if p.get("status") == "awaiting-go" and str(p.get("plan_id")) in answered)
    awaiting_go = [{"plan_id": p.get("plan_id"), "plan": p["_path"],
                    "component": p.get("component"), "target": p.get("target"),
                    "window": p.get("window")}
                   for p in plans if p.get("status") == "awaiting-go"
                   and str(p.get("plan_id")) not in answered]
    # Keys that must stay OPEN in OpenClaw's home-operation store, for the
    # sweep's `reconcile` call. This is EVERY non-terminal plan — not just
    # awaiting-go. Critically it includes SCHEDULED plans whose decision is
    # approved-and-pending-execution (e.g. an approved Talos upgrade queued for
    # its reboot window): reconcile must NOT auto-close those before the window
    # agent executes + resolves them, or the approval is lost. Only
    # executed/superseded plans drop out of the set (and get auto-closed).
    open_issue_keys = [p.get("plan_id") for p in plans
                       if p.get("plan_id") and p.get("status") not in ("executed", "superseded")]

    return {
        "today": today.isoformat(),
        "held_count": len(held),
        # non-None => held_count is NOT a fact; render it as unknown
        "held_error": held_error,
        "needs_plan": needs_plan,
        # coverage.py — the SOURCE OF TRUTH for "needs a plan" (see get_coverage)
        "coverage_error": coverage_error,
        "coverage_needs_plan": (coverage or {}).get("needs_plan") or [],
        "needs_plan_groups": (coverage or {}).get("needs_plan_groups") or [],
        "planner_dispatch": [g for g in (coverage or {}).get("needs_plan_groups") or []
                             if g.get("dispatch")],
        # True only when BOTH readers answered and neither found a gap — the
        # sole condition under which the all-clear may be printed
        "all_planned": (coverage_error is None and held_error is None
                        and not needs_plan
                        and not [g for g in (coverage or {}).get("needs_plan_groups") or []
                                 if g.get("dispatch")]),
        # held only by the release-age cooldown: no plan, no planner dispatch
        "age_cooldown": cooling,
        "ambiguous_matches": ambiguous,
        "validation_errors": validation_errors,
        # the full liveness report: missing/stuck/verified plus the figures
        # (window_runs_missing_count, lookback) a PrometheusRule will read
        "window_liveness": dict(liveness),
        # the same assertion over the 48h sweep cron: grid points in the
        # lookback with no trigger='cron' sweep_cycles row (F-8eea4d9e)
        "sweep_cron_liveness": dict(sweep_liveness),
        "cron_parity": {"errors": parity_errors, "verified": parity_verified},
        "execution_classes": exec_classes,   # ENFORCED since P2.1b (a39d8766)
        # SD-10 (item D): plan ids pre-approved for the windows below — the
        # window agent runs these without an operator GO (premises at runtime)
        "preapproved_low_risk": [e["plan_id"] for e in exec_classes if e.get("preapproved")],
        "preapproved_windows": preapproved_windows(autonomy),
        "stale": stale,
        "orphan_plans": orphan,
        "awaiting_go": awaiting_go,
        # awaiting-go plans the operator ALREADY approved (decision recorded,
        # execution pending) — suppressed from awaiting_go, surfaced here so
        # the suppression is legible instead of silent.
        "approved_pending_exec": approved_pending_exec,
        # False => the decision ledger could NOT be read, so awaiting_go is
        # un-cross-checked and may re-ask an answered question.
        "decisions_readable": decisions is not None,
        "open_issue_keys": open_issue_keys,
        "next_windows": occ[:6],
        "scheduled": {k: [p.get("plan_id") for p in v] for k, v in scheduled.items()},
        "retired_windowed": [{"plan_id": p.get("plan_id"), "status": p.get("status"),
                              "window": p.get("window")} for p in retired],
        "warnings": warnings,
        "serialize_notes": serialize_notes,
        # plan-refine.py flagged these (`needs_replan:`): they are NOT
        # pre-approved and wait for a planner (sweep rule 2b / window Step 0b).
        "needs_replan": [{"plan_id": p.get("plan_id"), "status": p.get("status"),
                          "reason": str(p.get("needs_replan"))[:200]}
                         for p in plans
                         if p.get("needs_replan") and p.get("status") not in TERMINAL_PLAN_STATUSES],
        "plan_status": {s: sum(1 for p in plans if p.get("status") == s)
                        for s in ["draft", "vetted", "scheduled", "awaiting-go", "executed", "blocked", "superseded"]},
    }


def human(r, cfg):
    held_txt = (f"{r['held_count']} held update(s)" if not r.get("held_error")
                else "held updates UNKNOWN ⚠")
    L = [f"== maintenance schedule · {r['today']} · {held_txt} =="]
    if r.get("held_error"):
        L.append(f"!! held-update lookup failed — count is NOT zero, it is unknown: {r['held_error']}")
    nxt = r["next_windows"][0] if r["next_windows"] else None
    if nxt:
        L.append(f"next window: {nxt['slot']} {nxt['start']} {cfg['timezone']} "
                 f"({nxt['duration_min']}m, cap {nxt['capacity_risk']}, reboot={'yes' if nxt.get('allow_reboot') else 'no'})")
    cooling = r.get("age_cooldown") or []
    if r.get("coverage_error"):
        L.append(f"\n!! coverage unavailable — needs-a-plan is UNKNOWN, NOT zero: "
                 f"{r['coverage_error']}")
    dispatch = r.get("planner_dispatch") or []
    if dispatch:
        L.append(f"\nNEEDS A PLAN — {len(dispatch)} planner target(s) from coverage.py "
                 f"({len(r.get('coverage_needs_plan') or [])} row(s)); one upgrade-planner-agent "
                 f"per group, security first, max 5/sweep:")
        for g in dispatch:
            sec = " 🔒security" if g.get("security_driven") else ""
            names = ", ".join(str(m.get("component")) for m in g.get("members") or [])
            L.append(f"  • {g['group_id']} [{g.get('group_kind')}, {g.get('size')}]{sec} — {names[:90]}")
    if r["needs_plan"]:
        L.append(f"\nNEEDS A PLAN (held Renovate PRs, {len(r['needs_plan'])}):")
        for n in r["needs_plan"]:
            L.append(f"  • {n['dep']} {n['cur']}→{n['new']} (PR #{n['pr']}, held:{n['gate']}) — {n['reason'][:80]}")
    if r.get("all_planned"):
        L.append("\nevery update that needs a plan has one ✅ (coverage.py + held PRs)")
    elif not (dispatch or r["needs_plan"]):
        L.append("\nneeds-a-plan UNCONFIRMED ⚠ — a reader failed or was skipped (see !! above); "
                 "this is not an all-clear")
    if cooling:
        L.append(f"\nCOOLING OFF ({len(cooling)}) — held ONLY by the release-age gate; "
                 f"no plan and no planner needed, the next window merges them once "
                 f"the timer elapses:")
        for c in cooling:
            L.append(f"  • {c['dep']} {c['cur']}→{c['new']} (PR #{c['pr']}) — "
                     f"{(c['reason'] or '')[:80]}")
    ec = r.get("execution_classes") or []
    if ec:
        L.append("\nexecution classes (ENFORCED — window agent executes AUTO-* only, P2.1b):")
        for e in ec:
            tag = ((" [SD-11 interruption-tolerant]" if str(e.get("reason", "")).startswith("SD-11")
                    else " [SD-10 pre-approved]") if e.get("preapproved") else "")
            L.append(f"  {e['class']:<18} {e['plan_id']:<34} {e['reason']}{tag}")
    cp = r.get("cron_parity") or {}
    if not cp.get("verified", True):
        L.append("\n⚠️  cron↔YAML parity NOT VERIFIED (cron list unreadable) — the schedule's executor is unconfirmed")
    elif cp.get("errors"):
        L.append(f"\n❌ CRON↔YAML PARITY FAILURES ({len(cp['errors'])}):")
        for e in cp["errors"]:
            L.append(f"  ! {e}")
    wl = r.get("window_liveness") or {}
    if not wl.get("verified", True):
        L.append("\n⚠️  window liveness NOT VERIFIED (no DB access) — absence of findings here is not evidence the windows ran")
    elif wl.get("missing"):
        stuck = set(wl.get("stuck") or [])
        L.append(f"\n❌ WINDOWS DECLARED BUT NEVER RAN ({len(wl['missing'])}) — the schedule is fictional for these slots:")
        for m in wl["missing"]:
            if m in stuck:
                L.append(f"  ! {m} — opened (running) but never finalized; the run died mid-window")
            else:
                L.append(f"  ! {m} — no window_runs row; check the OpenClaw cron and the window agent")
    if wl.get("verified", True) and wl.get("stuck"):
        L.append(f"\n❌ WINDOW RUNS STUCK OPEN ({len(wl['stuck'])}) — started, never finalized past duration+{WINDOW_STUCK_GRACE_MIN}m grace:")
        for s in wl["stuck"]:
            L.append(f"  ! {s} — window-run-record.py --finalize with the real outcome (aborted if unknown)")
    # The FIGURE, printed on every verified run — including at 0 — so a reader
    # (and a future exporter) always sees the number AND the caveat that
    # makes it honest: it is a rolling lookback, so a gap ages out of it
    # silently (F-2dabaddb). Not printed when unverified: no ledger, no figure.
    if wl.get("verified") and wl.get("window_runs_missing_count") is not None:
        L.append(f"\nwindow_runs_missing_count {wl['window_runs_missing_count']} "
                 f"(stuck {wl.get('window_runs_stuck_count', 0)}; "
                 f"waived {wl.get('window_runs_waived_count') or 0}"
                 f"{' ' + str(wl['waived']) if wl.get('waived') else ''} — waived = deliberately "
                 f"not run, NOT counted as run; "
                 f"{wl.get('lookback_days')}-day lookback from {wl.get('lookback_floor')} — "
                 f"a miss older than that has AGED OUT of this figure; "
                 f"expose it with --liveness-metrics for a PrometheusRule)")
    # The 48h sweep cron, same shape (F-8eea4d9e / F-0ad5ad13): a cron that
    # reported ok is DELIVERY; a trigger='cron' cycle row is completion.
    sl = r.get("sweep_cron_liveness")
    if isinstance(sl, dict) and sl:
        if not sl.get("verified", True):
            L.append("\n⚠️  sweep-cron liveness NOT VERIFIED (no DB access) — absence of findings "
                     "here is not evidence the 48h sweep cron produced its cycles")
        else:
            if sl.get("no_cron_cycle_in_window"):
                L.append(f"\n❌ NO trigger=cron SWEEP CYCLE in the last "
                         f"{sl.get('lookback_days')} days (+2 cadences read for an anchor) "
                         f"— every one of the {sl.get('missing_count')} expected 48h "
                         f"occurrences is unaccounted for; the cron reports ok on "
                         f"delivery, so its status cannot tell you this")
            elif sl.get("missing"):
                L.append(f"\n❌ SWEEP CRON OCCURRENCES WITHOUT A CYCLE ({sl['missing_count']}) "
                         f"— the cron typed its prompt and exited ok, no sweep ran "
                         f"(delivery is not completion):")
                for m in sl["missing"]:
                    cov = m.get("covered_by_other_trigger") or []
                    note = (f" — a non-cron cycle sits inside this occurrence ({', '.join(cov)}): "
                            f"an operator stand-in, or a cron run that lost its trigger "
                            f"label (F-74fcc1c3)" if cov else
                            " — nothing ran in its place; the cluster went unaudited")
                    L.append(f"  ! expected {m['expected']}{note}")
            L.append(f"\nsweep_cron_missing_count {sl.get('missing_count')} "
                     f"(newest cron cycle {sl.get('newest_cron_at')}, "
                     f"{sl.get('newest_cron_age_hours')}h ago; "
                     f"{sl.get('lookback_days')}-day lookback from {sl.get('lookback_floor')} — "
                     f"a miss older than that has AGED OUT; --liveness-metrics exposes it)")
    if r.get("validation_errors"):
        L.append(f"\n❌ PLAN FRONTMATTER ERRORS ({len(r['validation_errors'])}) — fix before these plans can be trusted:")
        for e in r["validation_errors"]:
            L.append(f"  ! {e}")
    if r.get("ambiguous_matches"):
        L.append(f"\n⚠️  AMBIGUOUS plan matches ({len(r['ambiguous_matches'])}) — one held update matched several plans; picked the first, verify:")
        for a in r["ambiguous_matches"]:
            L.append(f"  • {a['held']}: picked {a['picked']}, also matched {a['also_matched']}")
    if r["stale"]:
        L.append(f"\nSTALE plans ({len(r['stale'])}) — re-investigate:")
        for s in r["stale"]:
            L.append(f"  • {s.get('component')}: {s}")
    if r["orphan_plans"]:
        L.append(f"\nORPHAN plans (PR no longer held) → mark superseded/delete: {r['orphan_plans']}")
    if r.get("awaiting_go"):
        L.append(f"\n🔔 AWAITING YOUR GO/NO-GO ({len(r['awaiting_go'])}) — re-remind the operator:")
        for a in r["awaiting_go"]:
            L.append(f"  • {a['component']} → {a['target']} (window {a.get('window')}) [{a['plan']}]")
        if not r.get("decisions_readable", True):
            L.append("  (decision ledger UNREADABLE — this list is NOT cross-checked "
                     "against recorded approvals; some of these may already be answered)")
    if r.get("approved_pending_exec"):
        L.append(f"\nGO ALREADY GIVEN ({len(r['approved_pending_exec'])}) — approved, "
                 f"waiting for their window; not re-asked: "
                 f"{', '.join(r['approved_pending_exec'])}")
    if r["scheduled"]:
        L.append("\nscheduled:")
        for slot, ids in r["scheduled"].items():
            L.append(f"  {slot}: {ids}")
    if r.get("serialize_notes"):
        L.append("\nrun order (serial windows, not warnings):")
        for n in r["serialize_notes"]:
            L.append(f"  · {n}")
    if r["warnings"]:
        L.append("\n⚠️  WARNINGS:")
        for w in r["warnings"]:
            L.append(f"  ! {w}")
    L.append(f"\nplan status: {r['plan_status']}")
    return "\n".join(L)




_VER_RE = re.compile(r'\bv?\d+\.\d+(?:\.\d+)?\b')


def already_done_suspects(cfg) -> list:
    """Plans whose TARGET version already appears pinned in the manifests.

    A plan can outlive its own work. flux-stack-v0.57 sat `scheduled` holding an
    operator-present, reboot-capable window for an upgrade that had executed
    eight days earlier — its file was simply never retired. Nothing surfaced it;
    it was found by accident during a manual vetting pass.

    This is a HEURISTIC, deliberately worded as "verify", not "stale": it greps
    the repo for the plan's target version. False positives are expected (a
    version string can appear in a comment). The point is to make the question
    get asked every run instead of never.

    STAGE-AWARENESS matters and is why this skips plans with unmet depends_on.
    A staged plan's `current:` describes its PREDECESSOR's end state, not today
    — grafana-chart-12 legitimately says "chart 11.6.1" while 10.5.15 is live.
    Comparing those against the cluster manufactures a false stale signal, which
    would be worse than no check at all.
    """
    plans = load_plans(cfg)
    done = {p.get("plan_id") for p in plans if p.get("status") == "executed"}
    out = []
    for pl in plans:
        if pl.get("status") in ("executed", "superseded"):
            continue
        deps = pl.get("depends_on") or []
        if isinstance(deps, str):
            deps = [deps]
        if any(d and d not in done for d in deps):
            continue  # staged: its `current` describes a future state
        tgt = str(pl.get("target") or "")
        vers = _VER_RE.findall(tgt)
        if not vers:
            continue
        # Scope the search to THIS component's own manifests. Searching the whole
        # repo matched `8.10.0` from an unrelated redis and `17.11` from another
        # postgres — 8 suspects, nearly all noise. A check that cries wolf gets
        # ignored, which is worse than no check.
        comp = str(pl.get("component") or "")
        if not comp:
            continue
        # Resolve the component to files by PATH SUBSTRING anywhere under
        # kubernetes/, not just kubernetes/apps/*/<component>/. That narrower
        # form looked right and was inert: `flux-stack` has no app directory
        # (flux lives in kubernetes/flux/ and apps/flux-system/), so the one
        # real already-done case this check exists for did not fire. Caught only
        # by re-injecting that plan as a ground-truth test.
        stem = comp.replace("-stack", "").replace("-", "")
        dirs = {f for f in pathlib.Path("kubernetes").rglob("*.yaml")
                if comp in str(f) or (len(stem) > 3 and stem in str(f).replace("-", ""))}
        if not dirs:
            continue
        blob = ""
        for f in dirs:
            try:
                blob += f.read_text()
            except Exception:
                pass
        hit = [v for v in vers if v in blob]
        if hit and len(hit) == len(vers):
            out.append((pl.get("plan_id"), tgt[:56], hit[:3]))
    return out

# ---------------------------------------------------------------------------
# Frontmatter invariants (P0.4). These exist because contradictions were being
# FILED, not caught: five plans carried `status: scheduled` with
# `window: null` (a plan that believes it is scheduled but names no slot is
# exactly how work silently never runs), one plan's depends_on named a plan
# file that has never existed (a guard that could not guard), and nothing
# checked that a window id in a plan corresponds to a window that exists.
# ---------------------------------------------------------------------------

_WINDOW_REF = __import__("re").compile(r"^([a-z0-9-]+):(\d{4}-\d{2}-\d{2})$")

# `reference` is the new legal status for plans deliberately OUTSIDE the
# window system (break-glass contingencies, attended projects). Named exactly
# what open_queue's tier already called them.
# `approved` was removed (P4.0.4): no loader ever read it — a plan could sit
# in `approved` forever, seen by neither the awaiting-go reminder path nor the
# window agent's Step 1 candidate set. The GO state is `awaiting-go` + a
# recorded home-operation decision, never a status value.
VALID_STATUSES = {
    "draft", "vetted", "scheduled", "awaiting-go", "awaiting-soak",
    "blocked", "executed", "superseded", "reference",
}


def validate_plans(cfg, plans=None) -> list[str]:
    """Machine-checkable frontmatter invariants. Returns error strings."""
    import datetime as _dt
    plans = plans if plans is not None else load_plans(cfg)
    win = {w["id"]: w for w in cfg.get("windows", [])}
    od = on_demand_slot(cfg)
    ids = {p.get("plan_id") for p in plans}
    # A file the loader could not parse is a validation ERROR, not an absence
    # (F-6a398b8b). It comes first: every other invariant below is about plans
    # that exist, and "all invariants hold" must never be printed over a file
    # nobody could read.
    errs = [f"UNREADABLE plan file — {e}" for e in PLAN_LOAD_ERRORS]
    voice_triggers = load_voice_triggers()
    # The on-demand id sharing a scheduled window's id would make every ref to
    # that id ambiguous (weekday-checked or not? cron-driven or not?).
    if od and od["id"] in win:
        errs.append(f"maintenance-windows.yaml: on_demand id {od['id']!r} collides "
                    f"with a scheduled window id — on-demand refs would be ambiguous")
    for pl in plans:
        pid = pl.get("plan_id") or pl.get("_path")
        st = str(pl.get("status") or "").strip()
        w = pl.get("window")
        if st and st not in VALID_STATUSES:
            errs.append(f"{pid}: unknown status {st!r}")
        # SD-10: a malformed `review:` silently never pre-approves — say so.
        if pl.get("review") is not None and parse_review(pl.get("review")) is None:
            errs.append(f"{pid}: review {pl.get('review')!r} is not <verdict>@<YYYY-MM-DD> "
                        f"(e.g. ready-for-go@2026-09-27)")
        # plan-refine extension fields must be coherent or they silently mean nothing
        for _f in ("review_refined", "review_refined_base"):
            if pl.get(_f) is not None:
                try:
                    _dt.date.fromisoformat(str(pl.get(_f)))
                except ValueError:
                    errs.append(f"{pid}: {_f} {pl.get(_f)!r} is not YYYY-MM-DD")
        if pl.get("review_refined") is not None and parse_review(pl.get("review")) is None:
            errs.append(f"{pid}: review_refined without a recorded `review:` — "
                        f"only a reviewer's verdict marks a plan ready-for-go")
        # a plan that claims a slot must name a real, dated, weekday-consistent one
        if st in ("scheduled", "awaiting-go"):
            if not w:
                errs.append(f"{pid}: status:{st} but window is null — "
                            f"a slotless '{st}' plan silently never runs "
                            f"(use status: reference if it is deliberately unwindowed)")
            else:
                m = _WINDOW_REF.match(str(w))
                if not m:
                    errs.append(f"{pid}: window {w!r} is not <window-id>:<YYYY-MM-DD>")
                elif od and m.group(1) == od["id"] and m.group(1) not in win:
                    # ON-DEMAND ref (`now:<date>`): no weekday — the slot has no
                    # schedule — but the plan must still fit the on-demand
                    # ceiling, and a reboot-bearing plan may not be stamped for
                    # it (node rolls keep the reboot-capable Sunday window and
                    # its sized rollback budget).
                    try:
                        _dt.date.fromisoformat(m.group(2))
                    except ValueError:
                        errs.append(f"{pid}: window {w} carries an invalid date")
                    dur = pl.get("est_duration_min")
                    ceiling = int(od.get("duration_min") or 0)
                    if isinstance(dur, (int, float)) and ceiling and dur > ceiling:
                        errs.append(f"{pid}: est_duration_min {dur} can never fit "
                                    f"the on-demand {od['id']} ceiling ({ceiling}m)")
                    if pl.get("needs_reboot") and not od.get("allow_reboot"):
                        errs.append(f"{pid}: needs_reboot plan may not carry an "
                                    f"on-demand window ({w}) — on_demand.allow_reboot "
                                    f"is false; reboot plans run in a reboot-capable "
                                    f"scheduled window")
                elif m.group(1) not in win:
                    errs.append(f"{pid}: window id {m.group(1)!r} not declared in "
                                f"maintenance-windows.yaml — plans scheduled into "
                                f"nonexistent windows are how the sat-early backlog happened")
                else:
                    wd = _dt.date.fromisoformat(m.group(2)).strftime("%A").lower()
                    if win[m.group(1)]["day"] != "daily" and wd != win[m.group(1)]["day"]:
                        errs.append(f"{pid}: window {w} dates a {wd}, but "
                                    f"{m.group(1)} runs on {win[m.group(1)]['day']}")
                    dur = pl.get("est_duration_min")
                    if isinstance(dur, (int, float)) and dur > win[m.group(1)]["duration_min"]:
                        errs.append(f"{pid}: est_duration_min {dur} can never fit "
                                    f"{m.group(1)} ({win[m.group(1)]['duration_min']}m)")
        # reference plans must NOT name a window — that is the other half of the contract
        if st == "reference" and w:
            errs.append(f"{pid}: status:reference must not carry a window ({w})")
        if "auto_execute" in pl:
            errs.append(f"{pid}: auto_execute is RETIRED (P2.1b) — declare "
                        f"capability_change/rollback_class and let the policy derive the class")
        # autonomy facts (P2.1): free-form values here would silently derive
        # HUMAN-GATED forever (fail-safe eats typos), so malformed = error.
        rc = pl.get("rollback_class")
        if rc is not None and rc not in ("git-revert", "backup-restore", "one-way"):
            errs.append(f"{pid}: rollback_class {rc!r} not in git-revert|backup-restore|one-way")
        cc = pl.get("capability_change")
        if cc is not None and not isinstance(cc, bool):
            errs.append(f"{pid}: capability_change must be a bare boolean, got {cc!r}")
        # F-a0d0edb4 (ops-retro 2026-W40): the derivation reads an ABSENT fact
        # as "not false" and routes the plan to HUMAN-GATED -- fail-safe, but
        # silent: the plan looks like a capability change when nobody decided
        # that. Every plan that can still run (i.e. not executed/superseded)
        # must therefore DECLARE both facts; the reviewer checks the value.
        if st not in ("executed", "superseded"):
            for fact in ("capability_change", "rollback_class"):
                if fact not in pl or pl.get(fact) is None:
                    errs.append(f"{pid}: {fact} is not declared -- declare it explicitly "
                                f"(capability_change: true|false, rollback_class: "
                                f"git-revert|backup-restore|one-way); an absent fact "
                                f"silently derives HUMAN-GATED and blocks SD-10")
        # HA voice-link step (owner decision 2026-12-12): every live plan that
        # restarts Home Assistant must carry it (see voice_step_missing()).
        for _f in ("post_apply_gates", "restarts"):
            if pl.get(_f) is not None and not isinstance(pl.get(_f), list):
                errs.append(f"{pid}: {_f} must be a list, got {pl.get(_f)!r}")
        if st not in TERMINAL_PLAN_STATUSES:
            for m in voice_step_missing(pl, voice_triggers):
                errs.append(f"{pid}: {m} (docs/sops/home-assistant-updates.md, voice-link step)")
        ao = pl.get("autonomy_override")
        if ao is not None and ao != "human-gated":
            errs.append(f"{pid}: autonomy_override may only RESTRICT (only legal value: human-gated)")
        # `exclusive: true` — the plan must have its dated slot to itself
        # (F-48a45acf; enforced by window-scheduler.py's sixth guard). A
        # non-boolean would be read as false by the scheduler's strict
        # `is True` test, silently dropping the plan's hardest constraint —
        # so the type is an error here, same as capability_change.
        ex = pl.get("exclusive")
        if ex is not None and not isinstance(ex, bool):
            errs.append(f"{pid}: exclusive must be a bare boolean, got {ex!r}")
        # finding_refs bind a plan to the sweep findings it answers — the
        # plan-or-page pass (finding-triage.py) joins on them, so a malformed
        # ref silently un-plans a finding. Format-checked here.
        for ref in (pl.get("finding_refs") or []):
            if not __import__("re").fullmatch(r"F-[0-9a-f]{8}", str(ref)):
                errs.append(f"{pid}: finding_refs entry {ref!r} is not F-xxxxxxxx")
        # dependency refs must resolve. DEAD-REF is an ERROR, not a warning:
        # a guard pointing at nothing enforces nothing.
        for field in ("depends_on", "conflicts_with"):
            for ref in (pl.get(field) or []):
                if ref not in ids:
                    errs.append(f"{pid}: {field} -> {ref!r} names no existing plan "
                                f"— this guard is not enforced; resolve or delete "
                                f"the ref with a dated comment")
    # Cross-plan: an `exclusive: true` plan sharing a dated slot with any other
    # LIVE plan. The scheduler's guard only governs placements IT makes; a
    # `window:` written by hand (or by run-now.py stamp) never passes through
    # it, so the invariant has to be asserted over the files as they are.
    # Terminal plans still carrying a window are retired_still_windowed()'s
    # finding, not occupancy — they do not count as sharing.
    errs.extend(exclusive_slot_violations(plans))
    return errs


def exclusive_slot_violations(plans) -> list[str]:
    """Pure: error strings for every exclusive plan whose dated slot holds
    another live plan (F-48a45acf). One line per exclusive plan, naming the
    others, so the fix (move one of them) is legible from the message."""
    by_slot: dict = {}
    for pl in plans:
        w = pl.get("window")
        st = str(pl.get("status") or "").strip()
        if w and st not in TERMINAL_PLAN_STATUSES:
            by_slot.setdefault(str(w), []).append(pl)
    out = []
    for slot, group in sorted(by_slot.items()):
        if len(group) < 2:
            continue
        for p in group:
            if p.get("exclusive") is not True:
                continue
            others = sorted(str(q.get("plan_id")) for q in group if q is not p)
            out.append(f"{p.get('plan_id')}: exclusive: true but shares window {slot} "
                       f"with {', '.join(others)} — an exclusive plan's slot must hold "
                       f"nothing else; move one of them (a hand-written window: "
                       f"bypasses window-scheduler.py's guard)")
    return out


# ---------------------------------------------------------------------------
# Window liveness (P1.3). Asserts every dated slot the YAML declares actually
# RAN, using the window_runs rows the window agent writes at close-out.
# Four of seven declared windows had no driving cron for weeks and nothing
# could notice: the only artifact of a window was its commits, so an idle
# window that ran and a window that never ran were indistinguishable.
# ---------------------------------------------------------------------------

# Occurrences before this date predate the window_runs mechanism and are not
# asserted — otherwise the check would fire for all of history on day one.
WINDOW_LIVENESS_EPOCH = date(2026, 8, 27)

# How far back the liveness assertion looks. THIS IS A ROLLING WINDOW, NOT A
# LEDGER: a missed occurrence older than this ages out of `missing` (and of
# window_runs_missing_count) silently — nothing carries it forward. The figure
# therefore answers "did anything go missing THIS week", never "has anything
# ever gone missing". A consumer that needs the latter has to observe the
# figure continuously (a PrometheusRule over the exposed gauge), which is why
# liveness_metrics_text() exposes the lookback alongside the count.
WINDOW_LIVENESS_LOOKBACK_DAYS = 7


def expected_slots(cfg, today, lookback_days=WINDOW_LIVENESS_LOOKBACK_DAYS):
    """Every (slot, date) the YAML says should have run: fully-past days only
    (today's window may legitimately not have fired yet), since the epoch.

    Reads `windows:` ONLY. The `on_demand:` slot is never expected: it has no
    schedule, so an on-demand run can be used or not, never "missed" — a `now`
    window_runs row is simply an extra completed row nothing asserts on."""
    days = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}
    out = []
    for w in cfg.get("windows", []):
        day = str(w.get("day", "")).lower()
        wd = days.get(day)
        if wd is None and day != "daily":
            continue
        for back in range(1, lookback_days + 1):
            d = today - timedelta(days=back)
            if (day == "daily" or d.weekday() == wd) and d >= WINDOW_LIVENESS_EPOCH:
                out.append((w["id"], d.isoformat()))
    return sorted(out)


# Rollback classes with no cheap undo. `git-revert` is reversible by design;
# these are not — once the data directory is migrated or the dump is restored
# over, getting back costs a restore from backup, not a commit.
IRREVERSIBLE_ROLLBACK = ("one-way", "backup-restore")


# A plan in one of these states is NOT a missed occurrence: `executed` ran,
# and `superseded` was deliberately replaced by a newer plan and will never
# run — counting it warns forever about work that no longer exists.
# Everything else (scheduled/draft/awaiting-go/vetted/blocked) IS a real miss.
MISSED_EXEMPT_STATUSES = ("executed", "superseded")


def unrun_plans(plans):
    """Pure logic: the plans at a past slot that genuinely did not run."""
    return [p for p in plans
            if p.get("status") not in MISSED_EXEMPT_STATUSES]


def retired_still_windowed(plans):
    """Pure logic: plans in a terminal state that STILL name a window.

    Their work is done or abandoned, so they must not consume window
    occupancy — but the stale `window:` is itself the finding (the file was
    never retired), so this is reported rather than silently dropped."""
    return [p for p in plans
            if p.get("window") and p.get("status") in MISSED_EXEMPT_STATUSES]


def missing_window_runs(expected, run_rows, covered=(), waived=()):
    """Pure logic, DB-free: expected (slot,date) pairs minus recorded ones.

    covered: extra (slot,date) pairs that count as run although no row for
    that slot exists — see nightly_covered_by_on_demand() and
    attended_absorbed_by_on_demand().
    waived: (slot,date) pairs the operator deliberately declared NOT to run —
    see waived_slots(). They leave the missing list but are NOT run: they are
    reported separately (window_runs_waived_count), never as coverage."""
    have = {(str(s), str(d)) for s, d in run_rows}
    have |= {(str(s), str(d)) for s, d in covered}
    skip = {(str(s), str(d)) for s, d in waived}
    return [f"{s}:{d}" for s, d in expected
            if (s, d) not in have and (s, d) not in skip]


# Operator decision 2026-09-26: a same-day on-demand run covers that day's
# NIGHTLY. The nightly's job is Step 0 (safe updates land every night), and a
# NOW / ad-hoc run runs Step 0 first by contract (maintenance-window-agent
# "On-demand NOW runs" item 2), so on a day the console spent in an attended
# run the nightly's work DID happen — the old check paged "missed" for it.
# Scope, deliberately narrow:
#   * only the `nightly` slot is covered — sat-attended / sun-attended carry
#     attended plan capacity (and Sunday the reboot allowance) an on-demand run
#     does not substitute for;
#   * the covering row is slot `now` (the on_demand id) OR trigger `ad-hoc`,
#     in a slot other than nightly itself (a nightly row is already direct);
#   * it must be TERMINAL and not `aborted`: an OPEN row is "started", not
#     "ran" (same reason completed_run_rows excludes it), and an aborted run
#     cannot be shown to have finished Step 0. window_runs has no Step 0 flag,
#     so "completed and not aborted" is the ledger's proof that Step 0 ran —
#     the agent opens the row, then runs Step 0 before anything else;
#   * the date is the Europe/Berlin calendar date of started_at (the operator's
#     day). run_date is stamped from the UTC clock, so a NOW run opened at
#     00:30 Berlin carries yesterday's run_date but covers today's nightly.
NIGHTLY_SLOT = "nightly"
COVERING_TRIGGER = "ad-hoc"
WAIVED_OUTCOME = "waived"
NON_COVERING_OUTCOMES = ("aborted", WAIVED_OUTCOME)


def _berlin_date(ts):
    from zoneinfo import ZoneInfo
    return _as_utc(ts).astimezone(ZoneInfo("Europe/Berlin")).date().isoformat()


def nightly_covered_by_on_demand(run_rows, on_demand_id="now",
                                 nightly_slot=NIGHTLY_SLOT):
    """Pure, DB-free: {(nightly_slot, berlin_date)} for every completed,
    non-aborted `now`/ad-hoc row. row: (slot, run_date, started_at,
    finished_at, outcome[, trigger]) — a row without a trigger column is
    judged by its slot alone. A row whose started_at is missing falls back to
    its run_date."""
    out = set()
    for r in run_rows:
        slot = str(r[0])
        if slot == nightly_slot or _is_open_run(r):
            continue
        if r[4] == _WINDOW_RUNNING or r[4] in NON_COVERING_OUTCOMES:
            continue
        trigger = str(r[5]) if len(r) > 5 and r[5] is not None else ""
        if not (slot == str(on_demand_id) or trigger == COVERING_TRIGGER):
            continue
        day = _berlin_date(r[2]) if r[2] is not None else str(r[1])
        out.add((nightly_slot, day))
    return sorted(out)


# Operator decision 2026-09-28 ("fix the open points"): an on-demand run may
# ABSORB an attended slot — but only EXPLICITLY. The 09-26 NOW run (window_runs
# 48) ran the Saturday's attended plan batch with the operator present and said
# so in its notes ("absorbs sat-attended:2026-09-26"); liveness still paged the
# Saturday as missed. Unlike the nightly rule above there is NO implicit
# coverage for attended slots — a NOW run does not by default carry an attended
# window's plan capacity or Sunday reboot allowance. Coverage requires ALL of:
#   * the notes carry the literal token `absorbs <slot>:<YYYY-MM-DD>`;
#   * the covering row is slot `now` (on_demand id) OR trigger `ad-hoc`, in a
#     slot other than the absorbed one (a row in that slot is already direct);
#   * the row is TERMINAL and not `aborted` (same reasoning as the nightly rule);
#   * <date> equals the Europe/Berlin date of the row's started_at ("same-day":
#     a run cannot absorb a slot on another day — that token is ignored).
ABSORBS_RE = __import__("re").compile(
    r"(?<![\w-])absorbs\s+([a-z][a-z0-9-]*):(\d{4}-\d{2}-\d{2})\b")


def attended_absorbed_by_on_demand(run_rows, on_demand_id="now", notes_index=6):
    """Pure, DB-free: {(slot, berlin_date)} explicitly absorbed by a completed,
    non-aborted `now`/ad-hoc row's notes. row: (slot, run_date, started_at,
    finished_at, outcome, trigger, notes) — `notes_index` locates notes for
    callers with a wider tuple; a row too short to carry notes absorbs nothing."""
    out = set()
    for r in run_rows:
        if len(r) <= notes_index or not r[notes_index]:
            continue
        slot = str(r[0])
        if _is_open_run(r) or r[4] == _WINDOW_RUNNING or r[4] in NON_COVERING_OUTCOMES:
            continue
        trigger = str(r[5]) if len(r) > 5 and r[5] is not None else ""
        if not (slot == str(on_demand_id) or trigger == COVERING_TRIGGER):
            continue
        day = _berlin_date(r[2]) if r[2] is not None else str(r[1])
        for a_slot, a_day in ABSORBS_RE.findall(str(r[notes_index])):
            if a_slot == slot or a_slot == str(on_demand_id) or a_day != day:
                continue
            out.add((a_slot, a_day))
    return sorted(out)


# Operator decision 2026-10-13 (vacation): a slot the operator DELIBERATELY let
# go unrun is recorded as a `waived` row (slot + run_date of the skipped slot,
# a mandatory reason in notes) instead of paging as missed for a week. It is
# explicitly NOT a run: completed_run_rows() excludes it, it covers no other
# slot (NON_COVERING_OUTCOMES), and the occurrence stays visible as
# window_runs_waived_count. Fail-closed on every edge:
#   * no notes (no stated reason)        -> ignored, the slot stays missing;
#   * run_date today or later            -> ignored: a waiver is retrospective,
#     it cannot pre-silence a window that has not yet had its chance to run;
#   * a real completed row for the slot  -> the run wins, nothing is "waived".
def waived_slots(run_rows, today=None, notes_index=6):
    """Pure, DB-free: {(slot, run_date)} carrying a VALID waiver row.
    row: (slot, run_date, started_at, finished_at, outcome, trigger, notes).
    today: a date; rows dated today or later are ignored (None = no check)."""
    out = set()
    for r in run_rows:
        if len(r) <= 4 or r[4] != WAIVED_OUTCOME:
            continue
        if len(r) <= notes_index or not str(r[notes_index] or "").strip():
            continue
        if today is not None and str(r[1]) >= today.isoformat():
            continue
        out.add((str(r[0]), str(r[1])))
    return sorted(out)


# A window whose row was opened (`--outcome running`, 2026-09-14 two-phase
# recording) but never finalized. The window agent's close-out is the only
# thing that writes finished_at, so a row still open this long after the
# window's own duration means the run died mid-flight — not "still going".
# Grace absorbs a slow close-out (health-gate retries, an operator reading
# the report) without hiding a dead run for a day.
WINDOW_STUCK_GRACE_MIN = 60
_WINDOW_RUNNING = "running"


def _is_open_run(row) -> bool:
    """A window_runs row that has started and not finished.
    row: (slot, run_date, started_at, finished_at, outcome, ...)."""
    return row[4] == _WINDOW_RUNNING and row[3] is None


def completed_run_rows(run_rows):
    """Pure: the (slot, date) pairs that satisfy the liveness assertion.

    An OPEN row is excluded on purpose — "the window started" is not "the
    window ran". Counting it would turn a crash after the open into a
    verified occurrence, the exact blind spot the two-phase recording exists
    to close. Terminal rows count whatever their finished_at (pre-2026-09-14
    rows all have one; a future terminal row without one is still terminal).
    A `waived` row is excluded too: "deliberately not run" is not "ran".
    """
    return [(str(r[0]), str(r[1])) for r in run_rows
            if not _is_open_run(r) and r[4] != WAIVED_OUTCOME]


def _as_utc(ts):
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts


def stuck_window_runs(windows, run_rows, now, grace_min=WINDOW_STUCK_GRACE_MIN,
                      on_demand=None):
    """Pure, DB-free: 'slot:date' for every OPEN row older than its window's
    duration_min + grace. A window id the YAML no longer declares gets no
    duration (grace only) — a stale open row for a retired slot is still a
    row nobody will ever close.

    windows:   the `windows:` list from maintenance-windows.yaml (id, duration_min)
    run_rows:  (slot, run_date, started_at, finished_at, outcome, ...)
    now:       tz-aware datetime; naive timestamps are read as UTC
    on_demand: the top-level `on_demand:` block (optional). An open row for
               its slot (`now`) uses ITS duration_min ceiling — without it an
               attended on-demand run would read as stuck after grace alone
               (60 min), which is shorter than most single plans.
    """
    durations = {str(w.get("id")): int(w.get("duration_min") or 0)
                 for w in windows or []}
    if isinstance(on_demand, dict) and on_demand.get("id") \
            and str(on_demand["id"]) not in durations:
        durations[str(on_demand["id"])] = int(on_demand.get("duration_min") or 0)
    now = _as_utc(now)
    out = []
    for r in run_rows:
        if not _is_open_run(r):
            continue
        slot, run_date, started_at = str(r[0]), str(r[1]), r[2]
        if started_at is None:
            continue
        deadline = _as_utc(started_at) + timedelta(
            minutes=durations.get(slot, 0) + grace_min)
        if now > deadline:
            out.append(f"{slot}:{run_date}")
    return sorted(out)


def liveness_figures(missing, stuck, verified, today,
                     lookback_days=WINDOW_LIVENESS_LOOKBACK_DAYS, waived=()) -> dict:
    """Pure: the liveness report WITH its machine-readable figures (F-2dabaddb).

    Before this the report carried only the lists, and a nightly that silently
    never ran was a line in a human report nobody was paged by. The count is
    the thing a PrometheusRule can read; the lookback rides beside it because
    the count is a rolling 7-day window and a gap AGES OUT of it silently
    (see WINDOW_LIVENESS_LOOKBACK_DAYS) — a rule that reads only the count
    would see it fall back to 0 a week after the miss and call that recovery.

    Unverified → the counts are None, never 0: a ledger that could not be
    read has no figure, and 0 would be the silent all-clear this exists to
    prevent. The exposition (liveness_metrics_text) omits them the same way.
    """
    floor = (today - timedelta(days=lookback_days)).isoformat()
    missing, stuck, waived = list(missing), list(stuck), list(waived)
    return {
        "missing": missing,
        "stuck": stuck,
        "waived": waived,
        "verified": bool(verified),
        "window_runs_missing_count": len(missing) if verified else None,
        "window_runs_stuck_count": len(stuck) if verified else None,
        "window_runs_waived_count": len(waived) if verified else None,
        "lookback_days": int(lookback_days),
        "lookback_floor": floor,
        "ages_out": (f"a missed occurrence older than {lookback_days} days (before "
                     f"{floor}) is no longer counted — this is a rolling window, "
                     f"not a ledger; read it continuously, not once"),
    }


def liveness_metrics_text(report: dict) -> str:
    """Prometheus text exposition of the liveness figures, for the exporter /
    textfile hook that will feed a PrometheusRule (the rule is a manifest and
    lives in kubernetes/, not here). Contract:

      window_runs_liveness_verified        1 = the ledger was read; 0 = it was
                                           NOT — a rule must alert on 0 as
                                           loudly as on a missing window
      window_runs_liveness_lookback_days   the rolling window the count covers
      window_runs_missing_count{...}       ONLY when verified — an unverified
                                           run exposes NO count, so absent()
                                           in the rule is the unverified arm
      window_runs_stuck_count              same rule
      window_runs_waived_count             same rule — occurrences the operator
                                           deliberately waived; they are NOT in
                                           the missing count and NOT runs
    """
    L = [
        "# HELP window_runs_liveness_verified 1 when the window_runs ledger was read this run, 0 when it could not be (no DSN / DB unreachable). 0 is NOT all-clear.",
        "# TYPE window_runs_liveness_verified gauge",
        f"window_runs_liveness_verified {1 if report.get('verified') else 0}",
        "# HELP window_runs_liveness_lookback_days Rolling lookback of the liveness assertion. A missed window older than this AGES OUT of window_runs_missing_count silently.",
        "# TYPE window_runs_liveness_lookback_days gauge",
        f"window_runs_liveness_lookback_days {int(report.get('lookback_days') or WINDOW_LIVENESS_LOOKBACK_DAYS)}",
    ]
    if report.get("verified"):
        n = int(report.get("window_runs_missing_count") or 0)
        s = int(report.get("window_runs_stuck_count") or 0)
        L += [
            "# HELP window_runs_missing_count Declared maintenance-window occurrences in the lookback with no completed window_runs row (the window silently never ran, or died mid-run).",
            "# TYPE window_runs_missing_count gauge",
            f"window_runs_missing_count{{lookback_days=\"{int(report.get('lookback_days') or WINDOW_LIVENESS_LOOKBACK_DAYS)}\"}} {n}",
            "# HELP window_runs_stuck_count window_runs rows opened (running) and never finalized past the window's duration plus grace.",
            "# TYPE window_runs_stuck_count gauge",
            f"window_runs_stuck_count {s}",
            "# HELP window_runs_waived_count Declared occurrences in the lookback the operator deliberately waived (window_runs outcome=waived with a stated reason). Excluded from window_runs_missing_count; they did NOT run.",
            "# TYPE window_runs_waived_count gauge",
            f"window_runs_waived_count {int(report.get('window_runs_waived_count') or 0)}",
        ]
    return "\n".join(L) + "\n"


def window_liveness_report(cfg, today, now=None):
    """{"missing": [...], "stuck": [...], "verified": bool} (+ "waived": [...]
    when verified — the occurrences the operator deliberately waived; the
    unverified dict stays three-key).

    verified=False when the DB is unreachable — an unreadable ledger must
    render as NOT CHECKED, never as all-clear. `missing` and `verified` keep
    the shape every consumer has read since P1.3; `stuck` is additive. The
    shape is PINNED (test-window-run-running-row asserts the unverified dict
    by equality), so the machine-readable figures live in the sibling
    window_liveness_figures(), which wraps this.
    """
    unverified = {"missing": [], "stuck": [], "verified": False}
    expected = expected_slots(cfg, today)
    dsn = __import__("os").environ.get("SWEEP_PG_DSN")
    if not dsn:
        return unverified
    # Stuck detection must see TODAY's rows too (a nightly opened at 03:30 and
    # dead by 06:00 is today's problem), so the read floor is the earlier of
    # the liveness lookback and the expected-slot floor.
    floor = min([d for _, d in expected]
                + [(today - timedelta(days=WINDOW_LIVENESS_LOOKBACK_DAYS)).isoformat()])
    try:
        import psycopg
        with psycopg.connect(dsn, connect_timeout=10) as c, c.cursor() as cur:
            cur.execute("SELECT slot, run_date::text, started_at, finished_at,"
                        " outcome, trigger, notes FROM window_runs WHERE run_date >= %s",
                        # one day earlier: a NOW row opened after 22:00 UTC
                        # carries the previous run_date but covers the next
                        # Berlin day's nightly (nightly_covered_by_on_demand)
                        ((date.fromisoformat(floor) - timedelta(days=1)).isoformat(),))
            rows = cur.fetchall()
    except Exception:
        return unverified
    now = now or datetime.now(timezone.utc)
    od = on_demand_slot(cfg)
    od_id = (od or {}).get("id", "now")
    covered = (nightly_covered_by_on_demand(rows, on_demand_id=od_id)
               + attended_absorbed_by_on_demand(rows, on_demand_id=od_id))
    waived = waived_slots(rows, today=today)
    before = missing_window_runs(expected, completed_run_rows(rows), covered)
    missing = missing_window_runs(expected, completed_run_rows(rows), covered, waived)
    return {"missing": missing,
            "waived": [m for m in before if m not in set(missing)],
            "stuck": stuck_window_runs(cfg.get("windows", []), rows, now,
                                       on_demand=on_demand_slot(cfg)),
            "verified": True}


def window_liveness_figures(cfg, today, now=None) -> dict:
    """window_liveness_report() PLUS the figures a PrometheusRule reads
    (F-2dabaddb): window_runs_missing_count, window_runs_stuck_count,
    lookback_days, lookback_floor, ages_out. This is what reconcile(), human()
    and --liveness-metrics consume; the three-key report stays as it was."""
    r = window_liveness_report(cfg, today, now=now)
    return liveness_figures(r["missing"], r["stuck"], r["verified"], today,
                            waived=r.get("waived") or ())


def window_liveness(cfg, today):
    """(missing, verified) — the original two-value contract, kept for the
    callers and tests that unpack it; `window_liveness_report` adds `stuck`."""
    r = window_liveness_report(cfg, today)
    return r["missing"], r["verified"]


# ---------------------------------------------------------------------------
# Sweep-cron liveness (F-8eea4d9e, F-0ad5ad13, F-74fcc1c3 — one symptom).
#
# The 48h operation sweep is DELIVERED by an in-cluster cron that types a
# prompt into a Mac iTerm pane and reports `ok` when the text was typed and
# the process exited. Delivery is not completion: a repurposed pane, a pane at
# context exhaustion, a dropped trigger label — every variant leaves an `ok`
# cron behind and NO sweep_cycles row. Measured from the ledger on 2026-09-14:
# five 48h occurrences (08-30, 09-01, 09-03, 09-05, 09-09) produced no cycle
# while the cron read ok every time; on 2026-09-21 a sixth ran for 30.0 min,
# recorded success, and wrote nothing.
#
# The window ledger has had this assertion since P1.3 (expected_slots ↔
# window_runs). The sweep ledger had none: sweep-heartbeat reads only
# MAX(started_at) — so it sees the NEWEST gap and only while it is open — and
# a manual stand-in cycle masks a cron miss unless the reader filters on
# trigger. This is the same rolling assertion for sweep_cycles: every 48h
# grid point in the lookback must have a trigger='cron' cycle near it.
#
# What this is NOT: the completion gate the finding asks for. That gate has
# to live in the cron's own command (`operation sweep --wait` refusing to exit
# 0 until the row appears — the OpenClaw skill under kubernetes/), because
# nothing on the Mac runs at cron time when the pane does not act. This
# detector makes the miss visible on the next sweep that DOES run, dated,
# instead of three cycles later by inference.
#
# The grid is anchored on the OLDEST cron cycle in the read window and stepped
# by the cadence — never re-anchored on each row, so a prompt that queued
# behind a busy console and ran hours late does not shift every later
# expectation. A grid point is SATISFIED by a cron cycle from `grace` before
# it up to half a cadence after it (a late run is still that occurrence, and
# is unambiguously the nearest one); it is DUE once `grace` has elapsed.
# ---------------------------------------------------------------------------

SWEEP_CRON_CADENCE_H = 48
# sweep-heartbeat pages at 50h on a 48h cadence (2h). A cycle row appears
# within minutes of the prompt landing, so 4h absorbs a slow console without
# hiding a lost occurrence for a day.
SWEEP_CRON_GRACE_H = 4
SWEEP_CRON_LOOKBACK_DAYS = WINDOW_LIVENESS_LOOKBACK_DAYS
SWEEP_CRON_TRIGGER = "cron"


def _iso_z(ts) -> str:
    return _as_utc(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def missing_sweep_occurrences(cron_started_ats, now, other_started_ats=(),
                              lookback_days=SWEEP_CRON_LOOKBACK_DAYS,
                              cadence_h=SWEEP_CRON_CADENCE_H,
                              grace_h=SWEEP_CRON_GRACE_H) -> dict:
    """Pure, DB-free: the cron grid points inside the lookback with no
    trigger='cron' sweep_cycles row near them.

    cron_started_ats:  started_at of every cycle with trigger='cron' in the
                       READ window (which must reach back further than the
                       lookback, so the grid has an anchor — see
                       sweep_cron_liveness_report).
    other_started_ats: started_at of every OTHER cycle (manual / alert /
                       ad-hoc). Never satisfies an occurrence — a manual
                       stand-in is a person covering for the scheduler, and
                       the miss is the scheduler's — but each miss lists the
                       ones inside its occurrence, so a reader can tell "the
                       cluster went unaudited" from "the trigger lost its
                       label" (F-74fcc1c3) or "an operator stood in".

    Returns {"missing": [{"expected": iso, "covered_by_other_trigger": [iso]}],
             "missing_count": int, "anchor": iso|None, "newest_cron_at": iso|None,
             "newest_cron_age_hours": float|None, "no_cron_cycle_in_window": bool}.
    With NO cron cycle in the read window there is no anchor to date the
    misses, so `missing` is empty and `missing_count` is every grid point the
    lookback holds — the count never reads 0 over an empty ledger.
    """
    now = _as_utc(now)
    cadence = timedelta(hours=cadence_h)
    grace = timedelta(hours=grace_h)
    floor = now - timedelta(days=lookback_days)
    times = sorted(_as_utc(t) for t in cron_started_ats if t is not None)
    others = sorted(_as_utc(t) for t in other_started_ats if t is not None)
    if not times:
        return {"missing": [], "missing_count": int(timedelta(days=lookback_days) // cadence),
                "anchor": None, "newest_cron_at": None, "newest_cron_age_hours": None,
                "no_cron_cycle_in_window": True}
    anchor, newest = times[0], times[-1]
    missing = []
    k = 1
    while True:
        expected = anchor + k * cadence
        k += 1
        if expected + grace >= now:
            break                              # not due yet
        if expected < floor:
            continue                           # before the lookback: not asserted
        lo, hi = expected - grace, expected + cadence / 2
        if any(lo <= t < hi for t in times):
            continue
        covered = [_iso_z(t) for t in others if lo <= t < expected + cadence]
        missing.append({"expected": _iso_z(expected),
                        "covered_by_other_trigger": covered})
    return {"missing": missing, "missing_count": len(missing),
            "anchor": _iso_z(anchor), "newest_cron_at": _iso_z(newest),
            "newest_cron_age_hours": round((now - newest).total_seconds() / 3600, 1),
            # the TIMESTAMP is what gets exposed (docs/sops/monitoring.md push
            # rule 1): an age gauge freezes when its pusher dies
            "newest_cron_epoch": int(newest.timestamp()),
            "no_cron_cycle_in_window": False}


def sweep_cron_liveness_report(now=None, lookback_days=SWEEP_CRON_LOOKBACK_DAYS) -> dict:
    """missing_sweep_occurrences() over the live sweep_cycles ledger.

    verified=False (and missing_count None, never 0) when SWEEP_PG_DSN is unset
    or the read fails — an unreadable ledger is NOT CHECKED, same rule as
    window_liveness_report. The read window reaches two cadences past the
    lookback so the grid has an anchor cycle older than the first asserted
    point.
    """
    now = _as_utc(now or datetime.now(timezone.utc))
    base = {"verified": False, "missing": [], "missing_count": None,
            "anchor": None, "newest_cron_at": None, "newest_cron_age_hours": None,
            "newest_cron_epoch": None, "no_cron_cycle_in_window": None,
            "lookback_days": int(lookback_days),
            "lookback_floor": _iso_z(now - timedelta(days=lookback_days)),
            "cadence_hours": SWEEP_CRON_CADENCE_H, "grace_hours": SWEEP_CRON_GRACE_H,
            "ages_out": (f"a missed occurrence older than {int(lookback_days)} days is no "
                         f"longer counted — rolling window, not a ledger")}
    dsn = os.environ.get("SWEEP_PG_DSN")
    if not dsn:
        return base
    read_floor = now - timedelta(days=lookback_days) - 2 * timedelta(hours=SWEEP_CRON_CADENCE_H)
    try:
        import psycopg
        with psycopg.connect(dsn, connect_timeout=10) as c, c.cursor() as cur:
            cur.execute("SELECT started_at, trigger FROM sweep_cycles "
                        "WHERE started_at >= %s ORDER BY started_at", (read_floor,))
            rows = cur.fetchall()
    except Exception:
        return base
    cron = [t for t, trig in rows if str(trig or "") == SWEEP_CRON_TRIGGER]
    other = [t for t, trig in rows if str(trig or "") != SWEEP_CRON_TRIGGER]
    r = missing_sweep_occurrences(cron, now, other, lookback_days=lookback_days)
    return {**base, **r, "verified": True}


def sweep_cron_metrics_text(report: dict) -> str:
    """Prometheus text exposition of the sweep-cron figures, printed by
    --liveness-metrics AFTER liveness_metrics_text() (that block is pinned
    and unchanged). Same contract: verified/lookback always; the count and
    the newest-cycle age ONLY when verified, so absent() is the unverified arm."""
    L = [
        "# HELP sweep_cron_liveness_verified 1 when the sweep_cycles ledger was read this run, 0 when it could not be. 0 is NOT all-clear.",
        "# TYPE sweep_cron_liveness_verified gauge",
        f"sweep_cron_liveness_verified {1 if report.get('verified') else 0}",
        "# HELP sweep_cron_lookback_days Rolling lookback of the sweep-cron assertion. A missed occurrence older than this AGES OUT of sweep_cron_missing_count silently.",
        "# TYPE sweep_cron_lookback_days gauge",
        f"sweep_cron_lookback_days {int(report.get('lookback_days') or SWEEP_CRON_LOOKBACK_DAYS)}",
    ]
    if report.get("verified"):
        lb = int(report.get("lookback_days") or SWEEP_CRON_LOOKBACK_DAYS)
        L += [
            "# HELP sweep_cron_missing_count 48h sweep-cron grid points in the lookback with no trigger=cron sweep_cycles row (the cron reported ok, no sweep ran).",
            "# TYPE sweep_cron_missing_count gauge",
            f"sweep_cron_missing_count{{lookback_days=\"{lb}\"}} {int(report.get('missing_count') or 0)}",
        ]
        epoch = report.get("newest_cron_epoch")
        if epoch is not None:
            # A TIMESTAMP, never an age (docs/sops/monitoring.md, push rule 1):
            # pushgateway has no TTL, so an age gauge would freeze at its last
            # value when the pusher dies; `time() - this` keeps ageing.
            L += [
                "# HELP sweep_cron_newest_cycle_timestamp_seconds Unix time the newest trigger=cron sweep cycle started; age it in PromQL with time() - this.",
                "# TYPE sweep_cron_newest_cycle_timestamp_seconds gauge",
                f"sweep_cron_newest_cycle_timestamp_seconds {int(epoch)}",
            ]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Execution classes (P2.1a derivation; ENFORCED since P2.1b, a39d8766).
# Derived from declared plan facts against runbooks/autonomy-policy.yaml.
# A plan cannot claim a class; it declares capability_change / rollback_class
# and the policy decides. Fail-safe: no policy, or missing facts => HUMAN-GATED.
# ---------------------------------------------------------------------------

AUTONOMY_POLICY_PATH = SCRIPT_DIR / "autonomy-policy.yaml"


def load_autonomy_policy(path=AUTONOMY_POLICY_PATH):
    try:
        d = yaml.safe_load(path.read_text()) or {}
        if not d.get("classes"):
            return None
        return d
    except Exception:
        return None


def _strset(v) -> set[str]:
    """A touches.* list as a set of strings (tolerates None, a bare string,
    and dict items a hand-written plan may carry)."""
    if v is None:
        return set()
    if isinstance(v, str):
        return {v}
    return {str(x) for x in v}


def slot_interference(slot: str, ps: list, w: dict) -> tuple[list[str], list[str]]:
    """Pairwise overlap check for the plans sharing one slot.

    Returns (warnings, serialize_notes). Strict in unattended windows: any
    shared namespace or `touches.shared` entry is an INTERFERENCE warning.
    In SERIAL windows (attended, on-demand, or `serial: true`) the overlap is
    a SERIALIZE run-order note unless both plans name the same object in
    `touches.resources` or both touch SHARED_INFRA_FLOOR infra (loosened
    2026-12-14 on operator instruction; see docs/sops/maintenance-windows.md).
    """
    warnings: list[str] = []
    serialize_notes: list[str] = []
    serial = (str(w.get("mode")) == "attended" or bool(w.get("_on_demand"))
              or bool(w.get("serial")))
    for i in range(len(ps)):
        for j in range(i + 1, len(ps)):
            a, b = ps[i], ps[j]
            ta, tb = (a.get("touches") or {}), (b.get("touches") or {})
            sa = _strset(ta.get("namespaces")) & _strset(tb.get("namespaces"))
            sh = _strset(ta.get("shared")) & _strset(tb.get("shared"))
            if not (sa or sh):
                continue
            if serial:
                same_obj = _strset(ta.get("resources")) & _strset(tb.get("resources"))
                core = (shared_tokens(ta.get("shared")) & shared_tokens(tb.get("shared"))
                        & set(SHARED_INFRA_FLOOR))
                if not (same_obj or core):
                    serialize_notes.append(
                        f"SERIALIZE {slot}: {a.get('plan_id')} ⋂ {b.get('plan_id')} "
                        f"share {sorted(sa|sh)} — run one after the other, "
                        f"verify between (serial window)")
                    continue
                why = (f"same object {sorted(same_obj)}" if same_obj
                       else f"cluster-core {sorted(core)}")
                warnings.append(f"INTERFERENCE {slot}: {a.get('plan_id')} ⋂ "
                                f"{b.get('plan_id')} share {sorted(sa|sh)} — {why}")
            else:
                warnings.append(f"INTERFERENCE {slot}: {a.get('plan_id')} ⋂ {b.get('plan_id')} share {sorted(sa|sh)}")

    return warnings, serialize_notes


# The shared-infrastructure FLOOR: keys that are never unattended, whatever the
# policy file happens to list. A policy class may WIDEN this (its own
# forbid_shared is unioned in); it may not narrow it. It lives here rather than
# only in the YAML because a guard is only as good as its vocabulary, and
# [storage, longhorn] missed the substrates the plans in this repo actually
# name: cni/cilium, gateway/envoy, etcd, dns. (The YAML stays the place to add
# more, and emptying `classes:` is still the kill switch — a plan that matches
# no class never reaches this check.)
SHARED_INFRA_FLOOR = ("storage", "longhorn", "cni", "gateway", "etcd", "dns")

_SHARED_TOKEN_SPLIT = re.compile(r"[^a-z0-9]+")


def shared_tokens(values) -> set[str]:
    """Every matchable token in a plan's `touches.shared` list.

    `touches.shared` is an INTERSECTION KEY, and the house spells it COMPOUND:
    `storage/longhorn`, `gateway/envoy`, `cni/cilium`, `dns-internal`,
    `k8s-gateway DNS`. A bare set intersection against ["storage", "longhorn"]
    therefore matched exactly ONE of the 19 distinct values in the plan corpus
    (measured 2026-09-22, F-724dc4df): the guard meant to keep shared
    infrastructure out of unattended windows was inert for every key that
    qualified itself. wazuh-2xx-edge-coverage (shared: [gateway/envoy]) derived
    AUTO-NIGHT on mechanics, held back only by a hand-written
    autonomy_override — i.e. by an author remembering, which is what a guard is
    for.

    Returns the whole value AND its alphanumeric tokens, so a literal policy
    entry (`storage`, or even `storage/longhorn`) still matches while
    `gateway/envoy` now also matches `gateway`. Over-matching is the SAFE
    direction: a hit means HUMAN-GATED, the default this module fails toward.
    """
    out: set[str] = set()
    for v in values or []:
        if v is None:                 # else str(None) -> the token "none"
            continue
        s = str(v).strip().lower()
        if not s:
            continue
        out.add(s)
        out.update(t for t in _SHARED_TOKEN_SPLIT.split(s) if t)
    return out


def forbidden_shared(spec) -> set[str]:
    """A class's forbid_shared, widened by the floor it may not narrow."""
    return ({str(x).strip().lower() for x in (spec.get("forbid_shared") or [])}
            | set(SHARED_INFRA_FLOOR))


# ---------------------------------------------------------------------------
# HA VOICE-LINK STEP (owner decision 2026-12-12). Home Assistant may be updated
# by an unattended plan, but EVERY plan that restarts Home Assistant core or its
# pod carries the voice-link step (runbooks/lib/ha-voice-link-gate.py: check 6.5
# min after the start, press only a listed satellite restart button, roll back
# on a persistent failure, run again after the rollback, record the result).
# Enforced twice: validate_plans() reports a plan without it as an ERROR, and
# preapproval()/sd11_eligibility() withhold pre-approval, so such a plan can
# never run without an operator GO. The plan lane itself stays open: a plan
# WITH the step is judged like any other. Triggers: runbooks/ha-voice-link.yaml.
# ---------------------------------------------------------------------------

HA_VOICE_CFG_PATH = SCRIPT_DIR / "ha-voice-link.yaml"
VOICE_GATE_ID = "ha-voice-link"
VOICE_GATE_SCRIPT = "runbooks/lib/ha-voice-link-gate.py"
# Used when the config cannot be read: fail toward requiring the step.
_VOICE_TRIGGER_DEFAULTS = {
    "components": ["home-assistant"],
    "resources": ["deployment/home-assistant", "helmrelease/home-assistant",
                  "statefulset/home-assistant", "pod/home-assistant"],
    "restarts_token": "home-assistant",
    "needs_reboot": True,
}


def load_voice_triggers(path=HA_VOICE_CFG_PATH) -> dict:
    try:
        t = (yaml.safe_load(Path(path).read_text()) or {}).get("restart_triggers")
        return t if isinstance(t, dict) and t else dict(_VOICE_TRIGGER_DEFAULTS)
    except Exception:
        return dict(_VOICE_TRIGGER_DEFAULTS)


def restarts_home_assistant(plan: dict, triggers: dict | None = None) -> str | None:
    """Why this plan restarts Home Assistant core or its pod, else None. Pure."""
    t = triggers if triggers is not None else load_voice_triggers()
    comp = str(plan.get("component") or "").strip().lower()
    if comp and comp in {str(c).lower() for c in (t.get("components") or [])}:
        return f"component {comp}"
    want = {str(r).lower() for r in (t.get("resources") or [])}
    for r in ((plan.get("touches") or {}).get("resources") or []):
        # entries may carry a namespace prefix or a trailing comment-free suffix
        s = str(r).strip().lower()
        if s in want or any(s.endswith("/" + w) for w in want):
            return f"touches {s}"
    tok = str(t.get("restarts_token") or "home-assistant").lower()
    if tok in {str(x).strip().lower() for x in (plan.get("restarts") or [])}:
        return f"declares restarts: [{tok}]"
    if t.get("needs_reboot") and plan.get("needs_reboot") is True:
        return "needs_reboot: a node reboot evicts the Home Assistant pod"
    return None


def plan_body(plan: dict) -> str:
    """The plan's markdown body (after the frontmatter). `_body` wins (tests,
    plan-generate); else read from `_path`; unreadable => '' (=> step missing)."""
    if plan.get("_body") is not None:
        return str(plan["_body"])
    p = plan.get("_path")
    if not p:
        return ""
    try:
        text = (REPO_ROOT / p).read_text() if not Path(p).is_absolute() else Path(p).read_text()
        return text.split("---", 2)[2] if text.startswith("---") else text
    except Exception:
        return ""


def voice_step_missing(plan: dict, triggers: dict | None = None) -> list[str]:
    """Every missing part of the mandatory voice-link step ([] = complete, or
    the plan does not restart Home Assistant)."""
    why = restarts_home_assistant(plan, triggers)
    if not why:
        return []
    miss = []
    gates = plan.get("post_apply_gates") or []
    if not isinstance(gates, list) or VOICE_GATE_ID not in [str(g) for g in gates]:
        miss.append(f"frontmatter `post_apply_gates: [{VOICE_GATE_ID}]`")
    body = plan_body(plan)
    runs = [ln for ln in body.splitlines() if VOICE_GATE_SCRIPT in ln and " run" in ln]
    if not any("--apply" in ln and "--after-rollback" not in ln for ln in runs):
        miss.append(f"a `{VOICE_GATE_SCRIPT} run --apply` step after the restart")
    if not any("--after-rollback" in ln for ln in runs):
        miss.append(f"a `{VOICE_GATE_SCRIPT} run --apply --after-rollback` step in the rollback")
    return [f"restarts Home Assistant ({why}) but lacks the voice-link step: {m}" for m in miss]


def execution_class(plan: dict, policy: dict | None) -> tuple[str, str]:
    """(class, reason). HUMAN-GATED unless the policy affirmatively says
    otherwise — absence of facts is absence of pre-approval."""
    if not policy:
        return "HUMAN-GATED", "autonomy policy missing/unparseable (fail-safe)"
    if str(plan.get("autonomy_override") or "").strip() == "human-gated":
        return "HUMAN-GATED", "plan restricts itself via autonomy_override"
    facts = {
        "capability_change": plan.get("capability_change"),
        "rollback_class": plan.get("rollback_class"),
        "needs_reboot": plan.get("needs_reboot"),
    }
    if facts["capability_change"] is True:
        # decisive on its own — no other fact can rescue a capability change
        return "HUMAN-GATED", "capability-changing — human-gated by policy"
    if facts["capability_change"] is None or facts["rollback_class"] is None:
        return "HUMAN-GATED", "facts not declared (capability_change/rollback_class)"
    shared = shared_tokens((plan.get("touches") or {}).get("shared"))
    # `risk:` frequently carries a trailing comment in these files, so take the
    # first token. `.split()` on an empty/absent value yields [], NOT [""] --
    # indexing it raised IndexError for every plan without a risk (caught by
    # test-autonomy-class.py on the first run of this code).
    _risk_tokens = str(plan.get("risk") or "").split()
    risk = _risk_tokens[0].strip().lower() if _risk_tokens else None
    for cname, spec in policy.get("classes", {}).items():
        req = spec.get("require", {})
        if any(facts.get(k) != v for k, v in req.items()):
            continue
        if shared & forbidden_shared(spec):
            continue
        # A declared risk level can VETO an otherwise-matching class, but never
        # grant one. See the `risk: high` note in autonomy-policy.yaml: the
        # mechanical fact set cannot express "moves live data between two
        # systems", and `risk: high` is where the operator says so.
        forbidden = {str(x).lower() for x in spec.get("forbid_risk", [])}
        if risk is not None and risk in forbidden:
            return "HUMAN-GATED", (f"matches {cname} on mechanics but is "
                                   f"risk: {risk}, which that class forbids")
        if spec.get("require_backup_gate") and not plan.get("backup_gate"):
            return "HUMAN-GATED", (f"matches {cname} but names no backup_gate — "
                                   f"an ungated backup-restore plan is not pre-approved")
        return cname.upper(), f"policy class {cname}"
    return "HUMAN-GATED", "matches no pre-approved class (default)"


# ---------------------------------------------------------------------------
# Pre-approved low-risk plans (SD-10, throughput program item D, 2026-09-27).
# A plan deriving AUTO-NIGHT that ALSO carries a recorded ready-for-go review,
# `risk: low` and a runnable status is pre-approved for the windows the policy
# lists (nightly): it runs WITHOUT an operator GO and WITHOUT the
# first_runs_supervised track record. Everything else about it is unchanged —
# premises re-checked at runtime, full Step 4 contract, morning report.
# Pure, like execution_class(): facts in, verdict out; nothing is claimed.
# ---------------------------------------------------------------------------

_REVIEW_RE = re.compile(r"^\s*([a-z-]+)@(\d{4}-\d{2}-\d{2})\s*$")


def parse_review(value):
    """(verdict, date) from a `review:` frontmatter value, or None when the
    field is absent or malformed. Shape: `ready-for-go@YYYY-MM-DD`."""
    if value is None:
        return None
    m = _REVIEW_RE.match(str(value))
    if not m:
        return None
    try:
        return m.group(1), date.fromisoformat(m.group(2))
    except ValueError:
        return None


def effective_review(plan: dict, policy: dict | None = None, today: date | None = None):
    """(verdict, date) the pre-approval rules should read, or None.

    The reviewer's `review: <verdict>@<date>` is the ONLY thing that first
    marks a plan ready-for-go. plan-refine.py may EXTEND it when a plan was
    refreshed by MECHANICAL repairs only (patch retarget, dead-ref prune) and
    its premises PASS: it records `review_refined: <date>` plus
    `review_refined_base: <the review date it extends>`. The extension counts
    only while (a) the base still equals the plan's current review date (a
    fresh full review resets it, a hand-edited review drops it) and (b) the
    last FULL review is at most `refine.review_hard_cap_days` old (default 60)
    — so a plan can never ride refinements forever without a real re-review.
    """
    rv = parse_review(plan.get("review"))
    if rv is None:
        return None
    ref, base = plan.get("review_refined"), plan.get("review_refined_base")
    if ref is None or base is None:
        return rv
    try:
        ref_d = date.fromisoformat(str(ref))
        base_d = date.fromisoformat(str(base))
    except ValueError:
        return rv
    if base_d != rv[1]:
        return rv
    _cap = ((policy or {}).get("refine") or {}).get("review_hard_cap_days")
    cap = 60 if _cap is None else int(_cap)   # 0 is a real value: extensions off
    t = today or date.today()
    if (t - base_d).days > cap or ref_d < rv[1]:
        return rv
    return rv[0], ref_d


def replan_blocked(plan: dict) -> str | None:
    """Reason string when plan-refine flagged the plan `needs_replan`."""
    v = plan.get("needs_replan")
    if v in (None, False, ""):
        return None
    return f"needs_replan flagged by plan-refine ({str(v)[:80]}) — a planner must re-plan it"


def preapproval(plan: dict, policy: dict | None, klass: str,
                today: date | None = None) -> tuple[bool, list[str]]:
    """(pre_approved, reasons). reasons lists every UNMET condition when not
    pre-approved (so the report says what is missing, not just "no"), or the
    basis when it is. Fail-safe: no policy block => nothing is pre-approved."""
    spec = (policy or {}).get("preapproved_low_risk")
    if not isinstance(spec, dict):
        return False, ["pre-approval disabled (no preapproved_low_risk in autonomy-policy.yaml)"]
    today = today or date.today()
    missing = []
    want_class = str(spec.get("class") or "auto-night").upper()
    if klass != want_class:
        missing.append(f"class {klass} (needs {want_class})")
    if plan.get("needs_reboot") is not False:
        missing.append("needs_reboot not declared false")
    if plan.get("capability_change") is True:
        # A declared capability change is never pre-approved (by design);
        # say so, rather than reading like a missing declaration (F-a0d0edb4:
        # the old wording made 11 true-declaring plans look undeclared).
        missing.append("capability_change: true (capability changes always need a GO)")
    elif plan.get("capability_change") is not False:
        missing.append("capability_change not declared false")
    if str(plan.get("autonomy_override") or "").strip() == "human-gated":
        missing.append("autonomy_override: human-gated")
    missing.extend(voice_step_missing(plan))
    _rt = str(plan.get("risk") or "").split()
    risk = _rt[0].strip().lower() if _rt else None
    if risk != str(spec.get("require_risk") or "low").lower():
        missing.append(f"risk {risk or 'undeclared'} (needs {spec.get('require_risk') or 'low'})")
    status = str(plan.get("status") or "").strip()
    statuses = [str(x) for x in (spec.get("statuses") or ["vetted", "scheduled", "awaiting-go"])]
    if status not in statuses:
        missing.append(f"status {status or 'none'} (needs {'|'.join(statuses)})")
    rv = effective_review(plan, policy, today)
    want = str(spec.get("require_review") or "ready-for-go")
    max_age = int(spec.get("max_review_age_days") or 30)
    _rb = replan_blocked(plan)
    if _rb:
        missing.append(_rb)
    if rv is None:
        missing.append(f"no recorded review (needs `review: {want}@YYYY-MM-DD`)")
    else:
        verdict, rdate = rv
        age = (today - rdate).days
        if verdict != want:
            missing.append(f"review verdict {verdict} (needs {want})")
        if age < 0:
            missing.append(f"review dated in the future ({rdate})")
        elif age > max_age:
            missing.append(f"review {age}d old (max {max_age}d — re-review)")
    if missing:
        return False, missing
    wins = ",".join(str(w) for w in (spec.get("windows") or ["nightly"]))
    return True, [f"SD-10 pre-approved low-risk: {want_class}, risk low, review "
                  f"{rv[0]}@{rv[1]}, status {status}; windows: {wins}; premises "
                  f"re-checked at runtime"]


# ---------------------------------------------------------------------------
# SD-11 "interruption acceptable, loss not" (operator direction 2026-09-28).
#
# SD-10 pre-approves only `risk: low` AUTO-NIGHT plans. That left every
# reversible, capability-neutral plan whose only cost is DOWNTIME (a restart,
# a user logout, a 79-release helm re-render) waiting for an operator GO,
# although the operator's actual rule is: in the nightly window, service
# interruption is fine; DATA loss and FEATURE loss are not. SD-11 is that rule:
#
#   * `risk:` is IGNORED here — it stays the capacity weight. Interruption is
#     what `risk: medium/high` usually encodes, and interruption is accepted.
#   * DATA LOSS is gated by the rollback path: git-revert qualifies; a
#     backup-restore plan qualifies ONLY with a declared `backup_gate` AND a
#     `restore_proof` (a gate that proves the backup RESTORES, not that it
#     exists); one-way never qualifies.
#   * FEATURE LOSS: `capability_change` must be declared false.
#   * QUORUM / SELF-REVERT: the SD-11 floor (below) keeps plans touching
#     storage, etcd/control plane, CNI, cluster DNS or Flux out — those are the
#     substrates whose failure either risks data/quorum or disables the git
#     revert that makes an unattended night recoverable. (gateway is NOT in the
#     floor: an ingress outage is pure interruption and Flux egress is
#     unaffected.)
#   * `autonomy_override: human-gated` still RESTRICTS (credentials, physical
#     steps and anything else the plan author knows a human must do).
#   * review ready-for-go <= max_review_age_days, runnable status, no reboot,
#     est_duration_min fits the slot's schedulable budget; premises are
#     re-checked at RUNTIME by the window agent (Step 4 item 0), as for SD-10.
# Pure: facts in, verdict out. KILL SWITCH: delete `interruption_tolerant:`
# from autonomy-policy.yaml.
# ---------------------------------------------------------------------------

SD11_FLOOR = ("storage", "longhorn", "etcd", "talos", "apiserver", "cni",
              "cilium", "dns", "coredns", "flux")

# Step 0 reserve, same figure window-scheduler.py uses (STEP0_RESERVE_MIN).
SD11_STEP0_RESERVE_MIN = 20


def sd11_budget_min(cfg, spec) -> int | None:
    """Schedulable minutes of the smallest SD-11 window (duration - Step 0)."""
    wins = {str(w) for w in ((spec or {}).get("windows") or ["nightly"])}
    durs = [int(w.get("duration_min") or 0) for w in ((cfg or {}).get("windows") or [])
            if str(w.get("id")) in wins]
    if not durs:
        return None
    return min(durs) - SD11_STEP0_RESERVE_MIN


def sd11_eligibility(plan: dict, policy: dict | None, today: date | None = None,
                     budget_min: int | None = None) -> tuple[bool, list[str]]:
    """(eligible, reasons) for SD-11. Reasons list every unmet condition, or
    the basis when eligible. Fail-safe: no policy block => never eligible."""
    spec = (policy or {}).get("interruption_tolerant")
    if not isinstance(spec, dict):
        return False, ["SD-11 disabled (no interruption_tolerant in autonomy-policy.yaml)"]
    today = today or date.today()
    missing = []
    if str(plan.get("autonomy_override") or "").strip() == "human-gated":
        missing.append("autonomy_override: human-gated (plan restricts itself)")
    # HA voice-link step (2026-12-12): no unattended HA restart without it
    missing.extend(voice_step_missing(plan))
    cc = plan.get("capability_change")
    if cc is True:
        missing.append("capability_change: true (feature change/loss needs a GO)")
    elif cc is not False:
        missing.append("capability_change not declared false")
    if plan.get("needs_reboot") is not False:
        missing.append("needs_reboot not declared false (nightly allows no reboot)")
    rc = plan.get("rollback_class")
    ok_rc = [str(x) for x in (spec.get("rollback_classes") or ["git-revert", "backup-restore"])]
    if rc not in ok_rc:
        missing.append(f"rollback_class {rc!r} (needs {'|'.join(ok_rc)})")
    elif rc == "backup-restore":
        if not plan.get("backup_gate"):
            missing.append("backup-restore without a backup_gate (possible data loss)")
        if not str(plan.get("restore_proof") or "").strip():
            missing.append("backup-restore without a restore_proof gate "
                           "(a backup that exists is not a backup that restores)")
    shared = shared_tokens((plan.get("touches") or {}).get("shared"))
    floor = ({str(x).strip().lower() for x in (spec.get("forbid_shared") or [])}
             | set(SD11_FLOOR))
    hit = sorted(shared & floor)
    if hit:
        missing.append(f"touches data/quorum/self-revert infra ({', '.join(hit)})")
    status = str(plan.get("status") or "").strip()
    statuses = [str(x) for x in (spec.get("statuses") or ["vetted", "scheduled", "awaiting-go"])]
    if status not in statuses:
        missing.append(f"status {status or 'none'} (needs {'|'.join(statuses)})")
    rv = effective_review(plan, policy, today)
    want = str(spec.get("require_review") or "ready-for-go")
    max_age = int(spec.get("max_review_age_days") or 30)
    _rb = replan_blocked(plan)
    if _rb:
        missing.append(_rb)
    if rv is None:
        missing.append(f"no recorded review (needs `review: {want}@YYYY-MM-DD`)")
    else:
        verdict, rdate = rv
        age = (today - rdate).days
        if verdict != want:
            missing.append(f"review verdict {verdict} (needs {want})")
        if age < 0:
            missing.append(f"review dated in the future ({rdate})")
        elif age > max_age:
            missing.append(f"review {age}d old (max {max_age}d — re-review)")
    try:
        dur = int(plan.get("est_duration_min") or 0)
    except (TypeError, ValueError):
        dur = 0
    if dur <= 0:
        missing.append("est_duration_min not declared")
    elif budget_min is not None and dur > budget_min:
        missing.append(f"est_duration_min {dur} exceeds the nightly budget {budget_min}")
    if missing:
        return False, missing
    wins = ",".join(str(w) for w in (spec.get("windows") or ["nightly"]))
    return True, [f"SD-11 interruption-tolerant: capability-neutral, rollback {rc}, "
                  f"no data/quorum infra, review {rv[0]}@{rv[1]}, {dur}m fits; "
                  f"windows: {wins}; premises re-checked at runtime"]


def effective_class(plan: dict, policy: dict | None, today: date | None = None,
                    cfg: dict | None = None) -> tuple[str, str, bool, list[str]]:
    """(class, reason, preapproved, preapproval_reasons) — the ONE derivation
    every consumer uses. execution_class() + SD-10, then SD-11 when SD-10 does
    not already pre-approve. An SD-11 plan derives AUTO-NIGHT (git-revert) or
    AUTO-BACKUP-GATED (backup-restore with restore proof) and is pre-approved
    for the SD-11 windows — the runtime contract (premises, backup gate PASS,
    Step 4) is unchanged."""
    klass, why = execution_class(plan, policy)
    pre, pre_why = preapproval(plan, policy, klass, today)
    if pre:
        return klass, why, pre, pre_why
    spec = (policy or {}).get("interruption_tolerant")
    ok, s_why = sd11_eligibility(plan, policy, today, sd11_budget_min(cfg, spec))
    if not ok:
        return klass, why, False, pre_why + [f"SD-11: {r}" for r in s_why]
    sd_class = ("AUTO-BACKUP-GATED" if plan.get("rollback_class") == "backup-restore"
                else "AUTO-NIGHT")
    return sd_class, "SD-11 interruption-tolerant (policy interruption_tolerant)", True, s_why


# Cluster-core plans stay HANDS-ON in the weekend attended windows (operator,
# 2026-11-25): reboots, the storage engine, CNI, cluster DNS, the gateway data
# plane, flux itself, etcd/apiserver and Talos. This is the SD-11 floor plus the
# gateway tokens (an ingress outage is fine at night for SD-11, but Envoy
# Gateway is still "cluster-core" for scheduling purposes: attended, GO-gated).
WEEKEND_TOKENS = tuple(SD11_FLOOR) + ("gateway", "envoy", "kubernetes", "k8s")


def weekend_class(plan: dict) -> tuple[bool, list[str]]:
    """(weekend_attended, reasons). Pure. A weekend-class plan is auto-slotted
    into the next attended window once VETTED (window-scheduler.py) but is
    still HUMAN-GATED: placement is clerical, the GO is not."""
    why = []
    if plan.get("needs_reboot") is True:
        why.append("needs_reboot")
    hit = sorted(shared_tokens((plan.get("touches") or {}).get("shared")) & set(WEEKEND_TOKENS))
    if hit:
        why.append("cluster-core shared: " + ",".join(hit))
    return bool(why), why


def sd11_windows(policy) -> list[str]:
    spec = (policy or {}).get("interruption_tolerant")
    if not isinstance(spec, dict):
        return []
    return [str(w) for w in (spec.get("windows") or ["nightly"])]


def preapproved_windows(policy) -> list[str]:
    """Windows where a pre-approved plan (SD-10 or SD-11) runs without a GO."""
    spec = (policy or {}).get("preapproved_low_risk")
    out = [str(w) for w in (spec.get("windows") or ["nightly"])] if isinstance(spec, dict) else []
    for w in sd11_windows(policy):
        if w not in out:
            out.append(w)
    return out


# ---------------------------------------------------------------------------
# Recorded operator decisions (F-0c639ada).
#
# The GO state is `status: awaiting-go` PLUS a recorded home-operation
# decision — never a status value (see the VALID_STATUSES note). The two are
# ORTHOGONAL: nextcloud-34.0.4 carries a recorded operator GO while sitting at
# `status: vetted`, and an approved plan keeps `awaiting-go` until the window
# agent executes it. So the reminder list cannot be derived from the plan files
# alone, and "approval" cannot be read off a status — it has to be asked for.
# Same command run-now.py uses, so "approved" means ONE thing in this repo.
# ---------------------------------------------------------------------------

HOME_OP_DECISIONS_CMD = [
    "kubectl", "-n", "ai", "exec", "deploy/openclaw", "-c", "app", "--",
    "/home/node/.openclaw/bin/home-operation", "--json",
    "decisions", "--pending-exec",
]


def parse_decisions(returncode, stdout) -> list | None:
    """The decision rows, or None when they could NOT be read.

    None is "unknown", never "none recorded": an exec that failed (pod
    mid-roll, no kubeconfig, running off-cluster) must not read as "nobody has
    decided", or the go/no-go reminder would vanish exactly when the ledger is
    unreadable — the unreadable-ledger-is-not-all-clear rule this module
    already applies to window liveness and cron parity.
    """
    if returncode != 0:
        return None
    try:
        doc = json.loads(stdout or "")
    except ValueError:
        return None
    rows = doc.get("decisions") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        return None
    return [r for r in rows if isinstance(r, dict)]


def fetch_recorded_decisions(runner=subprocess.run, timeout=60) -> list | None:
    """Pending-exec decisions from OpenClaw's home-operation store, or None."""
    try:
        p = runner(HOME_OP_DECISIONS_CMD, capture_output=True, text=True,
                   timeout=timeout)
    except Exception:
        return None
    return parse_decisions(p.returncode, p.stdout)


def answered_plan_ids(decisions) -> set[str]:
    """plan_ids whose go/no-go the operator has ALREADY answered with a GO.

    `approve` + `exec_state: pending` only — run-now.py's own predicate. NOT
    `deny`: a denied plan still needs its file moved to blocked/superseded, and
    the reminder is the only thing carrying that; suppressing it would retire
    the nag and leave the plan sitting at `awaiting-go` forever.

    Unreadable decisions (None) yield an EMPTY set, so every reminder keeps
    firing — fail toward asking twice, never toward a go/no-go that silently
    stops being asked.
    """
    return {str(d.get("key")) for d in (decisions or [])
            if d.get("key") and d.get("decision") == "approve"
            and d.get("exec_state") == "pending"}


def cron_parity(cfg):
    """(errors, verified) via window-crons.py --check --json. Unreachable
    cron list => verified=False — parity NOT checked is not parity held."""
    import subprocess
    try:
        pr = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "window-crons.py"), "--check", "--json"],
            capture_output=True, text=True, timeout=90)
        d = json.loads(pr.stdout or "{}")
        return d.get("errors", []), bool(d.get("verified"))
    except Exception:
        return [], False


def open_queue(cfg) -> str:
    """The canonical answer to "what plans are open?".

    Separates three things a flat file count conflates:
      EXECUTABLE  a unit of work someone can actually run in a window
      PROGRAMME   a parent/index doc whose stages are the executable units;
                  status:superseded, carries the goal and total duration
      REFERENCE   deliberately unwindowed — break-glass contingencies, or
                  attended projects that do not belong in the window system
    Counting all three together is how "33 plans" becomes a misleading answer.
    """
    plans = load_plans(cfg)
    ex, prog, ref = [], [], []
    for pl in plans:
        st, w = pl.get("status"), pl.get("window")
        if st in ("executed",):
            continue
        if st == "superseded":
            (ref if not _has_stages(pl, plans) else prog).append(pl)
        elif st == "reference":
            ref.append(pl)
        elif w:
            ex.append(pl)
        else:
            ref.append(pl)
    out = ["== open plans ==", ""]
    out.append(f"EXECUTABLE ({len(ex)}) — scheduled into a window "
               f"(or stamped now:<date> for an on-demand NOW run)")
    for pl in sorted(ex, key=lambda x: (str(x.get("window")), x.get("plan_id") or "")):
        out.append(f"  {str(pl.get('window')):<22} {pl.get('plan_id'):<36} "
                   f"{str(pl.get('status')):<10} {str(pl.get('risk')):<7} "
                   f"{pl.get('est_duration_min')}min")
    out += ["", f"PROGRAMME ({len(prog)}) — index docs; their stages are above"]
    for pl in sorted(prog, key=lambda x: x.get("plan_id") or ""):
        out.append(f"  {pl.get('plan_id'):<36} total {pl.get('est_duration_min')}min")
    out += ["", f"REFERENCE / UNWINDOWED ({len(ref)}) — deliberately not in a window"]
    for pl in sorted(ref, key=lambda x: x.get("plan_id") or ""):
        out.append(f"  {pl.get('plan_id'):<36} {str(pl.get('status')):<11} "
                   f"{pl.get('est_duration_min')}min")
    out += ["", f"total files {len(plans)}  |  executable {len(ex)}  "
                f"programme {len(prog)}  reference {len(ref)}"]
    return "\n".join(out)


def _has_stages(parent, plans) -> bool:
    """True if this plan is a PARENT INDEX whose work was split into stages.

    Keyed on the authoring convention: a parent's `target` says "delivered in
    N stages". Deliberately NOT "some other plan mentions this id" — that also
    matches a superseded plan referenced by whatever replaced it, which is a
    different thing entirely. ingress-nginx-1.15.6 is the case in point: it is
    superseded by the Envoy migration and kept as a BREAK-GLASS contingency,
    not split into stages of itself, so it belongs under reference.
    """
    return "delivered in" in str(parent.get("target") or "").lower()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verify", action="store_true",
                    help="plans whose target version already appears pinned — verify whether the work is done")
    ap.add_argument("--validate", action="store_true",
                    help="check plan frontmatter invariants and exit (rc 1 on errors)")
    ap.add_argument("--open", action="store_true",
                    help="canonical open-plan queue, split executable/programme/reference")
    ap.add_argument("--liveness-metrics", action="store_true",
                    help="print the window-liveness figures in Prometheus text exposition "
                         "(window_runs_missing_count etc.) for an exporter / PrometheusRule; "
                         "reads only the window_runs ledger, no plan reconcile")
    ap.add_argument("--coverage-json", metavar="PATH",
                    help="reuse a saved `coverage.py --json` output (the sweep's rule 4d0 run) "
                         "instead of running coverage.py again")
    ap.add_argument("--skip-coverage", action="store_true",
                    help="do not consult coverage.py (callers that only read the schedule, "
                         "e.g. render-board); needs-a-plan is then reported UNKNOWN")
    args = ap.parse_args(argv)
    global COVERAGE_JSON_PATH, COVERAGE_SKIP
    COVERAGE_JSON_PATH = args.coverage_json
    if args.skip_coverage:
        COVERAGE_SKIP = "--skip-coverage"
    elif args.verify or args.validate or args.open:
        COVERAGE_SKIP = "not needed for --verify/--validate/--open"
    cfg = load_windows()
    today = datetime.now().date()
    if args.liveness_metrics:
        print(liveness_metrics_text(window_liveness_figures(cfg, today)), end="")
        print(sweep_cron_metrics_text(sweep_cron_liveness_report()), end="")
        return 0
    r = reconcile(cfg, today)
    if args.verify:
        sus = already_done_suspects(cfg)
        if not sus:
            print("no plans look already-done")
        else:
            print("VERIFY — target version already present in manifests:")
            for pid, tgt, hit in sus:
                print(f"  {pid:<34} target={tgt}  matched={hit}")
        return 0
    if args.validate:
        errs = validate_plans(cfg)
        if errs:
            print(f"PLAN FRONTMATTER ERRORS ({len(errs)}):")
            for e in errs:
                print(f"  ! {e}")
            return 1
        print("all plan frontmatter invariants hold")
        return 0
    if args.open:
        print(open_queue(cfg))
        return 0
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print(human(r, cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
