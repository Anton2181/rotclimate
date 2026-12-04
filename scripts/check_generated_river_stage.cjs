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

async function checkPolitical(page, base, mode, packet) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  const url = id => base + '/atlases/earth_fit/?test=political-' + mode + '-' + id +
    '#layer=' + id + '&climate=' + mode + '&all=1';
  const image = async file => page.waitForFunction(path => {
    const node = document.querySelector('#base');
    return node.complete && node.naturalWidth === 2000 &&
      new URL(node.src).pathname.endsWith('/data/' + path);
  }, prefix + file);
  await page.goto(url('reach_control'));
  await page.locator('#layer-reach_control[aria-pressed="true"]').waitFor({ state: 'visible' });
  assert.equal(await page.locator('#climate-mode').inputValue(), mode);
  await image('reach_control.webp');
  await page.goto(url('reach_defacto'));
  await page.locator('#layer-reach_defacto[aria-pressed="true"]').waitFor({ state: 'visible' });
  await image('reach_defacto_fill00.webp');
  const polities = page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' });
  assert((await polities.getAttribute('href')).includes('data/' + prefix + 'polities.csv'));

  await page.goto(url('reach_trade'));
  await page.locator('#layer-reach_trade[aria-pressed="true"]').waitFor({ state: 'visible' });
  await image('reach_trade.webp');
  const views = [['markets', 'reach_market_hinterlands.webp'], ['market_people', 'reach_market_people.webp']];
  if (packet.reach.trade.population_scope === 'all_land') {
    views.push(['market_claims', 'reach_market_claims.webp']);
  }
  for (const [view, file] of views) {
    await page.locator('#variant').selectOption(view);
    await image(file);
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'market_hinterlands.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  assert.equal(csv.trimEnd().split('\n').length - 1, packet.summary.town_nodes);
  if (packet.reach.trade.population_scope === 'all_land') {
    assert.match(csv.split('\n')[0], /marked,named_claim,people_from_outside_named_claims/);
    assert.match(await page.locator('#legend').innerText(), /Outside named claims at both ends/);
  }
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'market_hinterlands.csv'), 'utf8'));
}

async function checkCerealWork(page, base, mode) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=cereal-' + mode + '#layer=farm_cereal_work&climate=' + mode);
  await page.locator('#layer-farm_cereal_work[aria-pressed="true"]').waitFor({ state: 'visible' });
  const image = async file => page.waitForFunction(path => {
    const node = document.querySelector('#base');
    return node.complete && node.naturalWidth === 2000 &&
      new URL(node.src).pathname.endsWith('/data/' + path);
  }, prefix + file);
  await image('farm_work_hours.webp');
  await page.locator('#farm-work-section').waitFor({ state: 'visible' });
  await page.locator('#variant').selectOption('staff_30');
  await image('farm_work_staff_30.webp');
  await page.locator('#layer-farm_cereal_calendars').click();
  await image('farm_work_calendar.webp');
  assert((await page.locator('#farm-work-grid').getAttribute('href')).endsWith(prefix + 'farm_work_grid.npz'));
}

async function checkSettlementInventory(page, base, mode, packet) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=settlement-' + mode +
    '#layer=settlement_release3_inventory&climate=' + mode);
  const button = page.locator('#layer-settlement_release3_inventory[aria-pressed="true"]');
  await button.waitFor({ state: 'visible' });
  assert.equal(await button.getAttribute('data-evidence'), 'partial');
  for (const scenario of ['central', 'low']) {
    await page.locator('#variant').selectOption(scenario);
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + 'settlement_inventory/towns_' + scenario + '.webp');
    assert.match(await page.locator('#legend').innerText(), /800 km heartland prior/);
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'towns.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  assert.equal(csv.trimEnd().split('\n').length - 1, packet.sites);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'settlement_inventory/towns.csv'), 'utf8'));
}

