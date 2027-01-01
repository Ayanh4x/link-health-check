#!/usr/bin/env python3
"""R117 full-port + wg-easy-window-synced TCP scan of 43.155.199.232 from a GitHub Actions runner.

Phases:
  1) baseline full 1-65535 TCP connect x2 (conc=1000/0.45s, conc=800/0.65s) + hot verify
  2) calibrate vpn.leagueoftraders.io ~62s window via GET / polls
  3) 11 window-synced slices covering all 65535 ports (2 passes each) + hot-port hammer
Outputs JSON under r117out/run_<TAG>/.
"""
import asyncio, time, socket, ssl, json, os, sys, threading, urllib.request, urllib.error

HOST = '43.155.199.232'
API = 'https://vpn.leagueoftraders.io'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
OUT = 'r117out'
TAG = sys.argv[1] if len(sys.argv) > 1 else 'x'
RUN_DIR = os.path.join(OUT, 'run_' + TAG)
os.makedirs(RUN_DIR, exist_ok=True)
LOGF = open(os.path.join(RUN_DIR, 'scan.log'), 'a', buffering=1)

def ts(t=None):
    t = time.time() if t is None else t
    return time.strftime('%FT%TZ', time.gmtime(t)) + '.%03d' % int((t % 1) * 1000)

def log(*a):
    line = ts() + ' ' + ' '.join(str(x) for x in a)
    LOGF.write(line + '\n')
    print(line, flush=True)

