# QA03 · Cách tái lập kiểm thử Evaluate Proposal

Chạy riêng từng khối từ thư mục `geospatial-ai/` trên máy đã có môi trường Python và bộ B01 đã cấp quyền. Các khối độc lập, dùng FastAPI trong bộ nhớ và không xuất tọa độ các điểm lấy mẫu từ dữ liệu cục bộ. Không gửi yêu cầu ra dịch vụ ngoài. Đối chiếu với [báo cáo QA03](QA03.md).

## 1. Khoảng cách và phương án thay thế

Bốn điểm A–D lấy từ [bộ đối chứng B02](B02.md). Các điểm Q được tạo từ hình học cục bộ. Xem kết quả `winner` và `recheck` để xác nhận điểm được chọn và phép đo mới sau khi gửi lại tọa độ. Dòng `FAIL` là bộ đếm sai khác. Cột `fail` trên từng điểm thể hiện điều kiện vị trí vi phạm ngưỡng demo.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY .venv/bin/python -B -u - <<'PY'
import asyncio, json, math, os, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import httpx, numpy as np, shapely as sh
from shapely.geometry import shape, mapping
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.orchestration.pole import demo_layer_reader, evaluate_pole
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

folder=ROOT/'data/demo/qtsc-v1'
config=ROOT/'configs'
settings=json.loads((config/'qtsc_demo.json').read_text())
snapshot=datetime.fromisoformat(settings['snapshot'])
rules=PoleRules.model_validate_json((config/'pole_demo_rules.json').read_bytes())
assert rules.utility_radius_m==2 and rules.building_radius_m==1
grants=set(json.loads((config/'qtsc_demo_grants.json').read_text()).items())
catalog=LocalCatalog.from_json(folder/'catalog.json',grants=grants)
read=demo_layer_reader(folder,catalog,settings['area'],settings['crs'],snapshot)
to_web=Transformer.from_crs(32648,4326,always_xy=True)
to_m=Transformer.from_crs(4326,32648,always_xy=True)
def point(xy):
    return dict(type='Point',coordinates=to_web.transform(*xy))
def metric(g):
    return sh.transform(shape(g),to_m.transform,interleaved=False)
def coords(p):
    return to_m.transform(*p['coordinates'])
def proposal(d):
    return next(f['geometry'] for f in d['geojson']['features'] if f['id']=='proposal')
near='Find a better spot nearby.'
why='Why this location?'
action='evaluate_utility_pole'
success=Counter()
errors=Counter()
def test(k,b,*a):
    (success if b else errors)[k]+=1
    if not b and errors[k]<=3:
        print('DIFF',k,*a)
def approx(a,b,t=1e-6):
    return a is not None and b is not None and abs(a-b)<=t
runs=set()
requests=0
async def send(c,p=None,q=None,expected=200,**extra):
    global requests
    requests+=1
    req={'request_id':str(requests)}
    if q is not None: req['question']=q
    else: req['action']=action
    if p is not None: req['point']=p
    r=await c.post('/analyze',json={**req,**extra})
    test('http',r.status_code==expected,requests,r.status_code)
    if r.status_code!=200: return r.json()
    d=r.json()
    test('request_id',d.get('request_id')==req['request_id'])
    if 'checks' in d:
        for result in (d, (d.get('comparison') or {}).get('candidate')):
            if not result: continue
            test('run_id',result['run_id'] not in runs)
            runs.add(result['run_id'])
            test('3d_unknown',result['checks']['clearance_3d']['status']=='unknown')
    return d
def statuses(d):
    return tuple(d['checks'][k]['status'] for k in ['site','utility_2d','building_2d'])