async function checkGrainSupply(page, base, mode, packet) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=grain-' + mode + '#layer=settlement_grain_supply&climate=' + mode);
  const button = page.locator('#layer-settlement_grain_supply[aria-pressed="true"]');
  await button.waitFor({ state: 'visible' });
  assert.equal(await button.getAttribute('data-evidence'), 'partial');
  for (const scenario of Object.keys(packet.scenarios)) {
    await page.locator('#variant').selectOption(scenario);
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + 'grain_supply/' + scenario + '.webp');
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'grain_towns.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  const count = Object.values(packet.scenarios).reduce((sum, scenario) =>
    sum + Object.values(scenario.world.towns).reduce((a, b) => a + b, 0), 0);
  assert.equal(csv.trimEnd().split('\n').length - 1, count);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'grain_supply/grain_towns.csv'), 'utf8'));
}

async function checkGovernance(page, base, mode, packet) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  for (const [layer, file, evidence] of [['reach_supply_governance', 'reach', 'partial'],
                                         ['reach_supply_staffing', 'staffing', 'scenario']]) {
    await page.goto(base + '/atlases/earth_fit/?test=staffed-' + mode + '-' + layer +
      '#layer=' + layer + '&climate=' + mode + '&all=1');
    const button = page.locator('#layer-' + layer + '[aria-pressed="true"]');
    await button.waitFor({ state: 'visible' });
    assert.equal(await button.getAttribute('data-evidence'), evidence);
    for (const scenario of ['central_roman', 'central_low_market']) {
      await page.locator('#variant').selectOption(scenario);
      await page.waitForFunction(path => {
        const image = document.querySelector('#base');
        return image.complete && image.naturalWidth === 2000 &&
          new URL(image.src).pathname.endsWith('/data/' + path);
      }, prefix + 'supply_governance/' + file + '_' + scenario + '.webp');
    }
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'staffed_towns.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'supply_governance/staffed_towns.csv'), 'utf8'));
  const lines = csv.trimEnd().split(/\r?\n/);
  for (const [name, result] of Object.entries(packet.scenarios)) {
    assert.equal(lines.slice(1).filter(row => row.startsWith(name + ',') && row.endsWith(',100')).length, result.staffed_sites);
  }
}

async function checkServiceAccess(page, base, mode, packet) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  const modes = [
    ['administration_local_access', 'local_access.csv', [['1', 'access_1'], ['2', 'access_2'], ['4', 'access_4']], 9],
    ['administration_recorded_replies', 'recorded_replies.csv', [['local', 'local_replies'], ['imperial', 'imperial_replies']],
      packet.replies.recorded_seats * 12],
  ];
  for (const [layer, file, views, count] of modes) {
    await page.goto(base + '/atlases/earth_fit/?test=service-' + mode + '-' + layer +
      '#layer=' + layer + '&climate=' + mode);
    const button = page.locator('#layer-' + layer + '[aria-pressed="true"]');
    await button.waitFor({ state: 'visible' });
    assert.equal(await button.getAttribute('data-evidence'), 'scenario');
    for (const [key, name] of views) {
      await page.locator('#variant').selectOption(key);
      await page.waitForFunction(path => {
        const image = document.querySelector('#base');
        return image.complete && image.naturalWidth === 2000 &&
          new URL(image.src).pathname.endsWith('/data/' + path);
      }, prefix + 'service_access/' + name + '.webp');
    }
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
    ]);
    assert.equal(download.suggestedFilename(), file);
    const csv = await fs.readFile(await download.path(), 'utf8');
    assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, count);
    assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'service_access', file), 'utf8'));
  }
}

async function checkTownCatchments(page, base, mode, count) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=catchments-' + mode +
    '#layer=town_year_round_catchments&climate=' + mode + '&all=1');
  const button = page.locator('#layer-town_year_round_catchments[aria-pressed="true"]');
  await button.waitFor({ state: 'visible' });
  assert.equal(await button.getAttribute('data-evidence'), 'diagnostic');
  for (const key of ['terrain_2', 'terrain_4', 'roads_2', 'roads_4']) {
    await page.locator('#variant').selectOption(key);
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + 'town_catchments/' + key + '.webp');
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'town_catchments.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, count * 4);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'town_catchments/town_catchments.csv'), 'utf8'));
}

