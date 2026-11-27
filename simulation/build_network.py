"""Build the live SUMO network from the QTSC QGIS Road layer (requires GDAL)."""

from collections import Counter, defaultdict
import json
from math import cos, hypot, radians
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
ROAD_LAYER = HERE.parents[1] / "clean" / "roads_snap.gpkg"

# Gate or parking access, GIS road ID, which end is outside the driving network,
# and whether that end supports entry, exit, or both.
PORTALS = (
    ("east-in", "R022", "first", "in"),
    ("east-out", "R021", "last", "out"),
    ("west-access", "R469", "first", "both"),
    ("south-access", "R072", "first", "in"),
    ("fpt-parking", "R070", "last", "both"),
    ("north-parking-a", "R053", "first", "both"),
    ("north-parking-b", "R054", "first", "both"),
    ("north-parking-c", "R055", "first", "both"),
)


def road_features():
    # Primary flyovers and basement ramps need separate elevation/level data.
    features = json.loads(subprocess.check_output([
        "ogr2ogr", "-f", "GeoJSON", "/vsistdout/", str(ROAD_LAYER), "roads_snap",
        "-t_srs", "EPSG:4326", "-lco", "COORDINATE_PRECISION=8",
        "-where", "highway IN ('residential','service') AND coalesce(access,'') NOT IN ('no','private')",
    ]))["features"]
    for feature in features:
        props = feature["properties"]
        geometry = feature["geometry"]
        if geometry["type"] != "LineString" or "basement" in (props["name"] or "").lower():
            continue
        if any(props[key] not in (None, "no", "0") for key in ("tunnel", "bridge")):
            continue
        points = [tuple(point[:2]) for point in geometry["coordinates"]]
        points = [point for i, point in enumerate(points) if i == 0 or point != points[i - 1]]
        if len(points) > 1:
            yield props, points


def length_m(points):
    return sum(111000 * hypot((b[0] - a[0]) * cos(radians(a[1])), b[1] - a[1])
               for a, b in zip(points, points[1:]))


def write_xml(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)


def main():
    roads = sorted(road_features(), key=lambda road: (road[0]["id_road"], road[1]))
    vertex_count = Counter(point for _, line in roads for point in set(line))
    nodes, edges = ET.Element("nodes"), ET.Element("edges")
    node_ids = {}
    road_parts = defaultdict(list)
    occurrences = Counter()

    def node(point):
        if point not in node_ids:
            node_ids[point] = f"n{len(node_ids)}"
            ET.SubElement(nodes, "node", id=node_ids[point], x=str(point[0]), y=str(point[1]),
                          type="priority")
        return node_ids[point]

    for props, line in roads:
        road = props["id_road"]
        occurrences[road] += 1
        one_way = props["oneway"] == "yes"
        if props["oneway"] not in (None, "no", "yes"):
            raise ValueError(f"Check driving direction for {road}")
        cuts = [0] + [i for i in range(1, len(line) - 1) if vertex_count[line[i]] > 1] + [len(line) - 1]
        caps = 15 if props["highway"] == "service" else 30
        speed = min(caps, float(props["maxspeed"] or caps)) / 3.6
        width = float(props["width"])
        priority = "1" if props["highway"] == "service" else "3"
        for start, end in zip(cuts, cuts[1:]):
            points = line[start:end + 1]
            if points[0] == points[-1] or length_m(points) < 0.85:
                continue
            key = f"{road}-{occurrences[road]}-{start}"
            road_parts[road].append(key)
            for suffix, direction in (("f", points), ("r", points[::-1])):
                if suffix == "r" and one_way:
                    continue
                ET.SubElement(edges, "edge", {
                    "id": f"{key}-{suffix}", "from": node(direction[0]), "to": node(direction[-1]),
                    "name": props["name"] or road, "priority": priority, "numLanes": "1",
                    "speed": f"{speed:.3f}", "width": str(min(3.4, width if one_way else width / 2)),
                    "spreadType": "center" if one_way else "right", "allow": "passenger",
                    "shape": " ".join(f"{lon},{lat}" for lon, lat in direction),
                })

    with TemporaryDirectory() as tmp:
        plain = Path(tmp)
        write_xml(nodes, plain / "roads.nod.xml")
        write_xml(edges, plain / "roads.edg.xml")
        network = plain / "qtsc.net.xml"
        # Keep the separate junctions around the south access loop and the FPT
        # parking entrance. Merging them creates diagonal turns across verges.
        keep_separate = {"R070", "R352", "R353", "R359"}
        excluded = {node_ids[p] for props, line in roads if props["id_road"] in keep_separate
                    for p in line if p in node_ids}
        subprocess.run([
            "netconvert", "--node-files", "roads.nod.xml", "--edge-files", "roads.edg.xml",
            "--proj.utm", "--no-turnarounds", "--junctions.corner-detail", "8",
            "--junctions.join", "--junctions.join-dist", "10",
            "--junctions.join-exclude", ",".join(sorted(excluded)),
            # QGIS ends that miss each other by centimetres (e.g. R258 at the QTSC1 roundabout, the R380 ring)
            # are separate dead ends otherwise, which forces cars on long detours.
            "--junctions.join-same", "1.0",
            "--output-file", network.name,
        ], cwd=plain, check=True)
        # The network geometry is a generated artifact. Omit the changing tool header.
        xml = network.read_text(encoding="utf-8")
        root = ET.fromstring(xml)
        valid = {edge.attrib["id"] for edge in root.findall("edge")
                 if float(edge.find("lane").attrib["length"]) >= 8}
        locations = []
        for name, road, end, access in PORTALS:
            first = end == "first"
            entry_suffix, exit_suffix = ("f", "r") if first else ("r", "f")
            parts = road_parts[road] if first else road_parts[road][::-1]
            location = None
            for part in parts:
                entry = f"{part}-{entry_suffix}" if access in ("in", "both") else None
                exit_edge = f"{part}-{exit_suffix}" if access in ("out", "both") else None
                if all(edge is None or edge in valid for edge in (entry, exit_edge)):
                    location = {"name": name, "entry": entry, "exit": exit_edge}
                    break
            if location is None:
                raise ValueError(f"The access point {name} has no usable lane.")
            locations.append(location)
        (HERE / "qtsc.net.xml").write_text(xml[:xml.index("<!--")] + xml[xml.index("<net "):], encoding="utf-8")
    (HERE / "portals.json").write_text(json.dumps(locations, indent=2) + "\n", encoding="utf-8")
    link_count = sum(edge.get("from") is not None for edge in root.findall("edge"))
    print(f"Built {link_count} directed links and {len(locations)} gate or parking locations.")


if __name__ == "__main__":
    main()
