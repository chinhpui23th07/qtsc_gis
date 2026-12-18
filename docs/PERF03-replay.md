# PERF03 · Tái lập kiểm thử CPU, bộ nhớ và dữ liệu về muộn

Từ thư mục gốc của bản feature-update, dùng Node 22.23.3, TypeScript 5.9.3 và Three.js r187 trong bản main kế bên. Đối chiếu [báo cáo](PERF03.md), [45 mẫu CPU](PERF03-cpu.csv) và [6 mốc bộ nhớ](PERF03-memory.csv). Không cần mở web, Blender, Portal hoặc dịch vụ GIS.

Ba chế độ chạy tuần tự bằng tiến trình riêng với giới hạn vùng nhớ old space của V8 là 256 MiB. Nếu muốn chạy một phần, chỉ giữ tên chế độ đó trong vòng for. Khối lệnh in ra terminal, không ghi tệp. Khi tái lập, kiểm tra cả ba nhóm đều xuất kết quả và không có lỗi. Không dùng thời gian hay số byte tuyệt đối làm ngưỡng đạt.

- **cpu** in 5 lượt sau khởi động cho mỗi trường hợp. `points` đếm lần dựng Point giả, `cross_angle_checks` đếm lần so sánh góc, `render_requests` đếm yêu cầu vẽ của overlay. Xe dùng ký hiệu ArcGIS nên cột này của xe bằng 0. `pending` đếm callback RAF đang chờ. Mốc gốc là cùng lịch giả không gắn dịch vụ.
- **memory** in các mốc sau thu gom rác. `weak_targets` và `created` là số tích lũy. `alive` đếm đối tượng còn truy cập qua WeakRef. `disposed` đếm sự kiện dispose của tài nguyên thử. GC có thể khác giữa các lần chạy.
- **delays** cố ý giữ phản hồi. Các assert trong phần này dùng để tái hiện hành vi trước khi sửa, bao gồm sai lệch. Sau khi sửa, đối chiếu tiêu chí trong báo cáo và cập nhật kỳ vọng.
- Dùng mã TypeScript của dịch vụ và dữ liệu tuyến cục bộ. Giả lập SDK bản đồ, giao diện, phân lớp và bộ hẹn khung hình. Đọc riêng dữ liệu biến đổi hoạt ảnh của lửa, kiểm tra SHA-256 với PERF01. Tạo các node và kênh Three.js trong bộ nhớ. Không tạo WebGL context. Dùng hai mesh thử dùng chung tài nguyên cho ca giải phóng. Không ghi tọa độ, khóa hoặc dữ liệu gốc vào kết quả.

