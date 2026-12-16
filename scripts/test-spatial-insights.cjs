/** Offline B04–B07 checks. No browser, OAuth, HTTP socket, GPU or ArcGIS runtime. */
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '..');

function load(name, dependencies = {}) {
  const file = path.join(root, 'src/app/features/spatial-insights', name + '.ts');
  const { outputText } = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: {target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS},
  });
  const exports = {};
  new Function('exports', 'require', outputText)(exports, key => dependencies[key]);
  return exports;
}

const utils = load('insight-client');
const a = [106.62875675019478, 10.854109865341961];
const b = [106.62879333277269, 10.854109671710061];
const requests = [];
const client = new utils.InsightClient();

async function testClient() {
  global.fetch = (url, options) => new Promise(resolve => {
    assert.equal(url, 'http://127.0.0.1:8000/analyze');
    assert.equal(options.method, 'POST');
    requests.push({body: JSON.parse(options.body), signal: options.signal,
      send: (data, status = 200) => resolve({ok: status === 200, status, json: async () => data})});
  });
  const older = client.analyze(a, 'Can I install a utility pole here?');
  const newer = client.analyze(b, '');
  const [first, second] = requests;
  assert.equal(first.body.question, 'Can I install a utility pole here?');
  assert.equal(second.body.action, 'evaluate_utility_pole');
  assert.deepEqual(second.body.point, {type: 'Point', coordinates: b});
  assert.ok(first.signal.aborted);
  second.send({request_id: second.body.request_id, status: 'unsupported', message: 'test'});
  assert.equal((await newer).request_id, second.body.request_id);
  first.send({request_id: first.body.request_id, status: 'needs_input'});
  assert.equal(await older, null);
  const missing = client.analyze(null, first.body.question);
  const request = requests.at(-1);
  assert.ok(!('point' in request.body));
  request.send({request_id: request.body.request_id, status: 'needs_input', field: 'point'});
  assert.equal((await missing).field, 'point');
  const wrong = client.analyze(a, '');
  requests.at(-1).send({request_id: 'wrong', status: 'evaluated'});
  await assert.rejects(wrong, /Unexpected/);
  const unusable = client.analyze(a, '');
  requests.at(-1).send({}, 503);
  await assert.rejects(unusable, /demo data/);
  const closed = client.analyze(a, '');
  client.cancel();
  assert.ok(requests.at(-1).signal.aborted);
  requests.at(-1).send({}, 422);
  assert.equal(await closed, null);
  global.fetch = async () => { throw new TypeError('offline'); };
  await assert.rejects(client.analyze(a, ''), /port 8000/);
  console.log('PASS requests, cancellation, stale responses, missing point and service errors');
}

function postLocal(endpoint, payloads) {
  const fixtures = execFileSync(path.join(root, 'geospatial-ai/.venv/bin/python'), ['-B', '-c', `
import asyncio, httpx, json, sys
from geospatial_ai.api.app import app
from geospatial_ai.orchestration import assistant
async def no_cloud(*args, **kwargs):
    raise AssertionError("No model requests in local checks")
assistant.propose = no_cloud
async def check():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        results=[]
        for payload in json.load(sys.stdin):
            endpoint = sys.argv[1]
            if endpoint == "/discover" and "question" in payload:
                endpoint += "/follow-up"
                payload.update(run_id=current["run_id"], evidence_id=current["groups"][0]["items"][0]["evidence_id"])
            response=await c.post(endpoint, json=payload)
            response.raise_for_status()
            data = response.json()
            results.append(data)
            if endpoint == "/discover":
                current = data
            elif data.get("scan"):
                current = data["scan"]
        print(json.dumps(results))
asyncio.run(check())`, endpoint], {cwd: path.join(root, 'geospatial-ai'), input: JSON.stringify(payloads)});
  return JSON.parse(fixtures);
}

function responses(points, question) {
  return postLocal('/analyze', points.map((coordinates, i) => ({
      ...(question ? {question, request_id: 'followup'} : requests[i % 2].body),
      point: {type: 'Point', coordinates},
  })));
}

async function testAssistant() {
  const signal = value => Object.assign(() => value, {set: next => { value = next; }});
  const {MapAssistantComponent} = load('map-assistant.component', {
    './insight-client': utils,
    '@angular/core': {
      signal, input: signal, output: () => ({emit() { assert.fail('No automatic map action'); }}),
      Component: () => target => target, ChangeDetectionStrategy: {OnPush: 1},
      inject: () => ({onDestroy() {}}),
    },
  });
  const chat = new MapAssistantComponent();
  const queue = [];
  global.fetch = (url, options) => new Promise(resolve => {
    assert.equal(url, 'http://127.0.0.1:8000/assistant');
    assert.deepEqual(options.headers, {'Content-Type': 'application/json'});
    const body = JSON.parse(options.body);
    queue.push({body, signal: options.signal, send: (reply, status = 200) =>
      resolve({ok: status === 200, status, json: async () => ({request_id: body.request_id, ...reply})})});
  });
  await chat.send();
  assert.equal(queue.length, 0);
  const answer = {message: 'I can suggest a scan.', action: 'scan_routes', model: 'sample/model',
    category: 'gis', task: 'discover_insights', status: 'ready_for_tool', tree_count: null};
  chat.hasPoint.set(true);
  const exchanges = [];
  for (let i = 0; i < 5; i++) {
    const question = 'Tree gaps near routes? ' + i;
    chat.draft.set(question);
    const sending = chat.send();
    await chat.send();
    assert.equal(queue.length, i + 1);
    const request = queue.at(-1);
    assert.deepEqual(request.body, {question, history: exchanges.slice(-3), request_id: 'chat-' + (i + 1),
      has_point: true, has_finding: false});
    request.send(answer);
    await sending;
    assert.equal(chat.error(), '');
    assert.equal(chat.draft(), '');
    assert.deepEqual(chat.turns().at(-1), {...answer, question});
    exchanges.push({question, message: answer.message});
  }
  assert.equal(chat.turns().length, 4);
  chat.draft.set('Try again');
  const blocked = chat.send();
  queue.at(-1).send({...answer, status: 'data_gap'});
  await blocked;
  assert.match(chat.error(), /Unexpected/);
  const invalid = chat.send();
  queue.at(-1).send({...answer, action: 'constructor'});
  await invalid;
  assert.match(chat.error(), /Unexpected/);
  const limited = chat.send();
  queue.at(-1).send({detail: 'rate_limit'}, 429);
  await limited;
  assert.match(chat.error(), /rate limited/);
  assert.equal(chat.draft(), 'Try again');
  const pending = chat.send();
  chat.clear();
  assert.ok(queue.at(-1).signal.aborted);
  queue.at(-1).send(answer);
  await pending;
  assert.deepEqual(chat.turns(), []);
  assert.equal(chat.busy(), false);
  assert.equal(chat.error(), '');
  const energy_view = {metric: 'co2', level: 'high', top: null, building_id: null};
  chat.draft.set('Which buildings have high CO₂ emissions?');
  const daily = chat.send();
  const request = queue.at(-1);
  request.send(process.argv.includes('--local-api') ? postLocal('/assistant', [request.body])[0] :
    {...answer, action: 'energy', energy_view});
  await daily;
  const turn = chat.turns().at(-1);
  assert.equal(turn.action, 'energy');
  assert.deepEqual(turn.energy_view, energy_view);
  if (process.argv.includes('--local-api')) assert.match(turn.message, /15 of 209 buildings/);
  for (const fields of [{energy_view: null}, {task: 'evaluate_proposal'}, {action: 'trees', tree_count: 5},
    ...[{metric: 'gas'}, {level: 'unknown'}, {top: 0}, {top: 1.5}, {building_id: 'B137'},
      {level: 'all', building_id: 'invalid'}].map(change => ({energy_view: {...energy_view, ...change}}))]) {
    chat.draft.set('High CO2');
    const attempt = chat.send();
    queue.at(-1).send({...answer, action: 'energy', energy_view, ...fields});
    await attempt;
    assert.match(chat.error(), /Unexpected/);
    assert.equal(chat.turns().at(-1), turn);
  }
  console.log('PASS Ask AI text, history, action validation, energy views, rate limit and cancellation');
}

