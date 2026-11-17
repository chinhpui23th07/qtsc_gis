"""Import placed GLBs into an existing CityEngine scene as separate models.

Copy this folder into the CityEngine project and run from Python Editor (F9).
The first run only checks scene CRS and files. Each GLB carries its own ID,
footprint IDs, UTM placement and static properties in asset.extras.engineCity.
No manifest or GIS files are needed to run this importer.
"""

import json
import struct
from pathlib import Path

from cityengine import *


ce = CE()
DRY_RUN = True
ALIGN_TO_TERRAIN = True
IMPORT_SCOPE = "WASTEWATER_ONLY"  # 1; alternatives: MARKED_ONLY (8), TEAM_ONLY (21), CORRECTIONS_ONLY (2), ALL (43)
PACKAGE = Path(__file__).resolve().parent
MARKED_IDS = {"B093", "B064", "G003", "B110_YDSG", "FOUNTAIN_CENTER",
              "GATE_WEST", "GATE_SOUTH", "B122"}
ORIGINAL_IDS = {"B128", "B137", "B140", "B145", "B146", "B156", "B157",
                "B161", "B163", "B168", "B172", "B179", "B181", "B188",
                "B189", "B197", "G002"}


def read_metadata(path):
    """Read only the small JSON header; the GLB mesh/texture data stays on disk."""
    with path.open("rb") as source:
        magic, version, size = struct.unpack("<4sII", source.read(12))
        json_size, chunk_type = struct.unpack("<II", source.read(8))
        if magic != b"glTF" or version != 2 or size != path.stat().st_size:
            raise RuntimeError("Invalid GLB: " + str(path))
        if chunk_type != 0x4E4F534A:
            raise RuntimeError("Missing GLB JSON chunk: " + str(path))
        document = json.loads(source.read(json_size))
    data = document.get("asset", {}).get("extras", {}).get("engineCity", {})
    building_id = data.get("id")
    if not building_id or data.get("anchor", {}).get("utmCrs") != "EPSG:32648":
        raise RuntimeError("Missing ID or EPSG:32648 anchor: " + str(path))
    if len(document["scenes"][document.get("scene", 0)]["nodes"]) != 1:
        raise RuntimeError("Expected one placed root: " + str(path))
    return building_id, data


def individual_files():
    files = list((PACKAGE / "buildings").glob("*.glb"))
    files = [path for path in files if not path.name.startswith("G002_VT_")]
    files += list((PACKAGE / "site_assets").glob("*.glb"))
    if len(files) != 38:
        raise RuntimeError("Expected 38 placed individual GLBs; found " + str(len(files)))
    entries = [(read_metadata(path)[0], path) for path in files]
    ids = [building_id for building_id, _ in entries]
    if len(set(ids)) != 38:
        raise RuntimeError("Duplicate building ID in individual GLBs")
    return entries


def import_plan():
    if IMPORT_SCOPE not in (
            "WASTEWATER_ONLY", "MARKED_ONLY", "TEAM_ONLY", "CORRECTIONS_ONLY", "ALL"):
        raise RuntimeError("Unknown IMPORT_SCOPE")
    entries = individual_files()
    if IMPORT_SCOPE == "TEAM_ONLY":
        selected = [(key, path) for key, path in entries if key not in ORIGINAL_IDS]
    elif IMPORT_SCOPE == "MARKED_ONLY":
        selected = [(key, path) for key, path in entries if key in MARKED_IDS]
    elif IMPORT_SCOPE == "WASTEWATER_ONLY":
        selected = [(key, path) for key, path in entries if key == "B122"]
    elif IMPORT_SCOPE == "CORRECTIONS_ONLY":
        selected = [(key, path) for key, path in entries if key in ("B009", "B012")]
    else:
        selected = [(key, path) for key, path in entries if key != "G002"]
    if IMPORT_SCOPE == "ALL":
        villas = sorted((PACKAGE / "buildings").glob("G002_VT_*.glb"))
        if len(villas) != 6:
            raise RuntimeError("Expected six separate Van Trung villa GLBs")
        selected.extend((read_metadata(path)[0], path) for path in villas)
    expected = {"WASTEWATER_ONLY": 1, "MARKED_ONLY": 8, "TEAM_ONLY": 21,
                "CORRECTIONS_ONLY": 2, "ALL": 43}[IMPORT_SCOPE]
    if len(selected) != expected:
        raise RuntimeError(f"Expected {expected} separate import files")
    ids = [key for key, _ in selected]
    if len(set(ids)) != len(ids):
        raise RuntimeError("Duplicate building IDs in import plan")
    missing = [str(path) for _, path in selected if not path.is_file()]
    if missing:
        raise RuntimeError("Missing GLBs: " + ", ".join(missing))
    return sorted(selected)


def main():
    entries = import_plan()
    crs = ce.getSceneCoordSystem()
    print("Current project:", ce.project(), "scene CRS:", crs)
    if not crs or str(crs[0]).upper().replace(" ", "") != "EPSG:32648":
        raise RuntimeError("Placed GLBs require EPSG:32648")
    project_root = Path(ce.toFSPath(ce.project())).resolve()
    try:
        PACKAGE.relative_to(project_root)
    except ValueError as error:
        raise RuntimeError("Copy the whole package inside the open CityEngine project") from error
    print("Separate static models to import:", len(entries))
    print("IDs:", ", ".join(key for key, _ in entries))
    print("The import does not edit roads, terrain, landscaping or CGA footprints.")
    if any(key == "G001" for key, _ in entries):
        print("After checking G001 HOSE, hide CGA buildings from B029, B030 and B031 together.")
    if any(key == "NEW_ORBITAL2" for key, _ in entries):
        print("NEW_ORBITAL2 has no old footprint to hide; check its direction and terrain.")
    if any(key == "B110_YDSG" for key, _ in entries):
        print("B110_YDSG covers only part of B110. Do not hide the entire B110 CGA building before visual review.")
    if any(key == "B122" for key, _ in entries):
        print("B122 Waste Water site also spans B123 and B124; review all three before hiding their CGA models.")
    if any(key.startswith("GATE_") for key, _ in entries):
        print("Gate anchors were inferred from the marked oblique image and QGIS roads; inspect both in scene.")
    existing = {ce.getName(layer) for layer in
                ce.getObjectsFrom(ce.scene, ce.isStaticModelLayer)}
    duplicates = [key for key, _ in entries if key in existing]
    if duplicates:
        raise RuntimeError("Model layers may already be imported: " + ", ".join(duplicates))
    if DRY_RUN:
        print("AUDIT ONLY. Set DRY_RUN = False to import", len(entries), "separate static models.")
        return
    ce.refreshWorkspace()
    created = []
    try:
        for key, path in entries:
            settings = GLTFImportSettings()
            settings.setImportAsStaticModel(True)
            settings.setAlignToTerrain(ALIGN_TO_TERRAIN)
            settings.setScale(1.0)
            settings.setOffset([0.0, 0.0, 0.0])
            layers = ce.importFile(str(path), settings)
            if not layers:
                raise RuntimeError("Import failed: " + key)
            created.extend(layers)
            for layer_number, layer in enumerate(layers, start=1):
                label = key if len(layers) == 1 else f"{key}_{layer_number}"
                ce.setName(layer, label)
                for model in ce.getObjectsFrom(layer, ce.isStaticModel):
                    ce.setName(model, key)
            print("Imported", key, "as", len(layers), "layer(s)")
    except Exception:
        if created:
            ce.delete(created)
        raise
    print("Imported", len(entries), "selectable models; review positions before hiding CGA footprints.")


if __name__ == "__main__":
    main()