async function checkSeasonalCereal(page, base, mode, record) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=seasonal-cereal-' + mode +
    '#layer=town_seasonal_cereal&climate=' + mode + '&all=1');
  const active = page.locator('#layer-town_seasonal_cereal[aria-pressed="true"]');
  await active.waitFor({ state: 'visible' });
  assert.equal(await active.getAttribute('data-evidence'), 'diagnostic');
  const files = Object.keys(record.atlas_artifacts).filter(name => name.endsWith('.webp'));
  assert.equal(files.length, 4);
  for (const file of files) {
    await page.locator('#variant').selectOption(path.basename(file, '.webp'));
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + 'seasonal_cereal/' + file);
    assert.match(await page.locator('#legend').innerText(), /former steppe target/);
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'towns.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  const count = Object.values(record.summary).reduce((sum, region) => sum + region.towns, 0);
  assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, count * files.length);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'seasonal_cereal/towns.csv'), 'utf8'));
}

async function checkMatchedCatchments(page, base, mode, record) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=matched-catchments-' + mode +
    '#layer=town_matched_catchments&climate=' + mode + '&all=1');
  const active = page.locator('#layer-town_matched_catchments[aria-pressed="true"]');
  await active.waitFor({ state: 'visible' });
  assert.equal(await active.getAttribute('data-evidence'), 'diagnostic');
  const files = Object.keys(record.atlas_artifacts).filter(name => name.endsWith('.webp'));
  assert.equal(files.length, 2);
  for (const file of files) {
    await page.locator('#variant').selectOption(path.basename(file, '.webp'));
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + 'matched_catchments/' + file);
    assert.match(await page.locator('#legend').innerText(), /comparison towns/);
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'pairs.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  const count = Object.values(record.designs).reduce((sum, design) => sum + design.paired, 0);
  assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, count * 2 * files.length);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, 'matched_catchments/pairs.csv'), 'utf8'));
}

async function checkCatchmentScenarios(page, base, mode, record, {
  id, directory, initial, legend, mapCount = 4, csvName = 'towns.csv', expectedRows,
}) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=' + id + '-' + mode +
    '#layer=' + id + '&climate=' + mode + '&all=1');
  const active = page.locator('#layer-' + id + '[aria-pressed="true"]');
  await active.waitFor({ state: 'visible' });
  assert.equal(await active.getAttribute('data-evidence'), 'diagnostic');
  const dropdown = page.locator('#variant');
  assert.equal(await dropdown.inputValue(), initial);
  const files = Object.keys(record.atlas_artifacts).filter(name => name.endsWith('.webp'));
  assert.equal(files.length, mapCount);
  for (const file of files) {
    const key = path.basename(file, '.webp');
    await page.locator('#variant').selectOption(key);
    await page.waitForFunction(path => {
      const image = document.querySelector('#base');
      return image.complete && image.naturalWidth === 2000 &&
        new URL(image.src).pathname.endsWith('/data/' + path);
    }, prefix + directory + '/' + file);
    if (key === initial) assert.match(await page.locator('#legend').innerText(), legend);
  }
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), csvName);
  const csv = await fs.readFile(await download.path(), 'utf8');
  const rows = expectedRows ?? (record.summary.terrain_4['Former steppe target'].towns + record.summary.terrain_4['Other land'].towns) * 8;
  assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, rows);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, directory, csvName), 'utf8'));
}

