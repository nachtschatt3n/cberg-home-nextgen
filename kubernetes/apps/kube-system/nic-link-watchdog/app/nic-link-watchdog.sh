#!/bin/sh
# nic-link-watchdog (plan nuc14-nic-link-hardening, 2026-12). One pod per node,
# hostNetwork, privileged. Heals a node whose OWN link died while its kernel
# kept running (k8s-nuc14-02, 2026-12-18 and 2026-12-20).
#
# Ladder, per outage ("lost" = EVERY target silent; one answer resets all):
#   rung 1  lost >= BOUNCE_AFTER + (ORD-1)*60    -> ip link down/up, once
#   rung 2  lost >= REBOOT_AFTER + (ORD-1)*STAGGER
#           AND carrier==0 for >= CARRIER_DOWN_MIN
#           AND no watchdog reboot in REBOOT_COOLDOWN -> sysrq s,u,b
# Never acts before the first successful probe since pod start (armed=0).
# mode file: active (both rungs) | bounce (rung 1 only) | observe (log only)
# | paused (no probing). Missing/unknown = observe.
IFACE="${IFACE:-enp86s0}"
TARGETS="${TARGETS:-192.168.55.1 192.168.55.240 192.168.55.11 192.168.55.12 192.168.55.13}"
INTERVAL="${INTERVAL:-10}"
BOUNCE_AFTER="${BOUNCE_AFTER:-180}"
REBOOT_AFTER="${REBOOT_AFTER:-1800}"
STAGGER="${STAGGER:-1800}"
CARRIER_DOWN_MIN="${CARRIER_DOWN_MIN:-600}"
REBOOT_COOLDOWN="${REBOOT_COOLDOWN:-86400}"
HEARTBEAT="${HEARTBEAT:-600}"
MODE_FILE="${MODE_FILE:-/etc/nic-link-watchdog/mode}"
STATE_DIR="${STATE_DIR:-/state}"
KMSG="${KMSG:-/dev/kmsg}"
SYSRQ="${SYSRQ:-/proc/sysrq-trigger}"
SYSNET="${SYSNET:-/sys/class/net}"
MAX_LOOPS="${MAX_LOOPS:-0}"
NODE_NAME="${NODE_NAME:-unknown}"
NODE_IP="${NODE_IP:-}"

# Reboot order in a SHARED outage (all ports dark): nuc14-03 first, nuc14-01
# (Home Assistant, hostNetwork) last. Unknown name = last.
case "$NODE_NAME" in
  *-03) ORD=1 ;;
  *-02) ORD=2 ;;
  *) ORD=3 ;;
esac

# Fail loud without our own IP: it would stay in TARGETS and mask a dead link.
[ -n "$NODE_IP" ] || { echo "FATAL: NODE_IP unset" >&2; exit 1; }

# Drop our own address: a ping to it is answered locally and would mask a dead link.
T=""
for t in $TARGETS; do
  [ "$t" = "$NODE_IP" ] || T="$T $t"
done
TARGETS="${T# }"

mkdir -p "$STATE_DIR"

log() {
  # $1 = kmsg priority (12 warning, 14 info, "" = stdout + journal only)
  pri="$1"; shift
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  msg="cberg-nic-link-watchdog node=$NODE_NAME $*"
  echo "$ts $msg"
  # Heartbeats (pri "") go to stdout only; the journal keeps events.
  [ -n "$pri" ] || return 0
  echo "$ts $msg" >> "$STATE_DIR/events.log"
  echo "<$pri>$msg" > "$KMSG" 2>/dev/null
  return 0
}

mode() {
  if [ -n "$MODE_OVERRIDE" ]; then m="$MODE_OVERRIDE"; else m=$(cat "$MODE_FILE" 2>/dev/null); fi
  case "$m" in active|bounce|observe|paused) echo "$m" ;; *) echo observe ;; esac
}

carrier() {
  c=$(cat "$SYSNET/$IFACE/carrier" 2>/dev/null)
  [ "$c" = 1 ] && echo 1 || echo 0
}

probe() {
  for t in $TARGETS; do
    ping -c 1 -W 2 "$t" >/dev/null 2>&1 && return 0
  done
  return 1
}

# Keep the journal bounded, then replay its tail to stdout so events written
# while the link was dead reach Elasticsearch once it is back.
if [ -f "$STATE_DIR/events.log" ]; then
  tail -n 500 "$STATE_DIR/events.log" > "$STATE_DIR/events.tmp" && mv "$STATE_DIR/events.tmp" "$STATE_DIR/events.log"
  tail -n 20 "$STATE_DIR/events.log" | while read -r line; do echo "replay: $line"; done
