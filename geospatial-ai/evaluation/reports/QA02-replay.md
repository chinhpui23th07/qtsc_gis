# QA02 · Tái lập kiểm thử trong bộ nhớ

Chạy từng khối từ thư mục `geospatial-ai/` trên máy có môi trường Python của dự án, dữ liệu và quyền đọc B06. Chỉ dùng lớp tổng hợp ở hai phép thử đầu. Các phép thử còn lại đọc lớp QTSC qua adapter kiểm tra phiên bản và quyền. Không lưu hình học hoặc thay đổi quyền trên đĩa. Xem [báo cáo QA02](QA02.md) để đối chiếu kết quả.

## 1. Tái hiện trường hợp chạm biên và kiểm tra dịch mép

Dòng `display` trong đầu ra chỉ là phép định dạng hai chữ số của Python. Panel có quy tắc riêng để hiển thị giá trị rất nhỏ. Xem `valid` để kiểm tra tính hợp lệ của đa giác sau khi chuyển sang WGS84.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx, geopandas as gpd, shapely as sh
from pathlib import Path
from unittest.mock import patch
from shapely.geometry import shape, mapping, box, LineString, Point
from shapely.affinity import translate
from pyproj import Transformer
from geospatial_ai.api.app import create_app
from geospatial_ai.orchestration import discovery as engine
from geospatial_ai.adapters import qtsc_discovery as ad
root=Path.cwd()
xy=Transformer.from_crs(32648,4326,always_xy=True)
def project(g): return sh.transform(translate(g,678000,1200300),xy.transform,interleaved=False)
def line(a,b,y): return LineString([(a,y),(b,y)])
def read(cfg,catalog,role,root):
    match=catalog.query(cfg.requirement(role))
    if not match.candidates: raise LookupError()
    fixture={
      'boundary':{'site':box(0,0,200,200)},
      'buildings':{'one':box(10,100,30,120),'two':box(20,100,40,120),'three':box(190,130,210,150),
                   'touch':box(180,160,200,180),'apart':box(200,0,210,10)},
      'parking':{'park':box(10,100,50,120),'touch':box(40,100,50,120),'point':box(40,120,50,130)},
      'roads':{'A':line(20,120,30),'B':line(20,120,80),'C':line(140,180,40),'D':line(40,60,150),'E':line(150,180,150)},
      'trees':{'a':Point(70,30),'b':Point(70,80),'dup':Point(70,30),'tangent':Point(165,160),'full':Point(50,150)},
      'pedestrian_routes':{'first':line(20,120,30),'duplicate':line(20,120,30),'other':line(20,120,80)}}
    return match.candidates[0],gpd.GeoSeries({k:translate(g,678000,1200300) for k,g in fixture[role].items()},crs=32648)
async def run():
    with patch.object(engine,'read_layer',read):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)),base_url='http://test') as client:
            async def ask(name,area=None,**opts):
                selection={'scope':'whole_site'} if area is None else {'scope':'polygon','polygon':mapping(project(area))}
                resp=await client.post('/discover',json={'selection':selection,'request_id':name,'include_boundary_checks':True,**opts})
                d=resp.json()
                if resp.status_code!=200:
                    print(name,resp.status_code)
                    return
                group=next(g for g in d['groups'] if g['criterion']=='overlap_area')
                park=next((v for v in group['items'] if v['subject_id']=='park'),None)
                raw=project(area)
                back=sh.transform(raw,Transformer.from_crs(4326,32648,always_xy=True).transform,interleaved=False)
                result=park['metrics']['overlap_area']['value'] if park else 0
                features=[shape(f['geometry']) for f in d['geojson']['features'] if park and f['id'] in park['feature_ids']]
                print(name,'expected',max(0,40-area.bounds[0])*20,'direct',translate(area,678000,1200300).intersection(translate(box(20,100,40,120),678000,1200300)).area,
                    'back',back.intersection(translate(box(20,100,40,120),678000,1200300)).area,'measured',result,'display',format(result,'.2f'),'valid', [f.is_valid for f in features])
            for i,offset in enumerate([0,0,0,-0.01,-0.001,0.001,0.01]):
                await ask(str(i),box(40+offset,100,50,120))