class Segments:
    def __init__(self,records):
        self.ids=[]
        self.starts=[]
        self.area=records[0].entity_type!='underground_utilities'
        edges=[]
        for row in records:
            self.ids.append(row.feature_id)
            self.starts.append(len(edges))
            geo=row.geometry
            paths=geo.coordinates if geo.type=='Polygon' else ([geo.coordinates] if not self.area else [r for part in geo.coordinates for r in part])
            for path in paths:
                edges.extend((a,b) for a,b in zip(path,path[1:]) if a!=b)
        self.a,self.b=np.array(edges,dtype=float).transpose(1,2,0)
    def measure(self,pts):
        x,y=np.asarray(pts).T
        x,y=x[:,None],y[:,None]
        ax,ay=self.a
        bx,by=self.b
        vx,vy=bx-ax,by-ay
        t=np.clip(((x-ax)*vx+(y-ay)*vy)/(vx*vx+vy*vy),0,1)
        dist=np.minimum.reduceat(np.hypot((x-ax)-vx*t,(y-ay)-vy*t),self.starts,axis=1)
        if not self.area: return dist
        crossings=((ay>y)!=(by>y)) & (x < ax+(y-ay)*vx/np.where(vy==0,1,vy))
        inside=np.logical_xor.reduceat(crossings,self.starts,axis=1)
        return np.where(inside,-dist,dist)
site,utilities,buildings=[Segments(read(role)) for role in ['boundary','underground_utilities','buildings']]
limits=[('utility_2d',2.,utilities),('building_2d',1.,buildings)]
print('layers',len(site.ids),len(utilities.ids),len(buildings.ids))
grid=np.array([(x,y) for x in range(-12,13) for y in range(-12,13) if 0<x*x+y*y<=144])
assert len(grid)==440
def status(distance,r,edge):
    if abs(distance-r)<=1e-8: return 'review'
    if distance<r: return 'fail'
    return 'review' if edge<r else 'pass'
def verify(d,tag):
    origin=coords(proposal(d))
    features=d['geojson']['features']
    by_id={f['id']:f for f in features}
    linked=['proposal']+[fid for row in d['checks'].values() for fid in row['feature_ids']]
    test('geo_ids',len(linked)==len(set(linked))==len(features) and set(by_id)==set(linked),tag)
    for f in features:
        g=shape(f['geometry'])
        test('geo_valid',not g.is_empty and g.is_valid,tag,f['properties']['kind'])
    edge=-float(site.measure([origin])[0,0])
    current='review' if abs(edge)<1e-8 else ('pass' if edge>0 else 'fail')
    test('site',current==statuses(d)[0],tag)
    if current!='pass':
        test('outside_skips',statuses(d)[1:]==('unknown','unknown') and len(features)==2,tag)
        return
    for name,limit,layer in limits:
        distances=layer.measure([origin])[0].clip(0)
        best=min(distances)
        check=d['checks'][name]
        test('distance',approx(best,check['nearest_m'],1e-8),tag,name,best,check['nearest_m'])
        test('status',check['threshold_m']==limit and status(best,limit,edge)==check['status'],tag,name)
        expected={layer.ids[i]:s for i,s in enumerate(distances) if s<=max(limit,best)+1e-8}
        shown={i for i in check['feature_ids'] if by_id[i]['properties']['kind'] in ['buildings','underground_utilities']}
        test('all_nearest',set(expected)==shown,tag,name,len(expected),len(shown))
        b=metric(by_id[name+':buffer']['geometry'])
        test('buffer',len(b.exterior.coords)==129 and all(approx(math.dist(p,origin),limit) for p in b.exterior.coords),tag)
        for key in shown & expected.keys():
            src=by_id[key]
            measure=by_id[name+':measure:'+key]
            dist=expected[key]
            witness=metric(measure['geometry'])
            test('witness_length',approx(witness.length,dist) and approx(measure['properties']['distance_m'],dist) and approx(src['properties']['distance_m'],dist),tag,key)
            test('witness_ends',math.dist(witness.coords[0],origin)<1e-6 and sh.Point(witness.coords[-1]).distance(metric(src['geometry']))<1e-6,tag)
