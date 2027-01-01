const { chromium } = require('playwright-core');
const fs = require('fs');
(async () => {
  const OUT = '/tmp/fpout'; try { fs.mkdirSync(OUT, {recursive:true}); } catch(e){}
  const email = process.env.FP_EMAIL || 'r113lot01@maildrop.cc';
  const username = process.env.FP_USER || 'lotviewer23';
  const password = process.env.FP_PASS || 'Qwerty#2027LoT';
  const exe = process.env.FP_CHROME || '/usr/bin/google-chrome';
  const browser = await chromium.launch({ executablePath: exe, headless: false, args: ['--no-sandbox','--disable-blink-features=AutomationControlled','--window-size=1366,900','--lang=en-US'] });
  const ctx = await browser.newContext({ locale: 'en-US', viewport: {width:1366,height:900}, timezoneId: 'America/New_York' });
  await ctx.addInitScript(() => { Object.defineProperty(navigator, 'webdriver', {get: () => undefined}); });
  const page = await ctx.newPage();
  page.on('response', async r => { if (r.url().includes('challenges.cloudflare.com') && /\/fo\/|\/pat\//.test(r.url())) console.log('CF', r.status(), r.url().slice(0,110)); if (r.request().method()==='POST' && r.url().includes('faucetpay')) { let t=''; try{ t=(await r.text()).slice(0,200);}catch(e){} console.log('POST_RES', r.status(), r.url().slice(0,80), t.replace(/\s+/g,' ')); } });
  page.on('console', m => { const t=m.text(); if (!/^%c/.test(t) && t.length<300) console.log('CONSOLE', t); });
  console.log('EGRESS', (await (await ctx.request.get('https://api.ipify.org')).text().catch(()=>'?')));
  for (let k=0;k<3;k++){ try { await page.goto('https://faucetpay.io/signup', { waitUntil: 'domcontentloaded', timeout: 60000 }); break; } catch(e){ console.log('goto retry', k, e.message.slice(0,80)); await page.waitForTimeout(2000);} }
  await page.waitForTimeout(3000);
  await page.fill('#email', email); await page.fill('#username', username); await page.fill('#password', password);
  await page.waitForTimeout(500);
  await page.locator('button:has-text("Create account")').first().click({ timeout: 10000 });
  let token = '';
  for (let i=0;i<30;i++) {
    await page.waitForTimeout(2500);
    let info = {};
    try { info = await page.evaluate(() => { const inp=document.querySelector('input[name=cf-turnstile-response]'); return { val: inp ? inp.value.slice(0,60) : null, vlen: inp ? inp.value.length : -1 }; }); } catch(e) { info = {err: e.message.slice(0,80)}; }
    const pfr = page.frames().filter(f=>f.url().includes('cloudflare')).map(f=>f.url().slice(0,70));
    let ftext = '';
    for (const fr of page.frames()) {
      if (fr.url().includes('challenges.cloudflare.com')) {
        try { ftext += (await fr.locator('body').innerText({timeout:800}).catch(()=>'')) || ''; } catch(e){}
      }
    }
    let getresp = '';
    try { getresp = await page.evaluate(() => (window.turnstile && window.turnstile.getResponse) ? (window.turnstile.getResponse()||'') : 'no-ts'); } catch(e){ getresp = 'err'; }
    let tsExec = '';
    try { tsExec = await page.evaluate(() => { try { if (window.turnstile && window.turnstile.execute) { window.turnstile.execute(); return 'exec-called'; } } catch(e) { return 'exec-err:'+e.message; } return 'no-exec'; }); } catch(e){ tsExec='evalerr'; }
    let frameHtmlLen = 0;
    for (const fr of page.frames()) { if (fr.url().includes('challenges.cloudflare.com')) { try { frameHtmlLen = (await fr.content()).length; } catch(e){} } }
    // human-ish mouse movement over the widget area
    try { for (let k=0;k<4;k++){ await page.mouse.move(500+Math.floor(Math.random()*300), 400+Math.floor(Math.random()*200), {steps: 8}); await page.mouse.move(600+Math.floor(Math.random()*200), 500+Math.floor(Math.random()*150), {steps: 6}); } } catch(e){}
    console.log('T'+i, JSON.stringify(info), 'PFR', JSON.stringify(pfr), 'FTEXT', JSON.stringify(ftext.slice(0,120)), 'GETRESP', getresp.slice(0,40), 'EXEC', tsExec, 'FHL', frameHtmlLen);
    if (info.val && info.val.length > 40) { token = info.val; break; }
    if (getresp && getresp.length > 40) { token = getresp; break; }
    let clicked = false;
    for (const fr of page.frames()) {
      if (fr.url().includes('challenges.cloudflare.com')) {
        try {
          const el = await fr.frameElement();
          const box = await el.boundingBox();
          if (box && i >= 1 && !clicked) {
            const cx = box.x + Math.min(24, box.width/2), cy = box.y + box.height/2;
            await page.mouse.move(cx-40, cy-10, {steps:6}); await page.mouse.move(cx, cy, {steps:6}); await page.mouse.click(cx, cy);
            console.log('  mouse-clicked checkbox at', Math.round(cx), Math.round(cy), 'box', JSON.stringify(box)); clicked = true;
          } else {
            const cb = fr.locator('input[type=checkbox]'); if (await cb.count()) { await cb.first().click({timeout:1200}).catch(()=>{}); console.log('  clicked input checkbox'); }
          }
        } catch(e){ console.log('  click err', e.message.slice(0,60)); }
      }
    }
  }
  console.log('TOKEN_LEN', token.length, token.slice(0,50));
  if (!token) {
    try { const buf = await page.screenshot({ type: 'jpeg', quality: 55, fullPage: false }); fs.writeFileSync(OUT + '/shot.jpg', buf); console.log('SHOT_B64', Buffer.from(buf).toString('base64')); } catch(e) { console.log('SHOT_ERR', e.message); }
  }
  if (token) {
    try { await page.locator('button:has-text("Create account")').first().click({ timeout: 8000 }); console.log('clicked submit-2'); } catch(e) { console.log('reclick err', e.message.slice(0,120)); }
    await page.waitForTimeout(10000);
  }
  console.log('URL', page.url());
  try { console.log('BODY', (await page.evaluate(() => document.body.innerText.slice(0,500))).replace(/\n+/g,' | ')); } catch(e) {}
  try { fs.writeFileSync(OUT + '/dom.html', await page.content()); } catch(e) {}
  console.log('COOKIES', JSON.stringify((await ctx.cookies()).map(c=>[c.name,c.domain,c.value.slice(0,16)])));
  await browser.close(); process.exit(0);
})().catch(e => { console.log('FATAL', e && e.stack || e); process.exit(1); });
