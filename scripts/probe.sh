#!/usr/bin/env bash
# Read-only internal vantage probe (runs on the CI runner after wg up).
set -uo pipefail
cd "$(dirname "$0")/.."
OUT=out
mkdir -p $OUT
TS=$(date -u +%FT%TZ)

echo "### probe start $TS"
echo "=== ip route (wg)"
ip route | grep -E 'wg0|10\.8\.|default' || true
echo "=== wg show"
sudo wg show 2>&1 || true
echo "=== resolv.conf"
cat /etc/resolv.conf 2>/dev/null | head -10

echo "=== ping 10.8.0.1"
ping -c 2 -W 2 10.8.0.1 2>&1 | tail -3

echo "=== ns probe 10.8.0.1"
for q in leagueoftraders.io api-seoul-1.leagueoftraders.io lot-rank.leagueoftraders.io; do
  printf 'dig@10.8.0.1 %s -> ' "$q"; dig +short +time=2 +tries=1 @10.8.0.1 "$q" A 2>&1 | tr '\n' ' '; echo
done
printf 'dig@10.8.0.1 chaos version.bind -> '; dig +short +time=2 +tries=1 @10.8.0.1 chaos txt version.bind 2>&1 | tr '\n' ' '; echo
printf 'dig@10.8.0.1 PTR 10.8.0.1 -> '; dig +short +time=2 +tries=1 @10.8.0.1 -x 10.8.0.1 2>&1 | tr '\n' ' '; echo

echo "=== DNS names via 10.8.0.1 (resolved only)"
: > $OUT/dns_resolved.tsv
while read -r n; do
  [ -z "$n" ] && continue
  ips=$(dig +short +time=2 +tries=1 @10.8.0.1 "$n" A 2>/dev/null | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' | tr '\n' ' ')
  if [ -n "$ips" ]; then
    echo -e "$n\t$ips" | tee -a $OUT/dns_resolved.tsv
  fi
done < data/names.txt

echo "=== also try public resolver (via tunnel? no, direct) for internal names"
for n in api-seoul-1.leagueoftraders.io lot-rank.leagueoftraders.io my-assets.leagueoftraders.io admin-jeffrey.leagueoftraders.io mysql.jeffrey.leagueoftraders.io presto.jeffrey.leagueoftraders.io nexledger-api.leagueoftraders.io solana-rpc.leagueoftraders.io kibana.log.leagueoftraders.io; do
  printf '%s -> ' "$n"; getent ahostsv4 "$n" 2>/dev/null | awk '{print $1}' | sort -u | tr '\n' ' '; echo
done

echo "=== known internal IP tcp probes"
probe_tcp() { ip=$1; port=$2; if timeout 3 bash -c "exec 3<>/dev/tcp/$ip/$port" 2>/dev/null; then echo "OPEN $ip:$port"; else echo "closed $ip:$port"; fi; }
for hp in 10.8.0.1:53 10.8.0.1:80 10.8.0.1:443 10.8.0.1:3000 10.8.0.1:51820 10.8.0.1:51821 10.8.0.1:8080 10.8.0.1:9100 10.8.0.1:22 192.168.16.2:4222 192.168.16.2:3000 192.168.16.2:80 172.27.0.3:4222 172.24.0.2:4222; do
  probe_tcp "${hp%:*}" "${hp##*:}" &
done | sort
wait

echo "=== probe resolved hosts (ports 1111,80,443,4222,3000,9200)"
: > $OUT/host_probe.tsv
if [ -s $OUT/dns_resolved.tsv ]; then
  awk '{for(i=2;i<=NF;i++) print $1"\t"$i}' $OUT/dns_resolved.tsv | sort -u | while IFS=$'\t' read -r name ip; do
    for p in 1111 80 443 4222 3000 9200; do
      ( if timeout 2 bash -c "exec 3<>/dev/tcp/$ip/$p" 2>/dev/null; then echo -e "$name\t$ip\t$p\topen"; else echo -e "$name\t$ip\t$p\tclosed"; fi ) &
      # limit parallelism
      while [ "$(jobs -rp | wc -l)" -ge 6 ]; do sleep 0.2; done
    done
  done | sort -u | tee -a $OUT/host_probe.tsv
fi

echo "=== http probes on :1111/ping and :80/ping for resolved hosts"
if [ -s $OUT/dns_resolved.tsv ]; then
  awk '{for(i=2;i<=NF;i++) print $1"\t"$i}' $OUT/dns_resolved.tsv | sort -u | while IFS=$'\t' read -r name ip; do
    r1=$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://$ip:1111/ping" 2>/dev/null)
    r2=$(curl -s -m 3 -o /dev/null -w '%{http_code}' -H "Host: $name" "http://$ip/ping" 2>/dev/null)
    echo -e "$name\t$ip\t1111=$r1\t80=$r2"
  done | tee $OUT/http_probe.tsv
fi
echo "### probe done $(date -u +%FT%TZ)"
