#!/usr/bin/env bash
set -uo pipefail
mkdir -p out2
{
echo "== uname"; uname -a
echo "== egress"; curl -s -m 8 https://api.ipify.org; echo
echo "== dig udp @8.8.8.8"; dig +time=3 +tries=1 @8.8.8.8 example.com A +short
echo "== dig tcp @8.8.8.8"; dig +tcp +time=3 +tries=1 @8.8.8.8 example.com A +short
echo "== ntp udp"
timeout 8 python3 - <<'PY'
import socket
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.settimeout(4)
try:
    s.sendto(b'\x1b'+47*b'\x00',('pool.ntp.org',123)); d,_=s.recvfrom(48); print('NTP reply',len(d))
except Exception as e: print('NTP fail',repr(e))
PY
echo "== resolve vpn"; getent ahostsv4 vpn.leagueoftraders.io | awk '{print $1}' | sort -u
echo "== vpn 51821 session"; curl -s -m 8 -i http://vpn.leagueoftraders.io:51821/api/session | head -12
echo "== vpn 51821 list"
curl -s -m 8 -c /tmp/c -b /tmp/c -o /dev/null http://vpn.leagueoftraders.io:51821/api/session
curl -s -m 8 -b /tmp/c -w '\n[%{http_code}]\n' http://vpn.leagueoftraders.io:51821/api/wireguard/client | head -c 400; echo
echo "== tcp ports on 43.155.199.232"
for port in 22 80 443 3000 5000 51820 51821 7777 8080 8443 9090 9100; do
  if timeout 3 bash -c "exec 3<>/dev/tcp/43.155.199.232/$port" 2>/dev/null; then echo "OPEN $port"; else echo "closed $port"; fi
done
echo "== https via 43.155.199.232 SNI vpn"; curl -s -m 8 --resolve vpn.leagueoftraders.io:443:43.155.199.232 -o /dev/null -w 'vpn443=%{http_code}\n' https://vpn.leagueoftraders.io/
echo "== hostname 43.155.199.232"; curl -s -m 8 -k https://43.155.199.232/ -o /dev/null -w 'https_ip=%{http_code}\n'
} > out2/netprobe.txt 2>&1
cat out2/netprobe.txt