asyncio.run(run())
PY
```

## 2. Mười trường hợp hình học tổng hợp

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx, geopandas as gpd, shapely as sh
from pathlib import Path
from unittest.mock import patch
from shapely.geometry import shape, mapping, box, LineString, Point
from shapely.affinity import translate
from pyproj import Transformer
from geospatial_ai.api.app import create_app
from geospatial_ai.orchestration import discovery as engine
from geospatial_ai.adapters import qtsc_discovery as ad
root=Path.cwd()
xy=Transformer.from_crs(32648,4326,always_xy=True)
def project(g): return sh.transform(translate(g,678000,1200300),xy.transform,interleaved=False)
def line(a,b,y): return LineString([(a,y),(b,y)])
def read(cfg,catalog,role,root):
    match=catalog.query(cfg.requirement(role))
    if not match.candidates: raise LookupError()
    fixture={
      'boundary':{'site':box(0,0,200,200)},
      'buildings':{'one':box(10,100,30,120),'two':box(20,100,40,120),'three':box(190,130,210,150),
                   'touch':box(180,160,200,180),'apart':box(200,0,210,10)},
      'parking':{'park':box(10,100,50,120),'touch':box(40,100,50,120),'point':box(40,120,50,130)},
      'roads':{'A':line(20,120,30),'B':line(20,120,80),'C':line(140,180,40),'D':line(40,60,150),'E':line(150,180,150)},
      'trees':{'a':Point(70,30),'b':Point(70,80),'dup':Point(70,30),'tangent':Point(165,160),'full':Point(50,150)},
      'pedestrian_routes':{'first':line(20,120,30),'duplicate':line(20,120,30),'other':line(20,120,80)}}
    return match.candidates[0],gpd.GeoSeries({k:translate(g,678000,1200300) for k,g in fixture[role].items()},crs=32648)
async def run():
    with patch.object(engine,'read_layer',read):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)),base_url='http://test') as client:
            async def ask(name,area=None,**opts):
                selection={'scope':'whole_site'} if area is None else {'scope':'polygon','polygon':mapping(project(area))}
                resp=await client.post('/discover',json={'selection':selection,'request_id':name,'include_boundary_checks':True,**opts})
                print(name,resp.status_code,end=' ')
                if resp.status_code!=200:
                    print('unavailable')
                    return
                data=resp.json()
                print('area',data['area_m2'],'clipped',data['clipped'],'survey',len((data['survey'] or {}).get('evidence_ids',[])))
                for group in data['groups']:
                    field=group['criterion']
                    print(field,group['status'],[(r['subject_id'],r['rank'],r['metrics'][field]['value'],
                        r['metrics'].get('longest_gap',r['metrics'].get('overlap_share',r['metrics'].get('outside_share',{}))).get('value')) for r in group['items']])
                return data
            await ask('base',compare_radii=True)
            await ask('corridor',objective='corridor_gap')
            await ask('tree-outside',box(75,15,125,95))
            await ask('clip-overlap',box(25,102,45,118))
            await ask('clip-wing',box(193,131,198,140))
            await ask('empty',box(80,170,100,180))
            await ask('fully-covered',box(35,145,65,155))
            await ask('contact',box(40,100,50,120))
            await ask('touch-outside',box(200,0,220,200))
            await ask('same-site',box(0,0,200,200))
asyncio.run(run())
PY
```

## 3. Phép đo độc lập, xếp hạng, thay đổi tham số, vùng chọn và quyền

Nếu mọi điều kiện đạt, dòng cuối in `FAILURES {}`. Bộ đếm tính các lần đối chiếu, không xem chúng là các ca độc lập.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, math, httpx, sys
from collections import Counter
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch
import shapely as sh
from shapely.geometry import shape, mapping, box, LineString, Point, Polygon
from pyproj import Transformer
from geospatial_ai.api.app import create_app
from geospatial_ai.api import discovery as api
from geospatial_ai.adapters import qtsc_discovery as ad