def http_get(path='/', timeout=6):
    t0 = time.time()
    req = urllib.request.Request(API + path, headers={
        'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Connection': 'close'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            b = resp.read(600)
            return resp.status, time.time() - t0, len(b)
    except urllib.error.HTTPError as e:
        try: b = e.read(300)
        except Exception: b = b''
        return e.code, time.time() - t0, len(b)
    except Exception:
        return 0, time.time() - t0, 0

async def scan_ports(ports, conc, timeout, tbase):
    sem = asyncio.Semaphore(conc)
    st = {'open': [], 'refused': 0, 'timeout': 0, 'other': 0, 'other_ex': {}}
    opend = {}
    async def one(p):
        async with sem:
            t0 = time.time()
            try:
                r, w = await asyncio.wait_for(asyncio.open_connection(HOST, p), timeout)
                dt = time.time() - t0
                st['open'].append(p)
                opend[str(p)] = {'t0': round(t0 - tbase, 3), 'dt_ms': round(dt * 1000, 1)}
                try: w.close()
                except Exception: pass
            except asyncio.TimeoutError:
                st['timeout'] += 1
            except ConnectionRefusedError:
                st['refused'] += 1
            except OSError as e:
                if getattr(e, 'errno', None) == 111:
                    st['refused'] += 1
                else:
                    k = '%s:%s' % (type(e).__name__, getattr(e, 'errno', ''))
                    st['other'] += 1
                    st['other_ex'][k] = st['other_ex'].get(k, 0) + 1
            except Exception as e:
                k = type(e).__name__
                st['other'] += 1
                st['other_ex'][k] = st['other_ex'].get(k, 0) + 1
    await asyncio.gather(*[one(p) for p in ports])
    st['open'] = sorted(set(st['open']))
    return st, opend

def quick_fp(port, host_header='vpn.leagueoftraders.io'):
    out = {}
    try:
        s = socket.create_connection((HOST, port), timeout=1.2)
        s.settimeout(1.2)
        req = ('GET / HTTP/1.1\r\nHost: %s\r\nUser-Agent: %s\r\nAccept: */*\r\nConnection: close\r\n\r\n' % (host_header, UA)).encode()
        s.sendall(req)
        data = b''
        try:
            while len(data) < 1200:
                chunk = s.recv(1024)
                if not chunk: break
                data += chunk
        except Exception:
            pass
        s.close()
        out['http_raw'] = data[:600].decode('utf-8', 'replace')
        out['http_line'] = data.split(b'\r\n', 1)[0].decode('utf-8', 'replace')
    except Exception as e:
        out['http_err'] = repr(e)
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        s = socket.create_connection((HOST, port), timeout=1.2)
        ss = ctx.wrap_socket(s, server_hostname=host_header)
        out['tls'] = ss.version()
        ss.close()
    except Exception as e:
        out['tls_err'] = repr(e)
    return out

def build_slices(n=11):
    total = 65535
    size = (total + n - 1) // n
    sl = []
    a = 1
    while a <= total:
        b = min(total, a + size - 1)
        sl.append(list(range(a, b + 1)))
        a = b + 1
    return sl

async def main():
    t_start = time.time()
    log('TAG', TAG, 'host', socket.gethostname(), 'start', ts(t_start), 'py', sys.version.split()[0])
    try:
        eg = urllib.request.urlopen('https://api.ipify.org', timeout=8).read().decode().strip()
    except Exception as e:
        eg = 'err ' + repr(e)
    log('egress', eg)
    try:
        rc = socket.getaddrinfo('vpn.leagueoftraders.io', 443)[0][4]
        log('dns vpn.leagueoftraders.io', rc[0])
    except Exception as e:
        log('dns err', repr(e))
    st0, dt0, ln0 = http_get('/')
    log('precheck GET /', st0, round(dt0, 3), ln0)

    # ---------- Phase 1: baseline full-port ----------
    base_summary = []
    for name, conc, to in [('base1', 1000, 0.45), ('base2', 800, 0.65)]:
        t0 = time.time()
        st, opend = await scan_ports(range(1, 65536), conc, to, t0)
        el = time.time() - t0
        rec = {'phase': name, 'conc': conc, 'timeout': to, 'elapsed': round(el, 2),
               'start': ts(t0), 'end': ts(), 'stats': st, 'open_detail': opend}
        json.dump(rec, open(os.path.join(RUN_DIR, name + '.json'), 'w'))
        log('BASELINE', name, 'conc', conc, 'to', to, 'elapsed', round(el, 2),
            'open', st['open'], 'refused', st['refused'], 'timeout', st['timeout'],
            'other', st['other'], json.dumps(st['other_ex']))
        base_summary.append({'name': name, 'open': st['open'], 'elapsed': round(el, 2),
                             'refused': st['refused'], 'timeout': st['timeout'], 'other': st['other']})
        await asyncio.sleep(1)

    hot = [22, 80, 443, 3000, 3306, 4222, 5000, 51820, 51821, 51822, 5432, 6379, 6443, 8000, 8080,
           8200, 8443, 8500, 9000, 9090, 9100, 10250, 2375, 2376, 2019, 2379]
    tres = {}
    for p in hot:
        ok = 0; dts = []
        for _ in range(3):
            t0 = time.time()
            try:
                r, w = await asyncio.wait_for(asyncio.open_connection(HOST, p), 1.5)
                ok += 1; dts.append(round((time.time() - t0) * 1000, 1)); w.close()
            except Exception:
                pass
            await asyncio.sleep(0.05)
        tres[p] = {'ok': ok, 'dts': dts}
    json.dump(tres, open(os.path.join(RUN_DIR, 'hot_verify.json'), 'w'))
    log('HOT_VERIFY', json.dumps({p: v['ok'] for p, v in tres.items()}))

    # ---------- Phase 2: calibrate window ----------
    hist = []
    st, dt, ln = http_get('/')
    hist.append([ts(), st, round(dt, 3), ln])
    T1 = None; t_cal0 = time.time()
    while time.time() - t_cal0 < 190:
        if st == 200:
            T1 = time.time(); break
        time.sleep(max(0.05, 1.5 - dt))
        st, dt, ln = http_get('/')
        hist.append([ts(), st, round(dt, 3), ln])
    if T1 is None:
        log('CALIB FAIL no 200 within 190s')
        json.dump(hist, open(os.path.join(RUN_DIR, 'calib.json'), 'w'))
        return
    log('CALIB first 200 at', ts(T1), 'req_start', ts(T1 - dt), 'dt', round(dt, 3), 'reqs', len(hist))
    E1 = None
    while time.time() < T1 + 15:
        time.sleep(max(0.05, 0.35 - dt))
        st, dt, ln = http_get('/')
        hist.append([ts(), st, round(dt, 3), ln])
        if st != 200:
            E1 = time.time(); break
    log('CALIB window1 end', ts(E1) if E1 else None, 'life_from_first200', round(E1 - T1, 2) if E1 else None)
    json.dump(hist, open(os.path.join(RUN_DIR, 'calib.json'), 'w'))

    # ---------- Phase 3: window-synced full-port slices ----------
    slices = build_slices(11)
    pending = list(range(len(slices)))
    P = 62.33
    lastS = T1
    onsets = []
    attempts = 0
    deadline = time.time() + 15 * 62.5
    fp_results = {}
    while pending and attempts < 16 and time.time() < deadline:
        attempts += 1
        Tpred = lastS + P
        time.sleep(max(0.0, Tpred - 1.6 - time.time()))
        S = None
        while time.time() < Tpred + 1.8:
            st, dt, ln = http_get('/')
            if st == 200:
                S = time.time(); break
            time.sleep(max(0.03, 0.4 - dt))
        if S is None:
            log('WIN attempt', attempts, 'missed at pred', ts(Tpred), '- slow poll')
            t_end = time.time() + 70
            while time.time() < t_end:
                st, dt, ln = http_get('/')
                if st == 200:
                    S = time.time(); break
                time.sleep(max(0.05, 1.0 - dt))
            if S is None:
                log('WIN attempt', attempts, 'no window in 70s'); continue
        if onsets:
            dS = S - onsets[-1]
            if 58 < dS < 67:
                P = 0.6 * P + 0.4 * dS
        onsets.append(S); lastS = S
        wend = {'end': None}
        def watch(S=S, wend=wend):
            while time.time() < S + 12:
                st, dt, ln = http_get('/')
                if st != 200:
                    wend['end'] = time.time(); return
                time.sleep(max(0.03, 0.3 - dt))
        th = threading.Thread(target=watch, daemon=True); th.start()
        sl = pending[0]
        ports = slices[sl]
        t0base = time.time()
        resA, opA = await scan_ports(ports, 1200, 0.18, t0base)
        tA_end = time.time()
        fpt = None
        other_open = [p for p in resA['open'] if p not in (22, 80, 443)]
        if other_open:
            def fpth(ol=other_open):
                for p in ol:
                    fp_results[p] = quick_fp(p)
            fpt = threading.Thread(target=fpth, daemon=True); fpt.start()
        else:
            def hammers():
                # light hammer of hot ports during the remainder of the window (skip if fp thread)
                pass
        resB, opB = await scan_ports(ports, 800, 0.2, t0base)
        tB_end = time.time()
        if fpt is not None:
            fpt.join(timeout=2.0)
        th.join(timeout=3)
        endt = wend['end']
        rec = {'attempt': attempts, 'slice': sl, 'range': [ports[0], ports[-1]],
               'detected': ts(S), 'detected_epoch': round(S, 3),
               'window_end': ts(endt) if endt else None,
               'life_from_detect': round(endt - S, 2) if endt else None,
               'passA': resA, 'passA_secs': round(tA_end - t0base, 2), 'passA_open_detail': opA,
               'passB': resB, 'passB_secs': round(tB_end - tA_end, 2), 'passB_open_detail': opB,
               'P': round(P, 3)}
        open(os.path.join(RUN_DIR, 'windows.jsonl'), 'a').write(json.dumps(rec) + '\n')
        log('WIN', attempts, 'slice', sl, ports[0], '-', ports[-1], 'det', ts(S),
            'life', rec['life_from_detect'],
            'A open', resA['open'], 'ref', resA['refused'], 'to', resA['timeout'], 'el', rec['passA_secs'],
            '|| B open', resB['open'], 'ref', resB['refused'], 'to', resB['timeout'], 'el', round(tB_end - tA_end, 2))
        if fp_results:
            json.dump({str(k): v for k, v in fp_results.items()}, open(os.path.join(RUN_DIR, 'fingerprints.json'), 'w'))
            for k, v in fp_results.items():
                log('FP', k, json.dumps(v)[:400])
        pending.pop(0)

    summary = {'tag': TAG, 'host': socket.gethostname(), 'egress': eg, 'start': ts(t_start), 'end': ts(),
               'baseline': base_summary, 'hot_verify': {str(p): v['ok'] for p, v in tres.items()},
               'slices_total': len(slices), 'slices_covered': len(slices) - len(pending),
               'slices_uncovered': [[slices[i][0], slices[i][-1]] for i in pending],
               'windows': [{'attempt': json.loads(l)['attempt'], 'slice': json.loads(l)['slice'],
                            'detected': json.loads(l)['detected'],
                            'life': json.loads(l)['life_from_detect'],
                            'A_open': json.loads(l)['passA']['open'],
                            'B_open': json.loads(l)['passB']['open'],
                            'A_el': json.loads(l)['passA_secs'], 'B_el': json.loads(l)['passB_secs']}
                           for l in (open(os.path.join(RUN_DIR, 'windows.jsonl')).read().splitlines() if os.path.exists(os.path.join(RUN_DIR, 'windows.jsonl')) else [])],
               'fingerprints': {str(k): v for k, v in fp_results.items()}}
    json.dump(summary, open(os.path.join(RUN_DIR, 'summary.json'), 'w'), indent=1)
    log('ALLDONE covered', len(slices) - len(pending), '/', len(slices), 'elapsed', round(time.time() - t_start, 1))

asyncio.run(main())
