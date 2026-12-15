// Real local API; generated synthetic QR images. No decoded destination is visited.
import { chromium } from 'playwright-core';
import { preview } from 'vite';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { sampleButton, sampleRowMatches, sampleLabels } from './sample-chips.mjs';

const fixtures = JSON.parse(execFileSync('../.venv/bin/python', ['-B', '-c', `
import base64, io, json
import numpy as np
import zxingcpp
from PIL import Image
base='upi://pay?pa=sample@ybl&pn=Example%20Store'
def qr(text):
    code=zxingcpp.create_barcode(text,zxingcpp.BarcodeFormat.QRCode)
    return Image.fromarray(np.asarray(zxingcpp.write_barcode_to_image(code,scale=7))).convert('RGB')
def encode(image):
    out=io.BytesIO();image.save(out,format='PNG');return base64.b64encode(out.getvalue()).decode()
items={
 'paid':qr(base+'&am=500&cu=INR'),
 'static':qr(base),
 'website':qr('https://example.invalid/qr-check'),
 'unsupported':qr('WIFI:S:Private;P:synthetic-secret;;'),
 'blank':Image.new('RGB',(200,200),'white')}
a,b=items['paid'],items['static']
combined=Image.new('RGB',(a.width+b.width+40,max(a.height,b.height)+40),'white')
combined.paste(a,(10,10));combined.paste(b,(a.width+30,10));items['multiple']=combined
print(json.dumps({key:encode(value) for key,value in items.items()}))
`], {encoding:'utf8'}));
const server=await preview({preview:{host:'127.0.0.1',port:4187,strictPort:true,proxy:{'/api':'http://127.0.0.1:8000'}}});
const browser=await chromium.launch({channel:'chrome',headless:true});
let checks=0;
try {
  for(const theme of ['light','dark']) for(const width of [390,1440]) {
    const page=await browser.newPage({viewport:{width,height:1000},colorScheme:theme,reducedMotion:'reduce'});
    const requests=[];
    const errors=[];
    page.on('request',r=>requests.push(r.url()));
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto('http://127.0.0.1:4187');
    await page.getByRole('tab',{name:'Payment / UPI'}).click();
    await page.getByRole('button',{name:'QR code',exact:true}).focus();
    await page.keyboard.press('Enter');
    await page.addScriptTag({path:createRequire(import.meta.url).resolve('axe-core/axe.min.js')});
    for(const [kind,base64] of Object.entries(fixtures)) {
      if(kind==='static'||kind==='website') {
        await page.locator('.qr-check').evaluate((el,{base64,kind})=>{
          const file=new File([Uint8Array.from(atob(base64),c=>c.charCodeAt(0))],'synthetic.png',{type:'image/png'});
          const transfer=new DataTransfer();transfer.items.add(file);
          const event=kind==='static'?new ClipboardEvent('paste',{clipboardData:transfer,bubbles:true,cancelable:true}):new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true});
          el.dispatchEvent(event);
        },{base64,kind});
      } else await page.locator('#qr-image').setInputFiles({name:'synthetic.png',mimeType:'image/png',buffer:Buffer.from(base64,'base64')});
      const response=page.waitForResponse(r=>r.url().endsWith('/api/qr'));
      await page.getByRole('button',{name:'Check QR code',exact:true}).click();
      const answer=await response;
      if(answer.status()!==200)throw Error('QR response '+answer.status()+': '+await answer.text());
      await page.getByRole('button',{name:'Check QR code',exact:true}).waitFor({state:'visible'});
      await page.waitForFunction(()=>!document.querySelector('.qr-check .go')?.disabled);
      const text=await page.locator('.qr-check').innerText();
      if(kind==='paid'&&(!text.includes('₹500')||!text.includes('Not verified')))throw Error('Missing payment details');
      if(kind==='static'&&!text.includes('No amount specified'))throw Error('Missing amount-free details');
      if(kind==='website'&&!text.includes('Destination domain:'))throw Error('Missing website details');
      if(kind==='unsupported'&&(!text.includes('not supported')||text.includes('synthetic-secret')))throw Error('Unsupported payload leaked');
      if(kind==='blank'&&!text.includes('No readable QR code'))throw Error('Blank image result missing');
      if(kind==='multiple'&&await page.locator('.qr-result').count()!==2)throw Error('Multiple results missing');
      if(await page.locator('.qr-result a').count())throw Error('Clickable QR content');
      if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Overflow at '+width);
      const audit=await page.evaluate(async()=>await axe.run('.entry',{runOnly:{type:'tag',values:['wcag2a','wcag2aa']}}));
      if(audit.violations.length)throw Error(theme+' '+width+' '+kind+' '+JSON.stringify(audit.violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))}))));
      checks++;
    }
    // D37: the "Online store checkout QR" sample selects the owner's real screenshot (an Amazon Pay merchant QR, Rs 553). Nothing is sent
    // until Check QR code; the real local API then decodes it offline. Locked level: Cannot verify (cant_judge) on both text heads.
    const qrPosts=()=>requests.filter(url=>url.endsWith('/api/qr')).length;
    const beforeSample=qrPosts();
    await sampleButton(page,'payment_qr_merchant').click();
    await page.getByText('Image selected. Ready to check.',{exact:true}).waitFor();
    if(qrPosts()!==beforeSample)throw Error('QR sample was sent before Check QR code');
    const sampled=page.waitForResponse(r=>r.url().endsWith('/api/qr'));
    await page.getByRole('button',{name:'Check QR code',exact:true}).click();
    if((await sampled).status()!==200)throw Error('QR sample response '+(await sampled).status());
    await page.waitForFunction(()=>!document.querySelector('.qr-check .go')?.disabled);
    const sampleText=await page.locator('.qr-check').innerText();
    if(qrPosts()!==beforeSample+1||await page.locator('.qr-result').count()!==1||!sampleText.includes('Cannot verify')||!sampleText.includes('₹553.00'))throw Error('QR sample result missing');
    if(await page.locator('.qr-result a').count())throw Error('Clickable QR content');
    checks++;
    // D37: the "Betting site deposit QR" sample (the owner's screenshot of a deposit QR on an offshore betting site, Rs 500). The same flow:
    // selected, nothing sent until Check QR code. Locked level: Cannot verify, like every UPI QR. The UPI ID is a 10-digit phone-style ID:
    // the page must show it masked (no run of 8 or more digits anywhere in the card).
    const beforeBet=qrPosts();
    await sampleButton(page,'payment_qr_gambling').click();
    await page.getByText('Image selected. Ready to check.',{exact:true}).waitFor();
    if(qrPosts()!==beforeBet||await page.locator('.qr-result').count())throw Error('Betting QR sample was sent before Check QR code');
    const betSampled=page.waitForResponse(r=>r.url().endsWith('/api/qr'));
    await page.getByRole('button',{name:'Check QR code',exact:true}).click();
    if((await betSampled).status()!==200)throw Error('Betting QR sample response '+(await betSampled).status());
    await page.waitForFunction(()=>!document.querySelector('.qr-check .go')?.disabled);
    const betText=await page.locator('.qr-check').innerText();
    if(qrPosts()!==beforeBet+1||await page.locator('.qr-result').count()!==1||!betText.includes('Cannot verify')||!betText.includes('₹499.09'))throw Error('Betting QR sample result missing');
    if(/\d{8,}/.test(betText))throw Error('Betting QR sample shows an unmasked number');
    if(await page.locator('.qr-result a').count())throw Error('Clickable QR content');
    checks++;
    // Per-mode chips: QR mode shows only the 2 QR chips; UPI mode shows no QR chip.
    if(!await sampleRowMatches(page,'payment','sms',{payMode:'qr'})||(await sampleLabels(page)).length!==2)throw Error('QR mode must show exactly the 2 QR chips');
    await page.getByRole('button',{name:'UPI ID or payment request',exact:true}).click();
    const upiLabels=await sampleLabels(page);
    if(!await sampleRowMatches(page,'payment','sms',{payMode:'type'})||upiLabels.length!==4||await sampleButton(page,'payment_qr_merchant').count()||await sampleButton(page,'payment_qr_gambling').count())throw Error('UPI mode must show no QR chip');
    await page.getByRole('button',{name:'QR code',exact:true}).click();
    checks++;
    const network=requests.filter(url=>!url.startsWith('http://127.0.0.1:4187')&&!url.startsWith('data:'));
    const extra=requests.filter(url=>url.includes('/api/')&&!url.endsWith('/api/qr'));
    if(network.length||extra.length||errors.length)throw Error(JSON.stringify({network,extra,errors}));
    await page.screenshot({path:`/private/tmp/qr-${theme}-${width}.png`,fullPage:true});
    console.log('QR upload/paste/drop, six result cases, both QR sample chips, keyboard, offline, layout, axe:',theme,width);
    await page.close();
  }
  console.log(checks+' QR browser scenarios passed');
} finally {await browser.close();await new Promise(resolve=>server.httpServer.close(resolve));}
