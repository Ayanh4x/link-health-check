#!/bin/bash
set -x
mkdir -p /tmp/fpout
export DISPLAY=:55
export FP_OUT=/tmp/fpout
export FP_EMAIL='r113lot01@maildrop.cc'
export FP_USER='lotviewer23'
export FP_PASS='Qwerty#2027LoT'
Xvfb :55 -screen 0 1366x900x24 >/tmp/xvfb.log 2>&1 &
sleep 2
which xdotool import >/dev/null 2>&1 || (sudo apt-get update -qq && sudo apt-get install -y -qq xdotool imagemagick)
python3 -c "import PIL, PIL.ImageGrab" 2>/dev/null || (sudo apt-get update -qq && sudo apt-get install -y -qq python3-pil)
PROXY_ARG=""
if [ -f .fp/warp.txt ]; then FP_WARP=$(tr -d "[:space:]" < .fp/warp.txt); fi
if [ "${FP_WARP:-0}" = "1" ]; then
  echo "=== WARP SETUP ==="
  curl -fsSL -m 60 -o /tmp/wp.zip https://github.com/bepass-org/warp-plus/releases/download/v1.2.6/warp-plus_linux-amd64.zip && (cd /tmp && unzip -o -q wp.zip && chmod +x /tmp/warp-plus) || echo "WP_DL_FAIL"
  ls -la /tmp/warp-plus || true
  [ -x /tmp/warp-plus ] && (/tmp/warp-plus -b 127.0.0.1:8086 -v --scan --rtt 2s --dns 8.8.8.8 --cache-dir /tmp/wp >/tmp/wp.log 2>&1 &)
  sleep 30
  WIP=$(curl -s -m 25 -x socks5h://127.0.0.1:8086 https://api.ipify.org 2>/dev/null)
  echo "WARP_IP=$WIP"
  echo "WARP_TRACE=$(curl -s -m 25 -x socks5h://127.0.0.1:8086 https://www.cloudflare.com/cdn-cgi/trace 2>/dev/null | tr '\n' ' ')"
  echo "WARP_LOG_HEAD=$(head -c 1200 /tmp/wp.log 2>/dev/null | tr '\n' ' ')"
  echo "WARP_LOG_TAIL=$(tail -c 300 /tmp/wp.log 2>/dev/null | tr '\n' ' ')"
  case "$WIP" in *.*.*.*) PROXY_ARG="--proxy-server=socks5://127.0.0.1:8086";; esac
fi
if [ -z "$PROXY_ARG" ]; then
  TZIP=$(curl -s -m 12 https://ipinfo.io/json | python3 -c "import sys,json; print(json.load(sys.stdin).get('timezone',''))" 2>/dev/null)
  if [ -n "$TZIP" ]; then export TZ="$TZIP"; fi
  echo "TZ_SET=$TZ IPINFO=$(curl -s -m 12 https://ipinfo.io/json | tr '\n' ' ' | head -c 300)"
fi
echo "PROXY_ARG=$PROXY_ARG"
google-chrome --no-sandbox --disable-gpu --no-first-run --no-default-browser-check --disable-blink-features=AutomationControlled $PROXY_ARG --user-data-dir=/tmp/chromeprof --app="https://faucetpay.io/signup" --window-size=1366,900 --window-position=0,0 >/tmp/chrome.log 2>&1 &
sleep 12
WID=$(xdotool search --onlyvisible --name "FaucetPay" 2>/dev/null | head -1)
echo "WID=$WID"
[ -n "$WID" ] && xdotool windowsize "$WID" 1366 900 && xdotool windowmove "$WID" 0 0 && xdotool windowactivate "$WID"
sleep 3
python3 .fp/fp_human2.py
RC=$?
echo "DRIVER_RC=$RC"
sleep 1

echo "=== COOKIES ==="
cp -f /tmp/chromeprof/Default/Cookies /tmp/cookies_copy.db 2>/dev/null
python3 - <<'PY'
import sqlite3
try:
    con=sqlite3.connect('/tmp/cookies_copy.db')
    for r in con.execute("select host_key,name,path,expires_utc,is_secure,is_httponly,hex(encrypted_value) from cookies where host_key like '%faucetpay%'"):
        print('COOKIE', r)
except Exception as e:
    print('COOKIE_ERR', e)
PY

echo "=== SHOTS ==="
ls -la /tmp/fpout/
for f in /tmp/fpout/*.png; do
  [ -f "$f" ] || continue
  b=$(basename "$f" .png)
  convert "$f" -quality 55 "/tmp/fpout/${b}.jpg" 2>/dev/null
  [ -f "/tmp/fpout/${b}.jpg" ] && echo "SHOT_${b} $(base64 -w0 /tmp/fpout/${b}.jpg)"
done
echo "=== END ==="