```bash
export NODE_PATH="$(realpath ../qtsc_gis_digitaltwin-main/node_modules)"
for mode in cpu memory delays; do
  node --expose-gc --max-old-space-size=256 - "$mode" <<'JS' || break
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url'), crypto=require('node:crypto');
const noop=()=>{}, sig=x=>Object.assign(()=>x,{set:v=>{x=v}});
const settle=()=>new Promise(resolve=>setImmediate(resolve));
let clock=0,next=0,frames=new Map(),draw=0,hit=0,points=0,checks=0,resources=0,releases=0,stopNodes=0;
const raf=cb=>{frames.set(++next,cb);return next}, cancel=id=>frames.delete(id);
const win={requestAnimationFrame:raf,cancelAnimationFrame:cancel};
const doc={hidden:false,baseURI:'file:///public/',createElement:()=>({style:{},setAttribute:noop,addEventListener:noop,remove:noop})};
const layers=new Set();
const scene={add:x=>layers.add(x),remove:x=>layers.delete(x)};
const building={visible:true,type:'scene',id:'buildings'};
const view={map:{layers:{toArray:()=>[building]}},width:640,height:480,container:{appendChild:noop},
  camera:{position:{longitude:0,latitude:0,z:50},heading:0,tilt:0},toScreen:()=>({x:30,y:30}),
  hitTest:async()=>{hit++;return {results:[]}}};
const app={getScene:()=>scene,getView:()=>view,runOutsideAngular:fn=>fn()};
class Shape{constructor(p){Object.assign(this,p)}}
class Point extends Shape{constructor(p){super(p);points++}}
class Layer extends Shape{
  items=new Set();
  addMany(xs){for(const x of xs)this.items.add(x)}
  removeMany(xs){for(const x of xs)this.items.delete(x)}
  removeAll(){this.items.clear()} destroy(){this.removeAll()}
}
let modelLoad;
class Loader{setMeshoptDecoder(){}setKTX2Loader(){}setWorkerLimit(){}dispose(){}loadAsync(){return modelLoad()}}
const modules={
  '@angular/core':{signal:sig,computed:x=>x,inject:()=>app,Injectable:()=>x=>x},
  '@arcgis/core/geometry/Point.js':{default:Point},
  '@arcgis/core/Graphic.js':{default:Shape},
  '@arcgis/core/layers/GraphicsLayer.js':{default:Layer},
  'three/addons/loaders/GLTFLoader.js':{GLTFLoader:Loader},
  'three/addons/loaders/KTX2Loader.js':{KTX2Loader:Loader}
};
let routeFetch=async name=>{
  assert(/^pedestrians\/routes\/route-\d+\.geojson$/.test(name));
  return {ok:true,json:async()=>JSON.parse(fs.readFileSync('public/'+name))};
};
function load(name){
  const src=fs.readFileSync('src/app/'+name+'.ts','utf8');
  const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,
    target:ts.ScriptTarget.ES2022,experimentalDecorators:true}}).outputText;
  const exp={};
  new Function('exports','require','window','document','requestAnimationFrame','cancelAnimationFrame',
    'performance','fetch','console',js)(exp,k=>modules[k]||{},win,doc,raf,cancel,{now:()=>clock},
    name=>routeFetch(name),{...console,info:noop});
  return exp;
}
for(const path of ['core/simulation/frame-scheduler','core/geo/route-geometry.util',
 'features/traffic/config/traffic-vehicle.config','features/traffic/config/traffic-elevation.config',
 'features/camera-tour/utils/camera-tour-route.util','features/pedestrians/config/pedestrian-simulation.config']){
  modules['@'+path]=load(path);
}
const paths=modules['@features/camera-tour/utils/camera-tour-route.util']
  .parseCameraTourRoute(JSON.parse(fs.readFileSync('public/traffic/qtsc-vehicle-route.geojson')));
assert.equal(paths.length,7);
app.getPaths=()=>structuredClone(paths);app.loadRoute=async()=>{};
let Traffic,Ped,Walk,Fire,FireNode;
let three,clips,root,track=[];
function record(o){track.push(new WeakRef(o));return o}
function resource(x){
  resources++;x.addEventListener('dispose',()=>{releases++});return x;
}
function model(){
  const copy=root.clone(true);
  const tex=resource(new three.Texture()),material=resource(new three.MeshBasicMaterial({map:tex}));
  const mesh=new three.Mesh(resource(new three.BufferGeometry()),material);
  copy.add(mesh,mesh.clone());
  return {scene:copy,animations:clips};
}
async function init(){
  const url=pathToFileURL(require.resolve('three'));
  three=modules.three=await import(new URL('./three.module.js',url));
  assert.equal(three.REVISION,'187');
  ({TrafficSimulationService:Traffic}=load('features/traffic/services/traffic-simulation.service'));
  ({PedestrianSimulationService:Ped}=load('features/pedestrians/services/pedestrian-simulation.service'));
  ({PedestrianWalkOverlay:Walk}=load('features/pedestrians/services/pedestrian-walk-overlay'));
const flood='features/scenarios/flood/services/';
  ({AnimatedFireSmokeOverlayService:Fire}=load(flood+'animated-fire-smoke-overlay.service'));
  ({FireRenderNode:FireNode}=load(flood+'fire-render-node'));

  const raw=fs.readFileSync('public/models/effects/Fire_Smoke.glb');
  const hash=crypto.createHash('sha256').update(raw).digest('hex');
  assert(fs.readFileSync('docs/PERF01-assets.csv','utf8').includes(hash));
  const n=raw.readUInt32LE(12),g=JSON.parse(raw.subarray(20,20+n));
  const data=raw.subarray(28+n);
  const read=id=>{
    const a=g.accessors[id],v=g.bufferViews[a.bufferView],w={SCALAR:1,VEC3:3,VEC4:4}[a.type];
    assert(w && a.componentType===5126 && !a.sparse && !v.byteStride && v.buffer===0);
    const start=(v.byteOffset||0)+(a.byteOffset||0);
    assert(start+a.count*w*4<=data.length);
    return new Float32Array(data.buffer,data.byteOffset+start,a.count*w);
  };
  root=new three.Group();
  const nodes=g.nodes.map((a,i)=>{
    const o=new three.Object3D();o.name='node_'+i;
    if(a.scale)o.scale.fromArray(a.scale);
    if(a.rotation)o.quaternion.fromArray(a.rotation);
    if(a.translation)o.position.fromArray(a.translation);
    return o;
  });
  g.nodes.forEach((a,i)=>{for(const k of a.children||[])nodes[i].add(nodes[k])});
  for(const k of g.scenes[g.scene??0].nodes)root.add(nodes[k]);
  clips=g.animations.map(a=>new three.AnimationClip(a.name,-1,a.channels.map(c=>{
    const param=a.samplers[c.sampler],p=c.target.path;
    const prop={scale:'scale',translation:'position',rotation:'quaternion'}[p];
    assert(prop && ['LINEAR','STEP'].includes(param.interpolation||'LINEAR'));
    const Track=p==='rotation'?three.QuaternionKeyframeTrack:three.VectorKeyframeTrack;
    return new Track('node_'+c.target.node+'.'+prop,read(param.input),read(param.output),
      param.interpolation==='STEP'?three.InterpolateDiscrete:three.InterpolateLinear);
  })));
  assert.equal(clips.reduce((s,x)=>s+x.tracks.length,0),1071);
  console.log('VERSIONS',process.version,ts.version,three.REVISION,clips.map(x=>[x.name,x.duration,x.tracks.length]));
  modules['./fire-render-node']={FireRenderNode:{create:()=>Object.assign(Object.create(FireNode.prototype),{
    failedFrames:0,occlusionEpoch:0,scene:new three.Group(),setPlacement:noop,strength:new three.Group(),
    node:{requestRender:()=>draw++,destroy:()=>stopNodes++},
    isolatedRenderer:{dispose:noop,forceContextLoss:noop},isolatedCanvas:{remove:noop}
  })}};
  modelLoad=async()=>model();
}
async function steps(n){
  for(let i=0;i<n;i++){
    clock+=1000/60;
    for(const [id,f] of [...frames])if(frames.delete(id))f(clock);
    await Promise.resolve();await Promise.resolve();await Promise.resolve();await Promise.resolve();
  }
  await settle();
}
async function cars(n){
  const t=new Traffic();t.vehicleCount.set(n);
  await t.start();assert.equal(t.status(),'running',t.errorMessage());assert.equal(t.vehicles.length,n);
  const orig=t.headingDifference.bind(t);
  t.headingDifference=(a,b)=>{checks++;return orig(a,b)};
  return t;
}
async function people(){
  const p=new Ped(),w=new Walk(view);
  w.node={requestRender:()=>draw++,destroy:noop};w.pointCtor=Point;
  w.lastRenderedMode='isolated';
  p.initializeWalkAnimations=async()=>{p.walkOverlay=w;for(const a of p.actors)w.renderedActorIds.add(a.id)};
  await p.initializeAndStart();assert.equal(p.actors.length,9,p.message());
  return p;
}
const place={longitude:0,latitude:0,widthMeters:2,heightMeters:3,depthMeters:2,roofHeightAboveGroundMeters:5,roofOffsetMeters:1};
async function flame(marker){
  const f=new Fire();
  await f.start(view,'memory',place,{showMarker:marker});
  assert(f.isActive());return f;
}
async function finish(list){
  const ended=Promise.all(list.map(f=>f.extinguish()));
  await steps(Math.ceil(clips.find(x=>x.name==='Fire_Extinguish').duration*60)+3);
  assert(list.every(f=>!f.resolveExtinguish && f.extinguishing));
  await ended;
}
async function bench(name,n=600){
  draw=hit=points=checks=0;
  const before=process.cpuUsage(),t=performance.now();
  await steps(n);
  const ms=performance.now()-t,dt=process.cpuUsage(before);
  return [name,n,((dt.user+dt.system)/1000).toFixed(3),ms.toFixed(3),points,checks,draw,hit,frames.size];
}
async function cpu(){
  const cases=['empty','car10','car30','walk','hidden','burn1','burn2','finished2','stopped'];
  console.log('round,case,ticks,cpu_ms,wall_ms,points,cross_angle_checks,render_requests,hit_tests,pending');
  for(let r=0;r<=5;r++){
    for(const name of r%2?cases:[...cases].reverse()){
      const fires=[];let t,p;
      if(name.startsWith('car'))t=await cars(+name.slice(3));
      if(['walk','hidden'].includes(name)){
        p=await people();if(name==='hidden')p.setVisible(false);
      }
      if(['burn1','burn2','finished2','stopped'].includes(name)){
        fires.push(await flame(true));
        if(name!=='burn1')fires.push(await flame(false));
        await steps(Math.ceil(clips.find(x=>x.name==='Fire_Ignition').duration*60)+3);
        assert(fires.every(f=>f.burningAction.isRunning()&&f.smokeAction.isRunning()));
        if(['finished2','stopped'].includes(name))await finish(fires);
        if(name==='stopped')fires.forEach(f=>f.stop());
      }
      await steps(60);
      const row=await bench(name);
      if(r)console.log([r,...row].join(','));
      if(fires.length)assert.equal(draw,name==='stopped'?0:fires.length*600);
      if(p){assert.equal(draw,300);assert(hit>0)}
      if(t)assert(checks>0 && points>0);
      t?.destroy();p?.destroy();fires.forEach(f=>f.stop());
      assert.equal(frames.size,0);assert.equal(layers.size,0);assert.equal(resources,releases);
    }
  }
}
function deferred(){
  let release;const promise=new Promise(resolve=>{release=resolve});
  return {promise,release};
}
async function collect(){
  for(let k=0;k<3;k++){await settle();global.gc()}
  await settle();
  return track.reduce((acc,w)=>acc+Number(w.deref()!==undefined),0);
}
async function cycle(k){
  const t=await cars(k%2?10:30),p=await people(),f=await flame(true);
  const w=p.walkOverlay;
  for(const x of [t.layer,p.layer,t.vehicles[0],p.actors[0],w,f.model,f.renderer,f.mixer])record(x);
  await steps(8);
  t.pause();p.setVisible(false);await steps(6);
  t.resume();p.setVisible(true);await steps(6);
  if(k%2){
    const done=f.extinguish();await steps(4);f.stop();await done;
  }
  f.stop();t.stop();p.destroy();t.destroy();
  assert.equal(frames.size,0);assert.equal(layers.size,0);
  assert(!f.model&&!f.renderer&&!f.mixer&&!w.people.size&&!w.templates.size);
  assert.equal(resources,releases);
}
async function memory(){
  for(let i=1;i<=6;i++)await cycle(i);
  await collect();track=[];resources=releases=stopNodes=0;
  console.log('cycles,heap_bytes,rss_bytes,array_buffers_bytes,weak_targets,alive,created,disposed,pending,layers');
  for(let j=0;j<=5;j++){
    if(j)for(let k=1;k<=10;k++)await cycle(k);
    const alive=await collect();
    const m=process.memoryUsage();
    console.log([j*10,m.heapUsed,m.rss,m.arrayBuffers,track.length,alive,resources,releases,frames.size,layers.size].join(','));
    assert.equal(stopNodes,j*10);
    assert.equal(track.length,80*j);assert.equal(resources,j*30);
  }
}
async function delays(){
  const t=new Traffic(), gate=deferred(),oldLoad=app.loadRoute;
  app.loadRoute=()=>gate.promise;
  const starting=t.start();t.stop();
  assert.equal(t.routes.length,0);
  gate.release();await starting;
  console.log('traffic-stop-late',t.status(),t.routes.length,t.vehicles.length,frames.size);
  assert.equal(t.routes.length,7);assert.equal(t.vehicles.length,0);
  t.destroy();app.loadRoute=oldLoad;
  const oldFetch=routeFetch,first=deferred(),p=new Ped();
  let reads=0,elevations=0;
  routeFetch=async name=>{if(++reads===1)await first.promise;return oldFetch(name)};
  const initPed=p.initializeAndStart();
  assert.equal(reads,1);p.destroy();
  view.map.ground={queryElevation:async()=>{elevations++;return {geometry:{z:0}}}};
  first.release();await initPed;
  console.log('ped-destroy-late',reads-1,elevations,p.actors.length,frames.size);
  assert.equal(reads,9);assert.equal(p.actors.length,0);
  routeFetch=oldFetch;delete view.map.ground;
  const f=new Fire();
  for(const oldLast of [false,true]){
    for(let run=1;run<=3;run++){
      const old=deferred(),fresh=deferred();
      let calls=0;
      view.map.ground={queryElevation:()=>++calls===1?old.promise:fresh.promise};
      const previous=f.start(view,'old',{...place,longitude:1});
      await settle();assert.equal(calls,1);f.stop();
      const ongoing=f.start(view,'new',place,{showMarker:false});
      await settle();assert.equal(calls,2);
      if(!oldLast){old.release({geometry:{z:35}});await previous}
      fresh.release({geometry:{z:5}});await ongoing;
      const current=f.renderer;
      assert.equal(f.terrainZ,5);
      if(oldLast){old.release({geometry:{z:35}});await previous}
      assert.equal(f.renderer,current);
      let z;
      current.setPlacement=(_,alt)=>z=alt;
      await f.updatePlacement({...place,widthMeters:4});
      console.log('old-last',oldLast,run,'height',f.terrainZ,'expected-z',11,'observed-z',z);
      assert.equal(calls,2);assert.equal(z,oldLast?41:11);
      f.stop();assert.equal(frames.size,0);
    }
  }
  delete view.map.ground;
  const fallback=modelLoad,g=deferred();
  modelLoad=()=>g.promise;
  const slow=f.start(view,'late',place);
  await settle();f.stop();
  const before=releases;g.release(model());await slow;
  console.log('late-fire-model',releases-before,frames.size);
  assert.equal(releases-before,3);assert(!f.renderer&&!f.model);
  modelLoad=fallback;
  const realHit=view.hitTest,delayed=deferred();
  let requested=0;
  view.hitTest=()=>{requested++;return delayed.promise};
  const ped=await people(),overlay=ped.walkOverlay;
  const tick=clock;
  await steps(60);
  console.log('pending-stable',requested,overlay.occlusionPending.size);
  assert.equal(requested,3);
  for(let n=1;n<=10;n++){
    building.visible=false;await steps(6);
    building.visible=true;await steps(6);
  }
  console.log('pending-layer-switch',requested,overlay.occlusionPending.size,Math.round(clock-tick));
  assert.equal(requested,33);
  ped.destroy();draw=0;
  delayed.release({results:[]});await settle();
  console.log('late-hits-after-destroy',draw,overlay.occlusionPending.size,frames.size);
  assert.equal(draw,0);assert.equal(overlay.occlusionPending.size,0);
  assert.equal(frames.size,0);assert.equal(layers.size,0);assert.equal(resources,releases);
  view.hitTest=realHit;
}
init().then(async()=>{
  if(process.argv[2]==='cpu')await cpu();
  else if(process.argv[2]==='memory')await memory();
  else if(process.argv[2]==='delays')await delays();
  else throw Error('Unknown mode');
}).catch(e=>{console.error(e);process.exitCode=1})
JS
done
```