def alternatives(xy):
    shifted=xy+grid
    edge=-site.measure(shifted)[:,0]
    old=[layer.measure([xy])[0].clip(0).min()-r for _,r,layer in limits]
    old_edge=-site.measure([xy])[0,0]
    needed=min(old)+1 if min(old)>1e-8 and old_edge>=2 else 0.
    bounds=[]
    for name,r,layer in limits:
        dist=np.concatenate([layer.measure(block).min(axis=1).clip(0) for block in np.array_split(shifted,11)])
        bounds.append(dist-r)
    margins=np.minimum(*bounds)
    choices=[(dx*dx+dy*dy,-margins[i],dx,dy) for i,(dx,dy) in enumerate(grid.tolist())
             if edge[i]>=2 and margins[i]>1e-8 and margins[i]+1e-8>=needed]
    return sorted(choices)
async def main():
    controls=[(678041,1200325),(678045,1200325),(678011,1200258),(677475,1200695)]
    border=shape(read('boundary')[0].geometry.model_dump())
    a,b,u,v=border.bounds
    samples=[]
    for i in range(1,5):
        for j in range(1,5):
            x,y=a+(u-a)*i/5,b+(v-b)*j/5
            if site.measure([(x,y)])[0,0]<-0.1: samples.append((x,y))
    for r in sorted(read('buildings'),key=lambda f:-shape(f.geometry.model_dump()).area)[:4]:
        samples.append(shape(r.geometry.model_dump()).representative_point().coords[0])
    summary=Counter()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url='http://test') as c:
        for n,p in enumerate(controls+samples):
            tag=chr(65+n) if n<4 else 'Q'+str(n-3)
            marker=point(p)
            d=await send(c,marker,near)
            verify(d,tag)
            comp=d['comparison']
            state=comp['status']
            summary[state]+=1
            print(tag,*statuses(d),*[round(check['nearest_m'],6) if check['nearest_m'] is not None else '-' for check in [d['checks']['utility_2d'],d['checks']['building_2d']]],state,round(comp['shift_m'],6) if comp['shift_m'] else '-',flush=True)
            if n<4:
                original=await send(c,marker)
                note=await send(c,marker,why)
                test('parity',original['checks']==note['checks']==d['checks'] and note['comparison'] is None,tag)
                if n<3:
                    test('explanation',all(f"{ch['nearest_m']:.3f} m" in note['explanation'] for ch in [d['checks']['utility_2d'],d['checks']['building_2d']]),tag)
            if statuses(d)[0]!='pass':
                test('blocked',state=='blocked' and not comp['candidate'] and comp['sampled']==0,tag)
                continue
            xy=np.array(coords(marker))
            candidates=alternatives(xy)
            test('grid',comp['sampled']==440 and comp['step_m']==1 and comp['radius_m']==12 and comp['minimum_gain_m']==1,tag)
            if not candidates:
                test('no_candidate',state=='no_candidate' and comp['candidate'] is None and comp['shift_m'] is None,tag)
                continue
            test('found',state=='found' and comp['candidate'] is not None,tag)
            if state!='found': continue
            best,_,dx,dy=candidates[0]
            candidate=comp['candidate']
            verify(candidate,tag+'+')
            dest=proposal(candidate)
            test('winner',math.dist(xy+[dx,dy],coords(dest))<1e-6 and approx(comp['shift_m'],math.sqrt(best)),tag)
            fresh=await send(c,dest)
            test('recheck',statuses(fresh)==statuses(candidate)==('pass','pass','pass') and all(approx(fresh['checks'][key]['nearest_m'],candidate['checks'][key]['nearest_m']) for key,_,_ in limits),tag)
            test('same_version',all(d[k]==candidate[k] for k in ['rule_version','snapshot','request_id','measurement_crs']),tag)
        print('summary',requests,dict(summary))
        print('PASS',dict(success),'FAIL',dict(errors))
