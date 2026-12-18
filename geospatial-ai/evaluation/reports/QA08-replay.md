# QA08 · Cách tái lập ngoại tuyến

[Xem kết quả](QA08.md). Chạy riêng từng khối theo thứ tự trong geospatial-ai với môi trường Python và quyền dữ liệu cục bộ đã có. Không khởi động dịch vụ. Các yêu cầu dùng HTTPX ASGI trong bộ nhớ. Chỉ khối đầu thay lớp đọc bằng dữ liệu tổng hợp trong tiến trình. Khối lưới và bóng dùng số liệu tự dựng. Không dùng tài khoản, khóa, LLM hoặc mạng.

Các phép đo kiểm tra cả ca lỗi QA08 và các đối chứng bằng assert. So sánh đầu ra với cột after trong hai bảng CSV. Cột before ghi nhận kết quả trước sửa.

## 1. Hồi quy Python sau sửa

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short -rs
```

## 2. Discover trên hình học tổng hợp

Kiểm tra 12 tổ hợp bán kính, sau đó bảy lượt dịch mép. Đích là boundary mismatches [] và không có lỗi kiểm tra tự động. Ba chỉ số 2, 3, 4 là cùng một ca chạm lặp lại.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
import asyncio
from unittest.mock import patch
import geopandas as gpd
import httpx
import shapely as sh
from shapely.affinity import translate
from shapely.geometry import box, mapping, shape, LineString, Point
from pyproj import Transformer
from geospatial_ai.api.app import ROOT, create_app
from geospatial_ai.orchestration import discovery
from geospatial_ai.spatial.discovery import area_intersections

web = Transformer.from_crs(32648,4326,always_xy=True)
utm = Transformer.from_crs(4326,32648,always_xy=True)
def shift(g):
    return translate(g,678000,1200300)
def project(g):
    return sh.transform(shift(g),web.transform,interleaved=False)
def metric(g):
    return sh.transform(g,utm.transform,interleaved=False)
def line(x1,y1,x2,y2):
    return LineString([(x1,y1),(x2,y2)])
fixture = {
    "boundary":{"site":box(0,0,200,200)},
    "buildings":{"wing":box(20,100,40,210)},
    "parking":{"lot":box(10,100,55,120)},
    "roads":{"road":line(10,60,190,60)},
    "trees":{"tree":Point(100,60)},
    "pedestrian_routes":{"route":line(55,30,55,90)},
}
def read(config,catalog,role,root):
    spec, = catalog.query(config.requirement(role)).candidates
    return spec,gpd.GeoSeries({k:shift(g) for k,g in fixture[role].items()},crs=32648)

async def main():
    with patch.object(discovery,"read_layer",read):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
            async def scan(key,g,r=10,h=10):
                body=dict(request_id=key,selection=dict(scope="polygon",polygon=mapping(project(g))),
                          include_boundary_checks=True,tree_radius_m=r,corridor_radius_m=h)
                resp=await c.post("/discover",json=body)
                assert resp.status_code==200,(key,resp.status_code)
                d=resp.json()
                assert not d["clipped"] and abs(d["area_m2"]-g.area)<1e-5
                features={f["id"]:f for f in d["geojson"]["features"]}
                assert all(shape(f["geometry"]).is_valid for f in features.values())
                groups={}
                for group in d["groups"]:
                    kind=group["criterion"]
                    assert group["status"]!="blocked"
                    rows={}
                    for item in group["items"]:
                        assert item["rank"]==1
                        val=item["metrics"][kind]["value"]
                        evidence=[features[i] for i in item["feature_ids"]]
                        assert all(f["properties"]["evidence_id"]==item["evidence_id"] for f in evidence)
                        shapes=[metric(shape(f["geometry"])) for f in evidence]
                        sizes=[s.area if kind.endswith("area") else s.length for s in shapes]
                        assert abs(sum(sizes)-val)<1e-5
                        rows[item["subject_id"]]=val
                    groups[kind]=rows
                return groups
            for r in (10,15,20):
                for h in (5,10,15,20):
                    groups=await scan(f"road-{r}-{h}",box(20,40,180,80),r,h)
                    assert abs(groups["total_gap"]["road"]-(160-2*r))<1e-6
                    assert abs(groups["corridor_gap"]["road"]-2*h)<1e-6
            print("orthogonal road and corridor: 12 pairs passed")
            building=fixture["buildings"]["wing"]
            layer=gpd.GeoSeries({"wing":shift(building)},crs=32648)
            errors=[]
            for i,dx in enumerate((-0.01,-0.001,0,0,0,0.001,0.01)):
                area=box(40+dx,100,50,120)
                expected=dx<0
                assert (area.intersection(building).area>0)==expected
                groups=await scan("edge-"+str(i),area)
                lot=groups["overlap_area"]
                outside=groups["outside_area"]
                assert bool(lot)==expected and abs(lot.get("lot",0)-max(0,-dx)*20)<1e-6
                if outside:
                    assert abs(outside["wing"]-200)<1e-6
                back=metric(project(area))
                selected="wing" in area_intersections(layer,back).index
                assert selected==expected
                if bool(outside)!=expected:
                    errors.append(i)
                print("edge",i,dx,"raw_m2",back.intersection(shift(building)).area,
                      "lot",lot,"building_filter",selected,"outside",outside)
            print("boundary mismatches",errors)
            assert not errors
asyncio.run(main())
PY
```

