# QA05 · Cách kiểm tra ngoại tuyến

Ngày 17/12/2026 · [Kết quả và giới hạn](QA05.md) · [12 vùng](QA05-areas.csv) · [40 câu Ask AI](QA05-questions.csv)

Chạy tuần tự tại gốc dự án với bộ demo B06, B08 đã được cấp quyền cục bộ. Giữ nguyên các bảng và tệp quyền. Không cần máy chủ, khóa API, trình duyệt hay SceneView thật.

## Panel và kiểm thử có sẵn

Máy kiểm thử có Node 22.23.3 và dùng các thư viện TypeScript đã có trong bản main bên cạnh. Script nạp component từ dự án hiện tại, thay SceneView bằng đối tượng giả lập, dùng HTTPX ASGI và chặn gọi model. Chạy lệnh Node từ thư mục gốc, sau đó chuyển sang `geospatial-ai/` cho các lệnh Python.

```bash
NODE_PATH="$(realpath ../qtsc_gis_digitaltwin-main/node_modules)" node scripts/test-spatial-insights.cjs --local-api
cd geospatial-ai
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short -rs tests/test_qtsc_energy.py tests/test_energy_discovery.py tests/test_energy_api.py
```

## Chọn vùng chỉ chạm mép

Dùng trực tiếp các cạnh WGS84 mà API trả về. Mỗi dòng in mã, cờ công trình xuất hiện khi ở ngoài, chạm, cắt vào và diện tích giao sau chuyển hệ. Mẫu đúng là `0 0 1`. Mỗi ca chạm bị đưa vào kết quả được gửi lại hai lần để xác minh. Câu lệnh có thể kết thúc thành công dù vẫn tái hiện lỗi.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx
import shapely as sh
from shapely.geometry import mapping,shape
from pyproj import Transformer
from math import dist
from geospatial_ai.api.app import app,ROOT
from geospatial_ai.adapters.qtsc_energy import verified_inputs,FOLDER
data=verified_inputs(ROOT / FOLDER, ROOT)
utm=Transformer.from_crs(4326,32648,always_xy=True)
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        async def scan(sel):
            r=await c.post("/discover/energy",json={"request_id":"touch","selection":sel})
            assert r.status_code==200,r.status_code
            return r.json()
        d=await scan({"scope":"whole_site"})
        shapes={f["id"]:shape(f["geometry"]) for f in d["geojson"]["features"]}
        count=0
        for key,g in sorted(shapes.items()):
            if key=="scope" or g.geom_type!="Polygon": continue
            coords=list(sh.orient_polygons(g).exterior.coords)
            a,b=max(zip(coords,coords[1:]),key=lambda p:dist(*p))
            v=(b[1]-a[1],a[0]-b[0])
            def strip(offset):
                return sh.Polygon([(p[0]+k*v[0],p[1]+k*v[1]) for p,k in [(a,offset),(b,offset),(b,.08),(a,.08)]])
            sel=strip(0)
            if not sel.touches(g) or not shapes["scope"].contains(sel): continue
            outcomes=[]
            for offset in [1e-4,0,-1e-4]:
                zone=strip(offset)
                expected=g.intersection(zone).area>0
                assert expected==(offset<0)
                r=await scan({"scope":"polygon","polygon":mapping(zone)})
                outcomes.append(int(key in {b["building_id"] for b in r["buildings"]}))
            metric=sh.transform(sel,utm.transform,interleaved=False)
            sliver=metric.intersection(data.buildings.loc[key]).area
            print(key,*outcomes,sliver)
            assert outcomes[0]==0 and outcomes[2]==1
            if outcomes[1]:
                for repeat in range(2):
                    r=await scan({"scope":"polygon","polygon":mapping(sel)})
                    assert key in {b["building_id"] for b in r["buildings"]}
            count+=1
            if count==12: break
        assert count==12
