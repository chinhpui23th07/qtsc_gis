# QA04 · Lệnh tái hiện ngoại tuyến

Chạy tuần tự tại `geospatial-ai/` với môi trường Python và dữ liệu B07.2 đã được cấp quyền trên máy. FastAPI chạy trong tiến trình kiểm thử qua ASGI. Không mở cổng, chạy giao diện hoặc dùng khóa LLM. Các khối độc lập. Đối chiếu đầu ra với [báo cáo QA04](QA04.md).

## Kiểm thử có sẵn

```bash
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short -rs tests/test_tree*.py
```

## QA04-01 · So sánh cách ghi khoảng số lượng

Xem trường hỏi tiếp sau khi xác nhận tìm vị trí. Cùng một khoảng số lượng cần được hỏi lại trước khi chọn mục tiêu. Hai lần lặp với ba câu trả lời giúp kiểm tra tính ổn định. Khối này in kết quả để người kiểm thử đối chiếu, không tự coi mã thoát 0 là đạt.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx
from geospatial_ai.api.app import app
from unittest.mock import patch
from geospatial_ai.api import tree_optimization as api

def payload(n=50, hour="12:00"):
    values = [("task","Find new locations"),("metric","Shaded sidewalk area"),
              ("time_window",f"{hour} on 2030-06-01")]
    return dict(request_id="qa04",question=f"I want to plant {n} trees at QTSC to improve the walking experience.",
                answers=[dict(field=k,answer=v) for k,v in values])
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        for n in ("between 5 and 10","5–10","about 20","5 to 10","5-10","10"):
            b = payload(n)
            for k in (1,3,3):
                r = await c.post("/trees/plan",json=dict(b,answers=b["answers"][:k]))
                d=r.json()
                intent=d.get("goal",{}).get("intent",{})
                print(n,k,r.status_code,d.get("field"),d.get("status"),intent.get("stated",{}).get("quantity"))
            if n in ("between 5 and 10","5–10","5 to 10"):
                r = await c.post("/trees/optimize",json=b)
                d=r.json()
                print(n,r.status_code,d.get("requested"),d.get("status"),d.get("solver_status"),[(it["method"],len(it["ids"]),it["added_m2"]) for it in d.get("layouts",[])])
        b=payload("5 to 10")
        b["answers"].insert(1,dict(field="quantity",answer="7"))
        d=(await c.post("/trees/plan",json=b)).json()
        print("explicit",d["status"],d["goal"]["intent"]["stated"]["quantity"])
asyncio.run(main())
PY
```

## Đầu vào, ngày giờ và dữ liệu thiếu

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx
from geospatial_ai.api.app import app
from unittest.mock import patch
from geospatial_ai.api import tree_optimization as api

def payload(n=50, hour="12:00"):
    values = [("task","Find new locations"),("metric","Shaded sidewalk area"),
              ("time_window",f"{hour} on 2030-06-01")]
    return dict(request_id="qa04",question=f"I want to plant {n} trees at QTSC to improve the walking experience.",
                answers=[dict(field=k,answer=v) for k,v in values])
async def test():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        async def check(label,b,route="plan"):
            res = await c.post("/trees/"+route,json=b)
            d=res.json()
            s=d.get("goal",{}).get("intent",{}).get("stated",{})
            print(label,res.status_code,d.get("status"),d.get("field"),(s.get("quantity") or {}).get("value"),s.get("time_window"))
            assert "geojson" not in d and "layouts" not in d
        for k in range(4):
            b=payload()
            b["answers"]=b["answers"][:k]
            await check("step"+str(k),b)
        for hour in ("06:59","07:00","07:01","17:59","18:00","18:01","24:00"):
            await check(hour,payload(hour=hour))
        for n in ("0","-5","1.5","2,000","3 or 5","up to 10","5 to 10","10","50","10000"):
            b=payload(n)
            b["answers"]=[]
            await check(n,b)
        for n in ("0","-5","1.5","2,000","3 or 5","up to 10","5 to 10","10","50","10000"):
            await check(n,payload(n))
        b=payload()
        b["answers"][1]["answer"]="Shaded person-minutes"
        b["answers"][2]["answer"]="11:00 to 14:00 on 2030-06-01"
        await check("people",b,"optimize")
        await check("order",dict(payload(),answers=payload()["answers"][1:]),"optimize")
        await check("incomplete",dict(payload(),answers=[]),"optimize")
        await check("wrongDate",payload(hour="06:59"),"optimize")
        await check("extra",dict(payload(),seed=7),"optimize")
        for s in ("12:00 on 2030-06-01 UTC","12:00 on 2030-06-01+02:00","12:00 on 2030-06-01 and 15:00","12:00 on 2030-06-02"):
            b=payload()
            b["answers"][2]["answer"]=s
            await check(s,b)
asyncio.run(test())
PY
```

## Biến thể số lượng và yêu cầu vượt số vị trí

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx
from geospatial_ai.api.app import app
from unittest.mock import patch
from geospatial_ai.api import tree_optimization as api