root = Path.cwd()
cfg = ad.load_config(root)
grants = api.read_grants(root)
catalog = ad.discovery_catalog(cfg,grants=grants,root=root)
layers = {k: ad.read_layer(cfg,catalog,k,root)[1] for k in cfg.layers}
site = layers["boundary"].iloc[0]
buildings = layers["buildings"]
def convert(geo,src,dst):
    return sh.transform(geo, Transformer.from_crs(src,dst,always_xy=True).transform,interleaved=False)
web = Transformer.from_crs(32648,4326,always_xy=True)
utm = Transformer.from_crs(4326,32648,always_xy=True)
def toweb(g): return sh.transform(g,web.transform,interleaved=False)
def metric(g): return sh.transform(g,utm.transform,interleaved=False)
ok,fail = Counter(),Counter()
def check(k,test,*args):
    (ok if test else fail)[k]+=1
    if not test and fail[k] <= 3: print("FAIL",k,*args)
def eq(a,b,t=1e-6): return abs(a-b)<=t
def val(item,key): return item["metrics"][key]["value"]
def group(resp,key): return next(g for g in resp["groups"] if g["criterion"]==key)
def items(resp,key): return group(resp,key)["items"]
def values(resp,key): return {v["subject_id"]:val(v,key) for v in items(resp,key)}
def ordered(data): return sorted(data,key=lambda i:(-data[i],i))
def ranks(data): return {i:1+sum(v>x for v in data.values()) for i,x in data.items() if x>0}
def intervals(xs):
    result=[]
    for a,b in sorted(xs):
        if b<=a: continue
        if not result or a>result[-1][1]: result.append((a,b))
        else: result[-1]=(result[-1][0],max(b,result[-1][1]))
    return result
def disk(px,py,dx,dy,x,y,r,L):
    x-=px
    y-=py
    mid=x*dx+y*dy
    h2=r*r-(x*dy-y*dx)**2
    if h2<=0: return (0.,0.)
    h=math.sqrt(h2)
    return max(0.,mid-h),min(L,mid+h)
def strip(offset,slope,lo,hi,L):
    if abs(slope)<1e-14: return (0.,L) if lo<=offset<=hi else (0.,0.)
    a,b=sorted(((lo-offset)/slope,(hi-offset)/slope))
    return max(0.,a),min(L,b)
def corridor(p,x,y,dx,dy,L,r):
    pieces=[]
    for path in p:
        for a,b in path:
            pieces.append(disk(x,y,dx,dy,a,b,r,L))
        for (a,b),(c,d) in pairwise(path):
            w=math.hypot(c-a,d-b)
            if not w: continue
            ux,uy=(c-a)/w,(d-b)/w
            s,t=strip((x-a)*ux+(y-b)*uy,dx*ux+dy*uy,0,w,L)
            h,j=strip((y-b)*ux-(x-a)*uy,dy*ux-dx*uy,-r,r,L)
            pieces.append((max(s,h),min(t,j)))
    return intervals(pieces)
def open_intervals(trees,x,y,dx,dy,L,r):
    covered=intervals(disk(x,y,dx,dy,a,b,r,L) for a,b in trees)
    return [(a,b) for a,b in zip([0.]+[v for u,v in covered],[u for u,v in covered]+[L]) if b>a]
