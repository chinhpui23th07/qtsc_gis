# PERF02 · Tái hiện ngoại tuyến

Chạy tại thư mục gốc của bản feature-update bằng Node 22.23.3 và TypeScript 5.9.3 cài sẵn ở bản main bên cạnh. [Báo cáo](PERF02.md). Không cần cài gói, chạy web hoặc mở Portal.

## Kiểm tra có sẵn

```bash
export NODE_PATH="$(realpath ../qtsc_gis_digitaltwin-main/node_modules)"
for f in scripts/test-performance-phase3.cjs scripts/test-core-refactor.cjs scripts/test-fire-blender-occlusion.cjs scripts/test-fire-depth-startup.cjs; do
 echo "$f"
 node "$f"
 echo "exit=$?"
done
```

Cả bốn lệnh trả 0 trong đợt này. Hai bài liên quan đến lửa dùng đối tượng giả và kiểm tra mẫu mã nguồn. Không kết luận hiển thị 3D từ các bài này.

## Thử vòng đời

Dịch TypeScript của dự án sang JavaScript trong bộ nhớ. Thay Angular, WebGL, tải mô hình, hình học tuyến và ArcGIS bằng đối tượng giả. Dùng 60 nhịp cách nhau 1/60 giây và giải quyết các Promise giữa các nhịp. Đếm lệnh gọi thay vì đo thời gian CPU. Giai đoạn ẩn sớm dùng bộ hẹn giờ giả riêng, không cộng vòng cập nhật vị trí chạy song song ngoài thực tế. Ca dập lửa gọi đường xử lý xe đến và phát sự kiện kết thúc clip giả. Bước này bỏ qua thời gian di chuyển và chờ thực, vẫn kiểm tra giá trị chờ 5 giây.

Các assert ghi nhận hành vi hiện tại, bao gồm các trường hợp thừa yêu cầu. Sau khi sửa cần cập nhật kỳ vọng theo tiêu chí trong báo cáo. Mã thoát 0 xác nhận đã tái hiện.