## 3. Đối chiếu hai luồng trên QTSC

Mỗi nhà lấy cạnh dài nhất thỏa điều kiện. Với nhà vượt ranh, quét thêm mọi cạnh đủ điều kiện rồi gọi hai API cho một cạnh mỗi nhà, ưu tiên cạnh gây sai. Các cột 0, 1, 2 chỉ ba vị trí ngoài, chạm và cắt vào. Đích là filter_correct bằng sampled, false_hit bằng 0 và outside_m2 chỉ xuất hiện khi expected đúng.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
import asyncio, math, httpx
from collections import Counter
from itertools import pairwise
import shapely as sh
from shapely.geometry import mapping, shape
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.adapters import qtsc_discovery as ad
from geospatial_ai.spatial.anomaly import boundary_crossings
from geospatial_ai.spatial.discovery import area_intersections

cfg=ad.load_config(ROOT)
catalog=ad.discovery_catalog(cfg,grants=read_grants(ROOT),root=ROOT)
site=ad.read_layer(cfg,catalog,"boundary",ROOT)[1].iloc[0]
buildings=ad.read_layer(cfg,catalog,"buildings",ROOT)[1]
web=Transformer.from_crs(32648,4326,always_xy=True)
utm=Transformer.from_crs(4326,32648,always_xy=True)
def toweb(g): return sh.transform(g,web.transform,interleaved=False)
def metric(g): return sh.transform(g,utm.transform,interleaved=False)
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
        async def query(path,body):
            r=await c.post(path,json=dict(request_id="qa08",**body))
            assert r.status_code==200,(path,r.status_code)
            return r.json()
        whole=await query("/discover/energy",dict(selection=dict(scope="whole_site")))
        polygons={f["id"]:shape(f["geometry"]) for f in whole["geojson"]["features"]}
        border=polygons.pop("scope")
        assert len(polygons)==len(buildings)==209 and border.equals(toweb(site))
        crossings={k for k,g in buildings.items() if any(
            p.area > p.intersection(site).area + 1e-6 and p.intersection(site).area>1e-6
            for p in sh.get_parts(g))}
        print("crossings",len(crossings))
        stats=Counter()
        samples={}
        for key,geo in sorted(polygons.items()):
            if geo.geom_type!="Polygon": continue
            coords=sh.orient_polygons(geo).exterior.coords
            for a,b in sorted(pairwise(coords),key=lambda p:-math.dist(*p)):
                v=(b[1]-a[1],a[0]-b[0])
                def strip(offset):
                    return sh.Polygon([(p[0]+k*v[0],p[1]+k*v[1])
                                       for p,k in [(a,offset),(b,offset),(b,.08),(a,.08)]])
                zones=[strip(offset) for offset in (1e-4,0,-1e-4)]
                if not all(border.contains(z) for z in zones) or not zones[1].touches(geo):
                    continue
                if [z.intersection(geo).area>0 for z in zones]!=[False,False,True]:
                    continue
                layer=buildings.loc[[key]]
                if key not in samples:
                    hits=[key in area_intersections(layer,metric(z)).index for z in zones]
                    stats["sampled"]+=1
                    stats["filter_correct"]+=hits==[False,False,True]
                    samples[key]=(zones,False)
                if key not in crossings: break
                stats["crossing_edges"]+=1
                hit=bool(boundary_crossings(site,metric(zones[1]),layer)[1])
                stats["false_hit"]+=int(hit)
                if hit and not samples[key][1]:
                    samples[key]=(zones,True)
        print("edges",dict(stats),"crossing subjects sampled",len(crossings & samples.keys()))
        assert stats["sampled"]==stats["filter_correct"]==209
        assert stats["crossing_edges"]==14 and stats["false_hit"]==0
        assert len(crossings & samples.keys())==3
        for key in sorted(crossings & samples.keys()):
            zones,flag=samples[key]
            for i,zone in enumerate(zones):
                repeats=3 if i==1 and flag else 1
                for rep in range(repeats):
                    sel=dict(scope="polygon",polygon=mapping(zone))
                    report=await query("/discover",dict(selection=sel,include_boundary_checks=True))
                    energy=await query("/discover/energy",dict(selection=sel))
                    assert not report["clipped"] and not energy["clipped"]
                    assert abs(report["area_m2"]-energy["area_m2"])<1e-6
                    group=next(g for g in report["groups"] if g["criterion"]=="outside_area")
                    assert group["status"]!="blocked"
                    row=next((r for r in group["items"] if r["subject_id"]==key),None)
                    found=key in {r["building_id"] for r in energy["buildings"]}
                    assert found==bool(row)==(i==2)
                    print("real",key,i,rep,"expected",i==2,"outside_m2",
                          row["metrics"]["outside_area"]["value"] if row else None,
                          "energy",found,"raw_m2",buildings.loc[key].intersection(metric(zone)).area)