T=(10,15,20)
C=(5,10,15,20)
ratio=math.cos(math.pi/256)
def references(area,ts=T,cs=C):
    result={}
    for key,road in layers["roads"].items():
        line=road.intersection(area)
        if line.length<=0: continue
        branches=[g for g in sh.get_parts(line) if g.geom_type=='LineString']
        trees=[p.coords[0] for p in layers['trees'][layers['trees'].distance(line)<=max(ts)+1e-5]]
        paths=[list(p.coords) for p in layers['pedestrian_routes'] if p.distance(line)<=max(cs)+1e-5]
        gaps={t:[0.,0.] for t in ts}
        near={(t,c):[0.,0.] for t in ts for c in cs}
        for b in branches:
            for (x,y),(u,v) in pairwise(b.coords):
                L=math.hypot(u-x,v-y)
                if not L: continue
                dx,dy=(u-x)/L,(v-y)/L
                for bound in (0,1):
                    footprints={c:corridor(paths,x,y,dx,dy,L,c*(1 if bound else ratio)) for c in cs}
                    for t in ts:
                        remaining=open_intervals(trees,x,y,dx,dy,L,t*(ratio if bound else 1))
                        gaps[t][bound]+=sum(end-start for start,end in remaining)
                        for c,parts in footprints.items():
                            near[t,c][bound]+=sum(max(0,min(b1,b2)-max(a1,a2)) for a1,b1 in remaining for a2,b2 in parts)
        result[key]=line.length,gaps,near
    return result
def polygons(area):
    overlaps={}
    crossings={}
    allbuildings=sh.union_all(buildings.array)
    for key,lot in layers["parking"].items():
        part=lot.intersection(area)
        if part.area<=0: continue
        inside=part.area-part.difference(allbuildings).area
        if inside>1e-7: overlaps[key]=(inside,part.area)
    for key,g in buildings.items():
        if not g.relate_pattern(area,'2********'): continue
        outside=g.area-g.intersection(site).area
        if outside>1e-7: crossings[key]=(outside,g.area)
    return overlaps,crossings
total='total_gap'
cross='corridor_gap'
keys=(total,cross,'overlap_area','outside_area')
def validate(name,d,area,ref,poly,t,c,obj):
    check('area',eq(d['area_m2'],area.area,1e-5),name,d['area_m2'],area.area)
    check('parameters',(d['objective'],d['tree_radius_m'],d['corridor_radius_m'],d['groups'][0]['criterion'])==(obj,t,c,obj),name)
    geo={f["id"]:f for f in d["geojson"]["features"]}
    used=['scope']
    for gr in d['groups']:
        k=gr['criterion']
        data=values(d,k)
        expected=ranks(data)
        check('order',[i['subject_id'] for i in gr['items']]==ordered(data),name,k)
        for row in gr['items']:
            sid=row['subject_id']
            check('rank',expected.get(sid)==row["rank"] and ((row["priority"]=="first_review")== (row["rank"]==1)),name,sid)
            parts=[]
            for fid in row['feature_ids']:
                used.append(fid)
                check('link',fid in geo and geo[fid]['properties']['evidence_id']==row['evidence_id'] and geo[fid]['properties']['kind']==gr["kind"],name,sid)
                parts.append(metric(shape(geo[fid]['geometry'])))
            measure=sum((p.length if k in (total,cross) else p.area) for p in parts)
            check('geojson',eq(measure,data[sid],1e-5),name,k,sid,measure,data[sid])
            if k==total:
                check('longest',eq(max(p.length for p in parts),val(row,'longest_gap'),1e-5),name,sid)
                check('road_length',sid in ref and eq(val(row,'road_length_in_scope'),ref[sid][0]),name,sid)
                check('road_share',sid in ref and eq(100*data[sid]/ref[sid][0],val(row,'gap_share')),name,sid)
            if k=='outside_area':
                check('outside_evidence',sum(p.intersection(site).area for p in parts)<1e-5,name,sid)
        if k in (total,cross):
            check('no_unknown_roads',set(data)<=ref.keys(),name,k)
            for sid,(length,gs,ns) in ref.items():
                lo,hi=gs[t] if k==total else ns[t,c]
                x=data.get(sid,0)
                check('chord' if k==total else 'capsule',lo-1e-6<=x<=hi+1e-6,name,sid,lo,x,hi)
            check('road_status',gr['status']==('evaluated' if ref else 'no_targets'),name,k,gr['status'])
        else:
            source,den,share=(poly[0],'parking_area_in_scope','overlap_share') if k=='overlap_area' else (poly[1],'crossing_parts_area','outside_share')
            check('polygon_ids',set(data)==set(source),name,k,len(data),len(source))
            for row in gr['items']:
                sid=row['subject_id']
                if sid not in source: continue
                v,base=source[sid]
                check('polygon_value',eq(val(row,k),v) and eq(val(row,den),base) and eq(val(row,share),100*v/base),name,k,v,val(row,k))
    check('features',len(used)==len(set(used))==len(d['geojson']['features']) and set(used)==set(geo),name)
    leaders=[i['evidence_id'] for i in items(d,obj) if i['rank']==1]
    check('survey', (d['survey'] or {}).get('evidence_ids',[])==leaders,name)
    if ref:
        cov=d['coverage']
        x=sum(values(d,total).values())
        z=sum(values(d,cross).values())
        check('coverage',eq(x,cov['total_gap_m']) and eq(z,cov['gap_in_corridors_m']) and z<=x+1e-6 and
            (eq(cov['gap_in_corridors_percent'],100*z/x) if x else cov['gap_in_corridors_percent'] is None),name)
        check('subset',all(s<=values(d,total).get(k,0)+1e-6 for k,s in values(d,cross).items()),name)