async function testDiscovery(overlay, layer, getTarget, view) {
  const discovery = load('discovery-client', {'./insight-client': utils});
  const signal = value => Object.assign(() => value, {set: next => { value = next; }});
  const original = {left: 8, bottom: 5, top: 4, right: 2};
  view.padding = {...original};
  let width = 1180;
  view.container = {getBoundingClientRect: () => ({left: 0, bottom: 820, width})};
  const aside = {isConnected: true, getBoundingClientRect: () => width > 740
    ? {width: 354, right: 442, top: 94} : {width: width - 20, top: 384}};
  let resize;
  global.ResizeObserver = class {
    constructor(callback) { resize = callback; }
    observe() {}
    disconnect() { resize = undefined; }
  };
  let destroy;
  const {AreaDiscoveryComponent} = load('area-discovery.component', {
    './energy-client': load('energy-client', {'./insight-client': utils, './discovery-client': discovery}),
    './energy-results.component': {EnergyResultsComponent: class {}},
    './discovery-client': discovery,
    '@angular/core': {
      signal, computed: fn => fn, input: {required: () => () => overlay},
      Component: () => target => target, ChangeDetectionStrategy: {OnPush: 1},
      inject: () => ({onDestroy: fn => { destroy = fn; }, nativeElement: {closest: () => aside}}),
    },
  });
  const panel = new AreaDiscoveryComponent();
  const ids = items => items.map(g => g.attributes.id);
  const queue = [];
  global.fetch = (url, options) => new Promise(resolve => {
    const followUp = 'question' in JSON.parse(options.body);
    assert.equal(url, 'http://127.0.0.1:8000/discover' + (followUp ? '/follow-up' : ''));
    assert.equal(options.method, 'POST');
    queue.push({body: JSON.parse(options.body), signal: options.signal,
      send: (data, status = 200) => resolve({ok: status === 200, status, json: async () => data})});
  });
  const c = [106.62878, 10.85420];
  panel.setArea(true);
  for (const point of [a, b, b]) panel.addPoint(point);
  assert.equal(panel.canScan(), false);
  panel.addPoint(c);
  assert.deepEqual(layer.items[0].geometry.paths, [[a, b, c, a]]);
  panel.undo();
  assert.deepEqual(panel.vertices(), [a, b]);
  panel.addPoint(c);
  const older = panel.scan();
  const first = queue.at(-1);
  assert.equal(first.body.include_boundary_checks, true);
  assert.deepEqual(first.body.selection.polygon.coordinates, [[a, b, c, a]]);
  panel.change('corridor_gap', 15, 10);
  const next = queue.at(-1);
  assert.ok(first.signal.aborted && panel.busy());
  const scope = {id: 'scope', geometry: first.body.selection.polygon, properties: {kind: 'boundary'}};
  const item = {evidence_id: 'part', feature_ids: ['part:0'], rank: 1,
    metrics: {corridor_gap: {value: 1, unit: 'm'}}};
  const result = {
    ...next.body, schema_version: '1.0', run_id: 'second', area_m2: 5, sensitivity: null,
    survey: {
      objective: 'corridor_gap', evidence_ids: ['part'], reason: 'Longest gap near routes.',
      field_checks: ['Check the route.'],
      required_inputs: {evaluate_proposal: ['planting_constraints', 'proposed_location'],
        spatial_optimization: ['planting_constraints', 'candidate_sites', 'budget']},
    },
    groups: ['cross_layer', 'spatial_gap', 'spatial_conflict', 'spatial_anomaly'].map((kind, i) => ({
      kind, status: 'evaluated', criterion: ['corridor_gap', 'total_gap', 'overlap_area', 'outside_area'][i],
      items: i ? [] : [item],
    })),
    geojson: {type: 'FeatureCollection', features: [scope, {
      id: 'part:0', properties: {kind: 'cross_layer', evidence_id: 'part'},
      geometry: {type: 'LineString', coordinates: [a, b]},
    }]},
  };
  next.send(result);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(panel.busy(), false);
  assert.equal(panel.result(), result);
  first.send({}, 503);
  await older;
  assert.equal(panel.error(), '');
  assert.deepEqual(ids(layer.items), ['scope']);
  assert.deepEqual(ids(getTarget().target), ['scope']);
  assert.deepEqual(view.padding, {...original, left: 454});
  width = 540;
  resize();
  assert.deepEqual(view.padding, {...original, bottom: 448});
  width = 1180;
  resize();
  assert.deepEqual(panel.survey().items, [item]);
  assert.match(panel.survey().optimization, /budget/);
  panel.focus(panel.survey().items[0]);
  assert.deepEqual(ids(getTarget().target), ['part:0']);
  assert.deepEqual(layer.items[1].geometry.paths, [[a, b]]);
  const why = panel.ask('Why is this area ranked first?');
  const asking = queue.at(-1);
  assert.deepEqual(asking.body, {
    request_id: asking.body.request_id, run_id: 'second', evidence_id: 'part',
    question: 'Why is this area ranked first?',
  });
  const explanation = {
    run_id: 'second', evidence_id: 'part', message: 'Largest gap.', status: 'explanation', scan: null,
  };
  asking.send({...explanation, request_id: asking.body.request_id});
  await why;
  assert.equal(panel.answer(), 'Largest gap.');
  assert.equal(panel.selected(), item);
  const delayed = panel.ask('What changes at 20 meters?');
  const outdated = queue.at(-1);
  panel.filterBy('spatial_conflict');
  assert.ok(outdated.signal.aborted);
  outdated.send({...explanation, request_id: outdated.body.request_id});
  await delayed;
  assert.equal(panel.answer(), '');
  assert.equal(panel.asking(), false);
  assert.equal(panel.survey(), null);
  assert.equal(panel.visible().length, 1);
  assert.deepEqual(ids(layer.items), ['scope']);
  panel.focus({...item, evidence_id: 'wrong'});
  assert.match(panel.error(), /evidence/);
  assert.deepEqual(layer.items, []);
  const late = panel.scan();
  const pending = queue.at(-1);
  panel.reset();
  assert.ok(pending.signal.aborted);
  assert.deepEqual(view.padding, original);
  assert.equal(resize, undefined);
  pending.send({...result, request_id: pending.body.request_id});
  await late;
  assert.equal(panel.result(), null);
  assert.equal(panel.survey(), null);
  assert.deepEqual([panel.tree(), panel.corridor(), panel.objective()], [10, 10, 'total_gap']);
  assert.deepEqual(layer.items, []);
  const wrong = panel.scan();
  queue.at(-1).send(result);
  await wrong;
  assert.match(panel.error(), /Unexpected/);
  panel.change('corridor_gap', 15, 10);
  const invalid = panel.scan();
  queue.at(-1).send({...result, ...queue.at(-1).body, geojson: {type: 'FeatureCollection', features: []}});
  await invalid;
  assert.match(panel.error(), /Unexpected discovery/);
  for (const change of [{objective: 'total_gap'}, {evidence_ids: ['previous-run']}]) {
    const mismatch = panel.scan();
    queue.at(-1).send({...result, ...queue.at(-1).body, survey: {...result.survey, ...change}});
    await mismatch;
    assert.match(panel.error(), /Survey priorities/);
    assert.equal(panel.survey(), null);
  }
  const closed = panel.scan();
  destroy();
  assert.ok(queue.at(-1).signal.aborted);
  queue.at(-1).send({}, 503);
  await closed;
  assert.equal(panel.result(), null);
  let click;
  let render;
  const child = new AreaDiscoveryComponent();
  const {SpatialInsightsComponent} = load('spatial-insights.component', {
    './map-assistant.component': {MapAssistantComponent: class {}},
    './tree-planning.component': {TreePlanningComponent: class {}},
    './insight-client': utils,
    './area-discovery.component': {AreaDiscoveryComponent},
    './insight-map': {attachInsights: async (_, callback) => { click = callback; return overlay; }},
    '@core/arcgis/services/arcgis-map.service': {},
    '@angular/core': {
      signal, output: () => ({}), viewChild: () => () => child, afterNextRender(fn) { render = fn; },
      inject: () => ({onDestroy() {}, getView: () => ({})}),
      Component: () => target => target, ChangeDetectionStrategy: {OnPush: 1},
    },
  });
  const parent = new SpatialInsightsComponent();
  await parent.connect();
  parent.switchMode('discover');
  child.setArea(true);
  for (const point of [a, b, c]) click(point);
  assert.deepEqual(child.vertices(), [a, b, c]);
  assert.equal(parent.point(), null);
  const switching = child.scan();
  parent.switchMode('pole');
  assert.ok(queue.at(-1).signal.aborted);
  queue.at(-1).send({}, 503);
  await switching;
  assert.deepEqual(layer.items, []);
  assert.equal(child.error(), '');
  assert.equal(parent.mode(), 'pole');
  let treeResets = 0;
  parent.treePanel = () => ({reset() { treeResets++; }});
  parent.switchMode('trees');
  click(a);
  assert.equal(parent.point(), null);
  assert.equal(parent.mode(), 'trees');
  parent.switchMode('discover');
  assert.equal(treeResets, 1);
  assert.deepEqual(layer.items, []);
  parent.switchMode('pole');
  parent.assistant = () => ({cancel() {}});
  parent.toggleChat();
  click(a);
  assert.equal(parent.point(), null);
  parent.applySuggestion({action: 'scan_routes', question: 'Scan near routes'});
  render();
  const suggested = queue.at(-1);
  assert.equal(parent.chatOpen(), false);
  assert.equal(parent.mode(), 'discover');
  assert.equal(suggested.body.objective, 'corridor_gap');
  assert.equal(suggested.body.tree_radius_m, 10);
  suggested.send({...result, ...suggested.body});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(child.error(), '');
  assert.equal(child.filter(), 'cross_layer');
  const dailyView = {metric: 'co2', level: 'high', building_id: null, top: null};
  parent.toggleChat();
  child.setArea(true);
  const originalScan = child.scan;
  let scanArgs;
  child.scan = (...args) => { scanArgs = args; };
  parent.applySuggestion({action: 'energy', energy_view: dailyView});
  assert.equal(scanArgs, undefined);
  render();
  assert.equal(parent.chatOpen(), false);
  assert.equal(parent.mode(), 'discover');
  assert.equal(child.energyMode(), true);
  assert.equal(child.vertices(), null);
  assert.deepEqual(scanArgs, [false, 'all', dailyView]);
  child.scan = originalScan;
  const tree = {clear() {}, reset() {}, custom: signal(true), count: signal('50')};
  parent.treePanel = () => tree;
  parent.toggleChat();
  parent.applySuggestion({action: 'trees', tree_count: 30});
  render();
  assert.equal(parent.mode(), 'trees');
  assert.equal(tree.count(), '30');
  assert.equal(tree.custom(), false);
  parent.toggleChat();
  parent.applySuggestion({action: 'trees', question: 'Compare 50 and 80 trees'});
  render();
  assert.equal(tree.count(), '30');
  parent.switchMode('pole');
  parent.point.set(a);
  let asked;
  parent.ask = q => { asked = q; };
  parent.toggleChat();
  parent.applySuggestion({action: 'nearby', question: 'Look nearby'});
  assert.equal(asked, 'Find a better spot nearby.');
  assert.equal(parent.point(), a);
  parent.reset();
  for (const failure of ['reset', 'revoked', 'wrong run', 'wrong evidence']) {
    const test = new AreaDiscoveryComponent();
    test.change('corridor_gap', 15, 10);
    const start = test.scan();
    queue.at(-1).send({...result, request_id: queue.at(-1).body.request_id});
    await start;
    test.focus(item);
    const ask = test.ask('Explain this');
    const req = queue.at(-1);
    if (failure === 'reset') test.reset();
    req.send({...explanation, request_id: req.body.request_id,
      run_id: failure === 'wrong run' ? 'other' : 'second',
      evidence_id: failure === 'wrong evidence' ? 'other' : 'part',
    }, failure === 'revoked' ? 409 : 200);
    await ask;
    assert.equal(test.answer(), '');
    assert.equal(test.result(), null);
    assert.deepEqual(layer.items, []);
    if (failure === 'reset') assert.ok(req.signal.aborted);
    else assert.match(test.error(), /Scan again/);
  }
  console.log('PASS B06 drawing, undo, latest response, filtering, evidence identity, reset, close and tab switch');

  if (!process.argv.includes('--local-api')) return;
  const live = new AreaDiscoveryComponent();
  const conversation = new AreaDiscoveryComponent();
  conversation.change('corridor_gap', 10, 10);
  const initial = conversation.scan();
  const scanRequest = queue.at(-1);
  const questions = ['Why is this area ranked first?', 'What changes at 15 meters?', 'Explain this ranking'];
  const [base, ...answers] = postLocal('/discover', [scanRequest.body,
    ...questions.map(question => ({question, request_id: 'follow-up'}))]);
  scanRequest.send(base);
  await initial;
  for (const [index, reply] of answers.entries()) {
    if (!conversation.selected()) conversation.focus(conversation.survey().items[0]);
    const pending = conversation.ask(questions[index]);
    const asked = queue.at(-1);
    assert.equal(asked.body.evidence_id, reply.evidence_id);
    assert.equal(asked.body.run_id, reply.run_id);
    reply.request_id = asked.body.request_id;
    if (reply.scan) reply.scan.request_id = asked.body.request_id;
    asked.send(reply);
    await pending;
    assert.equal(conversation.error(), '');
    assert.match(conversation.answer(), index === 0 ? /S0098.*55\.04 m/ : /S0002.*34\.65 m/);
    if (index === 1) {
      assert.equal(conversation.tree(), 15);
      assert.equal(conversation.corridor(), 10);
      assert.equal(conversation.selected(), null);
      assert.deepEqual(ids(layer.items), ['scope']);
      assert.deepEqual(ids(getTarget().target), ['scope']);
      assert.equal(conversation.survey().items[0].subject_id, 'S0002');
    }
  }
  conversation.reset();
  console.log('PASS B06.10 explain, recalculate, new evidence, cancellation and revoked access');
  const reply = async promise => {
    const last = queue.at(-1);
    const [data] = postLocal('/discover', [last.body]);
    last.send(data);
    await promise;
    assert.equal(live.error(), '');
    assert.equal(live.result(), data);
    return data;
  };
  const whole = await reply(live.scan());
  assert.deepEqual(Object.fromEntries(whole.groups.map(g => [g.kind, g.items.length])), {
    spatial_conflict: 1, spatial_gap: 86, cross_layer: 12, spatial_anomaly: 3,
  });
  assert.equal(whole.geojson.features.length, 143);
  assert.ok(Math.abs(whole.area_m2 - 468147.93) < 0.01);
  const coordinates = values => {
    if (Array.isArray(values[0])) return values.forEach(coordinates);
    const [lon, lat] = values;
    assert.ok(lon > 106.6 && lon < 106.65 && lat > 10.84 && lat < 10.87, 'Expected QTSC longitude, latitude');
  };
  for (const part of whole.geojson.features) coordinates(part.geometry.coordinates);
  function checkSurvey(segment) {
    const priorities = live.survey();
    assert.deepEqual(priorities.items.map(i => i.subject_id), [segment]);
    const finding = priorities.items[0];
    live.focus(finding);
    assert.deepEqual(ids(getTarget().target), finding.feature_ids);
    live.focus(finding);
    assert.deepEqual(ids(layer.items), ['scope']);
  }
  checkSurvey('S0031');
  const crossings = whole.groups.find(g => g.kind === 'spatial_anomaly');
  assert.deepEqual(crossings.items.map(item => item.subject_id), ['B102', 'B150', 'B103']);
  live.filterBy('spatial_anomaly');
  assert.equal(live.survey(), null);
  assert.deepEqual(live.visible(), [crossings]);
  for (const finding of crossings.items) {
    assert.ok(live.details(finding).some(label => label.startsWith('Outside QTSC') && label.endsWith('m²')));
  }
  assert.equal(whole.groups[0].items[0].subject_id, 'S0031');
  assert.equal(whole.sensitivity, null);
  assert.deepEqual(ids(layer.items), ['scope']);
  for (const group of whole.groups) {
    live.filterBy(group.kind);
    assert.deepEqual(live.visible(), [group]);
    for (const finding of group.items) {
      live.focus(finding);
      assert.deepEqual(ids(layer.items), ['scope', ...finding.feature_ids]);
      assert.deepEqual(ids(getTarget().target), finding.feature_ids);
      assert.ok(live.details(finding).length);
      for (const graphic of getTarget().target) {
        const polygon = ['spatial_conflict', 'spatial_anomaly'].includes(group.kind);
        assert.ok(polygon ? graphic.geometry.rings : graphic.geometry.paths);
        if (group.kind === 'spatial_anomaly') assert.equal(graphic.symbol.outline.color, '#c489ff');
      }
    }
  }
  live.focus(null, true);
  assert.deepEqual(ids(getTarget().target), ['scope']);
  live.change('corridor_gap', 10, 10);
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const near = await reply(flush());
  checkSurvey('S0098');
  assert.equal(near.groups[0].items[0].subject_id, 'S0098');
  live.change('corridor_gap', 15, 10);
  const updated = await reply(flush());
  checkSurvey('S0002');
  assert.equal(updated.groups[0].items[0].subject_id, 'S0002');
  const compared = await reply(live.scan(true));
  checkSurvey('S0002');
  assert.equal(compared.sensitivity.objective, 'corridor_gap');
  assert.deepEqual(live.leaders().map(row => row.seg_id).sort(), ['S0002', 'S0098']);
  live.change('corridor_gap', 20, 10);
  const lastRadius = await reply(flush());
  checkSurvey('S0002');
  assert.equal(lastRadius.groups[0].items[0].metrics.corridor_gap.value.toFixed(2), '31.64');
  const rectangle = async (west, south, east, north) => {
    live.setArea(true);
    for (const p of [[west,south],[east,south],[east,north],[west,north]]) live.addPoint(p);
    return reply(live.scan());
  };
  live.reset();
  const clipped = await rectangle(106.628, 10.85, 106.633, 10.858);
  assert.ok(clipped.clipped && clipped.area_m2 > 0 && clipped.area_m2 < whole.area_m2);
  assert.deepEqual(ids(getTarget().target), ['scope']);
  assert.ok(clipped.groups[0].items.length > 0 && clipped.groups[0].items.length < 86);
  const empty = await rectangle(106.62763, 10.85422, 106.62778, 10.85437);
  assert.ok(!empty.clipped && empty.area_m2 > 0 && !empty.area_blocker);
  assert.ok(empty.groups.every(g => g.items.length === 0));
  assert.deepEqual(new Set(empty.groups.map(g => g.status)), new Set(['evaluated', 'no_targets']));
  assert.deepEqual(ids(layer.items), ['scope']);
  assert.equal(live.survey(), null);
  live.setArea(true);
  for (const p of [[106, 10], [106.001, 10], [106, 10.001]]) live.addPoint(p);
  const outside = await reply(live.scan());
  assert.ok(outside.area_blocker);
  assert.equal(outside.area_m2, null);
  assert.equal(live.survey(), null);
  assert.deepEqual(layer.items, []);
  live.reset();
  console.log('PASS B06 local scans, 102 findings, 143 GeoJSON features, 10/15/20 m, clipped, empty and outside areas');
  console.log('PASS B06.7 survey priorities, field inputs, exact map evidence and stale priority rejection');
  console.log('PASS B06.8 boundary filter, outside area, building order and selected polygons');
}

