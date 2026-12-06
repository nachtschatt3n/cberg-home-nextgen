# SOP: Frigate Ring Doorbell Stream (front_door)

> Description: How Frigate's go2rtc serves the Ring doorbell on demand only, why the Frigate camera `front_door` stays disabled, and how to check that no permanent Ring session exists.
> Version: `2026.12.06.4`
> Last Updated: `2026-12-06`
> Owner: `cluster-ops`

---

## 1) Description

The Ring doorbell has no local RTSP. go2rtc (embedded in Frigate,
`home-automation/frigate`) can open a **cloud-relayed Ring live-view session**
(`ring:` source, WebRTC) and re-serves it as the local restream
`rtsp://<frigate-svc>:8554/front_door`.

**Current state (2026-12-06): stream ON DEMAND, camera OFF.**

- go2rtc stream `front_door` is **enabled**. go2rtc connects to Ring only while
  a consumer is attached and closes the producer after the last consumer
  leaves.
- Frigate camera `front_door` is **disabled** (`enabled: false`): no 24/7
  recording, no detection, no Frigate consumer on the stream.

Why: until 2026-12-06 the camera recorded 24/7, so go2rtc held a permanent
Ring live session. With that session open, presses were swallowed or late (no
HA `event.door_ding`, chime up to ~5 min late). With the stream and camera
both off (commit `3bc728a5b`) and the HA Ring push fix (`b3b656bda`), the
doorbell worked end to end again (ding ~9 s after the press). The stream was
then re-enabled on demand only, because the doorbell automation shows
`camera.front_door_stream` on the three Echo Shows for 60 s.

## 2) Overview

| Piece | Where | State |
|---|---|---|
| go2rtc stream `front_door` (`{FRIGATE_RING_DOOR}` + `ffmpeg:front_door#audio=aac`) | `frigate-config` ConfigMap (`configmap.sops.yaml`), `go2rtc.streams` | **Enabled, on demand** |
| Camera `front_door` | same ConfigMap, `cameras.front_door` | `enabled: false` (keep) |
| `cameras.front_door.live.streams` | same | Commented out (not needed while the camera is off) |
| Ring refresh token `FRIGATE_RING_DOOR` (base64 JSON) | `frigate-rtsp-credentials` Secret (`secret.sops.yaml`) | Unchanged |
| HA `camera.front_door_stream` | HA `generic` integration (UI config entry) | `stream_source` = go2rtc RTSP `:8554/front_door` on the Frigate Service, no still-image URL, no preload |

Consumers of the go2rtc stream (all transient):

- HA `camera.front_door_stream`: the doorbell automation runs
  `esphome.*_show_camera_sound` on the three Echo Shows for 60 s. HA opens the
  RTSP stream (HLS / ffmpeg frame grabs) only while something requests it.
- Frigate UI / go2rtc web UI, while someone watches.
- The `ffmpeg:front_door#audio=aac` source is a self-loop: it only runs while
  a consumer needs AAC, and stops with that consumer.

**Must never be added** (each creates a permanent Ring session):
`cameras.front_door.enabled: true` (or any camera input on the restream),
a go2rtc `preload:` entry for `front_door`, the HA "Preload stream" option on
`camera.front_door_stream`, or a dashboard card that keeps the stream live.

Separate Ring sessions outside the cluster's go2rtc: the HA Ring integration
camera `camera.door_live_view` opens its own Ring live session whenever a card
shows it live. As of 2026-12-06 these dashboards do that while displayed (left
as is, owner decision):

- `dashboard-rooms` -> view `Entry`: `picture-entity`, `camera_view: live`.
- `dashboard-controls` -> view `Cameras`: `custom:advanced-camera-card` with
  `live.preload: true` (preloads the live session as soon as the view loads).

`scrypted-nvr` is decommissioned (2026-10-04); there is no ring-mqtt.

Side effects of the disabled camera: the HA Frigate entities for
`front_door` (`camera.front_door`, `binary_sensor.front_door_*`, person
counts, `sensor.front_door_review_status`) stay `unavailable`; no doorbell
recordings or reviews in Frigate.

## 3) Blueprints

Current shape of the relevant part of `config.yml`:

```yaml
go2rtc:
  streams:
    front_door:
      - "{FRIGATE_RING_DOOR}"
      - "ffmpeg:front_door#audio=aac"
cameras:
  front_door:
    enabled: false
    # live:
    #   streams:
    #     Front door: front_door
```

## 4) Operational Instructions

### Change the stream config

1. Edit the ConfigMap in place through SOPS (never decrypt to `/tmp` and
   re-encrypt from there):
   ```bash
   mise exec -- sops kubernetes/apps/home-automation/frigate-nvr/app/configmap.sops.yaml
   ```
2. Validate, commit with `git commit --only <path>`, push. Reloader restarts
   the Frigate Deployment on the ConfigMap change; no manual restart needed.
3. Run the post-change checks in section 6.

### Turn the stream fully off again

Replace the `front_door` stream with `streams: {}` (keep the lines as a
comment) and commit. `camera.front_door_stream` in HA goes black/unavailable.

### Re-enable 24/7 recording (not recommended)

Set `cameras.front_door.enabled: true` and uncomment `live.streams`. This
brings back the permanent Ring session and, with it, the missed/late dings.
Only do this with a doorbell test right after.

Ring refresh tokens rotate. If the producer fails with an auth error, mint a
new token and update `FRIGATE_RING_DOOR` via SOPS.

## 5) Examples

### Example A: Shows black during a ring
- Check Test 2: if the test consumer gets no frame, the Ring producer fails
  (token, Ring cloud). Check the go2rtc logs (section 8).
