const assert = require('node:assert/strict');
const {setTimeout: sleep} = require('node:timers/promises');

module.exports = async function accept({send,evaluate,wait,screenshot}) {
  const button = text => evaluate(`[...document.querySelectorAll('button')].find(b=>b.innerText.trim()===${JSON.stringify(text)}).click();true`);
  const until = selector => wait(`!!document.querySelector(${JSON.stringify(selector)})`);
  const settled = async () => {
    await sleep(500);
    await wait('sceneView.stationary && !sceneView.updating && !sceneView.animation',18000);
    await sleep(450);
  };
  await until('app-spatial-insights');
  await button('Trees');
  await until('app-tree-planning');
  await evaluate(`window.layer=()=>sceneView.map.findLayerById('spatial-insights');
    window.textOf=s=>document.querySelector(s)?.innerText;
    window.panel=()=>document.querySelector('app-tree-planning');
    window.change=(selector,value,event='input')=>{
      const input=panel().querySelector(selector);
      input.value=value;
      input.dispatchEvent(new Event(event,{bubbles:true}));
    };
    window.graphics=()=>layer().graphics.toArray();
    window.dots=()=>graphics().filter(g=>g.geometry.type==='point');
    true`);
  const compare = async (n,gain) => {
    await button('Compare plans');
    await wait("panel().querySelector('.plan[aria-pressed=true]') && dots().length==="+n,35000);
    await settled();
    assert.ok((await evaluate("textOf('.plan[aria-pressed=true]')")).includes(gain));
    const info=await evaluate(`({n:dots().length, patches:graphics().length-dots().length, scale:sceneView.scale,
      summary:textOf('.summary'), values:textOf('.plans'), footer:textOf('app-tree-planning footer')})`);
    assert.ok(info.patches && info.footer.includes('Simulated') && info.footer.includes('on site'));
    const sources = await evaluate("Array.from(panel().querySelectorAll('details code'),el=>el.textContent)");
    assert.equal(sources.length,8);
    assert.ok(sources.every(version=>/^[a-f0-9]{10}$/.test(version)));
    console.log('Input versions',sources.join(' '));
    console.log(info);
  };
  const visible = async () => {
    const summary = await evaluate(`(()=>{
      const panel = document.querySelector('aside').getBoundingClientRect();
      const coords = dots().map(g => sceneView.toScreen(g.geometry));
      const inView = p => p && p.x>0 && p.y>0 && p.x<innerWidth && p.y<innerHeight;
      const hidden = p => !inView(p) || (p.x>=panel.left && p.x<=panel.right && p.y>=panel.top && p.y<=panel.bottom);
      return {hidden:coords.filter(hidden).length, padding:sceneView.padding,
        panelOverflow:document.querySelector('.content').scrollWidth-document.querySelector('.content').clientWidth};
    })()`);
    console.log('Visibility',summary);
    assert.equal(summary.panelOverflow,0);
    assert.equal(summary.hidden,0);
  };
  const pick = async (x,y) => {
    await send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y});
    await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});
    await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});
  };
  const plan = async (index, gain) => {
    await evaluate(`panel().querySelectorAll('.plan')[${index}].click()`);
    await wait(`panel().querySelectorAll('.plan')[${index}].getAttribute('aria-pressed')==='true'`);
    await settled();
    assert.ok((await evaluate("textOf('.plan[aria-pressed=true]')")).includes(gain));
  };
  const submit = async (value, next) => {
    await evaluate(`change('.notice + label input', ${JSON.stringify(value)});panel().querySelector('.primary').click()`);
    await wait(`textOf('.notice')!==${JSON.stringify(next)} && !panel().querySelector('.primary').disabled`);
  };
  await compare(50,'799.67');
  await screenshot('overview');
  await visible();
  await evaluate("change('select',dots()[0].attributes.id,'change')");
  await until('app-tree-planning .detail');
  await settled();
  await screenshot('selected');
  console.log('Selected',await evaluate("textOf('app-tree-planning .detail')"));
  const first = await evaluate("panel().querySelector('select').value");
  // Find a second visible marker and a patch outside its marker, then send real pointer events.
  const target = await evaluate(`(()=>{
    for(const g of dots()){
      const p=sceneView.toScreen(g.geometry);
      if(!p || g.attributes.id===panel().querySelector('select').value ||
         p.x<470 || p.y<40 || p.x>innerWidth-45 || p.y>innerHeight-45) continue;
      const shape=graphics().find(h=>h.attributes.id===g.attributes.id+'-shade');
      if(!shape) continue;
      const q=sceneView.toScreen(shape.geometry.centroid);
      if(q && Math.hypot(p.x-q.x,p.y-q.y)>12) return {id:g.attributes.id,x:p.x,y:p.y,sx:q.x,sy:q.y};
    }
  })()`);
  assert.ok(target,'Expected a second nearby tree with visible shade');
  await pick(target.sx,target.sy);
  await wait(`panel().querySelector('select').value==='${target.id}'`,6000);
  await settled();
  const back = await evaluate(`(()=>{const p=sceneView.toScreen(dots().find(g=>g.attributes.id==='${first}').geometry);return [p.x,p.y]})()`);
  await pick(...back);
  await wait(`panel().querySelector('select').value==='${first}'`,6000);
  await settled();
  console.log('PASS marker and polygon picking');
  await button('Show all');
  await wait("!panel().querySelector('.detail')");
  await settled();
  await plan(0,'415.01');
  await screenshot('random');
  await visible();
  await plan(1,'799.67');
  await plan(2,'799.67');
  await evaluate("change('input[type=number]','30')");
  await wait("graphics().length===0");
  await compare(30,'493.48');
  await visible();
  await screenshot('thirty');
  await evaluate("change('input[type=number]','50');change('input[type=time]','15:00')");
  await compare(50,'655.502');
  assert.ok((await evaluate("textOf('.plans')")).includes('655.499'));
  await visible();
  await screenshot('afternoon');
  await evaluate("panel().querySelector('summary').click();panel().querySelector('details').scrollIntoView({block:'end'})");
  await sleep(300);
  assert.equal(await evaluate("panel().querySelectorAll('details code').length"),8);
  await screenshot('sources');
  await send('Emulation.setDeviceMetricsOverride',{width:540,height:810,deviceScaleFactor:1,mobile:false});
  await sleep(600);
  await plan(0,'202.39');
  await settled();
  await screenshot('narrow');
  await visible();
  await button('Reset');
  await wait('graphics().length===0 && sceneView.padding.left===0 && sceneView.padding.bottom===0');
  await button('Ask a question');
  await until('textarea');
  await button('Compare plans');
  await until('.notice');
  for (const answer of ['Find new locations','Shaded person-minutes','11:00 to 14:00 on 2030-06-01']) {
    await submit(answer,await evaluate("textOf('.notice')"));
  }
  assert.match(await evaluate("textOf('.notice')"),/pedestrian counts/);
  assert.equal(await evaluate('graphics().length'),0);
  await screenshot('missing-data');
  await button('Reset');
  await button('Compare plans');
  await button('Discover');
  await until('app-area-discovery');
  await sleep(3200);
  assert.equal(await evaluate('graphics().length'),0);
  await evaluate("document.querySelector('[aria-label=\"Close Spatial Insights\"]').click()");
  await wait("!layer() && !document.querySelector('app-spatial-insights')");
  console.log('PASS methods, count, time, sources, narrow viewport, data gap, reset, switch and close');
};