async function testEnergy(overlay, layer, getTarget, click, view) {
  const signal = value => Object.assign(() => value, {set: next => { value = next; }});
  const host = {closest: () => null, querySelector: () => null};
  const angular = {
    signal, computed: fn => fn, input: {required: () => signal(overlay)},
    Component: () => target => target, ChangeDetectionStrategy: {OnPush: 1},
    inject: () => ({onDestroy() {}, nativeElement: host}),
  };
  const discovery = load('discovery-client', {'./insight-client': utils});
  const energy = load('energy-client', {'./insight-client': utils, './discovery-client': discovery});
  const results = load('energy-results.component', {'./energy-client': energy, '@angular/core': angular});
  const {AreaDiscoveryComponent} = load('area-discovery.component', {
    './energy-client': energy, './energy-results.component': results,
    './discovery-client': discovery, '@angular/core': angular,
  });
  const panel = new AreaDiscoveryComponent();
  const queue = [];
  global.fetch = (url, options) => new Promise(resolve => {
    assert.equal(url, 'http://127.0.0.1:8000/discover/energy');
    queue.push({signal: options.signal, body: JSON.parse(options.body),
      send: (data, status = 200) => resolve({ok: status === 200, status, json: async () => data})});
  });
  const last = () => queue.at(-1);
  const add = view.map.add;
  const previousRAF = global.requestAnimationFrame;
  global.requestAnimationFrame = fn => fn();
  let pins;
  view.map.add = l => { pins = l; };
  const remove = view.map.remove;
  view.map.remove = l => { assert.equal(l, pins); };
  const live = process.argv.includes('--local-api');
  const mock = request_id => {
    const feature = id => ({id, properties: {kind: id === 'scope' ? 'boundary' : 'building'},
      geometry: {type: 'Polygon', coordinates: [[a, b, [a[0], b[1]], a]]}});
    const limits = {warning_from: 100, high_from: 200};
    const reading = (value, rank, level) => ({value, rank, level, threshold: level === 'high' ? 200 : 100,
      reason: 'Daily threshold check.'});
    return {request_id, run_id: 'fixture', day_local: '2026-12-15', area_m2: 80, clipped: false,
      energy_limits: limits, co2_limits: limits, buildings: [
        {building_id: 'B137', marker: a, grid_kwh_day: 40, renewable_percent: 95, grid_kg_co2_per_kwh: 0.5,
          energy: reading(800, 1, 'high'), co2: reading(20, 2, 'normal')},
        {building_id: 'B002', marker: b, grid_kwh_day: 180, renewable_percent: 0, grid_kg_co2_per_kwh: 0.5,
          energy: reading(180, 2, 'warning'), co2: reading(90, 1, 'normal')}],
      geojson: {type: 'FeatureCollection', features: ['scope', 'B137', 'B002'].map(feature)}};
  };
  try {
    panel.setArea(true);
    for (const p of [a, b, [a[0], b[1]]]) panel.addPoint(p);
    panel.setEnergy(true);
    const stale = panel.scan();
    const old = last();
    assert.equal(old.body.selection.scope, 'polygon');
    panel.setArea(false);
    assert.ok(old.signal.aborted);
    const active = panel.scan();
    assert.deepEqual(last().body.selection, {scope: 'whole_site'});
    const data = live ? postLocal('/discover/energy', [last().body])[0] : mock(last().body.request_id);
    last().send(data);
    await active;
    old.send({}, 503);
    await stale;
    assert.equal(panel.error(), '');
    assert.equal(panel.energyResult(), data);
    const content = new results.EnergyResultsComponent();
    content.data.set(data);
    content.ngOnChanges();
    assert.equal(content.error(), '');
    assert.equal(pins.elevationInfo.mode, 'relative-to-scene');
    assert.equal(pins.items.length, data.buildings.length);
    assert.equal(layer.items.length, data.buildings.length + 1);
    assert.equal(getTarget().target[0].attributes.id, 'scope');
    const tower = data.buildings.find(row => row.building_id === 'B137');
    if (live) {
      assert.equal(data.buildings.length, 209);
      assert.deepEqual(content.counts(), {high: 27, warning: 38, normal: 144});
      assert.equal(tower.energy.rank, 22);
      assert.equal(tower.co2.rank, 14);
    }
    content.search('b137');
    assert.deepEqual(content.matches(), [tower]);
    content.focus(tower);
    const activeId = () => getTarget().target[0].attributes.id;
    assert.equal(activeId(), 'B137');
    assert.equal(pins.items.find(p => p.attributes.id === 'B137').symbol.style, 'diamond');
    content.changeMetric('co2');
    assert.equal(content.selected(), tower);
    assert.equal(activeId(), 'B137');
    if (live) assert.deepEqual(content.counts(), {high: 15, warning: 39, normal: 155});
    assert.equal(content.visible()[0].co2.rank, 1);
    content.filterBy('warning');
    assert.equal(content.selected(), null);
    assert.equal(layer.items.length, content.counts().warning + 1);
    assert.ok(content.visible().every(row => row.co2.level === 'warning'));
    content.changeMetric('energy');
    assert.equal(pins.items.length, content.counts().warning);
    const id = content.visible()[0].building_id;
    const item = pins.items.find(p => p.attributes.id === id);
    assert.equal(item.symbol.color, '#ffba45');
    view.hitTest = async (_, options) => {
      assert.deepEqual(options.include, [pins, layer]);
      return {results: [{type: 'graphic', graphic: {...item, layer: pins}}]};
    };
    click({stopPropagation() {}});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(content.selected().building_id, id);
    assert.equal(activeId(), id);
    content.focus(null);
    view.hitTest = async () => ({results: layer.items.map(g => ({type: 'graphic', graphic: {...g, layer}}))});
    click({stopPropagation() {}});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(content.selected().building_id, id);
    let delayed;
    view.hitTest = () => new Promise(resolve => {delayed = resolve;});
    click({stopPropagation() {}});
    content.focus(null);
    panel.setEnergy(false);
    assert.ok(pins.destroyed);
    assert.equal(layer.items.length, 0);
    assert.equal(panel.energyResult(), null);
    delayed({results: [{type: 'graphic', graphic: {...item, layer: pins}}]});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(content.selected(), null);
    panel.setEnergy(true);
    for (const corrupt of [
      d => d.geojson.features.pop(),
      d => { d.buildings[0].energy.rank = 999; },
      d => { d.buildings[0].co2.level = 'unknown'; },
      d => { d.buildings[0].marker = [900, 900]; },
    ]) {
      const pending = panel.scan();
      const bad = mock(last().body.request_id);
      corrupt(bad);
      last().send(bad);
      await pending;
      assert.match(panel.error(), /do not match/);
      assert.equal(panel.energyResult(), null);
    }
    const viewFor = (change) => ({metric: 'co2', level: 'all', top: null, building_id: null, ...change});
    const [byId, top, high] = live ? postLocal('/assistant',
      ['CO₂ for B137', 'Top 1 CO2', 'Show high electricity use'].map((question, i) =>
        ({question, request_id: 'daily-' + i}))).map(answer => answer.energy_view) :
      [viewFor({building_id: 'B137'}), viewFor({top: 1}), viewFor({metric: 'energy', level: 'high'})];
    const show = async initialView => {
      const lookup = panel.scan(false, 'all', initialView);
      assert.deepEqual(last().body.selection, {scope: 'whole_site'});
      last().send({...data, request_id: last().body.request_id});
      await lookup;
      content.data.set(panel.energyResult());
      content.ngOnChanges();
      assert.equal(content.error(), '');
    };
    await show(byId);
    assert.equal(content.metric(), 'co2');
    assert.equal(content.selected().building_id, 'B137');
    assert.equal(activeId(), 'B137');
    await show(top);
    assert.equal(content.selected(), null);
    assert.ok(content.visible().every(row => row.co2.rank === 1));
    assert.equal(pins.items.length, content.visible().length);
    content.filterBy('all');
    assert.equal(content.visible().length, data.buildings.length);
    await show(high);
    assert.equal(content.metric(), 'energy');
    assert.equal(content.filter(), 'high');
    assert.equal(pins.items.length, live ? 27 : 1);
    console.log('PASS B08.4 Ask AI to Discover, metric, ranking, alert level and building focus');
    const revoked = panel.scan();
    last().send({}, 503);
    await revoked;
    assert.match(panel.error(), /access/);
    panel.reset();
    assert.equal(panel.energyMode(), false);
    console.log('PASS B08.3 selection, energy and carbon ranks, filters, both map picks, late hits, reset and errors');
  } finally {
    view.map.remove = remove;
    view.map.add = add;
    delete view.hitTest;
    if (previousRAF) global.requestAnimationFrame = previousRAF;
    else delete global.requestAnimationFrame;
  }
}

