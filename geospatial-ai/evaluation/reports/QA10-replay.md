# QA10 · Tái lập phép đo ngoại tuyến

Chạy trong `geospatial-ai/` trên Linux với dữ liệu demo và quyền đọc đã duyệt. Hai tiến trình chạy nối tiếp. Chế độ `session` dùng kịch bản hỏi và xác nhận của QA04. Chế độ `panel` dùng câu mặc định trên giao diện, chỉ gửi dữ liệu trực tiếp qua ASGI. Không cần mở máy chủ. Mọi thay đổi hàm đo thời gian chỉ tồn tại trong tiến trình thử.

Đối chiếu với [báo cáo](QA10.md). Đầu ra CSV nằm ở stdout của từng lần chạy. Các dòng Startup, Ready, Detail, Done nằm ở stderr. Ba cột cuối của [bảng panel](QA10-panel.csv) lấy từ `load_tree_inputs`, `prepare_shade`, `screen_inputs` tương ứng trên dòng Detail có cùng số thứ tự. Không cộng ba cột đó thêm vào `prepare_ms`. `scoring_ms` nằm trong `compare_ms`.

- `wall_ms` là thời gian thực trôi qua, `cpu_ms` là thời gian CPU của tiến trình. `rss_before_kib`, `rss_after_kib` lấy từ VmRSS, `peak_kib` từ VmHWM lũy kế của cả tiến trình. Đọc bộ nhớ sau phản hồi trước khi giải mã JSON để kiểm tra.
- `bytes` là số byte nội dung phản hồi. `features` chỉ đếm GeoJSON cấp chính hoặc lượt quét mới trong câu hỏi tiếp, không cộng phương án thay thế lồng trong phản hồi. Số đối tượng hiển thị thực tế phụ thuộc cách chọn và lọc.
- So các điều kiện nghiệp vụ bằng assert. Thời gian và RAM có thể dao động. Khi chạy lại, giữ thứ tự, kiểm tra cả hai dòng Done, đối chiếu cực đại với [giới hạn client](../../../src/app/features/spatial-insights/insight-client.ts). Nếu cần tách tệp CSV, chạy từng chế độ riêng và chỉ chuyển hướng stdout tới tệp mới.