- If the test frame works, the problem is on the HA/Show side
  (`camera.front_door_stream`, ESPHome action), not go2rtc.

### Example B: doorbell late again
- Run Test 1. A `front_door` producer with no ongoing ring/viewing means
  something holds the stream permanently; find the consumer in the
  `consumers` list (remote address) and remove it.

## 6) Verification Tests

Do not press the doorbell or play anything on the Shows for these.

### Test 1: idle stream holds no Ring session
```bash
mise exec -- kubectl -n home-automation exec deploy/frigate -c frigate -- \
  curl -s localhost:1984/api/streams \
  | jq -c '.front_door | {consumers: ((.consumers // []) | length), producers: [(.producers // [])[] | del(.url) | {format_name, bytes_recv}]}'
```
Never print `.producers[].url`: Frigate substitutes `{FRIGATE_RING_DOOR}`
before go2rtc sees it, so the URL contains the live Ring refresh token.
Expected: `consumers: 0` and every producer `{format_name: null,
bytes_recv: null}` (configured, not connected). Run it right after the
restart and again later.
If failed: a permanent consumer exists; see Example B.

### Test 2: on-demand open and close
```bash
mise exec -- kubectl -n home-automation exec deploy/frigate -c frigate -- \
  curl -s -o /dev/null -w '%{http_code} %{size_download}\n' \
  'localhost:1984/api/frame.jpeg?src=front_door'
```
Expected: `200` and a JPEG of some KB (the first frame takes a few seconds
while Ring connects). Re-run Test 1 about 1 min later: producer closed again.
Do not print or save the frame (it shows the front of the house).

### Test 3: the other cameras still record
```bash
mise exec -- kubectl -n home-automation exec deploy/frigate -c frigate -- \
  curl -s localhost:5000/api/stats | jq '.cameras | map_values(.camera_fps)'
```
Expected: every enabled camera has `camera_fps` > 0; `front_door` is absent.

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---|---|---|
| Frigate fails to start | `live.streams` names a go2rtc stream that does not exist | Keep `live.streams` commented while the camera is off |
| Test 2 returns 500 / no frame | Ring refresh token expired or Ring cloud down | Mint a new token, update `FRIGATE_RING_DOOR` via SOPS |
| `front_door` producer stays open | A permanent consumer (camera input, preload, preloaded HA stream) | Remove it; see Example B |
| A camera records nothing after a Frigate restart (no new segments), ffmpeg logs "no packets" / audio input times out every 30 s | RTSP over UDP (`preset-rtsp-udp`) gets no packets after the reconnect; TCP works with the same URL | Set that input to `preset-rtsp-generic` (TCP, like `living_room`/`kitchen`); done for `entry` and `kids` on 2026-12-06 |
| Log full of `Fatal Python error: Segmentation fault` in `embeddings` (`jina_v1_embedding` -> OpenVINO `compile_model`), watchdog restarts it every 10 s | Known startup race after every Frigate start (2 to 24 restarts, settles within ~5 min; seen daily since 2026-11-29) | Not related to camera config; wait 5 min. Only act if it is still looping after ~10 min |

## 8) Diagnose Examples

```bash
mise exec -- kubectl -n home-automation logs deploy/frigate -c frigate --since=10m | grep -i -E "go2rtc|ring|front_door"
```

## 9) Health Check

- Frigate pod Ready, no restarts:
  `mise exec -- kubectl -n home-automation get pod -l app.kubernetes.io/name=frigate`
- Test 1 (idle, no Ring producer) and Test 3 (other cameras record).
- After a real ring: the Shows show the front door within a few seconds, and
  Test 1 shows the producer closed again ~1 min after the 60 s view ends.

## 10) Security Check

- The Ring refresh token lives only in the SOPS Secret
  `frigate-rtsp-credentials` (`FRIGATE_RING_DOOR`); the ConfigMap only holds
  the `{FRIGATE_RING_DOOR}` placeholder.
- Never print go2rtc `producers[].url` or the Frigate `/api/config` raw
  output; both carry the substituted token.
- The go2rtc RTSP restream (`:8554`) is reachable only inside the cluster
  via the ClusterIP Service; it is not on any HTTPRoute.
- Frames from Test 2 are not saved or printed.

## 11) Rollback Plan

- Revert the GitOps change: `git revert <sha> && git push` (Reloader restarts
  Frigate once). Reverting `b32a91815` returns to stream off (`streams: {}`).
- Fast manual off without revert: see section 4, "Turn the stream fully off
  again".
- If the doorbell is late/missing again with the stream on demand, turn the
  stream off first, then investigate (Example B).

## 12) References

- `kubernetes/apps/home-automation/frigate-nvr/app/configmap.sops.yaml`
- `kubernetes/apps/home-automation/frigate-nvr/app/secret.sops.yaml`
- `docs/sops/frigate-memory-leak.md`
- Commits `3bc728a5b` (stream + camera off), `b3b656bda` (HA Ring push fix),
  `b32a91815` (stream back on demand, camera stays off)

## Version History

| Version | Date | Change |
|---|---|---|
| `2026.12.06` | 2026-12-06 | Stream and camera disabled for the doorbell test (`3bc728a5b`) |
| `2026.12.06.2` | 2026-12-06 | Stream on demand, camera off (`b32a91815`); post-change checks |
| `2026.12.06.3` | 2026-12-06 | Token-safe Test 1, Health/Security/Rollback sections |
| `2026.12.06.4` | 2026-12-06 | `entry` + `kids` inputs RTSP UDP -> TCP (`preset-rtsp-generic`) after `entry` stopped recording on the 15:26 restart |
