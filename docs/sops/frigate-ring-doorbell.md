# SOP: Frigate Ring Doorbell Stream (front_door)

> Description: How Frigate pulls the Ring doorbell through go2rtc, why that stream is currently disabled, and how to turn it back on.
> Version: `2026.12.06`
> Last Updated: `2026-12-06`
> Owner: `cluster-ops`

---

## 1) Description

Frigate (`home-automation/frigate`) records the Ring doorbell as camera
`front_door`. The doorbell has no local RTSP, so go2rtc (embedded in Frigate)
opens a **cloud-relayed Ring live-view session** (`ring:` source, WebRTC) and
Frigate's ffmpeg records the local restream `rtsp://127.0.0.1:8554/front_door`.
That session runs 24/7. It was kept on purpose for continuous recording.

**Current state (2026-12-06): DISABLED.** The doorbell stopped ringing: button
presses produced no chime, HA `event.door_ding` never fired, and
`sensor.door_last_activity` stopped updating, even after the HA Ring
integration was re-added with a fresh push registration. The working
hypothesis is that the permanent live-view session keeps the doorbell busy,
so presses are not processed or pushed. The stream was switched off to test
that hypothesis.

## 2) Overview

| Piece | Where | State since 2026-12-06 |
|---|---|---|
| go2rtc stream `front_door` (`{FRIGATE_RING_DOOR}` + `ffmpeg:front_door#audio=aac`) | `frigate-config` ConfigMap (`configmap.sops.yaml`), `go2rtc.streams` | Commented out, `streams: {}` |
| Camera `front_door` | same ConfigMap, `cameras.front_door` | `enabled: false` |
| `cameras.front_door.live.streams` | same | Commented out (it points at the go2rtc stream) |
| Ring refresh token `FRIGATE_RING_DOOR` (base64 JSON) | `frigate-rtsp-credentials` Secret (`secret.sops.yaml`) | **Kept unchanged** |

No other component opens a permanent Ring live session from the cluster:
`scrypted-nvr` is decommissioned (2026-10-04) and there is no ring-mqtt.
On the Home Assistant side, `camera.door_live_view` (Ring integration) only
opens a session while something views it, unless a dashboard card or the
camera's "preload stream" option keeps it open.

Side effects while disabled: the HA Frigate entities for `front_door`
(`camera.front_door`, `binary_sensor.front_door_*`, person counts,
`sensor.front_door_review_status`) go `unavailable`; no doorbell recordings or
reviews in Frigate.

## 3) Blueprints

Disabled (current) shape of the relevant part of `config.yml`:

```yaml
go2rtc:
  streams: {}
  #  front_door:
  #    - "{FRIGATE_RING_DOOR}"
  #    - "ffmpeg:front_door#audio=aac"
cameras:
  front_door:
    enabled: false
    # live:
    #   streams:
    #     Front door: front_door
```

## 4) Operational Instructions

### Re-enable the stream

1. Edit the ConfigMap in place through SOPS (never decrypt to `/tmp` and
   re-encrypt from there):
   ```bash
   mise exec -- sops kubernetes/apps/home-automation/frigate-nvr/app/configmap.sops.yaml
   ```
2. In `config.yml`: replace `streams: {}` with the commented `front_door`
   stream lines (uncommented), set `cameras.front_door.enabled: true`, and
   uncomment the `live.streams` block.
3. Validate, commit with `git commit --only <path>`, push. Reloader restarts
   the Frigate Deployment on the ConfigMap change; no manual restart needed.

### Keep it off

Nothing to do. The secret stays so the token is not lost; Ring refresh tokens
rotate, so if it has been off for weeks, expect to mint a new token on
re-enable.

## 5) Examples

### Example A: decide after the doorbell test
- Doorbell rings and `event.door_ding` fires with the stream off: the live
  session was the cause. Leave it off, or re-enable only with an on-demand
  pattern (no 24/7 recording of the Ring).
- Still no ding with the stream off: the live session was not the cause.
  Re-enable per section 4 and look at the Ring device/HA integration instead.

## 6) Verification Tests

### Test 1: go2rtc holds no Ring session
```bash
mise exec -- kubectl -n home-automation exec deploy/frigate -c frigate -- curl -s localhost:1984/api/streams
```
Expected: no `front_door` key (or no `ring` producer).
If failed: the running process still has the old config; check the pod age
against the ConfigMap change and the Reloader annotation.

### Test 2: other cameras still record
```bash
mise exec -- kubectl -n home-automation exec deploy/frigate -c frigate -- curl -s localhost:5000/api/stats
```
Expected: every enabled camera has `camera_fps` > 0; `front_door` is absent.

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---|---|---|
| Frigate fails to start after re-enable | `live.streams` names a go2rtc stream that does not exist | Re-enable stream, camera and live block together |
| Ring producer fails after re-enable | Ring refresh token expired | Mint a new token, update `FRIGATE_RING_DOOR` via SOPS |

## 8) Diagnose Examples

```bash
mise exec -- kubectl -n home-automation logs deploy/frigate -c frigate --since=10m | grep -i -E "go2rtc|ring|front_door"
```

## 9) References

- `kubernetes/apps/home-automation/frigate-nvr/app/configmap.sops.yaml`
- `kubernetes/apps/home-automation/frigate-nvr/app/secret.sops.yaml`
- `docs/sops/frigate-memory-leak.md`
