"""Build a new local tree demo without changing source data or granting permissions."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely
from pyproj import Transformer

from geospatial_ai.adapters.qtsc_demo import file_version
from geospatial_ai.adapters.qtsc_discovery import ROOT, discovery_catalog, load_config, read_layer
from geospatial_ai.adapters.qtsc_trees import (
    FIELDS, FOLDER, HEIGHTS, SETTINGS, SOURCES, TreeScenario, check_table, data_path,
    read_table, source_versions, tree_grants,
)
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.schemas.dataset import CatalogSchema, DatasetMetadata
from geospatial_ai.spatial.solar import solar_angles
from geospatial_ai.spatial.tree_demo import crowns, roadside_bands

METHOD = {
    "sidewalks": "Roadside bands clipped to QTSC, excluding road surfaces, parking and buildings.",
    "survey_zones": "Outer bands beyond sidewalk edges for survey only. No feasibility checks.",
    "buildings": "B01 footprint joined by ID to T02 h_m and src_h. Held fixed for the demo date.",
    "existing_canopy": "Pinned tree centers with illustrative horizontal crown disks.",
    "proposed_canopy": "Movable crown template anchored at the site reference point. No planting site.",
    "solar_position": "NOAA approximate solar equations at site centroid, one sample per local minute.",
}


def join_heights(buildings, attributes):
    if (attributes.id.isna().any() or not attributes.id.is_unique
            or not buildings.index.is_unique or set(attributes.id) != set(buildings.index)):
        raise ValueError("Require a one-to-one match of building IDs.")
    rows = attributes.set_index("id").loc[buildings.index]
    return gpd.GeoDataFrame({
        "building_id": buildings.index, "height": rows.h_m.to_numpy(),
        "src_h": rows.src_h.to_numpy(), "geometry": buildings.array,
    }, crs=buildings.crs)


def prepare(root: Path, scenario: TreeScenario):
    config = load_config(root)
    if (config.project, config.working_crs) != (scenario.project, scenario.crs):
        raise ValueError("Unexpected project or working CRS.")
    versions = source_versions(config, root)
    if tree_grants(root).get(HEIGHTS) != versions[HEIGHTS]:
        raise PermissionError("The pinned building height source requires local approval.")
    catalog = discovery_catalog(config, grants=read_grants(root), root=root)
    sources = {r: read_layer(config, catalog, r, root)[1] for r in SOURCES}
    site = sources["boundary"].item()
    if any(not frame.intersects(site).all() for frame in sources.values()):
        raise ValueError("Source features outside the project require review.")

    height_file = root / "../../clean/ready/buildings.gpkg"
    if file_version(height_file) != versions[HEIGHTS]:
        raise ValueError("Unverified building height source.")
    attributes = pyogrio.read_dataframe(height_file, layer="buildings", read_geometry=False,
                                       columns=["id", "h_m", "src_h"])
    buildings = join_heights(sources["buildings"], attributes)
    road_file = root / config.layers["roads"].source
    if file_version(road_file) != config.layers["roads"].dataset_version:
        raise ValueError("Unverified road widths.")
    attrs = pyogrio.read_dataframe(road_file, read_geometry=False, columns=["seg_id", "width"])
    if not attrs.seg_id.is_unique or attrs.seg_id.isna().any():
        raise ValueError("Road widths must be keyed by unique segment IDs.")
    widths = attrs.set_index("seg_id").width.to_dict()
    sidewalks, zones = roadside_bands(
        site, sources["roads"], widths, buildings.geometry, sources["parking"],
        walk_m=scenario.sidewalk_width_m, survey_m=scenario.survey_strip_width_m,
    )
    existing = crowns(sources["trees"], scenario.existing_radius_m, scenario.existing_height_m)
    anchor = gpd.GeoSeries({"template": site.centroid}, crs=scenario.crs)
    template = crowns(anchor, scenario.proposed_radius_m, scenario.proposed_height_m)
    lon, lat = Transformer.from_crs(scenario.crs, 4326, always_xy=True).transform(site.centroid.x, site.centroid.y)
    sun = pd.DataFrame([(instant.isoformat(), *solar_angles(instant, lon, lat))
                        for instant in scenario.instants()], columns=list(FIELDS["solar_position"]))
    frames = dict(sidewalks=sidewalks, survey_zones=zones, buildings=buildings, existing_canopy=existing,
                  proposed_canopy=template, solar_position=sun)
    masks = shapely.union_all([
        *buildings.geometry, *sources["parking"],
        *shapely.buffer(sources["roads"].array, sources["roads"].index.map(widths).to_numpy() / 2),
    ])
    checks = validate_bands(site, masks, sidewalks, zones)
    checks.update({
        "origin_wgs84": [lon, lat],
        "height_sources": buildings.src_h.value_counts().to_dict(),
        "source_counts": {role: len(frame) for role, frame in sources.items()},
        "road_segments_without_sidewalk": sorted(set(widths) - set(sidewalks.segment_id)),
        "road_segments_without_survey_zone": sorted(set(widths) - set(zones.segment_id)),
    })
    return frames, versions, checks


def validate_bands(site, masks, sidewalks, zones):
    checks = {}
    surfaces = []
    for key, frame in (("sidewalks", sidewalks), ("survey_zones", zones)):
        surface = frame.geometry.union_all()
        surfaces.append(surface)
        checks[key + "_m2"] = surface.area
        if (abs(frame.area.sum() - surface.area) > 1e-5 or surface.difference(site).area > 1e-5
                or surface.intersection(masks).area > 1e-5):
            raise ValueError("Overlapping bands or invalid coverage.")
    if surfaces[0].intersection(surfaces[1]).area > 1e-5:
        raise ValueError("Survey and walking surfaces overlap.")
    return checks


def write_bundle(folder, frames, scenario, versions, checks, root):
    datasets = []
    for role, frame in frames.items():
        check_table(frame, role, scenario)
        path = data_path(folder, role)
        if role == "solar_position":
            frame.to_csv(path, index=False)
            crs, geometry = None, "Table"
        else:
            pyogrio.write_dataframe(frame, path, layer=role, driver="GPKG")
            crs, geometry = scenario.crs, frame.geom_type.iloc[0]
        copy = read_table(folder, role, scenario)
        if len(copy) != len(frame) or list(copy.iloc[:, 0]) != list(frame.iloc[:, 0]):
            raise ValueError("Storage changed the record keys.")
        if crs and (not copy.geom_type.eq(geometry).all()
                    or not copy.geometry.geom_equals(frame.geometry).all()):
            raise ValueError("Stored geometry does not match.")
        datasets.append(DatasetMetadata(
            dataset_id="qtsc_tree_demo_" + role, dataset_version=file_version(path),
            role=role, source=METHOD[role], geometry=geometry, fields=FIELDS[role], crs=crs,
            areas=(scenario.project,), coverage=scenario.window, quality="usable",
            status="estimated" if role in ("buildings", "solar_position") else "simulated",
        ))
    catalog = CatalogSchema(schema_version="1.0", datasets=datasets)
    manifest = {
        "schema_version": "1.0", "scenario": scenario.model_dump(mode="json"),
        "sources": versions, "settings_sha256": file_version(root / SETTINGS),
        "discovery_sha256": file_version(root / "configs/qtsc_discovery.json"),
        "counts": {role: len(frame) for role, frame in frames.items()},
        "checks": checks, "catalog": catalog.model_dump(mode="json"),
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def build(root: Path = ROOT):
    output = root / FOLDER
    if output.exists():
        raise FileExistsError("A local tree bundle already exists. Preserve it and review its version.")
    scenario = TreeScenario.model_validate_json((root / SETTINGS).read_bytes())
    frames, versions, checks = prepare(root, scenario)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="tree-stage-") as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        manifest = write_bundle(stage, frames, scenario, versions, checks, root)
        stage.rename(output)
    print("Counts", manifest["counts"])
    print("Checks", checks)
    print("Manifest SHA-256", file_version(output / "manifest.json"))


if __name__ == "__main__":
    build()