asyncio.run(main())
PY
```

## 4. Kiểm tra từng cạnh qua Discover

Đối chiếu QA08-edges.csv theo thứ tự vòng ngoài của polygon do API trả sau khi định hướng ngược chiều kim đồng hồ, đánh số từ 0. Ba cờ phải là 0 0 1. Dòng cuối khi đạt phải là 0 0 14 trên cùng bộ dữ liệu.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
import asyncio, math, httpx
from collections import Counter
from itertools import pairwise
import shapely as sh
from shapely.geometry import mapping, shape
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.adapters import qtsc_discovery as ad
from geospatial_ai.spatial.anomaly import boundary_crossings
from geospatial_ai.spatial.discovery import area_intersections

cfg=ad.load_config(ROOT)
catalog=ad.discovery_catalog(cfg,grants=read_grants(ROOT),root=ROOT)
site=ad.read_layer(cfg,catalog,"boundary",ROOT)[1].iloc[0]
buildings=ad.read_layer(cfg,catalog,"buildings",ROOT)[1]
web=Transformer.from_crs(32648,4326,always_xy=True)
utm=Transformer.from_crs(4326,32648,always_xy=True)
def toweb(g): return sh.transform(g,web.transform,interleaved=False)
def metric(g): return sh.transform(g,utm.transform,interleaved=False)
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
        async def query(path,body):
            r=await c.post(path,json=dict(request_id="qa08",**body))
            assert r.status_code==200,(path,r.status_code)
            return r.json()
        whole=await query("/discover/energy",dict(selection=dict(scope="whole_site")))
        polygons={f["id"]:shape(f["geometry"]) for f in whole["geojson"]["features"]}
        border=polygons.pop("scope")
        assert len(polygons)==len(buildings)==209 and border.equals(toweb(site))
        crossings={k for k,g in buildings.items() if any(
            p.area > p.intersection(site).area + 1e-6 and p.intersection(site).area>1e-6
            for p in sh.get_parts(g))}
        print("crossings",len(crossings))
        counts=Counter()
        for key in sorted(crossings):
            g=sh.orient_polygons(polygons[key])
            assert g.geom_type=="Polygon"
            source=buildings.loc[key]
            expected_outside=source.area-source.intersection(site).area
            for i,(a,b) in enumerate(pairwise(g.exterior.coords)):
                v=(b[1]-a[1],a[0]-b[0])
                def strip(k):
                    return sh.Polygon([(p[0]+s*v[0],p[1]+s*v[1])
                                       for p,s in [(a,k),(b,k),(b,.08),(a,.08)]])
                zones=[strip(k) for k in (1e-4,0,-1e-4)]
                if not all(border.contains(z) for z in zones) or not zones[1].touches(g):
                    continue
                if [z.intersection(g).area>0 for z in zones]!=[False,False,True]:
                    continue
                hits=[]
                for pos,z in enumerate(zones):
                    sel=dict(scope="polygon",polygon=mapping(z))
                    d=await query("/discover",dict(selection=sel,include_boundary_checks=True))
                    group=next(gr for gr in d["groups"] if gr["criterion"]=="outside_area")
                    assert group["status"]!="blocked" and not d["clipped"]
                    item=next((r for r in group["items"] if r["subject_id"]==key),None)
                    hits.append(int(bool(item)))
                    if item:
                        value=item["metrics"]["outside_area"]["value"]
                        assert abs(expected_outside-value)<1e-6
                        features={f["id"]:f for f in d["geojson"]["features"]}
                        evidence=[shape(features[j]["geometry"]) for j in item["feature_ids"]]
                        assert all(p.is_valid for p in evidence)
                        assert abs(sum(metric(p).area for p in evidence)-value)<1e-5
                    counts[pos]+=int(bool(item))
                print(key,i,*hits,metric(zones[1]).intersection(source).area)
                assert hits==[0,0,1],(key,i,hits)
                if key=="B150" and i==25:
                    # Recheck the original failing edge with both APIs.
                    for rep in range(3):
                        sel=dict(scope="polygon",polygon=mapping(zones[1]))
                        report=await query("/discover",dict(selection=sel,include_boundary_checks=True))
                        energy=await query("/discover/energy",dict(selection=sel))
                        group=next(gr for gr in report["groups"] if gr["criterion"]=="outside_area")
                        assert group["status"]!="blocked"
                        assert not any(r["subject_id"]==key for r in group["items"])
                        assert not any(r["building_id"]==key for r in energy["buildings"])
                    print("B150 edge 25: three paired checks passed")
        assert counts[2]==14
        print("outside, touch, inside",counts[0],counts[1],counts[2])
asyncio.run(main())
PY
```

