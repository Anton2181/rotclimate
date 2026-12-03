const assert = require('node:assert/strict');
const { promises: fs } = require('node:fs');
const { createServer } = require('node:http');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(process.argv[2]);
const mime = {
  '.bin': 'application/octet-stream',
  '.csv': 'text/csv',
  '.html': 'text/html',
  '.js': 'application/javascript',
  '.json': 'application/json',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp',
};
const server = createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const requested = path.resolve(root, '.' + url.pathname + (url.pathname.endsWith('/') ? 'index.html' : ''));
  if (!requested.startsWith(root + path.sep)) {
    res.writeHead(404).end();
    return;
  }
  try {
    const bytes = await fs.readFile(requested);
    res.writeHead(200, { 'Content-Type': mime[path.extname(requested)] ?? 'application/octet-stream' });
    res.end(bytes);
  } catch {
    res.writeHead(404).end();
  }
});

const layers = {
  population_heartland_regions: { evidence: 'partial', legend: /336 held-out 20 km blocks/, rows: 9083 },
  language_regional_richness: { evidence: 'partial', legend: /2,733 Glottolog regions/, rows: 141 },
  forage_density_variability: { evidence: 'diagnostic', legend: /separate convergence criterion/ },
  forage_lifeway: { evidence: 'partial', card: '#forager-lifeway-evidence' },
  pasture_growth_peak: { evidence: 'partial', legend: /425 held-out Earth blocks/ },
};

async function checkLayer(page, receipt, mode, id) {
  const expected = layers[id];
  const active = page.locator('#layer-' + id + '[aria-pressed="true"]');
  await active.waitFor({ state: 'visible' });
  assert.equal(await active.getAttribute('data-evidence'), expected.evidence);
  assert.equal(await page.locator('#climate-mode').inputValue(), mode);
  const files = Object.keys(receipt.models[mode][id]);
  const images = files.filter(file => file.endsWith('.webp'));
  await page.waitForFunction(images => {
    const image = document.querySelector('#base');
    return image.complete && image.naturalWidth === 2000 &&
      images.some(file => new URL(image.src).pathname.endsWith('/data/' + file));
  }, images);
  if (expected.legend) {
    assert.match(await page.locator('#legend').innerText(), expected.legend);
  }
  if (expected.rows) {
    const file = files.find(file => file.endsWith('.csv'));
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
    ]);
    assert.equal(download.suggestedFilename(), path.basename(file));
    const csv = await fs.readFile(await download.path(), 'utf8');
    assert.equal(csv.trimEnd().split('\n').length - 1, expected.rows);
    assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', file), 'utf8'));
  }
  if (expected.card) {
    const card = page.locator(expected.card);
    await card.waitFor({ state: 'visible' });
    await card.locator('summary').click();
    assert.match(await card.innerText(), /183 of 280/);
  }
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

async function checkViewport(browser, base, receipt, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('response', response => {
    const file = new URL(response.url()).pathname;
    const optional = file === '/favicon.ico' || /\/data\/r19_(earthlike|retrograde|rematch)\./.test(file);
    if (response.status() >= 400 && !optional) {
      errors.push(response.status() + ' ' + file);
    }
  });
  await page.goto(base + '/atlases/earth_fit/#layer=forage_density&climate=raw');
  await page.locator('#layer-forage_density[aria-pressed="true"]').waitFor({ state: 'visible' });
  assert(await page.locator('#layer-forage_density_variability').isHidden());
  await page.locator('#experimental').check();
  await page.locator('#layer-forage_density_variability').click();
  await checkLayer(page, receipt, 'raw', 'forage_density_variability');
  for (const [mode, next] of [['raw', 'corrected'], ['corrected', 'raw']]) {
    for (const id of Object.keys(layers)) {
      await page.goto(base + '/atlases/earth_fit/?test=' + mode + '-' + id +
        '#layer=' + id + '&climate=' + mode + '&all=1');
      await checkLayer(page, receipt, mode, id);
    }
    await Promise.all([page.waitForNavigation(), page.locator('#climate-mode').selectOption(next)]);
    await checkLayer(page, receipt, next, 'pasture_growth_peak');
    await page.locator('#rivtoggle').check();
    const overlay = page.locator('#simrivers');
    await overlay.waitFor({ state: 'visible' });
    const segments = await overlay.locator('path[stroke="#0b3a9c"]').evaluateAll(paths =>
      paths.reduce((total, element) => total + (element.getAttribute('d').match(/M/g) ?? []).length, 0));
    assert.equal(segments, 16160);
  }
  const evidenceLink = page.getByRole('link', { name: 'Earth evidence for city footprints' });
  await evidenceLink.click();
  await page.locator('#footprint-evidence').waitFor({ state: 'visible' });
  assert.equal(new URL(page.url()).hash, '#footprint-evidence');
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`${width}px: five layers, both climates, downloads, river overlay, and Earth evidence verified`);
}

(async () => {
  const receipt = JSON.parse(await fs.readFile(path.join(root, 'stage_receipt.json'), 'utf8'));
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || '/usr/bin/chromium' });
  try {
    const base = 'http://127.0.0.1:' + server.address().port;
    for (const width of [390, 1280]) {
      await checkViewport(browser, base, receipt, width);
    }
  } finally {
    await browser.close();
    server.close();
  }
})().catch(error => {
  console.error(error);
  server.close();
  process.exitCode = 1;
});