asyncio.run(main())
PY
```

## 2. Kiểm tra ngưỡng, tiếp xúc và ranh

Khối này dùng hình học tổng hợp cho 53 yêu cầu đầu, sau đó gửi lại 15 đỉnh của ranh do API cung cấp. Đọc `site_exact`, `buffer_exact` và `edge_offset`. `should_not_sample` kiểm tra một hệ quả của ca sai tại ranh. Các trường hợp in `DIFF` có thể trùng điểm.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY .venv/bin/python -B -u - <<'PY'
import asyncio, json, math, os, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import httpx, numpy as np, shapely as sh
from shapely.geometry import shape, mapping
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.orchestration.pole import demo_layer_reader, evaluate_pole
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

folder=ROOT/'data/demo/qtsc-v1'
config=ROOT/'configs'
settings=json.loads((config/'qtsc_demo.json').read_text())
snapshot=datetime.fromisoformat(settings['snapshot'])
rules=PoleRules.model_validate_json((config/'pole_demo_rules.json').read_bytes())
assert rules.utility_radius_m==2 and rules.building_radius_m==1
grants=set(json.loads((config/'qtsc_demo_grants.json').read_text()).items())
catalog=LocalCatalog.from_json(folder/'catalog.json',grants=grants)
read=demo_layer_reader(folder,catalog,settings['area'],settings['crs'],snapshot)
to_web=Transformer.from_crs(32648,4326,always_xy=True)
to_m=Transformer.from_crs(4326,32648,always_xy=True)
def point(xy):
    return dict(type='Point',coordinates=to_web.transform(*xy))
def metric(g):
    return sh.transform(shape(g),to_m.transform,interleaved=False)
def coords(p):
    return to_m.transform(*p['coordinates'])
def proposal(d):
    return next(f['geometry'] for f in d['geojson']['features'] if f['id']=='proposal')
near='Find a better spot nearby.'
why='Why this location?'
action='evaluate_utility_pole'
success=Counter()
errors=Counter()
def test(k,b,*a):
    (success if b else errors)[k]+=1
    if not b and errors[k]<=3:
        print('DIFF',k,*a)
def approx(a,b,t=1e-6):
    return a is not None and b is not None and abs(a-b)<=t
runs=set()
requests=0
async def send(c,p=None,q=None,expected=200,**extra):
    global requests
    requests+=1
    req={'request_id':str(requests)}
    if q is not None: req['question']=q
    else: req['action']=action
    if p is not None: req['point']=p
    r=await c.post('/analyze',json={**req,**extra})
    test('http',r.status_code==expected,requests,r.status_code)
    if r.status_code!=200: return r.json()
    d=r.json()
    test('request_id',d.get('request_id')==req['request_id'])
    if 'checks' in d:
        for result in (d, (d.get('comparison') or {}).get('candidate')):
            if not result: continue
            test('run_id',result['run_id'] not in runs)
            runs.add(result['run_id'])
            test('3d_unknown',result['checks']['clearance_3d']['status']=='unknown')
    return d
def statuses(d):
    return tuple(d['checks'][k]['status'] for k in ['site','utility_2d','building_2d'])
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from shapely.affinity import translate
base=(678000,1200300)
def loc(x,y):
    return (base[0]+x,base[1]+y)
def feature(role,key,geo):
    return CanonicalDataSchema(feature_id=key,entity_type=role,status="simulated",crs="EPSG:32648",
        provenance=dict(source="QA03",dataset_id=role,dataset_version="1",layer=role,source_feature_id=key),
        geometry=mapping(translate(geo,*base)))
def line(x,key): return feature("underground_utilities",key,sh.LineString([(x,-40),(x,40)]))
def home(x,key): return feature("buildings",key,sh.box(x,-10,x+5,10))
fixtures={"boundary":[feature("boundary","site",sh.box(-50,-50,50,50))],
    "underground_utilities":[line(0,"line1")],"buildings":[home(10,"building1")]}
def direct(xy):
    r=evaluate_pole(PolePoint(crs=settings["crs"],coordinates=xy),rules,snapshot=snapshot,read=fixtures.get)
    return (r.site.status,r.utility_2d.status,r.building_2d.status)
def expected(x,y):
    edge=min(50-abs(x),50-abs(y))
    if edge<=0: return ('review' if edge==0 else 'fail','unknown','unknown')
    def classify(d,r):
        if abs(d-r)<=1e-8: return 'review'
        if d<r: return 'fail'
        return 'pass' if edge>=r else 'review'
    u=math.hypot(x,max(0,abs(y)-40))
    b=math.hypot(max(0,10-x,x-15),max(0,abs(y)-10))
    return 'pass',classify(u,2),classify(b,1)
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
        with patch("geospatial_ai.api.app.demo_layer_reader",return_value=fixtures.get):
            for axis,r in [('u',2),('b',1)]:
                for delta in [-0.001,-0.000001,0,0.000001,0.001]:
                    x=r+delta if axis=='u' else 10-r-delta
                    xy=loc(x,0)
                    result=await send(c,point(xy),why)
                    test('threshold',direct(xy)==statuses(result)==expected(x,0),axis,delta)
                    ch=result['checks']['utility_2d' if axis=='u' else 'building_2d']
                    test('threshold_distance',approx(ch['nearest_m'],r+delta,1e-8))
                    if delta in [0,0.000001]: print(axis,delta,ch['status'],result['explanation'])
            for x,y in [(0,0),(12,0),(2,40),(0,42),(10,11),(15.6,10.8)]:
                xy=loc(x,y)
                result=await send(c,point(xy),why)
                test('touch_corner',direct(xy)==statuses(result)==expected(x,y),x,y,statuses(result))
                geo=result['geojson']['features']
                wires=[f for f in geo if f['properties']['kind']=='measurement']
                if x==0 and y==0:
                    print("zero utility",[(f['geometry']['type'],f['properties']['distance_m'],shape(f['geometry']).is_valid) for f in wires])
            for side,(x,y) in enumerate([(-50,0),(50,0),(-22,50),(-22,-50)]):
                for shift in [-0.001,0,0.001,0.999,1,1.001,1.999,2,2.001]:
                    a,b=(x-math.copysign(1,x)*shift,y) if y==0 else (x,y-math.copysign(1,y)*shift)
                    xy=loc(a,b)
                    m=point(xy)
                    d=await send(c,m,near)
                    orig=direct(xy)
                    expect=expected(a,b)
                    test('metric_boundary',orig==expect,side,shift,orig,expect)
                    category='site_exact' if shift==0 else 'buffer_exact' if shift in [1,2] else 'edge_offset'
                    test(category,statuses(d)==expect,side,shift)
                    if statuses(d)!=expect:
                        print('edge',side,shift,'error_m',math.dist(xy,coords(m)),'expected',expect,'got',statuses(d),'search',d['comparison']['status'])
                    if shift<=0:
                        test('should_not_sample',d['comparison']['status']=='blocked' and d['comparison']['sampled']==0,side,shift)
            fixtures["underground_utilities"]=[line(-2,"U2"),line(2,"U1"),line(0.5,"U3")]
            fixtures["buildings"]=[home(3,'B2'),home(-8,'B1')]
            d=await send(c,point(loc(0,0)))
            seen={f['id'] for f in d['geojson']['features'] if 'source_id' in f['properties']}
            test('ties',seen=={'site','U1','U2','U3','B1','B2'},seen)
            test('ties_checks',statuses(d)==('pass','fail','pass'))
        print('synthetic',requests,dict(success),dict(errors))
        boundary=shape(read('boundary')[0].geometry.model_dump())
        original=await send(c,point(boundary.representative_point().coords[0]))
        published=next(f['geometry'] for f in original['geojson']['features'] if f['properties']['kind']=='boundary')
        counts=Counter()
        search=Counter()
        drifts=[]
        for a,b in zip(boundary.exterior.coords[:-1],published['coordinates'][0][:-1]):
            marker=dict(type='Point',coordinates=b)
            p=coords(marker)
            drifts.append(sh.Point(p).distance(boundary.boundary))
            d=await send(c,marker,near)
            counts[statuses(d)[0]]+=1
            search[d['comparison']['status']]+=1
        print('QTSC vertices',dict(counts),'search',dict(search),'max drift',max(drifts))
asyncio.run(main())PY
```

