---
plan_id: edot-collector-0.167.0
component: edot-collector
pr: 733                           # Renovate "feat(container): update otel/opentelemetry-collector-contrib
                                  # ( 0.166.0 → 0.167.0 )", branch renovate/otel-opentelemetry-collector-contrib-0.x,
                                  # created 2026-12-11T23:57Z. OPEN, MERGEABLE, mergeState CLEAN, 3 checks SUCCESS incl.
                                  # Flate Render Gate (re-measured 2026-12-22). Diff = exactly ONE line in
                                  # kubernetes/apps/monitoring/edot-collector/app/deployment.yaml (the image tag).
                                  # Unlike 0.165.0, NO config edit is needed: the live config (ca5e51906) validates on the 0.167.0
                                  # binary (section 1.3). Merging the PR as-is is the whole change.
kind: image
current: "0.166.0"                # RE-MEASURED 2026-12-22: deployment/edot-collector image
                                  # otel/opentelemetry-collector-contrib:0.166.0, strategy Recreate, memory limit 1Gi
                                  # (512Mi until ca5e51906), pod edot-collector-85df9d576-sw9tr (start
                                  # 2026-12-20T17:21Z, 0 restarts), imageID
                                  # ...@sha256:3e18fe04181de50bdd72e23ad4a4d6214b54351e63d496f1c58127cc4541ad7f
target: "0.167.0"                 # Docker Hub multi-arch MANIFEST LIST, digest
                                  # sha256:f563e1c93442c64c14b6922c9ec92ef611b74af509987e17014e685d64f2b8d0, 7 linux
                                  # platforms incl. amd64, pushed 2026-12-11T03:21Z (digest re-measured 2026-12-22, same). releases-repo
                                  # v0.167.0 2026-12-11 = core v0.167.0 (2026-12-09) + contrib v0.167.0 (2026-12-10).
                                  # Tags 0.167.1 and 0.168.0 are HTTP 404 on 2026-12-22.
update_type: minor                # 0.x line: the MINOR digit is the breaking axis
risk: medium                      # The release itself is benign for OUR config (validated + started on the real binary,
                                  # section 1.3); the rating is blast radius + failure mode: one replica, the sole OTLP path
                                  # into Elasticsearch for every namespace plus the Talos kmsg/syslog sinks, a Recreate roll
                                  # on an RWO queue volume, and a known kmsg-sender stall after every collector roll. One
                                  # real behaviour change lands in ES (sum documents split from gauges, section 1.2 row S).
est_duration_min: 50              # 10 pre-checks + 3 silence/marker + 3 merge + 8 settle + 2 startup gate + 4 heartbeat
                                  # kick + 15 settle (every [15m] window in section 4 must lie after the roll) + 5 verification.
                                  # Execution class (tested 2026-12-22): HUMAN-GATED because touches.shared names
                                  # `gateway/envoy`; `flux` there also blocks SD-11. Not because of risk: medium.
                                  # -> sat-/sun-attended with operator GO.
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:                      # every object below verified to EXIST live 2026-12-14; deploy/ds/pvc again 2026-12-22
    - deployment/edot-collector               # image tag -> one pod roll; strategy Recreate (measured)
    - configmap/edot-collector-config         # READ-ONLY here (not edited); ca5e51906 content validated on 0.167.0
    - daemonset/kmsg-heartbeat                # pod-template annotation only (section 3 step 5): restarts the 3 heartbeat pods
    - pvc/edot-collector-queue                # RWO longhorn-static, Bound; bbolt persistent sending queue; detach/attach on roll
    - service/edot-collector                  # ClusterIP 4317/4318/8888/8889 — every OTLP producer's target
    - service/edot-collector-talos-kmsg       # LoadBalancer UDP 5171
    - service/edot-collector-syslog           # LoadBalancer UDP 5173/5174/5175 (Talos service logs, UniFi, UNAS)
    - servicemonitor/edot-collector           # the scrape feeding section 4
    - httproute/edot-collector                # OTLP/HTTP on envoy-internal; backend briefly down during the roll
    - kustomization/edot-collector            # Flux Kustomization, namespace monitoring
  shared: [monitoring, prometheus, gateway/envoy, flux]# the single OTLP choke point for every namespace's logs/metrics/traces into Elasticsearch
                                  # + the Talos kmsg/service-log sinks feeding the kernel hardware/storage-error alerts
                                  # (TalosKmsgSenderStalled, TalosKernelLogsMissingFromNode). A roll blinds cluster-wide
                                  # ingestion and the kernel-error alerts for its duration. Routing (gateway) unchanged.
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - talos-linux-1.14.6             # (b) node reboots + etcd bump evict sole replica; (c) gate 4.4 per-node kmsg unjudgeable
  - longhorn-1.13.0                # (b) storage-layer swap under RWO pvc/edot-collector-queue; step-3 Multi-Attach gate
  - longhorn-priority-class-critical  # (a) scales deployment/edot-collector + re-attaches its PVC; (b) storage layer
  - flux-oci-chart-sources         # (b) flux-source swap + cilium/longhorn roll; (c) otel-operator roll vs gates 4.1/4.5
  - flux-reconciler-impersonation  # (b) swaps Flux identity that edot apply (step 3/5) and rollback 5.1 run on
  - etcd-timeouts-5000-500         # (b) etcd restart on all CPs: kubectl-driven gates + RWO re-attach depend on apiserver
  # plan-refine 2026-12-21: dead ref(s) otel-operator-0.29.1 pruned
exclusive: false
security_ref: null                # no security evidence for this bump (coverage snapshot: security_driven false).
capability_change: false          # image tag only, config unchanged. No new receiver/exporter/processor/route/permission.
                                  # Observable differences: (a) sum metric documents carry a `temporality` field in
                                  # _source (unmapped, dynamic:false) and are grouped apart from gauges (section 1.2 row S),
                                  # (b) new startup warn lines (batch processor deprecated). Same contract.
rollback_class: git-revert        # one-commit revert restores 0.166.0. The bbolt queue format is the consolidated one
                                  # that 0.166.0 itself writes and reads (section 5.2), so the revert is not forward-blocked.
finding_refs: [F-cb9182ca]        # open version finding "edot-collector: image otel/opentelemetry-collector-contrib
                                  # 0.166.0 → 0.167.0 (minor)", status new, first_seen 2026-12-14 (sweep_findings, verified).
                                  # NOT referenced (baselines this plan neither fixes nor may be blamed for): F-405b2e70,
                                  # F-76387378 (section 2.4), F-13186e20 (section 1.2 repo correction).