fi

NEED=$((REBOOT_AFTER + (ORD - 1) * STAGGER))
BNEED=$((BOUNCE_AFTER + (ORD - 1) * 60))
log 14 "start mode=$(mode) ord=$ORD iface=$IFACE targets=[$TARGETS] bounce_after=${BNEED}s reboot_after=${NEED}s carrier_down_min=${CARRIER_DOWN_MIN}s"

armed="${START_ARMED:-0}"; lost_since=0; bounced=0; cdown_since=0; last_hb=0; last_block=""; last_block_t=0; loops=0
while :; do
  now=$(date +%s); m=$(mode)
  if [ "$m" = paused ]; then
    lost_since=0; bounced=0; cdown_since=0
  elif probe; then
    [ "$armed" = 0 ] && log 14 "armed mode=$m"
    armed=1
    [ "$lost_since" != 0 ] && log 12 "recovered after $((now - lost_since))s bounced=$bounced carrier=$(carrier)"
    lost_since=0; bounced=0; cdown_since=0; last_block=""
  elif [ "$armed" = 1 ]; then
    c=$(carrier)
    [ "$lost_since" = 0 ] && { lost_since=$now; log 12 "loss-start carrier=$c mode=$m"; }
    if [ "$c" = 0 ]; then [ "$cdown_since" = 0 ] && cdown_since=$now; else cdown_since=0; fi
    lost=$((now - lost_since))
    if [ "$bounced" = 0 ] && [ "$lost" -ge "$BNEED" ]; then
      bounced=1
      if [ "$m" = active ] || [ "$m" = bounce ]; then
        log 12 "action=bounce lost=${lost}s carrier=$c"
        ip link set dev "$IFACE" down; rc1=$?
        sleep 3
        ip link set dev "$IFACE" up; rc2=$?
        log 12 "bounce-done rc_down=$rc1 rc_up=$rc2"
      else
        log 12 "WOULD action=bounce lost=${lost}s carrier=$c mode=$m"
      fi
    fi
    if [ "$lost" -ge "$NEED" ]; then
      cd_s=0; [ "$cdown_since" != 0 ] && cd_s=$((now - cdown_since))
      lastr=$(cat "$STATE_DIR/last-reboot" 2>/dev/null); lastr="${lastr:-0}"
      reason=""
      if [ "$bounced" != 1 ]; then reason="no-bounce-yet"
      elif [ "$cd_s" -lt "$CARRIER_DOWN_MIN" ]; then reason="carrier-not-down-long-enough(${cd_s}s,carrier=$c)"
      elif [ $((now - lastr)) -lt "$REBOOT_COOLDOWN" ]; then reason="cooldown(last=$lastr)"
      fi
      if [ -n "$reason" ]; then
        if [ "$reason" != "$last_block" ] || [ $((now - last_block_t)) -ge "$HEARTBEAT" ]; then
          log 12 "reboot-blocked reason=$reason lost=${lost}s"
          last_block="$reason"; last_block_t=$now
        fi
      elif [ "$m" = active ]; then
        echo "$now" > "$STATE_DIR/last-reboot"
        log 12 "action=reboot lost=${lost}s carrier_down=${cd_s}s bounced=$bounced"
        # sync can block on a dead CIFS/iSCSI mount: never let it stall the reboot
        sync &
        sleep 10
        echo s > "$SYSRQ"; sleep 5
        echo u > "$SYSRQ"; sleep 2
        echo b > "$SYSRQ"
        sleep 60
      else
        if [ "$last_block" != would ]; then
          log 12 "WOULD action=reboot lost=${lost}s carrier_down=${cd_s}s mode=$m"
          last_block=would
        fi
      fi
    fi
  fi
  if [ $((now - last_hb)) -ge "$HEARTBEAT" ]; then
    log "" "ok mode=$m armed=$armed lost_since=$lost_since carrier=$(carrier)"
    last_hb=$now
    # keep the journal bounded while running, not only at start
    if [ "$(wc -l < "$STATE_DIR/events.log" 2>/dev/null || echo 0)" -gt 1000 ]; then
      tail -n 500 "$STATE_DIR/events.log" > "$STATE_DIR/events.tmp" && mv "$STATE_DIR/events.tmp" "$STATE_DIR/events.log"
    fi
  fi
  loops=$((loops + 1))
  [ "$MAX_LOOPS" != 0 ] && [ "$loops" -ge "$MAX_LOOPS" ] && exit 0
  sleep "$INTERVAL"
done
