#!/usr/bin/env bash
set +e
ulimit -n 65535 2>/dev/null
mkdir -p r117out
TAG=$(sed -n '1p' .r117/trigger.txt | tr -d '\r\n' | tr -cd 'A-Za-z0-9_.-')
MODE=$(sed -n '2p' .r117/trigger.txt | tr -d '\r\n' | tr -cd 'A-Za-z0-9_.-')
ARG=$(sed -n '3p' .r117/trigger.txt | tr -d '\r\n' | tr -cd 'A-Za-z0-9_.-')
[ -z "$TAG" ] && TAG=scan
echo "TAG=$TAG MODE=$MODE ARG=$ARG host=$(hostname) start=$(date -u +%FT%TZ) ulimit=$(ulimit -n)"
if [ "$MODE" = "win2" ] && [ -f .r117/scan_win2.py ]; then
  python3 .r117/scan_win2.py "$TAG" "$ARG" > "r117out/run_${TAG}.log" 2>&1
else
  python3 .r117/scan.py "$TAG" > "r117out/run_${TAG}.log" 2>&1
fi
RC=$?
echo "EXIT=$RC end=$(date -u +%FT%TZ)" >> "r117out/run_${TAG}.log"
tail -50 "r117out/run_${TAG}.log"
mkdir -p /tmp/r117out && cp -r r117out/. /tmp/r117out/
git config user.name ci
git config user.email ci@users.noreply.github.com
BR="r117"
case "$TAG" in r117s2*) BR="r117-$TAG";; esac
for k in 1 2 3 4 5 6 7 8; do
  git fetch -q origin "$BR" 2>/dev/null
  if git rev-parse --verify -q FETCH_HEAD >/dev/null 2>&1; then
    rm -rf r117out
    git checkout -q -f -B "$BR" FETCH_HEAD 2>/dev/null || git reset -q --hard FETCH_HEAD
  else
    rm -rf r117out
    git checkout -q -f -B "$BR" 2>/dev/null
  fi
  mkdir -p r117out && cp -r /tmp/r117out/. r117out/
  git add -f r117out
  git commit -q -m "r117 result $TAG $(date -u +%FT%TZ)" 2>/dev/null || true
  if git push -q -f origin HEAD:"$BR" 2>/dev/null; then echo "PUSHED $k $BR"; break; fi
  sleep 3
done
echo "DONE $(date -u +%FT%TZ)"