def summary(d):
    return [(k,len(values(d,k)),round(sum(values(d,k).values()),4),[i['subject_id'] for i in items(d,k) if i['rank']==1]) for k in keys]
def compare_table(d,table):
    obj=d['objective']
    series=d['sensitivity']
    check('sensitivity_rows',len(series['rows'])==len(full) and {row['seg_id'] for row in series['rows']}==set(full),obj)
    for t in T:
        raw=values(table[t,10],obj)
        expected=ranks(raw)
        for row in series['rows']:
            p=row['seg_id']
            point=row['scores'][T.index(t)]
            check('sensitivity_value',point['tree_radius_m']==t and eq(point['length_m'],raw.get(p,0)) and point['rank']==expected.get(p),obj,t,p)
    for rec in series['comparisons']:
        a,b=[ranks(values(table[rec[k],10],obj)) for k in ['before_m','after_m']]
        check('sensitivity_changes',set(rec['changed_segment_ids'])=={p for p in full if a.get(p)!=b.get(p)},obj,rec['before_m'])
        check('sensitivity_leaders',all(set(rec[n])=={p for p in ranks_ if ranks_[p]==1} for n,ranks_ in [('leaders_before',a),('leaders_after',b)]),obj)
async def run():
    global full
    full=references(site)
    area_ref=polygons(site)
    print('full road count, parking, crossings',len(full),len(area_ref[0]),len(area_ref[1]),flush=True)
    number=0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)),base_url='http://test') as client:
        async def scan(label,t=10,c=10,obj=total,region=None,compare=False,code=200,**opts):
            nonlocal number
            number+=1
            sel={'scope':'whole_site'} if region is None else {'scope':'polygon','polygon':mapping(toweb(region))}
            body=dict(request_id=str(number),selection=sel,objective=obj,tree_radius_m=t,corridor_radius_m=c,include_boundary_checks=True,compare_radii=compare)
            resp=await client.post('/discover',json={**body,**opts})
            check('http',resp.status_code==code,label,resp.status_code,resp.text[:120] if resp.status_code!=200 else '')
            if resp.status_code!=200: return
            data=resp.json()
            check('request_id',data['request_id']==str(number),label)
            return data
        table={}
        for t in T:
            for c in C:
                name=f'{t}/{c}'
                d=await scan(name,t,c,compare=(t,c)==(10,10))
                if not d: continue
                table[t,c]=d
                validate(name,d,site,full,area_ref,t,c,total)
                print('RESULT',name,summary(d) if c==10 else summary(d)[1],len(d['geojson']['features']),flush=True)
        for t in T:
            for c in C:
                data=table[t,c]
                for k in keys:
                    if k!=cross:
                        check('corridor_invariant',values(data,k)==values(table[t,10],k),t,c,k)
                    if t!=10 and k in [total,cross]:
                        prev=values(table[t-5,c],k)
                        check('tree_monotonic',all(x<=prev.get(sid,0)+1e-6 for sid,x in values(data,k).items()),t,c,k)
                if c!=5:
                    now=values(data,cross)
                    check('corridor_monotonic',all(x<=now.get(sid,0)+1e-6 for sid,x in values(table[t,c-5],cross).items()),t,c)
        first=table[10,10]
        other=await scan('switch',obj=cross,compare=True)
        validate('switch',other,site,full,area_ref,10,10,cross)
        compare_table(first,table)
        compare_table(other,table)
        check('switch_values',all(values(first,k)==values(other,k) for k in keys))
        ids=lambda d,key:{i[key] for g in d['groups'] for i in g['items']}
        check('new_evidence',ids(first,'insight_id')==ids(other,'insight_id') and ids(first,'evidence_id').isdisjoint(ids(other,'evidence_id')) and first['run_id']!=other['run_id'])
        print('geometry total area',first['area_m2'],'full coverage',first['coverage'])
        x,y=site.representative_point().coords[0]
        a,b,e,f=site.bounds
        px,py=next(g for g in layers['parking'] if g.intersection(site).area>0).intersection(site).representative_point().coords[0]
        for label,window in [('inside',box(x-40,y-40,x+40,y+40)),('parking',box(px-16,py-10,px+16,py+10)),
                             ('half',box(a-30,b-30,(a+e)/2,f+30)),('full_box',box(a-50,b-50,e+50,f+50)),
                             ('outside',box(e+100,f+100,e+160,f+160))]:
            d=await scan(label,region=window)
            if not d: continue
            webclip=toweb(site).intersection(toweb(window))
            if not webclip.area:
                check('outside',d['area_m2'] is None and bool(d['area_blocker']) and all(g['status']=='blocked' and not g['items'] for g in d['groups']) and not d['geojson']['features'] and not d['survey'])
                continue
            area=metric(webclip)
            check('clip_flag',d['clipped']==(window.difference(site).area>1e-6),label,d['clipped'])
            validate(label,d,area,references(area,(10,),(10,)),polygons(area),10,10,total)
            print('region',label,round(area.area,3),d['clipped'],summary(d),flush=True)
            if label=='full_box':
                check('enclosing_matches',all(set(values(d,k))==set(values(first,k)) and all(eq(v,values(first,k)[sid],1e-5) for sid,v in values(d,k).items()) for k in keys),summary(d))
        for changes in [dict(tree_radius_m=12),dict(corridor_radius_m=0),dict(objective='invalid'),dict(include_boundary_checks='true'),dict(compare_radii=1),dict(grants={}),dict(selection={'scope':'polygon'})]:
            await scan('invalid',code=422,**changes)
        for role,blocked in [('parking',{keys[2]}),('buildings',set(keys[2:])),('trees',{total,cross}),('roads',{total,cross}),('pedestrian_routes',{cross}),('boundary',set(keys))]:
            less={p for p in grants if p[0]!=cfg.layers[role].dataset_id}
            with patch.object(api,'read_grants',return_value=less):
                d=await scan('restricted '+role)
            if not d: continue
            for k in keys:
                if k in blocked:
                    check('blocked',group(d,k)['status']=='blocked' and not items(d,k) and bool(group(d,k)['blockers']),role,k)
                else:
                    check('unaffected',values(d,k)==values(first,k),role,k)
            if total in blocked: check('blocked_survey',not d['survey'],role)
        print("REQUESTS",number)
    print('PASS',dict(ok))
    print('FAILURES',dict(fail))