## 5. Trung điểm và tìm vị trí thay thế

Cạnh lấy từ GeoJSON /analyze, đánh số từ 0. Đối chiếu QA08-midpoints.csv. Đích metric_ok là 45. Trung điểm WGS84 phải có web_review bằng 15 và search_blocked bằng 17, bao gồm hai lượt lặp bổ sung trên cạnh 14. Không coi trạng thái pass của điều kiện ranh là kết luận đạt toàn bộ đề xuất.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
import asyncio, math, httpx
from collections import Counter
from itertools import pairwise
import shapely as sh
from shapely.geometry import shape
from pyproj import Transformer
from geospatial_ai.api.app import create_app, ROOT
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.adapters import qtsc_discovery as ad
cfg=ad.load_config(ROOT)
catalog=ad.discovery_catalog(cfg,grants=read_grants(ROOT),root=ROOT)
site=ad.read_layer(cfg,catalog,"boundary",ROOT)[1].iloc[0]
web=Transformer.from_crs(32648,4326,always_xy=True)
utm=Transformer.from_crs(4326,32648,always_xy=True)

async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ROOT)),base_url="http://test") as c:
        async def check(p,search=False):
            body=dict(point=dict(type="Point",coordinates=p),request_id="qa08")
            if search: body["question"]="Find a better spot nearby."
            else: body["action"]="evaluate_utility_pole"
            resp=await c.post("/analyze",json=body)
            assert resp.status_code==200
            d=resp.json()
            assert d["measurement_crs"]=="EPSG:32648"
            assert all(shape(f["geometry"]).is_valid for f in d["geojson"]["features"])
            status=d["checks"]["site"]["status"]
            if status!="pass":
                assert all(d["checks"][k]["status"]=="unknown" for k in ("utility_2d","building_2d"))
            return status,d
        origin=site.representative_point()
        _,d=await check(web.transform(origin.x,origin.y))
        ring=next(shape(f["geometry"]) for f in d["geojson"]["features"] if f["properties"]["kind"]=="boundary")
        assert ring.exterior.is_ccw and ring.equals(sh.transform(site,web.transform,interleaved=False))
        counts=Counter()
        drift=[]
        for i,(a,b) in enumerate(pairwise(ring.exterior.coords)):
            u,v=utm.transform(*a),utm.transform(*b)
            x,y=(u[0]+v[0])/2,(u[1]+v[1])/2
            length=math.dist(u,v)
            nx,ny=-(v[1]-u[1])/length,(v[0]-u[0])/length
            for delta,expected in [(-.001,"fail"),(0,"review"),(.001,"pass")]:
                q=x+delta*nx,y+delta*ny
                assert abs(site.boundary.distance(sh.Point(q))-abs(delta))<1e-8
                status,_=await check(web.transform(*q))
                assert status==expected,(i,delta,status)
                counts["metric_ok"]+=1
            mid=((a[0]+b[0])/2,(a[1]+b[1])/2)
            assert ring.boundary.distance(sh.Point(mid))<1e-12
            e=site.boundary.distance(sh.Point(utm.transform(*mid)))
            status,_=await check(mid)
            assert status=="review",(i,status)
            counts["web_"+status]+=1
            drift.append(e)
            for repeat in range(3 if i==14 else 1):
                s,d=await check(mid,True)
                comparison=d["comparison"]
                assert s=="review" and comparison["status"]=="blocked"
                assert comparison["candidate"] is None and comparison["sampled"]==0
                counts["search_blocked"]+=1
            print("edge",i,"length_m",round(length,3),"offset_mm",round(e*1000,7),status)
        print("pole",dict(counts),"max_mm",1000*max(drift))
        assert counts["metric_ok"]==45 and counts["web_review"]==15