## 3. Lặp lại lỗi, xác minh bằng chứng và luồng thiếu quyền

Đọc bộ đếm `round` để xác nhận phân loại từng đỉnh. `line vertices` đếm theo loại hình và tính hợp lệ. `('LineString', False)` là số đường đo không hợp lệ. Hai bộ đếm này cần được đối chiếu riêng với kỳ vọng trong báo cáo. Phần cuối chỉ tổng hợp các điều kiện kiểm tra được gọi qua hàm `test`. Việc thay quyền chỉ diễn ra trong tiến trình kiểm thử.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY .venv/bin/python -B -u - <<'PY'
import asyncio, json, math, os, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import httpx, numpy as np, shapely as sh
from shapely.geometry import shape, mapping
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.orchestration.pole import demo_layer_reader, evaluate_pole
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

folder=ROOT/'data/demo/qtsc-v1'
config=ROOT/'configs'
settings=json.loads((config/'qtsc_demo.json').read_text())
snapshot=datetime.fromisoformat(settings['snapshot'])
rules=PoleRules.model_validate_json((config/'pole_demo_rules.json').read_bytes())
assert rules.utility_radius_m==2 and rules.building_radius_m==1
grants=set(json.loads((config/'qtsc_demo_grants.json').read_text()).items())
catalog=LocalCatalog.from_json(folder/'catalog.json',grants=grants)
read=demo_layer_reader(folder,catalog,settings['area'],settings['crs'],snapshot)
to_web=Transformer.from_crs(32648,4326,always_xy=True)
to_m=Transformer.from_crs(4326,32648,always_xy=True)
def point(xy):
    return dict(type='Point',coordinates=to_web.transform(*xy))