status: draft                     # 2026-12-22 re-planned in place (config moved to ca5e51906): needs a fresh review
window: null                      # was sun-attended:2027-01-03; a draft holds no slot. SUGGESTED after review: the same
                                  # sun-attended:2027-01-03, run order otbr-thread-rcp-recovery FIRST, edot SECOND once
                                  # otbr's gates are green (130 + 50 = 180 min).
premises:
  # Re-checked at EXECUTION time. All RUN on 2026-12-22 while re-planning.
  - id: image-is-still-0.166.0
    why: >-
      `current:` claims 0.166.0. If PR #733 was merged by anything else the bump already happened: go to section 4 and
      verify instead of re-running section 3. Prints the actual image when it fails.
    run: kubectl get deploy edot-collector -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "otel/opentelemetry-collector-contrib:0.166.0"
  - id: config-is-the-one-validated-on-0.167.0
    why: >-
      Section 1.3's validate/startup evidence holds for the config committed in ca5e51906 (last commit touching
      configmap.yaml; live otel.yml sha256 37ca381e..e1b8, 27,392 bytes, 2026-12-22). If it moved, re-run section 2.3.
      Prefix match: git may lengthen %h.
    run: git log -1 --format=%h -- kubernetes/apps/monitoring/edot-collector/app/configmap.yaml
    expect_matches: "^ca5e5190"
  - id: elasticsearch-is-8.19-green
    why: >-
      Section 1.2's verdicts (cumulative histograms still dropped below ES 9.5.0; `temporality` unmapped under
      dynamic:false; exemplars gated on ES >= 9.6.0) hold only on the 8.19 line. Re-measured by this premise 2026-12-22.
    run: kubectl get elasticsearch elasticsearch -n monitoring -o jsonpath='{.spec.version} {.status.health}'
    expect_matches: '^8\.19\.\d+ green$'
  - id: kmsg-heartbeat-daemonset-ready-on-all-nodes
    why: >-
      Section 4.4's per-node gate needs one heartbeat pod per node. Fewer than 3 would read a missing heartbeat POD as a
      stalled kmsg SENDER. Measured 3 on 2026-12-22 (after the busybox digest roll 6f043f465).
    run: kubectl get ds kmsg-heartbeat -n monitoring -o jsonpath='{.status.numberReady}'
    expect_exact: "3"
  - id: queue-pvc-bound
    why: >-
      The persistent sending queue must be Bound before a Recreate roll re-attaches it. Measured `Bound` 2026-12-22.
    run: kubectl get pvc edot-collector-queue -n monitoring -o jsonpath='{.status.phase}'
    expect_exact: "Bound"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/monitoring.md                          # "ES Rejected Documents" — section 4.2 uses the dotted outcome metric
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/longhorn-rwo-multi-attach.md           # why strategy Recreate is load-bearing
  - docs/troubleshooting/node-reboot-observability.md  # kmsg-sender stall after a collector roll
generated: "2026-12-14"           # re-planned in place 2026-12-22
---

# edot-collector: image 0.166.0 → 0.167.0 (0.x release-line move) — config-compatible, one ES document-shape change

## 1) Summary & why held

**Re-plan 2026-12-22.** Commit ca5e51906 (2026-12-20) added `cleanup_on_start: true` to the `file_storage/queue` compaction
block and raised the collector memory limit from 512Mi to 1Gi (F-910546c1, F-42f6a590). The new config was re-validated and
re-rehearsed on both real binaries (section 1.3); the verdict is unchanged: PR #733 merges as-is, no config edit. New in this
version: the queue hand-over is now tested in both directions, and steps 2.2, 2.4 and 3.4 gained or changed a gate.

### 1.1 Why it was held

Two independent holds (snapshot 2026-12-14 09:03):