## Kết quả khi trì hoãn dữ liệu

Dòng traffic-stop-late ghi trạng thái xe, số tuyến, số xe và callback. Dòng ped-destroy-late ghi lượt đọc thêm, truy vấn địa hình, người và callback. Dòng old-last đánh dấu có trả kết quả cũ sau kết quả mới hay không. Dòng late-fire-model ghi số tài nguyên đã giải phóng và callback còn chờ. Hai dòng pending ghi số lần gọi và số mục theo dõi, dòng thứ hai ghi thêm số mili giây mô phỏng tính từ đầu ca. Dòng cuối ghi yêu cầu vẽ mới, mục chờ và callback khi giải phóng các phản hồi sau Destroy.

```text
traffic-stop-late stopped 7 0 0
ped-destroy-late 8 32 0 0
old-last false 1 height 5 expected-z 11 observed-z 11
old-last false 2 height 5 expected-z 11 observed-z 11
old-last false 3 height 5 expected-z 11 observed-z 11
old-last true 1 height 35 expected-z 11 observed-z 41
old-last true 2 height 35 expected-z 11 observed-z 41
old-last true 3 height 35 expected-z 11 observed-z 41
late-fire-model 3 0
pending-stable 3 3
pending-layer-switch 33 3 3000
late-hits-after-destroy 0 0 0
```
