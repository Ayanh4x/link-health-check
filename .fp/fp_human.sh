#!/bin/bash
set -x
mkdir -p /tmp/fpout
export DISPLAY=:55
Xvfb :55 -screen 0 1366x900x24 >/tmp/xvfb.log 2>&1 &
sleep 2
which xdotool import || (sudo apt-get update -qq && sudo apt-get install -y -qq xdotool imagemagick x11-apps)
google-chrome --no-sandbox --disable-gpu --no-first-run --no-default-browser-check --disable-blink-features=AutomationControlled --user-data-dir=/tmp/chromeprof --app="https://faucetpay.io/signup" --window-size=1366,900 --window-position=0,0 >/tmp/chrome.log 2>&1 &
sleep 12
WID=$(xdotool search --onlyvisible --name "FaucetPay" 2>/dev/null | head -1)
echo "WID=$WID"
[ -n "$WID" ] && xdotool windowsize "$WID" 1366 900 && xdotool windowmove "$WID" 0 0 && xdotool windowactivate "$WID"
sleep 3
import -display :55 -window root /tmp/fpout/s0.png; convert /tmp/fpout/s0.png -quality 55 /tmp/fpout/s0.jpg
xdotool mousemove 1019 228 click 1; sleep 0.4; xdotool type --delay 70 'r113lot01@maildrop.cc'
xdotool mousemove 1019 310 click 1; sleep 0.4; xdotool type --delay 70 'lotviewer23'
xdotool mousemove 1019 418 click 1; sleep 0.4; xdotool type --delay 70 'Qwerty#2027LoT'
sleep 0.6
xdotool mousemove 1019 709 click 1
sleep 7
import -display :55 -window root /tmp/fpout/s1.png
convert /tmp/fpout/s1.png -quality 55 /tmp/fpout/s1.jpg
xdotool mousemove 829 581 click 1
sleep 8
import -display :55 -window root /tmp/fpout/s2.png
convert /tmp/fpout/s2.png -quality 55 /tmp/fpout/s2.jpg
xdotool mousemove 1019 709 click 1
sleep 10
import -display :55 -window root /tmp/fpout/s3.png
convert /tmp/fpout/s3.png -quality 55 /tmp/fpout/s3.jpg
echo "=== SHOTS ==="
ls -la /tmp/fpout/
for f in s0 s1 s2 s3; do [ -f /tmp/fpout/$f.jpg ] && echo "SHOT_${f} $(base64 -w0 /tmp/fpout/$f.jpg)"; done
