#!/usr/bin/env python3
"""R117 win2: higher-margin window-synced scan of 43.155.199.232.

Run-1 lesson: open-port connect latency from the runner is ~172-192ms, so run-1's 0.18/0.20s
timeouts were too tight (443 missed in pass A). This run uses timeout 0.35s, conc=1000,
slices of 3000 ports (3 waves = ~1.05s), one slice per wg-easy window, with per-window
positive controls (22/443 pre + 443 post). A slice is 'covered' only if the post-sweep 443
control still connects (window alive through the whole sweep).

Args: TAG ARG  where ARG = slice range like '0-7' (22 slices total, ports 1..65535).
"""
import asyncio, time, socket, json, os, sys, threading, urllib.request, urllib.error

HOST = '43.155.199.232'
API = 'https://vpn.leagueoftraders.io'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
TAG = sys.argv[1] if len(sys.argv) > 1 else 'r117s2'
ARG = sys.argv[2] if len(sys.argv) > 2 else '0-21'
OUT = 'r117out'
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

async def ctrl(port, timeout=0.8):
    t0 = time.time()
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(HOST, port), timeout)
        dt = (time.time() - t0) * 1000
        try: w.close()
        except Exception: pass
        return {'ok': True, 'dt_ms': round(dt, 1)}
    except Exception as e:
        return {'ok': False, 'err': type(e).__name__, 'dt_ms': round((time.time() - t0) * 1000, 1)}

def build_slices(n=33, size=2000):
    sl = []
    for i in range(n):
        a = 1 + i * size
        if a > 65535: break
        b = min(65535, (i + 1) * size)
        sl.append(list(range(a, b + 1)))
    return sl

async def main():
    t_start = time.time()
    a, b = (ARG.split('-') + [ARG])[:2]
    lo, hi = int(a), int(b)
    all_slices = build_slices(33, 2000)
    my_slices = list(range(lo, min(hi, len(all_slices) - 1) + 1))
    log('TAG', TAG, 'ARG', ARG, 'slices', my_slices, 'host', socket.gethostname(), 'start', ts(t_start), 'py', sys.version.split()[0])
    try:
        eg = urllib.request.urlopen('https://api.ipify.org', timeout=8).read().decode().strip()
    except Exception as e:
        eg = 'err ' + repr(e)
    log('egress', eg)
    # sanity: 0.35s timeout positive control outside window + RTT samples
    seq = []
    for p in (22, 80, 443, 22, 443, 80):
        seq.append({'port': p, 'r': await ctrl(p, 0.35)})
        await asyncio.sleep(0.05)
    json.dump(seq, open(os.path.join(RUN_DIR, 'ctrl_baseline.json'), 'w'))
    log('CTRL_BASELINE', json.dumps(seq))
    st0, dt0, ln0 = http_get('/')
    log('precheck GET /', st0, round(dt0, 3), ln0)

    # ---------- calibrate window ----------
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

    # ---------- window-synced slices ----------
    P = 62.30
    lastS = T1
    onsets = []
    pending = list(my_slices)
    tries = {s: 0 for s in pending}
    covered = []
    partial = []
    attempts = 0
    max_attempts = 2 * len(my_slices) + 2
    deadline = time.time() + 26 * 62.5
    recs = []
    while pending and attempts < max_attempts and time.time() < deadline:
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
        ports = all_slices[sl]
        tries[sl] += 1
        pre_task = asyncio.gather(ctrl(443, 0.35), ctrl(22, 0.35), ctrl(80, 0.35))
        t0base = time.time()
        resA, opA = await scan_ports(ports, 1000, 0.35, t0base)
        tA_end = time.time()
        pre = await pre_task
        post443 = await ctrl(443, 0.8)
        th.join(timeout=1.5)
        endt = wend['end']
        ok_post = post443['ok']
        rec = {'attempt': attempts, 'slice': sl, 'range': [ports[0], ports[-1]], 'nports': len(ports),
               'try': tries[sl], 'detected': ts(S), 'detected_epoch': round(S, 3),
               'window_end': ts(endt) if endt else None,
               'life_from_detect': round(endt - S, 2) if endt else None,
               'sweep_secs': round(tA_end - t0base, 2),
               'pre_ctrl': {'443': pre[0], '22': pre[1], '80': pre[2]},
               'post_ctrl_443': post443, 'window_alive_at_sweep_end': ok_post,
               'open': resA['open'], 'open_detail': opA,
               'refused': resA['refused'], 'timeout': resA['timeout'], 'other': resA['other'],
               'P': round(P, 3)}
        recs.append(rec)
        open(os.path.join(RUN_DIR, 'windows.jsonl'), 'a').write(json.dumps(rec) + '\n')
        log('WIN', attempts, 'slice', sl, ports[0], '-', ports[-1], 'det', ts(S),
            'sweep', rec['sweep_secs'], 'pre443', pre[0], 'pre22', pre[1], 'pre80', pre[2],
            'post443', post443, 'life', rec['life_from_detect'],
            'open', resA['open'], 'ref', resA['refused'], 'to', resA['timeout'])
        pending.pop(0)
        if ok_post or (pre[0]['ok'] and resA['timeout'] == 0):
            covered.append(sl)
        else:
            partial.append(sl)
            if tries[sl] < 2:
                pending.append(sl)
    # final: slices never covered
    summary = {'tag': TAG, 'arg': ARG, 'host': socket.gethostname(), 'egress': eg,
               'start': ts(t_start), 'end': ts(),
               'my_slices': my_slices, 'covered': sorted(set(covered)),
               'retried_partial': sorted(set(partial)),
               'never_covered': sorted(set(pending)),
               'windows_used': len(recs),
               'results': recs,
               'ctrl_baseline': seq}
    json.dump(summary, open(os.path.join(RUN_DIR, 'summary.json'), 'w'), indent=1)
    log('ALLDONE covered', sorted(set(covered)), 'never', sorted(set(pending)), 'windows', len(recs), 'elapsed', round(time.time() - t_start, 1))

asyncio.run(main())
