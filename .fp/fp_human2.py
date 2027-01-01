#!/usr/bin/env python3
# FaucetPay signup driver: pure X11 XTEST (no CDP) + screenshot pixel detection.
# Runs on GitHub Actions runner with real Google Chrome (--app --no-sandbox).
import os, sys, time, subprocess, ctypes, random
from ctypes import c_void_p, c_int, c_char_p, c_ulong, c_uint
from PIL import Image

DISP = os.environ.get('DISPLAY', ':55')
OUT  = os.environ.get('FP_OUT', '/tmp/fpout')
EMAIL = os.environ.get('FP_EMAIL', 'r113lot01@maildrop.cc')
USER  = os.environ.get('FP_USER', 'lotviewer23')
PASS  = os.environ.get('FP_PASS', 'Qwerty#2027LoT')
os.makedirs(OUT, exist_ok=True)
random.seed(int(time.time()))

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

# ---------- X11 XTEST ----------
X = ctypes.CDLL('libX11.so.6')
XT = ctypes.CDLL('libXtst.so.6')
X.XOpenDisplay.restype = c_void_p
X.XOpenDisplay.argtypes = [c_char_p]
X.XStringToKeysym.restype = c_ulong
X.XStringToKeysym.argtypes = [c_char_p]
X.XKeysymToKeycode.restype = c_uint
X.XKeysymToKeycode.argtypes = [c_void_p, c_ulong]
X.XkbKeycodeToKeysym.restype = c_ulong
X.XkbKeycodeToKeysym.argtypes = [c_void_p, c_uint, c_int, c_int]
X.XFlush.argtypes = [c_void_p]
XT.XTestFakeMotionEvent.argtypes = [c_void_p, c_int, c_int, c_int, c_ulong]
XT.XTestFakeButtonEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
XT.XTestFakeKeyEvent.argtypes = [c_void_p, c_uint, c_int, c_ulong]
KEYNAME = {'@': 'at', '#': 'numbersign', '.': 'period', '!': 'exclam', '-': 'minus',
           '_': 'underscore', '+': 'plus', ' ': 'space'}

class XD:
    def __init__(self):
        self.d = X.XOpenDisplay(DISP.encode())
        if not self.d:
            raise SystemExit('cannot open display ' + DISP)
    def move(self, x, y):
        XT.XTestFakeMotionEvent(self.d, -1, int(x), int(y), 0); X.XFlush(self.d)
    def click(self, x, y, pause=0.10):
        self.move(x, y); time.sleep(0.09)
        XT.XTestFakeButtonEvent(self.d, 1, 1, 0); X.XFlush(self.d); time.sleep(0.07)
        XT.XTestFakeButtonEvent(self.d, 1, 0, 0); X.XFlush(self.d); time.sleep(pause)
    def key(self, name, mods=()):
        ks = X.XStringToKeysym(name.encode())
        kc = X.XKeysymToKeycode(self.d, ks)
        if not kc:
            log('nokey', name); return
        for m in mods:
            XT.XTestFakeKeyEvent(self.d, X.XKeysymToKeycode(self.d, X.XStringToKeysym(m.encode())), 1, 0)
        XT.XTestFakeKeyEvent(self.d, kc, 1, 0); X.XFlush(self.d); time.sleep(0.05)
        XT.XTestFakeKeyEvent(self.d, kc, 0, 0)
        for m in reversed(mods):
            XT.XTestFakeKeyEvent(self.d, X.XKeysymToKeycode(self.d, X.XStringToKeysym(m.encode())), 0, 0)
        X.XFlush(self.d); time.sleep(0.055)
    def type(self, text, delay=(0.09, 0.16)):
        for ch in text:
            nm = KEYNAME.get(ch, ch)
            ks = X.XStringToKeysym(nm.encode())
            kc = X.XKeysymToKeycode(self.d, ks)
            if not kc:
                log('nokey', repr(ch)); continue
            lvl0 = X.XkbKeycodeToKeysym(self.d, kc, 0, 0)
            lvl1 = X.XkbKeycodeToKeysym(self.d, kc, 0, 1)
            self.key(nm, ('Shift_L',) if (lvl0 != ks and lvl1 == ks) else ())
            time.sleep(random.uniform(*delay))

