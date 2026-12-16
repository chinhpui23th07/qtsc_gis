/** B06.9, loaded only on an explicit local Chromium run. No API responses are mocked. */
const assert = require('node:assert/strict');
const {setTimeout: sleep} = require('node:timers/promises');

function installHelpers() {
  window.one = selector => document.querySelector(selector);
  window.all = selector => Array.from(document.querySelectorAll(selector));
  window.layer = () => sceneView.map.findLayerById('spatial-insights');
  window.graphics = () => layer().graphics.toArray();
  window.ids = () => graphics().map(g => g.attributes.id);
  window.controls = () => all('app-area-discovery select');
  window.choose = (index, value) => {
    const input = controls()[index];
    input.value = String(value);
    input.dispatchEvent(new Event('change', {bubbles: true}));
  };
  window.press = el => {
    if (!el || el.disabled) throw Error('Control unavailable: ' + el?.innerText);
    el.scrollIntoView({block: 'nearest'});
    el.click();
  };
  window.leader = () => one('.survey .finding strong')?.innerText;
  window.areaOnly = () => ids().length === 1 && ids()[0] === 'scope';
  return true;
}

module.exports = async function discover({send, evaluate, wait, screenshot}) {
  await wait("!!document.querySelector('.samples button:enabled')");
  await evaluate('(' + installHelpers.toString() + ')()');
  const click = selector => evaluate(`press(one(${JSON.stringify(selector)}))`);
  const button = label => evaluate(`press(all('button').find(b => b.innerText.trim() === ${JSON.stringify(label)}))`);
  const settled = async () => {
    await sleep(350);
    await wait('sceneView.stationary && !sceneView.updating && !sceneView.animation', 18000);
  };
  const capture = async (name, selector) => {
    await settled();
    if (selector) await evaluate(`one(${JSON.stringify(selector)}).scrollIntoView({block:'center'})`);
    await sleep(200);
    assert.ok(await evaluate("one('.content').scrollWidth <= one('.content').clientWidth"), name + ' overflow');
    await screenshot(name);
  };
  const checkFrame = async () => {
    await settled();
    // Project every vertex of the active evidence, or of the scope after Fit area.
    const clipped = await evaluate(`(() => {
      const box = one('aside').getBoundingClientRect();
      const targets = areaOnly() ? graphics() : graphics().filter(g => g.attributes.id !== 'scope');
      if (!targets.length) throw Error('No geometry to frame');
      return targets.some(({geometry}) => {
        const point = geometry.extent.center.clone();
        return (geometry.paths || geometry.rings).flat().some(([x,y]) => {
          point.x = x; point.y = y;
          const p = sceneView.toScreen(point);
          return !p || p.x < 0 || p.y < 0 || p.x >= innerWidth || p.y >= innerHeight ||
            (p.x >= box.left && p.x <= box.right && p.y >= box.top && p.y <= box.bottom);
        });
      });
    })()`);
    assert.equal(clipped, false, 'Camera must frame the selection outside the panel');
  };
  const select = async (group, id, count, measure) => {
    await evaluate(`press(all('[data-group="${group}"] .finding').find(b =>
      b.querySelector('strong').innerText === ${JSON.stringify(id)}))`);
    await wait("!!one('.evidence') && ids().length > 1");
    const result = await evaluate(`({
      id: one('.evidence details > code').textContent.replace('Evidence ', ''),
      text: one('.evidence').innerText, parts: ids(), sources: all('.evidence details p code').length
    })`);
    assert.ok(result.sources > 0 && result.text.includes(measure), id + ' sources or measurement');
    assert.deepEqual(result.parts, ['scope', ...Array.from({length: count}, (_, i) => result.id + ':' + i)]);
    await checkFrame();
  };
  const filter = async label => {
    await button(label);
    await wait("all('[data-group]').length === 1 && areaOnly()");
  };
  const close = async () => {
    await click('[aria-label="Close Spatial Insights"]');
    await wait("!layer() && !one('app-spatial-insights') && !sceneView.padding.left && !sceneView.padding.bottom");
  };
  const pointer = async (x, y) => {
    await send('Input.dispatchMouseEvent', {type: 'mouseMoved', x, y});
    await send('Input.dispatchMouseEvent', {type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1});
    await send('Input.dispatchMouseEvent', {type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1});
  };

  // Arrive from a pole close-up to exercise camera recovery on the first scan.
  for (const [sample, distance] of [['A', '0.012 m'], ['B', '3.440 m']]) {
    await button('Point ' + sample);
    await wait(`one('.measure strong')?.innerText === '${distance}'`);
  }
  await button('Discover');
  await wait("!!one('app-area-discovery') && !graphics().length");
  assert.deepEqual(await evaluate('controls().map(s => s.value)'), ['total_gap', '10', '10']);
  await button('Discover Insights');
  await wait("leader() === 'S0031' && areaOnly()");
  assert.deepEqual(await evaluate("all('.filters button').map(b => b.innerText.trim()).sort()"),
    ['All', 'Tree gaps · 86', 'Near routes · 12', 'Parking overlaps · 1', 'Boundary crossings · 3'].sort());
  await checkFrame();
  const east = await evaluate("graphics()[0].geometry.rings.flat().reduce((a,b) => a[0] > b[0] ? a : b).slice(0,2)");
  await capture('whole', '.filters');
  await filter('Parking overlaps · 1');
  await select('spatial_conflict', 'way/1291242136', 1, '788.09');
  await click('.evidence summary');
  await capture('parking', '.evidence');
  await filter('Tree gaps · 86');
  await click('.more');
  await wait("all('[data-group] .finding').length === 14");
  await select('spatial_gap', 'S0098', 5, '241.85');
  await capture('road', '.evidence');
  await filter('Boundary crossings · 3');
  await select('spatial_anomaly', 'B102', 1, '81.99');
  await capture('crossing', '.evidence');
  await button('Fit area');
  await wait('areaOnly()');
  await checkFrame();
  console.log('PASS whole area, filters, selected evidence IDs and camera');

  await evaluate("choose(0, 'corridor_gap')");
  await wait("leader() === 'S0098' && areaOnly()");
  await click('.compare');
  await wait("!!one('.sensitivity table')");
  assert.deepEqual(await evaluate(`[0,1,2].map(i => {
    const winner = all('.sensitivity tbody tr').find(r => r.cells[i+1].classList.contains('winner'));
    return [winner.cells[0].innerText, winner.cells[i+1].innerText.split('#')[0].trim()];
  })`), [['S0098','55.04'], ['S0002','34.65'], ['S0002','31.64']]);
  await capture('radii', '.sensitivity');
  await filter('Near routes · 12');
  await select('cross_layer', 'S0098', 2, '55.04');
  await capture('route', '.evidence');
  await button('Why this rank?');
  await wait("/S0098.*55\\.04 m/.test(one('.answer')?.innerText)");
  await capture('why', '.follow-up');
  await send('Emulation.setDeviceMetricsOverride', {width: 540, height: 810, deviceScaleFactor: 1, mobile: false});
  await wait('sceneView.padding.bottom > 0 && !sceneView.padding.left');
  await evaluate("one('.follow-up input').focus()");
  await send('Input.insertText', {text: 'What changes at 15 meters?'});
  await wait("!!one('.follow-up button[type=submit]:enabled')");
  for (const type of ['keyDown', 'keyUp']) {
    await send('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : ''});
  }
  await wait("controls()[1].value === '15' && leader() === 'S0002' && areaOnly() && !one('.evidence')");
  assert.match(await evaluate("one('.answer').innerText"), /S0002.*34\.65 m/);
  await capture('narrow', '.answer');
  await click('.survey .finding');
  await wait("one('.follow-up label')?.innerText.includes('S0002')");
  await checkFrame();
  await button('Why this rank?');
  await wait("/S0002.*34\\.65 m/.test(one('.answer')?.innerText)");
  await evaluate("choose(1, 20)");
  await wait("one('.survey .finding')?.innerText.includes('31.64') && areaOnly()");
  await evaluate("choose(2, 5); choose(2, 10); choose(1, 10)");
  await wait("leader() === 'S0098' && controls()[2].value === '10' && areaOnly()");
  console.log('PASS ranking, survey, Enter, follow-up, new selection and rapid parameter changes');

  await send('Emulation.clearDeviceMetricsOverride');
  await wait('innerWidth > 1000');
  // Use real mouse events. Only reposition the camera to place each test site at screen centre.
  const draw = async ([x,y], scale, undo = false) => {
    await button('Reset');
    await wait('!graphics().length && !sceneView.padding.bottom && !sceneView.padding.left');
    await button('Draw area');
    await wait("!!one('.hint button:disabled')");
    await evaluate(`sceneView.goTo({target:[${x},${y}], scale:${scale}, tilt:0, heading:0},
      {animate:false}).then(() => true)`);
    await settled();
    const [cx, cy] = await evaluate('[innerWidth / 2, innerHeight / 2]');
    const corners = [[cx-30,cy-30],[cx+30,cy-30],[cx+30,cy+30],[cx-30,cy+30]];
    for (const [i, corner] of corners.entries()) {
      await pointer(...corner);
      await wait(`ids().includes('vertex-${i}')`);
      if (i === 1) assert.ok(await evaluate("one('.primary').disabled"));
      if (undo && i === 2) {
        await button('Undo');
        await wait("one('.primary').disabled && !ids().includes('vertex-2')");
        await pointer(...corner);
        await wait("ids().includes('vertex-2')");
      }
    }
    await wait("!!one('.primary:enabled')");
    await button('Discover Insights');
  };
  await draw(east, 2500, true);
  await wait("one('.area')?.innerText.includes('Clipped to QTSC') && areaOnly()");
  await checkFrame();
  await capture('clipped', '.area');
  await draw([106.627705,10.854295], 400);
  await wait("!!one('.filters') && areaOnly()");
  assert.equal(await evaluate("all('.finding').length"), 0);
  assert.match(await evaluate("one('app-area-discovery').innerText"), /No target features/);
  await capture('empty', '.filters');
  await draw([106.633,10.854], 1000);
  await wait("!!one('app-area-discovery .warning') && !graphics().length && !one('.filters')");
  await capture('outside', '.warning');
  await button('Reset');
  await wait("!one('.warning') && !graphics().length");
  await evaluate("press(one('.primary')); press(one('.modes button'))");
  await wait("!!one('.samples') && !graphics().length");
  await button('Point A');
  await wait("one('.measure strong')?.innerText === '0.012 m'");
  await button('Find a better spot');
  await wait("!!one('.scores') && ids().includes('other') && ids().includes('shift')");
  await button('Discover');
  await wait("!!one('app-area-discovery')");
  await evaluate(`press(one('.primary')); press(one('[aria-label="Close Spatial Insights"]'))`);
  await wait("!layer() && !!one('test-host > button')");
  await button('Open Spatial Insights');
  await wait("!!one('.samples button:enabled') && layer() && !graphics().length");
  await button('Discover');
  await wait("!!one('app-area-discovery')");
  await button('Draw area');
  await wait("!!one('.hint button:disabled')");
  await pointer(650, 400);
  await wait("ids().includes('vertex-0')");
  await settled();
  assert.deepEqual(await evaluate('ids()'), ['vertex-0']);
  await close();
  console.log('PASS pointer drawing, undo, clipped/empty/outside, reset, pole regression, close and reopen');
};