1. **`runbooks/auto-update.py`: PR #733 `verdict: hold`, `gate: policy`.** The cause is the deny rule
   `match: "otel/opentelemetry-collector-contrib"` in `runbooks/auto-update-policy.yaml` (written 2026-11-09 after
   PR #500 / 0.165.0 crash-looped on the exporter `mapping:` blocks). The rule's own text says *"REMOVE THIS RULE once that
   plan has executed and the config no longer carries `mapping:`"*; `grep -cE '^[[:space:]]*mapping:'
   kubernetes/apps/monitoring/edot-collector/app/configmap.yaml` = **0** on 2026-12-14 (live config 2026-12-22: also 0), so the rule is **stale** (repo
   correction for the operator, section 6; this plan does not edit the policy file).
2. **`runbooks/coverage.py`** routes every 0.x minor move to the PLAN lane (*"0.x release-line move (0.166 -> 0.167) — at
   major 0 the minor IS the breaking axis"*).

Neither hold is evidence of a break. Unlike 0.165.0 (which removed
`mapping::mode` and would have crash-looped us), **this release validates and starts cleanly on our unchanged config** —
measured on the real 0.167.0 binary, with negative controls (section 1.3). In that narrow sense the hold is a
false-positive; it still earns a plan because the roll blinds all telemetry for a minute, reliably stalls the Talos kmsg
sender on at least one node (2026-12-12 precedent), and changes how sum metrics are grouped into ES documents.

### 1.2 Upstream evidence — assessed against OUR config

Sources read 2026-12-14: core release v0.167.0, contrib release v0.167.0, releases-repo v0.167.0; contrib commits
`9270a55d05` (sum temporality, #52989) and `68079ac4b0` (ES metric units, #53615); `exporter/elasticsearchexporter`
`metadata.yaml`, `model.go`, `exporter.go`, `internal/metricgroup/hasher.go`, `internal/serializer/otelserializer/metrics.go`
at `v0.167.0`; `processor/filterprocessor/metadata.yaml` at v0.166.0 and v0.167.0.

Our components: receivers `otlp`, 4× `udp_log` (stanza `json_parser`/`move`/`add`); processors `memory_limiter`,
`resource` ×3, `transform` ×2, `filter` ×3 (OTTL `log_conditions` / `metrics.metric` / `metrics.datapoint`),
`cumulative_to_delta`, `batch`; exporters 4× `elasticsearch` (persistent `file_storage` queues), `prometheus/hwerrors`;
connector `count/hwerrors`; extensions `health_check`, `file_storage/queue`; Prometheus self-telemetry with the three
`without_*: false` pins; no `--feature-gates`.

| 0.167.0 entry | reaches us? | assessment |
|---|---|---|
| contrib BREAKING `processor/filter`: remove legacy `include`/`exclude` (`spans`, `metrics.include/exclude/regexp`, `logs.include/exclude`) (#47233) | **checked: no** | All three filters use OTTL condition keys only. Proven on the binary: live config validates exit 0; the same config with a legacy `metrics.include` injected into `filter/drop-envoy-cluster-metrics` fails on 0.167.0 with `'metrics' has invalid keys: include` (section 1.3). `cumulative_to_delta`'s own `include: match_type: regexp` is a different component and is unaffected (validate passes, startup passes). |
| core BREAKING `pkg/exporterhelper`: remove migration of the legacy persistent-queue metadata format (`ri`/`wi`/`di`) (#15640) | **checked: no** | Consolidated format is written since v0.130.0. The live pod's start on 2026-12-20T17:22Z logged `Initializing new persistent queue` + `Successfully migrated to consolidated metadata format` for ALL FOUR exporters, so every current queue was initialised by 0.166.0 in the consolidated format (this replaces the 2026-12-14 reading, when only `elasticsearch/traces` logged it). Proven on the binaries: 0.167.0 opened a queue written by 0.166.0 and delivered all 50 undelivered records (section 1.3). |
| **`file_storage` compaction incl. `cleanup_on_start`** (our setting since ca5e51906; no 0.167.0 changelog entry) | **checked: unchanged** | `extension/storage/filestorage/{config,extension,client,factory}.go` are byte-identical between v0.166.0 and v0.167.0. At start, before the exporters open their queues, it deletes only files matching `tempdb*` in the compaction directory; the queue files are named `exporter_elasticsearch_*` and are not matched. Proven on the binary with a control (section 1.3). |
| core BREAKING `pkg/configtls`: reject server TLS with `ca_file` but no `client_ca_file` (#16445) | no | no server TLS anywhere in our config. |
| core DEPRECATION `processor/batch` (#12022) | **yes (log only)** | Pipelines keep working; the binary logs `The batch processor is deprecated. Use exporter-level batching or the queue_batch processor.` once per pipeline instance — measured 8 lines on the real binary, plus the 7 pre-existing `Pipeline has both a batch processor and an exporter with batching enabled` warns. EXPECTED, not a failure. Migrating off `batch` is a separate change (follow-up, not this window). |
| releases-repo BREAKING: attributes/resource/span processors, Jaeger/Zipkin removed from the **core** distribution (#1784, #1683) | no | we run `opentelemetry-collector-contrib`, which keeps them (our `resource/*` processors validate and start). |
| **S — contrib `exporter/elasticsearch`: "Add temporality support to sums in OTel mapping mode" (#52674 / commit 9270a55d05)** | **yes** | `datapoints/number.go`: `Temporality()` now returns `cumulative`/`delta` for Sum points (was `""`). Two effects: **(1)** `otelserializer/metrics.go` line 33 writes `"temporality":"cumulative"` into sum documents. ES side measured 2026-12-14: backing index `.ds-metrics-generic.otel-default-2026.12.13-000417` (index_mode `time_series`, template `metrics-otel@template`) has `dynamic: false` and NO `temporality` mapping, so the field stays in `_source` only — not indexed, not a TSDB dimension, no rejection. **(2)** `metricgroup/hasher.go` lines 122-124 add temporality to the document-grouping hash, so a cumulative sum and a gauge with the same timestamp/attributes/unit, previously packed into ONE document, now land in TWO. They cannot collide in TSDB: `_metric_names_hash` is a `time_series_dimension` (measured) and differs between the two. Net effect: **more metric documents per hour** (magnitude not knowable without running it; Prometheus-scraped exporters mix counters and gauges on identical label sets). Baseline: 3.23M docs/h now, 3.31M a day earlier; ~2.0–2.1 GB/day; ES disk 61 % of 83.1 GB. Section 4.5 measures the change and has an explicit capacity threshold. |
| contrib `exporter/elasticsearch`: drop valueless number points, new `otelcol.elasticsearch.datapoints.dropped` metric (#53722); drop histograms with non-monotonic bounds (#53584) | yes (benign) | we already drop `FLAG_NO_RECORDED_VALUE` in `filter/drop-es-invalid-metrics`; the remainder used to become empty documents, now dropped and counted. Possibly a small DROP in F-405b2e70/F-76387378 counts — a credit this plan does not claim. |
| contrib `exporter/elasticsearch`: exemplars to `exemplars-*` (feature gate alpha, ES >= 9.6.0) | no | gate off by default; ES 8.19. |
| contrib TELEMETRY `exporter/elasticsearch` + `processor/filter` units `1` → `{request}`/`{document}`/`{datapoint}`/`{log}` (#34143) | **checked: no rename** | With `without_units: false` a unit change could rename series that `health-check.sh` line 6534 and `docs/sops/monitoring.md` line 434 read (`otelcol.elasticsearch.docs.processed_total`). Curly-brace annotation units add no suffix. Proven: the set of self-telemetry metric names scraped from :8888 after an identical startup + OTLP input on 0.166.0 and 0.167.0 is byte-identical (40 = 40 names, `diff` exit 0; section 1.3). |
| contrib `exporter/prometheus`: `KeepIdentifyingResourceAttributes` → beta; `add_metric_suffixes` removed | label-only | Changes `target_info` labels on `prometheus/hwerrors` (:8889) only; we set no `add_metric_suffixes`. No alert rule reads `target_info` from :8889; the `talos_kernel_*` series (net_peer_ip label) are unchanged. |
| contrib `extension/health_check`: apply `auth`/`cors`/... (#54236) | no | none configured; probe `/` on 13133 returned 200 on the real binary. |
| contrib `pkg/ottl` fixes (list/map literals, GetXML, data race); `processor/cumulative_to_delta` exp-histogram zero_count reset; `processor/transform` → stable | bug fixes | our OTTL (`delete_key`, `IsMap`, `IsMatch`, `Concat`, `IsString`) parses on 0.167.0 (validate + startup). |

**Repo correction (pre-existing, NOT caused by this bump; report to operator):** in the startup rehearsal with ES
unreachable (connection refused), BOTH 0.166.0 and 0.167.0 logged `Exporting failed. Dropping data.` from
`exporterhelper/internal/queue_sender.go:57` for `elasticsearch/logs` and `elasticsearch/metrics` (2 lines each binary, 1 item
each) about 40 s after enqueue. The configmap comment claims a downstream outage "BUFFERS to disk and drains when ES
returns". That holds at least not for a connection-level failure. This is already tracked as the open finding
**F-13186e20** (status new, first_seen 2026-12-14); it is identical on both versions, so it neither blocks nor is fixed by
this plan.

### 1.3 Evidence on the real 0.167.0 binary (re-run 2026-12-22 on the ca5e51906 config)

macOS darwin_arm64 release tarballs from releases-repo, SHA-256 equal to the GitHub release asset digests (0.166.0
`b7d9e47c…adad`, 0.167.0 `0b4da1f3…b798`). No container runtime is needed. Live `otel.yml` from
`configmap/edot-collector-config`: sha256 `37ca381e…e1b8`, 27,392 B. For the start runs only the ES endpoint (a local fake ES
answering as 8.19.20), the listen addresses (loopback) and the queue directory (scratch) were substituted.

| run | 0.166.0 | 0.167.0 |
|---|---|---|
| `otelcol-contrib validate` on the live config (`ES_PASSWORD=dummy`) | exit 0 | **exit 0** |
| NEGATIVE control: legacy `metrics.include` added to one filter | exit 1 (`cannot use ... at the same time`) | **exit 1** (`'metrics' has invalid keys: include`) |
| NEGATIVE control: `cleanup_on_start` misspelled | exit 1 (`'compaction' has invalid keys`) | **exit 1** (same) |
| START, POST 50 OTLP logs + sum + gauge | ready 1, es_connected 4, 50/50 logs delivered | **ready 1, es_connected 4, 50/50 logs delivered**, 0 error lines |
| `finished compaction` at start / `cleanup errors` | 4 / 0 | **4 / 0** |
| 2 planted `tempdb*` files + 1 unrelated file in the queue dir | both removed, unrelated file kept | **both removed, unrelated file kept** |
| CONTROL: same with `cleanup_on_start: false` | not run | both `tempdb*` files still there (so the setting does the work) |
| sum document `temporality` | absent | **`cumulative`** (gauge: absent) |
| self-telemetry metric NAME set from :8888, identical input | 35 names | **35 names, no difference** |
| POSTed `envoy_cluster_x` filtered; health `/` | counted 1; 200 | **counted 1; 200** |
| warn lines | 7× double-batching | 7× double-batching + **8× `batch processor is deprecated`** |

Queue hand-over, one queue directory, collector killed with SIGKILL each time while ES was not answering:

| step | result |
|---|---|
| 0.166.0 holds 50 undelivered logs -> killed -> **0.167.0 starts on that queue (the upgrade)** | 50/50 delivered |
| 0.167.0 holds 50 undelivered logs -> killed -> **0.166.0 starts on that queue (the rollback)** | 50/50 delivered |

**Not proven by this rehearsal:** the linux/amd64 image itself; TLS and login against the real ES; compaction of a large
(GB-size) queue and its memory peak on 0.167.0; UDP input on the four `udp_log` receivers (they bound, nothing was sent). The
size of the extra document split is also not shown: in this input the sum and the gauge were already separate documents on
0.166.0. Section 3 step 4 and section 4 gate on the live values.

### 1.4 Baselines (2026-12-22 about 03:50 CET; window agent re-measures in section 2.4)

- `sum(increase(otelcol_exporter_sent_log_records_total[15m]))` = 56,437 (31,813 on 2026-12-14; it varies about 2x).
- `sum(increase(otelcol_exporter_sent_metric_points_total[15m]))` = 2,064,201.
- `otelcol.elasticsearch.docs.processed_total` rate 1h: success 1,006/s, failure_store 0.013/s, failed_client 0. Over 6h:
  failure_store 147, failed_client 2,156. The failed_client docs are ONE burst in the 15 min before 2026-12-21 23:12Z
  (2,227; no other in 24h), cause not investigated. A burst inside the 6h base loosens gate 4.2, see section 2.4.
- ES `metrics-generic.otel-default` `_count` over the last hour: 3,425,106 (3,225,537 on 2026-12-14).
- `temporality` in `_source` on 0.166.0: newest 1,000 docs = 983 `<none>` + 17 `delta`, **0 `cumulative`** (2026-12-14:
  10,000 docs = 9,969 + 31 `delta`, 0 `cumulative`). The `delta` ones are the `cumulative_to_delta` histograms. Section 4.3
  therefore counts `cumulative` ONLY: 0.166.0 never writes it, 0.167.0 does.
- kmsg per-node arrival (.11/.12/.13): `[15m]` kmsg 30/5/30, service 45/12/54; `[70m]` kmsg 140/29/140. On 2026-12-14 .13 was
  absent from a 15-min window while healthy, so only a window holding an hourly heartbeat ([70m]) is guaranteed non-empty for
  a live sender.
- ES disk 59 % (49 / 83.1 GB).
- Queue PVC: 69 MB used of 10Gi (it was 100 % full before 2026-12-20, F-910546c1).
- Collector memory: 118 MiB now, peak 462 MiB since the 2026-12-20 start, limit 1Gi. That peak is close to the old 512Mi limit.
- Live 0.166.0 pod log: 4× `Connected to Elasticsearch`, 1× `Everything is ready`, 4× `finished compaction` at start.

### 1.5 Why `risk: medium`

Config-compatible and validated, so a crash-loop is not expected; but the blast radius (all cluster telemetry, kernel
error alerting) is cluster-wide during the roll, the kmsg sender stall after a roll is a known recurring failure, and the
sum-document split is a real storage-volume change on an ES that has been near capacity before. Rollback is a clean revert.

## 2) Pre-checks

All commands read-only. Work dir: `W=/private/tmp/claude-501/edot-0167 && mkdir -p $W`.

**2.1 Premises + tag gate.**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py edot-collector-0.167.0 --require-premises     # all PASS, no REFUSED
gh pr view 733 --json state,mergeable,mergeStateStatus,files --jq '.state,.mergeable,.mergeStateStatus,[.files[].path]'
# PASS: OPEN / MERGEABLE / CLEAN / ["kubernetes/apps/monitoring/edot-collector/app/deployment.yaml"]
# FAIL modes: Renovate RE-TARGETED the PR (title no longer 0.167.0) -> STOP, plan is stale (plan-refine);
#             a second file in the diff -> STOP and read it.
gh pr view 733 --json title --jq .title       # must still read "( 0.166.0 → 0.167.0 )"
curl -s https://hub.docker.com/v2/repositories/otel/opentelemetry-collector-contrib/tags/0.167.0 \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['digest']);print('amd64' in [i['architecture'] for i in d['images']])" \
  | tee $W/target-digest.txt
# PASS: sha256:f563e1c93442c64c14b6922c9ec92ef611b74af509987e17014e685d64f2b8d0 and True.
# A DIFFERENT digest = tag was re-pushed upstream: STOP, re-run 2.3 before proceeding.
head -1 $W/target-digest.txt > $W/target-digest
```

**2.2 No conflicting work in flight.** No other plan in `conflicts_with` runs this window
(`.venv/bin/python3 runbooks/maintenance-plan.py --open`), and no other
monitoring change landed in the last 12 hours:

```bash
git fetch origin main
git log origin/main --since='12 hours ago' --format='%h %s' -- kubernetes/apps/monitoring/
# PASS: empty. Any line = a monitoring change landed tonight (Step 0 or another plan): postpone this plan, or wait until that
# change is verified and re-take the 2.4 baselines. Open PRs alone do not block: on 2026-12-22 #725 (grafana), #735
# (kube-prometheus-stack) and #778 (headlamp) also touch this path and are merely open.
# Known-bad, measured 2026-12-22 04:00 CET: prints 6f043f465 (busybox digest in kmsg-heartbeat-daemonset.yaml).
```

**2.3 Re-validate if the config or tag moved** (premise `config-is-the-one-validated-on-0.167.0` failed, or 2.1 digest
differs). Re-run the section 1.3 rehearsal on the binary from
`https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v0.167.0/otelcol-contrib_0.167.0_darwin_arm64.tar.gz`
(extract into its own empty dir under `$W/bin`). Last done 2026-12-22 for ca5e51906:

```bash
kubectl get cm -n monitoring edot-collector-config -o jsonpath='{.data.otel\.yml}' > $W/live-otel.yml
ES_PASSWORD=dummy $W/bin/otelcol-contrib validate --config=$W/live-otel.yml; echo "exit=$?"        # PASS: exit=0
python3 -c "
s=open('$W/live-otel.yml').read(); a='''  filter/drop-envoy-cluster-metrics:
    error_mode: ignore
    metrics:
'''
assert s.count(a)==1; open('$W/neg1.yml','w').write(s.replace(a,a+'      include:\n        match_type: strict\n        metric_names: [x]\n'))"
ES_PASSWORD=dummy $W/bin/otelcol-contrib validate --config=$W/neg1.yml 2>&1 | grep -ci "invalid keys: include"
# PASS: 1 (proves validate CAN fail on this binary). 0 = the negative control is broken; do not trust the positive.
# A config change that touches the queue, compaction or an exporter also needs the start + queue hand-over runs of section 1.3.
```

**2.4 Baselines (record, gate on them in section 4).**

```bash
P=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query
q(){ kubectl get --raw "$P?query=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$1")" \
     | python3 -c "import sys,json;[print(r['metric'],r['value'][1]) for r in json.load(sys.stdin)['data']['result']]"; }
q 'sum(increase(otelcol_exporter_sent_log_records_total[15m]))'                    | tee $W/base-logs.txt   # 30k-56k; < 1000 = already degraded: STOP
q 'sum by (outcome) (increase({__name__="otelcol.elasticsearch.docs.processed_total",outcome!~"success|retried"}[6h]))' | tee $W/base-rejects.txt
# 2026-12-22: failed_client 2156 (one burst), failure_store 147. If failed_client > 0 here, gate 4.2 against a 1h base instead.
q 'kubelet_volume_stats_used_bytes{persistentvolumeclaim="edot-collector-queue"}'  | tee $W/base-queue.txt
# PASS: < 5000000000 (69300224 on 2026-12-22). At or above = backlog or orphaned temp files again: STOP. on_start compaction
# needs free space for a second copy, and a full PVC is exactly the F-910546c1 failure. Empty output = not measured = STOP.
PW=$(kubectl get secret -n monitoring elasticsearch-es-elastic-user -o jsonpath='{.data.elastic}' | base64 -d)
es(){ kubectl exec -n monitoring elasticsearch-es-default-0 -c elasticsearch -- curl -sk -u "elastic:$PW" -H 'Content-Type: application/json' "https://localhost:9200$1" ${2:+-d "$2"}; }
es '/metrics-generic.otel-default/_count' '{"query":{"range":{"@timestamp":{"gte":"now-1h"}}}}' | tee $W/base-docs-1h.json   # ~3.4M
es '/_cat/allocation?h=disk.percent'                                                       | tee $W/base-disk.txt       # 59 on 2026-12-22; >= 75 = postpone (section 4.5 headroom)
# kmsg per-node baseline (the same queries section 4.4 gates on), recorded for attribution:
q 'sum by (net_peer_ip) (count_over_time(talos_kernel_kmsg_lines_total[15m]))'   | tee $W/base-kmsg-15m.txt
q 'sum by (net_peer_ip) (count_over_time(talos_service_kernel_lines_total[15m]))' | tee $W/base-svc-15m.txt
# 2026-12-14 09:10 CET: kmsg 30/1/3, service 54/1/8 (.11/.12/.13); 09:18 CET: kmsg 30/2/absent, service 52/5/absent.
# HARD PRE-GATE (a sender already dead must not be blamed on the roll): every node absent from base-kmsg-15m.txt is
# re-checked over a window that holds the hourly heartbeat:
q 'sum by (net_peer_ip) (count_over_time(talos_kernel_kmsg_lines_total[70m]))'   | tee $W/base-kmsg-70m.txt
# PASS: all three of 192.168.55.11/12/13 present with >= 1 (2026-12-14: 140/4/16).
# A node absent or 0 here = its kmsg sender is ALREADY stalled: POSTPONE this plan or recover first (section 5.3 path,
# heartbeat kick) — never start the roll on it. Known-bad, measured: evaluated at 2026-12-12T11:00Z (nuc14-01 stall)
# this query returns only .12 (13) and .13 (12) — .11 absent — so the gate fails on a real stall.
```

## 3) Steps (GitOps)

**1. Silence expected rollout noise + update marker.** All eight alertnames measured present once in
`kubernetes/apps/monitoring/kube-prometheus-stack/app/otel-collector-alerts.yaml` on 2026-12-14 and again 2026-12-22. Deliberately NOT
silenced: `Es*ExporterSeriesMissing`, `TalosKmsgSenderStalled` (`node-hardware-alerts.yaml`),
`TalosKernelLogsMissingFromNode` (`platform-alerts.yaml`) — a real disappearance or stalled sender must still page.

```bash
F=kubernetes/apps/monitoring/kube-prometheus-stack/app/otel-collector-alerts.yaml
for A in EdotCollectorDown OtelCollectorExportFailed OtelCollectorRecordsRefused OtelCollectorQueueFull EdotCollectorESAuthError EsMetricsIngestionStalled EsLogIngestionStalled EsExportQueueStuckFull; do echo -n "$A "; grep -c "alert: $A" $F; done
# every line must end in 1; a 0 = the name moved, fix the regex below first
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 9093:9093 >/dev/null 2>&1 & PF=$!; sleep 3
NOW=$(python3 -c "from datetime import *;print(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'))")
END=$(python3 -c "from datetime import *;print((datetime.now(timezone.utc)+timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%S.000Z'))")
curl -s -X POST localhost:9093/api/v2/silences -H 'Content-Type: application/json' -d '{
  "matchers":[{"name":"namespace","value":"monitoring","isRegex":false,"isEqual":true},
              {"name":"alertname","value":"EdotCollectorDown|OtelCollectorExportFailed|OtelCollectorRecordsRefused|OtelCollectorQueueFull|EdotCollectorESAuthError|EsMetricsIngestionStalled|EsLogIngestionStalled|EsExportQueueStuckFull","isRegex":true,"isEqual":true}],
  "startsAt":"'"$NOW"'","endsAt":"'"$END"'","createdBy":"maintenance-window-agent",
  "comment":"edot-collector 0.166.0->0.167.0 - expected rollout noise. auto-expires 2h"}' | tee $W/silence.json; echo
# PASS: {"silenceID":"..."}; empty = NOT silenced
kill $PF 2>/dev/null
runbooks/update-marker.sh add edot-collector monitoring 2 "0.166.0->0.167.0 bump"
```

**2. Merge PR #733** (the whole change; no config edit).

```bash
gh pr merge 733 --squash
git fetch origin main && git merge --ff-only origin/main
git log -1 --format='%H %s' -- kubernetes/apps/monitoring/edot-collector/app/deployment.yaml | tee $W/bump-commit
# PASS: subject contains "0.166.0 → 0.167.0"
grep -n "opentelemetry-collector-contrib:" kubernetes/apps/monitoring/edot-collector/app/deployment.yaml   # :0.167.0
date -u +%Y-%m-%dT%H:%M:%SZ > $W/merged-at
```

**3. Reconcile and WAIT UNTIL SETTLED.** The Flux Kustomization is in namespace `monitoring`. Reloader is not involved
(no ConfigMap change) so exactly one roll is expected; `Recreate` is load-bearing (RWO queue PVC) — do not hand-delete pods.

```bash
flux reconcile kustomization edot-collector -n monitoring --with-source
edot_settle() {  # no pending generation, ONE Ready pod, same pod for 90 s
  local last="" same=0 i G O R P
  for i in $(seq 1 90); do
    G=$(kubectl get deploy edot-collector -n monitoring -o jsonpath='{.metadata.generation}')
    O=$(kubectl get deploy edot-collector -n monitoring -o jsonpath='{.status.observedGeneration}')
    R=$(kubectl get deploy edot-collector -n monitoring -o jsonpath='{.status.readyReplicas}')
    P=$(kubectl get pods -n monitoring -l app=edot-collector -o name | tr '\n' ' ')
    if [ "$G" = "$O" ] && [ "$R" = 1 ] && [ "$(echo "$P" | wc -w | tr -d ' ')" = 1 ] && [ "$P" = "$last" ]; then same=$((same+1)); else same=0; fi
    last="$P"; [ "$same" -ge 9 ] && { echo "SETTLED gen=$G pod=$P"; return 0; }
    sleep 10
  done
  echo "NOT_SETTLED gen=$G observed=$O ready=$R pods=$P"; return 1
}
kubectl get deploy edot-collector -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'; echo   # :0.167.0
edot_settle
kubectl get pods -n monitoring -l app=edot-collector -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}' | tee $W/ready-ts; echo
```

**HARD GATE:** image `:0.167.0`, `SETTLED` (the label `app=edot-collector` matched the live pod 2026-12-14; a pod in
`CrashLoopBackOff`/`Pending`/two pods prints `NOT_SETTLED`), `ready-ts` after `merged-at`. `NOT_SETTLED` or a `Multi-Attach`
event → read `kubectl logs --previous` + `kubectl get events -n monitoring --sort-by=.lastTimestamp | tail`, then section 5.1.

**4. Startup-log gate NOW** (startup lines rotate out).

```bash
kubectl logs -n monitoring deploy/edot-collector > $W/startup.log
echo "ready=$(grep -c 'Everything is ready' $W/startup.log) es_connected=$(grep -c 'Connected to Elasticsearch' $W/startup.log) fatal=$(grep -ciE 'failed to get config|invalid keys|panic|invalid configuration|exec format' $W/startup.log) es401=$(grep -cE 'status 40[13]' $W/startup.log) version=$(grep -c 'service.version\": \"0.167.0' $W/startup.log)"
echo "compacted=$(grep -c 'finished compaction' $W/startup.log) compact_failed=$(grep -c 'compaction on start failed' $W/startup.log) cleanup_errors=$(grep -c 'cleanup error' $W/startup.log)"
kubectl get pods -n monitoring -l app=edot-collector -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'; echo
```

**HARD GATE:** `ready=1 es_connected=4 fatal=0 es401=0 version>0`, `compacted>=4 compact_failed=0 cleanup_errors=0`, and
restartCount `0`. A failed on_start compaction is logged at error level and the collector may still start, so `ready=1` alone
does not cover it (`filestorage/extension.go`). `compact_failed>0` or `cleanup_errors>0` → read the lines, check
`base-queue.txt`, then section 5.1. (Live 0.166.0 log 2026-12-14 and 2026-12-22:
ready=1, es_connected=4 — one per ES exporter; on the rehearsal binary with ES unreachable es_connected was 0, so the count
can fail.) EXPECTED, not failures: 8 `batch processor is deprecated` warns and 7 `double batching` warns.

**5. Kick the kmsg heartbeat (second commit, only after gates 3+4).** The kmsg sender pins its UDP socket to the old pod
and often does not re-dial after a Recreate roll (2026-12-12: nuc14-01 dark ~4 h). Current anchor re-measured 2026-12-22
(unchanged by the busybox digest bump 6f043f465):
`        cberg.dev/kmsg-heartbeat-kick: "2026-11-09T2257"` (line 53).

```bash
REV="$(date -u +%Y-%m-%dT%H%M)"
python3 - "$REV" <<'EOF'
import sys,re
p='kubernetes/apps/monitoring/edot-collector/app/kmsg-heartbeat-daemonset.yaml'
t=open(p).read()
pat=re.compile(r'(        cberg\.dev/kmsg-heartbeat-kick: )"[^"]*"\n')
assert len(pat.findall(t))==1, "kick annotation anchor != 1 -> STOP"
open(p,'w').write(pat.sub(lambda m: m.group(1)+'"'+sys.argv[1]+'"\n', t))
EOF
git diff kubernetes/apps/monitoring/edot-collector/app/kmsg-heartbeat-daemonset.yaml
# MUST be exactly: -        cberg.dev/kmsg-heartbeat-kick: "2026-11-09T2257"
#                  +        cberg.dev/kmsg-heartbeat-kick: "<REV>"
MSG=$W/msg-kick-$(date +%s).txt
printf '%s\n' "chore(monitoring): kick kmsg-heartbeat after edot-collector 0.167.0 roll (plan edot-collector-0.167.0)" "" "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" > "$MSG"
git commit --only kubernetes/apps/monitoring/edot-collector/app/kmsg-heartbeat-daemonset.yaml -F "$MSG"
git show --stat HEAD; git log -1 --format=%s     # one file; subject must be YOURS, amend before push if not
git push origin main
flux reconcile kustomization edot-collector -n monitoring --with-source
kubectl rollout status ds/kmsg-heartbeat -n monitoring --timeout=180s     # 3 fresh pods, one per node
date -u +%s > $W/kick-ts      # each fresh heartbeat pod writes ONE line into its node's kmsg at start, then sleeps 3600 s
```

**6. Wait 15 minutes** after `ready-ts` so every `[15m]` window in section 4 lies after the roll. Section 4.4 has its
own clock (2..14 min after `$W/kick-ts`): if that interval would close before 4.0-4.3 are done, run 4.4 first.

## 4) Verification

`P`, `q`, `es` as defined in section 2.4.

**4.0 The new binary is serving.**

```bash
LIVE_ID=$(kubectl get pods -n monitoring -l app=edot-collector -o jsonpath='{.items[0].status.containerStatuses[0].imageID}')
case "$LIVE_ID" in *"$(cat $W/target-digest)") echo DIGEST_OK ;; *) echo "DIGEST_MISMATCH $LIVE_ID" ;; esac
q 'count(target_info{job="edot-collector","service.version"="0.167.0"})'
```
PASS: `DIGEST_OK` (fails with the 0.166.0 digest `3e18fe04…` if the old pod is still serving) and `1`.

**4.1 Telemetry FLOWS.** `q 'sum(increase(otelcol_exporter_sent_log_records_total[15m]))'` and
`q 'sum(increase(otelcol_exporter_sent_metric_points_total[15m]))'`. PASS: logs ≥ 50 % of `base-logs.txt` and metrics
> 0. Log volume varies about 2x by itself (section 1.4): between 25 % and 50 %, run the same query with `offset 1d` and pass if
logs are ≥ 50 % of that value. A stalled exporter reads 0/empty → FAIL (empty result counts as FAIL).

**4.2 ES is not silently REJECTING.**
`q 'sum by (outcome) (increase({__name__="otelcol.elasticsearch.docs.processed_total"}[15m]))'`
PASS: `outcome="success"` present and non-zero (the series MUST exist — empty means the self-telemetry name changed despite
section 1.3, which is itself a FAIL because `health-check.sh` reads it), and `failed_client`/`failed_server` + `failure_store`
not above 3× the per-15m share of `base-rejects.txt` (6h base ÷ 24; 1h base ÷ 4 if section 2.4 told you to use one). A new rejection class from the sum-temporality change would show here as
`failed_client`.

**4.3 Positive proof of the new code path (sum temporality).**

```bash
es '/metrics-generic.otel-default/_search?size=1000&_source_includes=temporality&sort=@timestamp:desc' \
   '{"query":{"range":{"@timestamp":{"gte":"now-5m"}}}}' \
 | python3 -c "import sys,json,collections;h=json.load(sys.stdin)['hits']['hits'];print(len(h),collections.Counter(x['_source'].get('temporality','<none>') for x in h))"
```
PASS: `cumulative` count > 0. `delta` does NOT count: 0.166.0 already writes `temporality: delta` on the cumulative_to_delta
histograms (section 1.4). Measured 2026-12-14 on 0.166.0: 1,000 docs `<none>`: 1000; 10,000 docs `<none>` 9,969 + `delta`
31, `cumulative` 0 — so this gate FAILS while the old binary is writing, and passes only once 0.167.0 serialises sums.

**4.4 Every node's kmsg sender survived the roll.**

`count_over_time`, not `increase()`: these counters hold sparse per-batch samples, and `increase()` over them reads 0 or
drops the series on healthy nodes (measured 2026-12-14: `increase(...[15m])` .11=2.04, .12=**0**, .13 absent, while
`count_over_time` over the same window gave 30/2 — reviewer earlier: increase .11=0/.13=0/.12 absent vs count 30/3/1).

Timing: run this between 2 and 14 min after `$W/kick-ts`, so the `[15m]` window holds the step 5 heartbeat line of every
node and lies entirely after `ready-ts`. A healthy QUIET node can be absent from a 15-min window that holds no heartbeat
(section 1.4), so evaluating outside that interval can false-fail.

```bash
echo "min since kick: $(( ( $(date -u +%s) - $(cat $W/kick-ts) ) / 60 ))"     # must be 2..14
q 'sum by (net_peer_ip) (count_over_time(talos_kernel_kmsg_lines_total[15m]))'
q 'sum by (net_peer_ip) (count_over_time(talos_service_kernel_lines_total[15m]))'
```
PASS: all three of `192.168.55.11/12/13` present with a value >= 1 in the FIRST (kmsg) query. Compare against
`$W/base-kmsg-15m.txt`/`base-kmsg-70m.txt` from section 2.4 (which already proved every sender alive before the roll, so a
missing node here IS attributable to the roll). A node present in the second (service-log) query but missing from the
first = stalled kmsg sender → section 5.3 (recovery, not rollback). Known-bad, measured: the same kmsg query evaluated at
2026-12-12T11:00Z (nuc14-01 stalled after the previous collector roll) returns .12 and .13 only, `.11` ABSENT — the gate
fails on exactly the failure it guards against.

**4.5 Capacity — the document split (section 1.2 row S).** Run ≥ 60 min after `ready-ts` (or in the next sweep):

```bash
es '/metrics-generic.otel-default/_count' '{"query":{"range":{"@timestamp":{"gte":"now-1h"}}}}'
es '/_cat/allocation?h=disk.percent'
```
PASS: docs/h ≤ 2.0× `base-docs-1h.json` (~3.4M → ≤ 6.8M) and disk.percent ≤ base + 5. Between 1.5× and 2.0×: PASS but
record it in the execution record and open a finding (ILM/retention review). > 2.0× or disk +5 pt within the hour: section 5.1.

**4.6 The un-silenced guard rules are loaded and evaluating (gate) + their state (informational).** These four were
deliberately NOT silenced in step 1. An absence-alert check right after the roll cannot prove anything: the
`*ExporterSeriesMissing` rules need `for: 15m` of absence, and `TalosKmsgSenderStalled` compares `[30m]` windows with
`for: 10m`, so it cannot fire before ~40 min after the roll (4.4 is the real kmsg gate). What CAN be gated now is that each
rule exists and evaluates cleanly against the new collector's series:

```bash
R=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules
for N in EsMetricsExporterSeriesMissing EsLogExporterSeriesMissing TalosKmsgSenderStalled TalosKernelLogsMissingFromNode; do
  kubectl get --raw "$R?type=alert" | python3 -c "
import sys,json
n=sys.argv[1]; rs=[r for g in json.load(sys.stdin)['data']['groups'] for r in g['rules'] if r['name']==n]
print(n, 'NOT_FOUND' if not rs else ' '.join('health=%s state=%s' % (r['health'], r['state']) for r in rs))" "$N"
done
```
PASS (gate): four lines, each `health=ok`. FAIL: any `NOT_FOUND` (rule name moved/renamed — fix the plan before trusting
the silence scope) or `health=err`/`unknown`. Known-bad, measured 2026-12-14: the previously-written name
`EsLogsExporterSeriesMissing` prints `NOT_FOUND`; the four real names print `health=ok state=inactive`.
INFORMATIONAL (record, do not gate): the `state=` values. `firing`/`pending` on a `*ExporterSeriesMissing` rule later in the
window = the series really vanished → section 5.1; `TalosKmsgSenderStalled` pending/firing ~40 min after the roll →
section 5.3.

## 5) Rollback

**5.1 Primary — revert the bump commit.**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git fetch origin main && git merge --ff-only origin/main
SHA=$(cut -d' ' -f1 $W/bump-commit)
git revert --no-edit "$SHA"            # touches only deployment.yaml (image back to :0.166.0)
git show --stat HEAD; git log -1 --format=%s
git push origin main
flux reconcile kustomization edot-collector -n monitoring --with-source
edot_settle      # from section 3 step 3
kubectl get deploy edot-collector -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'; echo   # :0.166.0
```
Confirm back: section 3 step 4 gate (expect ready=1, es_connected=4) and 4.1/4.2 on 0.166.0; the 4.3 sample returns to
no `cumulative` (documents written by 0.167.0 in the meantime keep their unindexed `temporality` field — harmless). Then
re-run step 5's heartbeat kick and 4.4 (the revert is another Recreate roll). Leave a comment on PR #733's merge noting the revert.

**5.2 Queue compatibility (the forward-only check).** 0.167.0 only removed the READ path for the legacy format; it writes the
consolidated format, which 0.166.0 itself writes and reads. Rehearsed 2026-12-22: 0.166.0 opened a queue left by a killed
0.167.0 and delivered 50 of 50 undelivered records (section 1.3). `cleanup_on_start` is valid on 0.166.0 too, so the config stays
as it is in a revert. If the reverted pod logs `persistent_queue` errors or
`Initializing new persistent queue` for logs/metrics/syslog (normal only for a queue that never held an item, e.g. traces), the buffered backlog is lost (at most minutes of data at the time
of the roll, since the queue is normally ~empty); do not delete the PVC — record it and continue.

**5.3 kmsg sender stalled on a node (from 4.4)** — recovery, not rollback: re-run the step 5 heartbeat kick once; if the node
is still absent after 15 min, follow `docs/troubleshooting/node-reboot-observability.md` (sender re-dial) with the operator.
Never roll the collector again to "fix" it.

**5.4 Restore alert state (either outcome):** expire the silence in `$W/silence.json`
(`curl -X DELETE localhost:9093/api/v2/silence/<id>` via the port-forward) and
`runbooks/update-marker.sh clear edot-collector` (verbs: add|clear|list|check; prints `cleared 1 marker(s) for
edot-collector`).

## 6) Interference notes

- **Telemetry blackout ~1 min** during the Recreate roll: every namespace's OTLP producers (otel-operator daemon collectors)
  buffer/retry; UDP syslog/kmsg lines sent during the gap are LOST (connectionless). Run outside sweep/retro times.
- **Do not combine** with any kube-prometheus-stack, otel-operator, Grafana, Elasticsearch/ECK, Longhorn, Talos or Envoy
  Gateway change in the same window (frontmatter `conflicts_with`); Step 0 safe updates touching `kubernetes/apps/monitoring/`
  the same night → postpone this plan (section 2.2).
- **Kernel-error alerting is blind** on any node whose kmsg sender stalls until step 5/5.3 completes; the service-log channel
  (5173) also counts kernel lines and re-dials, so `talos_kernel_storage_errors` keeps working through it.
- **ES storage**: section 4.5 is the only place the sum-document split shows; the next sweep's ES capacity checks will see it too.
- **Follow-ups (not this window):** migrate off the deprecated `batch` processor to exporter-level batching; the
  pre-existing "Exporting failed. Dropping data." on ES connection failure is open finding F-13186e20 (section 1.2 repo
  correction); the stale `otel/opentelemetry-collector-contrib` deny rule in `runbooks/auto-update-policy.yaml` (its own
  removal condition is met, section 1.1) is an operator repo correction — until it is removed every future collector bump
  is policy-held.
- **Cilium / CoreDNS / Flux:** never in the same window as `cilium-1.20.6` (it declares `exclusive: true`, so no entry here is
  needed). `coredns-1.50.10` and `flux-fleet-0.65.0` are not declared conflicts: run them only after this plan is verified, or
  finish and verify them first.
- No HA restart, no reboot, no CIFS/PVC deletion, no Authentik/gateway change.
