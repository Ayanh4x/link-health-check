#!/usr/bin/env python3
"""Small helper for the wg-easy admin API (poll list / harvest client config)."""
import sys, json, time, os, urllib.request, urllib.error, http.cookiejar

API = 'https://vpn.leagueoftraders.io'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def req(method, path, data=None, timeout=25):
    b = None if data is None else json.dumps(data).encode()
    r = urllib.request.Request(API + path, data=b, method=method,
        headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'})
    try:
        resp = op.open(r, timeout=timeout)
        return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()

def poll(mins):
    end = time.time() + mins * 60
    first = True
    while time.time() < end:
        st1, b1 = req('GET', '/api/session')
        if first:
            print('session', st1, b1[:200].decode('utf-8', 'replace'), flush=True)
            first = False
        st, b = req('GET', '/api/wireguard/client')
        print(time.strftime('%FT%TZ', time.gmtime()), 'list', st, len(b), flush=True)
        if st == 200:
            open('out/list.json', 'wb').write(b)
            return 0
        time.sleep(30)
    return 2

def harvest(name):
    clients = json.load(open('out/list.json'))
    print('COUNT', len(clients))
    for c in clients[:20]:
        print('C', c.get('id'), '|', str(c.get('name'))[:40], '|', c.get('address'), '|', c.get('enabled'), '|', c.get('latestHandshakeAt'))
    chosen = None
    # Prefer a brand new client when a free slot exists.
    if len(clients) < 253:
        st, b = req('POST', '/api/wireguard/client', {'name': name})
        print('CREATE', st, b[:300].decode('utf-8', 'replace'), flush=True)
        if st == 200:
            try:
                cj = json.loads(b)
                open('out/create.json', 'wb').write(b)
                chosen = cj.get('id')
            except Exception as e:
                print('create parse err', e)
    if not chosen:
        cands = [c for c in clients if c.get('enabled') is False]
        if not cands:
            cands = sorted(clients, key=lambda c: (c.get('latestHandshakeAt') or ''))
        chosen = cands[0]['id']
        print('CHOSEN_EXISTING', chosen, cands[0].get('name'), cands[0].get('address'))
    st, b = req('GET', '/api/wireguard/client/%s/configuration' % chosen)
    print('CFG', st, len(b))
    open('out/client.conf', 'wb').write(b)
    open('out/chosen_id.txt', 'w').write(str(chosen))
    return 0 if st == 200 else 1

def mkconf():
    txt = open('out/client.conf').read()
    lines = [l.rstrip('\n') for l in txt.splitlines() if l.strip()]
    out = []
    sec = None
    for l in lines:
        if l.startswith('[Interface]'): sec = 'i'; out.append(l); continue
        if l.startswith('[Peer]'): sec = 'p'; out.append(l); continue
        k = l.split('=', 1)[0].strip()
        if sec == 'i' and k == 'DNS':
            continue
        if sec == 'i' and k == 'Address':
            out.append(l); continue
        if sec == 'p' and k == 'AllowedIPs':
            out.append('AllowedIPs = 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 15.165.0.0/16, 89.233.104.0/24')
            continue
        if sec == 'p' and k == 'PersistentKeepalive':
            out.append('PersistentKeepalive = 25'); continue
        out.append(l)
    open('out/wg0.conf', 'w').write('\n'.join(out) + '\n')
    print('wrote out/wg0.conf lines', len(out))
    return 0

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'poll':
        sys.exit(poll(float(sys.argv[2])))
    if cmd == 'harvest':
        sys.exit(harvest(sys.argv[2] if len(sys.argv) > 2 else 'seoul-ops-01'))
    if cmd == 'mkconf':
        sys.exit(mkconf())
