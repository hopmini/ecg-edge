// Local demo only. Creates one synthetic upload; no Groq/provider calls.
// ECG_TEST_URL=http://127.0.0.1:48107 ECG_TEST_PASSWORD=... node tests/check_ecg_playback.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const base = process.env.ECG_TEST_URL || 'http://127.0.0.1:48107';
assert(['localhost', '127.0.0.1', '[::1]'].includes(new URL(base).hostname));
assert(process.env.ECG_TEST_PASSWORD, 'Set ECG_TEST_PASSWORD for local demo');

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'],
    ...(process.env.ECG_BROWSER ? { executablePath: process.env.ECG_BROWSER } : {}) });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(base + '/login');
    await page.locator('#login-username').fill('admin');
    await page.locator('#login-password').fill(process.env.ECG_TEST_PASSWORD);
    await page.locator('#auth-login-submit').click();
    await page.waitForURL('**/dashboard');
    await page.locator('[data-edge-model]').waitFor();
    await page.locator('[data-tab-id=schedule]').click();
    await page.getByRole('button', { name: 'Cập nhật mật khẩu', exact: true }).waitFor();
    for (const width of [1920, 1440, 1024]) {
      await page.setViewportSize({ width, height: 900 });
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      const rect = await page.locator('.app-sidebar').evaluate(node => {
        const r = node.getBoundingClientRect();
        return { top: r.top, bottom: r.bottom, viewport: innerHeight };
      });
      assert.equal(rect.top, 0, 'sidebar stays anchored while scrolling');
      assert.equal(rect.bottom, rect.viewport, 'sidebar fills viewport');
      assert.equal(await page.locator('.app-topbar').evaluate(node => node.getBoundingClientRect().top), 0, 'topbar stays visible while scrolling');
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await page.screenshot({ path: '/tmp/ecg-sidebar-fixed.png', fullPage: false });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.locator('[data-tab-id=ailab]').click();
    await page.locator('input[type=file]').waitFor();
    // Observe actual renderer inputs and disposal, without replacing renderer or API.
    await page.evaluate(() => {
      window.__playbackInputs = [];
      window.__playbackDestroyed = 0;
      const original = ECG_CANVAS.createPlaybackRenderer;
      ECG_CANVAS.createPlaybackRenderer = function (canvas, options) {
        window.__playbackInputs.push(options.samples.slice());
        const player = original(canvas, options), destroy = player.destroy;
        player.destroy = function () { window.__playbackDestroyed++; destroy(); };
        return player;
      };
    });
    const raw = fs.readFileSync(path.join(__dirname, '../static/samples/normal.csv'), 'utf8');
    const values = raw.trim().split(/\r?\n/).slice(1).map(Number);
    const samples = values.concat(values, values);
    samples[samples.length - 1] = 1.875;
    const csv = 'mV\n' + samples.join('\n');
    await page.locator('input[type=file]').setInputFiles({ name: 'playback_check.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
    await page.waitForTimeout(150);
    const accepted = page.waitForResponse(r => r.url().endsWith('/api/v1/ai/jobs') && r.request().method() === 'POST');
    await page.locator('.btn-accent').click();
    const response = await accepted;
    assert.equal(response.status(), 202);
    const job = await response.json();
    const replay = page.locator('[data-upload-replay] [data-ecg-playback]');
    await replay.waitFor();
    assert.deepEqual(await page.evaluate(() => window.__playbackInputs.at(-1)), samples);
    const seek = replay.getByRole('slider');
    await page.waitForFunction(() => Number(document.querySelector('[data-upload-replay] input[type=range]').value) > 100);
    await replay.getByRole('button', { name: 'Tạm dừng', exact: true }).click();
    const paused = await seek.inputValue();
    await page.waitForTimeout(250);
    assert.equal(await seek.inputValue(), paused);
    await seek.fill(String(samples.length));
    assert((await replay.locator('output').textContent()).includes((samples.length / 360).toFixed(1)));
    await seek.fill(String(samples.length - 36));
    await replay.getByRole('button', { name: 'Phát sóng', exact: true }).click();
    await page.waitForFunction(() => {
      const replay = document.querySelector('[data-upload-replay] [data-ecg-playback]');
      const seek = replay.querySelector('input');
      return replay.dataset.playing === 'false' && seek.value === seek.max;
    });
    await replay.getByRole('button', { name: 'Phát lại từ đầu', exact: true }).click();
    assert(Number(await seek.inputValue()) < 720);
    await page.waitForTimeout(1800);
    await replay.getByRole('button', { name: 'Tạm dừng', exact: true }).click();
    const row = page.locator('#monitor-ai-jobs-table tbody tr').filter({ hasText: job.id.slice(0, 8) });
    await row.getByRole('button', { name: 'Xem sóng', exact: true }).click();
    const modal = page.getByRole('dialog');
    await modal.locator('[data-ecg-playback]').waitFor();
    const stored = await page.evaluate(() => window.__playbackInputs.at(-1));
    assert.equal(stored.length, samples.length, 'stored playback loads beyond first 10800-sample page');
    assert(stored.every((value, index) => Math.abs(value - samples[index]) < 1e-6));
    await modal.locator('.modal-close').click();
    assert(await page.evaluate(() => window.__playbackDestroyed > 0));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(350);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await replay.scrollIntoViewIfNeeded();
    await page.screenshot({ path: '/tmp/ecg-upload-playback-mobile.png', fullPage: false });
    await page.setViewportSize({ width: 1440, height: 900 });
    const destroyed = await page.evaluate(() => window.__playbackDestroyed);
    await page.locator('[data-tab-id=schedule]').click();
    assert(await page.evaluate(n => window.__playbackDestroyed > n, destroyed));
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.locator('[data-tab-id=ailab]').click();
    await page.getByRole('button', { name: 'Mẫu PVC', exact: true }).click();
    const sandbox = page.locator('[data-ecg-playback]').first();
    assert.equal(await sandbox.getAttribute('data-playing'), 'false', 'reduced motion disables autoplay');
    await page.waitForTimeout(200);
    assert.equal(await sandbox.getByRole('slider').inputValue(), '0');
    assert.deepEqual(errors, []);
    console.log('Sidebar scroll/widths, actual CSV samples, playback pause/seek/restart, full stored file, cleanup and reduced motion passed');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
