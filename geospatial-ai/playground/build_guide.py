"""Build the local, offline QTSC learning guide from approved, versioned sources.

Run from geospatial-ai with .venv/bin/python -B -m playground.build_guide.
No web server or browser. Keep the result inside the ignored local demo directory.
"""
import asyncio
import json
from pathlib import Path

import httpx
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from geospatial_ai.adapters.qtsc_discovery import ROOT, discovery_catalog, load_config, read_layer
from geospatial_ai.api.app import app
from geospatial_ai.api.discovery import read_grants

TEMPLATE = Path(__file__).with_name("guide.template.html")
OUTPUT = ROOT / "data/demo/qtsc-guide.html"
PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32648", always_xy=True)


def project(feature):
    return shapely.transform(shape(feature["geometry"]), PROJECT.transform, interleaved=False)


class Drawing:
    """Use local metre offsets. Only simplified paths enter the drawing."""
    def __init__(self, boundary):
        self.left, _, _, self.top = boundary.bounds

    def xy(self, p):
        return [round(p.x - self.left, 2), round(self.top - p.y, 2)]

    def path(self, geom, tolerance=0.16):
        if geom.is_empty:
            return ""
        if hasattr(geom, "geoms"):
            return "".join(self.path(p, tolerance) for p in geom.geoms)
        if geom.geom_type == "Polygon":
            return "".join(self.path(ring, tolerance) + "Z" for ring in [geom.exterior, *geom.interiors])
        if geom.geom_type == "Point":
            return ""
        return "M" + " ".join(f"{x-self.left:.2f},{self.top-y:.2f}" for x,y in geom.simplify(tolerance).coords)

    def frame(self, g):
        x, y, X, Y = g.bounds
        return [round(n, 2) for n in ((x+X)/2-self.left, self.top-(y+Y)/2, X-x, Y-y)]

    def finding(self, item, group, parts):
        gs = [parts[k] for k in item["feature_ids"]]
        center = max(gs, key=lambda g: g.length)
        point = center.interpolate(.5, normalized=True) if center.geom_type == "LineString" else center.representative_point()
        measures = {k: round(m["value"], 5) for k,m in item["metrics"].items()}
        return dict(id=item["subject_id"], rank=item["rank"], value=measures[group["criterion"]],
                    path="".join(self.path(g, .04) for g in gs), bounds=self.frame(shapely.union_all(gs)),
                    xy=self.xy(point), metrics=measures, parts=len(gs))

    def trees(self, result):
        features = {f["id"]: f for f in result["geojson"]["features"]}
        sites = {}
        for key, f in features.items():
            p = f["properties"]
            if p["kind"] == "tree":
                shade = features.get(key + "-shade")
                sites[key] = dict(xy=self.xy(project(f)), segment=p["segment"], gain=round(p["added_m2"], 5),
                                  distance=round(p["nearest_m"], 3), shade=self.path(project(shade), .075) if shade else "")
        return dict(count=result["requested"], before=result["before_m2"], eligible=result["eligible"],
                    layouts={r["method"]:r for r in result["layouts"]}, sites=sites)

    def pole(self, result):
        fs = result["geojson"]["features"]
        def geom(kind):
            return [project(f) for f in fs if f["properties"]["kind"] == kind]
        p, = geom("proposal")
        c = result["checks"]
        lines = shapely.union_all(geom("underground_utilities")).intersection(p.buffer(32))
        assert not lines.is_empty and c["clearance_3d"]["status"] == "unknown"
        return dict(xy=self.xy(p), line=self.path(lines, .005),
                    measure="".join(self.path(project(f), .001) for f in fs
                                    if f["properties"]["kind"] == "measurement"
                                    and f["properties"]["check"] == "utility_2d"),
                    utility=c["utility_2d"]["nearest_m"], building=c["building_2d"]["nearest_m"],
                    status=c["utility_2d"]["status"])


async def snapshot():
    cfg = load_config(ROOT)
    catalog = discovery_catalog(cfg, grants=read_grants(ROOT))
    layers = {role:read_layer(cfg, catalog, role)[1] for role in cfg.layers}
    boundary = layers["boundary"].iloc[0]
    draw = Drawing(boundary)
    data = dict(bounds=draw.frame(boundary), boundary=draw.path(boundary), scan={}, plans=[], poles=[])
    for role, rows in layers.items():
        if role == "boundary":
            continue
        if rows.iloc[0].geom_type == "Point":
            data["canopy"] = [draw.xy(p) for p in rows]
        else:
            data["parking" if role.startswith("parking") else role] = "".join(draw.path(g) for g in rows)
    assert all(key in data for key in ("roads","pedestrian_routes","parking","buildings","canopy"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def post(endpoint, **payload):
            r = await client.post(endpoint, json=dict(request_id="offline-guide", **payload))
            r.raise_for_status()
            return r.json()

        for radius in (10,15,20):
            result = await post("/discover", selection={"scope":"whole_site"}, tree_radius_m=radius,
                                corridor_radius_m=10, include_boundary_checks=True)
            parts = {f["id"]: project(f) for f in result["geojson"]["features"]}
            groups = {g["kind"]:[draw.finding(i,g,parts) for i in g["items"]] for g in result["groups"]}
            assert groups["spatial_gap"][0]["id"] == "S0031"
            assert groups["cross_layer"][0]["id"] == ("S0098" if radius == 10 else "S0002")
            print("Discover", radius, {k:len(v) for k,v in groups.items()}, flush=True)
            data["scan"][radius] = groups
        assert sum(map(len, data["scan"][10].values())) == 102
        for coords in ([106.62875675019478,10.854109865341961],[106.62879333277269,10.854109671710061]):
            result = await post("/analyze", question="Find a better spot nearby.",
                                point={"type":"Point","coordinates":coords})
            data["poles"].append(draw.pole(result))
            if len(data["poles"]) == 1:
                alt = draw.pole(result["comparison"]["candidate"])
                data["sampled"] = result["comparison"]["sampled"]
        data["poles"].append(alt)
        assert [p["status"] for p in data["poles"]] == ["fail","pass","pass"]
        for count, hour in [(50,12),(30,12),(50,15)]:
            q = f"Find locations for {count} trees at QTSC to maximize shaded sidewalk area at {hour}:00 on June 1, 2030."
            result = await post("/trees/optimize", question=q, answers=[])
            assert result["solver_status"] == "optimal"
            data["plans"].append(dict(hour=hour, **draw.trees(result)))
            print("Trees", count, hour, len(result["geojson"]["features"]), flush=True)
    return data


def build(data):
    page = TEMPLATE.read_text()
    assert page.count("__QTSC_DATA__") == 1
    payload = json.dumps(data, separators=(",",":"), allow_nan=False).replace("<", r"\u003c")
    OUTPUT.write_text(page.replace("__QTSC_DATA__", payload))
    print(OUTPUT.name, OUTPUT.stat().st_size, "bytes")


if __name__ == "__main__":
    build(asyncio.run(snapshot()))