async function checkCoverageMap(page, base, mode, { id, directory, legend, expectedRows }) {
  const prefix = mode === 'raw' ? '' : 'corrected/';
  await page.goto(base + '/atlases/earth_fit/?test=' + id + '-' + mode +
    '#layer=' + id + '&climate=' + mode + '&all=1');
  const active = page.locator('#layer-' + id + '[aria-pressed="true"]');
  await active.waitFor({ state: 'visible' });
  assert.equal(await active.getAttribute('data-evidence'), 'diagnostic');
  await page.waitForFunction(path => {
    const image = document.querySelector('#base');
    return image.complete && image.naturalWidth === 2000 &&
      new URL(image.src).pathname.endsWith('/data/' + path);
  }, prefix + directory + '/coverage.webp');
  assert.match(await page.locator('#legend').innerText(), legend);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#legend').getByRole('link', { name: 'Download grid values (CSV)' }).click(),
  ]);
  assert.equal(download.suggestedFilename(), 'coverage.csv');
  const csv = await fs.readFile(await download.path(), 'utf8');
  assert.equal(csv.trimEnd().split(/\r?\n/).length - 1, expectedRows);
  assert.equal(csv, await fs.readFile(path.join(root, 'atlases/earth_fit/data', prefix, directory, 'coverage.csv'), 'utf8'));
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
    if (receipt.political_reach) {
      await checkPolitical(page, base, mode, receipt.political_reach[mode]);
    }
    if (receipt.cereal_work) {
      await checkCerealWork(page, base, mode);
    }
    if (receipt.settlement_inventory) {
      const inventory = JSON.parse(await fs.readFile(path.join(root, 'settlement_inventory_receipt.json'), 'utf8'));
      await checkSettlementInventory(page, base, mode, inventory.climates[mode]);
    }
    if (receipt.grain_supply) {
      const grain = JSON.parse(await fs.readFile(path.join(root, 'grain_supply_receipt.json'), 'utf8'));
      await checkGrainSupply(page, base, mode, grain.climates[mode]);
    }
    if (receipt.government_supply) {
      const governance = JSON.parse(await fs.readFile(path.join(root, 'governance_receipt.json'), 'utf8'));
      await checkGovernance(page, base, mode, governance.climates[mode]);
    }
    if (receipt.local_service_access) {
      const access = JSON.parse(await fs.readFile(path.join(root, 'service_access_receipt.json'), 'utf8'));
      await checkServiceAccess(page, base, mode, access.climates[mode]);
    }
    if (receipt.town_catchments) {
      const catchments = JSON.parse(await fs.readFile(path.join(root, 'town_catchments_receipt.json'), 'utf8'));
      const regions = Object.values(catchments.climates[mode].summary.terrain_2);
      await checkTownCatchments(page, base, mode, regions.reduce((a, r) => a + r.towns, 0));
    }
    if (receipt.seasonal_town_cereal) {
      const cereal = JSON.parse(await fs.readFile(path.join(root, 'seasonal_town_cereal_receipt.json'), 'utf8'));
      await checkSeasonalCereal(page, base, mode, cereal.climates[mode]);
    }
    if (receipt.matched_town_catchments) {
      const matches = JSON.parse(await fs.readFile(path.join(root, 'matched_town_catchments.json'), 'utf8'));
      await checkMatchedCatchments(page, base, mode, matches.climates[mode]);
    }
    if (receipt.settlement_derived_connectivity) {
      const networks = JSON.parse(await fs.readFile(path.join(root, 'settlement_derived_connectivity_receipt.json'), 'utf8'));
      await checkCatchmentScenarios(page, base, mode, networks.climates[mode], {
        id: 'town_settlement_derived_connectivity', directory: 'settlement_connectivity', initial: 'tracks',
        legend: /Town-to-town tracks/,
      });
    }
    if (receipt.footpath_pace_sensitivity) {
      const paces = JSON.parse(await fs.readFile(path.join(root, 'footpath_pace_sensitivity_receipt.json'), 'utf8'));
      await checkCatchmentScenarios(page, base, mode, paces.climates[mode], {
        id: 'town_footpath_pace_sensitivity', directory: 'footpath_pace', initial: 'uniform',
        legend: /same atlas-wide mean reference walking cost/,
      });
    }
    if (receipt.year_round_town_link_time) {
      const linkTime = JSON.parse(await fs.readFile(path.join(root, 'year_round_town_link_time_receipt.json'), 'utf8'));
      const record = linkTime.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'town_year_round_link_time', directory: 'town_link_time', initial: 'neighbors_3',
        legend: /Each neighbor is a separate trip/, mapCount: 3, csvName: 'town_links.csv',
        expectedRows: record.summary['Former steppe target'].towns + record.summary['Other land'].towns,
      });
    }
    if (receipt.earth_climate_analogue_coverage) {
      const coverage = JSON.parse(await fs.readFile(path.join(root, 'earth_climate_analogue_coverage_receipt.json'), 'utf8'));
      await checkCoverageMap(page, base, mode, {
        id: 'earth_climate_analogue_coverage', directory: 'earth_climate_coverage', legend: /24th closest Earth observation/,
        expectedRows: Object.values(coverage.climates[mode].summary).reduce((sum, group) => sum + group.land_cells, 0),
      });
    }
    if (receipt.year_round_fodder) {
      const fodder = JSON.parse(await fs.readFile(path.join(root, 'year_round_fodder_receipt.json'), 'utf8'));
      const record = fodder.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'year_round_fodder', directory: 'year_round_fodder', initial: 'store90',
        legend: /constant dry-matter intake/, mapCount: 3, csvName: 'fodder.csv', expectedRows: record.land_cells,
      });
    }
    if (receipt.standing_winter_forage) {
      const field = JSON.parse(await fs.readFile(path.join(root, 'standing_winter_forage_receipt.json'), 'utf8'));
      const record = field.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'standing_winter_forage', directory: 'standing_winter_forage', initial: 'snow_standing',
        legend: /snow-water equivalent halves access/, mapCount: 6, csvName: 'winter_feed.csv', expectedRows: record.land_cells,
      });
    }
    if (receipt.seasonal_town_contact) {
      const contact = JSON.parse(await fs.readFile(path.join(root, 'seasonal_town_contact_receipt.json'), 'utf8'));
      const record = contact.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'seasonal_town_contact', directory: 'seasonal_town_contact', initial: 'best_two_months',
        legend: /The same peer must be reachable in both months/, mapCount: 3,
        csvName: 'seasonal_town_contact.csv', expectedRows: record.towns,
      });
    }
    if (receipt.fish_shoreline_sensitivity) {
      const shore = JSON.parse(await fs.readFile(path.join(root, 'fish_shoreline_sensitivity_receipt.json'), 'utf8'));
      const record = shore.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'fish_shoreline_sensitivity', directory: 'fish_shoreline_sensitivity', initial: 'inland_effect',
        legend: /including large lakes/, mapCount: 3, csvName: 'fish_shoreline.csv', expectedRows: record.land_cells,
      });
    }
    if (receipt.lake_harvest) {
      const harvest = JSON.parse(await fs.readFile(path.join(root, 'lake_harvest_receipt.json'), 'utf8'));
      const record = harvest.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'lake_harvest', directory: 'lake_harvest', initial: 'finland',
        legend: /Each allocated kilogram is counted once/, mapCount: 3,
        csvName: 'lake_harvest.csv', expectedRows: record.land_cells,
      });
    }
    if (receipt.seasonal_lake_catch) {
      const season = JSON.parse(await fs.readFile(path.join(root, 'seasonal_lake_catch_receipt.json'), 'utf8'));
      const record = season.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id: 'seasonal_lake_catch', directory: 'seasonal_lake_catch', initial: 'recorded',
        legend: /Peak catch to hold in a lossless store/, mapCount: 3,
        csvName: 'lake_catch_storage.csv', expectedRows: record.land_cells,
      });
    }
    if (receipt.lake_ice_timing) {
      const timing = JSON.parse(await fs.readFile(path.join(root, 'lake_ice_timing_receipt.json'), 'utf8'));
      await checkCoverageMap(page, base, mode, {
        id: 'lake_ice_analogue_coverage', directory: 'lake_ice_analogue_coverage',
        legend: /fifth closest Earth lake site/, expectedRows: timing.climates[mode].lakes,
      });
    }
    if (receipt.satellite_lake_ice) {
      const satellite = JSON.parse(await fs.readFile(path.join(root, 'satellite_lake_ice_receipt.json'), 'utf8'));
      const record = satellite.climates[mode];
      const id = 'satellite_lake_ice_analogues';
      const legend = /22 winters of satellite lake ice status/;
      if (satellite.map_frequency) {
        await checkCatchmentScenarios(page, base, mode, record, {
          id, directory: id, initial: 'coverage', legend, mapCount: 3, csvName: 'coverage.csv', expectedRows: record.lakes,
        });
      } else {
        await checkCoverageMap(page, base, mode, { id, directory: id, legend, expectedRows: record.lakes });
      }
    }
    if (receipt.satellite_lake_ice_windows) {
      const id = 'satellite_lake_ice_windows';
      const windows = JSON.parse(await fs.readFile(path.join(root, id + '_receipt.json'), 'utf8'));
      const record = windows.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id, directory: id, initial: windows.passed.annual[0], legend: /Mean days in first-to-last spans/,
        mapCount: windows.passed.annual.length, csvName: 'ice_spans.csv', expectedRows: record.lakes,
      });
    }
    if (receipt.year_round_center_support) {
      const id = 'year_round_center_support';
      const center = JSON.parse(await fs.readFile(path.join(root, id + '_receipt.json'), 'utf8'));
      const record = center.climates[mode];
      await checkCatchmentScenarios(page, base, mode, record, {
        id, directory: id, initial: 'annual_365', legend: /share of cereal rations served in its leanest modeled month/,
        mapCount: 4, csvName: 'town_support.csv', expectedRows: record.towns,
      });
    }
  }
  const evidenceLink = page.getByRole('link', { name: 'Earth evidence for city footprints' });
  await evidenceLink.click();
  await page.locator('#footprint-evidence').waitFor({ state: 'visible' });
  assert.equal(new URL(page.url()).hash, '#footprint-evidence');
  assert.deepEqual(errors, []);
  await page.close();
  const political = receipt.political_reach ? ', political reach and all trade views' : '';
  const cereal = receipt.cereal_work ? ', cereal work and calendars' : '';
  const settlements = receipt.settlement_inventory ? ', and Release 3 settlement inventory' : '';
  const grain = receipt.grain_supply ? ', and six town cereal supply scenarios' : '';
  const staffing = receipt.government_supply ? ', and food-supported staffing and reach' : '';
  if (receipt.local_service_access) console.log(width + 'px: recorded replies and potential local service access verified');
  if (receipt.town_catchments) console.log(width + 'px: all four year-round town catchment views verified');
  if (receipt.seasonal_town_cereal) console.log(width + 'px: all four seasonal town cereal views verified');
  if (receipt.matched_town_catchments) console.log(width + 'px: comparable town catchments verified');
  if (receipt.settlement_derived_connectivity) console.log(width + 'px: settlement-derived tracks and all four networks verified');
  if (receipt.footpath_pace_sensitivity) console.log(width + 'px: all four footpath pace scenarios verified');
  if (receipt.year_round_town_link_time) console.log(width + 'px: all three year-round neighboring-town maps verified');
  if (receipt.earth_climate_analogue_coverage) console.log(width + 'px: Earth climate analogue coverage verified');
  if (receipt.year_round_fodder) console.log(width + 'px: all three year-round fodder scenarios verified');
  if (receipt.standing_winter_forage) console.log(width + 'px: all six standing winter forage scenarios verified');
  if (receipt.seasonal_town_contact) console.log(width + 'px: all three seasonal town contact maps verified');
  if (receipt.fish_shoreline_sensitivity) console.log(width + 'px: all three fish shoreline input maps verified');
  if (receipt.lake_harvest) console.log(width + 'px: all three lake harvest maps verified');
  if (receipt.seasonal_lake_catch) console.log(width + 'px: all three seasonal lake catch maps verified');
  if (receipt.lake_ice_timing) console.log(width + 'px: lake ice climate coverage verified');
  if (receipt.satellite_lake_ice) console.log(width + 'px: satellite lake ice analogue coverage and enabled views verified');
  if (receipt.satellite_lake_ice_windows) console.log(width + 'px: satellite lake ice duration views and download verified');
  if (receipt.year_round_center_support) console.log(width + 'px: food and contact scenarios and download verified');
  console.log(`${width}px: five original layers, both climates, downloads, river overlay, and Earth evidence${political}${cereal}${settlements}${grain}${staffing} verified`);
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
