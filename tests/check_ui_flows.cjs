// Run against an isolated local demo. Playwright is an optional browser-check dependency.
// ECG_TEST_PASSWORD=... node tests/check_ui_flows.cjs
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const base = process.env.ECG_TEST_URL || 'http://127.0.0.1:8099';
assert(['localhost', '127.0.0.1', '[::1]'].includes(new URL(base).hostname), 'Local demo only');
assert(process.env.ECG_TEST_PASSWORD, 'Set ECG_TEST_PASSWORD for demo admin');
const writes = process.env.ECG_TEST_WRITES === '1';

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.ECG_BROWSER ? { executablePath: process.env.ECG_BROWSER } : {}), args: ['--no-sandbox'] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage(), errors = [], checks = [];
  page.on('pageerror', e => errors.push(e.message));
  // Deliver UI events independently; live ingestion is checked separately.
  await page.addInitScript(() => {
    Object.defineProperty(window, 'ECG_WS', { configurable: true, set(ws) {
      delete window.ECG_WS;
      window.ECG_WS = ws;
      window.__uiEvents = {};
      const on = ws.on;
      ws.on = function (name, fn) { (window.__uiEvents[name] ||= []).push(fn); return on(name, fn); };
    } });
  });
  async function login(username, password, path) {
    await page.goto(base + '/login');
    await page.evaluate(async ({ username, password }) => {
      ECG_API.clearAuth();
      const r = await ECG_API.post('/api/v1/auth/login', { username, password });
      ECG_API.setAuth(r.access_token, r.user);
    }, { username, password });
    await page.goto(base + path);
    await page.locator('[data-tab-id]').first().waitFor();
  }
  async function noVisibleErrors() {
    const messages = await page.locator('.form-error:visible, .shell-feedback.visible').allTextContents();
    assert.deepEqual(messages.filter(s => s.trim() && /not defined|Error|lỗi|failed/i.test(s)), []);
  }
  async function event(name, data) { await page.evaluate(({ name, data }) => (window.__uiEvents[name] || []).forEach(fn => fn(data)), { name, data }); }
  async function tab(id) { await page.locator('[data-tab-id="' + id + '"]').click(); await page.waitForTimeout(400); }
  try {
    await login('admin', process.env.ECG_TEST_PASSWORD, '/dashboard?tab=alerts');
    await page.getByLabel('Loại cảnh báo', { exact: true }).waitFor();
    // A slow real response from the previous tab must never replace the active tab.
    const slow = async route => { await new Promise(r => setTimeout(r, 800)); await route.continue(); };
    await page.route('**/api/v1/triage', slow);
    await page.locator('[data-tab-id=triage]').click();
    await page.locator('[data-tab-id=alerts]').click();
    await page.waitForTimeout(1200);
    assert.equal(await page.getByLabel('Loại cảnh báo', { exact: true }).count(), 1);
    await page.unroute('**/api/v1/triage', slow);
    checks.push('late tab response');
    await tab('triage');
    await page.locator('.waveform-inspector canvas').first().waitFor();
    const wearerSelect = page.getByLabel('Chọn người đeo', { exact: true });
    assert(await wearerSelect.inputValue(), 'first scoped wearer opens automatically');
    const wearerOptions = await wearerSelect.locator('option').evaluateAll(options => options.map(o => o.value));
    if (wearerOptions.length > 1) {
      await wearerSelect.selectOption(wearerOptions[1]);
      await page.waitForFunction(() => {
        const select = document.querySelector('.wearer-select');
        return select && document.querySelector('.waveform-inspector .card-header p').textContent === select.selectedOptions[0].textContent;
      });
    }
    assert(await page.locator('.waveform-inspector canvas').first().evaluate(e => e.width >= 1000));
    checks.push('automatic scoped waveform and wearer selector');
    await page.locator('#shell-tab-content table tbody tr').first().click();
    await page.waitForFunction(() => document.querySelector('.triage-table tbody tr')?.classList.contains('row-selected'));
    await page.locator('.inspector-panel canvas').first().waitFor();
    const liveCanvas = await page.locator('.inspector-panel canvas').first().elementHandle();
    await event('alert', {});
    await page.waitForTimeout(400);
    assert(await liveCanvas.evaluate(e => e.isConnected), 'live canvas must survive alert updates');
    checks.push('live waveform survives alert refresh');
    await tab('alerts');

    await page.getByLabel('Trạng thái', { exact: true }).selectOption('new');
    await page.waitForTimeout(300);
    const detailResponse = page.waitForResponse(r => /\/api\/v1\/alerts\/[^/]+$/.test(new URL(r.url()).pathname) && !r.url().endsWith('/count'));
    await page.locator('table button').first().click();
    const alertId = (await (await detailResponse).json()).id;
    const form = page.locator('.inspector-panel form');
    await form.locator('textarea').fill('UI regression draft');
    await form.locator('input[type=text]').fill('UI regression reason');
    await form.locator('select').first().selectOption('resolved');
    await page.locator('.inspector-panel h3').click();
    await event('alert', {});
    await page.waitForTimeout(400);
    assert.equal(await form.locator('textarea').inputValue(), 'UI regression draft');
    assert.equal(await form.locator('input[type=text]').inputValue(), 'UI regression reason');
    assert.equal(await form.locator('select').first().inputValue(), 'resolved');
    await tab('schedule'); await tab('alerts');
    assert.equal(await form.locator('textarea').inputValue(), 'UI regression draft');
    checks.push('draft after blur, alert and navigation');

    if (writes) {
      await page.getByLabel('Trạng thái', { exact: true }).selectOption('');
      await page.waitForTimeout(300);
      await form.locator('select').first().selectOption('acknowledged');
      await form.locator('input[type=text]').fill('');
      const ack = page.waitForResponse(r => r.url().endsWith('/' + alertId + '/ack') && r.request().method() === 'PATCH');
      await form.locator('button[type=submit]').click(); assert.equal((await ack).status(), 200);
      await page.waitForTimeout(300);
      await form.locator('textarea').fill('');
      const clear = page.waitForResponse(r => r.url().endsWith('/' + alertId + '/ack') && r.request().method() === 'PATCH');
      await form.locator('button[type=submit]').click();
      assert.equal((await (await clear).json()).note, '');
      checks.push('save and clear note through API');
    }
    const abortDownload = route => route.abort('failed');
    await page.route('**/api/v1/alerts/export/csv?*', abortDownload);
    await page.getByRole('button', { name: /CSV/ }).click();
    await page.locator('.toast-error').last().waitFor();
    await page.unroute('**/api/v1/alerts/export/csv?*', abortDownload);
    checks.push('download failure feedback');
    const slowFilter = async route => {
      if (new URL(route.request().url()).searchParams.get('beat_class') === 'TACHY') await new Promise(r => setTimeout(r, 800));
      await route.continue();
    };
    await page.route('**/api/v1/alerts?*', slowFilter);
    await page.getByLabel('Loại cảnh báo', { exact: true }).selectOption('TACHY');
    await page.getByLabel('Loại cảnh báo', { exact: true }).selectOption('BRADY');
    await page.waitForTimeout(1200);
    assert.equal(await page.getByLabel('Loại cảnh báo', { exact: true }).inputValue(), 'BRADY');
    const classes = await page.locator('.split-workspace > .card table button').allTextContents();
    const expectedClasses = await page.evaluate(() => ECG_API.get('/api/v1/alerts?beat_class=BRADY&limit=50').then(r => r.objects.map(a => a.beat_class)));
    assert.deepEqual(classes, expectedClasses);
    await page.unroute('**/api/v1/alerts?*', slowFilter);
    checks.push('late filter response');

    await tab('ailab');
    const samples = '[' + Array(360).fill('0.01').join(',') + ']';
    await page.locator('textarea').first().fill(samples);
    await page.locator('input[type=file]').setInputFiles({ name: 'first.csv', mimeType: 'text/csv', buffer: Buffer.from('mV\n' + Array(360).fill('0.02').join('\n')) });
    await page.locator('input[type=file]').setInputFiles([]);
    if (writes) {
      let body;
      const posted = page.waitForResponse(r => { if (new URL(r.url()).pathname === '/api/v1/ai/jobs' && r.request().method() === 'POST') { body = r.request().postDataJSON(); return true; } return false; });
      await page.getByRole('button', { name: 'Gửi tác vụ phân tích', exact: true }).click();
      const postedResponse = await posted; assert.equal(postedResponse.status(), 202); const jobId = (await postedResponse.json()).id;
      assert.deepEqual(body.samples, Array(360).fill(.01));
      // Start the next input while the prior task updates, without submitting it.
      await page.locator('input[type=file]').setInputFiles({ name: 'next.csv', mimeType: 'text/csv', buffer: Buffer.from('mV\n' + Array(360).fill('0.03').join('\n')) });
      const fileInput = await page.locator('input[type=file]').elementHandle();
      await page.waitForTimeout(3200);
      assert(await fileInput.evaluate(e => e.isConnected));
      assert.equal(await page.locator('input[type=file]').evaluate(e => e.files[0].name), 'next.csv');
      assert.equal(await page.locator('textarea').first().inputValue(), samples);
      const jobState = await page.evaluate(id => ECG_API.get('/api/v1/ai/jobs/' + id).then(r => r.state), jobId);
      assert.equal(jobState, 'completed');
      checks.push('completed upload; cleared file uses custom samples; polling preserves next file and text');
    }
    await noVisibleErrors();
    assert.equal(await page.locator('[data-tab-id]').count(), 5);
    await tab('schedule');
    await page.getByRole('heading', { name: 'Danh sách người đeo', exact: true }).count();
    for (const details of await page.locator('details').all()) {
      await details.locator('summary').click(); await page.waitForTimeout(500);
    }
    await noVisibleErrors();
    await tab('research');
    for (const details of await page.locator('details').all()) {
      await details.locator('summary').click(); await page.waitForTimeout(500);
    }
    await noVisibleErrors();
    checks.push('five scope tabs and technical sections');
    await tab('triage');
    await page.locator('.waveform-inspector canvas').first().waitFor();
    for (const width of [1440, 1024, 768, 375]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.waitForFunction(() => {
        const canvas = document.querySelector('.live-waveform canvas');
        return canvas && Math.abs(canvas.width - canvas.clientWidth) <= 1;
      });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'page overflow at ' + width);
    }
    await page.locator('.topbar-menu-btn').click();
    await page.locator('[data-tab-id=alerts]').click();
    await page.getByLabel('Loại cảnh báo', { exact: true }).waitFor();
    assert.equal(await page.locator('.app-sidebar.open').count(), 0, 'mobile navigation closes after selecting tab');
    checks.push('responsive workspace and mobile navigation');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ pass: true, writes, checks, errors }, null, 2));
  } finally { await browser.close(); }
})().catch(e => { console.error(e.message); process.exitCode = 1; });
