// Isolated local Chromium session for visual acceptance. No Portal or user profile.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {execFileSync, spawn} = require('node:child_process');
const {once} = require('node:events');
const {setTimeout: sleep} = require('node:timers/promises');
const {ai, modules} = require('./build.cjs');

const python = path.join(ai, '.venv/bin/python');
const base = 'http://127.0.0.1:4200';
const types = {js:'text/javascript',css:'text/css',html:'text/html',json:'application/json',
  woff2:'font/woff2',woff:'font/woff',wasm:'application/wasm',png:'image/png',svg:'image/svg+xml'};

function localServer(dir) {
  const context = execFileSync(python, ['-B', '-m', 'experiments.tree_browser_context'], {
    cwd: ai, maxBuffer: 6 * 1024 * 1024,
  });
  const roots = [['/assets/',path.join(modules,'@arcgis/core/assets')],
    ['/fonts/',path.join(modules,'@fontsource/plus-jakarta-sans')], ['/',path.join(dir,'www')]];
  return http.createServer((req,res) => {
    if (req.method !== 'GET' || req.headers.host !== '127.0.0.1:4200') return res.writeHead(403).end();
    const url = new URL(req.url,base).pathname;
    if (url === '/context.json') {
      return res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'}).end(context);
    }
    const [prefix,root] = roots.find(([s]) => url.startsWith(s));
    const file = path.resolve(root, url.slice(prefix.length) || 'index.html');
    if (!file.startsWith(root+path.sep) || !fs.statSync(file,{throwIfNoEntry:false})?.isFile()) {
      if (!url.endsWith('ico')) console.log('Missing local resource',url.slice(0,120));
      return res.writeHead(404).end();
    }
    res.writeHead(200,{'Content-Type':types[path.extname(file).slice(1)] || 'application/octet-stream'});
    fs.createReadStream(file).pipe(res);
  });
}

async function browserPage(browser) {
  const endpoint = await new Promise((resolve,reject) => {
    const timeout = setTimeout(() => reject(Error('Chromium start timed out')),15000);
    browser.stderr.on('data',chunk => {
      const match = chunk.toString().match(/DevTools listening on ws:\/\/127.0.0.1:(\d+)/);
      if (match) {clearTimeout(timeout); resolve('http://127.0.0.1:'+match[1]);}
    });
  });
  const pages = await (await fetch(endpoint+'/json/list')).json();
  const socket = new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
  await once(socket,'open');
  const pending = new Map();
  let index = 0;
  function send(method,params={}) {
    return new Promise((resolve,reject)=>{
      const id = ++index;
      pending.set(id,{resolve,reject});
      socket.send(JSON.stringify({id,method,params}));
    });
  }
  socket.onmessage = event => {
    const {id,method,params,result,error} = JSON.parse(event.data);
    if (method === 'Runtime.exceptionThrown') console.log('Page exception',params.exceptionDetails.exception?.description?.slice(0,500));
    if (method === 'Runtime.consoleAPICalled' && params.type === 'error') {
      console.log('Page error', params.args.map(a=>a.value || a.description).join(' ').slice(0,300));
    }
    if (!pending.has(id)) return;
    const call = pending.get(id);
    pending.delete(id);
    if (error) call.reject(Error(error.message));
    else call.resolve(result);
  };
  socket.onclose = () => {for(const call of pending.values()) call.reject(Error('Page closed'));};
  async function evaluate(expression) {
    const output = await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if (output.exceptionDetails) throw Error(output.exceptionDetails.exception?.description || expression);
    return output.result.value;
  }
  async function wait(expression, timeout=30000) {
    const until = Date.now()+timeout;
    while (Date.now()<until) {
      if (await evaluate(expression)) return;
      const error = await evaluate('document.body?.dataset.failure');
      if (error) throw Error(error);
      await sleep(180);
    }
    throw Error('Timed out: '+expression);
  }
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Network.enable');
  await send('Network.setBlockedURLs',{urls:['https://*']});
  await send('Emulation.setDeviceMetricsOverride',{width:1180,height:820,deviceScaleFactor:1,mobile:false});
  await send('Page.navigate',{url:base});
  return {send,evaluate,wait};
}

async function run(dir, out, check) {
  const server = localServer(dir);
  server.listen(4200,'127.0.0.1');
  await once(server,'listening');
  const api = spawn(python,['-B','-m','uvicorn','geospatial_ai.api.app:app','--host','127.0.0.1',
    '--port','8000','--no-access-log'],{cwd:ai,stdio:['ignore','ignore','pipe']});
  let browser, page;
  const profile = fs.mkdtempSync(path.join(dir,'profile-'));
  const stop = () => {browser?.kill();api.kill();server.close();};
  const limit = setTimeout(stop,180000);
  process.once('SIGINT',stop);
  process.once('SIGTERM',stop);
  try {
    await new Promise((resolve,reject)=>{
      const timeout = setTimeout(()=>reject(Error('API startup timed out')),15000);
      api.stderr.on('data',s=>{if (s.includes('Uvicorn running')) {clearTimeout(timeout);resolve();}});
      api.once('exit',()=>{clearTimeout(timeout);reject(Error('Local API could not start on port 8000'));});
    });
    browser = spawn('chromium',['--headless','--no-first-run','--disable-background-networking',
      '--use-gl=angle','--use-angle=swiftshader',
      '--disable-sync','--disable-extensions','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
      '--user-data-dir='+profile,'--remote-debugging-port=0','--window-size=1180,820','about:blank'],
      {stdio:['ignore','ignore','pipe']});
    page = await browserPage(browser);
    const screenshot = async name => {
      const {data} = await page.send('Page.captureScreenshot',{format:'png'});
      fs.writeFileSync(path.join(out,name+'.png'),Buffer.from(data,'base64'));
      console.log('Captured',name);
    };
    try {await check({...page,screenshot});}
    catch (e) {
      await screenshot('failure').catch(()=>{});
      console.log(await page.evaluate('document.body.innerText.slice(-600)').catch(()=>'Page closed'));
      throw e;
    }
  } finally {
    clearTimeout(limit);
    server.closeAllConnections();
    server.close();
    api.kill();
    if (browser && browser.exitCode === null) {
      const done = once(browser,'exit');
      if (page) await page.send('Browser.close').catch(()=>{});
      else browser.kill();
      await Promise.race([done,sleep(2500)]);
      if (browser.exitCode===null) browser.kill();
    }
    fs.rmSync(profile,{force:true,recursive:true});
    process.off('SIGINT',stop);
    process.off('SIGTERM',stop);
  }
}
module.exports = {run};