def payload(n=50, hour="12:00"):
    values = [("task","Find new locations"),("metric","Shaded sidewalk area"),
              ("time_window",f"{hour} on 2030-06-01")]
    return dict(request_id="qa04",question=f"I want to plant {n} trees at QTSC to improve the walking experience.",
                answers=[dict(field=k,answer=v) for k,v in values])
from importlib.metadata import version
import sys
print(sys.version.split()[0],*(k+"="+version(k) for k in ("shapely","pyproj","geopandas","fastapi","httpx","pytest")))
async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        for n in ("0","-5","1.5","2,000","3 or 5","up to 10","5 to 10","5-10","5–10","about 20","at least 20","no more than 20","between 5 and 10","5 or 10 or 15","5.0","10"):
            b=payload(n)
            b["answers"]=b["answers"][:1]
            r=await c.post("/trees/plan",json=b)
            d=r.json()
            s=d.get("goal",{}).get("intent",{}).get("stated",{})
            print(n,r.status_code,d.get("field"),s.get("quantity"),s.get("constraints"))
        b=payload(10000)
        r=await c.post("/trees/optimize",json=b)
        d=r.json()
        print(r.status_code,d.get("status"),d.get("eligible"),d.get("solver_status"),d.get("best_methods"),d.get("upper_m2"))
        assert d["solver_status"]=="insufficient_candidates"
        assert not d["geojson"]["features"] and not d["best_methods"] and d["upper_m2"] is None
        for row in d["layouts"]:
            print(row["method"],row["placed"])
            assert not row["ids"] and row["added_m2"] is row["after_m2"] is None
asyncio.run(main())
PY
```

## Đối chiếu bộ giải bằng duyệt tổ hợp

```bash
.venv/bin/python -B -u - <<'PY'
from collections import Counter
from itertools import combinations
from math import fsum, dist
from random import Random
from geospatial_ai.optimization.tree_sites import TreeProblem
from geospatial_ai.optimization.tree_solver import pack, solve

rng = Random(17122026)
stats = {k: Counter() for k in (1, 10000)}
cases = ties = wins = 0
for n in range(1, 13):
    for rep in range(24):
        xy = rng.sample([(x,y) for x in range(16) for y in range(16)], n)
        edges = [set() for i in range(n)]
        for i,j in combinations(range(n), 2):
            if (dist(xy[i],xy[j]) < 6 if rep % 2 == 0 else rng.random() < 0.4):
                edges[i].add(j)
                edges[j].add(i)
        gains = tuple(0 if rep < 2 else rng.randrange(8)/3 for i in range(n))
        p = TreeProblem(tuple(map(str,range(n))), gains, tuple(map(frozenset,edges)))
        for count in range(1,n+2):
            cases += 1
            scores = {frozenset(s):fsum(gains[i] for i in s)
                      for s in combinations(range(n),count)
                      if all(j not in edges[i] for i,j in combinations(s,2))}
            opt = max(scores.values(),default=None)
            ties += list(scores.values()).count(opt) > 1
            g = pack(p,count)
            start = g if len(g)==count else ()
            wins += bool(start and scores[frozenset(start)] < opt)
            for budget in stats:
                r = solve(p,count,initial=start,node_limit=budget)
                stats[budget][r.status] += 1
                assert r.nodes <= budget
                if r.selected is not None:
                    score = scores[frozenset(r.selected)]
                    assert len(r.selected)==count and score <= opt <= r.upper_m2
                    assert not start or score >= scores[frozenset(start)]
                if r.status == 'optimal':
                    assert r.selected and score == opt == r.upper_m2
                elif r.status in ('infeasible','insufficient_candidates'):
                    assert opt is None and r.selected is r.upper_m2 is None
                    assert (count>n) == (r.status=='insufficient_candidates')
                else:
                    assert budget==1 and r.status==('feasible' if r.selected else 'unconfirmed')
                    assert opt is None or opt <= r.upper_m2
                    assert not start or r.selected
print(cases,ties,wins,stats)
p = TreeProblem(tuple("ABCD"),(9,6,6,1),tuple(map(frozenset,((1,2),(0,),(0,),()))))
g = pack(p,2)
r = solve(p,2,initial=g)
print(g,r)
assert g == (0,3) and set(r.selected)=={1,2} and r.upper_m2==12
PY
```

## Ba kịch bản QTSC và xác minh dữ liệu

Các hàm bao gọi lại mã gốc để lấy các lớp đầu vào, hiện trạng và hình bóng mẫu trong bộ nhớ. Đọc chỉ số `invalid` trước khi dùng `make_valid` cho phép hợp hình đối chứng. Chỉ chấp nhận kết quả hình học nếu bộ đếm này rỗng. Thử rút quyền bằng cách thay kết quả đọc quyền trong đúng một yêu cầu mỗi kịch bản. Tệp quyền gốc giữ nguyên.

```bash
.venv/bin/python -B -u - <<'PY'
import asyncio, httpx
from geospatial_ai.api.app import app
from unittest.mock import patch
from geospatial_ai.api import tree_optimization as api