async function testTrees(overlay, layer, getTarget, click, view) {
  const signal = value => Object.assign(() => value, {set: next => { value = next; }});
  const api = load('tree-client', {'./insight-client': utils});
  let destroy;
  const {TreePlanningComponent} = load('tree-planning.component', {
    './tree-client': api,
    '@angular/core': {
      signal, computed: fn => fn, input: {required: () => () => overlay},
      Component: () => target => target, ChangeDetectionStrategy: {OnPush: 1},
      inject: () => ({onDestroy: fn => { destroy = fn; }}),
    },
  });
  const panel = new TreePlanningComponent();
  const requests = [];
  const last = () => requests.at(-1);
  const flush = () => new Promise(resolve => setImmediate(resolve));
  global.fetch = (url, options) => new Promise(resolve => {
    const body = JSON.parse(options.body);
    const endpoint = body.stamp ? '/trees/verify' : '/trees/optimize';
    assert.equal(url, 'http://127.0.0.1:8000' + endpoint);
    requests.push({body, endpoint, signal: options.signal,
      send: (data, status = 200) => resolve({ok: status === 200, status, json: async () => data})});
  });
  const live = process.argv.includes('--local-api');
  const fixture = request => {
    if (live) return postLocal(request.endpoint, [request.body])[0];
    const tree = {id: 'tree-1', geometry: {type: 'Point', coordinates: a},
      properties: {kind: 'tree', added_m2: 4, nearest_m: 7, segment: 'A'}};
    const shade = {id: 'tree-1-shade', properties: {kind: 'added_shade', target_id: tree.id},
      geometry: {type: 'Polygon', coordinates: [[a, b, [106.629, 10.855], a]]}};
    return {
      request_id: request.body.request_id, status: 'compared', instant: '2030-06-01T12:00:00+07:00',
      stamp: 'x', run_id: 'run', requested: 1, before_m2: 10, best_methods: Object.keys(api.methods),
      layouts: Object.keys(api.methods).map(method => ({method, placed: 1, ids: [tree.id], added_m2: 4, after_m2: 14})),
      geojson: {type: 'FeatureCollection', features: [tree, shade]},
    };
  };
  const verify = async (promise, real = false) => {
    const check = last();
    assert.equal(check.endpoint, '/trees/verify');
    check.send(real && live ? postLocal(check.endpoint, [check.body])[0] : check.body);
    await promise;
    assert.equal(panel.error(), '');
  };
  const stale = panel.compare();
  const old = last();
  assert.match(old.body.question, /50 trees/);
  panel.clear();
  panel.count.set(live ? '30' : '1');
  const next = panel.compare();
  assert.ok(old.signal.aborted);
  const data = fixture(last());
  last().send(data);
  await next;
  old.send({request_id: old.body.request_id, status: 'data_gap', message: 'old'});
  await stale;
  assert.equal(panel.error(), '');
  assert.equal(panel.result(), data);
  assert.equal(panel.active().method, 'branch_and_bound');
  assert.equal(panel.sites().length, live ? 30 : 1);
  function checkMap(row) {
    const points = layer.items.filter(g => g.geometry.x != null);
    const patches = layer.items.filter(g => g.geometry.rings);
    assert.deepEqual(points.map(g => g.attributes.id).sort(), [...row.ids].sort());
    assert.ok(patches.length && patches.every(g => row.ids.includes(g.attributes.treeId)));
    assert.ok(patches.every(g => g.symbol.color[3] === 0.66));
    assert.equal(getTarget().target.length, layer.items.length);
  }
  checkMap(panel.active());
  const random = data.layouts.find(l => l.method === 'random');
  await verify(panel.select(random), true);
  checkMap(random);
  const site = panel.sites().find(s => s.properties.added_m2 > 0);
  await verify(panel.select(random, site.id));
  assert.equal(panel.site().id, site.id);
  assert.equal(getTarget().target.attributes.id, site.id);
  assert.equal(getTarget().target.symbol.color, '#ffcd57');
  assert.equal(layer.items.find(g => g.attributes.id === site.id + '-shade').symbol.outline.color, '#ffcd57');
  await verify(panel.select(random));
  function hit() {
    const shade = layer.items.find(g => g.attributes.id === site.id + '-shade');
    view.hitTest = async (event, options) => {
      assert.equal(options.include, layer);
      return {results: [{type: 'graphic', graphic: {...shade, layer}}]};
    };
    click({stopPropagation() {}});
  }
  hit();
  await flush();
  assert.equal(last().endpoint, '/trees/verify');
  last().send(last().body);
  await flush();
  assert.equal(panel.selected(), site.id);
  const denied = panel.select(random);
  last().send({}, 409);
  await denied;
  assert.match(panel.error(), /access changed/);
  assert.equal(panel.result(), null);
  assert.equal(layer.items.length, 0);
  const corrupt = panel.compare();
  const wrong = structuredClone(data);
  wrong.request_id = last().body.request_id;
  wrong.geojson.features = [];
  last().send(wrong);
  await corrupt;
  assert.match(panel.error(), /Missing tree/);
  assert.equal(layer.items.length, 0);
  panel.reset();
  assert.equal(panel.count(), '50');
  const another = panel.compare();
  const current = live ? fixture(last()) : {...data, request_id: last().body.request_id};
  last().send(current);
  await another;
  assert.equal(panel.sites().length, live ? 50 : 1);
  if (live) {
    assert.equal(current.solver_status, 'optimal');
    assert.ok(Math.abs(panel.active().added_m2 - 799.6692) < 0.001);
    assert.equal(data.eligible, current.eligible);
    assert.notEqual(data.run_id, current.run_id);
  }
  const countBeforePick = requests.length;
  const hitItem = layer.items.at(-1);
  let finishHit;
  view.hitTest = () => new Promise(resolve => { finishHit = resolve; });
  click({stopPropagation() {}});
  const prior = panel.select(panel.active(), panel.sites()[0].id);
  const request = last();
  panel.reset();
  request.send(request.body);
  finishHit({results: [{type: 'graphic', graphic: {...hitItem, layer}}]});
  await prior;
  await flush();
  assert.equal(requests.length, countBeforePick + 1);
  assert.ok(request.signal.aborted);
  assert.equal(layer.items.length, 0);
  panel.custom.set(true);
  const question = panel.compare();
  last().send({request_id: last().body.request_id, status: 'needs_input', field: 'task', message: 'Which task?'});
  await question;
  panel.answer.set('Find new locations');
  const follow = panel.compare();
  assert.deepEqual(last().body.answers, [{field: 'task', answer: 'Find new locations'}]);
  last().send({request_id: last().body.request_id, status: 'data_gap', message: 'Missing data'});
  await follow;
  assert.equal(panel.notice().status, 'data_gap');
  assert.equal(panel.result(), null);
  panel.reset();
  const pending = panel.compare();
  const close = last();
  destroy();
  close.send({...data, request_id: close.body.request_id});
  await pending;
  assert.ok(close.signal.aborted);
  assert.equal(layer.items.length, 0);
  console.log('PASS B07.6 comparison, count, map picks, shade, clarification, stale results, revocation and close');
}

