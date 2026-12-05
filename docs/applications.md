# Application Inventory

> Maintained manually. Update when deploying or removing applications.
> Run `python3 runbooks/doc-check.py` to detect apps missing from this inventory.
> For version status, see `runbooks/version-check-current.md`.

---

## Summary

> Counts are per DOCUMENTED app row below. A standalone datastore that exists
> only to back one app (`penpot-db`, `superset-pg18`, `paperless-db`,
> `authentik-pg`) is documented inside its parent's row and NOT counted
> separately, and `network/external/` + `network/internal/` are grouping
> directories, not apps.

| Namespace | App Count |
|-----------|-----------|
| ai | 11 |
| home-automation | 21 |
| databases | 13 |
| monitoring | 15 |
| office | 11 |
| media | 6 |
| download | 2 |
| kube-system | 11 |
| storage | 2 |
| cert-manager | 1 |
| network | 5 |
| default | 2 |
| flux-system | 2 |
| backup | 8 |
| security | 2 |
| my-software-development | 4 |
| my-software-production | 9 |
| my-software-showcase | 15 |
| ci-runner | 3 |
| arc-system | 2 |
| arc-build | 3 |
| **Total** | **147** |

---

## AI (`ai`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| open-webui | Chat interface for AI models (LLM frontend) | External | AI |
| phonon-tts | In-cluster text-to-speech (Phonon 40m multilingual, CPU): German Jette (OpenClaw; Open WebUI uses Anton) + English Juniper; OpenAI `/v1/audio/speech` on :8000/:8001, Wyoming :10401/:10402. Serves OpenClaw voice notes, Open WebUI read-aloud, Home Assistant Wyoming TTS. Replaced the Mac mini Qwen3-TTS 2026-12-03. SOP `docs/sops/phonon-tts.md` | Internal (ClusterIP only) | - |
| librechat | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Multi-provider AI chat interface (Ollama via Mac Mini). Authentik OIDC SSO — local registration stays disabled; users are auto-provisioned on first OIDC login | None (decommissioned) | AI |
| openclaw | AI agent platform. Local-model fallback runs through the standalone `ollama-toolfix` Deployment — a translating proxy in front of the Mac Mini's Ollama instance (`python:3.14.10-slim`, no chart, plain manifest in `ollama-toolfix.yaml`) that rewrites `tool_calls[].function.arguments` from a JSON object to a JSON string, which Ollama's OpenAI-compatible endpoint requires but OpenClaw does not send. Without it the local fallback silently 400s on any tool call, which is nearly every turn — the family went fully dark on two prior Codex-quota lapses before this existed. | Internal | AI |
| anythingllm | Private RAG workspace with local AI | Internal | AI |
| mcpo | Model Control Plane Orchestrator | None — cluster-only Service; no HTTPRoute exists | AI |
| ai-sre | AI-powered SRE tooling | None — cluster-only Service; no HTTPRoute exists | AI |
| next-ai-draw-io | AI-assisted diagram editor (natural language → diagrams) | Internal | AI |
| paperclip | AI agent orchestration — multi-agent company management | Internal | AI |
| hermes-agent | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Self-improving AI agent with Telegram gateway and skill learning | None (decommissioned) | AI |
| oc8 | Self-hosted AI agent platform — seven Deployments (`oc8-backend`, `oc8-frontend`, `oc8-caddy` edge, `oc8-redis`, `oc8-worker`, `oc8-ingestion-worker`, `oc8-scheduler`). **We fork and build this one ourselves**: upstream ships no image, no chart and no CI, so the images are `ghcr.io/nachtschatt3n/oc8-backend` / `-frontend` (digest-pinned, tagged by source sha) and the chart is `deploy/helm/oc8` out of our fork. Because the chart hardcodes the DSN, host and an RWO PVC, those are corrected via `postRenderers` rather than values. Its Flux Kustomization **`dependsOn` `databases/oc8-db`** — a one-shot bootstrap `Job` (`oc8-db-init-v1a`, which uses `pgvector/pgvector:0.8.7-pg16` purely as a *client* image) that creates the role, database and `vector` extension inside the shared `databases/postgresql`. That Kustomization sets `wait: true`, because the backend's `alembic upgrade head` init container fails and back-offs the whole release if the schema is not already there. Per the Summary convention above, `oc8-db` is documented here in its parent's row rather than as an entry of its own, and is not counted separately. The worker crash-loops unless `OC8_SANDBOX_DRIVER` is set (upstream issue #8), so never drop that env when bumping. | Internal | AI |
| gods-eye-view | Live public data (aircraft, ships, satellites, quakes, fires, weather, CCTV) on a photorealistic CesiumJS 3D globe. **We build the image ourselves**: upstream (`bilawalsidhu/gods-eye-view`) ships none, so `nachtschatt3n/gods-eye-view` (default branch `cberg`) builds the latest upstream *release* weekly into `ghcr.io/nachtschatt3n/gods-eye-view:<ver>-b<YYYYMMDD>` (digest-pinned here). Runs the Vite **dev** server (v0.1.x only serves its `/api/*` providers there), which upstream calls unhardened — so the whole host sits behind Authentik forward-auth (`SecurityPolicy`, outpost `gods-eye-view-forward-auth`). Provider keys live in `secret.sops.yaml` (empty = keyless fallback); the in-app Provider Settings panel cannot write (read-only rootfs) by design. Cache is emptyDir. No OpenAI voice (endpoint hard-coded upstream). | External (Authentik forward-auth) | AI |

**External Ollama:** Mac Mini M4 Pro at `192.168.30.111` (not deployed in cluster)

---

## Home Automation (`home-automation`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| home-assistant | Central home automation platform | **External** — `hass.${SECRET_DOMAIN}` on `envoy-external` (public via cloudflared; its own auth + MFA, AR-004). Also a direct LB on 192.168.55.24 for LAN/mDNS integrations | Home Automation |
| esphome | ESP32/ESP8266 device management | Internal | Home Automation |
| node-red | Flow-based automation and integrations | Internal | Home Automation |
| frigate-nvr | AI-powered network video recorder (Intel NPU / OpenVINO) | Internal | Home Automation |
| scrypted-nvr | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Additional video management platform | None (decommissioned) | Home Automation |
| solarfocus-scraper | Solarfocus pellet^top heater scraper (VNC + OCR → MQTT with HA auto-discovery) — source: [github.com/nachtschatt3n/solarfocus-scraper](https://github.com/nachtschatt3n/solarfocus-scraper) | Internal (Authentik forward-auth, status UI) | Home Automation |
| pallet-price-monitor | Twice-daily ETL of German wood-pellet prices (PLZ 65520 / 6 t loose ENplus A1) plus leading indicators (Destatis EPI, Eurostat trade, DWD HDD), news (agrarheute, Holzkurier, DEPV), substitute fuels (Heizöl), and step-change events (Toll Collect). Computes a weighted spot+structural buy/wait verdict, persists in shared Postgres, surfaces via Grafana + Superset, alerts via AlertManager Telegram on BUY. Source: [github.com/nachtschatt3n/pellet-price-monitor](https://github.com/nachtschatt3n/pellet-price-monitor) (private). | None — CronJob, no UI; no HTTPRoute | Home Automation |
| zigbee2mqtt | Zigbee device integration via MQTT | Internal | Home Automation |
| mosquitto | MQTT broker for IoT communications | Internal (cluster) | — |
| music-assistant-server | Multi-room audio management + Alexa skill bridge (alexa-skill sidecar, digest-pinned) | Internal UI; External `music-api`/`music-stream` (Alexa endpoints via Cloudflare) | Home Automation |
| iobroker | IoT integration platform | External | Home Automation |
| n8n | Workflow automation | External | Home Automation |
| teslamate | Tesla data logger and analytics | Internal | Home Automation |
| mqttx-web | Web-based MQTT client | Internal | Home Automation |
| matter-server | Matter and Thread protocol server | Internal (cluster) | — |
| otbr | OpenThread Border Router (Matter/Thread) — re-enabled 2026-04-30 with Talos v1.13.0 (kernel 6.18.24 has `CONFIG_IPV6_MROUTE=y`) | Internal (cluster) | — |
| traccar | GPS/location tracking server | External | Home Automation |
| trmnl-ha | TRMNL e-ink display integration for Home Assistant | Internal (cluster) | — |
| dashcast | TECHO5 dashboard streaming server (headless Chrome renders HA dashboards, streamed to Echo Show screens over Noise-encrypted TCP 9555). Signs in to HA as a dedicated non-admin user. Source: [github.com/HuskerMinion/techo5](https://github.com/HuskerMinion/techo5) (`dashcast/`) | None — LAN-only LoadBalancer 192.168.55.32:9555 (not HTTP; no HTTPRoute; never port-forwarded) | — |
| wyoming-stt | Local speech-to-text **evaluation** (owner-approved 2026-12-05) for the Assist pipelines: official OHF-Voice wyoming-faster-whisper 3.10.1, `wyoming-parakeet` (Parakeet TDT 0.6B v3 int8, 2 replicas on different nodes + PDB, Wyoming :10300) and `wyoming-kroko` (Kroko streaming de/en, 1 replica, :10310); per-pod Longhorn model cache; `stt-bench` idle bench client (eval only); `wyoming-ov` = candidate engine **"Whisper Arc fast"** (F-21, 2026-12-05: Whisper large-v3-turbo INT8 via OpenVINO on the nuc14-02 Arc, 1 i915 slot, own Wyoming bridge with a 10 s encoder window, early final pass and VAD gate, :10330; packages and models on the PVC are checked against sha256 pins at start, nothing is downloaded). HA has three Wyoming config entries (Parakeet, Kroko, Whisper Arc fast), assigned to NO pipeline (HA Cloud STT stays). SOP `docs/sops/wyoming-stt.md` | None — ClusterIP only (unencrypted microphone audio) | — |
| zero-export-controller | Balcony PV zero-export controller (Tibber Pulse + OpenDTU via HA REST → per-inverter `number.set_value`) — holds grid at −50 W, caps summed feed at 800 W (Bagatellgrenze), live-tunable via HA helpers, killed by `input_boolean.solar_zero_export_enabled`. Source: [github.com/nachtschatt3n/tibber-openDTU-home-assitant-solar-monitor](https://github.com/nachtschatt3n/tibber-openDTU-home-assitant-solar-monitor) | None — cluster-only Service (/metrics ServiceMonitor); no HTTPRoute | — |

---

## Databases (`databases`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| postgresql | PostgreSQL database (shared cluster DB) | None | Databases |
| mariadb | MariaDB database (shared cluster DB). Server 13.1.1 on chart 28.1.5. The image is pinned **by digest** (Bitnami's free tier publishes no versioned tags) — the `image.tag` field is inert, so never read a version off it; see `docs/sops/mariadb-major-upgrade.md` before any major bump. | None | Databases |
| redis | Redis in-memory cache/queue | None | Databases |
| influxdb | InfluxDB time-series database | Internal | Databases |
| nocodb | NocoDB — open-source Airtable alternative | Internal | Databases |
| phpmyadmin | phpMyAdmin — MySQL/MariaDB admin UI | Internal | Databases |
| pgadmin | pgAdmin — PostgreSQL admin UI | Internal | Databases |
| redisinsight | RedisInsight — Redis GUI | Internal | Databases |
| memgraph | Memgraph — in-memory graph database (Cypher/Bolt) with Lab web UI | Internal | Databases |
| superset | Apache Superset — data exploration and visualization. **Auth model — read before touching credentials or rolling back:** the intended front door is **Authentik SSO via OIDC** (`AUTH_TYPE = AUTH_OAUTH`), but that setting does **not** disable Flask-AppBuilder's local `db` provider. `/api/v1/security/login` advertises `db` unconditionally (an unknown provider returns `Must be one of: db, ldap`), so **a valid db-provider password grants full Superset Admin while bypassing Authentik entirely** — no OIDC, no MFA, no Authentik audit trail. A `401` on that endpoint means "wrong password", never "no password path" — the general rule and the credential-free provider-enumeration check are in `docs/sops/sso-local-auth-bypass.md`. Consequently: **`init.createAdmin` is `false`** (set `dad8922c`) so the chart no longer (re)asserts a local admin on every upgrade, and admin credentials live **only in SOPS** (`secret.sops.yaml`) — never as a literal in a values file, this repo being public. **ROLLBACK CAVEAT — mandatory pre-condition:** the frozen `superset-pg` (17.11) backup set predates the 2026-09-08 rotation and therefore carries the *pre-rotation* FAB password hashes for **every** local db-provider Admin account (currently **two**: `admin` and `mu_adm`), and Helm history Secrets `v58`–`v61` likewise carried the pre-rotation rendered manifest — **those are now GONE** (`v58`/`v59` aged out of Helm's `maxHistory: 5`; `v60`/`v61`, which held `init.createAdmin: true` plus the full `adminUser` block, were deleted 2026-09-09), so **the Helm-history half of this caveat is CLOSED, and since 2026-09-11 the volume half is closed too — what remains is the **backup** half, now narrowed to a SINGLE retained `superset-pg-data` Longhorn backup (the other six were deleted 2026-09-11)**. **Restoring that data** — a **restore-from-backup** operation since 2026-09-11, when the volume itself was reclaimed (see below): there is no running `superset-pg` Deployment or Service to repoint at *and* no retained PVC left to bind, so recovery means restoring the single surviving Longhorn backup `backup-5876963a2bce454c` (SINGLE-COPY since 2026-09-11 — there is no second copy and no fallback) into a new volume and re-creating that Deployment from git history (`git show 9d10199c^:kubernetes/apps/databases/superset/app/pg-deployment.yaml`) — re-arms a credential whose plaintext was public for ~4.7 months and can never be un-published. **Any rollback across that boundary MUST reset the password for EVERY local db-provider account holding Admin — currently `admin` (rotated `dad8922c`, SOPS key `ADMIN_PASSWORD`) and `mu_adm` (rotated 2026-09-08 `0af4b8e5`, SOPS key `MU_ADM_PASSWORD`) — or disable those FAB users, as part of the rollback itself, before Superset serves traffic**. Enumerate accounts with `superset fab list-users` in-pod rather than assuming a single admin: provider enumeration alone cannot reveal how many accounts hold a usable local password — not as follow-up work. The same applies to any restore from a backup taken before 2026-09-08. Image **`apache/superset:6.1.0`**, upgraded from `5.0.0` on 2026-09-08 (plan `superset-6.1.0`: two majors of one-way alembic migrations plus a Flask-AppBuilder major — there is no image-tag rollback, only a DB restore). Metadata DB runs on the standalone **`superset-pg18`** Deployment + `superset-pg18` Service — Docker Official `postgres:18.6-alpine` (OCI-index digest-pinned), plain manifests in `pg18-deployment.yaml`/`pg18-pv.yaml`/`pg18-pvc.yaml`, on the `longhorn-static` volume `superset-pg18-data` (its Longhorn `Volume` CR, `pg18-longhorn-volume.yaml`, is hand-applied and deliberately out of `kustomization.yaml`). **`PGDATA` is pinned explicitly to `/var/lib/postgresql/data/pgdata`** — load-bearing, because `postgres:18` moved its default PGDATA and VOLUME; without the pin the datadir lands in the container's ephemeral layer while every ordinary check still passes (`docs/sops/postgres-major-upgrade.md`). **SQL Lab Redis auth:** chart 0.22.4 builds `RESULTS_BACKEND` from a Helm *value* (`cache.password`) while its siblings `CACHE_CONFIG`/`DATA_CACHE_CONFIG` read `env('REDIS_PASSWORD')` at runtime; we leave that value unset on purpose (public repo), so it rendered `password=""` and every SQL Lab query 500'd with "Authentication required." from 2026-08-17 to 2026-09-09. Fixed in `e351c722` via `values.config.resultsBackend`, the chart's raw-string escape hatch, which expresses the same runtime lookup. Cut over 2026-09-08 (plan `superset-pg-18.6`, ~4 min outage; 53/53 tables, 50 sequences, 127 indexes and 111 foreign keys diffed identical before the repoint, restart assertion passed twice). **`superset-pg` (`postgres:17.11-alpine`) — WORKLOAD RETIRED 2026-09-09 (`9d10199c`), DATA RETAINED.** The Deployment and Service are deleted (`pg-deployment.yaml` removed; it was idle, 0 client backends at teardown). `pg-pv.yaml`/`pg-pvc.yaml`/`pg-longhorn-volume.yaml` and the 20Gi `longhorn-static` volume `superset-pg-data` were kept for a time as a deliberately-orphaned rollback artifact, and were then **RECLAIMED 2026-09-11** by plan `superset-pg-decommission` — the manifests are deleted from the app folder and the PVC, PV and Longhorn `Volume` CR are gone from the cluster. That plan **IS** the "separate, explicitly-decided cleanup" this entry previously deferred to, so the earlier "do NOT treat it as an orphan to reclaim" instruction is **superseded, not ignored**. Its frozen Longhorn backup set was **TRIMMED TO A SINGLE BACKUP on 2026-09-11** (§7.2 of the plan — the "further step" this entry previously called still-undecided; it is now decided and executed). **The entire pre-pg18 restore path is now ONE object with no second copy anywhere: `backup-5876963a2bce454c`** (2026-09-09T03:04:08Z, 922,746,880 B, `Completed`). The six older dailies (09-03…09-08) were deleted: they predate the 5.0.0→6.1.0 alembic migration and carry the 5.0.0 schema, so they were restorable only alongside an image downgrade that does not exist — deleting them cost no rollback capability. They also predate the 2026-09-08 rotation, which is why they were not kept indefinitely on a share with no at-rest encryption. Verified on volume-reclaim day by restoring the surviving backup into a scratch volume and booting it: its `alembic_version` matched the live `superset-pg18` value exactly — **note that proof predates the sibling deletions** (`F-059aca4a`), so a fresh `runbooks/backup-restore-proof.py` drill is the outstanding confirmation that the surviving block set is complete. **Do NOT delete `BackupVolume/superset-pg-data-26df02ea`** — the surviving backup is owned by it and would cascade. **EXPIRY: retire this backup on or after 2026-12-08** (a full quarter on 6.1.0/pg18); until then it is the only pre-cutover metadata rollback that exists. That 17.11 instance was itself the 2026-08-19 cutover target (plan `superset-pg-cutover`, 47 tables / 2985 rows verified identical before the repoint). The chart-bundled bitnamilegacy PostgreSQL 14.17 was **retired 2026-09-05** (`90539942`, stage 4 `superset-pg-decommission`, after a 17-day soak): `postgresql.enabled: false` removed the `superset-postgresql` StatefulSet + Services + SA + PDB + NetworkPolicy. **`database.host: superset-pg18` and `cache.host: superset-redis-official` are pinned in the HelmRelease** because the chart's `wait-for-postgres`/`wait-for-redis` init containers read ONLY the chart-generated `superset-env` Secret, whose `DB_HOST`/`REDIS_HOST` default to `<release>-postgresql`/`<release>-redis-headless` — unset, every pod restart blocks 120 s on the dead host and exits 1. The DB pin landed as its own commit (`c4694b13`) ahead of the decommission, deliberately — and had to be moved AGAIN to `superset-pg18` in `f297f4b5`, because the 2026-09-08 cutover commit (`d9863640`) changed only `DB_HOST` in `secret.sops.yaml`, which reaches the MAIN containers and not the chart-generated `superset-env` the init gate reads. Both env sources must move in the same change set; see `docs/sops/container-dependencies.md`. Its data (the 20Gi `longhorn-static` volume `superset-postgresql-data`, plus `pv.yaml`/`data-pvc.yaml`/`longhorn-volume.yaml`) was retained at the time as a deliberately-orphaned rollback artifact, and was **RECLAIMED 2026-09-11** by plan `superset-pg-decommission` — the explicitly-decided cleanup this entry previously deferred to. Manifests deleted, PVC/PV/Longhorn `Volume` CR removed. **Its frozen backup set NO LONGER EXISTS — all seven were deleted 2026-09-11 (§7.2 of the plan). Do not go looking for a fallback here; there is none.** They were obsolete twice over: postgres 14.17 carrying a Superset ≤5.0.0 schema has no viable restore into today's 6.1.0 app, so the set had already been written off as unrecoverable before it was deleted. Its `BackupVolume/superset-postgresql-data-b3f40529` record remains but is empty (`lastBackupName: ""`, `dataStored: 0`). Cache/broker on the standalone `superset-redis-official` Deployment — official `redis:8.10.1-alpine`, bundled bitnamilegacy Redis retired 2026-08-17 (`cache.host` is set for the same init-container reason). | Internal | Databases |
| sweep-history | Postgres holding the operator-curated policy tables (`accepted_risks`, `slo_definitions`, `noise_suppressions`, `security_acceptances`) plus sweep findings/cycles and, since 2026-09-23, `media_audit_runs` (written by the `library-tools` audit CronJob's `persist` container). Edited via `runbooks/policy-cli.py`. | None | Databases |
| ninth-banner-feedback-db | Role + database `ninth_banner_feedback` on the shared `databases/postgresql` for The Ninth Banner feedback store, created by an idempotent one-shot init Job (`ninth-banner-feedback-db-init-v1a`, no DROP/DELETE; password from SOPS). No workload of its own. Added 2026-10-05. | None | – |
| ninth-banner-5-feedback-db | Role + database `ninth_banner_5_feedback` on the shared `databases/postgresql` for `ninth-banner-5` (The Ninth Banner v0.5 line on its own address): feedback + play statistics, kept apart from the main game's `ninth_banner_feedback` so the two never write or prune the same tables. Same idempotent one-shot init Job pattern (`ninth-banner-5-feedback-db-init-v1`, no DROP/DELETE; password from SOPS). Added 2026-11-17. | None | – |
| ninth-banner-preview-feedback-db | Role + database `ninth_banner_preview_feedback` on the shared `databases/postgresql` for `ninth-banner-preview` (the owner-only v0.6.x art-line preview): feedback + play statistics, kept apart from the live game's `ninth_banner_feedback` so the preview never writes or prunes the live tables. Same idempotent one-shot init Job pattern (`ninth-banner-preview-feedback-db-init-v1`, no DROP/DELETE; password from SOPS). Added 2026-11-25. **Kept, frozen** since the preview was retired on 2026-11-28 (no app writes to it; no drop; export or merge only on request). | None | – |

---

## Monitoring (`monitoring`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| kube-prometheus-stack | Prometheus + Alertmanager + rules | Internal | Monitoring |
| grafana | Dashboards and data visualization | Internal | Monitoring |
| uptime-kuma | Service monitoring and status pages | External | Monitoring |
| headlamp | Kubernetes web UI | Internal | Monitoring |
| eck-operator | Elastic Cloud on Kubernetes operator | None | — |
| elasticsearch | Elasticsearch cluster (via ECK) | None — cluster-only Services (`elasticsearch-es-http` et al.); no HTTPRoute of its own | Monitoring |
| elasticsearch-bootstrap | Initial ES index/ILM configuration Job (within `elasticsearch/` dir, no standalone directory) | None | — |
| edot-collector | Log collection and forwarding to Elasticsearch (EDOT). Includes the companion `kmsg-heartbeat` DaemonSet (busybox, `privileged` as the minimum for `/dev/kmsg`, no host namespaces) that writes one `cberg-kmsg-heartbeat` line per node per hour into the kernel ring buffer so `TalosKernelLogsMissingFromNode` can tell a dead kmsg sender from a quiet node; watched by `TalosKmsgHeartbeatNotRunning`. Also receives UDP log feeds via LB `edot-collector-syslog` (192.168.55.19): 5173 Talos service logs (sender live on all 3 nodes), 5174 UniFi syslog (sender not configured), 5175 UNAS syslog (sender unconfirmed, product support unverified), through the dedicated `elasticsearch/syslog` exporter (own 512 MiB queue); ingress to the pod is restricted by CiliumNetworkPolicy `edot-collector-ingress` (`networkpolicy-syslog.yaml`), tagged `service.name` = `talos-<service>`/`unifi`/`unas`; SOP `docs/sops/log-forwarding.md`. NAS reachability: `NasUnreachable*` in `nas-availability-alerts.yaml` | Internal — `envoy-internal` | — |
| otel-operator | OpenTelemetry Operator for collector management | None | — |
| kibana | Kibana log analytics UI | Internal | Monitoring |
| unpoller | UniFi metrics exporter for Prometheus | None | — |
| prometheus-pushgateway | Push endpoint for metrics from short-lived jobs (CronJobs/scripts) that cannot be scraped. | None | Monitoring |
| prometheus-blackbox-exporter | Synthetic DNS + HTTPS + TCP probes (chart 11.17.2 / blackbox v0.28.0, prometheus-community OCI). 10 `Probe` CRs: 2 answer-validating DNS probes against k8s-gateway 192.168.55.101, 4 HTTPS probes (internal and external ingress class representatives, `http-vaultwarden`, `http-andreamosteller-legacy`), 4 `tcp-techo5-ssh-*` SSH-banner liveness probes for the TECHO5 voice devices (module `tcp_ssh_banner`; alerts in `voice-assistants-alerts.yaml`). Emits `probe_success` — the SLI behind the `internal-dns-resolution` and `internal-ingress-availability` SLOs. Alerts in `kube-prometheus-stack/app/blackbox-exporter-alerts.yaml`. | None | — |
| sweep-dashboard | Web UI over the sweep_history DB — browse operator policy (`/policies/`) and sweep findings. JSON API at `/api/policies/{accepted-risks,slos,noise,security}`. | Internal | Monitoring |
| techo5-voice-exporter | HA-side Prometheus metrics for the TECHO5 voice assistants (3 Echo Shows + bedroom Dot): assist_satellite state/age, TECHO5 firmware build (house vs release), assist pipeline runs/errors/stage timings. Stdlib Python, image `ghcr.io/nachtschatt3n/techo5-voice-exporter` (GitHub Actions), dedicated HA token in SOPS. Headless (ServiceMonitor only). Alerts `voice-assistants-alerts.yaml`, dashboard Home -> Voice Assistants. Added 2026-12-05. | None | — |
| docs-site | Static MkDocs Material build of this repo's docs/SOPs/runbooks + interactive diagrams (`docs/diagrams/`). Init container clones the public repo and builds (mkdocs-material 9.7.7); nginx-unprivileged 1.31.5-alpine serves; refreshed nightly 05:30 via rollout-restart CronJob. | Internal | Monitoring |

---

## Office (`office`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| affine | Collaborative knowledge base and workspace | Internal | Office |
| nextcloud | Self-hosted cloud storage + collaboration. Cache, file locks and PHP sessions run on the standalone `nextcloud-redis` Deployment — official `redis:8.10.1-alpine`, no PVC, plain manifests in `redis-deployment.yaml` (the chart-bundled Redis subchart was retired 2026-08-19; its orphaned `longhorn-static` volume `redis-data-nextcloud-redis-master-0` was **deleted 2026-08-30** (`aa825d8f`); it held cache contents only). Metadata DB is still the bundled MariaDB subchart — replatform tracked as `bitnamilegacy-exit-nextcloud-db`. **A backing-service hostname change does not reach `notify_push` through the HelmRelease** — it reads the host persisted in `config.php`; see the note in `kubernetes/apps/office/nextcloud/app/notify-push.yaml`.  Real-time push (desktop/mobile client sync triggers) runs on the standalone `nextcloud-notify-push` Deployment — same `nextcloud:35.0.2` image kept in lockstep with the main server tag (the `notify_push` binary must match the server version), plain manifest in `notify-push.yaml`, port 7867. Collaborative editing runs on the standalone `nextcloud-whiteboard` Deployment (`ghcr.io/nextcloud-releases/whiteboard:v2.0.0`, plain manifest in `whiteboard-proxy.yaml`, websocket on port 3002). | **External** — `envoy-external` (server + whiteboard routes); no internal route | Office |
| mealie | Recipe manager and meal planner. Recipes imported from the Paperless-ngx recipe archive (`document_type=12`, 154 scans holding 159 cards) by `runbooks/mealie-import.py` — Paperless stays the archival source of truth and is never mutated. The importer re-extracts from the archived PDF with `pdftotext -layout` rather than reusing Paperless' flattened `content`, because the cards carry per-serving quantity columns that flat OCR collapses onto one line; the semantic parse is done by agents, not by Mealie's built-in AI importer (benchmarked at ~10 min/card against local Ollama for unusable output). See `runbooks/mealie-import.md`. Metadata DB runs on the standalone `mealie-pg` Deployment + Service — Docker Official `postgres:18.6-bookworm`, plain manifests in `pg-deployment.yaml`/`pg-pv.yaml`/`pg-pvc.yaml`, on the `longhorn-static` volume `mealie-pg-data` (its Longhorn `Volume` CR, `pg-longhorn-volume.yaml`, is hand-applied and deliberately out of `kustomization.yaml`; same for the app's own `mealie-data`). **Internet-facing** on the external ingress, gated by Authentik OIDC at the app rather than forward-auth at the edge, so the Mealie login page itself is publicly reachable (same posture as librechat). Access is restricted to the `mealie-users` Authentik group via `OIDC_USER_GROUP`. Shopping-list items push one-way into the Home Assistant `todo` list the household already uses. The Samsung Family Hub fridge (Chrome 108) needs a gateway-injected `toSorted` polyfill (`envoyextensionpolicy.yaml`); every Mealie bump is plan-lane only and must pass `runbooks/mealie-chrome108-scan.py` first (`docs/sops/mealie-family-hub-compat.md`). | External | Office |
| paperless-ngx | Document management with OCR. Document DB runs on the standalone `paperless-db` Deployment + `paperless-db` Service — Docker Official `mariadb:13.0.2` (rolling line, community support ends 2026-12-31; was 12.3.3 LTS until 2026-10-21), plain manifests in `db-deployment.yaml`/`db-pv.yaml`/`db-pvc.yaml`, on the 2-replica `longhorn-static` volume `paperless-db-data` (its Longhorn `Volume` CR, `db-longhorn-volume.yaml`, is hand-applied and deliberately out of `kustomization.yaml`). The chart-bundled MariaDB subchart and its generated Secret were retired 2026-08-19 (plan `bitnamilegacy-exit-paperless-db`); its rollback volume/PVC/PV `paperless-mariadb` was **deleted 2026-08-30** (`aa825d8f`), so no rollback floor exists — the live DB is the only copy. Cache runs on the standalone `paperless-redis` Deployment — official `redis:8.10.1-alpine`, no PVC. Server charset pinned `utf8mb4`/`utf8mb4_general_ci` (converted 2026-08-30 in `9cb10b76` after a 4-byte emoji in a mail subject broke every mail cycle on utf8mb3); this is the invariant checked in `docs/sops/paperless.md` §6a.  Scan intake QC runs on the standalone `scan-inbox-validator` Deployment — reuses the paperless-ngx image (ships python3 + pikepdf + qpdf, nothing extra to build), polls the SMB inbox the Epson ES-580W writes to, validates each scan (complete + valid PDF), and atomically moves good ones into the consume share. **Native AI (2026-08-24):** the `paperless-gpt`/`paperless-ai` sidecars were retired in favor of paperless-ngx 3.0.5's built-in AI module — `ai_enabled=True`, `llm_backend`/`llm_model`/`llm_endpoint` = `ollama`/`gemma4:26b-mlx`/`http://192.168.30.111:11434` (LLM suggestions), `llm_embedding_backend`/`llm_embedding_model`/`llm_embedding_endpoint` = `ollama`/`nomic-embed-text:latest`/same endpoint (RAG). This is **DB-stored config** (`paperless.models.ApplicationConfiguration`, singleton row), not GitOps — set/read via `manage.py shell` (use `gosu paperless`, never a bare/root exec). Vision-OCR has no native replacement; hard-to-OCR scans go through manual review (operator + Claude Code reading the page image) instead of an automated pipeline stage. See `docs/sops/paperless.md`. | External | Office |
| vaultwarden | Bitwarden-compatible password manager | **Internal** — `envoy-internal` only; it is NOT internet-facing | Office |
| actual-budget | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Personal finance management (budgeting, envelope method) | None (decommissioned) | Office |
| sure | Personal finance (accounts, budgets, investments, Contracts tracking w/ AI-enrichment, AI assistant) | Internal | Office |
| penpot | Design and prototyping platform | External | Office |
| omni-tools | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; no persistent volume). Productivity utilities collection | None (decommissioned) | Office |
| nextcloud-mcp | MCP server bridge for Nextcloud AI integration | Internal | Office |
| arag-web | ARAG health insurance data visualiser (Rails 8.1, SQLite, Solid Queue via Thruster). **Split-route auth (2026-09-11, `d1440d50`).** The web UI is gated: `SecurityPolicy office/arag-web-forward-auth` (`failOpen: false`, `headersToExtAuth: [cookie, accept, user-agent]`) targets HTTPRoute `office/arag-web` (`PathPrefix /`), with the login callback on `office/arag-web-authentik-outpost` (`PathPrefix /outpost.goauthentik.io`, never gated). **`/api` is a separate and DELIBERATELY UNGATED route** (`office/arag-web-api`) — do not gate it. The Mac-mini scraper pushes `POST /api/v1/sync` unattended every 14 days (on-demand mode since 2026-12-05: the emulator boots only for the cycle; health freshness window `HEALTH_FRESH_WINDOW_HOURS=360`) using `urllib.request` with an `Authorization: Bearer` header, no cookie jar and no OIDC, and its error path re-raises below HTTP 500, so a single redirect to Authentik would kill the ingest permanently with no retry. That prefix is authenticated inside the app by `Api::V1::BaseController#authenticate!`, which `secure_compare`s against `ARAG_SYNC_TOKEN` (Secret `office/arag-web-secret`); `GET /api/v1/health` is intentionally anonymous and exposes only sync freshness. A `SecurityPolicy` targets a whole `HTTPRoute` rather than one rule, which is why the split is two routes and not two rules. This supersedes AR-118, which had accepted the previously anonymous UI on a LAN-only basis. LAN-only (`envoy-internal`), never published externally. | Internal | Office |

> **Shared Sure API key — rotate in two places.** `openclaw` and `arag-web` both
> authenticate to `sure` with the **same** Sure API key (sent via the `X-Api-Key`
> header), stored in two SOPS secrets: `openclaw-secret` key `SURE_TOKEN` (`ai`
> namespace, used by the openclaw `sure` skill) and `arag-web-secret` key
> `SURE_API_KEY` (`office` namespace, used by arag-web's `SureSyncJob`). When the
> Sure key is rotated, **update both secrets together** — a stale key fails closed
> with a silent `401 unauthorized` on whichever consumer wasn't updated (this is
> exactly how the openclaw skill broke: its copy of the key was stale while
> arag-web's was current).

---

## Media (`media`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| immich | Self-hosted photo and video library — read-only external-library viewer over the NAS iCloud backup, Intel iGPU ML, Authentik OIDC SSO. See `docs/sops/immich.md`. | External | Media |
| jellyfin | Open-source media server | External | Media |
| plex | Plex media server | Internal | Media |
| makemkv | Blu-ray/DVD ripping utility | Internal | Media |
| memory-machine | Self-built (`ghcr.io/nachtschatt3n/memory-machine`, private) offline photo-memories app over ONE account's iCloud backup: web UI (Deployment, Authentik forward-auth restricted to two users) + nightly `memory-machine-sort` CronJob (02:30 Europe/Berlin: init → scan → pick → copy). Source `cifs-memory-machine-source` (read-only, `icloud-backup/andrea/photos`), output `cifs-memory-machine-output` (`media/memory-machine`, derived, not off-site), SQLite index + engine home on Longhorn static `memory-machine-data` (hand-applied Volume CR). OpenVINO on the Intel iGPU for the GPU-friendly models (faces/finder/picture stay on CPU; no OV model cache — its GPU export fails), sized to the pod via `MEMORYKEEPER_CPUS=8`/`WORKERS=4` (`FRESH_AFTER=60`, `MALLOC_ARENA_MAX=2`), 14Gi limit (2 × `gpu.intel.com/i915`, pinned to one node for the RWO volume). NetworkPolicy denies ALL egress — the app's startup self-check fails closed if outbound connects succeed. Alerts `memory-machine-alerts.yaml`. | Internal | Media |
| library-tools | Intake-watcher + audit + coverage + plex-fs-classifier + per-item-refresh + cleanup-nfos + organize + sidecar + episode-sidecar + rescan + cleanup CronJobs for the shared media library; ConfigMap-of-Python pattern. Scheduled: `media-intake-watcher` (every 30 min since 2026-09-28 — automatic JDownloader intake via `intake.py`: classify, confident-TMDb naming, ffprobe dedupe into `_duplicates/`, rename-only moves, sidecars, verified cleanup, folder-scoped rescan; kill switch `INTAKE_APPLY=0`; alerts `media-intake-alerts.yaml`; daily digest to the OpenClaw briefing via `runbooks/media-intake-digest.py`), `media-metadata-coverage` (hourly), `media-per-item-refresh` (6-hourly), `media-plex-fs-classifier` + `media-library-audit` (daily), `media-cleanup-nfos` (weekly). Suspended templates, invoked on demand: `media-organize`, `media-sidecar`, `media-episode-sidecar`, `media-cleanup`, `media-rescan` (folder-scoped only via `RESCAN_PATHS`; full-library scans removed because they locked Jellyfin's SQLite). `media-episode-sidecar` (`episode_sidecar.py`, added 2026-08-15) writes per-EPISODE `.nfo` for one show, dry-run by default and never deletes — it is **not** `media-sidecar`, which unlinks every `.nfo` in its target folder first. Owned by the `media-manager` sub-agent; standard in `docs/sops/media-library-standards.md`. Since 2026-09-23 `media-library-audit` persists each run's `AUDIT_RESULT_JSON` line into `sweep_history.media_audit_runs` via a `persist` psql container (secret `media-audit-db`, copies of the sweep-history DSNs). | Internal — the `media-dashboard` HTTPRoute on `envoy-internal` lives in this folder; the CronJobs themselves have no UI | — |
| media-dashboard | Internal status dashboard with live intake queue + recent jobs + trigger buttons (Run Audit, Run intake now, Refresh coverage; the full-library rescan button was removed 2026-09-28). Part of `library-tools`. Audit summary is read from `sweep_history.media_audit_runs` (pg8000 pip-installed at start, `READER_DSN` from secret `media-audit-db`), with the audit pod's logs as fallback. | Internal | Media |

---

## Download (`download`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| tube-archivist | YouTube content archival and management. Hourly NFO + image sync CronJobs write Kodi-style sidecars next to each video; Jellyfin scans this tree directly. Plex is intentionally not configured for YouTube. | External | Download |
| jdownloader | Download manager. Intake source for the `media-manager` sub-agent. | Internal | Download |

---

## System / kube-system (`kube-system`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| authentik | Identity provider + forward auth proxy. Core DB runs on the standalone `authentik-pg` Deployment + Service — Docker Official `postgres:18.6-bookworm`, plain manifests in `pg-deployment.yaml`/`pg-pv.yaml`/`pg-pvc.yaml`, on the `longhorn-static` volume `authentik-pg-data` (20Gi; its Longhorn `Volume` CR, `pg-longhorn-volume.yaml`, is hand-applied and deliberately out of `kustomization.yaml`). **`max_connections=500` must match what the bundled DB was configured with** — authentik's server+worker replicas open far more than the postgres default 100, so a parity miss surfaces as login failures under load rather than at cutover. The chart-bundled PostgreSQL 17.11 rollback (Docker Official `postgres:17.11-bookworm` in the chart's bitnami-style layout) (StatefulSet `authentik-postgresql`) was retired 2026-09-24 by plan `authentik-pg17-decommission`; its PV and Longhorn volume `data-authentik-postgresql-0` were deleted 2026-09-26 by plan `authentik-pg17-volume-retire`; its 9 Longhorn backups (BackupVolume `data-authentik-postgresql-0-6dd5bdc0`, newest `authentik-pg17-decommission-preflight-20260926`, restore-proven 2026-09-26) are kept as a frozen pre-cutover (2026-08-19) copy — never restore them to recover current authentik data. Always query `deploy/authentik-pg`; see `docs/sops/authentik.md` §"Two databases answered to `-U authentik -d authentik`". | **External** — `authentik-server` on `envoy-external`. The many `*-authentik-outpost` forward-auth routes are `envoy-internal` and belong to the apps they gate, not to authentik itself | System |
| cilium | eBPF CNI, load balancing, network policies | None | — |
| coredns | Cluster-internal DNS resolution. Chart 1.50.2 / image **1.14.7** — the chart's appVersion (1.14.7) owns the image tag; the former `helm-values.yaml` pin was dropped 2026-10-21. Both forward blocks set `max_connect_attempts 6` — bounded, but above the default of 2 that 1.14.7 introduced (2 x upstreams, and each block has one upstream). Derivation is in the file; see `docs/sops/k8s-gateway-dns.md`. | None | — |
| csi-driver-smb | SMB/CIFS storage integration (NAS) | None | — |
| descheduler | Pod descheduler for resource optimization | None | — |
| intel-device-plugin | Intel device plugin operator (manages GPU + NPU sub-charts) | None | — |
| intel-device-plugin-gpu | Intel GPU device plugin — exposes `gpu.intel.com/i915` to pods (Jellyfin, Plex, Frigate, MakeMKV, Immich, memory-machine) | None | — |
| intel-device-plugin-npu | Intel NPU/VPU device plugin — exposes `npu.intel.com/accel` to pods (Meteor Lake VPU 8086:7d1d, added 2026-04-30 with Talos v1.13.0) | None | — |
| metrics-server | Kubernetes resource usage metrics API | None | — |
| node-feature-discovery | Hardware feature detection and labeling | None | — |
| reloader | Automatic pod restart on ConfigMap/Secret changes | None | — |
| spegel | Distributed container image caching (P2P mirror) | None | — |
| crash-ghost-reaper | CronJob (every 15m) clearing 'ghost' pods left behind by node-loss events, so stale objects do not mask real failures. See `docs/sops/crash-ghost-reaper.md`. | None | None |

---

## Storage (`storage`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| longhorn | Distributed block storage with replication + backups. A benchmark-only DaemonSet, `longhorn-v2-bench-loopback` (`alpine:3.19`, manifest in `kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml`), is committed but **deliberately NOT Flux-deployed** — apply it manually only when running the v2 data-engine benchmark in `docs/sops/longhorn-v2-benchmark.md`. Binds a 10 GiB sparse file to `/dev/loop50` per node; runs `privileged: true` with hostPath `/var` + `/dev`, so tear it down when the benchmark window ends. | Internal | System |
| snapshot-controller | CSI volume-snapshot controller + its CRDs (`VolumeSnapshot`, `VolumeSnapshotContent`, `VolumeSnapshotClass`). Deployed as TWO Flux Kustomizations — `snapshot-controller-crds` and `snapshot-controller` — because the CRDs must exist before the controller starts. Provides the snapshot API that Longhorn's CSI driver implements; nothing else in the cluster serves it. | None | — |

---

## Certificate Management (`cert-manager`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| cert-manager | TLS certificate management via Let's Encrypt | None | — |

---

## Network (`network`)

| App | Sub-path | Purpose | Ingress |
|-----|---------|---------|---------|
| adguard-home | `network/internal/` | DNS + ad blocking (IP: 192.168.55.5). Metrics exported by the standalone `adguard-exporter` Deployment (`ghcr.io/henrywhitaker3/adguard-exporter:v1.2.1`, plain manifest in `exporter.yaml`) — polls the AdGuard Home API every 30s and serves Prometheus metrics on :9618. | Internal |
| k8s-gateway | `network/internal/` | Internal service DNS (IP: 192.168.55.101). Chart 3.7.2 / app 1.8.0 — upstream moved orgs (ori-edge → k8s-gateway); the old repo is frozen at chart 2.4.0 / app 0.4.0, which fails closed when Gateway API CRDs are present. Image tag is pinned in the HR because the chart default lags. See `docs/sops/k8s-gateway-dns.md`. | None |
| cloudflared | `network/external/` | Cloudflare Tunnel client | None |
| external-dns | `network/external/` | Automated Cloudflare DNS record management — the ONLY writer of public DNS for `${SECRET_DOMAIN}`. Runs **`policy: sync`**, which DELETES a record before recreating it, so a rejected create is a full public-DNS outage rather than a no-op (94 s on 2026-09-08). Sources `crd` + `gateway-httproute`, scoped default-deny to the single Gateway `envoy-external`; the record target comes from the **Gateway** annotation, never from the HTTPRoute. **Deny-listed from unattended auto-update at every update type** (`runbooks/auto-update-policy.yaml`) because v0.22.x needs `--default-targets` in the same change. Alerts: `kubernetes/apps/monitoring/kube-prometheus-stack/app/external-dns-alerts.yaml`. SOP: `docs/sops/external-dns.md`. | None |
| envoy-gateway | `network/envoy-gateway/` | Envoy Gateway (chart `gateway-helm` 1.9.2) — the Gateway API control plane, and since 2026-09-07 the **only** data plane in the cluster. `GatewayClass` + two Gateways: `envoy-internal` (192.168.55.103, LAN-only) and `envoy-external` (192.168.55.104, internet-facing via the cloudflared wildcard). **The ingress-nginx migration is COMPLETE (`ad1ea7c2`)** — both nginx controllers are deleted and 93 `HTTPRoute`s carry all traffic (65 attached to `envoy-internal`, 29 to `envoy-external`, 1 to both; counted live 2026-11-02); there are zero `Ingress` and zero `IngressClass` objects, so an `Ingress` created here is inert. The cluster-wide `https-redirect` HTTPRoute owns both `:80` listeners — it attaches to BOTH gateways but carries **no hostname**, so envoy-gateway itself owns no external hostname and its own exposure is None. (The `dns-canary` route that briefly made it look externally exposed was deleted in `b504ce72`.) Gateway API + EG CRDs are vendored under `crds/` (standard channel, gateway-api v1.6.1, 10 CRDs) — not chart-installed. See `docs/sops/gateway-api-httproute.md` and `docs/sops/k8s-gateway-dns.md`. | None |

---

## Default (`default`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| homepage | Dashboard with Kubernetes service auto-discovery | Internal | — |
| echo-server | HTTP echo server for testing | Internal | — |

---

## Flux (`flux-system`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| flux-operator | Flux GitOps operator + webhook receiver | **External (webhook)** — `flux-webhook.${SECRET_DOMAIN}` on `envoy-external`; GitHub must reach it, so it is internet-facing and authenticated by HMAC signature, not by network position | — |
| flux-guardrails | Policy-only, deploys no workload. Cluster-scoped `ValidatingAdmissionPolicy` + Binding pinning which namespaces may cross-reference the write-capable `flux-system` GitRepository from an `ImageUpdateAutomation` (confused-deputy guardrail, `failurePolicy: Fail`). Its `ks.yaml` deliberately carries **no** `targetNamespace` — both objects are cluster-scoped. See `docs/sops/flux-image-automation-push-auth.md`. | None | — |

---

## Security (`security`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| wazuh-indexer | Single-node OpenSearch-based event store for Wazuh SIEM (10Gi, longhorn). ES7 compat enabled for Filebeat 7.10.2 | None | — |
| wazuh-manager-master | Single-node Wazuh Manager — agent enrollment (1515), comms (1514), REST API (55000), UniFi syslog/CEF (UDP 514, LB IP 192.168.55.27). 10Gi (live: 20Gi) single PVC with subPath layout. Cluster mode disabled. Custom decoder sets mounted at `etc/decoders/{unifi,ingress-nginx}` + matching `etc/rules/` dirs (each path listed explicitly in `ossec.conf` — `<decoder_dir>` is non-recursive); ingress-nginx decoder lifts `cf_connecting_ip` from CRI-wrapped JSON for true-source-IP correlation, uses the bare reserved `<status>` match element (not `<field name="status">`, which crashes analysisd at startup with "Field 'status' is static"). Runbook: [wazuh-unifi-syslog.md](../runbooks/wazuh-unifi-syslog.md) | None | — |
| wazuh-dashboard | Wazuh SIEM web UI (4.14.10). API connection pre-registered via mounted wazuh.yml (`run_as: false`) | Internal + Authentik SAML SSO | Security |
| wazuh-agent | DaemonSet — one privileged Wazuh agent per cluster node, enrolled with stable identity `k8s-nuc14-{01,02,03}` (pinned via `WAZUH_AGENT_NAME=$(NODE_NAME)` so DaemonSet rollouts don't create zombie agent IDs; manager `<auth><purge>yes</purge>` reuses the same ID on re-enrollment). Collects FIM (rootcheck on `/etc /usr/bin /usr/sbin /bin /sbin /boot`), Talos node logs (kubelet, kernel, machined, containerd, cri), Kubernetes pod stdout via `/host/var/log/containers/*.log` (every CRI log on the node, except `wazuh-*` and `longhorn-manager-*` to avoid feedback loops), and Falco syscall events from `/var/run/falco/falco.log`. 4.14.5, AR-023 + AR-025. | None | — |
| falco | DaemonSet — runtime syscall monitoring on every node via modern_ebpf driver (Talos kernel ≥5.8, no kmod build). JSON-formatted events written to `/var/run/falco/falco.log` and tailed by wazuh-agent. Wazuh rules `100400-100404` map Falco priorities to alert levels; rules `100410` (suppress wazuh-* daemon FIM-cycle reads), `100411` (suppress cilium-cni plugin invocations) and `100412` (suppress postgres pg_isready liveness probes — perl wrapper reads /etc/shadow) silence the dominant false-positive families. Companion `falco-log-rotate` DaemonSet (busybox, plain manifest `log-rotate-daemonset.yaml`) truncates `/var/run/falco/falco.log` on each node so the hostPath log cannot grow unbounded. Chart `falcosecurity/falco@9.2.2`, AR-026. | None | — |

---

## Backup (`backup`)

| App | Purpose | Ingress | Homepage Group |
|-----|---------|---------|---------------|
| icloud-backup-freshness | Hourly CronJob (`23 * * * *`) that walks the iCloud backup share read-only and pushes the newest photo file's mtime per Apple ID to Pushgateway (`icloud_backup_newest_file_timestamp_seconds{account}`), alerting via `ICloudBackupPhotosStale` (14-day backstop only since 2026-09-28: the mtime is the photo's capture date, so it measured photo-taking, not the backup). The same app also runs `CronJob/icloud-sync-probe` (every 10 min, Role pods+pods/log get in `backup`), which reads the icloud-docker pod logs and feeds the primary sync-health alerts `ICloudBackupSyncStalled` / `ICloudBackupAuthRequired` / `ICloudBackupPersistentDownloadFailures`, and since 2026-10-03 the iCloud Drive equivalents `ICloudDriveSyncStalled` / `ICloudDrivePersistentDownloadFailures`. Added 2026-09-20 after both `icloud-docker` instances wedged **alive** and the outage went unnoticed for 14 days (F-21d7e2ec) — it watches the OUTPUT on the NAS, because every in-band signal (pod Running 1/1, 0 restarts, no probes, no ServiceMonitor) read healthy throughout. Second, read-only consumer of the `cifs-immich-icloud-backup` StorageClass, whose `subdir` is the `icloud-backup` parent, so one mount sees both accounts. | None | — |
| icloud-docker-andrea | Apple iCloud Drive + Photos sync for the second household Apple ID. Same `main` build digest pin as `icloud-docker-mu` — **bump both together** or the un-bumped one silently loses the iOS 26.4+ 2FA push. Data on `cifs-icloud-docker-andrea` (`icloud-backup/andrea`), session PVC on dynamic `longhorn`. | None | — |
| icloud-docker-mu | Apple iCloud Drive sync. Image pinned to a `main` build digest (not a release tag) to get icloudpy 0.9.0's iOS 26.4+ 2FA push trigger — deliberate exception, see `docs/sops/icloud-docker-reauth.md`. | None | — |
| offsite-backup | Off-site restic backup of NAS data and Longhorn volumes to a hosted storage box. CronJobs `offsite-backup-apps` (00:30 UTC), `offsite-backup-core` (00:40 UTC, upload rate-limited), `offsite-backup-prune` (weekly), `offsite-backup-check` (weekly), `offsite-backup-contents` (Mon 06:00 UTC, read-only contents exporter feeding the Grafana dashboard `Off-site backup`). Sources mounted read-only; write key is append-only, prune key separate. Source paths and credentials exist only in SOPS Secrets and Flux postBuild variables. See `docs/sops/backup.md` ("Off-site Backup"). | None | — |
| github-mirror | Monthly CronJob (`0 2 1 * *` UTC) mirroring every GitHub repository of the owner account (private and forks included) as bare clones plus issue/PR/wiki/release metadata to the NAS backups share (`cifs-github-mirror`), using the upstream `python-github-backup` image pinned by digest. Never prunes. Token is a SOPS placeholder until the operator pastes a fine-grained read-only PAT; the job fails loudly until then. Verified per run (git fsck, API count), alerts `GithubMirror*`. Included in the off-site core backup. See `docs/sops/backup.md` ("GitHub Mirror"). | None | — |
| unifi-backup | Weekly CronJob (`15 5 * * 1` UTC) copying the newest UniFi controller autobackup (`.unf`) from the gateway to the NAS backups share (`cifs-unifi-backup`, subdir `unifi`, newest 8 kept) via ONE login to the controller API with a dedicated local account (pinned self-signed TLS cert). Validates size and content, writes atomically, fails loudly (placeholder credentials, 403, 429, pin mismatch, gateway autobackup older than 9 days). SOPS secret is a placeholder until the operator pastes credentials. Alerts `UnifiBackup*`. Included in the off-site core backup. See `docs/sops/backup.md` ("UniFi Controller Backup"). | None | — |
| db-dumps | Nightly logical dumps (21:15-21:54 UTC, one `db-dump-<instance>` CronJob per instance in the database's own namespace) of 11 Postgres and 3 MariaDB instances to the NAS backups share (`cifs-db-dumps`, subdir `db-dumps`, 7 daily + 4 weekly, sha256 sidecars, size/validation gate); off-site via the core job. Metrics `db_dump_*`, alerts `db-dumps-alerts`. SOP: `docs/sops/backup.md` (Database Dumps) | None | — |
| hetzner-credentials | Terraform-managed hosted storage box for the off-site backup plus SOPS-encrypted access secrets. No workload. | None | — |

The two `icloud-docker` instances are one per Apple ID; they share nothing but
the `csi-driver-smb` credential and the image digest. Coverage of non-Drive/Photos iCloud data (contacts,
calendars, mail, Health) is tracked in `kubernetes/apps/backup/TODO.md`.

---

## Custom Development

### `my-software-development`

| App | Purpose | Ingress |
|-----|---------|---------|
| absenty | Absence/time tracking app (dev). **Internet-facing, and unauthenticated** — unlike every other app in this namespace it uses `className: external` with no Authentik forward-auth, so the development environment is reachable from the internet exactly like production. Flux image automation is armed here, so a push to the `development` branch auto-deploys to that public endpoint. | External | See `docs/sops/flux-image-automation-push-auth.md`.
| andreamosteller | Portfolio site (dev) | Internal |
| andreamosteller-legacy | Beta of the OLD static andreamosteller.com site (nginx-unprivileged on 8080, `/healthz`; image `ghcr.io/nachtschatt3n/andreamosteller-site`, public, stateless, 1 replica). Host `beta-legacy-andreamosteller` on `envoy-internal`, no auth. Tracks the moving `latest` tag by digest (`ImagePolicy` with `digestReflectionPolicy: Always`, `andreamosteller-legacy-image-updates`), so every main build reaches the beta and never the live site. Added 2026-11-15. | Internal |
| opencode-andreamosteller | OpenCode instance for Andrea's project | Internal |

### `my-software-production`

| App | Purpose | Ingress |
|-----|---------|---------|
| absenty | Absence/time tracking app (production) | External |
| andreamosteller | Portfolio site (production) | External |
| andreamosteller-legacy | The OLD static andreamosteller.com site (the live site being migrated; the app above is the new, unfinished one). nginx-unprivileged on 8080, `/healthz`, read-only root + emptyDir, stateless, 1 replica. Image `ghcr.io/nachtschatt3n/andreamosteller-site` (public, no pull secret); Flux image automation deploys **release tags `v<semver>` only** (`andreamosteller-legacy-image-updates`), starting at `v0.1.0`. Internal/test host `legacy-andreamosteller` on `envoy-external`, no Authentik. The custom domain, cloudflared rules, certs and external-dns changes are NOT done yet (pending owner decisions). Blackbox probe `http-andreamosteller-legacy`, alerts `andreamosteller-legacy-alerts.yaml`. Added 2026-11-15. | External |
| gas-price-monitor | German fuel-price dashboard backed by the [Tankerkönig](https://creativecommons.tankerkoenig.de/) API; Bun + TypeScript, ephemeral cache + history (`emptyDir`), single-replica fair-use cap. Geocoding via komoot Photon (requires `PHOTON_USER_AGENT` env at boot). Source: [github.com/nachtschatt3n/gas-price-monitor](https://github.com/nachtschatt3n/gas-price-monitor) (public). Currently using the public Tankerkönig demo key (fixed example payloads, not real prices) wired via SOPS-encrypted Secret — rotate by editing `kubernetes/apps/my-software-production/gas-price-monitor/app/secret.sops.yaml` in place. Public exposure approved by owner on 2026-05-12 (recorded override of source-repo Architecture Decision #3); no auth, no rate-limiting — accepted risks tracked in the source repo's `CLAUDE.md`. | External |
| ninth-banner-5 | The Ninth Banner's **v0.5 line on its own public address** (`ninthbanner-5`), so players can keep the old game after the main address moves to the v0.6 line (switched 2026-11-28 at the v0.6.7 cutover). Same image as `the-ninth-banner` (private, pull secret `ghcr-the-ninth-banner` in the same namespace) and the same app config. **Image pinned to the v0.5 line**: its own ImagePolicy `ninth-banner-5`, range `>=0.5.0 <0.6.0`, release tags `v<semver>` only, reading the main game's ImageRepository; its own ImageUpdateAutomation `ninth-banner-5-image-updates`, limited to this folder and this policy. This range is never lifted. Feedback + play statistics in its **own** database `ninth_banner_5_feedback` (`databases/ninth-banner-5-feedback-db`, `FEEDBACK_MAX_MB=128`), never the main game's. AI text via the shared Ollama `gemma4:26b-mlx` (same request shape as the main game); `POST /ai/generate` has its own route and edge rate limit: 10/min per client IP per envoy replica and a global 10/min per replica (~30/min, half the main game's). `/metrics` 404'd at the gateway, in-cluster ServiceMonitor (job `ninth-banner-5`). Public, no authentication (same owner decision as the main game). Stateless, 1 replica. Named without the `the-` prefix on purpose: the production alerts match `pod=~"the-ninth-banner-.*"`. Alerts `ninth-banner-5-alerts.yaml`. Added 2026-11-17. | External |
| ninth-banner-preview | **RETIRED 2026-11-28 (owner decision, v0.6.7 cutover), no redirect.** Was the owner-only preview of The Ninth Banner's art line (the `v0.6.x` releases with the 3D battlefield, 2026-11-09 to 2026-11-28; own ImagePolicy `>=0.6.0` from 2026-11-13; Authentik forward-auth, `authentik Admins` only). The live game `the-ninth-banner` now runs the 0.6 line, so the preview's `./ninth-banner-preview/ks.yaml` entry is commented out of the namespace kustomization: prune removed its HelmRelease, routes, SecurityPolicy, ImagePolicy/ImageUpdateAutomation and Secret, and external-dns removed the hostname's DNS record. Alerts `ninth-banner-preview-alerts.yaml` deleted. Its Authentik outpost/provider/application (blueprint key `ninth-banner-preview-blueprint.yaml`) and ReferenceGrant `ninth-banner-preview-outpost-access` are decommissioned blueprint-first in a follow-up change. Its feedback database `ninth_banner_preview_feedback` (`databases/ninth-banner-preview-feedback-db`) is **kept, frozen** (no drop). Directory kept for history. | None (retired) |
| rainbow-rescue | Offline-capable PWA voice controller for kids party hunt | External |
| splitfairy | Shared-expense / receipt-splitting PWA (Node 24, SQLite WAL on Longhorn `longhorn-static` volume `splitfairy-data`, 1 replica, `Recreate`). Own passwordless email-code auth, so **no Authentik forward-auth** at the edge. Receipt parsing via the shared Ollama `gemma4:26b-mlx`. Mail via the operator GMX account (no in-cluster relay). Image `ghcr.io/nachtschatt3n/splitfairy`; Flux image automation deploys **release tags `v<semver>` only** (`splitfairy-image-updates`), never `main`/`sha-*` builds. | External |
| the-ninth-banner | "The Ninth Banner" turn-based fantasy tactics RPG for the browser: one Node 24 process (single esbuild bundle) serving the static game plus an AI proxy under `/ai/*` (`GET /ai/health`, `POST /ai/generate`), browser telemetry intake `POST /api/client-log`, `GET /healthz` (`{ok, version}`, probe target) and `GET /metrics`. Stateless (no PVC, `/tmp` emptyDir, read-only root), 1 replica. **Public, no authentication** (operator decision 2026-10-02, so the game can be shared; re-confirmed by the owner 2026-10-03, so do not re-add forward-auth): the Authentik forward-auth it launched with (provider/outpost `the-ninth-banner-forward-auth`) was removed the same day, blueprint-first; the exposure is recorded in sweep_history `security_acceptances`. **`AI_PROVIDER=offline` since the v0.6.7 cutover (2026-11-28, owner decision)**: the 0.6 line has not been cleared against the shared Ollama host yet, so it serves template text and sends no Ollama traffic (before that: AI text via the shared Ollama `gemma4:26b-mlx`; `OLLAMA_*` values are kept for a later, reviewed re-enable). `ANALYTICS_PERF_MIN_PLAYERS=5` (privacy floor for the 0.6 battle-performance stats on the public host). The client falls back to offline content on any AI failure. `POST /ai/generate` sits on its own HTTPRoute with a route-level Envoy local rate limit, per Envoy replica (envoy-external runs 3): **10/min per client IP** (Distinct sourceCIDR, v4 + v6; ~20-30/min per client as cloudflared spreads requests over replicas, and it covers the 3-9 request after-battle burst) plus a **shared global cap of 20/min** (~60/min across the gateway); excess gets a 429 and the client falls back to offline text. Raised from one shared 2/min bucket on 2026-10-12 (owner-approved). This sits on top of the proxy's own limits (30/min, 400 per 6 h) — this is the only control between the public internet and the shared Ollama host (`NUM_PARALLEL=1`). `/metrics` is scraped in-cluster by the HelmRelease ServiceMonitor and 404'd at the gateway; alerts in `the-ninth-banner-alerts.yaml` (pod health + 5xx ratio, client error spike, AI fallback ratio, AI p95 latency). Logs: one JSON object per stdout line (`ts`, `level`, `msg`, `service:"ninth-banner"`, `version` = git SHA, `event` in `startup`/`http_request`/`ai_generation`/`client_event`, plus `reqId`, `user` (empty since the host went public — it came from `X-authentik-username`), `method`/`path`/`route`/`status`/`durationMs`; browser events carry `source:"client"` and `kind`). `/healthz` and `/metrics` are not access-logged on success. edot-collector ships them to `logs-generic-default` **unparsed, as a string in `body.text`**. Kibana KQL: `resource.attributes.k8s.namespace.name : "my-software-production" and resource.attributes.k8s.pod.name : the-ninth-banner-* and body.text : "client_event"` (swap the last term for `http_request`, `ai_generation`, `\"level\":\"error\"`, …). Synthetic test event: `POST /api/client-log` with `{"events":[{"level":"info","kind":"custom","message":"…"}]}` → 204 + `client_events_total{level="info",kind="custom"}`. Image `ghcr.io/nachtschatt3n/the-ninth-banner` is **private** (pull secret `ghcr-the-ninth-banner`); Flux image automation deploys **release tags `v<semver>` only** (`the-ninth-banner-image-updates`), never `sha-*` builds. **The ImagePolicy range is `>=0.6.7`** since the cutover on 2026-11-28 (owner decision): the main host serves the 0.6 art line (3D battlefield) from v0.6.7 on; the floor keeps the already-published `v0.6.0`-`v0.6.6` from deploying. Before that it was capped `>=0.1.0 <0.6.0` (2026-11-11). The v0.5 line stays on `ninth-banner-5`; `ninth-banner-preview` is retired. Feedback store `ninth_banner_feedback` kept across the cutover (0.6 reports are told apart by `appVersion`). Added 2026-10-02. | External |

### `ci-runner`

| App | Purpose | Ingress |
|-----|---------|---------|
| the-ninth-banner-tests | Runs The Ninth Banner's test suites (`unit`, `e2e`, `nightly`, `responsive`, `release`, `sims`; they call the game's own `test:*:shard` scripts, see the suites table in the SOP §2) as **ephemeral indexed Jobs** sharded over the three nodes (`mcr.microsoft.com/playwright:v1.63.0-noble`, Node 24), offloading the Mac mini. Static infra only is GitOps (quota 33 pods / 62 CPU / 169Gi requested: 24 shards + 9 ARC runner pods, 2 PVCs, LimitRange, CiliumNetworkPolicy: ingress denied, egress only DNS + `github.com` + `registry.npmjs.org`, tokenless ServiceAccount, scripts ConfigMap, git credential). The namespace deliberately skips the `common` component, so it holds **no cluster-secrets and no sops-age**; its Flux Kustomization lives in `flux-system`. The git credential is mounted only into the clone init container. Trigger: `scripts/ninth-banner-test.sh <ref> <suite> [shards]`; results land in `~/ci-results/<job>/`. SOP: `docs/sops/ci-runner.md`. Added 2026-10-03. No Service exists and the quota forbids one. Best-effort CI (the 2026-10-04 thermal gate was removed 2026-10-06; all three nodes since 2026-10-12 (nuc14-02 exclusion lifted), 35/55 W RAPL caps are the heat limit; 4 CPU each); GitHub CI is the release gate. Browser suites render WebGL on the node's Intel iGPU (one shared `gpu.intel.com/i915` slot per shard; about 10x faster and cooler than SwiftShader; `GPU=0` falls back). Since 2026-11-25 also the `clipgate` suite (the game's 3D clipping gate, cpu lane) and picture collection (`PICS`/`PICS_ENV`), and a NAS workspace: PVC `the-ninth-banner-nas` on `cifs-ninth-banner` (`documents/mac-mini-ai/ninth-banner`, Retain), mounted as `/nas/shared` (ro) + `/nas/farm/<job>` in clipgate and browser shards (`docs/sops/ci-runner.md` §2f). | None |
| the-ninth-banner-runners | Self-hosted GitHub Actions CPU ARC scale set `ninth-banner-k8s` for `nachtschatt3n/the-ninth-banner`, ephemeral, min 1 / max 8 (owner's decision 2026-11-14; was capped at 4 from 2026-11-08 against etcd leader churn, commit `0c94d1f82`, and the cap did not lower the churn; 6 before that. Watch etcd leader changes and the nuc14-02 package temperature, way back: `git revert` the 2026-11-14 commit, see the SOP's §7 etcd row), scheduled on any of the three nodes (nuc14-01/03-only affinity removed 2026-10-12; thermal gate removed 2026-10-06). The separate `arc-build` namespace holds the privileged Docker build scale set. All scale sets reference the cluster `GITHUB_TOKEN` via Flux substitution. SOP: `docs/sops/ci-runner.md`. | None |
| the-ninth-banner-browser-runners | Self-hosted GitHub Actions iGPU browser ARC scale set `ninth-banner-browser-k8s` for `nachtschatt3n/the-ninth-banner` (min 0 / max 1), ephemeral, any of the three nodes (since 2026-10-12). Same token reference as `the-ninth-banner-runners`. SOP: `docs/sops/ci-runner.md` §2c. Added 2026-10-06. | None |

### `arc-system`

| App | Purpose | Ingress |
|-----|---------|---------|
| gha-runner-scale-set-controller | actions-runner-controller 0.15.0: manages the runner scale sets in `ci-runner` (`watchSingleNamespace`, no ClusterRole) and runs each scale set's listener pod. Egress only to the Kubernetes API and the GitHub Actions control plane. SOP: `docs/sops/ci-runner.md` §2c. Added 2026-10-06. | None |
| gha-runner-scale-set-build-controller | Second actions-runner-controller instance (`watchSingleNamespace: arc-build`) managing the privileged build scale set in `arc-build` and its listener, so the `ci-runner` controller keeps single-namespace RBAC. Depends on `gha-runner-scale-set-controller` (CRDs). SOP: `docs/sops/ci-runner.md` §2c. Added 2026-10-06. | None |

### `arc-build`

| App | Purpose | Ingress |
|-----|---------|---------|
| the-ninth-banner-build-runners | Privileged dind build runners for `nachtschatt3n/the-ninth-banner`: ARC scale set `ninth-banner-build-k8s` (min 1 / max 3), BuildKit in a dind sidecar, on any of the three nodes (since 2026-10-12), `PriorityClass ci-low`, egress-locked. Separate namespace so the privileged pool stays apart from `ci-runner`. SOP: `docs/sops/ci-runner.md` §2c. Added 2026-10-06. | None |
| absenty-build-runners | Privileged dind image-build runners for `nachtschatt3n/Absenty` (private): ARC scale set `absenty-build-k8s` (min 0 / max 1, no idle pod), `PriorityClass ci-low`, egress-locked (npm, rubygems, Debian apt, Docker Hub, ghcr). Runs only the image build/push jobs so hosted-Actions budget exhaustion cannot block rebuilds. Chart source shared with the ninth-banner pool. SOP: `docs/sops/ci-runner.md` §2e. Added 2026-11-02. | None |
| rainbow-rescue-build-runners | Same for `nachtschatt3n/rainbow-rescue-party-hunt` (private): scale set `rainbow-rescue-build-k8s` (min 0 / max 1), egress adds Alpine apk. SOP: `docs/sops/ci-runner.md` §2e. Added 2026-11-02. | None |

### `my-software-showcase`

Portfolio showcase of 15 containerized legacy client apps (11 decommissioned 2026-10-04 and `uzeit-de` on 2026-10-23; `haarfabrik`, `metaldyne` and `u-zeit` remain active) (TYPO3 4.2/6.2, Rails, PHP era), all on bjw-s app-template 5.1.0, deployed 2026-08-18. Databases live on the shared `databases/mariadb` (legacy-compat `sql_mode=NO_ENGINE_SUBSTITUTION` + `init_connect SET NAMES utf8` persisted in its HR for these tenants). **No outbound integrations by design** (no SMTP/Sentry/Twilio etc. — see `kubernetes/apps/my-software-showcase/README.md`). Homepage group "Software Portfolio".

> **Observability gap on three apps in this namespace (2026-08-18, `F-a49c67c3`; `zuhause-betreut`, the fourth, was decommissioned 2026-10-04).**
> `u-zeit` and `metaldyne` run normally (1/1, no
> restarts) but ship **zero** documents to Elasticsearch. Their logs are written
> to a file on an `emptyDir` instead of stdout, so they are never collected and
> are destroyed on every pod restart. `RAILS_LOG_TO_STDOUT=1` is set on all of
> them and is **inert** — the legacy images never read it, which is why the
> manifests look correct. Treat any log-based "clean" verdict for these four as
> absence of data, not absence of errors.
> Detail and proposed fix: `runbooks/policy-cli.py finding show F-a49c67c3`.

| App | Purpose | Ingress |
|-----|---------|---------|
| globalmobility | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). globalDISPO dispatch system (TYPO3 4.2) | None (decommissioned) |
| haarfabrik | Salon extranet | Internal |
| holm-backend | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; no persistent volume). Holm backend service | None (decommissioned) |
| ibgastro | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Gastronomy ordering system (CakePHP 1.x on php-fpm + nginx). **Split probes**: liveness -> `/health` :80 (CakePHP route, real DB + tmp-writability check); readiness + startup -> `/healthz` :8080, a static nginx `return 200` server added via `configmap-nginx-healthz.yaml` and NOT exposed on the Service or ingress. The framework route must not be probed at kubelet frequency — it booted the framework ~480x/h and produced 58% of all cluster log ingest. See `docs/sops/log-volume-runaway.md`. | None (decommissioned) |
| inbewegung | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; no persistent volume). Family Manager | None (decommissioned) |
| kfa-medienarchiv | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; no persistent volume). Media Archive Management System | None (decommissioned) |
| mangold-smarthomeadvisor | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Smart Home Advisory System | None (decommissioned) |
| max-jung | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Vehicle fleet controlling | None (decommissioned) |
| metaldyne | Metaldyne Mini ERP | Internal |
| ordiga | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Ordiga order management | None (decommissioned) |
| see-edv-ibspm | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; no persistent volume). IBSPM service management | None (decommissioned) |
| stepbystepguide | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Step-by-step guide | None (decommissioned) |
| u-zeit | U-Zeit time management | Internal |
| uzeit-de | **DECOMMISSIONED 2026-10-23** (operator; ks entry commented out, Flux-pruned; PVs `uzeit-de-fileadmin` / `uzeit-de-uploads` kept `Retain` with Longhorn backups; database schema dumped to the Mac, not dropped). Former Uzeit TYPO3 6.2 showcase on EOL PHP. |
| zuhause-betreut | **DECOMMISSIONED 2026-10-04** (operator; ks entry commented out, Flux-pruned; NAS backup taken 2026-10-04 ~03:00 UTC; Longhorn volume / Retain PV deleted 2026-10-04 after backup verification). Caretaker Management System ("Zuhause Betreut") — Rails app, `/health/{liveness,readiness,startup}` probes, Flux image automation on the `production-*` tag, 5Gi Longhorn RWO PVC (`strategy: Recreate`) | None (decommissioned) |

---

## Deployment Checklist for New Apps

When deploying a new application:

- [ ] Create `kubernetes/apps/{namespace}/{app}/` directory structure
- [ ] Add `helmrelease.yaml` with chart reference and values
- [ ] Add `kustomization.yaml` for Flux
- [ ] Create `secret.sops.yaml` for any credentials (SOPS-encrypted)
- [ ] Add `gethomepage.dev/*` annotations **and** the `gethomepage.dev/enabled` label to the app's **HTTPRoute** — Homepage runs `kubernetes.gateway: true` / `ingress: false`, so annotations on an Ingress register nothing, silently (see `docs/sops/homepage-integration.md`)
- [ ] Add Authentik integration if externally exposed — forward-auth, or OIDC/SAML if the app has its own user model (see `docs/sops/authentik.md`)
- [ ] Update this file (`docs/applications.md`) with the new app
- [ ] Run `python3 runbooks/doc-check.py` to verify documentation is complete