```bash
export NODE_PATH="$(realpath ../qtsc_gis_digitaltwin-main/node_modules)"
node - <<'JS'
const fs=require('node:fs'), ts=require('typescript'), assert=require('node:assert/strict');
const noop=()=>{}, sig=x=>Object.assign(()=>x,{set:v=>{x=v}});
let clock=0, next=0, frames=new Map(), timerMode=false, waited=0;
const raf=cb=>{frames.set(++next,cb);return next}, cancel=id=>frames.delete(id);
const win={requestAnimationFrame:raf,cancelAnimationFrame:cancel};
let markers=0;
const doc={hidden:false,createElement:()=>({style:{},setAttribute:noop,addEventListener:noop,remove:noop})};
const timer=(fn,ms)=>{assert(timerMode);waited+=ms;queueMicrotask(fn);return ++next};
const view={width:640,height:480,camera:{position:{longitude:0,latitude:0,z:50},heading:0,tilt:0},
  container:{appendChild:noop},toScreen:()=>({x:80,y:80})};
const mockApp={getScene:()=>null,runOutsideAngular:fn=>fn()};
class Point {constructor(x){Object.assign(this,x)}}
class Stub {constructor(){this.position={set:noop}} add(){} clear(){} setMeshoptDecoder(){}
  setKTX2Loader(){} setWorkerLimit(){} dispose(){}}
const three=new Proxy({MathUtils:{smoothstep:()=>1,clamp:(v,a,b)=>Math.max(a,Math.min(b,v))}},
  {get:(obj,key)=>obj[key]||Stub});
const modules={
  '@angular/core':{signal:sig,computed:x=>x,inject:()=>mockApp,Injectable:()=>x=>x},
  '@arcgis/core/geometry/Point.js':{default:Point},
  'three':three,'three/addons/loaders/GLTFLoader.js':{GLTFLoader:Stub},
  'three/addons/loaders/KTX2Loader.js':{KTX2Loader:Stub},
  '@core/geo/route-geometry.util':{normalizeHeadingDegrees:x=>x},
  '@features/traffic/config/traffic-vehicle.config':{TRAFFIC_VEHICLE_CONFIG:{defaultSpeedKmH:10,defaultVehicleCount:10,frameDeltaLimitSeconds:0.1}},
  '@features/scenarios/flood/config/building-fire.config':{BUILDING_FIRE_CONFIG:{}}
};
function load(name){
  const src=fs.readFileSync('src/app/'+name+'.ts','utf8');
  const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,
    target:ts.ScriptTarget.ES2022,experimentalDecorators:true}}).outputText;
  const exp={};
  new Function('exports','require','window','document','requestAnimationFrame','cancelAnimationFrame',
    'performance','setTimeout','fetch',js)(exp,k=>modules[k]||{},win,doc,raf,cancel,{now:()=>clock},timer,
    ()=>{throw Error('Network disabled')});
  return exp;
}
modules['@core/simulation/frame-scheduler']=load('core/simulation/frame-scheduler');
const {FrameMonitor}=load('core/performance/frame-monitor');
const {PedestrianSimulationService:Ped}=load('features/pedestrians/services/pedestrian-simulation.service');
const {PedestrianWalkOverlay:Walk}=load('features/pedestrians/services/pedestrian-walk-overlay');
const {TrafficSimulationService:Traffic}=load('features/traffic/services/traffic-simulation.service');
const flood='features/scenarios/flood/services/';
const {AnimatedFireSmokeOverlayService:Fire}=modules['@features/scenarios/flood/services/animated-fire-smoke-overlay.service']=load(flood+'animated-fire-smoke-overlay.service');
const {FloodScenarioService:Scenario}=load(flood+'flood-scenario.service');
const {FireRenderNode:FireNode}=load(flood+'fire-render-node');
const settle=()=>new Promise(ok=>setImmediate(ok));
async function advance(n){
  for(let i=0;i<n;i++){
    clock+=1000/60;
    const batch=[...frames];
    for(const [id,fn] of batch)if(frames.delete(id))fn(clock);
    await settle();
  }
}
async function main(){
  let hits=0, requests=0, updates=0, vehicles=0, painted=0, samples=0;
  const blockers=[{visible:true,id:'buildings',type:'scene'}];
  view.map={layers:{toArray:()=>blockers}};
  view.hitTest=async()=>{hits++;return {results:[]}};
  const ped=new Ped(), walk=new Walk(view), traffic=new Traffic();
  const host={resetWebGLState:noop,bindRenderTarget:()=>1,requestRender:()=>{requests++},destroy:noop};
  Object.assign(walk,{pointCtor:Point,node:host,isolatedRenderer:{dispose:noop,forceContextLoss:noop,
    render:()=>{painted++}},lastRenderedMode:'isolated'});
  Object.assign(ped,{walkOverlay:walk,pointCtor:Point,sampleRoute:()=>[0,0],
    sampleTerrain:()=>0,directionAt:()=>0,actors:Array.from({length:9},(_,i)=>({
      id:'p'+i,offsetMeters:0,speedMetersPerSecond:1,route:{closed:true,length:10},
      graphic:{},model:{headingOffsetDegrees:0,heightMeters:1.7}}))});
  for(const a of ped.actors)walk.renderedActorIds.add(a.id);
  const orig=ped.updateActorPositions.bind(ped);
  ped.updateActorPositions=()=>{updates++;orig()};
  traffic.updateVehiclePositions=()=>{vehicles++};
  traffic.advanceVehiclesWithCrossingBrake=noop;
  const monitor=new FrameMonitor();
  monitor.start(()=>samples++); monitor.start(()=>samples++);
  traffic.status.set('running');ped.isRunning.set(true);
  traffic.frameLoop();ped.frameLoop();traffic.frameLoop();ped.frameLoop();
  assert.equal(frames.size,2);
  const run=async(label,n=60)=>{
    hits=requests=updates=vehicles=0;
    await advance(n);
    const row=[updates,vehicles,requests,hits,frames.size];
    console.log(label,...row);
    return row;
  };
  const [pu,tu]=await run('visible');
  assert.equal(pu,30);assert.equal(tu,20);
  ped.setVisible(false);
  walk.renderIntoArcGIS(host);
  assert.equal(painted,0);
  const hidden=await run('hidden');
  assert.equal(hidden[0],30);assert(hidden[2]>=30 && hidden[3]>0);
  blockers[0].visible=false;
  assert.deepEqual(await run('hidden-no-buildings'),[30,20,30,0,2]);
  doc.hidden=true;
  assert.deepEqual(await run('hidden-tab'),[0,0,0,0,2]);
  doc.hidden=false;
  ped.setVisible(true);traffic.pause();
  assert.deepEqual(await run('pause'),[30,0,30,0,2]);
  traffic.resume();traffic.resume();
  assert.equal((await run('resume'))[1],20);
  const actors=ped.actors.slice();
  traffic.stop();ped.destroy();traffic.destroy();
  assert.deepEqual(await run('map-destroy'),[0,0,0,0,1]);
  monitor.stop();
  assert.equal(frames.size,0);
  const startup=new Ped(),early=new Walk(view);
  Object.assign(startup,{actors,sampleRoute:()=>[0,0],sampleTerrain:()=>0});
  early.node={...host,requestRender(){requests++;early.renderIntoArcGIS(this)}};
  modules['./pedestrian-walk-overlay']={PedestrianWalkOverlay:{create:async()=>early}};
  startup.setVisible(false);
  timerMode=true;requests=0;
  await startup.initializeWalkAnimations(view,Point);
  timerMode=false;
  console.log('hidden-at-init',waited,requests,early.people.size,startup.message());
  assert.equal(waited,45000);assert.equal(requests,901);
  assert.match(startup.message(),/walking with GLB animation/);
  let initialized=0;
  early.ensureIsolatedRenderer=()=>{initialized++;early.isolatedRenderer={dispose:noop,forceContextLoss:noop}};
  startup.setVisible(true);
  await settle();
  assert.equal(initialized,1);assert.equal(early.people.size,0);
  startup.destroy();
  const delayed=new Walk(view);
  let resolve;
  const pending=new Promise(done=>{resolve=done});
  delayed.templates.set('late',pending);
  let releases=0;
  class Mesh {}
  class Texture {dispose(){releases++}}
  three.Mesh=Mesh;three.SkinnedMesh=class extends Mesh{};three.Texture=Texture;
  delayed.destroy();delayed.destroy();
  const mesh=Object.assign(new Mesh(),{geometry:{dispose(){releases++}},
    material:{map:new Texture(),dispose(){releases++}}});
  resolve({scene:{traverse:fn=>{fn(mesh);fn(mesh)}}});
  await settle();
  assert.equal(releases,3);
  console.log('late-resource-releases',releases);
  let fireRenders=0, mixes=0, disposed=0,lost=0;
  function ignite(marker){
    const f=new Fire();
    let finished;
    const action={reset:noop,setEffectiveTimeScale:noop,setEffectiveWeight:noop,play:noop,
      getClip:()=>({duration:1})};
    const mixer={update(){mixes++},stopAllAction:noop,uncacheRoot:noop,getRoot:noop,
      addEventListener(_,fn){finished=fn},removeEventListener(){finished=null}};
    const renderer=Object.assign(Object.create(FireNode.prototype),{
      node:{requestRender:()=>fireRenders++,destroy:noop},failedFrames:0,
      strength:{scale:{setScalar:noop}},scene:{clear:noop},occlusionEpoch:0,
      isolatedRenderer:{dispose(){disposed++},forceContextLoss(){lost++}},
      isolatedCanvas:{remove:noop}
    });
    Object.assign(f,{renderer,view,mixer,placement:{longitude:0,latitude:0,
      roofHeightAboveGroundMeters:1,roofOffsetMeters:0},extinguishAction:action});
    f.active.set(true);
    if(marker)f.startMarker(view);
    f.frameId=raf(f.frame);
    return {f,finish:()=>finished({action})};
  }
  view.toScreen=()=>{markers++;return {x:5,y:5}};
  for(const n of [1,2,2]){
    const fires=Array.from({length:n},(_,i)=>ignite(i===0));
    let arrived, suppress;
    const scenario=Object.assign(Object.create(Scenario.prototype),{
      snapshot:{view:{destroyed:false,environment:{}},camera:{clone:noop},environment:{}},generation:1,
      phase:sig('driving'),message:sig(''),fireActive:sig(true),animatedFire:fires[0].f,
      secondaryAnimatedFire:fires[1]?.f||{extinguish:async()=>{},stop:noop},
      fireTruck:{start:async cb=>{arrived=cb},status:()=> 'completed',stop:noop},
      incidents:{update:noop,incidents:()=>[],reset:noop},weather:{setMode:noop},
      schedule:(fn,delay)=>{assert.equal(delay,5000);suppress=fn},
      timers:[],floodAnimationFrame:null,activeRises:new Map()
    });
    for(const k of ['previewMode','revealedCount','risingCount','floodProgressPercent',
      'debugMarkersEnabled','assetStatus','assetUrl','errorMessage'])scenario[k]=sig(null);
    await scenario.startFireTruck(1);
    arrived();suppress();
    fires.forEach(x=>x.finish());
    await settle();
    assert.equal(scenario.phase(),'completed');assert.equal(scenario.fireActive(),false);
    fireRenders=mixes=markers=disposed=lost=0;
    await advance(60);
    console.log('completed',n,fireRenders,mixes,markers,frames.size);
    assert.deepEqual([fireRenders,mixes,markers,frames.size],[n*60,n*60,60,n+1]);
    scenario.stop();scenario.destroy();
    assert.equal(scenario.phase(),'idle');
    assert.deepEqual([frames.size,disposed,lost],[0,n,n]);
    fireRenders=mixes=markers=0;
    await advance(60);
    assert.deepEqual([fireRenders,mixes,markers],[0,0,0]);
    console.log('stopped',n,fireRenders,mixes,markers,frames.size);
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
JS
```

## Kết quả

Bảy dòng đầu lần lượt ghi số lần cập nhật người, cập nhật xe, yêu cầu vẽ của người, kiểm tra che khuất và callback còn chờ. Lúc hiện lần đầu có thêm chín yêu cầu khi nhận kết quả che khuất đầu tiên. Dòng hidden-at-init ghi tổng mili giây hẹn giờ, số yêu cầu vẽ, số mẫu đã thêm và thông báo. Dòng late-resource-releases đếm ba loại tài nguyên giả đã giải phóng. Các dòng completed và stopped ghi số điểm cháy, yêu cầu vẽ, cập nhật mixer, chiếu vị trí nút và callback còn chờ.

```text
visible 30 20 39 18 2
hidden 30 20 30 18 2
hidden-no-buildings 30 20 30 0 2
hidden-tab 0 0 0 0 2
pause 30 0 30 0 2
resume 30 20 30 0 2
map-destroy 0 0 0 0 1
hidden-at-init 45000 901 0 Pedestrians are walking with GLB animation on the routes.
late-resource-releases 3
completed 1 60 60 60 2
stopped 1 0 0 0 0
completed 2 120 120 60 3
stopped 2 0 0 0 0
completed 2 120 120 60 3
stopped 2 0 0 0 0
```