asyncio.run(main())
PY
```

## 6. Ứng viên và phép chiếu bóng

Lưới tổng hợp và khối hộp xoay. Kiểm tra từng trạng thái, từng cặp và từng vectơ dịch, kiểm tra diện tích bằng công thức hình học.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
from math import radians, sin, cos, hypot, tan, dist
from collections import Counter
from itertools import combinations
import geopandas as gpd
from pyproj import Geod, Transformer
from shapely.geometry import Point, box
from shapely.affinity import rotate
from geospatial_ai.spatial.tree_candidates import ScreeningRules, screen_candidates
from geospatial_ai.spatial.tree_shade import Sun, building_shadow, grid_convergence

def layer(values):
    return gpd.GeoSeries(values,crs=32648)
rules=ScreeningRules(version="qa08",source="Synthetic grid",grid_step_m=1,
                     pit_radius_m=0.5,field_checks=("Check utilities.",))
stats=Counter()
for delta in (-.001,0,.001):
    start=0.5+delta
    # Adjacent strips share a seam and the planting pit can straddle it.
    zones=layer({"L":box(start,0,9,4),"R":box(9,0,18,4)})
    walks=layer({"L":box(0,-1,9,0),"R":box(9,-1,18,0)})
    trees=layer({"T":Point(2+delta,1)})
    screen=screen_candidates(zones,walks,trees,requested=2,rules=rules,
                              strip_width_m=2,existing_radius_m=3,proposed_radius_m=3)
    eligible={}
    assert len(screen.candidates)==90
    for x in range(1,19):
        for y in range(5):
            key=f"g1:{x}:{y}"
            hit=screen.candidates[key]
            edge=min(x-start,18-x,y,4-y)
            gap=hypot(x-(2+delta),y-1)
            state=("rejected" if edge<.5 or gap<6 else "unverified" if y>2 else "eligible_demo")
            assert hit.state==state and hit.segment_id==("L" if x<=9 else "R")
            assert max(abs(edge-hit.edge_m),abs(gap-hit.existing_distance_m),
                       abs(y-hit.sidewalk_distance_m))<1e-8
            if state=="eligible_demo": eligible[key]=(x,y)
            stats[state]+=1
    for a,b in combinations(eligible,2):
        expected=dist(eligible[a],eligible[b])>=6
        try:
            screen.validate_layout((a,b))
            actual=True
        except ValueError:
            actual=False
        assert expected==actual
        stats["pair_pass" if expected else "pair_reject"]+=1
print("grid",dict(stats))

# Derive a unit vector from two geodesic endpoints instead of meridian convergence.
geod=Geod(ellps="WGS84")
project=Transformer.from_crs(4326,32648,always_xy=True)
x,y=678000,1200300
lon,lat=Transformer.from_crs(32648,4326,always_xy=True).transform(x,y)
origin=Point(x,y)
errors=[]
for az in (0,37,90,123,180,228,270,319):
    def endpoint(angle):
        return project.transform(*geod.fwd(lon,lat,angle,5)[:2])
    toward=endpoint(az)
    away=endpoint(az+180)
    for elevation in (20,45,75,90):
        height=12
        length=0 if elevation==90 else height/tan(radians(elevation))
        dx,dy=[(a-b)*length/dist(away,toward) for a,b in zip(away,toward)]
        sun=Sun(az,elevation,grid_convergence(origin))
        diff=dist((dx,dy),sun.offset(height))
        assert diff<1e-6
        for angle in (0,31,73):
            building=rotate(box(x-6,y-4,x+6,y+4),angle)
            shade=building_shadow(building,height,sun)
            assert shade.is_valid
            u,v=cos(radians(angle)),sin(radians(angle))
            expected=96+8*abs(u*dx+v*dy)+12*abs(-v*dx+u*dy)
            errors.append((diff,abs(shade.area-expected)))
assert max(v for _,v in errors)<1e-5
print("shadow",len(errors),"max_offset_m",max(d for d,_ in errors),
      "max_area_m2",max(v for _,v in errors))
PY
```