def metric(g):
    return sh.transform(shape(g),to_m.transform,interleaved=False)
def coords(p):
    return to_m.transform(*p['coordinates'])
def proposal(d):
    return next(f['geometry'] for f in d['geojson']['features'] if f['id']=='proposal')
near='Find a better spot nearby.'
why='Why this location?'
action='evaluate_utility_pole'
success=Counter()
errors=Counter()
def test(k,b,*a):
    (success if b else errors)[k]+=1
    if not b and errors[k]<=3:
        print('DIFF',k,*a)
def approx(a,b,t=1e-6):
    return a is not None and b is not None and abs(a-b)<=t
runs=set()
requests=0
async def send(c,p=None,q=None,expected=200,**extra):
    global requests
    requests+=1
    req={'request_id':str(requests)}
    if q is not None: req['question']=q
    else: req['action']=action
    if p is not None: req['point']=p
    r=await c.post('/analyze',json={**req,**extra})
    test('http',r.status_code==expected,requests,r.status_code)
    if r.status_code!=200: return r.json()
    d=r.json()
    test('request_id',d.get('request_id')==req['request_id'])
    if 'checks' in d:
        for result in (d, (d.get('comparison') or {}).get('candidate')):
            if not result: continue
            test('run_id',result['run_id'] not in runs)
            runs.add(result['run_id'])
            test('3d_unknown',result['checks']['clearance_3d']['status']=='unknown')
    return d
def statuses(d):
    return tuple(d['checks'][k]['status'] for k in ['site','utility_2d','building_2d'])
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from shapely.affinity import translate
site=shape(read('boundary')[0].geometry.model_dump())
def classify(xy):
    r=evaluate_pole(PolePoint(crs=settings['crs'],coordinates=xy),rules,snapshot=snapshot,read=read)
    return r.site.status
def invalid(d):
    return [f['properties']['check'] for f in d['geojson']['features'] if f['properties']['kind']=='measurement' and not shape(f['geometry']).is_valid]