```bash
for mode in session panel; do
env -u GIS_LLM_CHAT_URL -u GIS_LLM_MODEL -u GIS_LLM_API_KEY -u OPENROUTER_API_KEY PROJ_NETWORK=OFF OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 GDAL_NUM_THREADS=1 .venv/bin/python -B -u - "$mode" <<'PY' || break
import asyncio, csv, sys, time, resource
from pathlib import Path
from importlib.metadata import version
from unittest.mock import patch

def offline(event, args):
    if event in ("socket.connect", "socket.bind", "socket.getaddrinfo"):
        raise RuntimeError("Network disabled")

sys.addaudithook(offline)
def memory():
    info = Path("/proc/self/status").read_text().splitlines()
    return [int(next(x for x in info if x.startswith(k + ":")).split()[1])
            for k in ("VmRSS", "VmHWM")]

start = time.perf_counter()
import httpx
from geospatial_ai.api.app import app, EXAMPLES
from geospatial_ai.api import tree_optimization as trees
from geospatial_ai.api.discovery_followup import MAX_SCANS
from geospatial_ai.orchestration import assistant

print("Startup", round(time.perf_counter()-start,3), memory(), sys.version.split()[0],
      [(x,version(x)) for x in ("httpx","fastapi","pydantic","numpy","pyproj","shapely","geopandas")],
      file=sys.stderr)
assert MAX_SCANS == 8
def blocked(*args, **kwargs):
    raise AssertionError("Unexpected model request")

assistant.propose = blocked
reference = {}
with open("evaluation/reports/QA04-scenarios.csv") as f:
    for row in csv.reader(f):
        if row[0]=="2030-06-01":
            reference[int(row[2]),int(row[1][:2]),row[3]]=float(row[5])

def payload(n,h):
    return dict(question=f"I want to plant {n} trees at QTSC to improve the walking experience.",
                answers=[dict(field=k,answer=v) for k,v in
                         (("task","Find new locations"),("metric","Shaded sidewalk area"),
                          ("time_window",f"{h}:00 on 2030-06-01"))])

site = dict(selection=dict(scope="whole_site"))
area = dict(**site,include_boundary_checks=True)
out = csv.writer(sys.stdout,lineterminator="\n")
out.writerow("seq case attempt http wall_ms cpu_ms rss_before_kib rss_after_kib peak_kib bytes features prepare_ms compare_ms scoring_ms present_ms".split())
attempts = {}
stages = {}
def timed(fn,key):
    def measure(*args,**kwargs):
        t=time.perf_counter()
        result=fn(*args,**kwargs)
        stages[key]=time.perf_counter()-t
        if key=="compare":
            stages["scoring"]=result.scoring_seconds
        return result
    return measure

async def run(c):
    seq=0
    async def post(case,url,body,expect=200):
        nonlocal seq
        seq+=1
        attempts[case]=attempts.get(case,0)+1
        rid=f"qa10-{seq}"
        data=dict(body,request_id=rid)
        stages.clear()
        before=memory()[0]
        cpu=time.process_time()
        t=time.perf_counter()
        r=await c.post("/"+url,json=data)
        elapsed=time.perf_counter()-t
        used=time.process_time()-cpu
        after,peak=memory()
        assert r.status_code==expect,(case,r.status_code)
        d=r.json()
        if expect==200:
            assert d["request_id"]==rid
        visible=d.get("scan") or d
        count=len(visible.get("geojson",{}).get("features",[]))
        out.writerow([seq,case,attempts[case],expect,round(elapsed*1000,2),round(used*1000,2),
                      before,after,peak,len(r.content),count]+
                     [round(stages[k]*1000,2) if k in stages else ""
                      for k in ("prepare","compare","scoring","present")])
        return d

    if sys.argv[1:]==["panel"]:
        from geospatial_ai.orchestration import tree_shade as shade
        for name in ("load_tree_inputs","prepare_shade","screen_inputs"):
            setattr(shade,name,timed(getattr(shade,name),name))
        def direct(n,h):
            return dict(question=f"Find locations for {n} trees at QTSC to maximize shaded sidewalk area at {h}:00 on June 1, 2030.",answers=[])
        with patch.object(trees,"prepare_qtsc_shade",timed(trees.prepare_qtsc_shade,"prepare")), \
             patch.object(trees,"compare_trees",timed(trees.compare_trees,"compare")), \
             patch.object(trees,"present_trees",timed(trees.present_trees,"present")):
            for n,h in [(50,12),(30,12),(50,12)]:
                d=await post(f"panel_{n}_{h}","trees/optimize",direct(n,h))
                print("Detail",seq,{k:round(v*1000,2) for k,v in stages.items()},file=sys.stderr)
                assert d["requested"]==n and d["solver_status"]=="optimal" and d["eligible"]==8319
                assert len(d["layouts"])==3
                for x in d["layouts"]:
                    assert len(set(x["ids"]))==n
                    assert abs(x["added_m2"]-reference[n,h,x["method"]])<1e-6
                del d
        return

    for i in range(4):
        d=await post("missing","analyze",EXAMPLES["missing_point"]["value"])
        assert d["status"]=="needs_input"
        for case,key in (("pole","question"),("nearby","alternative")):
            d=await post(case,"analyze",EXAMPLES[key]["value"])
            assert d["status"]=="evaluated" and d["checks"]["utility_2d"]["status"]=="fail"
            if case=="nearby":
                alt=d["comparison"]
                assert alt["status"]=="found" and alt["sampled"]==440 and abs(alt["shift_m"]-2.24)<0.01
        d=await post("ask_local","assistant",dict(question="Show high electricity use at QTSC."))
        assert d["status"]=="ready_for_tool" and "27" in d["message"]
        d=await post("energy","discover/energy",site)
        assert len(d["buildings"])==209
        assert [sum(b[k]["level"].lower()=="high" for b in d["buildings"]) for k in ("energy","co2")]==[27,15]
        del d

    def check(d,radius):
        groups={g["kind"]:g["items"] for g in d["groups"]}
        assert d["tree_radius_m"]==radius and len(groups)==4
        assert [len(groups[g]) for g in ("spatial_gap","cross_layer")]=={10:[86,12],15:[53,2]}[radius]
        return dict(run_id=d["run_id"],evidence_id=groups["spatial_gap"][0]["evidence_id"],
                    question="Why is this ranked first?")

    follow="discover/follow-up"
    for i in range(4):
        current=check(await post("scan","discover",area),10)
        if i==0:
            first=current
        assert (await post("explain",follow,current))["status"]=="explanation"
        d=await post("recalculate",follow,dict(current,question="What changes at 15 m?"))
        assert d["status"]=="recalculated"
        check(d["scan"],15)
        del d
        if i==3:
            assert (await post("oldest_8",follow,first))["status"]=="explanation"
    for i in range(4):
        d=await post("radii","discover",dict(area,compare_radii=True))
        latest=check(d,10)
        assert d["sensitivity"]
        del d
        if i==0:
            await post("evicted_9",follow,first,409)
    assert (await post("latest",follow,latest))["status"]=="explanation"

    with patch.object(trees,"prepare_qtsc_shade",timed(trees.prepare_qtsc_shade,"prepare")), \
         patch.object(trees,"compare_trees",timed(trees.compare_trees,"compare")), \
         patch.object(trees,"present_trees",timed(trees.present_trees,"present")):
        b=payload(50,12)
        assert (await post("tree_input","trees/optimize",dict(b,answers=[])))["status"]=="needs_input"
        for n,h in [(50,12),(30,12),(50,15),(50,12),(30,12),(50,12)]:
            d=await post(f"tree_{n}_{h}","trees/optimize",payload(n,h))
            assert d["status"]=="compared" and d["solver_status"]=="optimal"
            assert d["seed"]==42 and d["requested"]==n and d["eligible"]==8319
            assert {x["method"] for x in d["layouts"]}=={"greedy","random","branch_and_bound"}
            for x in d["layouts"]:
                assert len(set(x["ids"]))==n
                assert abs(x["added_m2"]-reference[n,h,x["method"]])<1e-6
            token=dict(instant=d["instant"],stamp=d["stamp"])
            del d
            check_result=await post("verify","trees/verify",token)
            assert check_result["stamp"]==token["stamp"]
        await post("bad_stamp","trees/verify",dict(token,stamp="0"*64),409)
    check(await post("return_scan","discover",area),10)
    assert (await post("return_pole","analyze",EXAMPLES["question"]["value"]))["status"]=="evaluated"

async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test",trust_env=False) as c:
        print("Ready",memory(),file=sys.stderr)
        await run(c)
        print("Done",memory(),resource.getrusage(0).ru_maxrss,file=sys.stderr)

asyncio.run(main())
PY
done
```