## 7. Đối chiếu chọn vùng và xếp hạng điện, CO₂

Cột kết quả lần lượt là góc xoay theo độ, cờ có lỗ, cờ đảo chiều, số nhà và sai số diện tích m². Không ghi tọa độ gốc.

```bash
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -B -u - <<'PY'
import asyncio, csv, math, httpx
from itertools import pairwise
from decimal import Decimal
from pyproj import Transformer
import shapely as sh
from shapely.geometry import shape, mapping
from geospatial_ai.api.app import app,ROOT
from geospatial_ai.adapters.qtsc_energy import verified_inputs, FOLDER, TABLE, read_layer

inputs=verified_inputs(ROOT / FOLDER,ROOT)
_,edges=read_layer(inputs.config,inputs.catalog,"boundary",ROOT)
site=edges.iloc[0]
origin=site.centroid
assert site.contains(origin)
x0,y0=origin.coords[0]
radius=origin.distance(site.boundary)
web=Transformer.from_crs(32648,4326,always_xy=True)
with (ROOT / FOLDER / TABLE).open() as source:
    rows={r["building_id"]:r for r in csv.DictReader(source)}
assert set(rows)==set(inputs.buildings.index) and len(rows)==209

def clip_area(points,w,h):
    # Clip a local ring against four half-planes, then sum signed triangles.
    for axis,sign,limit in [(0,1,w),(0,-1,w),(1,1,h),(1,-1,h)]:
        if not points: return 0.
        output=[]
        for a,b in zip(points[-1:]+points[:-1],points):
            da,db=sign*a[axis]-limit,sign*b[axis]-limit
            if (da>0)!=(db>0):
                t=da/(da-db)
                output.append(tuple(p+(q-p)*t for p,q in zip(a,b)))
            if db<=0: output.append(b)
        points=output
    return abs(math.fsum(x*v-y*u for (x,y),(u,v) in pairwise(points+points[:1])))/2

async def main():
    checks=0
    max_error=0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        for angle in (17,43,71):
            a,b=math.cos(math.radians(angle)),math.sin(math.radians(angle))
            def ring(w,h):
                return [web.transform(x0+a*x-b*y,y0+b*x+a*y)
                        for x,y in [(-w,-h),(w,-h),(w,h),(-w,h),(-w,-h)]]
            def area_of(g,w,h):
                value=0.
                for part in sh.get_parts(g):
                    for i,r in enumerate([part.exterior,*part.interiors]):
                        points=[((x-x0)*a+(y-y0)*b,-(x-x0)*b+(y-y0)*a) for x,y in r.coords[:-1]]
                        value+=(1 if i==0 else -1)*clip_area(points,w,h)
                return value
            w,h=radius*.75,radius*.50
            for hole in (False,True):
                expected=set()
                for key,g in inputs.buildings.items():
                    area=area_of(g,w,h)-(area_of(g,w/2,h/2) if hole else 0)
                    assert abs(area)<1e-8 or area>1e-6
                    if area>1e-6: expected.add(key)
                polygon=[ring(w,h)]
                if hole: polygon.append(ring(w/2,h/2)[::-1])
                target_area=4*w*h*(.75 if hole else 1)
                for rev in (False,True):
                    rings=[r[::-1] for r in polygon] if rev else polygon
                    selection=dict(scope="polygon",polygon=dict(type="Polygon",coordinates=rings))
                    r=await c.post("/discover/energy",json=dict(request_id="qa08",selection=selection))
                    assert r.status_code==200,r.status_code
                    data=r.json()
                    ids=[v["building_id"] for v in data["buildings"]]
                    assert set(ids)==expected and len(ids)==len(expected) and not data["clipped"]
                    delta=abs(target_area-data["area_m2"])
                    assert delta<1e-5
                    max_error=max(max_error,delta)
                    geo={f["id"]:shape(f["geometry"]) for f in data["geojson"]["features"]}
                    assert set(geo)==expected|{"scope"} and all(g.is_valid for g in geo.values())
                    for item in data["buildings"]:
                        key=item["building_id"]
                        assert geo[key].contains(sh.Point(item["marker"]))
                        for metric,field in (("co2","co2_kg_day"),("energy","energy_kwh_day")):
                            value=Decimal(rows[key][field])
                            assert Decimal(str(item[metric]["value"]))==value
                            assert item[metric]["rank"]==1+sum(Decimal(rows[k][field])>value for k in expected)
                            checks+=1
                    print("window",angle,int(hole),int(rev),len(expected),delta)
    print("rank_and_value",checks,"max_area_m2",max_error)
asyncio.run(main())
PY
```