asyncio.run(main())
PY
```

## Nguồn, công trình, thứ hạng và hỏi đáp

Để thuận tiện chạy lại, khối sau ghép ba phép thử đã chạy riêng, chỉ nạp cùng một bảng đã xác minh một lần. Chạy trong tiến trình Python mới. Các câu hỏi và nhãn được ghi trực tiếp để không cần đọc dữ liệu kiểm thử ngoài dự án. So khớp thông báo với bộ lọc thực tế trước khi đánh giá bộ lọc đó có trả lời đúng ý hay không.

- Dòng vùng có thứ tự cột như [bảng vùng](QA05-areas.csv). Mã `cellij` dùng i từ tây sang đông, j từ nam lên bắc.
- Với câu hỏi, mỗi dòng in số thứ tự, lựa chọn mong đợi, lựa chọn thực tế và trạng thái. Dòng `mismatch` chỉ ra khác biệt đã gửi lại một lần. Kết luận dựa vào các khác biệt này, không dựa riêng vào mã thoát của chương trình.
- Phần cuối kiểm tra thêm thứ tự điện lưới, số công trình đúng ngưỡng và các cách diễn đạt tương đương. Không cộng các câu đối chứng này vào mẫu 40 câu.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx, csv
from collections import Counter
from decimal import Decimal as D
from geospatial_ai.api.app import ROOT, app
from geospatial_ai.adapters.qtsc_energy import FOLDER, TABLE, verified_inputs, read_layer
from geospatial_ai.orchestration import assistant
async def offline(*args,**kwargs):
    raise AssertionError("Model calls are disabled")
assistant.propose = offline
def local():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")

data = verified_inputs(ROOT / FOLDER,ROOT)
with (ROOT / FOLDER / TABLE).open() as stream:
    raw = list(csv.DictReader(stream))
rows = {r['building_id']:r for r in raw}
assert len(raw)==len(rows)==len(data.buildings)==209 and set(rows)==set(data.buildings.index)
values = {}
for key,r in rows.items():
    assert r["status"] == "simulated" and r["day_local"]=="2026-12-15"
    kwh, renew = int(r["energy_kwh_day"]),int(r["renewable_percent"])
    assert 500<=kwh<=14000 and 0<=renew<=45 and D(r["grid_kg_co2_per_kwh"])==D("0.42")
    grid100 = kwh*(100-renew)
    carbon100 = (grid100*42+50)//100
    assert grid100==D(r["grid_kwh_day"])*100 and carbon100==D(r["co2_kg_day"])*100
    values[key] = {"energy":kwh,"co2":carbon100/100}
limits = {"energy":(10000,12000,"kWh/day"),"co2":(3500,4500,"kg CO₂/day")}
def result(key,metric,ids):
    warn,high,unit = limits[metric]
    v = values[key][metric]
    rank = 1+sum(values[i][metric]>v for i in ids)
    level = "high" if v>=high else "warning" if v>=warn else "normal"
    threshold = high if level=="high" else warn
    ref = "high" if level=="high" else "warning"
    msg = f"the {ref} threshold of {threshold:,.2f} {unit}."
    reason = ("At " if v==threshold else f"{abs(v-threshold):,.2f} {unit} {'above' if v>threshold else 'below'} ")+msg
    return dict(value=v, rank=rank, level=level, threshold=threshold, reason=reason)
import shapely as sh
from shapely.geometry import mapping, shape
from pyproj import Transformer
_,boundary = read_layer(data.config,data.catalog,"boundary",ROOT)
site=boundary.iloc[0]
web=Transformer.from_crs(32648,4326,always_xy=True)
def geo(g):
    return sh.transform(g,web.transform,interleaved=False)
async def test():
    x,y=site.centroid.coords[0]
    cases=[("site",None)]
    for i,dx in enumerate((-300,0,300)):
        for j,dy in enumerate((-300,0,300)):
            cases.append((f"cell{i}{j}",sh.box(x+dx-150,y+dy-150,x+dx+150,y+dy+150)))
    t=data.buildings.loc["B137"].representative_point()
    cases += [("partial",sh.box(t.x-1,t.y-1,t.x+1,t.y+1)),("outside",sh.box(x+2000,y+2000,x+2100,y+2100))]
    async with local() as c:
        for tag,box in cases:
            sel = dict(scope="whole_site") if box is None else dict(scope="polygon",polygon=mapping(geo(box)))
            r=await c.post('/discover/energy',json=dict(request_id=tag,selection=sel))
            assert r.status_code==200,(tag,r.status_code)
            d=r.json()
            assert d["request_id"]==tag and d["day_local"]=="2026-12-15" and "simulated" not in r.text.lower()
            scope=site if box is None else site.intersection(box)
            keys={i for i,g in data.buildings.items() if g.intersection(scope).area>0}
            assert {b["building_id"] for b in d["buildings"]}==keys and len(d["buildings"])==len(keys)
            shapes={f["id"]:shape(f["geometry"]) for f in d["geojson"]["features"]}
            assert len(shapes)==len(d["geojson"]["features"])
            assert set(shapes)==(keys|{"scope"} if scope.area>0 else set())
            assert all(g.is_valid for g in shapes.values())
            assert (d["area_m2"] is None)==(scope.area==0)
            assert d["clipped"]==bool(scope.area and box is not None and not site.covers(box))
            for m,(lo,hi,_) in limits.items():
                assert d[m+"_limits"]==dict(warning_from=lo,high_from=hi)
            for b in d["buildings"]:
                i=b["building_id"]
                assert shapes[i].contains(sh.Point(b["marker"]))
                assert shapes[i].equals(geo(data.buildings.loc[i]))
                for field in ("grid_kwh_day","renewable_percent","grid_kg_co2_per_kwh"):
                    assert D(str(b[field]))==D(rows[i][field])
                for m in limits:
                    assert b[m]==result(i,m,keys),(tag,m,i)
            counts=[Counter(result(i,m,keys)["level"] for i in keys) for m in limits]
            both=sum(all(result(i,m,keys)["level"]=="high" for m in limits) for i in keys)
            print(tag,len(keys),int(d["clipped"]),*[z[k] for z in counts for k in ("high","warning","normal")],both)
            if tag=="site":
                print("reference",*(result("B137",m,keys) for m in limits))
asyncio.run(test())
# Ask AI cases
cases=[["Show high electricity use at QTSC.","energy/high"],
       ["Show high grid CO2 emissions.","co2/high"],
       ["Top 3 electricity users","energy/all/3"],
       ["Top 2 CO₂ warnings","co2/warning/2"],
       ["Show the top 7 energy alerts.","energy/alerts/7"],
       ["Show normal CO2 levels.","co2/normal"],
       ["Show electricity warnings and high alerts.","energy/alerts"],
       ["Show CO2 alerts.","co2/alerts"],
       ["Show electricity for B137.","energy/all/B137"],
       ["Show grid CO2 for TMA Tower Lab 6.","co2/all/B137"],
       ["Electricity and CO₂ for B137?","co2/all/B137"],
       ["Show electricity and CO2 rankings.","none"],
       ["Show CO2 for B999.","none"],
       ["Show electricity for B137 and B202.","none"],
       ["Show live electricity readings.","none"],
       ["Show CO2 levels in this area.","none"],
       ["How can we reduce grid CO₂?","none"],
       ["Show CO2 sensor data.","none"],
       ["Do not show high electricity usage.","none"],
       ["Which buildings use less than 4000 kWh?","none"],
       ["Which buildings are below the electricity warning threshold?","energy/normal"],
       ["Show electricity use under the warning threshold.","energy/normal"],
       ["Show CO₂ below the warning threshold.","co2/normal"],
       ["Show buildings above the CO2 warning threshold.","co2/alerts"],
       ["Show buildings above the electricity warning threshold.","energy/alerts"],
       ["Show buildings with low electricity usage.","none"],
       ["Show the lowest electricity users.","none"],
       ["Show buildings that aren't high CO2 emitters.","none"],
       ["Please don't show CO2 alerts.","none"],
       ["Please hide CO2 alerts.","none"],
       ["Show CO₂ by building in the selected area.","none"],
       ["Show CO2 inside the polygon.","none"],
       ["Show the top 5 buildings by electricity per m².","none"],
       ["Show energy usage per square meter.","none"],
       ["Show CO2 for building B137 yesterday.","none"],
       ["Show electricity at TMA and B202.","none"],
       ["Show high CO₂ levels inside buildings.","none"],
       ["Show the top 3 buildings by grid electricity consumption.","none"],
       ["Show total electricity consumption for B137.","energy/all/B137"],
       ["Show grid electricity for B137.","none"]]
async def main():
    async with local() as c:
        for i,(question,expected) in enumerate(cases,1):
            async def ask():
                r=await c.post("/assistant",json=dict(request_id="qa05",question=question))
                assert r.status_code==200,(i,r.status_code)
                return r.json()
            d=await ask()
            v=d["energy_view"]
            actual=d["action"]
            msg=d["message"]
            if v:
                m,l,k,t=(v[key] for key in ("metric","level","building_id","top"))
                assert actual=="energy" and d["status"]=="ready_for_tool" and "2026-12-15" in msg
                actual="/".join(str(s) for s in (m,l,k,t) if s is not None)
                if k:
                    assert k in msg
                    for a in (limits if i==11 else [m]):
                        f=result(k,a,rows)
                        assert f"{f['value']:,.2f} {limits[a][2]} (#{f['rank']}, {f['level'].title()})" in msg
                        assert f["reason"] in msg
                else:
                    items = {k:result(k,m,rows) for k in rows}
                    ids = sorted((k for k,f in items.items() if l in ("all",f["level"]) or
                                  l=="alerts" and f["level"]!="normal"),key=lambda k:(items[k]["rank"],k))
                    assert f"{len(ids)} of 209 buildings." in msg
                    if t and t<len(ids):
                        ids=[k for k in ids if items[k]["rank"]<=items[ids[t-1]]["rank"]]
                    for k in ids[:5]:
                        assert f"#{items[k]['rank']} {k} ({items[k]['value']:,.2f})" in msg
            print(i,expected,actual,d["status"])
            if actual!=expected:
                assert (await ask())==d
                print(" mismatch",msg[:175])
asyncio.run(main())
# Additional controls
for field in ("energy_kwh_day","grid_kwh_day","co2_kg_day"):
    leaders=sorted(rows,key=lambda k:-D(rows[k][field]))[:3]
    print(field,[(k,rows[k][field]) for k in leaders])
for m in limits:
    w,h,_=limits[m]
    print(m,"at limits",sum(v[m] in (w,h) for v in values.values()),"above warning",sum(v[m]>w for v in values.values()))
for k in ["B003","B005","B007","B009","B011"]:
    print(k,*[result(k,m,rows)["level"] for m in limits])
async def test():
    async with local() as c:
        for q in ("Show electricity per m².","Show electricity per square meter.",
                  "Show indoor CO2 levels.","Show CO2 levels inside buildings in ppm.",
                  "Show indoor CO₂ levels inside buildings.","Show the top 3 buildings by grid electricity consumption.",
                  "Show CO2 for B137.","Show grid electricity for B137.",
                  "Show electricity use for B137.","Show electricity use per m2.",
                  "Show grid kWh for B137.","Show high electricity use and CO2 at B137."):
            r=await c.post("/assistant",json={"request_id":"check","question":q})
            d=r.json()
            print(q,d.get("status",r.status_code),d.get("message","")[:210])
asyncio.run(test())
PY
```
