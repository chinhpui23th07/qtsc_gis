"""Build a private, local QTSC demo snapshot from the three pinned T02 files."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pyogrio
import shapely

from geospatial_ai.adapters.qtsc_demo import ROLES, file_version, read_demo_layer
from geospatial_ai.schemas.dataset import (
    CatalogSchema, DatasetMetadata, DatasetRequirementSchema, TimeWindow,
)
from geospatial_ai.semantic.catalog import LocalCatalog

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent.parent / "clean" / "ready"
CONFIG = ROOT / "configs" / "qtsc_demo.json"
OUTPUT = ROOT / "data" / "demo" / "qtsc-v1"


def read_source(role: str, config: dict) -> gpd.GeoDataFrame:
    path = SOURCE / f"{role}.gpkg"
    if file_version(path) != config["sources"][role]:
        raise ValueError(f"Unexpected source version for {role}. Review the T02 inventory.")
    key = {"boundary": None, "buildings": "id", "roads": "seg_id"}[role]
    frame = pyogrio.read_dataframe(path, layer=role, columns=[key] if key else [], fid_as_index=True)
    if frame.crs is None or frame.crs.to_string() != config["crs"] or not frame.crs.is_projected:
        raise ValueError(f"Unexpected CRS for {role}.")
    kind = "LineString" if role == "roads" else "Polygon"
    if (frame.empty or not frame.geom_type.eq(kind).all() or not frame.is_valid.all()
            or frame.is_empty.any() or frame.has_z.any()):
        raise ValueError(f"Invalid source geometry for {role}.")
    ids = frame[key] if key else frame.index.to_series().astype(str)
    if ids.isna().any() or not ids.is_unique or not ids.str.strip().ne("").all():
        raise ValueError(f"Invalid source IDs for {role}.")
    return frame[["geometry"]].assign(source_id=ids).sort_values("source_id")


def make_lines(roads, boundary, buildings, settings):
    """Create disconnected illustrative segments, with no depth or network claims."""
    offset = settings["offset_m"]
    margin = settings["edge_margin_m"]
    minimum = settings["min_length_m"]
    if min(offset, margin, minimum) <= 0:
        raise ValueError("Demo lengths must be positive.")
    allowed = boundary.buffer(-margin).difference(buildings.geometry.union_all().buffer(margin))
    method = (f"Offset road by {offset} m to the left, trim {margin} m from the site edge "
              f"and footprints, retain parts at least {minimum} m long.")
    records = []
    for road in roads.itertuples():
        trimmed = road.geometry.offset_curve(offset).intersection(allowed)
        parts = [g for g in shapely.get_parts(trimmed)
                 if g.geom_type == "LineString" and g.length >= minimum]
        for number, part in enumerate(sorted(parts, key=lambda g: g.bounds), start=1):
            asset = f"DEMO-{road.source_id}-{number:02d}"
            records.append(dict(source_id=road.source_id, asset_id=asset, method=method,
                                feature_id=f"qtsc:utility:{asset}", geometry=part))
    if not records:
        raise ValueError("No illustrative lines were generated.")
    return gpd.GeoDataFrame(records, crs=roads.crs)


def prepare_frames(config):
    boundary, buildings, roads = (read_source(role, config) for role in ("boundary", "buildings", "roads"))
    site = boundary.geometry.item()
    if not buildings.intersects(site).all():
        raise ValueError("A source building falls completely outside the site.")
    for role, frame in (("boundary", boundary), ("buildings", buildings)):
        prefix = f"qtsc:{role}:"
        if role == "boundary":
            prefix += config["sources"][role] + ":fid:"
        frame["feature_id"] = prefix + frame.source_id
        frame["method"] = "Preserve source 2D geometry and map source ID."
    lines = make_lines(roads, site, buildings, config["illustrative_lines"])
    return {"boundary": boundary, "buildings": buildings, "underground_utilities": lines}


def metadata(folder, role, frame, config):
    is_sample = role == "underground_utilities"
    inputs = ("roads", "boundary", "buildings") if is_sample else (role,)
    source = ", ".join(f"clean/ready/{key}.gpkg@{config['sources'][key]}" for key in inputs)
    return DatasetMetadata(
        dataset_id=f"qtsc_demo_{role}", dataset_version=file_version(folder / f"{role}.gpkg"),
        source=source, role=role, geometry="LineString" if is_sample else "Polygon",
        fields={name: None for name in frame.columns if name != "geometry"},
        crs=config["crs"], areas=(config["area"],), coverage=TimeWindow(start=config["snapshot"]),
        status="simulated" if is_sample else "estimated", quality="usable",
    )


def verify(folder: Path, config: dict, frames: dict) -> dict:
    """Read the saved files back through the catalog and compare to the pinned inputs."""
    schema = CatalogSchema.model_validate_json((folder / "catalog.json").read_bytes())
    if len(schema.datasets) != len(ROLES) or {d.role for d in schema.datasets} != set(ROLES):
        raise ValueError("Expected all three demo layers.")
    grants = {(d.dataset_id, d.dataset_version) for d in schema.datasets}
    catalog = LocalCatalog(schema, grants=grants)
    counts = {}
    for role, frame in frames.items():
        if metadata(folder, role, frame, config) not in schema.datasets:
            raise ValueError(f"Unexpected catalog metadata or version for {role}.")
        sample = role == "underground_utilities"
        requirement = DatasetRequirementSchema(
            role=role, geometries=("LineString" if sample else "Polygon",),
            fields={"asset_id": None} if sample else {}, crs=config["crs"],
            area=config["area"], when=TimeWindow(start=config["snapshot"]),
            allowed_statuses=("simulated" if sample else "estimated",),
        )
        records = read_demo_layer(folder, catalog.query(requirement))
        if len(records) != len(frame):
            raise ValueError(f"Unexpected feature count for {role}.")
        for rec, row in zip(records, frame.itertuples(), strict=True):
            actual = shapely.geometry.shape(rec.geometry.model_dump())
            if (rec.feature_id != row.feature_id or rec.provenance.source_feature_id != row.source_id
                    or rec.provenance.transformations != [row.method]
                    or not actual.equals_exact(row.geometry, tolerance=0)
                    or (sample and rec.attributes["asset_id"].value != row.asset_id)):
                raise ValueError(f"Feature mismatch in {role}.")
        counts[role] = len(records)
    site = frames["boundary"].geometry.item()
    buildings = frames["buildings"]
    lines = frames["underground_utilities"]
    if (not lines.covered_by(site).all() or not lines.is_simple.all()
            or lines.intersects(buildings.geometry.union_all()).any()
            or not lines.asset_id.is_unique or lines.geometry.normalize().duplicated().any()):
        raise ValueError("Invalid illustrative line coverage or duplicate assets.")
    counts["crossing_boundary"] = buildings.loc[~buildings.covered_by(site), "source_id"].tolist()
    counts["source_road_segments"] = int(lines.source_id.nunique())
    return counts


def build(output: Path = OUTPUT) -> dict:
    config = json.loads(CONFIG.read_text())
    frames = prepare_frames(config)
    if output.exists():
        return verify(output, config, frames)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "snapshot"
        staging.mkdir()
        for role, frame in frames.items():
            pyogrio.write_dataframe(frame, staging / f"{role}.gpkg", layer=role, driver="GPKG")
        schema = CatalogSchema(schema_version=config["schema_version"], datasets=[
            metadata(staging, role, frame, config) for role, frame in frames.items()
        ])
        (staging / "catalog.json").write_text(schema.model_dump_json(indent=2) + "\n")
        result = verify(staging, config, frames)
        staging.rename(output)
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