def payload(n=50, hour="12:00"):
    values = [("task","Find new locations"),("metric","Shaded sidewalk area"),
              ("time_window",f"{hour} on 2030-06-01")]
    return dict(request_id="qa04",question=f"I want to plant {n} trees at QTSC to improve the walking experience.",
                answers=[dict(field=k,answer=v) for k,v in values])
import shapely as sh
from shapely.geometry import shape
from shapely.affinity import translate
from pyproj import Transformer
from math import dist, fsum
from itertools import combinations
from collections import Counter
from geospatial_ai.orchestration import tree_shade as source

project = Transformer.from_crs(4326,32648,always_xy=True)
original = source.load_tree_inputs
def capture(*args,**kwargs):
    global layers
    inputs = original(*args,**kwargs)
    layers = inputs.layers
    return inputs

original_compare = api.compare_trees
def compare(*args,**kwargs):
    global scene, template
    run = args[0]
    scene, template = run.scene,run.template_shadow
    return original_compare(*args,**kwargs)

def audit(data,n):
    items = data["geojson"]["features"]
    invalid = Counter()
    points, shadows, gains, nearest = {},{},{},{}
    assert len(set(f["id"] for f in items)) == len(items)
    trees = sh.points(layers["existing_canopy"].center_x,layers["existing_canopy"].center_y)
    walks = layers["sidewalks"].set_index("segment_id").geometry
    for f in items:
        key, p, g = f["id"], f["properties"], shape(f["geometry"])
        if not g.is_valid:
            invalid[sh.is_valid_reason(g).split("[")[0]] += 1
        geom = sh.transform(g,project.transform,interleaved=False)
        if p["kind"] == "tree":
            xy = (round(geom.x),round(geom.y))
            assert dist(xy,(geom.x,geom.y))<1e-6
            assert sh.Point(xy).distance(walks[p["segment"]])<=2+1e-7
            d = min(sh.distance(sh.Point(xy),trees))
            assert d >= 6 and abs(d-p["nearest_m"])<=1e-6
            points[key], gains[key], nearest[key] = xy,p["added_m2"],d
        else:
            assert p["kind"]=="added_shade" and p["target_id"] not in shadows
            shadows[p["target_id"]] = geom
    print("features",len(points),len(shadows),"invalid",invalid,"nearest",min(nearest.values()))
    assert set(points)=={key for r in data["layouts"] for key in r["ids"]}
    assert set(shadows)=={key for key,v in gains.items() if v>0}
    assert data["requested"]==n and data["spacing_m"]==6 and data["seed"]==42
    assert len(data["versions"])==8 and len(data["layouts"])==3
    assert len(set(points.values()))==len(points)
    print(n,data["instant"],data["eligible"],data["solver_status"],data["upper_m2"],data["before_m2"],data["best_methods"])
    for row in data["layouts"]:
        ids = row["ids"]
        assert len(set(ids))==row["placed"]==n
        gap=min(dist(points[i],points[j]) for i,j in combinations(ids,2))
        assert gap>=6
        proposed = sh.union_all([translate(template,*points[i]) for i in ids])
        delta = proposed.intersection(scene.sidewalks.difference(scene.before))
        web = sh.union_all([sh.make_valid(shadows[i]) for i in ids if i in shadows])
        area = row["added_m2"]
        error = max(abs(area-x) for x in (row["after_m2"]-data["before_m2"],
                    delta.area,web.area,fsum(gains[i] for i in ids)))
        diff = web.symmetric_difference(delta).area
        print(row["method"],area,row["after_m2"],gap,error,diff)
        assert error < 1e-6 and diff < 1e-5
    assert data["solver_status"]=="optimal" and abs(data["upper_m2"]-area)<1e-6
    assert data["best_methods"]==[r["method"] for r in data["layouts"] if abs(area-r["added_m2"])<=1e-6]

async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        for n,h in [(50,"12:00"),(30,"12:00"),(50,"15:00")]:
            with patch.object(source,"load_tree_inputs",capture), patch.object(api,"compare_trees",compare):
                r = await c.post("/trees/optimize",json=payload(n,h))
            data = r.json()
            print(r.status_code,data.get("status"),data.get("message"),list(layers) if "layers" in globals() else "")
            assert data.get("status")=="compared"
            print(data["stamp"][:12], list(layers["existing_canopy"].columns))
            audit(data,n)
            body = {k:data[k] for k in ("instant","request_id","stamp")}
            for extra,status in [({},200),({"stamp":"0"*64},409),({"instant":"2030-06-02T12:00:00+07:00"},409),({"stamp":"x"},422)]:
                r = await c.post("/trees/verify",json=body|extra)
                assert r.status_code==status,(extra,r.status_code)
            with patch.object(api,"read_grants",return_value=set()):
                assert (await c.post("/trees/verify",json=body)).status_code==409
            print("verification passed")
asyncio.run(main())
PY
```