async function testMap() {
  class Item {
    constructor(props) { this.items = []; Object.assign(this, props); }
    removeAll() { this.items = []; }
    addMany(items) { this.items.push(...items); }
    destroy() { this.destroyed = true; }
  }
  const imports = {'./insight-client': utils};
  for (const name of ['Graphic', 'layers/GraphicsLayer', 'geometry/Point', 'geometry/Polyline',
                      'geometry/Polygon', 'geometry/SpatialReference']) {
    imports['@arcgis/core/' + name + '.js'] = {default: Item};
  }
  const {attachInsights} = load('insight-map', imports);
  let layer, click, picked, removed, target;
  const view = {
    spatialReference: {isWGS84: true},
    map: {add(l) { layer = l; }, remove(l) { assert.equal(l, layer); removed = true; }},
    on(type, fn) { assert.equal(type, 'click'); click = fn; return {remove() {click = null;}}; },
    async goTo(value) { target = value; },
  };
  const overlay = await attachInsights(view, p => {picked = p;});
  click({stopPropagation() {}, mapPoint: {type: 'point', longitude: a[0], latitude: a[1]}});
  assert.deepEqual(picked, a);
  overlay.mark(a);
  assert.equal(layer.items.length, 1);
  const rings = [[[0,0],[1,0],[0,1],[0,0]]];
  assert.deepEqual(utils.arcgisRings({type: 'MultiPolygon', coordinates: [rings, rings]}),
    [[...rings[0]].reverse(), [...rings[0]].reverse()]);
  assert.deepEqual(rings[0][1], [1,0]);

  if (process.argv.includes('--local-api')) {
    const points = [a, b, [106.62847910043811, 10.853505609515643], [106.62876, 10.85412]];
    const results = responses(points);
    for (const [i, result] of results.entries()) {
      assert.equal(result.status, 'evaluated');
      overlay.show(result, null, true);
      assert.equal(layer.items.length, result.geojson.features.length);
      assert.equal(target.target.attributes.id, 'proposal');
      assert.deepEqual([target.target.geometry.x, target.target.geometry.y], points[i]);
      const ids = result.checks.utility_2d.feature_ids;
      overlay.show(result, 'utility_2d', true);
      assert.deepEqual(layer.items.map(g => g.attributes.id).sort(), [...ids, 'proposal'].sort());
      assert.ok(layer.items.some(g => g.geometry.rings));
      assert.ok(layer.items.some(g => g.geometry.paths));
      assert.equal(result.checks.clearance_3d.status, 'unknown');
      console.log('B03 point', i + 1, result.checks.utility_2d.status, result.checks.utility_2d.nearest_m);
    }
    assert.equal(results[0].checks.utility_2d.status, 'fail');
    assert.equal(results[1].checks.utility_2d.status, 'pass');
    assert.equal(results[2].checks.building_2d.status, 'fail');
    assert.ok(Math.abs(results[0].checks.utility_2d.nearest_m - 0.012475) < 1e-6);
    assert.ok(Math.abs(results[1].checks.utility_2d.nearest_m - 3.440434) < 1e-6);
    const missing = structuredClone(results[0]);
    missing.checks.utility_2d = {status: 'unknown', nearest_m: null, feature_ids: []};
    missing.geojson.features = missing.geojson.features.filter(f => f.properties.check !== 'utility_2d');
    overlay.show(missing, null);
    assert.ok(!layer.items.some(g => g.attributes.id.includes('DEMO-S')));
    console.log('PASS B03 GeoJSON, arbitrary point, evidence filtering, missing layer');
    const [original] = responses([a], 'Find a better spot nearby.');
    const alternative = original.comparison.candidate;
    assert.equal(original.comparison.status, 'found');
    assert.equal(original.checks.utility_2d.status, 'fail');
    assert.equal(alternative.checks.utility_2d.status, 'pass');
    assert.equal(alternative.checks.clearance_3d.status, 'unknown');
    assert.ok(original.explanation.includes('0.012 m'));
    for (const [active, other] of [[alternative, original], [original, alternative]]) {
      overlay.show(active, null, true, other);
      const find = id => layer.items.find(item => item.attributes.id === id);
      const current = utils.proposalPoint(active);
      const peer = utils.proposalPoint(other);
      assert.deepEqual(find('shift').geometry.paths, [[current, peer]]);
      assert.deepEqual([find('other').geometry.x, find('other').geometry.y], peer);
      assert.deepEqual([target.target.geometry.x, target.target.geometry.y], current);
      assert.equal(find('other').symbol.style, 'diamond');
      assert.equal(new Set(layer.items.map(g => g.attributes.id)).size, layer.items.length);
    }
    overlay.show(results[0], null);
    assert.ok(!layer.items.some(g => ['other', 'shift'].includes(g.attributes.id)));
    console.log('PASS B05 decision, two-way selection, comparison geometry and cleanup');
  }
  try {
    await testDiscovery(overlay, layer, () => target, view);
  } finally {
    delete global.ResizeObserver;
    delete view.container;
  }
  await testEnergy(overlay, layer, () => target, click, view);
  await testTrees(overlay, layer, () => target, click, view);
  overlay.mark(null);
  assert.equal(layer.items.length, 0);
  overlay.destroy();
  assert.ok(removed && layer.destroyed && click === null);
  console.log('PASS map adapter with lightweight SceneView stand-in and cleanup');
}

testClient().then(testAssistant).then(testMap).catch(error => { console.error(error); process.exitCode = 1; });