async def main():
    p=point((678041,1200325))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
        base=await send(c,p,near)
        border=next(f['geometry'] for f in base['geojson']['features'] if f['properties']['kind']=='boundary')
        print('direct EPSG:32648',dict(Counter(classify(p) for p in site.exterior.coords[:-1])))
        wgs=shape(border)
        for i in range(2):
            counts=Counter()
            for b in border['coordinates'][0][:-1]:
                test('map_boundary',wgs.boundary.covers(sh.Point(b)))
                d=await send(c,dict(type='Point',coordinates=b),near)
                counts[statuses(d)[0],d['comparison']['status'],d['comparison']['sampled']]+=1
            print('round',i,counts)
        utility=next(f['geometry'] for f in base['geojson']['features'] if f['properties']['kind']=='underground_utilities')
        actual=Counter()
        invalids=0
        for row in sorted(read('underground_utilities'),key=lambda r:r.feature_id):
            pts=[p for p in row.geometry.coordinates if site.contains(sh.Point(p)) and site.boundary.distance(sh.Point(p))>3]
            if not pts: continue
            xy=pts[0]
            d=await send(c,point(xy))
            u=d['checks']['utility_2d']
            test('line_status',u['status']=='fail' and u['nearest_m']<1e-8)
            markers=[f for f in d['geojson']['features'] if f['properties'].get('target_id')==row.feature_id]
            if len(markers)==1:
                geo=shape(markers[0]['geometry'])
                actual[geo.geom_type,geo.is_valid]+=1
            invalids+=int(bool(invalid(d)))
            if sum(actual.values())>=16: break
        print('line vertices',actual,'responses with invalid witnesses',invalids)
        fixture=CanonicalDataSchema(feature_id='QA-line',entity_type='underground_utilities',status='simulated',crs=settings['crs'],
            provenance=dict(source='QA03',dataset_id='line',dataset_version='1',layer='line',source_feature_id='l'),
            geometry=mapping(sh.LineString([(678000,1200260),(678000,1200340)])))
        bound=CanonicalDataSchema(feature_id='QA-site',entity_type='boundary',status='simulated',crs=settings['crs'],
            provenance=dict(source='QA03',dataset_id='boundary',dataset_version='1',layer='boundary',source_feature_id='s'),
            geometry=mapping(sh.box(677950,1200250,678050,1200350)))
        fake={'underground_utilities':[fixture],'boundary':[bound],'buildings':[]}
        with patch("geospatial_ai.api.app.demo_layer_reader",return_value=fake.get):
            for x in [0,0,0,-0.001,0.001]:
                out=await send(c,point((678000+x,1200300)))
                witness=next(f['geometry'] for f in out['geojson']['features'] if f['properties']['kind']=='measurement')
                print('offset',x,out['checks']['utility_2d']['nearest_m'],witness['type'],shape(witness).is_valid,len({tuple(x) for x in witness['coordinates']}) if witness['type']=='LineString' else 1)
        original=LocalCatalog.from_json
        for role in ('boundary','underground_utilities','buildings'):
            blocked_id=read(role)[0].provenance.dataset_id
            def restricted(path,*,grants):
                return original(path,grants={pair for pair in grants if pair[0]!=blocked_id})
            with patch.object(LocalCatalog,'from_json',side_effect=restricted):
                d=await send(c,p,near)
            print('drop',role,statuses(d),d['comparison']['status'])
            test('access',d['comparison']['status']=='blocked' and d['comparison']['candidate'] is None and d['comparison']['sampled']==0)
            test('access_evidence',not any(f['properties'].get('dataset_id')==blocked_id for f in d['geojson']['features']))
            for i,name in enumerate(['boundary','underground_utilities','buildings']):
                test('isolation',statuses(d)[i]==('unknown' if role in ['boundary',name] else statuses(base)[i]))
        restored=await send(c,p,near)
        test('restore',restored['checks']==base['checks'] and restored['comparison']['status']=='found')
        for bad in [[181,11],[105,91],[10,106],[True,10],[105,10,5],[105],['105',10]]:
            await send(c,dict(type="Point",coordinates=bad),expected=422)
        for override in [{'threshold_m':0},{'rules':{}},{'radius_m':500},{'grants':{}},{'run_id':'old'}]:
            await send(c,p,expected=422,**override)
        for q in [None,near,why]:
            ans=await send(c,q=q)
            test('missing',ans.get('status')=='needs_input' and ans.get('field')=='point' and 'geojson' not in ans)
        for q in ['Can I install two poles here?','Can I install a utility pole in Hanoi?','Do not install a utility pole here.']:
            ans=await send(c,p,q)
            test('scope',ans.get('status')=='unsupported' and 'geojson' not in ans,q,ans.get('status'))
    print('extra requests',requests,dict(success),dict(errors))
asyncio.run(main())PY
```