# ---------- screenshot ----------
_n = [0]
def grab(tag=None):
    im = None
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab(xdisplay=DISP).convert('RGB')
    except Exception:
        p = os.path.join(OUT, 'tmp.png')
        subprocess.run(['import', '-display', DISP, '-window', 'root', p], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        im = Image.open(p).convert('RGB')
    if tag:
        _n[0] += 1
        im.save(os.path.join(OUT, '%02d_%s.png' % (_n[0], tag)))
    return im

# ---------- detectors ----------
def br(p): return (p[0] + p[1] + p[2]) / 3.0
def grp(a, gap=3):
    out = []; s = None; p = None
    for y in a:
        if s is None: s = y
        elif y - p <= gap: p = y; continue
        else: out.append((s, p)); s = y
        p = y
    if s is not None: out.append((s, p))
    return out

def detect_inputs(img, x=1000):
    px = img.load(); W, H = img.size
    seg = [y for y in range(60, H)
           if 22 <= px[x, y][0] <= 33 and 25 <= px[x, y][1] <= 36 and 31 <= px[x, y][2] <= 45
           and 5 <= px[x, y][2] - px[x, y][0] <= 13]
    runs = [(a, b) for a, b in grp(seg) if 30 <= b - a + 1 <= 70]
    return [(a, b, (a + b) // 2) for a, b in runs]

def measure_width(img, box, xr=(812, 1215), thr=150):
    px = img.load(); a, b = box[0], box[1]; xs = []
    for y in range(a + 5, max(a + 6, b - 4)):
        for x in range(xr[0], xr[1]):
            r, g, bb = px[x, y]
            if (r + g + bb) / 3.0 > thr and abs(r - g) < 25 and abs(g - bb) < 25:
                xs.append(x)
    return (max(xs) - min(xs)) if xs else 0

def detect_widget(img):
    px = img.load(); W, H = img.size
    xs = range(815, 1221, 4)
    rows = []
    for y in range(60, H):
        c = sum(1 for x in xs if br(px[x, y]) > 110)
        if c > 0.85 * len(xs): rows.append(y)
    g = grp(rows)
    pairs = []
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            if 54 <= g[j][1] - g[i][0] <= 74: pairs.append((g[i][0], g[j][1]))
    if not pairs: return None
    def vline(x, top, bot):
        c = sum(1 for y in range(top, bot + 1, 2) if br(px[x, y]) > 90)
        return c > 0.6 * ((bot - top) // 2 + 1)
    best = None
    for top, bot in pairs:
        left = next((x for x in range(770, 900) if vline(x, top, bot)), 807)
        right = next((x for x in range(1330, 1100, -1) if vline(x, top, bot)), 1226)
        grey = red = green = orange = 0
        for y in range(top + 8, min(top + 56, bot - 6)):
            for x in range(left + 4, left + 42):
                r, gc, b = px[x, y]
                if abs(r - gc) < 14 and abs(gc - b) < 14 and 110 < r < 210: grey += 1
                if r >= 160 and gc <= 115 and b <= 115 and r - gc >= 50 and r - b >= 50: red += 1
                if gc - r >= 25 and gc >= 90 and gc >= b and r < 150: green += 1
            for x in range(max(left, right - 130), right - 8):
                r, gc, b = px[x, y]
                if r > 190 and 80 < gc < 190 and b < 110: orange += 1
        xs2 = []
        for y in range(top + 10, max(top + 11, bot - 10)):
            for x in range(left + 45, min(right - 100, left + 330)):
                r, gc, b = px[x, y]
                if (r + gc + b) / 3.0 > 170: xs2.append(x)
        tw = (max(xs2) - min(xs2)) if xs2 else 0
        logo = orange >= 60
        if grey > 40 and red < 10: sub = (3, grey)
        elif red >= 8: sub = (2, red)
        elif green >= 8: sub = (1, green)
        else: sub = (0, tw)
        key = (1 if logo else 0, sub, grey + red + green)
        if best is None or key > best[0]:
            best = (key, dict(top=top, bot=bot, left=left, right=right, grey=grey, red=red,
                              green=green, tw=tw, orange=orange, logo=logo,
                              checkbox=(grey > 40 and red < 10), failed=(red >= 8)))
    return best[1]

def classify(img):
    w = detect_widget(img)
    if not w: return ('none', None)
    if w['failed']: return ('failed', w)
    if w['checkbox']: return ('checkbox', w)
    if w['green'] >= 8 and w['tw'] <= 66: return ('success', w)
    if w['green'] >= 8: return ('verifying', w)
    return ('other', w)

def detect_button(img):
    px = img.load(); W, H = img.size
    rows = []
    for y in range(60, H):
        c = 0; n = 0
        for x in range(830, 1190, 6):
            r, g, b = px[x, y]; n += 1
            if b > 110 and b - r > 40 and 55 < g < 150 and 30 < r < 120: c += 1
        if c / n > 0.6: rows.append(y)
    return [(a, b, (a + b) // 2) for a, b in grp(rows) if b - a >= 10]

def detect_accept(img):
    px = img.load(); W, H = img.size
    rows = []
    for y in range(740, H):
        c = 0; n = 0
        for x in range(690, 790, 4):
            r, g, b = px[x, y]; n += 1
            if b > 140 and b - r > 55 and 85 < g < 170 and 30 < r < 130: c += 1
        if c / n > 0.55: rows.append(y)
    g = [r for r in grp(rows) if r[1] - r[0] >= 8]
    if not g: return None
    top, bot = g[0]
    cy = (top + bot) // 2
    left = None
    for x in range(640, 760):
        r, gc, b = px[x, cy]
        if b > 140 and b - r > 55 and 85 < gc < 170: left = x; break
    return dict(top=top, bot=bot, cy=cy, left=left)

def hclick(xd, x, y, nsteps=14, step=(0.02, 0.045), dwell=(0.15, 0.35)):
    sx = x + random.randint(-90, -40); sy = y + random.randint(12, 40)
    for i in range(1, nsteps + 1):
        f = i / float(nsteps)
        xd.move(sx + (x - sx) * f + random.uniform(-1.5, 1.5), sy + (y - sy) * f + random.uniform(-1.5, 1.5))
        time.sleep(random.uniform(*step))
    time.sleep(random.uniform(*dwell))
    xd.move(x + random.randint(-1, 1), y + random.randint(-1, 1)); time.sleep(0.06)
    xd.click(x + random.randint(-1, 1), y + random.randint(-1, 1))

def find_inputs_wait(xd, want=3, timeout=70):
    t0 = time.time(); last = None
    while time.time() - t0 < timeout:
        im = grab(); ins = detect_inputs(im); last = ins
        if len(ins) >= want: return im, ins
        time.sleep(2)
    return grab(), last

def dismiss_banner(xd, im):
    acc = detect_accept(im)
    if acc and acc['left']:
        log('banner accept', acc)
        hclick(xd, acc['left'] + 163, acc['cy']); time.sleep(1.2)
        return True
    return False

def fill_field(xd, idx, value, ref_w, kind, tol=4, xr=(812, 1215)):
    for att in range(4):
        im = grab(); ins = detect_inputs(im)
        if len(ins) <= idx:
            log('FAIL field', kind, 'input idx missing', ins); return False
        box = ins[idx]
        cx = 1015 + random.randint(-5, 5); cy = box[2]
        hclick(xd, cx, cy); time.sleep(0.6)
        xd.key('a', ('Control_L',)); time.sleep(0.15)
        xd.type(value)
        # poll until rendered text width stabilises
        last = -1; stable = 0; w = -1; t0 = time.time()
        while time.time() - t0 < 12:
            time.sleep(0.6)
            im = grab(); ins2 = detect_inputs(im)
            w = measure_width(im, ins2[idx], xr) if len(ins2) > idx else -1
            if w > 0 and abs(w - last) <= 1: stable += 1
            else: stable = 0
            last = w
            if stable >= 2: break
        time.sleep(0.8)
        im = grab(); ins2 = detect_inputs(im)
        w = measure_width(im, ins2[idx], xr) if len(ins2) > idx else -1
        log('field', kind, 'try', att, 'width', w, 'ref', ref_w)
        if abs(w - ref_w) <= tol: return True
    return False

def attempt_signup(xd, attempt):
    im, ins = find_inputs_wait(xd, 3, 60)
    log('inputs', ins[:4])
    if len(ins) < 3: return False
    dismiss_banner(xd, im)
    im = grab('s0_ready'); ins = detect_inputs(im)
    if len(ins) < 3:
        log('inputs after banner', ins); im, ins = find_inputs_wait(xd, 3, 20)
    ok_e = fill_field(xd, 0, EMAIL, 155, 'email', 4, (812, 1215))
    ok_u = fill_field(xd, 1, USER, 82, 'user', 4, (812, 1215))
    ok_p = fill_field(xd, 2, PASS, 117, 'pass', 6, (812, 1150))
    grab('s1_filled')
    log('fill results', ok_e, ok_u, ok_p)
    if not (ok_e and ok_u and ok_p):
        log('fill verify failed'); return False
    # submit via Enter, fallback to clicking the Create button
    xd.key('Return')
    t0 = time.time(); submit2 = False; widget_seen = False; clicked = False; last_st = None
    success = False; failed = False; last_click = 0.0; last_change = time.time()
    while time.time() - t0 < 150:
        im = grab(); st, w = classify(im)
        el = time.time() - t0
        if st != last_st:
            log('state', st, 't=%.1f' % el, w and (w.get('tw'), w.get('grey'), w.get('red'), w.get('green'), w.get('logo')))
            last_st = st; last_change = time.time()
        if st == 'none':
            if widget_seen:
                success = True; log('widget collapsed at %.1fs -> success' % el); break
            if (not submit2) and el > 6:
                btns = detect_button(im)
                if btns:
                    log('no widget; click create button', btns[0], 't=%.1f' % el)
                    hclick(xd, 1015, btns[0][0] + 8); submit2 = True
        elif st == 'success':
            widget_seen = True; success = True; log('success state t=%.1f' % el); break
        elif st == 'failed':
            failed = True; log('failed state t=%.1f' % el); break
        elif st == 'checkbox':
            widget_seen = True
            if not clicked:
                time.sleep(random.uniform(1.2, 2.6))
                wb = detect_widget(grab()) or w
                log('click checkbox', wb['left'] + 20, wb['top'] + 31, 't=%.1f' % el)
                hclick(xd, wb['left'] + 20, wb['top'] + 31); clicked = True; last_click = time.time()
            elif time.time() - last_click > 12:
                log('re-click checkbox t=%.1f' % el)
                hclick(xd, w['left'] + 20, w['top'] + 31); last_click = time.time()
        elif st in ('verifying', 'other'):
            if w and w.get('logo'): widget_seen = True
        if clicked and (time.time() - max(last_change, last_click)) > 25:
            log('clicked; no state change for 25s, giving up t=%.1f' % el); break
        time.sleep(1.0)
    log('widget loop end success=%s failed=%s seen=%s' % (success, failed, widget_seen))
    grab('s2_widget')
    if failed or not success:
        return False
    # click Create account
    im = grab(); btns = detect_button(im)
    log('buttons', btns)
    if btns:
        hclick(xd, 1015, btns[0][0] + 7)
        log('clicked create at', 1015, btns[0][0] + 7)
    time.sleep(5); grab('s3_after_create')
    time.sleep(5); grab('s4_final')
    time.sleep(6); grab('s5_final2')
    return True

def main():
    xd = XD()
    log('driver start display=%s out=%s' % (DISP, OUT))
    ok = False
    for attempt in (1, 2):
        if attempt == 2:
            log('=== attempt 2: reload ===')
            xd.key('F5'); time.sleep(14)
        try:
            ok = attempt_signup(xd, attempt)
        except Exception as e:
            log('attempt exception', repr(e))
        if ok: break
    log('DONE ok=%s' % ok)

if __name__ == '__main__':
    main()