asyncio.run(run())
PY
```

## 4. Kiểm tra lại GeoJSON và mã công trình

Đầu ra cuối cùng gồm bộ đếm các điều kiện đạt và bộ đếm các điều kiện sai. Phép đo vùng con chạy ngoài số lượt GeoJSON trong bộ đếm.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, math, httpx, sys
from collections import Counter
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch
import shapely as sh
from shapely.geometry import shape, mapping, box, LineString, Point, Polygon
from pyproj import Transformer
from geospatial_ai.api.app import create_app
from geospatial_ai.api import discovery as api
from geospatial_ai.adapters import qtsc_discovery as ad

root = Path.cwd()
cfg = ad.load_config(root)
grants = api.read_grants(root)
catalog = ad.discovery_catalog(cfg,grants=grants,root=root)
layers = {k: ad.read_layer(cfg,catalog,k,root)[1] for k in cfg.layers}
site = layers["boundary"].iloc[0]
buildings = layers["buildings"]
def convert(geo,src,dst):
    return sh.transform(geo, Transformer.from_crs(src,dst,always_xy=True).transform,interleaved=False)
web = Transformer.from_crs(32648,4326,always_xy=True)
utm = Transformer.from_crs(4326,32648,always_xy=True)
def toweb(g): return sh.transform(g,web.transform,interleaved=False)
def metric(g): return sh.transform(g,utm.transform,interleaved=False)
ok,fail = Counter(),Counter()
def check(k,test,*args):
    (ok if test else fail)[k]+=1
    if not test and fail[k] <= 3: print("FAIL",k,*args)
def eq(a,b,t=1e-6): return abs(a-b)<=t
def val(item,key): return item["metrics"][key]["value"]
def group(resp,key): return next(g for g in resp["groups"] if g["criterion"]==key)
def items(resp,key): return group(resp,key)["items"]
def values(resp,key): return {v["subject_id"]:val(v,key) for v in items(resp,key)}
def ordered(data): return sorted(data,key=lambda i:(-data[i],i))
def ranks(data): return {i:1+sum(v>x for v in data.values()) for i,x in data.items() if x>0}
async def run():
    x,y=site.representative_point().coords[0]
    a,b,e,f=site.bounds
    px,py=next(g for g in layers['parking'] if g.intersection(site).area>0).intersection(site).representative_point().coords[0]
    windows=[box(x-40,y-40,x+40,y+40),box(px-16,py-10,px+16,py+10),box(a-30,b-30,(a+e)/2,f+30),box(a-50,b-50,e+50,f+50)]
    scans=[(t,c,None) for t in (10,15,20) for c in (5,10,15,20)]+[(10,10,w) for w in windows]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)),base_url='http://test') as client:
        for t,c,area in scans:
            sel={'scope':'whole_site'} if area is None else {'scope':'polygon','polygon':mapping(toweb(area))}
            r=await client.post('/discover',json={'request_id':'validity','selection':sel,'include_boundary_checks':True,'tree_radius_m':t,'corridor_radius_m':c})
            assert r.status_code==200
            result=r.json()
            for ftr in result['geojson']['features']:
                geo=shape(ftr['geometry'])
                check('valid_'+ftr['properties']['kind'],geo.is_valid and not geo.is_empty,t,c)
            for group in result['groups']:
                if group['criterion']=='overlap_area':
                    for row in group['items']:
                        mask=site if area is None else metric(toweb(area).intersection(toweb(site)))
                        lot=layers['parking'].loc[row['subject_id']].intersection(mask)
                        keys={k for k,g in buildings.items() if lot.relate_pattern(g,'2********')}
                        src=next(s for s in row['sources'] if s['dataset_id']==cfg.layers['buildings'].dataset_id)
                        check('building_ids',keys==set(src['feature_ids']),t,c)
                        if (t,c)==(10,10) and area is None:
                            overlap=lot.intersection(sh.union_all(buildings.array))
                            p=overlap.representative_point()
                            print('positive control area',round(overlap.area,6),'sources',len(keys))
                            small=box(p.x-2,p.y-2,p.x+2,p.y+2)
                            body={'selection':{'scope':'polygon','polygon':mapping(toweb(small))},'request_id':'subset'}
                            subset=(await client.post('/discover',json=body)).json()
                            got=next(i for g2 in subset['groups'] for i in g2['items'] if i['subject_id']==row['subject_id'])
                            print('subset',val(got,'overlap_area'),val(got,'overlap_share'),small.intersection(overlap).area)
                            check('partial',eq(val(got,'overlap_area'),small.intersection(overlap).area))
    print(dict(ok),dict(fail))
asyncio.run(run())
PY
```
