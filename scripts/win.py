#!/usr/bin/env python3
import time, os, json, urllib.request, urllib.error

API='https://vpn.leagueoftraders.io'
OUT=os.environ.get('WIN_OUT') or os.path.join(os.getcwd(),'out')
LOG=os.path.join(OUT,'r71win.log')
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
END=time.time()+float(os.environ.get('WIN_SECS','21000'))

def req(path, timeout=6, method='GET', data=None):
    r=urllib.request.Request(API+path, data=(json.dumps(data).encode() if data else None), method=method,
        headers={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Connection':'close'})
    if data: r.add_header('Content-Type','application/json')
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()

def log(s):
    line=time.strftime('%FT%TZ',time.gmtime())+' '+s
    with open(LOG,'a') as f: f.write(line+'\n')

log('win start pid=%d secs=%d' % (os.getpid(), int(END-time.time())))
n=0; hits=0; last=502
while time.time()<END:
    st,b=req('/', timeout=5)
    n+=1
    if st!=last:
        log('slash %s %d (was %s)' % (st, len(b), last))
        last=st
    if st==200:
        hits+=1
        s2,b2=req('/api/session', timeout=5)
        s3,b3=req('/api/wireguard/client', timeout=6)
        log('HIT slash=200 session=%s(%d) list=%s(%d)' % (s2, len(b2), s3, len(b3)))
        if s3==200:
            try:
                json.loads(b3)
                tmp=os.path.join(OUT,'list.json.tmp')
                open(tmp,'wb').write(b3)
                os.replace(tmp, os.path.join(OUT,'list.json'))
                open(os.path.join(OUT,'r71win_list_%d.json'%int(time.time())),'wb').write(b3)
                log('WROTE list.json len=%d' % len(b3))
            except Exception as e:
                log('list parse err %r' % e)
        elif s3==500:
            log('list500 body=' + b3[:200].decode('utf-8','replace').replace('\n',' ')[:200])
        time.sleep(1)
        continue
    if n % 200 == 0:
        log('alive n=%d hits=%d' % (n,hits))
    time.sleep(2.0)
log('win end n=%d hits=%d' % (n,hits))
