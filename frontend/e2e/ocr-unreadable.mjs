// Built UI, mocked OCR; no API server required. node e2e/ocr-unreadable.mjs
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
import { preview } from 'vite';
const message = 'This screenshot could not be read clearly. Paste the message text instead.';
const server = await preview({ preview: { host: '127.0.0.1', port: 4194, strictPort: true } });
const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
  for (const tab of ['message', 'link']) {
    const page = await browser.newPage({ reducedMotion: 'reduce' });
    let checks = 0, reads = 0;
    await page.route('**/api/ocr', r => { reads++; return r.fulfill({ status: 422, json: { detail: message } }); });
    await page.route(/\/api\/(analyse|check)(\?|$)/, r => { checks++; return r.abort(); });
    await page.goto('http://127.0.0.1:4194');
    await page.click(`#tab-${tab}`);
    await page.locator('.segbtn').filter({ hasText: /^Screenshot$/ }).click();
    await page.locator('.box.entry input[type=file]').setInputFiles({ name: 'unreadable.png', mimeType: 'image/png', buffer: Buffer.from([137,80,78,71]) });
    await page.getByText(message, { exact: true }).waitFor();
    assert.equal(reads, 1);
    assert.equal(checks, 0);
    assert.equal(await page.locator('button.go').isDisabled(), true);
    assert.deepEqual(await page.locator('.box.entry textarea').evaluateAll(xs => xs.map(x => x.value).filter(Boolean)), []);
    await page.close();
  }
  console.log('Unreadable Message/Link screenshots: notice, empty input, no analysis request');
} finally {
  await browser.close();
  await new Promise(resolve => server.httpServer.close(resolve));
}
